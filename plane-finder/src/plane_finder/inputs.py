"""Read single-channel Prairie View and grayscale TIFF inputs without hardware access."""

from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import tifffile


def pixel_size(root):
    node = root.find("./PVStateShard/PVStateValue[@key='micronsPerPixel']")
    if node is None:
        return None
    x, y = [
        float(node.find(f"IndexedValue[@index='{axis}Axis']").get("value"))
        for axis in "XY"
    ]
    if not np.isclose(x, y):
        raise ValueError("Non-square pixels are unsupported.")
    return x


def prairie_stack(path):
    root = ET.parse(path).getroot()
    frames = root.findall(".//Frame")
    if not frames or "ZSeries" not in root.find(".//Sequence").get("type", "").replace(
        "-", ""
    ):
        raise ValueError("Choose a Prairie View Z-series XML.")
    if len({e.get("channel") for f in frames for e in f.findall("File")}) != 1:
        raise ValueError("Expected the same channel in every plane.")
    images, depths, files = [], [], {}
    try:
        for frame in frames:
            entries = frame.findall("File")
            if len(entries) != 1:
                raise ValueError("Export one channel as a grayscale stack first.")
            entry = entries[0]
            key = entry.get("filename")
            if not key or Path(key).name != key:
                raise ValueError("Expected a sibling TIFF for each XML frame.")
            if key not in files:
                files[key] = tifffile.TiffFile(path.parent / key)
            page = int(entry.get("page", "1")) - 1
            if page < 0:
                raise ValueError("Invalid XML page number.")
            images.append(files[key].pages[page].asarray())
            pos = frame.findall(".//SubindexedValues[@index='ZAxis']/SubindexedValue")
            if len(pos) != 1:
                raise ValueError("Expected one stage Z coordinate per frame.")
            depths.append(float(pos[0].get("value")))
    finally:
        for file in files.values():
            file.close()
    return np.stack(images), pixel_size(root), np.array(depths)


def ome_size(pixels, axis):
    value = pixels.get("PhysicalSize" + axis)
    if value is None:
        return None
    unit = pixels.get("PhysicalSize" + axis + "Unit", "µm")
    return float(value) * {"µm": 1, "um": 1, "nm": 0.001, "mm": 1000}[unit]


def read_input(name, stack=False, xy=None, step=None, *, native=False):
    path = Path(name)
    size = depths = dz = None
    if stack and path.suffix.lower() == ".xml":
        data, size, depths = prairie_stack(path)
    elif not stack and path.suffix.lower() == ".npz":
        with np.load(path, allow_pickle=False) as archive:
            data = archive["mean"]
            if "roi_version" in archive:
                size = float(archive["pixel_um"])
        notes = path.with_name("registration_notes.json")
        if size is None and notes.exists():
            import json

            size = json.loads(notes.read_text(encoding="utf8")).get("um_per_px")
    else:
        with tifffile.TiffFile(path) as tif:
            if any(page.samplesperpixel != 1 for page in tif.pages):
                raise ValueError("Select a grayscale TIFF.")
            if tif.ome_metadata:
                pixels = ET.fromstring(tif.ome_metadata).find(".//{*}Pixels")
                if pixels is not None:
                    if (
                        int(pixels.get("SizeC", 1)) != 1
                        or int(pixels.get("SizeT" if stack else "SizeZ", 1)) > 1
                    ):
                        raise ValueError(
                            "Select one channel and one Z-stack or reference time series."
                        )
                    size, sy, dz = [ome_size(pixels, a) for a in "XYZ"]
                    if size and sy and not np.isclose(size, sy):
                        raise ValueError("Non-square pixels are unsupported.")
            if stack:
                data = np.stack([page.asarray() for page in tif.pages])
            else:
                data = np.zeros(tif.pages[0].shape, dtype=float)
                for page in tif.pages:
                    data += page.asarray()
                data /= len(tif.pages)
    size = size if xy is None else xy
    if size is None or not np.isfinite(size) or size <= 0:
        raise ValueError(
            "Enter "
            + ("stack" if stack else "reference")
            + " µm/pixel or supply calibrated metadata."
        )
    if data.ndim != (3 if stack else 2) or not np.isfinite(data).all():
        raise ValueError("Expected finite grayscale image data.")
    if stack:
        if depths is None:
            dz = dz if step is None else step
            if not dz or not np.isfinite(dz):
                raise ValueError("Enter a signed Z step or supply the Z-series XML.")
            depths = np.arange(len(data)) * dz
        if (
            len(data) < 3
            or not np.isfinite(depths).all()
            or np.diff(depths)[0] == 0
            or not np.allclose(np.diff(depths), np.diff(depths)[0])
        ):
            raise ValueError(
                "Need at least three uniformly spaced planes in acquisition order."
            )
    return (data if native else data.astype("f")), float(size), depths
