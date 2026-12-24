from .quality import review_note
import sys
from functools import partial
from .optimization_gui import OptimizationPage
from .recovery_gui import RecoveryPage
from datetime import datetime
from pathlib import Path
from PyQt6 import QtWidgets as Q, QtCore as C
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from .geometry import analyze_stack, draw_geometry, export_geometry
from .uniformity import draw_field, add_calibration
from . import theme
from .prairie import read_local
from .view import draw_map, Plot, details, headline, export


class Worker(C.QThread):
    done = C.pyqtSignal(object)

    def run(self):
        try:
            self.done.emit(self.calculate(*self.params))
        except Exception as exc:
            self.done.emit(str(exc) or type(exc).__name__)


class GeometryPage(Q.QWidget):
    optimization_requested = C.pyqtSignal()
    availability_changed = C.pyqtSignal()

    def __init__(self, parent, params):
        super().__init__(parent)
        self.params = params
        self.worker = Worker(self)
        self.worker.calculate = partial(analyze_stack, retain=True)
        self.worker.done.connect(self.display)
        self.worker.finished.connect(lambda: self.run.setEnabled(True))
        outer = theme.workspace(self)
        top = theme.header(outer, "Slab Geometry", Path(params[0]).name)
        layout = theme.body(outer)
        _, bar = theme.panel(layout)
        row = Q.QHBoxLayout()
        bar.addLayout(row)
        row.addWidget(theme.label("Minimum contrast", "label"))
        self.threshold = Q.QLineEdit("100")
        self.threshold.setMaximumWidth(100)
        self.threshold.textChanged.connect(self.clear)
        row.addWidget(self.threshold)
        row.addWidget(theme.label("intensity units"))
        self.run = Q.QPushButton("Analyze geometry")
        self.run.clicked.connect(self.start)
        row.addWidget(self.run)
        row.addStretch()
        self.save = Q.QPushButton("Save geometry…")
        self.save.clicked.connect(self.write)
        self.save.setObjectName("primary")
        self.optimize = Q.QPushButton("Optimize this stack")
        self.optimize.clicked.connect(self.optimization_requested)
        top.addWidget(self.optimize)
        top.addWidget(self.save)
        modes = Q.QHBoxLayout()
        bar.addLayout(modes)
        self.views = Q.QTabBar()
        for label in ("Slab Geometry", "Field Uniformity", "Calibration"):
            self.views.addTab(label)
        self.views.currentChanged.connect(self.render)
        modes.addWidget(self.views)
        modes.addStretch()
        self.load_flat = Q.QPushButton("Load calibration TIFF…")
        self.load_flat.clicked.connect(self.calibrate)
        row.addWidget(self.load_flat)
        self.caption = theme.label("")
        self.caption.setWordWrap(True)
        modes.addWidget(self.caption, 1)
        self.caption.setAlignment(
            C.Qt.AlignmentFlag.AlignRight | C.Qt.AlignmentFlag.AlignVCenter
        )
        self.canvas = FigureCanvasQTAgg(Figure(figsize=(11.5, 7.5)))
        self.canvas.setMinimumSize(900, 570)
        self.canvas.setSizePolicy(
            Q.QSizePolicy.Policy.Ignored, Q.QSizePolicy.Policy.Ignored
        )
        _, surface = theme.panel(layout)
        surface.setContentsMargins(5, 6, 5, 6)
        surface.addWidget(self.canvas, 1)
        self.start()

    def clear(self):
        self.raw = None
        self.optimize.setEnabled(False)
        self.result = None
        self.availability_changed.emit()
        self.save.setEnabled(False)
        self.load_flat.setEnabled(False)
        self.views.setEnabled(False)
        self.views.setCurrentIndex(0)
        self.views.setTabEnabled(2, False)
        self.canvas.figure.clear()
        self.canvas.draw_idle()
        self.caption.setText("Select Analyze geometry to update the maps.")

    def start(self):
        self.clear()
        try:
            self.worker.params = (*self.params, float(self.threshold.text()))
        except ValueError:
            self.caption.setText("Enter a numeric contrast threshold.")
            return
        self.run.setEnabled(False)
        self.threshold.setEnabled(False)
        self.caption.setText("Reading the stack and fitting the fluorescent layer…")
        self.worker.start()

    def display(self, result):
        self.threshold.setEnabled(True)
        if isinstance(result, str):
            self.caption.setText(result)
            return
        self.result, self.raw = result
        self.availability_changed.emit()
        self.optimize.setEnabled(True)
        self.save.setEnabled(True)
        self.views.setEnabled(True)
        self.load_flat.setEnabled(True)
        self.render()

    def render(self):
        if self.result is None:
            return
        i = self.views.currentIndex()
        if i == 0:
            self.caption.setText(
                "Fluorescence geometry only. The half-maximum band can differ from physical tissue boundaries."
            )
            draw_geometry(self.canvas.figure, self.result)
        else:
            self.caption.setText(
                "All 256 tiles · Smoothed peak minus minimum along Z"
                if i == 1
                else "Uniform reference · "
                + Path(self.result.summary["calibration"]["path"]).name
            )
            draw_field(self.canvas.figure, self.result, i == 2)
        self.caption.setText(
            self.caption.text()
            + " "
            + review_note(self.result.summary.get("quality_flags", []))
        )
        self.canvas.draw_idle()

    def calibrate(self):
        path, _ = Q.QFileDialog.getOpenFileName(
            self,
            "Choose a matching, background-subtracted uniform reference",
            "",
            "TIFF (*.tif *.tiff)",
        )
        if not path:
            return
        try:
            add_calibration(self.result, path)
        except Exception as exc:
            Q.QMessageBox.warning(self, "Calibration rejected", str(exc))
            return
        self.views.setTabEnabled(2, True)
        self.views.setCurrentIndex(2)
        self.render()

    def write(self):
        folder = Q.QFileDialog.getExistingDirectory(
            self, "Save a new geometry folder in…"
        )
        if folder:
            out = Path(folder) / datetime.now().strftime("SlabGeometry-%Y%m%d-%H%M%S")
            try:
                export_geometry(self.result, out)
                Q.QMessageBox.information(self, "Saved", str(out))
            except Exception as exc:
                Q.QMessageBox.warning(self, "Save failed", str(exc))


