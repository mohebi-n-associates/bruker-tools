"""All geometric transforms map reference pixels into the stack, with Y down."""

from .quality import stack_flags

from dataclasses import dataclass
import cv2 as cv
import numpy as np
from scipy.ndimage import gaussian_filter1d, map_coordinates
from scipy.optimize import minimize


def band(image):
    return cv.GaussianBlur(image, (0, 0), 1) - cv.GaussianBlur(image, (0, 0), 7)


def corr(a, b):
    a, b = a - a.mean(), b - b.mean()
    denom = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / denom) if denom else np.nan


@dataclass
class Result:
    ref: np.ndarray
    stack: np.ndarray
    depths: np.ndarray
    pixel: float
    matrix: np.ndarray
    origin: tuple
    scores: np.ndarray
    summary: dict
    plane: np.ndarray | None = None
    depth_map: np.ndarray | None = None

    tilt_curve: np.ndarray | None = None

    def frame_at(self, x, y):
        """Nearest acquired frame to the fitted plane at a reference pixel."""
        h, w = self.depth_map.shape
        return int(
            round(
                float(
                    self.depth_map[
                        np.clip(round(y), 0, h - 1), np.clip(round(x), 0, w - 1)
                    ]
                )
            )
        )

    def image(self, i):
        h, w = self.ref.shape
        return cv.warpAffine(
            self.stack[i],
            self.matrix,
            (w, h),
            flags=cv.INTER_CUBIC | cv.WARP_INVERSE_MAP,
        )


def _rotation_crop(matrix, ref_shape, stack_shape):
    """Trim only edges that would sample outside the cubic interpolation margin."""
    if not np.isfinite(matrix).all() or abs(matrix[1, 0]) >= 0.09 or matrix[0, 0] <= 0:
        return None
    h, w = ref_shape
    corners = matrix @ np.array([[0, 0, w - 1, w - 1], [0, h - 1, 0, h - 1], [1] * 4])
    # For a small rigid rotation, moving an edge inward by one pixel
    # moves its corresponding stack extremum by cos(angle) or more.
    cosine = float(matrix[0, 0])
    low = np.ceil((2 - corners.min(axis=1)) / cosine)
    high = (
        np.floor((corners.max(axis=1) - (np.array(stack_shape[::-1]) - 2)) / cosine) + 1
    )
    left, top, right, bottom = [max(0, int(n)) for n in (*low, *high)]
    width, height = w - left - right, h - top - bottom
    # Reject fits that would discard a substantial part of the original overlap.
    if min(width, height) < 32 or width * height < 0.8 * w * h:
        return None
    return left, top, width, height


