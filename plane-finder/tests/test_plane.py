import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
import tifffile

from plane_finder.inputs import read_input
from plane_finder.match import match
from plane_finder.view import export


class PlaneTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.vol = gaussian_filter(
            np.random.default_rng(8).normal(size=(25, 128, 144)).astype("f"), (2, 2, 2)
        )

    def test_scaled_tiff(self):
        ref = self.folder / "ref.ome.tif"
        tifffile.imwrite(
            ref,
            cv2.resize(self.vol[9], (72, 64), interpolation=cv2.INTER_AREA),
            metadata=dict(PhysicalSizeX=2.0, PhysicalSizeY=2.0),
        )
        image, p, _ = read_input(ref)
        result = match(image, p, self.vol, 1, np.arange(25), False)
        self.assertEqual(result.summary["intensity_frame"], 10)
        self.assertGreater(result.summary["intensity_r"], 0.95)
        export(result, self.folder / "report")
        self.assertEqual(read_input(self.folder / "report/best.ome.tif")[1], 1)
        with self.assertRaises(FileExistsError):
            export(result, self.folder / "report")

    def test_oblique_reverse_z(self):
        y, x = np.indices(self.vol.shape[1:])
        ref = map_coordinates(
            self.vol, [12 + 0.035 * (x - 72) - 0.032 * (y - 64), y, x], order=1
        )
        r = match(ref, 1, self.vol, 1, 100 - np.arange(25))
        self.assertAlmostEqual(r.summary["center_frame"], 13, delta=0.6)
        self.assertAlmostEqual(
            r.summary["delta_x_um"], -0.035 * (r.ref.shape[1] - 1), delta=0.8
        )
        self.assertAlmostEqual(
            r.summary["delta_y_um"], 0.032 * (r.ref.shape[0] - 1), delta=0.8
        )
        self.assertGreater(r.summary["tilted_r"], r.summary["flat_r"])
        self.assertAlmostEqual(r.summary["span_um"], np.ptp(r.depth_map), places=4)

        self.assertEqual(r.frame_at(72, 64), 13)
        angles, scores = r.tilt_curve.T
        self.assertIn(0, angles)
        self.assertAlmostEqual(
            scores[np.argmin(abs(angles - r.summary["tilt_deg"]))],
            r.summary["tilted_r"],
            places=5,
        )
        self.assertGreater(scores[angles > 0].max(), scores[angles < 0].max())
        export(r, self.folder / "fit")
        self.assertTrue((self.folder / "fit/tilt-map.png").is_file())
        np.testing.assert_allclose(
            np.loadtxt(self.folder / "fit/tilt-curve.csv", delimiter=",", skiprows=1),
            r.tilt_curve,
        )

    def test_xml(self):
        tifffile.imwrite(self.folder / "data.tif", self.vol, photometric="minisblack")
        xml = self.folder / "data.xml"
        frames = "".join(
            f'<Frame><File filename="data.tif" page="{i + 1}"/><SubindexedValues index="ZAxis"><SubindexedValue value="{300 - i}"/></SubindexedValues></Frame>'
            for i in range(25)
        )
        xml.write_text(
            '<PVScan><PVStateShard><PVStateValue key="micronsPerPixel"><IndexedValue index="XAxis" value="2"/><IndexedValue index="YAxis" value="2"/></PVStateValue></PVStateShard><Sequence type="ZSeries">'
            + frames
            + "</Sequence></PVScan>"
        )
        volume, p, d = read_input(xml, True)
        self.assertEqual(p, 2)
        np.testing.assert_array_equal(d, 300 - np.arange(25))
        np.testing.assert_equal(volume, self.vol)
        xml.write_text(xml.read_text().replace('value="299"', 'value="290"'))
        with self.assertRaises(ValueError):
            read_input(xml, True)

    def test_missing_metadata(self):
        p = self.folder / "data.tif"
        tifffile.imwrite(p, self.vol, photometric="minisblack")
        with self.assertRaises(ValueError):
            read_input(p, True)
        with self.assertRaises(ValueError):
            read_input(p, True, 1)
        np.testing.assert_array_equal(read_input(p, True, 1, -2)[2], -2 * np.arange(25))
        np.testing.assert_allclose(
            read_input(p, xy=1)[0], self.vol.mean(0, dtype=float), atol=1e-6
        )

    def test_flat_image(self):
        with self.assertRaises(ValueError):
            match(np.zeros((80, 80)), 1, self.vol, 1, np.arange(25))

    def test_translation_and_rotation(self):
        m = cv2.getRotationMatrix2D((72, 64), 1.2, 1)
        m[:, 2] += [6, -5]
        ref = cv2.warpAffine(self.vol[15], m, (144, 128))
        result = match(ref, 1, self.vol, 1, np.arange(25), False)
        self.assertEqual(result.summary["intensity_frame"], 16)
        self.assertAlmostEqual(result.summary["rotation_deg"], 1.2, delta=0.5)
