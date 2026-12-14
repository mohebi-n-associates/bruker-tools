"""Descriptive tissue brightness and independent flat-field measurements."""

from dataclasses import dataclass
import xml.etree.ElementTree as ET

import numpy as np
import tifffile
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from .plot_style import metrics, style_axes
from .inputs import ome_size


@dataclass
class Field:
    percent: np.ndarray
    profiles: dict
    metrics: dict


def describe(signal, x, y, area):
    """Use all tiles, including dim edges excluded from the geometry fit."""
    center = float(np.median(signal[6:10, 6:10]))
    if center <= 0:
        return None
    pct = signal * 100.0 / center
    border = np.ones((16, 16), bool)
    border[2:-2, 2:-2] = False
    dx = float(np.average(x, weights=signal * area))
    dy = float(np.average(y, weights=signal * area))
    metrics = dict(
        center_signal=center,
        edge_percent=float(np.median(pct[border])),
        left_percent=float(np.median(pct[:, :2])),
        right_percent=float(np.median(pct[:, -2:])),
        top_percent=float(np.median(pct[:2])),
        bottom_percent=float(np.median(pct[-2:])),
        cv_percent=float(100 * signal.std() / signal.mean()),
        centroid_x_um=dx,
        centroid_y_um=dy,
        centroid_offset_um=float(np.hypot(dx, dy)),
    )
    radius = np.hypot(x, y)
    groups = np.minimum((radius / radius.max() * 10).astype(int), 9)
    radial = np.array(
        [
            (radius[groups == i].mean(), np.median(pct[groups == i]))
            for i in np.unique(groups)
        ]
    )
    profiles = {
        "Horizontal": np.c_[x[0], np.median(pct, axis=0)],
        "Vertical": np.c_[y[:, 0], np.median(pct, axis=1)],
        "Radial": radial,
    }
    return Field(pct, profiles, metrics)


def add_calibration(r, path):
    """Accept one matched, background-subtracted, homogeneous reference."""
    s = r.summary
    with tifffile.TiffFile(path) as tif:
        if len(tif.pages) != 1 or tif.pages[0].samplesperpixel != 1:
            raise ValueError("Choose a single grayscale calibration image.")
        pixels = (
            ET.fromstring(tif.ome_metadata).find(".//{*}Pixels")
            if tif.ome_metadata
            else None
        )
        for axis in "XY":
            value = ome_size(pixels, axis) if pixels is not None else None
            if value is not None and not np.isclose(value, s["pixel_um"], rtol=0.001):
                raise ValueError("Calibration pixel size differs from the stack.")
        frame = tif.pages[0].asarray()
    if frame.shape != (s["height_px"], s["width_px"]):
        raise ValueError("Calibration and stack dimensions must match.")
    if not np.isfinite(frame).all():
        raise ValueError("Invalid calibration intensity.")
    if frame.dtype.kind == "u" and frame.max() == np.iinfo(frame.dtype).max:
        raise ValueError(
            "Calibration contains saturated pixels. Use an unsaturated reference."
        )
    rows, cols = [np.linspace(0, n, 17, dtype=int) for n in frame.shape]
    signal = np.array(
        [
            [frame[a:b, c:d].mean(dtype=float) for c, d in zip(cols, cols[1:])]
            for a, b in zip(rows, rows[1:])
        ]
    )
    if signal.min() <= 0:
        raise ValueError("Calibration needs positive mean signal in every tile.")
    field = describe(signal, r.x, r.y, np.outer(np.diff(rows), np.diff(cols)))
    r.calibration = field
    s["calibration"] = dict(path=str(path), **field.metrics)


