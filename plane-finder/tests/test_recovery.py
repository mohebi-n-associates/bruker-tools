import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import tifffile

from plane_finder.inputs import read_input
from plane_finder.reference import suite2p, save_reference, load_reference
from plane_finder.recovery import recover, tilted_choice
from plane_finder.recovery_view import export


class TestRecovery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        y, x = np.indices((96, 96))
        rng = np.random.default_rng(193)
        mean = rng.normal(50, 2, x.shape)
        stats = []
        for i, j in [
            (22, 27),
            (42, 39),
            (68, 66),
            (32, 63),
            (61, 30),
            (32, 43),
            (69, 45),
            (2, 2),
        ]:
            d = (y - i) ** 2 + (x - j) ** 2
            mean += 140 * np.exp(-d / 7)
            yy, xx = np.where(d < 10)
            stats.append(dict(ypix=yy, xpix=xx))
        self.mean = mean.astype("f")
        np.save(self.p / "stat.npy", stats)
        np.save(self.p / "iscell.npy", np.array([[1, 0.96], [0, 0.3]] + [[1, 0.7]] * 6))
        np.save(self.p / "ops.npy", {"meanImg": self.mean})
        np.save(self.p / "spks.npy", np.arange(8)[:, None])
        self.ref = suite2p(self.p, 1.5)
        self.path = self.p / "z.tif"
        stack = rng.normal(50, 4, (11, 96, 96)).astype("f")
        stack[5] = np.roll(self.mean, (2, -3), (0, 1))
        tifffile.imwrite(self.path, stack, photometric="minisblack")

    def test_reference_roundtrip_and_scale(self):
        folder = self.p / "reference"
        save_reference(self.ref, folder)
        with self.assertRaises(FileExistsError):
            save_reference(self.ref, folder)
        loaded = load_reference(folder / "reference.npz")
        np.testing.assert_array_equal(loaded.ids, [0, 2, 3, 4, 5, 6, 7])
        self.assertEqual(len((folder / "cells.csv").read_text().splitlines()), 8)
        for path in (folder / "reference.npz", folder / "reference.ome.tif"):
            mean, p, _ = read_input(path)
            self.assertEqual(p, 1.5)
            np.testing.assert_array_equal(mean, self.mean)
        np.testing.assert_array_equal(loaded.select("High confidence"), [0])
        np.testing.assert_array_equal(loaded.select("High activity"), [5, 6])
        np.testing.assert_array_equal(loaded.select("Task IDs", "0, 3"), [0, 2])
        with self.assertRaises(ValueError):
            loaded.select("Manual IDs", "1")
        with self.assertRaises(ValueError):
            loaded.select("Manual IDs", "0", True)

    def test_curated_order_and_mean(self):
        np.savez(
            self.p / "accepted_cells.npz",
            suite2p_index=self.ref.ids[::-1],
            cell_ids=np.arange(1, 8),
            n_events=np.arange(7),
        )
        np.savez(self.p / "stable_images.npz", mean=self.mean + 1)
        (self.p / "registration_notes.json").write_text('{"um_per_px":1.2}')
        ref = suite2p(self.p)
        self.assertEqual(ref.pixel_um, 1.2)
        np.testing.assert_array_equal(ref.mean, self.mean + 1)
        self.assertEqual(ref.activity[0], 6)
        self.assertEqual(ref.select("Task IDs", "7", True).item(), 0)
        np.savez(
            self.p / "accepted_cells.npz", suite2p_index=[0], cell_ids=[1], n_events=[0]
        )
        with self.assertRaises(ValueError):
            suite2p(self.p)

    def test_recovery_and_export(self):
        result = recover(self.ref, self.path, 1.5, -2)
        self.assertEqual(result.summary["frame"], 6)
        self.assertEqual(result.summary["z_um"], -10)
        self.assertEqual(result.summary["candidates"], 6)
        self.assertEqual(result.summary["excluded_suite2p_ids"], [7])
        self.assertAlmostEqual(result.rows[0]["stack_x_px"], 24, delta=0.6)
        self.assertAlmostEqual(result.rows[0]["stack_y_px"], 24, delta=0.6)
        out = self.p / "report"
        export(result, out)
        self.assertEqual(json.loads((out / "summary.json").read_text())["frame"], 6)
        self.assertEqual(len((out / "rois.csv").read_text().splitlines()), 7)
        np.testing.assert_array_equal(
            np.load(out / "profiles.npz")["visible"], result.visible
        )
        self.assertEqual(read_input(out / "best.ome.tif")[1], 1.5)
        result = recover(self.ref, self.path, 1.5, 2, "Manual IDs", "2")
        self.assertEqual(result.summary["assessed"], 1)
        self.assertEqual(result.summary["angle_deg"], 0)

    def test_tilted_search(self):
        pts = np.array([(x, y) for x in [0, 50, 100] for y in [0, 100]])
        visible = np.zeros((17, 6), bool)
        visible[[6, 6, 8, 8, 10, 10], np.arange(6)] = True
        self.assertEqual(
            tilted_choice(visible, visible.astype(float), pts, (101, 101)),
            ((8, 4, 0), 6),
        )

    def test_scale_priority(self):
        np.savez(self.p / "stable_images.npz", mean=self.mean)
        np.save(self.p / "ops.npy", {"pixel_size_um": 1.3})
        notes = self.p / "registration_notes.json"
        notes.write_text('{"um_per_px":1.2}')
        ref = suite2p(self.p)
        self.assertEqual((ref.pixel_um, ref.scale_source), (1.2, notes.name))
        notes.write_text('{"um_per_px":-1}')
        ref = suite2p(self.p)
        self.assertEqual(ref.pixel_um, 1.3)
        self.assertIn("ops.npy", ref.scale_source)
        self.assertEqual(suite2p(self.p, 1.4).pixel_um, 1.4)

    def test_acquisition_scale(self):
        raw = self.p / "raw"
        raw.mkdir()
        np.save(self.p / "ops.npy", {"meanImg": self.mean, "data_path": [str(raw)]})
        xml = """<PVScan><PVStateShard>
        <PVStateValue key="pixelsPerLine" value="96"/>
        <PVStateValue key="micronsPerPixel">
        <IndexedValue index="XAxis" value="1.25"/>
        <IndexedValue index="YAxis" value="1.25"/>
        </PVStateValue></PVStateShard><Sequence type="TSeries"/></PVScan>"""
        (raw / "movie.xml").write_text(xml)
        other = raw / "other.xml"
        other.write_text(xml.replace("TSeries", "ZSeries").replace("1.25", "2"))
        ref = suite2p(self.p)
        self.assertEqual((ref.pixel_um, ref.scale_source), (1.25, "movie.xml"))
        for bad in (
            xml.replace("1.25", "2"),
            xml.replace("96", "192"),
            xml.replace("1.25", "2", 1),
        ):
            other.write_text(bad)
            with self.assertRaises(ValueError):
                suite2p(self.p)

    def test_invalid_reference(self):
        with self.assertRaises(ValueError):
            suite2p(self.p)
        self.ref.y[0] = -1
        with self.assertRaises(ValueError):
            self.ref.validate()
        np.savez(self.p / "fake.npz", mean=self.mean)
        with self.assertRaises(ValueError):
            load_reference(self.p / "fake.npz")

    def test_gui_reuse(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from plane_finder.gui import Window, Q
        from plane_finder.__main__ import analyze

        app = Q.QApplication.instance() or Q.QApplication([])
        main = Window(
            SimpleNamespace(
                reference="",
                stack=str(self.path),
                ref_xy=None,
                stack_xy=1.5,
                step=2,
                no_tilt=False,
                connected=False,
            ),
            analyze,
        )
        from plane_finder.match import match

        stack = tifffile.imread(self.path)
        main.show_result(match(self.mean, 1.5, stack, 1.5, np.arange(len(stack))))
        self.assertTrue(main.pages.isTabEnabled(main.map_index))
        main.open_map()
        axes = main.map_axes
        self.assertIsNotNone(axes)
        main.choose_frame(SimpleNamespace(inaxes=axes, button=1, xdata=30, ydata=30))
        self.assertIs(main.pages.currentWidget(), main.match_page)
        frame = main.slider.value()
        win = main.recovery
        main.pages.setCurrentWidget(win)
        notes = self.p / "registration_notes.json"
        notes.write_text('{"um_per_px":1.2}')
        with (
            patch.object(
                Q.QFileDialog, "getExistingDirectory", return_value=str(self.p)
            ),
            patch.object(
                Q.QMessageBox, "question", return_value=Q.QMessageBox.StandardButton.Yes
            ),
            patch.object(
                Q.QInputDialog, "getDouble", return_value=(1.5, True)
            ) as prompt,
        ):
            win.import_folder()
            self.assertTrue(win.worker.wait(5000))
            app.processEvents()
            prompt.assert_not_called()
            self.assertIn("1.2 µm/px", win.source.text())
            self.assertIn(notes.name, win.source.text())
            notes.unlink()
            win.import_folder()
            self.assertTrue(win.worker.wait(5000))
            app.processEvents()
            prompt.assert_called_once()
            self.assertTrue(win.worker.wait(5000))
            app.processEvents()
            self.assertEqual(win.ref.pixel_um, 1.5)
            self.assertIn("Manual", win.source.text())
        save_reference(self.ref, self.p / "saved")
        win.submit(load_reference, (self.p / "saved/reference.npz",))
        self.assertTrue(win.worker.wait(5000))
        app.processEvents()
        self.assertTrue(win.run.isEnabled())
        win.run.click()
        self.assertTrue(win.worker.wait(5000))
        app.processEvents()
        self.assertTrue(win.save.isEnabled(), win.status.text())
        y, x = win.result.masks[0]
        win.clicked(
            SimpleNamespace(inaxes=win.canvas.figure.axes[1], xdata=x[0], ydata=y[0])
        )
        self.assertEqual(win.tabs.currentIndex(), 1)
        win.inspector.setCurrentIndex(2)
        result = win.result
        main.pages.setCurrentWidget(main.match_page)
        self.assertEqual(main.slider.value(), frame)
        main.open_map()
        self.assertIs(main.map_axes, axes)
        main.pages.setCurrentWidget(main.match_page)
        main.paths[1].setText("another.xml")
        self.assertFalse(main.pages.isTabEnabled(main.map_index))
        main.pages.setCurrentWidget(win)
        self.assertIs(win.result, result)
        self.assertEqual(win.inspector.currentIndex(), 2)
        self.assertEqual(win.tabs.currentIndex(), 1)
        self.assertEqual(win.path.text(), str(self.path))
        win.tabs.setCurrentIndex(2)
        win.group.setCurrentIndex(4)
        self.assertFalse(win.save.isEnabled())
        self.assertTrue(win.ids.isEnabled())
        self.assertFalse(win.use_match.isHidden())
        win.use_match.click()
        self.assertTrue(win.use_match.isHidden())
        self.assertEqual(win.path.text(), "another.xml")
        self.assertIsNotNone(win.ref)
        main.close()
