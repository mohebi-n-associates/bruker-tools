"""Predict candidate visibility from previous-session masks in an aligned stack."""

from dataclasses import dataclass
from pathlib import Path
import numpy as np
import cv2
from scipy.ndimage import map_coordinates
from .match import band, match, Result
from .inputs import read_input
from .reference import Reference


@dataclass
class Recovery:
    ref: Reference
    registration: Result
    rows: list
    scores: np.ndarray
    contrast: np.ndarray
    visible: np.ndarray
    masks: list
    virtual: np.ndarray
    summary: dict


def project(ref, i, r):
    """Nearest-neighbor binary mask on the rescaled reference crop."""
    y, x = ref.pixels(i)
    scale = r.summary["scale"]
    left, top = r.origin
    h, w = r.ref.shape

    def axis(v, start):
        a, b = (
            np.ceil(np.array([v.min(), v.max() + 1]) * scale - 0.5).astype(int) - start
        )
        return a, b

    x0, x1 = axis(x, left)
    y0, y1 = axis(y, top)
    if x0 < 6 or y0 < 6 or x1 > w - 6 or y1 > h - 6 or x1 <= x0 or y1 <= y0:
        return None
    yy, xx = np.mgrid[y0 - 4 : y1 + 4, x0 - 4 : x1 + 4]
    src_y = np.floor((yy + top + 0.5) / scale).astype(int)
    src_x = np.floor((xx + left + 0.5) / scale).astype(int)
    stride = ref.mean.shape[1]
    mask = np.isin(src_y * stride + src_x, y * stride + x, kind="sort")
    if mask.sum() < 4:
        return None
    return yy, xx, mask


