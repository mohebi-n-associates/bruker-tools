from .plot_style import mark_review
from pathlib import Path
from .plot_style import metrics, style_axes
import json
import numpy as np
import tifffile
from matplotlib.figure import Figure


def stretch(a):
    low, high = np.percentile(a, [1, 99.7])
    return np.clip((a - low) / max(high - low, 1e-9), 0, 1)


def headline(r):
    s = r.summary
    z_label = "Stage Z" if s.get("z_origin") == "stage" else "Relative Z"
    return f"Best frame {s['intensity_frame']} of {len(r.stack)}    ·    {z_label} {s['z_um']:.3f} µm    ·    r {s['intensity_r']:.3f}    ·    Rotation {s['rotation_deg']:+.2f}°"


def details(r):
    s = r.summary
    if r.plane is None:
        return f"Structural peak at frame {s['structural_frame']}    ·    Scale {s['scale']:.3f}×"
    return (
        f"Tilt {s['tilt_deg']:.2f}°    ·    ΔZ {s['span_um']:.1f} µm    ·    Left → right {s['delta_x_um']:+.1f} µm    ·    "
        f"Top → bottom {s['delta_y_um']:+.1f} µm    ·    Center {s['center_frame']:.1f}"
    )


class Plot:
    def __init__(self, fig, r, report=False):
        self.r = r
        fig.clear()
        if report:
            fig.text(0.065, 0.95, headline(r), size=14, weight="bold")
            fig.text(0.065, 0.904, details(r), size=11)
            fig.text(
                0.065, 0.862, " ".join(r.summary["warnings"]), color="#9a4c12", size=9
            )
        chart = self.chart = fig.add_axes([0.07, 0.62, 0.90, 0.205 if report else 0.33])
        for i, color, name in [
            (0, "#007975", "Intensity"),
            (1, "#c45721", "Structure"),
        ]:
            k = np.nanargmax(r.scores[:, i])
            chart.plot(
                np.arange(1, len(r.stack) + 1),
                r.scores[:, i],
                color=color,
                lw=2,
                label=f"{name}   {k + 1}  ({r.scores[k, i]:.3f})",
            )
            chart.scatter(
                k + 1,
                r.scores[k, i],
                color=color,
                edgecolors="white",
                linewidths=1,
                s=55,
                zorder=4,
            )
        chart.set(xlim=(1, len(r.stack)), ylabel="Pearson r", xlabel="Z frame")
        style_axes(chart)
        chart.legend(fontsize=9, frameon=False, loc="best")
        self.flags = r.summary.get("quality_flags", [])
        mark_review(chart, self.flags)
        self.mark = chart.axvline(1, color="#254669", ls=":")
        self.axes = [
            fig.add_axes([0.025 + 0.322 * i, 0.03, 0.306, 0.425]) for i in range(3)
        ]
        self.a = stretch(r.ref)
        self.select(r.summary["intensity_frame"])

    def select(self, frame, oblique=False):
        r = self.r
        self.mark.set_xdata([frame] * 2)
        self.mark.set_visible(not oblique)
        b = stretch(r.plane if oblique else r.image(frame - 1))
        label = (
            "Oblique reconstruction"
            if oblique
            else f"Frame {frame}   ·   {r.depths[frame - 1]:.2f} µm"
        )
        if not oblique and any(f["frame"] == frame for f in self.flags):
            label += " · Review"
        for ax, img, title in zip(
            self.axes,
            [self.a, b, np.dstack([self.a, b, self.a])],
            [
                f"Reference · {r.ref.shape[1] * r.pixel:.0f} × {r.ref.shape[0] * r.pixel:.0f} µm",
                label,
                "Magenta ref · Green stack",
            ],
        ):
            ax.clear()
            ax.imshow(img, cmap="gray", vmin=0, vmax=1)
            ax.set_axis_off()
            ax.set_title(title, size=10, weight="bold", color="#16364b")
        if oblique and np.ptp(r.depth_map) > 1:
            lines = self.axes[0].contour(
                r.depth_map, levels=5, colors="#66ffe5", linewidths=0.85
            )
            self.axes[0].clabel(lines, fmt="%.1f", fontsize=8)


