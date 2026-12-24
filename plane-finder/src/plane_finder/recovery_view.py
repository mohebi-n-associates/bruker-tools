"""First-day preview and ROI report shared by the window and exported files."""

from .plot_style import mark_review

import csv
import json
import numpy as np
import tifffile
from scipy.ndimage import binary_erosion
from matplotlib.figure import Figure
from .plot_style import metrics, style_axes

TEAL = "#057e79"
ORANGE = "#d96a30"
TABS = ["Recovery", "Inspect ROI", "Virtual plane"]


def picture(ax, image, title, masks=(), visible=None):
    ax.imshow(
        image,
        cmap="gray",
        vmin=np.percentile(image, 1),
        vmax=np.percentile(image, 99.8),
    )
    ax.set_title(title, size=11, weight="bold", color="#16364b")
    ax.axis("off")
    if masks:
        overlay = np.zeros((*image.shape, 4))
        for flag, color in [
            (False, [1, 0.5, 0.12, 0.78]),
            (True, [0.08, 0.97, 0.87, 0.9]),
        ]:
            field = np.zeros_like(image, bool)
            for i, mask in enumerate(masks):
                if (visible is None and flag) or (
                    visible is not None and visible[i] == flag
                ):
                    field[mask] = True
            overlay[field & ~binary_erosion(field)] = color
        ax.imshow(overlay, interpolation="nearest")


def preview(fig, ref):
    fig.clear()
    metrics(
        fig,
        [
            ("Accepted cells", str(len(ref.ids))),
            ("Pixel size", f"{ref.pixel_um:.4f} µm"),
            ("Activity", ref.activity_source),
        ],
    )
    a, b = fig.subplots(1, 2)
    fig.subplots_adjust(top=0.8, bottom=0.16, left=0.025, right=0.975, wspace=0.08)
    picture(a, ref.mean, "First-day mean")
    picture(
        b,
        ref.mean,
        "Accepted Suite2p masks",
        [ref.pixels(i) for i in range(len(ref.ids))],
    )
    fig.text(
        0.5,
        0.075,
        "Save reference… writes the mean TIFF and a reusable NPZ with masks and scale.",
        ha="center",
        color=TEAL,
    )


