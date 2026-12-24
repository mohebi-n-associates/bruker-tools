import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import tifffile

from plane_finder.quality import flag_frames, review_note
from plane_finder.geometry import measure
from plane_finder.leveling import Orientation, level
from plane_finder.optimization import (
    analyze,
    choose,
    compare,
    landmarks,
    plan,
    quadratic_image,
    spots,
    translation,
)
from plane_finder.optimization_view import export


class OptimizationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        z, y, x = np.ogrid[:65, :96, :128]
        cls.depth = np.arange(65) * 1.5
        texture = np.random.default_rng(127).uniform(600, 1200, (96, 128))
        center = 32 + 0.18 * (x - 64) - 0.06 * (y - 48)
        cls.raw = (texture * np.exp(-0.5 * ((z - center) / 5) ** 2)).astype("uint16")
        cls.g = measure(cls.raw, 2.0, cls.depth)
        cls.g.summary.update(z_origin="first plane", stack="sample.tif")
        cls.scan = analyze(cls.g, cls.raw)

    def test_exhaustive_pair_beats_greedy(self):
        scores = np.array([[1, 1, 1, 1, 0, 0], [1, 1, 0, 0, 1, 0], [0, 0, 1, 1, 0, 1]])
        self.assertEqual(choose(scores, 0.9, 2), (0, [1, 2]))
        self.assertEqual(choose(scores, 0.9, 3), (0, [0, 1, 2]))
        with self.assertRaises(ValueError):
            choose(scores, 0.9, 4)

    def test_virtual_plane_and_reverse(self):
        info, _, image, _ = plan(self.scan)
        self.assertGreater(info["virtual_coverage"], 0.98)
        self.assertGreater(info["virtual_coverage"], info["coverage"])
        self.assertGreater(info["coverage"], info["single_coverage"])
        rev = self.raw[::-1]
        scan = analyze(measure(rev, 2.0, self.depth[::-1]), rev)
        back, _, other, _ = plan(scan)
        np.testing.assert_allclose(image, other, atol=0.01)
        self.assertAlmostEqual(info["angle_deg"], back["angle_deg"])
        self.assertLess(back["z_um"][1], back["z_um"][0])
        info, _, flat, _ = plan(self.scan, count=1, slope=0)
        self.assertEqual(info["flat_spots"], info["virtual_spots"])
        np.testing.assert_array_equal(flat, self.raw[info["single"] - 1])
        self.assertLess(self.scan.summary["surface_cv_um"][0], 1)

    def test_curvature_and_signed_depth(self):
        z, y, x = np.ogrid[:65, :96, :128]
        center = 32 + 0.004 * (x - 64) ** 2 - 0.005 * (y - 48) ** 2
        raw = (1000 * np.exp(-0.5 * ((z - center) / 4) ** 2)).astype("uint16")
        images = []
        for order in [1, -1]:
            data = raw[::order]
            scan = analyze(measure(data, 2, self.depth[::order]), data)
            plane, curve = scan.summary["surface_cv_um"]
            self.assertLess(curve, plane)
            info = plan(scan)[0]
            self.assertGreater(info["quadratic_coverage"], 0.98)
            self.assertGreater(info["quadratic_coverage"], info["virtual_coverage"])
            images.append(quadratic_image(scan, info))
            self.assertGreater(images[-1].mean(), 980)
        np.testing.assert_allclose(*images, atol=0.01)
        scan.summary["surface_cv_um"] = None
        info = plan(scan)[0]
        self.assertIsNone(info["quadratic_coverage"])
        self.assertIsNone(quadratic_image(scan, info))

    def test_quality_flags(self):
        curves = dict(
            sharpness=np.arange(100, 75, -1, dtype=float),
            spots=np.full(25, 100),
            dx_um=np.zeros(25),
            dy_um=np.zeros(25),
        )
        self.assertEqual(flag_frames(curves, 2), [])
        curves["sharpness"][6:10] *= 0.75
        curves["spots"][6:10] = 70
        curves["dy_um"][16] = 4
        flags = flag_frames(curves, 2)
        self.assertEqual([f["frame"] for f in flags], [7, 8, 9, 10, 17])
        self.assertIn("7–10", review_note(flags))
        self.assertIn("17 (unusual XY step)", review_note(flags))
        raw = self.raw.copy()
        raw[32] = 0
        scan = analyze(self.g, raw)
        self.assertEqual(scan.curves["review"][32], 1)
        self.assertEqual(plan(scan)[0]["frames"], plan(self.scan)[0]["frames"])

    def test_candidates_and_ridge(self):
        y, x = np.indices((96, 96))
        image = sum(
            100 * np.exp(-((y - i) ** 2 + (x - i) ** 2) / 8) for i in [20, 60]
        ).astype("f")
        np.testing.assert_array_equal(spots(image, 2, 10), [[20, 20], [60, 60]])
        ridge = landmarks((100 - 80 * np.exp(-((x - 45) ** 2) / 32)).astype("f"), 1.0)
        self.assertEqual(int(ridge.mean(0).argmax()), 45)
        self.assertGreater(ridge.max(), 0)

    def test_shift_and_quality(self):
        a = self.scan.projection
        dx, dy, r = translation(a, np.roll(a, (3, -5), axis=(0, 1)))
        self.assertGreater(r, 0.1)
        np.testing.assert_allclose([dx, dy], [-5, 3], atol=0.4)
        self.assertEqual(translation(a * 0, a * 0)[2], 0)
        self.assertEqual(self.scan.summary["ceiling"], 65535)
        self.assertIsNone(analyze(self.g, self.raw.astype("f")).summary["ceiling"])
        qc = analyze(self.g, self.raw, ceiling=800)
        self.assertGreater(qc.curves["ceiling_pct"].max(), 0)
        self.assertLess(qc.summary["decay_log_per_um"], 0)
        self.assertEqual(qc.summary["boundary_tiles"], 0)

    def test_repeat_and_export(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "second.tif"
            data = np.roll(self.raw, (3, 2, -4), axis=(0, 1, 2))
            data[:3] = 0
            data[:, :2] = 0
            data[:, :, -4:] = 0
            tifffile.imwrite(path, data, photometric="minisblack")
            with self.assertRaisesRegex(ValueError, "dimensions"):
                compare(self.scan, path, 1, 1.5)
            repeat = compare(self.scan, path, 2, 1.5)
            d = repeat[0]
            np.testing.assert_allclose([d["dx_um"], d["dy_um"]], [-8, 4], atol=0.8)
            self.assertAlmostEqual(d["relative_z_offset_um"], 4.5, delta=0.7)
            self.assertLess(d["rms_um"], 1)
            folder = Path(root) / "report"
            export(folder, self.scan, plan(self.scan), repeat)
            info = json.loads((folder / "analysis.json").read_text())
            self.assertEqual(info["repeat"], d)
            self.assertEqual(info["leveling"]["tiles"], d["common_tiles"])
            self.assertIsNone(info["leveling"]["correction"])
            self.assertAlmostEqual(
                info["leveling"]["before"]["tilt_deg"],
                info["leveling"]["after"]["tilt_deg"],
                delta=0.3,
            )
            self.assertTrue((folder / "Leveling.png").exists())
            self.assertEqual(len(list(folder.glob("*.png"))), 7)
            self.assertEqual(len((folder / "frames.csv").read_text().splitlines()), 66)
            self.assertEqual(tifffile.imread(folder / "virtual.tif").shape, (96, 128))
            np.testing.assert_allclose(
                tifffile.imread(folder / "quadratic.tif"),
                quadratic_image(self.scan, info["plan"]),
            )
            header = (folder / "frames.csv").read_text().splitlines()[0].split(",")
            self.assertIn("review", header)
            self.assertIn("quadratic_coverage", header)
            with self.assertRaises(FileExistsError):
                export(folder, self.scan, plan(self.scan))

    def test_controls_and_recalculation(self):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from plane_finder.gui import Window, Q
        from types import SimpleNamespace

        app = Q.QApplication.instance() or Q.QApplication([])

        def finish(window):
            self.assertTrue(window.worker.wait(10000))
            app.processEvents()
            self.assertTrue(window.save.isEnabled(), window.caption.text())

        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.tif"
            tifffile.imwrite(path, self.raw, photometric="minisblack")
            parent = Window(
                SimpleNamespace(
                    reference="",
                    stack=str(path),
                    ref_xy=None,
                    stack_xy=2.0,
                    step=1.5,
                    no_tilt=False,
                ),
                None,
            )
            self.assertEqual(
                [parent.pages.tabText(i) for i in range(parent.pages.count())],
                [
                    "Plane Match",
                    "ROI Recovery",
                    "Tilt Map",
                    "Slab Geometry",
                    "Imaging Optimization",
                ],
            )
            self.assertFalse(parent.optimization_tabs.isEnabled())
            parent.pages.setCurrentWidget(parent.geometry_tabs)
            geom = parent.geometry_tabs.currentWidget()
            finish(geom)
            self.assertTrue(geom.optimize.isEnabled())
            self.assertTrue(parent.optimization_tabs.isEnabled())
            parent.pages.setCurrentWidget(parent.optimization_tabs)
            win = parent.optimization_tabs.currentWidget()
            finish(win)
            self.assertFalse(win.tabs.isTabEnabled(5))
            win.tabs.setCurrentIndex(6)
            win.right.setCurrentIndex(1)
            win.down.setCurrentIndex(3)
            win.zsign.setCurrentIndex(1)
            self.assertFalse(win.confirm.isEnabled())
            win.down.setCurrentIndex(2)
            win.confirm.click()
            self.assertIsNotNone(win.orientation())
            win.angle.setValue(45)
            self.assertIsNone(win.orientation())
            win.count.setValue(8)
            win.slope.setValue(0)
            self.assertFalse(win.save.isEnabled())
            win.run.click()
            finish(win)
            self.assertEqual(len(win.result[0]["frames"]), 8)
            self.assertEqual(win.result[0]["angle_deg"], 0)
            parent.pages.setCurrentIndex(0)
            parent.open_geometry()
            self.assertIs(parent.geometry_tabs.currentWidget(), geom)
            geom.optimize.click()
            self.assertIs(parent.optimization_tabs.currentWidget(), win)
            self.assertEqual(win.tabs.currentIndex(), 6)
            self.assertEqual(parent.pages.count(), 5)
            self.assertEqual(parent.optimization_tabs.count(), 1)
            parent.optimization_tabs.tabCloseRequested.emit(0)
            self.assertIs(parent.pages.currentWidget(), parent.geometry_tabs)
            geom.threshold.setText("10")
            self.assertFalse(geom.optimize.isEnabled())
            self.assertFalse(parent.optimization_tabs.isEnabled())
            parent.geometry_tabs.tabCloseRequested.emit(0)
            self.assertIs(parent.pages.currentWidget(), parent.match_page)
            self.assertEqual(parent.pages.count(), 5)
            parent.close()

    def test_orientation(self):
        np.testing.assert_allclose(
            Orientation("Front", "Right", True).transform([1, 2]), [2, 1]
        )
        np.testing.assert_allclose(
            Orientation("Right", "Front", True, 90).transform([1, 2]), [-2, 1]
        )
        np.testing.assert_allclose(
            Orientation("Right", "Back", False).transform([1, 2]), [-1, 2]
        )
        with self.assertRaises(ValueError):
            Orientation("Left", "Right", True).transform([1, 2])
        self.assertIsNone(level(self.g, 0.9)["correction"])
        axes = Orientation("Right", "Front", True)
        result = level(self.g, 0.9, orientation=axes)
        self.assertLess(result["correction"]["right_relative_to_left_deg"], 0)
        self.assertGreater(result["correction"]["front_relative_to_back_deg"], 0)
        reverse = measure(self.raw[::-1], 2.0, self.depth[::-1])
        self.assertAlmostEqual(
            level(reverse, 0.9, orientation=axes)["correction"][
                "right_relative_to_left_deg"
            ],
            result["correction"]["right_relative_to_left_deg"],
        )
        self.assertAlmostEqual(
            result["original_full_field_prediction"],
            plan(self.scan)[0]["virtual_coverage"],
        )

    def test_level_repeat(self):
        axes = Orientation("Right", "Front", True)
        g = self.g
        diff = -0.5 * (g.plane - g.summary["center_um"])
        repeat = (
            {"path": "half.tif", "warnings": []},
            diff,
            np.zeros_like(diff),
            g.profiles[:, g.valid],
        )
        report = level(g, 0.9, repeat, axes)
        self.assertAlmostEqual(
            report["after"]["gradient"][0], 0.5 * report["before"]["gradient"][0]
        )
        self.assertIsNotNone(report["correction"])
        np.copyto(diff, -g.mid)
        self.assertIsNone(level(g, 0.9, repeat, axes)["correction"])
        diff[:] = 0.0
        diff[6:] = np.nan
        small = (*repeat[:3], g.profiles[:, np.isfinite(diff)])
        self.assertIsNone(level(g, 0.9, small, axes)["correction"])
