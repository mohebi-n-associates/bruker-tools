"""Manual leveling estimates in image and calibrated platform coordinates."""

from dataclasses import dataclass, asdict
from pathlib import Path
import numpy as np
from matplotlib.patches import Circle
from .optimization import reslice_scores
from .plot_style import metrics

SIDES = ("Right", "Front", "Left", "Back")


@dataclass(frozen=True)
class Orientation:
    image_right: str
    image_down: str
    z_up: bool
    clockwise_deg: float = 0

    def transform(self, gradient):
        i, j = SIDES.index(self.image_right), SIDES.index(self.image_down)
        if (i - j) % 2 == 0 or not np.isfinite(self.clockwise_deg):
            raise ValueError("Choose perpendicular platform directions.")
        angles = np.radians(np.array([i, j]) * 90 + self.clockwise_deg)
        basis = np.array([np.cos(angles), np.sin(angles)])
        return (1 if self.z_up else -1) * (basis @ gradient)


def fit(g, mask, mid, profiles, threshold):
    x, y = g.x[mask], g.y[mask]
    design = np.column_stack([x, y, np.ones(len(x))])
    coef, _, rank, _ = np.linalg.lstsq(design, mid, rcond=None)
    if rank < 3:
        return None
    a, b = coef[:2]
    residual = mid - design @ coef
    coverage = (profiles >= threshold).mean(1)
    candidates = np.flatnonzero(coverage == coverage.max())
    best = candidates[profiles[candidates].mean(1).argmax()]
    return dict(
        gradient=[float(a), float(b)],
        tilt_deg=float(np.degrees(np.arctan(np.hypot(a, b)))),
        horizontal_deg=float(np.degrees(np.arctan(a))),
        vertical_deg=float(np.degrees(np.arctan(b))),
        rms_um=float(np.sqrt(np.mean(residual**2))),
        sampled_span_um=float(np.ptp(design @ coef)),
        frame=int(best + 1),
        coverage=float(coverage[best]),
        r_squared=float(1 - np.var(residual) / np.var(mid))
        if np.var(mid) > 1e-12
        else None,
    )


def level(g, threshold, repeat=None, orientation=None):
    mask = g.valid if repeat is None else np.isfinite(repeat[1])
    before = fit(g, mask, g.mid[mask], g.profiles[:, mask], threshold)
    after = None
    warnings = list(g.summary["warnings"])
    if repeat is not None:
        # Median removal changes the intercept only.
        after = fit(g, mask, (g.mid + repeat[1])[mask], repeat[3], threshold)
        warnings.extend(repeat[0]["warnings"])
    current = after if repeat is not None else before
    if mask.sum() < 128 or any(
        np.ptp(grid[mask]) < 0.6 * g.summary[k]
        for grid, k in [(g.x, "width_um"), (g.y, "height_um")]
    ):
        warnings.append("Limited area for leveling.")
    if current is None or current["r_squared"] is None or current["r_squared"] < 0.5:
        warnings.append("No reliable tilt direction.")
    output = dict(
        threshold=threshold,
        tiles=int(mask.sum()),
        before=before,
        after=after,
        repeat_path=repeat[0]["path"] if repeat else None,
        original_full_field_prediction=float(
            (reslice_scores(g, 1) >= threshold).mean(1).max()
        ),
        orientation=asdict(orientation) if orientation else None,
        warnings=list(dict.fromkeys(warnings)),
        correction=None,
    )
    if orientation and not warnings:
        right, front = orientation.transform(current["gradient"])
        output["correction"] = dict(
            right_relative_to_left_deg=float(-np.degrees(np.arctan(right))),
            front_relative_to_back_deg=float(-np.degrees(np.arctan(front))),
        )
    return output


