"""Shared chart styling for interactive figures and saved reports."""

from .quality import ranges

from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle


def metrics(fig, entries):
    fig.add_artist(
        Rectangle(
            (0.016, 0.864),
            0.968,
            0.123,
            transform=fig.transFigure,
            facecolor="#f0f7f8",
            edgecolor="none",
            zorder=-1,
        )
    )
    for i, (label, value) in enumerate(entries):
        x = 0.044 + 0.96 * i / len(entries)
        if i:
            fig.add_artist(
                Line2D(
                    [x - 0.025] * 2,
                    [0.89, 0.965],
                    transform=fig.transFigure,
                    color="#cbdfe2",
                    lw=1,
                )
            )
        fig.text(x, 0.948, label.upper(), size=8.5, weight="bold", color="#506d7a")
        fig.text(
            x,
            0.891,
            value,
            size=15,
            weight="bold",
            color="#006e66" if not i else "#16364b",
        )


def style_axes(ax):
    ax.tick_params(colors="#486776", labelsize=8, length=3)
    ax.xaxis.label.set_color("#486776")
    ax.yaxis.label.set_color("#486776")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#b9cbd2")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#d9e5ea", lw=0.8, alpha=0.85)


def mark_review(ax, flags):
    for first, last in ranges(flags):
        ax.axvspan(first - 0.5, last + 0.5, color="#cc304a", alpha=0.18, lw=0)
        ax.plot(
            (first + last) / 2,
            1,
            marker="v",
            ms=5,
            color="#b32540",
            transform=ax.get_xaxis_transform(),
            clip_on=False,
        )