def draw_map(fig, r):
    """Return the reference axes so a click can select a recorded plane."""
    s = r.summary
    ink = "#16364b"
    metrics(
        fig,
        [
            ("Best frame", str(s["intensity_frame"])),
            ("Fitted range", f"{s['min_frame']:.1f}–{s['max_frame']:.1f}"),
            ("Center", f"{s['center_frame']:.1f}"),
            ("Tilt", f"{s['tilt_deg']:.2f}°"),
            ("ΔZ", f"{s['span_um']:.1f} µm"),
        ],
    )
    fig.text(
        0.05,
        0.808,
        f"Contours by Z frame    ·    {r.ref.shape[1] * r.pixel:.0f} × {r.ref.shape[0] * r.pixel:.0f} µm overlap",
        color=ink,
        size=11,
        weight="bold",
    )
    ax = fig.add_axes([0.035, 0.19, 0.425, 0.57])
    ax.imshow(stretch(r.ref), cmap="gray", vmin=0, vmax=1)
    ax.set_axis_off()

    if np.ptp(r.depth_map) > 0.1:
        low, high = s["min_frame"], s["max_frame"]
        levels = np.linspace(low, high, 7)[1:-1]
        if high - low >= 7:
            levels = np.round(levels)
        lines = ax.contour(r.depth_map, levels=levels, colors="#63ffdc", linewidths=1.3)
        # Keep labels away from edges, including on near-horizontal contours.
        corners = np.array(
            [
                [0, 0],
                [r.ref.shape[1] - 1, 0],
                [0, r.ref.shape[0] - 1],
                [r.ref.shape[1] - 1, r.ref.shape[0] - 1],
            ]
        )
        vals = r.depth_map[corners[:, 1], corners[:, 0]]
        start, end = corners[vals.argmin()], corners[vals.argmax()]
        points = [start + (end - start) * (v - low) / (high - low) for v in levels]
        ax.clabel(
            lines, manual=points, fmt="%.0f" if high - low >= 7 else "%.1f", fontsize=11
        )
    chart = fig.add_axes([0.55, 0.28, 0.405, 0.45])
    chart.set_title("Match at fixed center depth", color=ink, pad=12)
    if r.tilt_curve is not None:
        x, y = r.tilt_curve.T
        chart.plot(x, y, color="#007975", lw=2.3)
        chart.axvline(0, color="#81929c", ls=":")
        chart.scatter(
            s["tilt_deg"],
            s["tilted_r"],
            color="#ce5825",
            s=55,
            zorder=3,
            label=f"Fit  {s['tilt_deg']:.2f}°  ·  r {s['tilted_r']:.3f}",
        )
        chart.margins(y=0.19)
        chart.legend(loc="lower center", framealpha=0.95, fontsize=9)
        chart.set(
            xlabel="Tilt along fitted direction (°)", ylabel="Structural Pearson r"
        )
        style_axes(chart)
    else:
        chart.set_axis_off()
        chart.text(0.5, 0.5, "No resolved tilt direction", ha="center")
    fig.text(
        0.05,
        0.135,
        f"Optimized structural r    ·    Flat {s['flat_r']:.3f}    ·    Tilted {s['tilted_r']:.3f}      |      Curve holds center depth fixed.",
        color=ink,
        size=10,
    )
    fig.text(
        0.05, 0.079, s["holder_guidance"], size=10, color=ink, weight="bold", wrap=True
    )
    fig.text(0.05, 0.028, " ".join(s["warnings"]), size=9, color="#a24514", wrap=True)
    return ax


def export(r, path):
    path = Path(path)
    path.mkdir(parents=True)

    def clean(x):
        if isinstance(x, dict):
            return {k: clean(v) for k, v in x.items()}
        if isinstance(x, list):
            return [clean(v) for v in x]
        return None if isinstance(x, float) and not np.isfinite(x) else x

    (path / "summary.json").write_text(
        json.dumps(clean(r.summary), indent=2, allow_nan=False)
    )
    np.savetxt(
        path / "correlations.csv",
        np.c_[np.arange(1, len(r.stack) + 1), r.depths, r.scores],
        delimiter=",",
        fmt=["%d", "%.6f", "%.7f", "%.7f"],
        header="frame_1based,z_um,r_intensity,r_structure",
        comments="",
    )
    fig = Figure(figsize=(12, 8))
    plot = Plot(fig, r, True)
    fig.savefig(path / "match.png", dpi=160)
    images = {"best": r.image(r.summary["intensity_frame"] - 1), "reference": r.ref}
    if r.plane is not None:
        plot.select(1, True)
        fig.savefig(path / "tilt.png", dpi=160)
        images["oblique"] = r.plane
        overview = Figure(figsize=(11, 6))
        draw_map(overview, r)
        overview.savefig(path / "tilt-map.png", dpi=160)
        if r.tilt_curve is not None:
            np.savetxt(
                path / "tilt-curve.csv",
                r.tilt_curve,
                delimiter=",",
                header="angle_deg,r_structure_fixed_center",
                comments="",
            )
    for key, image in images.items():
        tifffile.imwrite(
            path / (key + ".ome.tif"),
            image,
            ome=True,
            metadata={"axes": "YX", "PhysicalSizeX": r.pixel, "PhysicalSizeY": r.pixel},
        )