def draw_level(fig, d):
    fig.clear()
    before, after = d["before"], d["after"]
    current = after or before
    if current is None:
        fig.text(0.1, 0.5, "Shared tiles cannot resolve a plane. Check overlap.")
        return
    paired = after is not None
    metrics(
        fig,
        [
            ("Current tilt", f"{current['tilt_deg']:.2f}°"),
            ("Image right", f"{current['horizontal_deg']:+.2f}°"),
            ("Image down", f"{current['vertical_deg']:+.2f}°"),
            ("Sampled ΔZ", f"{current['sampled_span_um']:.1f} µm"),
        ],
    )
    ink, teal, orange = "#17394d", "#007a70", "#c86b23"

    def label(x, y, text, size=10, color=ink, bold=False):
        fig.text(
            x, y, text, fontsize=size, color=color, weight="bold" if bold else "normal"
        )

    platform = d["correction"] is not None
    orientation = Orientation(**d["orientation"]) if platform else None
    label(
        0.054,
        0.79,
        "Platform level  ·  high side" if platform else "Image level  ·  increasing Z",
        13,
        ink,
        True,
    )
    ax = fig.add_axes([0.025, 0.21, 0.42, 0.54])
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set(xlim=(-1.4, 1.4), ylim=(1.28, -1.28))
    scale = max(1, int(np.ceil(max(before["tilt_deg"], current["tilt_deg"]))))
    for r in [1, 0.75, 0.50, 0.25]:
        ax.add_patch(Circle((0, 0), r, facecolor="#f4f9fa", edgecolor="#bbd4d9"))
    ax.plot([-1, 1], [0, 0], color="#afc6cd", lw=0.8)
    ax.plot([0, 0], [-1, 1], color="#afc6cd", lw=0.8)
    for text, (x, y) in zip(
        SIDES if platform else ["Right", "Down", "Left", "Up"],
        [(1.19, 0), (0, 1.14), (-1.19, 0), (0, -1.14)],
    ):
        ax.text(x, y, text, ha="center", va="center", color=ink, size=9)
    for state, color in [(before, orange if paired else teal), (after, teal)]:
        if state is None:
            continue
        grad = (
            orientation.transform(state["gradient"])
            if platform
            else np.array(state["gradient"])
        )
        dot = grad / max(np.linalg.norm(grad), 1e-12) * state["tilt_deg"] / scale
        ax.plot([0, dot[0]], [0, dot[1]], color=color, lw=2)
        ax.scatter(
            *dot, s=190, facecolor=color, edgecolor="white", linewidth=2, zorder=4
        )
    label(0.072, 0.15, f"Outer ring {scale}°   ·   Center is level", 10)
    if paired:
        label(0.075, 0.095, "●  Before", 10, orange, True)
        label(0.205, 0.095, "●  After", 10, teal, True)
    label(0.485, 0.79, "Relative edge adjustment", 13, ink, True)
    if d["correction"]:
        for i, (value, (edge, opposite)) in enumerate(
            zip(d["correction"].values(), [("right", "left"), ("front", "back")])
        ):
            message = (
                f"{'Raise' if value > 0 else 'Lower'} {edge} relative to {opposite}   {abs(value):.2f}°"
                if abs(value) >= 0.005
                else f"{edge.capitalize()} / {opposite}   <0.01°"
            )
            label(0.485, 0.724 - i * 0.056, message, 11, teal, True)
    else:
        label(
            0.485,
            0.72,
            "Direction withheld"
            if d["warnings"]
            else "Set the platform orientation above.",
            11,
            orange,
            True,
        )
        label(
            0.485,
            0.665,
            "Check fit and overlap warnings."
            if d["warnings"]
            else "Verify both image axes and the sign of Z.",
            10,
        )
    label(
        0.485,
        0.557,
        f"Coverage at {d['threshold']:.0%} signal   ·   {d['tiles']} tiles",
        12,
        ink,
        True,
    )
    states = (
        [("Before", before), ("After", after)] if paired else [("Original", before)]
    )
    for x, name in zip(
        [0.485, 0.60, 0.70, 0.79, 0.88], ["Stack", "Tilt", "Frame", "Coverage", "RMS"]
    ):
        label(x, 0.49, name, 9, "#587281", True)
    for i, (name, item) in enumerate(states):
        for x, value in zip(
            [0.485, 0.60, 0.70, 0.79, 0.88],
            [
                name,
                f"{item['tilt_deg']:.2f}°",
                str(item["frame"]),
                f"{item['coverage']:.1%}",
                f"{item['rms_um']:.1f} µm",
            ],
        ):
            label(x, 0.43 - i * 0.055, value, 10)
    if paired:
        label(
            0.485,
            0.285,
            f"Change   {after['tilt_deg'] - before['tilt_deg']:+.2f}°   /   {100 * (after['coverage'] - before['coverage']):+.1f} percentage points",
            10,
            teal,
            True,
        )
        label(0.485, 0.223, "Shared tiles after XY alignment", 9)
        label(0.485, 0.168, Path(d["repeat_path"]).name[:48], 9)
    else:
        label(
            0.485,
            0.30,
            f"Simulated full leveling   {d['original_full_field_prediction']:.1%}",
            11,
            teal,
            True,
        )
        label(0.485, 0.225, "Use Compare stack… after a manual adjustment.", 10)
        label(0.485, 0.175, "Keep scan orientation and Z convention unchanged.", 9)
    label(
        0.485,
        0.075,
        "Fluorescent layer estimate only. No motor commands.",
        9,
        "#587281",
    )