def match(ref, ref_pixel, stack, pixel, depths, tilt=True):
    scale = ref_pixel / pixel
    if not 0.1 <= scale <= 10 or max(ref.shape) * scale > 8192:
        raise ValueError("Check pixel sizes. Unsupported rescaling.")
    ref = cv.resize(
        ref.astype("f"), None, fx=scale, fy=scale, interpolation=cv.INTER_CUBIC
    )
    stack = stack.astype("f", copy=False)
    h, w = ref.shape
    n, H, W = stack.shape
    if min(h, w, H, W) < 64 or not ref.std():
        raise ValueError(
            "Need a textured reference and images at least 64 pixels wide and high."
        )
    a = band(ref)
    bh, bw = int(0.52 * min(h, H)), int(0.52 * min(w, W))
    # Several candidate patches accommodate a laterally shifted larger field.
    patches = []
    for fy, fx in [(0.5, 0.5), (0.5, 0.22), (0.5, 0.78), (0.22, 0.5), (0.78, 0.5)]:
        y, x = round((h - bh) * fy), round((w - bw) * fx)
        b = a[y : y + bh, x : x + bw]
        if b.std() > 0.1 * a.std():
            patches.append((b, x, y))
    if not patches:
        raise ValueError("Insufficient texture for alignment.")
    best = -np.inf
    for i, frame in enumerate(stack):
        v = band(frame)
        for b, x, y in patches:
            _, score, _, (u, row) = cv.minMaxLoc(
                cv.matchTemplate(v, b, cv.TM_CCOEFF_NORMED)
            )
            if score > best:
                best, peak, dx, dy = score, i, u - x, row - y
    pad = max(5, round(0.025 * max(min(w, W), min(h, H))))
    x0, y0 = max(0, -dx) + pad, max(0, -dy) + pad
    x1, y1 = min(w, W - dx) - pad, min(h, H - dy) - pad
    roi = np.s_[y0:y1, x0:x1]
    R, A = ref[roi], a[roi]
    rh, rw = A.shape
    if min(A.shape) < 32 or not A.std():
        raise ValueError("Too little overlap or texture.")
    M = np.float32([[1, 0, x0 + dx], [0, 1, y0 + dy]])
    warnings = []
    try:
        _, rot = cv.findTransformECC(
            A,
            band(stack[max(0, peak - 2) : peak + 3].mean(0)),
            M.copy(),
            cv.MOTION_EUCLIDEAN,
            (3, 80, 1e-6),
        )
        crop = _rotation_crop(rot, A.shape, (H, W))
        if crop is not None:
            left, top, rw, rh = crop
            M = rot.copy()
            M[:, 2] = rot @ np.array([left, top, 1])
            x0 += left
            y0 += top
            roi = np.s_[y0 : y0 + rh, x0 : x0 + rw]
            R, A = ref[roi], a[roi]
        else:
            warnings.append("Rotation outside valid overlap. Translation only.")
    except cv.error:
        warnings.append("Rotation fit failed. Translation only.")
    info = dict(
        quality_flags=stack_flags(stack, pixel),
        reference_um_px=ref_pixel,
        stack_um_px=pixel,
        scale=scale,
        rotation_deg=float(np.degrees(np.arctan2(M[1, 0], M[0, 0]))),
        crop_xy=[x0, y0],
        crop_wh=[rw, rh],
        reference_crop_to_stack=M.tolist(),
        warnings=warnings,
    )
    res = Result(R, stack, depths, pixel, M, (x0, y0), np.empty((n, 2)), info)
    for i in range(n):
        img = res.image(i)
        res.scores[i] = corr(R, img), corr(A, band(img))
    raw, k = map(int, np.nanargmax(res.scores, axis=0))
    info.update(
        intensity_frame=raw + 1,
        intensity_r=float(res.scores[raw, 0]),
        structural_frame=k + 1,
        structural_r=float(res.scores[k, 1]),
        z_um=float(depths[raw]),
        structural_z_um=float(depths[k]),
    )
    if (
        res.scores[k, 1] < 0.3
        or abs(raw - k) > 5
        or min(k, raw) == 0
        or max(k, raw) == n - 1
    ):
        warnings.append(
            "Weak, inconsistent or edge peak. Check the overlay and scan range."
        )
    if tilt and n >= 7 and res.scores[k, 1] >= 0.3 and 1 < k < n - 2:
        fit_tilt(res, A, k)
    elif tilt:
        warnings.append("Insufficient depth range or structural match for tilt.")
    if tilt:
        info["holder_guidance"] = holder_guidance(info)
    return res


def holder_guidance(s):
    """Relative image tilt can prompt verification, never a signed hardware move."""
    hold = "Keep the holder unchanged."
    if "tilted_r" not in s:
        return f"{hold} No usable tilt estimate. Check the overlay and scan range."
    gains = np.asarray(s["quadrant_gains"])
    if not np.isfinite([s["flat_r"], s["tilted_r"], *gains]).all():
        return f"{hold} Some regions lack usable contrast."
    if s["tilted_r"] <= s["flat_r"]:
        return f"{hold} Tilt did not improve the overall match."
    improved = int(np.count_nonzero(gains > 0))
    reasons = []
    if improved < 4:
        reasons.append(f"Tilt improved {improved} of 4 held-out regions.")
    if s["tilt_limit_reached"]:
        reasons.append("The fit reached its slope limit.")
    if reasons:
        return " ".join([hold, *reasons])
    if s["warnings"]:
        return f"{hold} Resolve the fit warnings before considering an adjustment."
    return "Verify before adjusting the holder. All 4 regions improved. Repeat the scan and check calibrated leveling."


