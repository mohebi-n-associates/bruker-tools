import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
import tifffile
from plane_finder.geometry import measure, analyze_stack, export_geometry


class TestGeometry(unittest.TestCase):
    def setUp(self):
        z, y, x = np.ogrid[:101, :63, :97]
        self.depths = np.arange(101, dtype=float)
        self.center = 50 + 0.1 * (x - 48) - 0.2 * (y - 31)
        self.data = (500 * np.exp(-0.5 * ((z - self.center) / 8) ** 2)).astype("f")

    def test_rectangular_gradient(self):
        r = measure(self.data, 2.0, self.depths)
        s = r.summary
        self.assertAlmostEqual(
            s["tilt_deg"], np.degrees(np.arctan(np.hypot(0.05, 0.1))), delta=0.1
        )
        self.assertAlmostEqual(s["delta_x_um"], 9.7, delta=0.15)
        self.assertAlmostEqual(s["delta_y_um"], -12.6, delta=0.15)
        self.assertGreater(s["corner_span_um"], s["sampled_span_um"])
        self.assertGreater(s["r_squared"], 0.99)
        self.assertTrue(np.all(r.valid))

    def test_reverse(self):
        a = measure(self.data, 2.0, self.depths)
        b = measure(self.data[::-1], 2.0, self.depths[::-1])
        for key in ["tilt_deg", "delta_x_um", "delta_y_um", "mean_thickness_um"]:
            self.assertAlmostEqual(a.summary[key], b.summary[key])
        np.testing.assert_allclose(a.mid, b.mid + 100)

    def test_no_signal_and_clipped(self):
        for data in (self.data * 0, self.data[:40], self.data * 0.01):
            with self.assertRaises(ValueError):
                measure(data, 2.0, self.depths[: len(data)])
        self.assertEqual(
            measure(self.data * 0.01, 2.0, self.depths, threshold=1).summary[
                "valid_tiles"
            ],
            256,
        )

    def test_uniform_and_export(self):
        a = np.broadcast_to(self.data[:, 31:32, 48:49], self.data.shape)
        with TemporaryDirectory() as td:
            p = Path(td) / "data.tif"
            tifffile.imwrite(p, a, photometric="minisblack")
            r = analyze_stack(p, 2.0, -2)
            self.assertIsNone(r.summary["r_squared"])
            self.assertAlmostEqual(r.summary["tilt_deg"], 0)
            self.assertAlmostEqual(r.summary["mean_thickness_um"], 40)
            out = Path(td) / "report"
            export_geometry(r, out)
            self.assertEqual(
                json.loads((out / "geometry.json").read_text())["step_um"], -2
            )
            self.assertEqual(len((out / "tiles.csv").read_text().splitlines()), 257)
            self.assertTrue((out / "geometry.png").is_file())
            with self.assertRaises(FileExistsError):
                export_geometry(r, out)

    def test_mask_and_multiple_bands(self):
        a = self.data + np.roll(self.data, 31, axis=0)
        a[:, :, :55] = 0
        r = measure(a, 2.0, self.depths)
        self.assertGreater(r.summary["multiple_band_tiles"], 0)
        self.assertLess(r.summary["valid_tiles"], 128)
        self.assertGreaterEqual(len(r.summary["warnings"]), 2)
