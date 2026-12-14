"""One-time trusted Suite2p import and portable numeric references."""

from dataclasses import dataclass, asdict
from pathlib import Path
import csv
import json
import re
import numpy as np
import tifffile


@dataclass
class Reference:
    mean: np.ndarray
    pixel_um: float
    ids: np.ndarray
    probability: np.ndarray
    activity: np.ndarray
    offsets: np.ndarray
    y: np.ndarray
    x: np.ndarray
    source: str
    cell_ids: np.ndarray
    activity_source: str

    def validate(self):
        h, w = self.mean.shape
        n = len(self.ids)
        if (
            min(h, w) < 1
            or not np.isfinite(self.mean).all()
            or not np.isfinite(self.pixel_um)
            or self.pixel_um <= 0
        ):
            raise ValueError("Check the mean image and µm/pixel.")
        if (
            self.cell_ids.shape != (n,)
            or self.cell_ids.dtype.kind not in "iu"
            or self.activity_source
            not in ("Curated events", "Mean spks", "Unavailable")
            or not n
            or self.ids.shape != (n,)
            or len(np.unique(self.ids)) != n
            or self.ids.min() < 0
            or self.activity.shape != (n,)
            or self.probability.shape != (n,)
            or self.offsets.shape != (n + 1,)
            or self.offsets[0] != 0
            or np.any(np.diff(self.offsets) <= 0)
            or any(
                v.dtype.kind not in "iu"
                for v in (self.ids, self.y, self.x, self.offsets)
            )
            or self.y.shape != self.x.shape
            or self.x.shape != (self.offsets[-1],)
            or self.y.min() < 0
            or self.x.min() < 0
            or self.y.max() >= h
            or self.x.max() >= w
        ):
            raise ValueError(
                "Invalid ROI coordinates or no accepted cells. Use matching Suite2p files."
            )
        return self

    def pixels(self, i):
        sl = slice(*self.offsets[i : i + 2])
        return self.y[sl], self.x[sl]

    def select(self, mode, ids="", curated=False):
        if mode == "All cells":
            return np.arange(len(self.ids))
        if mode == "High confidence":
            keep = self.probability >= 0.9
        elif mode == "High activity":
            if not np.isfinite(self.activity).any():
                raise ValueError(
                    "No activity data. Include spks.npy or curated event counts."
                )
            keep = (self.activity > 0) & (
                self.activity >= np.nanpercentile(self.activity, 75)
            )
        elif mode in ("Task IDs", "Manual IDs"):
            requested = [int(v) for v in re.split(r"[,\s]+", ids.strip()) if v]
            labels = self.cell_ids if curated else self.ids
            if curated and np.any(labels < 0):
                raise ValueError("No curated IDs available.")
            missing = set(requested) - set(labels)
            if missing:
                raise ValueError(f"Unknown or unaccepted IDs: {sorted(missing)[:10]}")
            keep = np.isin(labels, requested)
        else:
            raise ValueError("Choose an ROI group.")
        if not keep.any():
            raise ValueError("No accepted cells selected. Check IDs and group.")
        return np.flatnonzero(keep)


def suite2p(folder, pixel=None):
    """Only call on explicitly trusted folders. Suite2p object arrays use pickle."""
    folder = Path(folder)
    notes = folder / "registration_notes.json"
    if pixel is None and notes.exists():
        pixel = json.loads(notes.read_text(encoding="utf8")).get("um_per_px")
    if not pixel:
        raise ValueError("Enter the first-day µm/pixel and import again.")
    stable = folder / "stable_images.npz"
    if stable.exists():
        with np.load(stable, allow_pickle=False) as data:
            mean = data["mean"]
    else:
        mean = np.load(folder / "ops.npy", allow_pickle=True).item()["meanImg"]
    cells = np.load(folder / "iscell.npy", allow_pickle=False)
    stat = np.load(folder / "stat.npy", allow_pickle=True)
    if cells.shape != (len(stat), 2):
        raise ValueError("iscell.npy rows must match stat.npy with two columns.")
    ids = np.flatnonzero(cells[:, 0] == 1)
    if not len(ids):
        raise ValueError("No accepted cells in iscell.npy.")
    activity = np.full(len(ids), np.nan)
    cell_ids = np.full(len(ids), -1)
    activity_source = "Unavailable"
    if (folder / "accepted_cells.npz").exists():
        with np.load(folder / "accepted_cells.npz", allow_pickle=False) as data:
            if {"suite2p_index", "cell_ids", "n_events"} <= set(data.files):
                order = np.argsort(data["suite2p_index"])
                if not np.array_equal(data["suite2p_index"][order], ids):
                    raise ValueError(
                        "Curated cells disagree with iscell.npy. Check the Suite2p run."
                    )
                cell_ids = data["cell_ids"][order]
                if len(np.unique(cell_ids)) != len(ids):
                    raise ValueError("Duplicate curated cell IDs.")
                activity = data["n_events"][order].astype(float)
                activity_source = "Curated events"
    if activity_source == "Unavailable" and (folder / "spks.npy").exists():
        traces = np.load(folder / "spks.npy", mmap_mode="r", allow_pickle=False)
        if traces.ndim != 2 or traces.shape[0] != len(stat) or not traces.shape[1]:
            raise ValueError("Check spks.npy against stat.npy.")
        activity_source = "Mean spks"
        activity = traces.mean(1, dtype=float)[ids]
    ys, xs = [[np.asarray(stat[i][k]) for i in ids] for k in ("ypix", "xpix")]
    if any(a.shape != b.shape or a.ndim != 1 for a, b in zip(ys, xs)):
        raise ValueError("Inconsistent mask coordinates.")
    return Reference(
        mean.astype("f"),
        float(pixel),
        ids,
        cells[ids, 1],
        activity,
        np.cumsum([0] + list(map(len, ys))),
        np.concatenate(ys),
        np.concatenate(xs),
        "/".join(folder.parts[-3:]),
        cell_ids,
        activity_source,
    ).validate()


def save_reference(ref, folder):
    ref.validate()
    folder.mkdir()
    np.savez_compressed(folder / "reference.npz", roi_version=1, **asdict(ref))
    with (folder / "cells.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["suite2p_id", "cell_id", "probability", "activity", "activity_source"]
        )
        for i in range(len(ref.ids)):
            writer.writerow(
                [
                    int(ref.ids[i]),
                    int(ref.cell_ids[i]) if ref.cell_ids[i] >= 0 else "",
                    float(ref.probability[i]),
                    float(ref.activity[i]),
                    ref.activity_source,
                ]
            )
    tifffile.imwrite(
        folder / "reference.ome.tif",
        ref.mean,
        ome=True,
        metadata=dict(
            axes="YX",
            PhysicalSizeX=ref.pixel_um,
            PhysicalSizeY=ref.pixel_um,
            PhysicalSizeXUnit="µm",
            PhysicalSizeYUnit="µm",
        ),
    )


def load_reference(path):
    with np.load(path, allow_pickle=False) as data:
        if "roi_version" not in data or data["roi_version"].item() != 1:
            raise ValueError("Choose reference.npz saved by ROI Recovery.")
        values = {k: data[k] for k in Reference.__annotations__}
    values["pixel_um"] = float(values["pixel_um"])
    values["source"] = str(values["source"])
    values["activity_source"] = str(values["activity_source"])
    return Reference(**values).validate()
