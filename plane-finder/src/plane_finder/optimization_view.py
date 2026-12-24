"""Shared interactive and exported views for image acquisition planning."""

from .optimization import quadratic_image, quadratic_surface
from .plot_style import mark_review
from .quality import review_note

import json
import numpy as np
import tifffile
from matplotlib.figure import Figure
from matplotlib.colors import ListedColormap
from .leveling import draw_level, level
from .plot_style import metrics, style_axes

TABS = (
    "Plane planner",
    "Virtual tilt",
    "Cell visibility",
    "Scan quality",
    "Landmarks",
    "Repeat stack",
    "Leveling",
)
COLORS = [
    "#d8e3e9",
    "#087e83",
    "#da712d",
    "#5b59ad",
    "#aa4776",
    "#709738",
    "#398bd1",
    "#9c673d",
    "#35445c",
]


def draw(fig, tab, scan, result, repeat=None, orientation=None):
    if tab == 6:
        return draw_level(
            fig, level(scan.geometry, result[0]["threshold"], repeat, orientation)
        )
    fig.clear()
    g = scan.geometry
    s, c = g.summary, scan.curves
    info, assigned, image, tilted = result
    ids = info["frames"]
    one = info["single"]
    frames = np.arange(1, len(g.depths) + 1)
    axes = fig.subplots(2, 3 if tab == 1 else 2).ravel()
    flags = scan.summary["quality_flags"]
    flagged = {f["frame"] for f in flags}
    if flags and tab in (0, 2, 3, 4):
        fig.text(
            0.5,
            0.012,
            "▼ " + review_note(flags),
            ha="center",
            fontsize=8,
            color="#b32540",
        )
    fig.subplots_adjust(
        left=0.085, right=0.955, bottom=0.10, top=0.79, wspace=0.31, hspace=0.54
    )

    def chart(i, title, series):
        ax = axes[i]
        style_axes(ax)
        mark_review(ax, flags)
        for (label, line), color in zip(series.items(), COLORS[1:]):
            ax.plot(frames, line, color=color, lw=1.6, label=label)
        ax.set_title(title, fontsize=10, weight="bold")
        ax.set_xlabel("Frame", size=8)
        if len(series) > 1:
            ax.legend(fontsize=8, frameon=False)
        return ax

    def picture(i, title, data, cmap="gray", bar=False, **kw):
        ax = axes[i]
        im = ax.imshow(data, cmap=cmap, interpolation="nearest", **kw)
        ax.set_title(title, fontsize=10, weight="bold")
        ax.axis("off")
        if bar:
            fig.colorbar(im, ax=ax, pad=0.025).ax.tick_params(labelsize=8)
        return ax

    def diverging(i, title, data):
        limit = max(0.01, np.nanmax(abs(data)))
        picture(i, title, data, "RdBu_r", True, vmin=-limit, vmax=limit)

    def overlay(i, title, index):
        ax = picture(i, title, scan.stack[index])
        y, x = scan.detections[index].T
        ax.scatter(x, y, s=22, facecolors="none", edgecolors="#46fbe5", lw=0.65)

    def peak(key):
        return int(c[key].argmax()) + 1

    if tab == 0:
        metrics(
            fig,
            [
                ("Best single", f"#{one} · {info['single_coverage']:.1%}"),
                (
                    "Planned frames",
                    (
                        ", ".join(map(str, ids))
                        if len(str(ids)) < 19
                        else f"{len(ids)} · see table"
                    ),
                ),
                ("Union coverage", f"{info['coverage']:.1%}"),
                ("Usable tiles", f"{g.valid.sum()} / 256"),
            ],
        )
        ax = chart(
            0,
            "Tiles reaching local threshold (%)",
            {
                "Acquired": 100 * (g.profiles[:, g.valid] >= info["threshold"]).mean(1),
                "Tilted": 100 * tilted,
                **(
                    {"Curved": 100 * np.array(info["quadratic_curve"])}
                    if info["quadratic_curve"] is not None
                    else {}
                ),
            },
        )
        for i in ids:
            ax.axvline(i, color="#69549e", ls="--", lw=1)
        ax = picture(
            1,
            "Strongest planned frame per tile",
            assigned,
            ListedColormap(COLORS[: len(ids) + 1]),
            vmin=-0.5,
            vmax=len(ids) + 0.5,
        )
        bar = fig.colorbar(ax.images[0], ax=ax, ticks=range(len(ids) + 1))
        bar.ax.set_yticklabels(["Below"] + [f"#{i}" for i in ids], fontsize=8)
        picture(2, f"Best single · frame {one}", scan.stack[one - 1])
        axes[3].axis("off")
        rows = [
            [
                f"{i} · Review" if i in flagged else i,
                f"{z:.2f}",
                "—" if not j else f"{abs(z - info['z_um'][j - 1]):.2f}",
                f"{(g.profiles[i - 1, g.valid] >= info['threshold']).mean():.1%}",
            ]
            for j, (i, z) in enumerate(zip(ids, info["z_um"]))
        ]
        table = axes[3].table(
            cellText=rows,
            colLabels=["Frame", "Z (µm)", "Gap (µm)", "Coverage"],
            cellLoc="center",
            loc="center",
        )
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        for (r, _), cell in table.get_celld().items():
            cell.set_edgecolor("white")
            cell.set_facecolor("#d7efed" if r == 0 else "#f1f6f8")
            if r and ids[r - 1] in flagged:
                cell.set_facecolor("#ffe3e7")
        axes[3].set_title(
            "Stage Z" if s["z_origin"] == "stage" else "Z from first plane",
            size=10,
            weight="bold",
        )
    elif tab == 1:
        cv = scan.summary["surface_cv_um"]

        def score(key, spots):
            return f"{info[key+'_coverage']:.1%} · {info[spots+'_spots']} spots"

        metrics(
            fig,
            [
                ("Flat", score("single", "flat")),
                ("Tilted", score("virtual", "virtual")),
                (
                    "Curved · quadratic",
                    score("quadratic", "quadratic") if cv else "Unavailable",
                ),
            ],
        )
        lo, hi = np.percentile(scan.stack[one - 1], [1, 99.8])
        picture(0, f"Acquired · frame {one}", scan.stack[one - 1], vmin=lo, vmax=hi)
        picture(
            1,
            f"Tilt {info['angle_deg']:.2f}° · center {info['virtual_center']}",
            image,
            vmin=lo,
            vmax=hi,
        )
        residual = np.where(g.valid, g.mid - g.plane, np.nan)
        limit = max(0.01, np.nanmax(abs(residual)))
        if cv:
            picture(
                2,
                f"Curved · center {info['quadratic_center']}",
                quadratic_image(scan, info),
                vmin=lo,
                vmax=hi,
            )
            curved = np.where(
                g.valid,
                g.mid - quadratic_surface(g.x, g.y, info["quadratic_coefficients"]),
                np.nan,
            )
            limit = max(limit, np.nanmax(abs(curved)))
            picture(
                4,
                "Curved residual (µm)",
                curved,
                "RdBu_r",
                True,
                vmin=-limit,
                vmax=limit,
            )
        else:
            axes[2].axis("off")
            axes[4].axis("off")
        picture(
            3,
            "Fitted plane residual (µm)",
            residual,
            "RdBu_r",
            True,
            vmin=-limit,
            vmax=limit,
        )
        ax = axes[5]
        style_axes(ax)
        ax.set_title("Held-out RMS error (µm)", size=10, weight="bold")
        if cv:
            bars = ax.bar(["Plane", "Quadratic"], cv, color=COLORS[1:3], width=0.5)
            ax.bar_label(bars, fmt="%.2f", fontsize=9)
            ax.set_ylim(0, max(0.01, 1.25 * max(cv)))
        else:
            ax.text(0.5, 0.5, "Insufficient spatial support", ha="center")
    elif tab == 2:
        best = peak("spots")
        decay = scan.summary["decay_log_per_um"]
        metrics(
            fig,
            [
                ("Most spots", f"#{best} · {int(c['spots'].max())}"),
                ("Peak density", f"{c['spots_per_mm2'].max():.1f} / mm²"),
                ("Sharpest frame", f"#{peak('sharpness')}"),
                (
                    "Log signal / µm",
                    f"{decay:.4f}" if decay is not None else "Unavailable",
                ),
            ],
        )
        overlay(0, f"Candidate spots · frame {best}", best - 1)
        chart(1, "Candidate density (spots/mm²)", {"Density": c["spots_per_mm2"]})
        chart(2, "Detail · Laplacian SD", {"Detail": c["sharpness"]})
        ax = chart(3, "Mean signal · shaded decay interval", {"Mean": c["mean"]})
        if decay is not None:
            ax.axvspan(*scan.summary["decay_frames"], color="#dd8723", alpha=0.2)
    elif tab == 3:
        ok = c["response"] > 0
        ceiling = scan.summary["ceiling"]
        metrics(
            fig,
            [
                ("Pixel ceiling", str(ceiling) if ceiling else "Unset"),
                (
                    "Max at ceiling",
                    f"{c['ceiling_pct'].max():.3g}%" if ceiling else "Unavailable",
                ),
                ("Boundary tiles", str(scan.summary["boundary_tiles"])),
                ("Accepted steps", f"{ok.sum()} / {len(ok) - 1}"),
            ],
        )
        chart(0, "High-frequency noise estimate", {"Noise": c["noise"]})
        chart(1, "Row / column stripe score", {"Stripe": c["stripe"]})
        chart(
            2,
            "Apparent shift from prior frame (µm)",
            {"X": c["dx_um"], "Y": c["dy_um"]},
        )
        chart(
            3,
            (
                "Pixels at or above ceiling (%)"
                if ceiling
                else "Set a ceiling to inspect clipping"
            ),
            {"Percent": c["ceiling_pct"]},
        )
    elif tab == 4:
        metrics(
            fig,
            [
                ("Projection", "Mean"),
                ("Ridge polarity", "Dark"),
                ("Field width", f"{s['width_um']:.0f} µm"),
                ("Field height", f"{s['height_um']:.0f} µm"),
            ],
        )
        picture(0, "Mean projection", scan.projection)
        picture(
            1,
            "Vessel-like ridge response",
            scan.ridges,
            "magma",
            vmax=np.percentile(scan.ridges, 99.9),
        )
        ax = picture(2, "Strongest dark ridges on mean", scan.projection)
        ax.imshow(
            np.ma.masked_less_equal(scan.ridges, np.percentile(scan.ridges, 98)),
            cmap="autumn",
            alpha=0.75,
        )
        chart(
            3,
            "Cumulative apparent motion (µm) · resets at gaps",
            {"X": c["track_x_um"], "Y": c["track_y_um"]},
        )
    else:
        d, delta, width = repeat[:3]
        metrics(
            fig,
            [
                ("Repeat X / Y", f"{d['dx_um']:.1f} / {d['dy_um']:.1f} µm"),
                ("Median ΔZ", f"{d['relative_z_offset_um']:.1f} µm"),
                ("Residual RMS", f"{d['rms_um']:.2f} µm"),
                ("Common tiles", str(d["common_tiles"])),
            ],
        )
        diverging(0, "Midpoint change after median removal (µm)", delta)
        diverging(1, "Band width change (µm)", width)
        for ax, data, title in zip(
            axes[2:], [delta, width], ["Midpoint residual (µm)", "Width change (µm)"]
        ):
            style_axes(ax)
            ax.hist(data[np.isfinite(data)], bins=18, color=COLORS[1])
            ax.set_xlabel(title, fontsize=9)
            ax.set_ylabel("Tiles", fontsize=9)


