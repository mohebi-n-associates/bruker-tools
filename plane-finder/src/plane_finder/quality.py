"""Acquired-frame quality checks shared across stack analyses."""

import cv2
import numpy as np
from scipy.ndimage import maximum_filter


def blur(a, sigma):
    return cv2.GaussianBlur(a, (0, 0), sigma)


def translation(a, b):
    """Return apparent shift of b relative to a, and phase peak response."""
    h, w = a.shape
    window = cv2.createHanningWindow((w, h), cv2.CV_32F)
    (x, y), r = cv2.phaseCorrelate(a - blur(a, 4), b - blur(b, 4), window)
    if not np.isfinite([x, y, r]).all() or r < 0.1 or abs(x) > w / 4 or abs(y) > h / 4:
        return np.nan, np.nan, 0.0
    return x, y, r


def bandpass(image, sigma):
    a = image.astype("f", copy=False)
    return blur(a, sigma) - blur(a, 2 * sigma)


def spots(image, sigma, cutoff):
    band = bandpass(image, sigma)
    radius = max(1, round(1.5 * sigma))
    mask = (band > cutoff) & (band == maximum_filter(band, 2 * radius + 1))
    mask[:radius] = mask[-radius:] = False
    mask[:, :radius] = mask[:, -radius:] = False
    # Count a flat-topped maximum once even for saturated images.
    _, _, _, centers = cv2.connectedComponentsWithStats(mask.astype("uint8"))
    return np.rint(centers[1:, ::-1]).astype(int)


def stack_flags(stack, pixel):
    if len(stack) < 5 or min(stack.shape[1:]) < max(4, 20 / pixel):
        return []
    return frame_metrics(stack, pixel, screen_only=True)[-1]


def frame_metrics(stack, pixel, diameter=12, ceiling=0, *, screen_only=False):
    n, h, w = stack.shape
    sigma = max(0.7, diameter / (4 * pixel))
    if max(sigma, 10 / pixel) > min(h, w) / 2:
        raise ValueError("Check pixel size and spot diameter against the field size.")
    # Fixed cutoff for all frames, including the virtual reconstruction.
    sample = np.stack(
        [bandpass(frame, sigma)[::4, ::4] for frame in stack[:: max(1, n // 40)]]
    )
    cutoff = max(0.0, float(np.percentile(sample, 99.7)))
    detections = []
    rows = []
    for i, a in enumerate(stack):
        a = a.astype("f", copy=False)
        points = spots(a, sigma, cutoff)
        detections.append(points)
        smooth = blur(a, 1)
        detail = cv2.Laplacian(smooth, cv2.CV_32F).std()
        noise = stripe = np.nan
        if not screen_only:
            residual = a - smooth
            noise = np.median(abs(residual - np.median(residual))) * 1.4826
            stripe = max(residual.mean(0).std(), residual.mean(1).std())
        dx, dy, r = (
            translation(stack[i - 1].astype("f", copy=False), a)
            if i
            else (np.nan, np.nan, 0)
        )
        rows.append(
            [
                a.mean(),
                detail,
                len(points),
                len(points) * 1e6 / (w * h * pixel**2),
                noise,
                stripe,
                100 * np.mean(a >= ceiling) if ceiling else np.nan,
                dx * pixel,
                dy * pixel,
                r,
            ]
        )
    names = "mean sharpness spots spots_per_mm2 noise stripe ceiling_pct dx_um dy_um response".split()
    curves = dict(zip(names, np.array(rows).T))
    flags = flag_frames(curves, pixel)
    curves["review"] = np.isin(np.arange(1, n + 1), [f["frame"] for f in flags]).astype(
        int
    )
    return curves, detections, sigma, cutoff, flags


def flag_frames(curves, pixel):
    """Screen for short dips with recovery on both sides, plus unusual XY steps."""
    detail, counts = curves["sharpness"], curves["spots"]
    shift = np.hypot(curves["dx_um"], curves["dy_um"]) / pixel
    flags = []
    for i in range(len(detail)):
        reasons = []
        left = slice(max(0, i - 6), i)
        right = slice(i + 1, i + 7)
        if 2 <= i < len(detail) - 2:
            # Second highest on each side resists isolated bright outliers.
            def baseline(values):
                return min(np.partition(values[side], -2)[-2] for side in (left, right))

            sharp, count = baseline(detail), baseline(counts)
            if sharp > 0 and detail[i] < 0.90 * sharp:
                if count >= 10 and counts[i] <= 0.85 * count:
                    reasons.append("detail and spot count dip")
                elif detail[i] < 0.65 * sharp:
                    reasons.append("severe detail dip")
        if np.isfinite(shift[i]) and shift[i] >= 1.5:
            nearby = np.r_[shift[left], shift[right]]
            nearby = nearby[np.isfinite(nearby)]
            if len(nearby) >= 3 and shift[i] > 4 * np.median(nearby):
                reasons.append("unusual XY step")
        if reasons:
            flags.append(dict(frame=i + 1, reasons=reasons))
    return flags


def ranges(flags):
    groups = []
    for flag in flags:
        frame = flag["frame"]
        if groups and groups[-1][1] == frame - 1:
            groups[-1][1] = frame
        else:
            groups.append([frame, frame])
    return groups


def review_note(flags):
    if not flags:
        return ""
    parts = []
    for reason in sorted({why for f in flags for why in f["reasons"]}):
        groups = ranges([f for f in flags if reason in f["reasons"]])
        spans = ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in groups[:4])
        if len(groups) > 4:
            spans += f" (+{len(groups)-4} ranges)"
        parts.append(f"{spans} ({reason})")
    return "Review frames " + " · ".join(parts) + "."
