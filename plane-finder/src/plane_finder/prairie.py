"""One-shot local PrairieLink reads. COM objects stay on the worker thread."""

from dataclasses import dataclass
from datetime import datetime
import sys

import numpy as np
import tifffile


@dataclass
class Snapshot:
    timestamp: str
    pixel: float
    zoom: float
    xyz: tuple
    channel: int | None
    image: np.ndarray | None
    transposed: bool = False

    def metadata(self):
        return {k: v for k, v in vars(self).items() if k != "image"}

    def save(self, path):
        if self.image is None:
            raise ValueError("Read an image first.")
        with open(path, "xb") as stream:
            tifffile.imwrite(
                stream,
                self.image,
                ome=True,
                metadata={
                    "axes": "YX",
                    "PhysicalSizeX": self.pixel,
                    "PhysicalSizeY": self.pixel,
                    "Name": f"Prairie View Ch{self.channel} {self.timestamp}",
                },
            )


def calibration(app):
    x, y = [float(app.GetState("micronsPerPixel", axis)) for axis in ("XAxis", "YAxis")]
    zoom = float(app.GetState("opticalZoom"))
    if (
        not np.isfinite([x, y, zoom]).all()
        or min(x, y, zoom) <= 0
        or not np.isclose(x, y)
    ):
        raise ValueError(
            "Check Prairie View pixel calibration and optical zoom. Square pixels required."
        )
    return (
        x,
        zoom,
        int(app.GetState("linesPerFrame")),
        int(app.GetState("pixelsPerLine")),
    )


def read_app(app, channel=None, transpose_square=False):
    if channel is not None and channel not in (1, 2, 3, 4):
        raise ValueError("Choose channel 1–4.")
    if not app.Connect():
        raise RuntimeError("Start Prairie View on this computer and check PrairieLink.")
    try:
        before = calibration(app)
        pixel, zoom, h, w = before
        xyz = tuple(float(app.GetMotorPosition(axis)) for axis in "XYZ")
        if not np.isfinite(xyz).all():
            raise ValueError("Invalid motor position.")
        image = None
        transposed = False
        if channel is not None:
            image = np.array(app.GetImage(channel), dtype=np.float32, copy=True)
            if calibration(app) != before:
                raise ValueError(
                    "Scan settings changed during import. Read the frame again."
                )
            if image.shape == (w, h) and (w != h or transpose_square):
                image = image.T.copy()
                transposed = True
            if (
                image.shape != (h, w)
                or not image.size
                or not np.isfinite(image).all()
                or not np.ptp(image)
            ):
                raise ValueError(
                    "Empty, invalid or mismatched frame. Check the channel and scan dimensions."
                )
        return Snapshot(
            datetime.now().astimezone().isoformat(timespec="seconds"),
            pixel,
            zoom,
            xyz,
            channel,
            image,
            transposed,
        )
    finally:
        app.Disconnect()


def read_local(channel=None, transpose_square=False):
    if sys.platform != "win32":
        raise RuntimeError(
            "PrairieLink requires the Windows computer running Prairie View. Choose Offline for saved files."
        )
    try:
        import pythoncom
        from win32com.client import Dispatch
    except ImportError as exc:
        raise RuntimeError(
            "Install the connected extra on Windows to enable PrairieLink."
        ) from exc
    pythoncom.CoInitialize()
    try:
        return read_app(
            Dispatch("PrairieLink64.Application"), channel, transpose_square
        )
    finally:
        pythoncom.CoUninitialize()
