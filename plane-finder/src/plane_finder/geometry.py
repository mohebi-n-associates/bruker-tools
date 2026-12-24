"""Estimate a fluorescent band's midpoint plane independently of any reference."""

from .quality import stack_flags

from dataclasses import dataclass
import json
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter1d
from matplotlib.figure import Figure
from .plot_style import metrics
from .inputs import read_input
from .uniformity import Field, describe, export_fields


@dataclass
class Geometry:
    summary: dict
    x: np.ndarray
    y: np.ndarray
    valid: np.ndarray
    profiles: np.ndarray
    amplitude: np.ndarray
    first: np.ndarray
    last: np.ndarray
    mid: np.ndarray
    plane: np.ndarray
    thickness: np.ndarray
    depths: np.ndarray
    field: Field | None
    calibration: Field | None = None


def analyze_stack(path, xy=None, step=None, threshold=100, *, retain=False):
    data, pixel, depths = read_input(path, stack=True, xy=xy, step=step, native=True)
    result = measure(data, pixel, depths, threshold)
    result.summary.update(
        stack=str(path),
        quality_flags=stack_flags(data, pixel),
        z_origin="stage" if Path(path).suffix.lower() == ".xml" else "first plane",
    )
    return (result, data) if retain else result


def measure(stack, pixel, depths, threshold=100):
    n, h, w = stack.shape
    if n < 7 or min(h, w) < 16:
        raise ValueError("Slab geometry needs at least 7 planes and a 16 × 16 field.")
    if not np.isfinite(threshold) or threshold < 0:
        raise ValueError("Enter a nonnegative contrast threshold.")
    # Use the actual centers even when the field size is not divisible by 16.
    rows, cols = [np.linspace(0, length, 17, dtype=int) for length in (h, w)]

    def centers(edges):
        return ((edges[1:] + edges[:-1]) - edges[-1]) * pixel / 2

    x, y = np.meshgrid(centers(cols), centers(rows))
    mean = np.empty((n, 16, 16), float)
    for i, (a, b) in enumerate(zip(rows, rows[1:])):
        for j, (c, d) in enumerate(zip(cols, cols[1:])):
            mean[:, i, j] = stack[:, a:b, c:d].mean((1, 2), dtype=float)
    sigma = min(4.0, (n - 1) / 10)
    smooth = gaussian_filter1d(mean, sigma, axis=0)
    amp = np.ptp(smooth, axis=0)
    norm = (smooth - smooth.min(0)) / np.where(amp > 0, amp, 1)
    above = norm >= 0.5
    start = above.argmax(0)
    end = n - 1 - above[::-1].argmax(0)
    valid = (amp > threshold) & (start > 0) & (end < n - 1) & (end > start)
    count = int(valid.sum())
    design = np.column_stack((x[valid], y[valid], np.ones(count)))
    if count < 16 or np.linalg.matrix_rank(design) < 3:
        raise ValueError(
            f"Only {count}/256 usable tiles or insufficient spatial coverage. Check contrast and that the stack spans both sides of the fluorescent band."
        )
    z = depths - depths[0]
    first, last = z[start], z[end]
    mid = (first + last) / 2
    thickness = abs(last - first)

    def fit(values):
        return np.linalg.lstsq(design, values[valid], rcond=None)[0]

    def tilt(coeff):
        return float(np.degrees(np.arctan(np.hypot(*coeff[:2]))))

    coef = fit(mid)
    a, b, c = coef
    plane = a * x + b * y + c
    residual = (mid - plane)[valid]
    var = np.var(mid[valid])
    r2 = float(1 - np.var(residual) / var) if var > 1e-12 else None
    dx, dy = a * w * pixel, b * h * pixel
    warnings = []
    if (
        count < 128
        or np.ptp(x[valid]) < w * pixel * 0.6
        or np.ptp(y[valid]) < h * pixel * 0.6
    ):
        warnings.append("Limited coverage. Corner estimates may be unreliable.")
    multi = int(((above.sum(0) < end - start + 1) & valid).sum())
    if multi > count * 0.1:
        warnings.append("Multiple intensity bands in some tiles. Check the sections.")
    if r2 is not None and r2 < 0.5:
        warnings.append("Weak planar trend. Inspect residuals.")
    summary = dict(
        pixel_um=float(pixel),
        first_z_um=float(depths[0]),
        step_um=float(z[1]),
        planes=n,
        width_um=w * pixel,
        height_um=h * pixel,
        threshold=threshold,
        sigma_frames=sigma,
        valid_tiles=count,
        multiple_band_tiles=multi,
        tilt_deg=tilt(coef),
        first_edge_tilt_deg=tilt(fit(first)),
        last_edge_tilt_deg=tilt(fit(last)),
        horizontal_deg=float(np.degrees(np.arctan(a))),
        vertical_deg=float(np.degrees(np.arctan(b))),
        delta_x_um=float(dx),
        delta_y_um=float(dy),
        corner_span_um=float(abs(dx) + abs(dy)),
        sampled_span_um=float(np.ptp(plane[valid])),
        center_um=float(c),
        mean_thickness_um=float(thickness[valid].mean()),
        r_squared=r2,
        residual_rms_um=float(np.sqrt(np.mean(residual**2))),
        warnings=warnings,
    )
    widths = thickness[valid]
    p10, median, p90 = np.percentile(widths, [10, 50, 90])
    field = describe(amp, x, y, np.outer(np.diff(rows), np.diff(cols)))
    summary.update(
        height_px=h,
        width_px=w,
        field=field.metrics if field else None,
        thickness=dict(
            median_um=float(median),
            sd_um=float(widths.std()),
            cv_percent=float(100 * widths.std() / widths.mean()),
            p10_um=float(p10),
            p90_um=float(p90),
        ),
    )
    if field is None:
        warnings.append("Central signal is zero. Field ratios unavailable.")
    return Geometry(
        summary, x, y, valid, norm, amp, first, last, mid, plane, thickness, z, field
    )