class Window(Q.QWidget):
    def __init__(self, args, calculate):
        super().__init__()
        self.setWindowTitle("Plane Finder")
        self.resize(1180, 910)
        self.worker = Worker(self)
        self.worker.calculate = calculate
        self.worker.done.connect(self.show_result)
        self.worker.finished.connect(lambda: self.set_busy(False))
        root = theme.workspace(self)
        self.pages = Q.QTabWidget()
        self.pages.setDocumentMode(True)
        root.addWidget(self.pages)
        self.match_page = Q.QWidget()
        self.pages.addTab(self.match_page, "Plane Match")
        outer = theme.workspace(self.match_page)
        top = theme.header(outer, "Plane Finder", "Two-photon image registration")
        layout = theme.body(outer)
        self.inputs, grid = theme.panel(layout, Q.QGridLayout)
        grid.setVerticalSpacing(7)
        grid.setHorizontalSpacing(12)
        self.snapshot = None
        self.reader = Worker(self)
        self.reader.done.connect(self.received)
        self.reader.finished.connect(lambda: self.set_busy(False))
        self.mode = theme.Selector()
        self.mode.addItems(["Offline", "Connected"])
        top.addWidget(theme.label("Mode", "context"))
        top.addWidget(self.mode)

        self.link = Q.QWidget()
        tools = Q.QHBoxLayout(self.link)
        tools.setContentsMargins(0, 0, 0, 0)
        self.refresh = Q.QPushButton("Read settings")
        self.channel = theme.Selector()
        self.channel.addItems(["Ch1", "Ch2", "Ch3", "Ch4"])
        self.channel.setCurrentIndex(1)
        self.transpose = Q.QCheckBox("Transpose square")
        self.import_frame = Q.QPushButton("Import frame")
        self.save_frame = Q.QPushButton("Save TIFF…")
        self.use_frame = Q.QCheckBox("Use imported reference")
        self.refresh.clicked.connect(lambda: self.read(False))
        self.import_frame.clicked.connect(lambda: self.read(True))
        self.save_frame.clicked.connect(self.save_snapshot)
        for widget in (
            self.refresh,
            self.channel,
            self.transpose,
            self.import_frame,
            self.use_frame,
            self.save_frame,
        ):
            tools.addWidget(widget)
        grid.addWidget(self.link, 3, 0, 1, 5)
        self.status = Q.QLabel()
        self.status.setWordWrap(True)
        grid.addWidget(self.status, 4, 0, 1, 5)
        self.paths = []
        self.fields = []
        for i, (name, path, value) in enumerate(
            [
                ("Reference", args.reference, args.ref_xy),
                ("Z-stack", args.stack, args.stack_xy),
            ]
        ):
            grid.addWidget(theme.label(name, "label"), i, 0)
            line = Q.QLineEdit(path or "")
            line.setPlaceholderText(
                "Mean TIFF or stable_images.npz"
                if i == 0
                else "Prairie View XML or grayscale TIFF"
            )
            grid.addWidget(line, i, 1)
            line.setToolTip(path or line.placeholderText())
            line.textChanged.connect(line.setToolTip)
            self.paths.append(line)
            button = Q.QPushButton("Browse…")
            button.clicked.connect(lambda _, i=i: self.browse(i))
            if i == 0:
                self.reference_button = button
            grid.addWidget(button, i, 2)
            grid.addWidget(self.field(value, "µm/px"), i, 3)
        self.tilt = Q.QCheckBox("Estimate tilt")
        self.tilt.setChecked(not args.no_tilt)
        grid.addWidget(self.tilt, 2, 0)
        grid.addWidget(
            theme.label("Pixel size and Z step default to file metadata."), 2, 1
        )
        self.run = Q.QPushButton("Find plane")
        self.run.clicked.connect(self.start)
        self.run.setObjectName("primary")
        grid.addWidget(self.run, 0, 4)
        grid.addWidget(self.field(args.step, "µm/step"), 2, 3)
        self.geometry_button = Q.QPushButton("Analyze slab")
        self.geometry_button.setToolTip(
            "Analyze the Z-stack alone. No reference required."
        )
        self.geometry_button.clicked.connect(self.open_geometry)
        self.geometry_button.setObjectName("secondary")
        grid.addWidget(self.geometry_button, 1, 4)
        grid.addWidget(theme.label("Z step"), 2, 2, C.Qt.AlignmentFlag.AlignRight)
        grid.setColumnStretch(1, 1)
        self.surface, display = theme.panel(layout)
        display.setContentsMargins(16, 10, 16, 8)
        display.setSpacing(4)
        self.title = theme.label("", "headline")
        self.stats = theme.label("")
        self.note = theme.label("", "warning")
        for item in [self.title, self.stats, self.note]:
            item.setWordWrap(True)
            display.addWidget(item)
            item.setVisible(False)
        self.fig = Figure(figsize=(9, 5))
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setMinimumSize(855, 410)
        theme.welcome(self.fig)
        self.canvas.mpl_connect("button_press_event", self.clicked)
        display.addWidget(self.canvas, 1)
        self.controls = Q.QWidget()
        row = Q.QHBoxLayout(self.controls)
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(14)
        self.slider = Q.QSlider(C.Qt.Orientation.Horizontal)
        self.slider.valueChanged.connect(self.select)
        self.best = Q.QPushButton("Best frame")
        self.best.clicked.connect(self.reset_frame)
        self.oblique = Q.QCheckBox("Show tilted plane")
        self.oblique.toggled.connect(self.select)
        self.map_button = Q.QPushButton("Tilt map…")
        self.map_button.clicked.connect(self.open_map)
        self.save = Q.QPushButton("Save results…")
        self.save.clicked.connect(self.write)
        for item in (self.best, self.slider, self.oblique, self.map_button, self.save):
            row.addWidget(item)
        self.save.setObjectName("primary")
        display.addWidget(self.controls)
        self.controls.hide()
        self.controls.setEnabled(False)
        self.plot = None
        for line in self.paths + self.fields:
            line.textChanged.connect(self.invalidate)
        self.tilt.toggled.connect(self.invalidate)

        self.mode.currentIndexChanged.connect(self.change_mode)
        self.use_frame.toggled.connect(self.choose_reference)
        self.mode.setCurrentIndex(int(getattr(args, "connected", False)))
        self.change_mode()

        self.recovery = RecoveryPage(self, Worker)
        self.pages.addTab(self.recovery, "ROI Recovery")
        self.recovery.use_match.clicked.connect(self.copy_stack)
        for field in [self.recovery.path, *self.recovery.fields]:
            field.textChanged.connect(self.update_stack_button)
        self.map_page = Q.QWidget()
        layout = Q.QVBoxLayout(self.map_page)
        self.map_canvas = FigureCanvasQTAgg(Figure(figsize=(11, 6)))
        self.map_canvas.setSizePolicy(
            Q.QSizePolicy.Policy.Ignored, Q.QSizePolicy.Policy.Ignored
        )
        self.map_canvas.mpl_connect("button_press_event", self.choose_frame)
        layout.addWidget(self.map_canvas, 1)
        layout.addWidget(
            theme.label(
                "Click the reference to inspect the nearest acquired frame in Plane Match."
            )
        )
        self.map_index = self.pages.addTab(self.map_page, "Tilt Map")
        self.pages.setTabEnabled(self.map_index, False)
        self.map_axes = None
        self.geometry_tabs = self.analysis_tabs("Slab Geometry")
        self.optimization_tabs = self.analysis_tabs("Imaging Optimization")
        self.geometry_tabs.currentChanged.connect(self.update_optimization_tab)
        self.pages.setTabToolTip(
            self.map_index, "Run Find plane with Estimate tilt checked."
        )
        self.pages.currentChanged.connect(self.switch_page)
        self.update_optimization_tab()

    def analysis_tabs(self, title):
        tabs = Q.QTabWidget()
        tabs.setDocumentMode(True)
        tabs.setTabsClosable(True)
        tabs.setElideMode(C.Qt.TextElideMode.ElideMiddle)
        tabs.tabBar().setExpanding(False)
        tabs.tabCloseRequested.connect(partial(self.close_analysis, tabs))
        self.pages.addTab(tabs, title)
        return tabs

    def update_optimization_tab(self):
        geometry = self.geometry_tabs.currentWidget()
        ready = geometry is not None and geometry.result is not None
        index = self.pages.indexOf(self.optimization_tabs)
        enabled = ready or bool(self.optimization_tabs.count())
        self.pages.setTabEnabled(index, enabled)
        self.pages.setTabToolTip(
            index,
            (
                "Explore the current slab or revisit an open analysis."
                if enabled
                else "Complete a Slab Geometry analysis first."
            ),
        )

    def update_stack_button(self):
        page = self.recovery
        different = [w.text() for w in [page.path, *page.fields]] != [
            w.text() for w in [self.paths[1], *self.fields[1:]]
        ]
        page.use_match.setVisible(bool(self.paths[1].text().strip()) and different)

    def copy_stack(self):
        self.recovery.path.setText(self.paths[1].text())
        for dest, src in zip(self.recovery.fields, self.fields[1:]):
            dest.setText(src.text())

    def switch_page(self, index):
        page = self.pages.widget(index)
        if page is self.recovery:
            if (
                not page.worker.isRunning()
                and not page.path.text().strip()
                and self.paths[1].text().strip()
            ):
                self.copy_stack()
            self.update_stack_button()
        elif page is self.map_page and self.map_axes is None and self.plot:
            self.map_axes = draw_map(self.map_canvas.figure, self.plot.r)
            self.map_canvas.draw_idle()
        elif page is self.geometry_tabs and not page.count():
            self.open_geometry()
        elif page is self.optimization_tabs and not page.count():
            geometry = self.geometry_tabs.currentWidget()
            if geometry is not None and geometry.result is not None:
                self.open_optimization(geometry)

    def close_analysis(self, tabs, index):
        page = tabs.widget(index)
        if page.worker.isRunning():
            tabs.setCurrentIndex(index)
            page.caption.setText(
                "Wait for analysis to finish before closing this stack."
            )
            return
        tabs.removeTab(index)
        page.deleteLater()
        if not tabs.count():
            self.pages.setCurrentWidget(
                self.geometry_tabs
                if tabs is self.optimization_tabs and self.geometry_tabs.count()
                else self.match_page
            )
        self.update_optimization_tab()

    def open_optimization(self, geometry):
        tabs = self.optimization_tabs
        for i in range(tabs.count()):
            if tabs.widget(i).g is geometry.result:
                tabs.setCurrentIndex(i)
                break
        else:
            page = OptimizationPage(tabs, Worker, geometry.result, geometry.raw)
            self.add_analysis(tabs, page, geometry.params[0])
        self.pages.setCurrentWidget(tabs)

    def add_analysis(self, tabs, page, path):
        index = tabs.addTab(page, Path(path).name)
        tabs.setTabToolTip(index, path)
        tabs.setCurrentIndex(index)
        self.update_optimization_tab()

    def set_busy(self, busy):
        self.inputs.setEnabled(not busy)
        self.mode.setEnabled(not busy)

    def change_mode(self):
        active = self.mode.currentIndex() == 1
        self.link.setVisible(active)
        self.status.setVisible(active)
        self.status.setText(
            "Local PrairieLink · Read only · No readings yet"
            if sys.platform == "win32"
            else "PrairieLink requires Windows. Saved files are available in Offline mode."
        )
        self.link.setEnabled(sys.platform == "win32")
        self.use_frame.setChecked(False)
        self.use_frame.setEnabled(False)
        self.save_frame.setEnabled(False)
        self.snapshot = None

    def choose_reference(self, enabled):
        for widget in (self.paths[0], self.fields[0], self.reference_button):
            widget.setEnabled(not enabled)
        self.invalidate()

    def read(self, image):
        self.reader.calculate = read_local
        self.reader.params = (
            self.channel.currentIndex() + 1 if image else None,
            self.transpose.isChecked(),
        )
        self.set_busy(True)
        self.status.setText("Reading Prairie View…")
        self.reader.start()

    def received(self, result):
        if isinstance(result, str):
            self.status.setText("Read failed. " + result)
            self.use_frame.setChecked(False)
            return
        if result.image is not None:
            self.invalidate()
            self.snapshot = result
            self.use_frame.setText(
                f"Use Ch{result.channel} at {result.timestamp[11:19]}"
            )
            self.use_frame.setEnabled(True)
            self.use_frame.setChecked(True)
            self.save_frame.setEnabled(True)
        x, y, z = result.xyz
        self.status.setText(
            f"Read {result.timestamp}  ·  XYZ {x:g}, {y:g}, {z:g}  ·  Zoom {result.zoom:g}×  ·  {result.pixel:.5g} µm/px  ·  Disconnected"
        )

    def save_snapshot(self):
        path, _ = Q.QFileDialog.getSaveFileName(
            self, "Save imported reference", "reference.ome.tif", "TIFF (*.tif)"
        )
        if path:
            try:
                self.snapshot.save(path)
            except Exception as exc:
                Q.QMessageBox.warning(self, "Save failed", str(exc))

    def invalidate(self):
        if self.plot:
            self.pages.setTabEnabled(self.map_index, False)
            self.map_canvas.figure.clear()
            self.map_axes = None
            self.plot = None
            self.controls.setEnabled(False)
            self.controls.hide()
            theme.welcome(self.fig)
            self.canvas.draw_idle()
            self.title.setText("Inputs changed. Run Find plane again.")
            self.stats.hide()
            self.note.hide()

    def field(self, value, units):
        line = Q.QLineEdit("" if value is None else str(value))
        line.setPlaceholderText("Auto " + units)
        line.setMaximumWidth(130)
        self.fields.append(line)
        return line

    def browse(self, i):
        filters = ["Reference (*.tif *.tiff *.npz)", "Z-stack (*.xml *.tif *.tiff)"]
        path, _ = Q.QFileDialog.getOpenFileName(
            self, "Select image", self.paths[i].text(), filters[i]
        )
        if path:
            self.paths[i].setText(path)
            self.fields[i].clear()
            if i:
                self.fields[2].clear()

    def start(self):
        try:
            paths = [p.text().strip() for p in self.paths]
            if self.use_frame.isChecked():
                paths[0] = self.snapshot
            if not all(paths):
                raise ValueError("Select both files.")
            self.worker.params = (
                *paths,
                *[
                    float(x.text()) if x.isEnabled() and x.text().strip() else None
                    for x in self.fields
                ],
                self.tilt.isChecked(),
            )
        except ValueError as exc:
            self.note.show()
            self.note.setText(str(exc))
            return
        self.invalidate()
        self.set_busy(True)
        self.title.show()
        self.title.setText("Matching planes…")
        self.note.hide()
        self.worker.start()

    def show_result(self, r):
        if isinstance(r, str):
            self.title.setText("Unable to match")
            self.note.show()
            self.note.setText(r)
            return
        self.title.show()
        self.stats.show()
        notes = [
            r.summary.get("holder_guidance", ""),
            *r.summary["warnings"],
            review_note(r.summary.get("quality_flags", [])),
        ]
        self.note.setVisible(any(notes))
        self.title.setText(headline(r))
        self.stats.setText(details(r))
        self.note.setText(" ".join(filter(None, notes)))
        self.slider.setRange(1, len(r.stack))
        self.oblique.setChecked(False)
        self.oblique.setEnabled(r.plane is not None)
        self.map_button.setEnabled(r.depth_map is not None)
        self.slider.setEnabled(True)
        self.plot = Plot(self.fig, r)
        self.pages.setTabEnabled(self.map_index, r.depth_map is not None)
        self.controls.show()
        self.controls.setEnabled(True)
        self.reset_frame()
        self.canvas.draw_idle()

    def reset_frame(self):
        self.oblique.setChecked(False)
        self.slider.setValue(self.plot.r.summary["intensity_frame"])

    def clicked(self, event):
        if self.plot and event.inaxes == self.plot.chart and event.xdata is not None:
            self.oblique.setChecked(False)
            self.slider.setValue(round(event.xdata))

    def select(self):
        if self.plot:
            self.slider.setEnabled(not self.oblique.isChecked())
            self.plot.select(self.slider.value(), self.oblique.isChecked())
            self.canvas.draw_idle()

    def open_geometry(self):
        tabs = self.geometry_tabs
        if not self.paths[1].text().strip():
            self.browse(1)
        path = self.paths[1].text().strip()
        if not path:
            self.pages.setCurrentWidget(self.match_page)
            return
        try:
            params = (
                path,
                *[
                    float(f.text()) if f.text().strip() else None
                    for f in self.fields[1:]
                ],
            )
        except ValueError:
            self.pages.setCurrentWidget(self.match_page)
            Q.QMessageBox.warning(
                self,
                "Calibration",
                "Enter numeric pixel and step sizes or leave them blank.",
            )
            return
        for i in range(tabs.count()):
            if tabs.widget(i).params == params:
                tabs.setCurrentIndex(i)
                break
        else:
            page = GeometryPage(tabs, params)
            page.optimization_requested.connect(lambda: self.open_optimization(page))
            page.availability_changed.connect(self.update_optimization_tab)
            self.add_analysis(tabs, page, path)
        self.pages.setCurrentWidget(tabs)

    def open_map(self):
        self.pages.setCurrentWidget(self.map_page)

    def choose_frame(self, event):
        if (
            self.map_axes is not None
            and event.inaxes is self.map_axes
            and event.button == 1
        ):
            self.oblique.setChecked(False)
            self.slider.setValue(self.plot.r.frame_at(event.xdata, event.ydata))
            self.pages.setCurrentWidget(self.match_page)

    def write(self):
        folder = Q.QFileDialog.getExistingDirectory(
            self, "Save a new results folder in…"
        )
        if folder:
            out = Path(folder) / datetime.now().strftime("PlaneFinder-%Y%m%d-%H%M%S")
            try:
                export(self.plot.r, out)
                Q.QMessageBox.information(self, "Saved", str(out))
            except Exception as exc:
                Q.QMessageBox.warning(self, "Save failed", str(exc))

    def closeEvent(self, event):
        if self.recovery.worker.isRunning():
            self.pages.setCurrentWidget(self.recovery)
            self.recovery.status.setText("Wait for analysis to finish before closing.")
            event.ignore()
            return
        for tabs in (self.geometry_tabs, self.optimization_tabs):
            for index in range(tabs.count()):
                page = tabs.widget(index)
                if page.worker.isRunning():
                    self.pages.setCurrentWidget(tabs)
                    tabs.setCurrentWidget(page)
                    page.caption.setText("Wait for analysis to finish before closing.")
                    event.ignore()
                    return
        if self.worker.isRunning() or self.reader.isRunning():
            self.pages.setCurrentWidget(self.match_page)
            self.note.show()
            self.note.setText("Wait for the operation to finish before closing.")
            event.ignore()
        else:
            event.accept()


def launch(args, calculate):
    app = Q.QApplication(sys.argv[:1])
    win = Window(args, calculate)
    area = app.primaryScreen().availableGeometry()
    win.resize(win.size().boundedTo(area.size() * 0.93))
    win.move(area.center() - win.rect().center())
    win.show()
    app.exec()