def draw(fig, r, tab=0, index=0, frame=None):
    fig.clear()
    d = r.summary
    reg = r.registration
    k = d["frame"] - 1 if frame is None else frame
    frames = np.arange(1, len(reg.stack) + 1)
    first, second = fig.subplots(1, 2)
    fig.subplots_adjust(left=0.03, right=0.97, bottom=0.4, top=0.79, wspace=0.06)
    chart = fig.add_axes([0.09, 0.10, 0.84, 0.205])
    style_axes(chart)
    chart.set_xlabel("Acquired frame", size=9)
    if tab == 0:
        metrics(
            fig,
            [
                ("ROI optimum", f"#{d['frame']} · {d['candidates']}"),
                ("Global optimum", f"#{d['global_frame']} · {d['global_candidates']}"),
                ("Assessed / selected", f"{d['assessed']} / {d['selected']}"),
                ("ROI plane Z", f"{d['z_um']:.2f} µm"),
            ],
        )
        picture(first, reg.ref, "Aligned reference crop")
        picture(
            second,
            reg.image(k),
            f"Frame {k + 1}   ·   {r.visible[k].sum()} candidates",
            r.masks,
            r.visible[k],
        )
        mark_review(chart, reg.summary.get("quality_flags", []))
        chart.plot(frames, r.visible.sum(1), color=TEAL)
        left, right = d["near_peak_frames"]
        chart.axvspan(
            left - 0.5,
            right + 0.5,
            color=TEAL,
            alpha=0.12,
            label=f"≥98%  #{left}–{right}",
        )
        chart.set_ylabel("Candidates", size=9)
        chart.axvline(d["global_frame"], color=ORANGE, ls="--", label="Global")
        chart.axvline(d["frame"], color=TEAL, ls=":", label="ROI optimum")
        chart.axvline(k + 1, color="#364d70", lw=0.8, label="Displayed")
        chart.legend(loc="upper right", ncol=2, fontsize=8, frameon=False)
        fig.text(
            0.5,
            0.354,
            "Turquoise passes both checks   •   Orange needs review   •   Click the curve to inspect another frame",
            ha="center",
            size=9,
        )
    elif tab == 1:
        row = r.rows[index]
        y, x = r.masks[index]
        k = (
            (row["best_frame"] or int(r.scores[:, index].argmax() + 1)) - 1
            if frame is None
            else k
        )
        metrics(
            fig,
            [
                ("Suite2p ID", str(row["suite2p_id"])),
                ("Peak", f"#{row['best_frame']}" if row["best_frame"] else "None"),
                (
                    "Passing frames",
                    (
                        f"{row['first_frame']} – {row['last_frame']}"
                        if row["best_frame"]
                        else "None"
                    ),
                ),
                ("Evidence", row["confidence"]),
            ],
        )
        h, w = reg.ref.shape
        dy, dx = [int(round(row[a] / reg.pixel)) for a in ("dy_um", "dx_um")]
        for ax, img, yy, xx, title in [
            (first, reg.ref, y - dy, x - dx, "Reference mask"),
            (
                second,
                reg.image(k),
                y,
                x,
                f"Frame {k + 1}   ·   r {r.scores[k, index]:.2f}   ·   contrast {r.contrast[k, index]:.2f}",
            ),
        ]:
            y0, x0 = max(0, yy.min() - 12), max(0, xx.min() - 12)
            picture(
                ax,
                img[y0 : yy.max() + 13, x0 : xx.max() + 13],
                title,
                [(yy - y0, xx - x0)],
                [ax is first or r.visible[k, index]],
            )
        mark_review(chart, reg.summary.get("quality_flags", []))
        chart.plot(frames, r.scores[:, index], color=TEAL, label="Local r")
        chart.axhline(d["minimum_r"], color=ORANGE, ls="--", label="Minimum r")
        chart.fill_between(
            frames,
            -1,
            1,
            where=r.visible[:, index],
            color=TEAL,
            alpha=0.16,
            label="Pass",
        )
        chart.axvline(k + 1, color="#364d70", lw=0.8)
        chart.set_ylabel("Correlation", size=9)
        chart.legend(ncol=2, fontsize=8, frameon=False, loc="lower right")
        fig.text(
            0.5,
            0.354,
            f"Local offset   X {row['dx_um']:+.2f} µm     Y {row['dy_um']:+.2f} µm    •    Click the curve to inspect depth",
            size=9,
            ha="center",
        )
    else:
        metrics(
            fig,
            [
                ("Acquired", str(d["candidates"])),
                ("Predicted", str(d["virtual_candidates"])),
                ("Virtual tilt", f"{d['angle_deg']:.2f}°"),
                ("Center", f"#{d['virtual_center']}"),
            ],
        )
        picture(first, reg.image(d["frame"] - 1), f"Acquired frame {d['frame']}")
        picture(second, r.virtual, "Interpolated ROI plane")
        chart.hist(
            [row["virtual_frame"] for row in r.rows],
            bins=np.arange(0.5, len(frames) + 1.5),
            color=TEAL,
        )
        chart.set_ylabel("ROI centers", size=9)
        chart.set_xlabel("Frame sampled at each ROI center", size=9)
        fig.text(
            0.5,
            0.354,
            f"Left to right {d['virtual_dx_um']:+.2f} µm   •   Top to bottom {d['virtual_dy_um']:+.2f} µm   •   Simulation only",
            size=9,
            ha="center",
        )
    return chart


def export(r, folder):
    folder.mkdir()
    reg = r.registration
    (folder / "summary.json").write_text(
        json.dumps(
            dict(**r.summary, registration=reg.summary), indent=2, allow_nan=False
        ),
        encoding="utf8",
    )
    with (folder / "rois.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(r.rows[0]))
        writer.writeheader()
        writer.writerows(r.rows)
    np.savetxt(
        folder / "frames.csv",
        np.c_[np.arange(len(reg.depths)) + 1, reg.depths, r.visible.sum(1), reg.scores],
        delimiter=",",
        header="frame,z_um,candidates,intensity_r,structural_r",
        comments="",
        fmt="%.9g",
    )
    np.savez_compressed(
        folder / "profiles.npz",
        suite2p_ids=[row["suite2p_id"] for row in r.rows],
        correlation=r.scores,
        contrast=r.contrast,
        visible=r.visible,
    )
    for name, img in [
        ("best", reg.image(r.summary["frame"] - 1)),
        ("virtual", r.virtual),
    ]:
        tifffile.imwrite(
            folder / (name + ".ome.tif"),
            img,
            ome=True,
            metadata=dict(
                axes="YX",
                PhysicalSizeX=reg.pixel,
                PhysicalSizeY=reg.pixel,
                PhysicalSizeXUnit="µm",
                PhysicalSizeYUnit="µm",
            ),
        )
    for tab in [0, 2]:
        fig = Figure(figsize=(11, 7))
        draw(fig, r, tab)
        fig.savefig(folder / (TABS[tab] + ".png"), dpi=150)