def draw_geometry(fig, r):
    fig.clear()
    s = r.summary
    ink = "#16364b"
    m = r.valid
    r2 = "n/a" if s["r_squared"] is None else f"{s['r_squared']:.2f}"
    metrics(
        fig,
        [
            ("Fluorescence tilt", f"{s['tilt_deg']:.2f}°"),
            ("Sampled ΔZ", f"{s['sampled_span_um']:.1f} µm"),
            ("Corner ΔZ (est.)", f"{s['corner_span_um']:.1f} µm"),
            ("Plane R²", r2),
            ("Band thickness", f"{s['mean_thickness_um']:.1f} µm"),
        ],
    )
    fig.text(
        0.045,
        0.819,
        f"Left → right   {s['horizontal_deg']:+.2f}°  ({s['delta_x_um']:+.1f} µm)        ·        Top → bottom   {s['vertical_deg']:+.2f}°  ({s['delta_y_um']:+.1f} µm)",
        size=10,
        color=ink,
        weight="bold",
    )
    w, h = s["width_um"], s["height_um"]
    maps = [
        (r.mid, "Midpoint Z", "viridis"),
        (r.mid - r.plane, "Residual", "RdBu_r"),
        (r.thickness, "Band thickness", "cividis"),
    ]
    for i, (values, title, cmap) in enumerate(maps):
        ax = fig.add_axes([0.043 + i * 0.324, 0.47, 0.235, 0.291])
        opts = {}
        if i == 1:
            limit = max(0.01, abs(values[m]).max())
            opts = dict(vmin=-limit, vmax=limit)
        im = ax.imshow(
            np.where(m, values, np.nan),
            extent=(-w / 2, w / 2, h / 2, -h / 2),
            cmap=cmap,
            interpolation="nearest",
            **opts,
        )
        ax.set_facecolor("#dae2e8")
        ax.set(xticks=[], yticks=[])
        ax.set_title(title + " (µm)", size=11, color=ink, weight="bold")
        fig.colorbar(
            im, cax=fig.add_axes([0.282 + i * 0.324, 0.47, 0.011, 0.291])
        ).ax.tick_params(labelsize=8)
        if i == 0 and s["sampled_span_um"] > 0.01:
            levels = np.linspace(r.plane[m].min(), r.plane[m].max(), 7)[1:-1]
            lines = ax.contour(
                r.x,
                r.y,
                np.ma.masked_where(~m, r.plane),
                levels,
                colors="white",
                linewidths=1,
            )
            ax.clabel(lines, fmt="%.1f", fontsize=8)
    # Use central strips for XZ and YZ. The third panel pools profiles
    # by projected position along increasing signed Z, as in the pilot plot.
    dz = s["step_um"]

    def section(i, title, profile, position, fit):
        ax = fig.add_axes([0.062 + i * 0.321, 0.145, 0.255, 0.218])
        gap = (position[1] - position[0]) / 2
        ax.imshow(
            profile,
            extent=[
                position[0] - gap,
                position[-1] + gap,
                r.depths[-1] + dz / 2,
                -dz / 2,
            ],
            aspect="auto",
            interpolation="bilinear",
            cmap="magma",
            vmin=0,
            vmax=1,
        )
        ax.plot(position, fit, color="#5bffea", lw=1.7)
        ax.set_title(title, fontsize=10, weight="bold", color=ink)
        ax.set_xlabel("Distance (µm)", size=9)
        if i == 0:
            ax.set_ylabel("Z from first plane (µm)", size=9)
        ax.tick_params(labelsize=8)

    def strip(mask, axis):
        weight = mask.sum(axis)
        return (r.profiles * mask).sum(axis + 1) / np.where(weight, weight, np.nan)

    yy, xx = np.indices(m.shape)
    section(
        0,
        "XZ  ·  left to right",
        strip(m & np.isin(yy, [7, 8]), 0),
        r.x[0],
        r.plane[7:9].mean(0),
    )
    section(
        1,
        "YZ  ·  top to bottom",
        strip(m & np.isin(xx, [7, 8]), 1),
        r.y[:, 0],
        r.plane[:, 7:9].mean(1),
    )
    slope = np.tan(np.radians(s["tilt_deg"]))
    if slope > 1e-9:
        u = (r.plane[m] - s["center_um"]) / slope
        positions = np.linspace(u.min(), u.max(), 32)
        weights = np.exp(-0.5 * ((u[:, None] - positions) / (np.ptp(u) / 30)) ** 2)
        profile = r.profiles[:, m] @ (weights / weights.sum(0))
        section(
            2,
            "Along steepest slope  ·  increasing Z",
            profile,
            positions,
            s["center_um"] + positions * slope,
        )
    else:
        fig.text(0.72, 0.26, "No resolved tilt direction", color=ink)
    fig.text(
        0.045,
        0.435,
        f"{s['valid_tiles']} / 256 tiles included    ·    Gray = excluded    ·    Residual RMS {s['residual_rms_um']:.1f} µm",
        color=ink,
        fontsize=10,
    )
    fig.text(
        0.045,
        0.042,
        "Normalized fluorescence. Cyan lines show the fitted midpoint. Z is relative to the first plane and vertically exaggerated.",
        fontsize=9,
        color=ink,
    )
    fig.text(0.045, 0.01, " ".join(s["warnings"]), color="#a24514", size=8, wrap=True)


def export_geometry(r, path):
    path = Path(path)
    path.mkdir(parents=True)
    (path / "geometry.json").write_text(
        json.dumps(r.summary, indent=2, allow_nan=False), encoding="utf8"
    )
    values = [r.first, r.last, r.mid, r.plane, r.mid - r.plane, r.thickness]
    table = np.column_stack(
        [
            v.ravel()
            for v in [r.x, r.y, r.valid, r.amplitude]
            + [np.where(r.valid, v, np.nan) for v in values]
        ]
    )
    np.savetxt(
        path / "tiles.csv",
        table,
        delimiter=",",
        fmt="%.8g",
        header="x_um,y_um,valid,contrast,first_um,last_um,mid_um,fit_um,residual_um,thickness_um",
        comments="",
    )
    fig = Figure(figsize=(12, 8))
    draw_geometry(fig, r)
    fig.savefig(path / "geometry.png", dpi=165)
    export_fields(r, path)
