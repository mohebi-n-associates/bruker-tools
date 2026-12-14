"""Stack-only measurements. All array indices here are zero-based."""

from dataclasses import dataclass
import cv2
import numpy as np
from scipy.ndimage import map_coordinates, maximum_filter
from .geometry import Geometry, measure
from .inputs import read_input


def choose(scores, threshold, count):
    """Maximize union, breaking ties by mean best signal, then acquisition order."""
    hits = scores >= threshold
    n = len(scores)
    if not 1 <= count <= n or not 0 < threshold <= 1:
        raise ValueError("Check plane count and coverage threshold.")

    def best(values, eligible):
        counts = (values >= threshold).sum(1)
        ids = np.flatnonzero(eligible & (counts == counts[eligible].max()))
        return int(ids[values[ids].mean(1).argmax()])

    single = best(scores, np.ones(n, bool))
    if count == 1:
        return single, [single]
    # Evaluate only the upper triangle, retaining O(frames × tiles) storage.
    top = (-1, -1)
    for i in range(n - 1):
        union = (hits[i] | hits[i + 1 :]).sum(1)
        if union.max() < top[0]:
            continue
        ids = np.flatnonzero(union == union.max()) + i + 1
        averages = np.maximum(scores[i], scores[ids]).mean(1)
        key = (union.max(), averages.max())
        if key > top:
            top = key
            selected = [i, int(ids[averages.argmax()])]
    while len(selected) < count:
        values = np.maximum(scores, scores[selected].max(0))
        eligible = np.ones(n, bool)
        eligible[selected] = False
        selected.append(best(values, eligible))
    return single, sorted(selected)