def export(folder, scan, result, repeat=None, orientation=None):
    folder.mkdir()
    g = scan.geometry
    info, assigned, image, tilted = result
    summary = dict(
        version="0.7.0",
        leveling=level(g, info["threshold"], repeat, orientation),
        geometry=g.summary,
        analysis=scan.summary,
        plan=info,
        repeat=repeat[0] if repeat else None,
    )
    (folder / "analysis.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False), encoding="utf8"
    )

    def csv(name, columns):
        np.savetxt(
            folder / name,
            np.column_stack(list(columns.values())),
            header=",".join(columns),
            comments="",
            delimiter=",",
            fmt="%.10g",
        )

    csv(
        "frames.csv",
        dict(
            frame=np.arange(len(g.depths)) + 1,
            z_um=g.depths + g.summary["first_z_um"],
            coverage=(g.profiles[:, g.valid] >= info["threshold"]).mean(1),
            virtual_coverage=tilted,
            quadratic_coverage=info["quadratic_curve"] or np.full_like(tilted, np.nan),
            **scan.curves,
        ),
    )
    pts = np.vstack(
        [
            np.column_stack((np.full(len(p), i + 1), p))
            for i, p in enumerate(scan.detections)
        ]
    )
    csv("candidates.csv", dict(zip(["frame", "row_px", "column_px"], pts.T)))
    winner = np.full_like(assigned, np.nan)
    winner[g.valid] = np.array([0] + info["frames"])[assigned[g.valid].astype(int)]
    tiles = dict(
        x_um=g.x,
        y_um=g.y,
        frame=winner,
        residual_um=np.where(g.valid, g.mid - g.plane, np.nan),
    )
    if info["quadratic_center"] is not None:
        tiles["quadratic_residual_um"] = np.where(
            g.valid,
            g.mid - quadratic_surface(g.x, g.y, info["quadratic_coefficients"]),
            np.nan,
        )
        tifffile.imwrite(folder / "quadratic.tif", quadratic_image(scan, info))
    if repeat:
        tiles.update(change_um=repeat[1], width_change_um=repeat[2])
    csv("tiles.csv", {k: v.ravel() for k, v in tiles.items()})
    for name, data in [
        ("virtual", image),
        ("ridges", scan.ridges),
        ("projection", scan.projection),
    ]:
        tifffile.imwrite(folder / (name + ".tif"), data)
    for i, title in enumerate(TABS):
        if i == 5 and repeat is None:
            continue
        fig = Figure(figsize=(11, 7))
        draw(fig, i, scan, result, repeat, orientation)
        fig.savefig(folder / (title + ".png"), dpi=150)