def fit_tilt(res, A, k):
    # Work in fractional frames. A shared, fixed XY transform avoids fitting
    # unrelated shifts at each depth. Smooth only for this continuous fit.
    h, w = A.shape
    dz = float(res.depths[1] - res.depths[0])
    lo, hi = max(0, k - 32), min(len(res.stack), k + 33)
    V = np.stack([res.image(i) for i in range(lo, hi)])
    D = gaussian_filter1d(np.stack([band(b) for b in V]), 1.5, axis=0)
    Y, X = np.indices(A.shape, dtype="f")
    U = X / (w - 1) - 0.5
    L = Y / (h - 1) - 0.5

    def depth(q, u, v):
        return q[0] + q[1] * u + q[2] * v

    step = max(1, int(np.sqrt(A.size / 18000)))
    mask = np.zeros_like(A, bool)
    mask[::step, ::step] = True

    slope_limit = min(28, len(V) - 1)

    def solve(train, start, flat=False):
        u, v, x, y, a = [b[train].astype(float) for b in (U, L, X, Y, A)]

        def objective(q):
            d = depth(q, u, v)
            span = (abs(q[1]) + abs(q[2])) / 2
            excess = max(0, span - q[0], span + q[0] - len(V) + 1)
            b = map_coordinates(D, [d, y, x], order=1, mode="nearest", output=float)
            return -np.nan_to_num(corr(a, b)) + excess**2

        limit = 0 if flat else slope_limit
        return minimize(
            objective,
            start,
            bounds=[(0, len(V) - 1), (-limit, limit), (-limit, limit)],
            method="L-BFGS-B",
            options={"eps": 0.001, "maxiter": 50},
        ).x

    def evaluate(q, m):
        return corr(
            A[m],
            map_coordinates(
                D, [depth(q, U[m], L[m]), Y[m], X[m]], order=1, mode="nearest"
            ),
        )

    flat = solve(mask, [k - lo, 0, 0], True)
    q = solve(mask, flat)
    d = depth(q, U, L)
    if d.min() < 0 or d.max() > len(V) - 1:
        res.summary["warnings"].append("Tilt reaches stack boundary. Fit suppressed.")
        return
    res.plane = map_coordinates(V, [d, Y, X], order=1)
    res.depth_map = d + lo + 1
    delta = q[1:] * dz
    slopes = delta / (res.pixel * np.array([w - 1, h - 1]))
    angle = np.degrees(np.arctan(np.linalg.norm(slopes)))
    gains = []
    estimates = []
    for right in (False, True):
        for bottom in (False, True):
            test = ((U >= 0) == right) & ((L >= 0) == bottom)
            train = mask & ~test
            f = solve(train, [k - lo, 0, 0], True)
            g = solve(train, f)
            gains.append(evaluate(g, test) - evaluate(f, test))
            estimates.append(g[1:] * dz)
    full = np.ones_like(mask)
    res.summary.update(
        tilt_deg=float(angle),
        delta_x_um=float(delta[0]),
        delta_y_um=float(delta[1]),
        span_um=float(abs(delta).sum()),
        center_frame=float(q[0] + lo + 1),
        min_frame=float(d.min() + lo + 1),
        max_frame=float(d.max() + lo + 1),
        flat_r=evaluate(flat, full),
        tilted_r=evaluate(q, full),
        quadrant_gains=gains,
        tilt_limit_reached=bool(np.isclose(np.abs(q[1:]), slope_limit).any()),
        leave_one_out_xy_um=np.array(estimates).tolist(),
    )
    # Sweep slope magnitude along the fitted direction without changing the fit.
    # Clip the sweep to angles for which every pixel remains inside the volume.
    magnitude = np.linalg.norm(slopes)
    if magnitude > 1e-9:
        unit = q[1:] / magnitude
        bound = 2 * min(q[0], len(V) - 1 - q[0]) / np.abs(unit).sum()
        limit = min(bound, max(2 * magnitude, np.tan(np.radians(1.5))))
        trial = np.unique(np.r_[np.linspace(-limit, limit, 61), 0.0, magnitude])
        res.tilt_curve = np.array(
            [
                (np.degrees(np.arctan(t)), evaluate([q[0], *(unit * t)], full))
                for t in trial
            ]
        )
    if min(gains) <= 0 or np.max(
        np.linalg.norm(estimates - delta, axis=1)
    ) > 0.5 * np.linalg.norm(delta):
        res.summary["warnings"].append(
            "Tilt sensitive to region. Treat as approximate."
        )