def draw_field(fig, r, calibration=False):
    fig.clear()
    f = r.calibration if calibration else r.field
    ink, teal, orange = "#16364b", "#007975", "#c45721"
    s = r.summary
    title = "Calibration response" if calibration else "Tissue brightness"
    if f is None:
        fig.text(
            0.05,
            0.8,
            "No signal in the central tiles. Relative brightness is undefined.",
        )
        return
    v = f.metrics
    metrics(
        fig,
        [
            ("Border / center", f"{v['edge_percent']:.1f}%"),
            ("Field CV", f"{v['cv_percent']:.1f}%"),
            ("Centroid X", f"{v['centroid_x_um']:+.1f} µm"),
            ("Centroid Y", f"{v['centroid_y_um']:+.1f} µm"),
            ("Offset", f"{v['centroid_offset_um']:.1f} µm"),
        ],
    )
    fig.text(
        0.05,
        0.819,
        f"{title}     ·     Top {v['top_percent']:.1f}%      Bottom {v['bottom_percent']:.1f}%      Left {v['left_percent']:.1f}%      Right {v['right_percent']:.1f}%",
        size=10,
        color=ink,
        weight="bold",
    )
    ax = fig.add_axes([0.03, 0.163, 0.374, 0.59])
    w, h = s["width_um"], s["height_um"]
    im = ax.imshow(
        f.percent,
        extent=(-w / 2, w / 2, h / 2, -h / 2),
        vmin=0,
        vmax=max(100, f.percent.max()),
        cmap="magma",
        interpolation="nearest",
    )
    ax.set(xticks=[], yticks=[])
    ax.set_title("Signal relative to center (%)", weight="bold", size=11, color=ink)
    for fraction, ls in [(0.25, "-"), (0.75, "--")]:
        ax.add_patch(
            Rectangle(
                (-fraction * w / 2, -fraction * h / 2),
                fraction * w,
                fraction * h,
                fill=False,
                ls=ls,
                lw=1.4,
                ec="white",
            )
        )
    ax.plot(
        v["centroid_x_um"], v["centroid_y_um"], marker="+", color="cyan", ms=14, mew=2
    )
    fig.colorbar(im, cax=fig.add_axes([0.415, 0.214, 0.012, 0.515])).ax.tick_params(
        labelsize=8
    )
    for j, title in enumerate(["Horizontal", "Vertical", "Radial", "Band thickness"]):
        ax = fig.add_axes(
            [0.544 + 0.238 * (j % 2), 0.552 - 0.36 * (j // 2), 0.184, 0.19]
        )
        ax.tick_params(labelsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        style_axes(ax)
        if j < 3:
            x, y = f.profiles[title].T
            ax.fill_between(x, 0, y, color=teal, alpha=0.09)
            ax.plot(x, y, "o-", c=teal, ms=4, mec="white", mew=0.6, lw=1.8)
            ax.axhline(100, color="#8e9ca6", lw=0.9, ls=":")
            ax.set_ylim(bottom=0)
            ax.set_ylabel("Median (%)", size=9)
            ax.set_xlabel(
                ["X (µm) → right", "Y (µm) → bottom", "Radius (µm)"][j], size=9
            )
        else:
            vals = r.thickness[r.valid]
            ax.hist(vals, bins="auto", color=teal, rwidth=0.92)
            ax.axvline(np.median(vals), color=orange, lw=2)
            ax.set_ylabel("Tiles", size=9)
            ax.set_xlabel("Fluorescent width (µm)", size=9)
            title = "Fluorescent band width"
        ax.set_title(title, weight="bold", size=11, color=ink)
    fig.text(
        0.05,
        0.11,
        "Solid box = center     ·     Outside dashed box = border     ·     Cyan + = brightness centroid     ·     Orange = median thickness",
        size=9,
        color=ink,
    )
    t = s["thickness"]
    fig.text(
        0.05,
        0.061,
        f"Fluorescent band   {s['mean_thickness_um']:.1f} ± {t['sd_um']:.1f} µm (mean ± SD)     ·     Median {t['median_um']:.1f} µm     ·     P10–P90 {t['p10_um']:.1f}–{t['p90_um']:.1f} µm     ·     CV {t['cv_percent']:.1f}%",
        weight="bold",
        size=9,
        color=ink,
    )
    note = (
        "Calibration measures combined optical response. Tissue values are unchanged."
        if calibration
        else "Tissue contrast includes labeling, attenuation and optical effects. Use a uniform reference to assess the imaging system."
    )
    fig.text(0.05, 0.018, note, color="#995011", size=9)


def export_fields(r, path):
    for name, f in [("field", r.field), ("calibration", r.calibration)]:
        if f is None:
            continue
        fig = Figure(figsize=(12, 8))
        draw_field(fig, r, name == "calibration")
        fig.savefig(path / (name + ".png"), dpi=165)
        columns = [r.x.ravel(), r.y.ravel(), f.percent.ravel()]
        header = "x_um,y_um,percent_of_center"
        if name == "calibration":
            columns.append(100 / f.percent.ravel())
            header += ",inverse_gain"
        np.savetxt(
            path / (name + ".csv"),
            np.column_stack(columns),
            delimiter=",",
            header=header,
            comments="",
            fmt="%.9g",
        )
        with (path / (name + "-profiles.csv")).open("w", encoding="utf8") as stream:
            stream.write("profile,position_um,median_percent\n")
            for profile, points in f.profiles.items():
                for x, y in points:
                    stream.write(f"{profile},{x:.9g},{y:.9g}\n")
