import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import tifffile
from plane_finder.geometry import measure, export_geometry
from plane_finder.uniformity import add_calibration


class UniformityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.file = self.directory / "reference.ome.tif"
        self.z = np.arange(81, dtype=float)
        self.band = 500 * np.exp(-0.5 * ((self.z[:, None, None] - 40) / 7) ** 2)
        self.result = measure(self.band * np.ones((63, 97)), 1, self.z)

    def test_uniform_rectangular(self):
        r = self.result
        self.assertAlmostEqual(r.summary["thickness"]["cv_percent"], 0)
        self.assertAlmostEqual(r.field.metrics["centroid_offset_um"], 0)
        self.assertAlmostEqual(r.field.metrics["edge_percent"], 100)
        for values in r.field.profiles.values():
            np.testing.assert_allclose(values[:, 1], 100)

    def test_edges_preserved(self):
        scale = np.full((16, 16), 0.1)
        scale[2:-2, 2:-2] = 1
        scale[-2:] = 0.15
        r = measure(self.band * scale, 1, self.z)
        self.assertEqual(r.valid.sum(), 144)
        self.assertAlmostEqual(r.field.metrics["edge_percent"], 10)
        self.assertAlmostEqual(r.field.metrics["bottom_percent"], 15)
        self.assertGreater(r.field.metrics["centroid_y_um"], 0)

    def test_blank_center(self):
        scale = np.ones((16, 16))
        scale[6:10, 6:10] = 0
        r = measure(self.band * scale, 1, self.z)
        self.assertIsNone(r.field)
        self.assertTrue(r.summary["warnings"])

    def test_flat_field_export(self):
        original = self.result.field.percent.copy()
        image = np.ones((63, 97), dtype=np.uint16) * 200
        image[:, 0:12] = 100
        tifffile.imwrite(self.file, image)
        add_calibration(self.result, self.file)
        self.assertAlmostEqual(self.result.calibration.metrics["left_percent"], 50)
        np.testing.assert_array_equal(original, self.result.field.percent)
        out = self.directory / "out"
        export_geometry(self.result, out)
        gain = np.loadtxt(out / "calibration.csv", delimiter=",", skiprows=1)
        self.assertAlmostEqual(gain[0, -1], 2)
        for name in ["field", "calibration"]:
            self.assertTrue((out / (name + ".png")).exists())
            self.assertTrue((out / (name + "-profiles.csv")).exists())

    def test_reject_wrong_calibration(self):
        for a, size in [
            (np.zeros((63, 97)), 1),
            (np.ones((16, 16)), 1),
            (np.ones((63, 97)), 2),
            (np.ones((3, 63, 97)), 1),
        ]:
            tifffile.imwrite(
                self.file,
                a,
                photometric="minisblack",
                metadata={"PhysicalSizeX": size, "PhysicalSizeY": size},
            )
            with self.assertRaises(ValueError):
                add_calibration(self.result, self.file)
        self.assertIsNone(self.result.calibration)
