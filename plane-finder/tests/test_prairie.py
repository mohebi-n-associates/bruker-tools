from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import tifffile
from plane_finder.prairie import read_app, read_local
from plane_finder.inputs import read_input
from plane_finder.__main__ import analyze


class App:
    def __init__(self):
        self.frame = np.random.default_rng(81).normal(size=(96, 112))
        self.open = False
        self.calls = []

    def Connect(self):
        self.open = True
        return True

    def Disconnect(self):
        self.open = False

    def GetState(self, key, index=None):
        return str(
            dict(
                pixelsPerLine=self.frame.shape[1],
                linesPerFrame=self.frame.shape[0],
                micronsPerPixel=1.5,
                opticalZoom=2,
            )[key]
        )

    def GetMotorPosition(self, axis):
        return "XYZ".index(axis)

    def GetImage(self, ch):
        self.calls.append(ch)
        return self.frame.T


class PrairieTests(unittest.TestCase):
    def test_settings(self):
        app = App()
        status = read_app(app)
        self.assertEqual(status.xyz, (0, 1, 2))
        self.assertEqual(status.zoom, 2)
        self.assertFalse(app.open)
        self.assertEqual(app.calls, [])

    def test_snapshot(self):
        app = App()
        s = read_app(app, 2)
        self.assertFalse(app.open)
        self.assertEqual(app.calls, [2])
        self.assertTrue(s.transposed)
        np.testing.assert_allclose(s.image, app.frame)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "ref.ome.tif"
            s.save(out)
            im, pixel, _ = read_input(out)
            self.assertEqual(pixel, 1.5)
            np.testing.assert_array_equal(im, s.image)
            with self.assertRaises(FileExistsError):
                s.save(out)
            vol = np.random.default_rng(7).normal(size=(9, *im.shape)).astype("f")
            vol[4] = im
            stack = Path(tmp) / "stack.tif"
            tifffile.imwrite(stack, vol, photometric="minisblack")
            r = analyze(s, stack, stack_xy=1.5, step=1, tilt=False)
            self.assertEqual(r.summary["intensity_frame"], 5)
            self.assertEqual(r.summary["reference"]["channel"], 2)

    def test_failed_read_disconnects(self):
        app = App()
        app.frame.fill(0)
        with self.assertRaises(ValueError):
            read_app(app, 2)
        self.assertFalse(app.open)
        with patch.object(app, "GetImage", side_effect=RuntimeError("COM error")):
            with self.assertRaises(RuntimeError):
                read_app(app, 2)
        self.assertFalse(app.open)

    def test_nonwindows(self):
        with patch("plane_finder.prairie.sys.platform", "darwin"):
            with self.assertRaisesRegex(RuntimeError, "Windows"):
                read_local()

    def test_square(self):
        app = App()
        app.frame = app.frame[:, :96]
        np.testing.assert_allclose(read_app(app, 2, True).image, app.frame)
        np.testing.assert_allclose(read_app(app, 2).image, app.frame.T)

    def test_ui_mode_switch(self):
        import os
        from types import SimpleNamespace

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from plane_finder.gui import Window, Q
        from PyQt6.QtTest import QSignalSpy

        qt = Q.QApplication.instance() or Q.QApplication([])
        args = SimpleNamespace(
            reference="old.tif",
            stack="stack.xml",
            ref_xy=None,
            stack_xy=None,
            step=None,
            no_tilt=False,
            connected=False,
        )
        win = Window(args, analyze)
        self.assertTrue(win.link.isHidden())
        with patch("plane_finder.gui.read_local", return_value=read_app(App(), 2)):
            win.mode.setCurrentIndex(1)
            win.link.setEnabled(True)
            spy = QSignalSpy(win.reader.finished)
            win.import_frame.click()
            if not len(spy):
                self.assertTrue(spy.wait(3000))
            qt.processEvents()
            self.assertTrue(win.use_frame.isChecked())
            self.assertFalse(win.paths[0].isEnabled())
            win.mode.setCurrentIndex(0)
            self.assertIsNone(win.snapshot)
            self.assertTrue(win.paths[0].isEnabled())
            self.assertEqual(win.paths[0].text(), "old.tif")
        win.close()
