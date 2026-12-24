"""On-demand stack exploration inside Slab Geometry."""

from .quality import review_note

from datetime import datetime
from pathlib import Path
from PyQt6 import QtWidgets as Q
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from . import theme
from .leveling import SIDES, Orientation, level
from .optimization import analyze, plan, compare
from .optimization_view import TABS, draw, export


def calculate(g, raw, previous, diameter, ceiling, threshold, count, slope):
    if (
        previous is None
        or diameter != previous.summary["diameter_um"]
        or ceiling != previous.summary["input_ceiling"]
    ):
        previous = analyze(g, raw, diameter, ceiling)
        previous.summary["input_ceiling"] = ceiling
    return previous, plan(previous, threshold, count, slope)


class OptimizationPage(Q.QWidget):
    def __init__(self, parent, worker, g, raw):
        super().__init__(parent)
        self.g, self.raw = g, raw
        self.scan = self.repeat = self.result = None
        self.worker = worker(self)
        self.worker.done.connect(self.display)
        outer = theme.workspace(self)
        top = theme.header(outer, "Imaging Optimization", Path(g.summary["stack"]).name)
        self.load = Q.QPushButton("Compare stack…")
        self.load.clicked.connect(self.compare)
        top.addWidget(self.load)
        self.save = Q.QPushButton("Save report…")
        self.save.setObjectName("primary")
        self.save.clicked.connect(self.write)
        top.addWidget(self.save)
        layout = theme.body(outer)
        self.controls, bar = theme.panel(layout, Q.QHBoxLayout)

        def integer(title, lo, hi, value, suffix=""):
            bar.addWidget(theme.label(title, "label"))
            spin = Q.QSpinBox()
            spin.setRange(lo, hi)
            spin.setValue(value)
            spin.setSuffix(suffix)
            spin.valueChanged.connect(self.invalidate)
            bar.addWidget(spin)
            return spin

        self.threshold = integer("Local signal", 1, 100, 90, " %")
        self.count = integer("Planes", 1, min(8, len(raw)), 2)
        self.slope = integer("Fitted slope", -100, 200, 100, " %")
        self.slope.setToolTip(
            "Virtual reslice only. 0% is flat, 100% follows the fitted plane."
        )
        self.diameter = integer("Spot diameter", 1, 200, 12, " µm")
        self.ceiling = integer("Pixel ceiling", 0, 2147483647, 0)
        self.ceiling.setSpecialValueText("Auto")
        self.ceiling.setToolTip(
            "Auto uses the integer storage limit. Enter the known detector ceiling for lower bit depths."
        )
        self.run = Q.QPushButton("Update")
        self.run.clicked.connect(self.start)
        bar.addWidget(self.run)
        self.tabs = Q.QTabBar()
        for title in TABS:
            self.tabs.addTab(title)
        self.tabs.setTabEnabled(5, False)
        self.tabs.currentChanged.connect(self.render)
        layout.addWidget(self.tabs)
        self.mapping, mapping = theme.panel(layout, Q.QHBoxLayout)
        self.mapping.hide()

        def direction(label, values):
            mapping.addWidget(theme.label(label, "label"))
            menu = theme.Selector()
            menu.addItems(["Unknown", *values])
            mapping.addWidget(menu)
            return menu

        self.right = direction("Image right", SIDES)
        self.down = direction("Image down", SIDES)
        self.zsign = direction("Higher Z", ["Higher plane", "Lower plane"])
        mapping.addWidget(theme.label("Clockwise", "label"))
        self.angle = Q.QDoubleSpinBox()
        self.angle.setRange(-180, 180)
        self.angle.setSuffix("°")
        mapping.addWidget(self.angle)
        self.angle.setToolTip(
            "Additional clockwise rotation from the selected platform directions, viewed from above."
        )
        self.confirm = Q.QCheckBox("Verified")
        self.confirm.setToolTip(
            "I verified the image axes and physical Z sign on this setup."
        )
        self.confirm.toggled.connect(self.render)
        mapping.addWidget(self.confirm)
        for menu in (self.right, self.down, self.zsign):
            menu.currentIndexChanged.connect(self.reset_confirmation)
        self.angle.valueChanged.connect(self.reset_confirmation)

        _, surface = theme.panel(layout)
        self.canvas = FigureCanvasQTAgg(Figure(figsize=(11, 7)))
        self.canvas.setMinimumSize(925, 540)
        self.canvas.setSizePolicy(
            Q.QSizePolicy.Policy.Ignored, Q.QSizePolicy.Policy.Ignored
        )
        surface.addWidget(self.canvas, 1)
        self.caption = theme.label("")
        self.caption.setWordWrap(True)
        surface.addWidget(self.caption)
        self.start()

    def reset_confirmation(self):
        self.confirm.setChecked(False)
        self.render()

    def orientation(self):
        if not self.confirm.isChecked() or not self.valid_mapping():
            return None
        return Orientation(
            self.right.currentText(),
            self.down.currentText(),
            self.zsign.currentIndex() == 1,
            self.angle.value(),
        )

    def valid_mapping(self):
        i, j = self.right.currentIndex(), self.down.currentIndex()
        return bool(i and j and (i - j) % 2 and self.zsign.currentIndex())

    def invalidate(self):
        self.result = None
        for widget in (self.tabs, self.save, self.load):
            widget.setEnabled(False)
        self.canvas.figure.clear()
        self.canvas.draw_idle()
        self.caption.setText("Select Update to apply the new settings.")

    def start(self):
        self.invalidate()
        self.submit(
            calculate,
            (
                self.g,
                self.raw,
                self.scan,
                self.diameter.value(),
                self.ceiling.value(),
                self.threshold.value() / 100,
                self.count.value(),
                self.slope.value() / 100,
            ),
        )

    def submit(self, fn, args):
        if self.worker.isRunning():
            return
        if fn is compare:
            self.repeat = None
            self.tabs.setTabEnabled(5, False)
            self.reset_confirmation()
            self.canvas.figure.clear()
            self.canvas.draw_idle()
        self.controls.setEnabled(False)
        self.mapping.setEnabled(False)
        self.tabs.setEnabled(False)
        self.save.setEnabled(False)
        self.load.setEnabled(False)
        self.worker.calculate = fn
        self.worker.params = args
        self.caption.setText("Analyzing stack…")
        self.worker.start()

    def display(self, value):
        self.controls.setEnabled(True)
        self.mapping.setEnabled(True)
        if not isinstance(value, str):
            if self.worker.calculate is compare:
                self.repeat = value
                self.tabs.setTabEnabled(5, True)
                if self.tabs.currentIndex() != 6:
                    self.tabs.setCurrentIndex(5)
            else:
                self.scan, self.result = value
        for widget in (self.tabs, self.save, self.load):
            widget.setEnabled(self.result is not None)
        if isinstance(value, str):
            self.render()
            self.caption.setText(value)
        else:
            self.render()

    def render(self):
        if self.result is None:
            return
        tab = self.tabs.currentIndex()
        self.mapping.setVisible(tab == 6)
        self.confirm.setEnabled(self.valid_mapping())
        draw(
            self.canvas.figure,
            tab,
            self.scan,
            self.result,
            self.repeat,
            self.orientation(),
        )
        self.canvas.draw_idle()
        notes = [
            "White tiles are excluded. Dashed lines mark planned frames. Pairs use exhaustive search, then additional frames are selected greedily.",
            f"Simulations only. Fitted slope scales the tilted plane. The curved fit stays fixed. Spots use {self.result[0]['common_fraction']:.1%} common area. Missing samples are white.",
            "Bright spots are candidates. Check the circles against image features. Signal decay includes labeling and changes in tissue composition.",
            "Auto uses the integer storage maximum. Enter your detector limit for clipping. Shifts can reflect anatomy. Missing steps failed registration.",
            "Dark linear features are potential landmarks. Confirm vessel identity independently.",
            "Repeat minus original after XY translation. ΔZ uses each stack’s first frame as origin. Check orientation and overlap.",
        ]
        self.caption.setToolTip("")
        if tab == 6:
            warnings = level(
                self.g, self.result[0]["threshold"], self.repeat, self.orientation()
            )["warnings"]
            self.caption.setText(
                " ".join(warnings)
                or "Top view • Front faces the operator. Verify perpendicular axes and physical Z sign on a known target. Recheck after any rotation."
            )
            return
        if tab == 5:
            notes[5] = Path(self.repeat[0]["path"]).name + " · " + notes[5]
        if tab == 1:
            cv = self.scan.summary["surface_cv_um"]
            if cv and cv[1] >= cv[0]:
                notes[tab] += " Curvature did not reduce held-out error."
        flags = self.scan.summary["quality_flags"]
        self.caption.setToolTip(
            "\n".join(f"#{f['frame']} · {', '.join(f['reasons'])}" for f in flags)
        )
        self.caption.setText(
            " ".join(
                filter(
                    None,
                    [
                        review_note(flags) if tab in (1, 5) else "",
                        notes[tab],
                        *self.g.summary["warnings"],
                    ],
                )
            )
        )

    def compare(self):
        path, _ = Q.QFileDialog.getOpenFileName(
            self, "Choose repeat stack", "", "Z-stack (*.xml *.tif *.tiff)"
        )
        if not path:
            return
        xy = step = None
        if Path(path).suffix.lower() != ".xml":
            # Offer explicit overrides for uncalibrated repeat TIFF files.
            xy, ok = Q.QInputDialog.getDouble(
                self, "Repeat TIFF", "µm/pixel (0 uses metadata)", 0, 0, 10000, 7
            )
            if not ok:
                return
            step, ok = Q.QInputDialog.getDouble(
                self,
                "Repeat TIFF",
                "Signed Z step in µm (0 uses metadata)",
                0,
                -10000,
                10000,
                6,
            )
            if not ok:
                return
        self.submit(compare, (self.scan, path, xy or None, step or None))

    def write(self):
        path = Q.QFileDialog.getExistingDirectory(
            self, "Save a new optimization folder in…"
        )
        if path:
            folder = Path(path) / datetime.now().strftime("Optimization-%Y%m%d-%H%M%S")
            try:
                export(folder, self.scan, self.result, self.repeat, self.orientation())
                Q.QMessageBox.information(self, "Saved", str(folder))
            except Exception as exc:
                Q.QMessageBox.warning(self, "Save failed", str(exc))