def surface_errors(g):
    """Hold out contiguous blocks to assess whether curvature generalizes."""
    y, x = np.indices(g.valid.shape)
    block = (4 * (y // 4) + x // 4)[g.valid]
    u, v = g.x[g.valid], g.y[g.valid]
    z = g.mid[g.valid]
    design = np.column_stack((np.ones_like(u), u, v, u * u, v * v, u * v))
    errors = []
    for k in (3, 6):
        pred = np.empty_like(z)
        for b in np.unique(block):
            train = block != b
            coef, _, rank, _ = np.linalg.lstsq(design[train, :k], z[train], rcond=None)
            if rank < k:
                return None
            pred[~train] = design[~train, :k] @ coef
        errors.append(float(np.mean((pred - z) ** 2) ** 0.5))
    return errors


def blur(a, sigma):
    return cv2.GaussianBlur(a, (0, 0), sigma)


def landmarks(projection, pixel):
    # Dark elongated valleys have positive transverse curvature and a weak
    # longitudinal derivative. Retain the strongest scale at each pixel.
    response = np.zeros_like(projection)
    for sigma in (max(1, 4 / pixel), max(1, 10 / pixel)):
        a = blur(projection, sigma)
        xx, yy, xy = [
            cv2.Sobel(a, cv2.CV_32F, i, j) for i, j in ((2, 0), (0, 2), (1, 1))
        ]
        diff = np.hypot(xx - yy, 2 * xy)
        strong, weak = (xx + yy + diff) / 2, (xx + yy - diff) / 2
        response = np.maximum(response, (strong - 2 * abs(weak)) * sigma**2)
    return response


def translation(a, b):
    """Return apparent shift of b relative to a, and phase peak response."""
    h, w = a.shape
    window = cv2.createHanningWindow((w, h), cv2.CV_32F)
    (x, y), r = cv2.phaseCorrelate(a - blur(a, 4), b - blur(b, 4), window)
    if not np.isfinite([x, y, r]).all() or r < 0.1 or abs(x) > w / 4 or abs(y) > h / 4:
        return np.nan, np.nan, 0.0
    return x, y, r


def spots(image, sigma, cutoff):
    band = blur(image, sigma) - blur(image, 2 * sigma)
    radius = max(1, round(1.5 * sigma))
    mask = (band > cutoff) & (band == maximum_filter(band, 2 * radius + 1))
    mask[:radius] = mask[-radius:] = False
    mask[:, :radius] = mask[:, -radius:] = False
    # Count a flat-topped maximum once even for saturated images.
    _, _, _, centers = cv2.connectedComponentsWithStats(mask.astype("uint8"))
    return np.rint(centers[1:, ::-1]).astype(int)


@dataclass
class Scan:
    geometry: Geometry
    stack: np.ndarray
    projection: np.ndarray
    ridges: np.ndarray
    curves: dict
    detections: list
    summary: dict


def analyze(g, raw, diameter=12, ceiling=0):
    s = g.summary
    pixel = s["pixel_um"]
    if not np.isfinite([diameter, ceiling]).all() or diameter <= 0 or ceiling < 0:
        raise ValueError("Check diameter and detector ceiling.")
    if not ceiling and raw.dtype.kind in "iu":
        ceiling = int(np.iinfo(raw.dtype).max)
    stack = raw.astype("f", copy=False)
    n, h, w = stack.shape
    sigma = max(0.7, diameter / (4 * pixel))
    if max(sigma, 10 / pixel) > min(h, w) / 2:
        raise ValueError("Check pixel size and spot diameter against the field size.")
    projection = stack.mean(0)
    # Fixed cutoff for all frames, including the virtual reconstruction.
    sample = np.stack(
        [
            (blur(a, sigma) - blur(a, 2 * sigma))[::4, ::4]
            for a in stack[:: max(1, n // 40)]
        ]
    )
    cutoff = max(0.0, float(np.percentile(sample, 99.7)))
    detections = []
    rows = []
    for i, a in enumerate(stack):
        points = spots(a, sigma, cutoff)
        detections.append(points)
        smooth = blur(a, 1)
        detail = cv2.Laplacian(smooth, cv2.CV_32F).std()
        residual = a - smooth
        noise = np.median(abs(residual - np.median(residual))) * 1.4826
        stripe = max(residual.mean(0).std(), residual.mean(1).std())
        dx, dy, r = translation(stack[i - 1], a) if i else (np.nan, np.nan, 0)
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
    # Never integrate a rejected step. Restart at zero after each gap.
    for axis in "xy":
        steps = curves[f"d{axis}_um"]
        track = np.zeros(n)
        for i in range(1, n):
            track[i] = track[i - 1] + steps[i] if np.isfinite(steps[i]) else 0
        track[~np.isfinite(steps)] = np.nan
        track[0] = 0
        curves[f"track_{axis}_um"] = track
    signal = curves["mean"]
    peak = int(signal.argmax())
    # Decay along acquisition order, using the post-peak half-height interval.
    tail = signal[peak:] - signal.min()
    end = next((j for j, v in enumerate(tail) if v < tail[0] / 2), len(tail))
    slope = None
    if end >= 4 and tail[0] > 0 and end < len(tail):
        slope = float(
            np.polyfit(
                abs(g.depths[peak : peak + end] - g.depths[peak]), np.log(tail[:end]), 1
            )[0]
        )
    clipped = (g.profiles[[0, -1]] >= 0.5).any(0) & (g.amplitude > s["threshold"])
    summary = dict(
        diameter_um=diameter,
        sigma_px=sigma,
        cutoff=cutoff,
        ceiling=ceiling or None,
        boundary_tiles=int(clipped.sum()),
        surface_cv_um=surface_errors(g),
        decay_log_per_um=slope,
        decay_frames=[peak + 1, peak + end] if slope is not None else None,
    )
    return Scan(
        g, stack, projection, landmarks(projection, pixel), curves, detections, summary
    )


def reslice_scores(g, slope):
    scores = g.profiles[:, g.valid]
    s = g.summary
    # Search all integer center frames along the fitted slope. Out-of-stack
    # tiles fail coverage and stay in the denominator.
    offset = slope * (g.plane[g.valid] - s["center_um"]) / s["step_um"]
    frames = np.arange(len(scores))[:, None] + offset
    virtual = map_coordinates(
        scores, [frames, np.broadcast_to(np.arange(len(offset)), frames.shape)], order=1
    )
    return virtual


def plan(scan, threshold=0.9, count=2, slope=1.0):
    g = scan.geometry
    s = g.summary
    scores = g.profiles[:, g.valid]
    single, ids = choose(scores, threshold, count)
    selected = scores[ids]
    assignment = np.full(g.valid.shape, np.nan)
    assignment[g.valid] = np.where(
        selected.max(0) >= threshold, selected.argmax(0) + 1, 0
    )
    virtual = reslice_scores(g, slope)
    center = choose(virtual, threshold, 1)[0]
    _, h, w = scan.stack.shape
    y, x = np.indices((h, w), dtype=float)
    z = (
        center
        + slope
        * (
            ((x + 0.5) / w - 0.5) * s["delta_x_um"]
            + ((y + 0.5) / h - 0.5) * s["delta_y_um"]
        )
        / s["step_um"]
    )
    image = map_coordinates(scan.stack, [z, y, x], order=1, cval=np.nan)
    valid = np.isfinite(image)
    # Avoid introducing artificial detections at missing-data boundaries.
    radius = int(np.ceil(8 * scan.summary["sigma_px"]))
    common = cv2.erode(
        valid.astype("uint8"), np.ones((2 * radius + 1,) * 2, "uint8")
    ).astype(bool)
    points = spots(
        np.nan_to_num(image), scan.summary["sigma_px"], scan.summary["cutoff"]
    )

    def visible(p):
        return p[common[tuple(p.T)]]

    info = dict(
        slope_fraction=slope,
        angle_deg=float(
            np.degrees(np.arctan(slope * np.tan(np.radians(s["tilt_deg"]))))
        ),
        threshold=threshold,
        frames=[i + 1 for i in ids],
        z_um=(s["first_z_um"] + g.depths[ids]).tolist(),
        single=single + 1,
        coverage=float((selected.max(0) >= threshold).mean()),
        single_coverage=float((scores[single] >= threshold).mean()),
        virtual_center=center + 1,
        virtual_coverage=float((virtual[center] >= threshold).mean()),
        common_fraction=float(common.mean()),
        flat_spots=len(visible(scan.detections[single])),
        virtual_spots=len(visible(points)),
    )
    return info, assignment, image, (virtual >= threshold).mean(1)


def compare(scan, path, xy=None, step=None):
    g = scan.geometry
    s = g.summary
    raw, pixel, z = read_input(path, True, xy, step)
    if raw.shape[1:] != scan.stack.shape[1:] or not np.isclose(pixel, s["pixel_um"]):
        raise ValueError("Repeat stack needs the same image dimensions and µm/pixel.")
    other = measure(raw, pixel, z, s["threshold"])
    dx, dy, r = translation(scan.projection, raw.mean(0))
    if not r:
        raise ValueError("No reliable XY translation. Check the field and orientation.")

    # Ignore sub-0.05 pixel jitter to avoid dropping entire boundary rows.
    dx, dy = [0.0 if abs(v) < 0.05 else v for v in (dx, dy)]

    # Interpolate repeat tile coordinates at the displaced reference centers.
    def index(axis, delta):
        return np.interp(
            axis + delta * pixel, axis, np.arange(len(axis)), left=-1, right=-1
        )

    coords = np.meshgrid(index(g.y[:, 0], dy), index(g.x[0], dx), indexing="ij")

    def aligned(values):
        data = np.where(other.valid, values, 0.0)
        return map_coordinates(data, coords, order=1)

    mask = g.valid & (aligned(np.ones_like(g.mid)) > 0.99999)
    if mask.sum() < 16:
        raise ValueError("Too few overlapping usable tiles.")
    diff = np.where(mask, aligned(other.mid) - g.mid, np.nan)
    offset = np.nanmedian(diff)
    change = diff - offset
    width = np.where(mask, aligned(other.thickness) - g.thickness, np.nan)
    # Preserve normalized repeat profiles on the original tile grid so a
    # threshold change can update the paired measurements without reloading.
    profiles = np.stack([aligned(p)[mask] for p in other.profiles])
    return (
        dict(
            path=str(path),
            warnings=other.summary["warnings"],
            dx_um=dx * pixel,
            dy_um=dy * pixel,
            response=r,
            relative_z_offset_um=float(offset),
            common_tiles=int(mask.sum()),
            step_um=float(z[1] - z[0]),
            rms_um=float(np.nanmean(change**2) ** 0.5),
            median_width_change_um=float(np.nanmedian(width)),
        ),
        change,
        width,
        profiles,
    )