def tilted_choice(visible, score, xy, shape):
    """Bounded search over planar Z gradients, maximizing visible ROI count."""
    h, w = shape
    n, m = visible.shape
    u, v = (xy / np.array([w - 1, h - 1]) - 0.5).T
    limit = min(12, (n - 1) // 2)
    slopes = [(0, 0)]
    if m >= 6 and np.linalg.matrix_rank(np.c_[u, v, np.ones(m)]) == 3:
        grid = np.unique(np.rint(np.linspace(-limit, limit, 9)).astype(int))
        slopes += sorted(
            ((int(a), int(b)) for a in grid for b in grid if a or b),
            key=lambda p: p[0] ** 2 + p[1] ** 2,
        )
    best = (-1, -np.inf)
    for a, b in slopes:
        pad = (abs(a) + abs(b) + 1) // 2
        centers = np.arange(pad, n - pad)
        if not len(centers):
            continue
        index = centers[:, None] + np.rint(a * u + b * v).astype(int)
        counts = visible[index, np.arange(m)].sum(1)
        if counts.max() < best[0]:
            continue
        ids = np.flatnonzero(counts == counts.max())
        means = score[index[ids], np.arange(m)].mean(1)
        key = int(counts.max()), float(means.max())
        if key > best:
            best = key
            choice = int(centers[ids[means.argmax()]]), a, b
    return choice, best[0]


def recover(
    ref, path, xy=None, step=None, mode="All cells", ids="", curated=False, minimum=0.45
):
    selection = ref.select(mode, ids, curated)
    stack, pixel, z = read_input(path, True, xy, step)
    r = match(ref.mean, ref.pixel_um, stack, pixel, z, False)
    aligned = np.stack([r.image(k) for k in range(len(z))])
    base = band(r.ref)
    filtered = np.stack([band(a) for a in aligned])
    peak = r.summary["structural_frame"] - 1
    target = filtered[max(0, peak - 1) : peak + 2].mean(0)
    rows, masks, scores, contrast = [], [], [], []
    excluded = []
    for i in selection:
        region = project(ref, i, r)
        if region is None:
            excluded.append(int(ref.ids[i]))
            continue
        yy, xx, mask = region
        template = base[yy, xx]
        template = template - template.mean()
        norm = np.linalg.norm(template)
        if norm < 1e-6:
            excluded.append(int(ref.ids[i]))
            continue
        window = target[yy.min() - 2 : yy.max() + 3, xx.min() - 2 : xx.max() + 3]
        surface = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
        dy, dx = np.unravel_index(surface.argmax(), surface.shape)
        dy, dx = int(dy) - 2, int(dx) - 2
        if surface.max() - surface[2, 2] < 0.03 or surface.max() < minimum:
            dx = dy = 0
        yy, xx = yy + dy, xx + dx
        local = filtered[:, yy, xx]
        local -= local.mean((1, 2), keepdims=True)
        score = (local * template).sum((1, 2)) / np.maximum(
            1e-9, norm * np.sqrt((local**2).sum((1, 2)))
        )
        raw = aligned[:, yy, xx]
        outer = cv2.dilate(mask.astype("uint8"), np.ones((3, 3), "uint8")) == 0
        delta = (raw[:, mask].mean(1) - raw[:, outer].mean(1)) / np.maximum(
            raw.std((1, 2)), 1e-6
        )
        hit = (score >= minimum) & (delta >= 0.2)
        k = (
            int(np.where(hit, score, -np.inf).argmax())
            if hit.any()
            else int(score.argmax())
        )
        lo = hi = k
        while lo and hit[lo - 1]:
            lo -= 1
        while hi < len(z) - 1 and hit[hi + 1]:
            hi += 1
        center = [float(xx[mask].mean()), float(yy[mask].mean())]
        sx, sy = r.matrix @ np.r_[center, 1]
        distant = abs(z - z[k]) >= 5
        margin = float(score[k] - score[distant].max()) if distant.any() else None
        confidence = (
            "No pass"
            if not hit.any()
            else (
                "Distinct"
                if score[k] >= 0.65
                and margin is not None
                and margin >= 0.1
                and lo > 0
                and hi < len(z) - 1
                and not r.summary["warnings"]
                else "Review"
            )
        )
        rows.append(
            dict(
                suite2p_id=int(ref.ids[i]),
                cell_id=int(ref.cell_ids[i]),
                probability=float(ref.probability[i]),
                activity=float(ref.activity[i]),
                x_px=center[0],
                y_px=center[1],
                stack_x_px=float(sx),
                stack_y_px=float(sy),
                dx_um=dx * pixel,
                dy_um=dy * pixel,
                best_frame=k + 1 if hit.any() else None,
                z_um=float(z[k]) if hit.any() else None,
                first_frame=lo + 1 if hit.any() else None,
                last_frame=hi + 1 if hit.any() else None,
                span_um=float(abs(z[hi] - z[lo])) if hit.any() else None,
                local_r=float(score[k]),
                contrast=float(delta[k]),
                confidence=confidence,
                margin_r=margin,
            )
        )
        masks.append((yy[mask], xx[mask]))
        scores.append(score)
        contrast.append(delta)
    if not rows:
        raise ValueError(
            "No selected masks have enough texture and overlap. Check scale, IDs and field."
        )
    scores = np.array(scores).T
    contrast = np.array(contrast).T
    visible = (scores >= minimum) & (contrast >= 0.2)
    counts = visible.sum(1)
    tied = np.flatnonzero(counts == counts.max())
    k = int(tied[scores[tied].mean(1).argmax()])
    warnings = list(r.summary["warnings"])
    if not counts.max():
        raise ValueError(
            "No selected masks pass both visibility checks. Verify alignment and signal."
        )
    if k in (0, len(z) - 1):
        warnings.append("ROI optimum at stack boundary.")
    if len(tied) > 1:
        warnings.append(f"{len(tied)} frames tied for highest count.")
    near = counts >= 0.98 * counts[k]
    left = right = k
    while left and near[left - 1]:
        left -= 1
    while right + 1 < len(counts) and near[right + 1]:
        right += 1
    coords = np.array([(row["x_px"], row["y_px"]) for row in rows])
    (center, a, b), predicted = tilted_choice(visible, scores, coords, r.ref.shape)
    if len(rows) < 6 or np.linalg.matrix_rank(np.c_[coords, np.ones(len(coords))]) < 3:
        warnings.append("Limited spatial support. Only flat planes evaluated.")
    elif max(abs(a), abs(b)) == min(12, (len(z) - 1) // 2):
        warnings.append("Virtual slope reaches search limit.")
    h, w = r.ref.shape
    y, x = np.indices((h, w))
    depth = center + a * (x / (w - 1) - 0.5) + b * (y / (h - 1) - 0.5)
    virtual = map_coordinates(aligned, [depth, y, x], order=1)
    for j, row in enumerate(rows):
        row.update(
            visible_at_choice=bool(visible[k, j]),
            virtual_frame=int(
                center
                + np.rint(
                    a * (row["x_px"] / (w - 1) - 0.5)
                    + b * (row["y_px"] / (h - 1) - 0.5)
                )
            )
            + 1,
        )
    dz = float(z[1] - z[0])
    summary = dict(
        version="0.7.0",
        source=ref.source,
        stack=str(path),
        group=mode,
        activity_source=ref.activity_source,
        selected=len(selection),
        assessed=len(rows),
        excluded_suite2p_ids=excluded,
        minimum_r=minimum,
        minimum_contrast=0.2,
        frame=k + 1,
        z_um=float(z[k]),
        z_origin="stage" if Path(path).suffix.lower() == ".xml" else "first frame",
        near_peak_frames=[left + 1, right + 1],
        candidates=int(counts[k]),
        global_frame=r.summary["intensity_frame"],
        global_candidates=int(counts[r.summary["intensity_frame"] - 1]),
        virtual_center=center + 1,
        virtual_dx_um=a * dz,
        virtual_dy_um=b * dz,
        virtual_candidates=predicted,
        angle_deg=float(
            np.degrees(np.arctan(np.hypot(a * dz / (w - 1), b * dz / (h - 1)) / pixel))
        ),
        warnings=warnings,
    )
    return Recovery(ref, r, rows, scores, contrast, visible, masks, virtual, summary)
