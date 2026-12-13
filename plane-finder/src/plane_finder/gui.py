import sys
from datetime import datetime
from pathlib import Path
from PyQt6 import QtWidgets as Q, QtCore as C
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from .prairie import read_local
from .view import draw_map, Plot, details, headline, export


class Worker(C.QThread):
    done = C.pyqtSignal(object)

    def run(self):
        try:
            self.done.emit(self.calculate(*self.params))
        except Exception as exc:
            self.done.emit(str(exc) or type(exc).__name__)


class Window(Q.QWidget):
    def __init__(self, args, calculate):
        super().__init__()
        self.setWindowTitle("Plane Finder")
        self.resize(1070, 820)
        self.worker = Worker(self)
        self.worker.calculate = calculate
        self.worker.done.connect(self.show_result)
        self.worker.finished.connect(lambda: self.inputs.setEnabled(True))
        layout = Q.QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 16)
        self.inputs = Q.QWidget()
        layout.addWidget(self.inputs)
        grid = Q.QGridLayout(self.inputs)
        grid.setContentsMargins(0, 0, 0, 0)
        self.snapshot = None
        self.reader = Worker(self)
        self.reader.done.connect(self.received)
        self.reader.finished.connect(lambda: self.inputs.setEnabled(True))
        self.mode = Q.QComboBox()
        self.mode.addItems(["Offline", "Connected"])
        grid.addWidget(self.mode, 3, 0)
        self.link = Q.QWidget()
        tools = Q.QHBoxLayout(self.link)
        tools.setContentsMargins(0, 0, 0, 0)
        self.refresh = Q.QPushButton("Read settings")
        self.channel = Q.QComboBox()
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
        grid.addWidget(self.link, 3, 1, 1, 3)
        self.status = Q.QLabel()
        self.status.setWordWrap(True)
        grid.addWidget(self.status, 4, 0, 1, 4)
        self.paths = []
        self.fields = []
        for i, (name, path, value) in enumerate(
            [
                ("Reference", args.reference, args.ref_xy),
                ("Z-stack", args.stack, args.stack_xy),
            ]
        ):
            grid.addWidget(Q.QLabel(name), i, 0)
            line = Q.QLineEdit(path or "")
            line.setPlaceholderText(
                "Mean TIFF or stable_images.npz"
                if i == 0
                else "Prairie View XML or grayscale TIFF"
            )
            grid.addWidget(line, i, 1)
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
            Q.QLabel(
                "Calibration from metadata unless entered manually. XML supplies stage Z."
            ),
            2,
            1,
        )
        self.run = Q.QPushButton("Find plane")
        self.run.clicked.connect(self.start)
        grid.addWidget(self.run, 2, 2)
        grid.addWidget(self.field(args.step, "µm/step"), 2, 3)
        grid.setColumnStretch(1, 1)
        self.title = Q.QLabel("Select a reference and today’s Z-stack")
        self.title.setStyleSheet("font-size: 17px; font-weight: bold;")
        self.stats = Q.QLabel()
        self.note = Q.QLabel()
        self.note.setStyleSheet("color: #ce7724")
        for label in [self.title, self.stats, self.note]:
            label.setWordWrap(True)
            layout.addWidget(label)
        self.fig = Figure(figsize=(9, 5))
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setMinimumSize(560, 280)
        self.canvas.mpl_connect("button_press_event", self.clicked)
        layout.addWidget(self.canvas, 1)
        self.controls = Q.QWidget()
        row = Q.QHBoxLayout(self.controls)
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
        layout.addWidget(self.controls)
        self.controls.setEnabled(False)
        self.plot = None
        for line in self.paths + self.fields:
            line.textChanged.connect(self.invalidate)
        self.tilt.toggled.connect(self.invalidate)

        self.mode.currentIndexChanged.connect(self.change_mode)
        self.use_frame.toggled.connect(self.choose_reference)
        self.mode.setCurrentIndex(int(getattr(args, "connected", False)))
        self.change_mode()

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
        self.inputs.setEnabled(False)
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
            self.plot = None
            self.controls.setEnabled(False)
            self.fig.clear()
            self.canvas.draw_idle()
            self.title.setText("Inputs changed. Run Find plane again.")
            self.stats.clear()
            self.note.clear()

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
            self.note.setText(str(exc))
            return
        self.invalidate()
        self.inputs.setEnabled(False)
        self.title.setText("Matching planes…")
        self.note.clear()
        self.worker.start()

    def show_result(self, r):
        if isinstance(r, str):
            self.title.setText("Unable to match")
            self.note.setText(r)
            return
        self.title.setText(headline(r))
        self.stats.setText(details(r))
        self.note.setText(" ".join(r.summary["warnings"]))
        self.slider.setRange(1, len(r.stack))
        self.oblique.setChecked(False)
        self.oblique.setEnabled(r.plane is not None)
        self.map_button.setEnabled(r.depth_map is not None)
        self.slider.setEnabled(True)
        self.plot = Plot(self.fig, r)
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

    def open_map(self):
        dialog = Q.QDialog(self)
        dialog.setWindowTitle("Plane Finder · Tilt map")
        layout = Q.QVBoxLayout(dialog)
        canvas = FigureCanvasQTAgg(Figure(figsize=(11, 6)))
        layout.addWidget(canvas)
        layout.addWidget(
            Q.QLabel(
                "Click a point on the reference to inspect its nearest acquired frame. Press Esc to close."
            )
        )
        r = self.plot.r
        ax = draw_map(canvas.figure, r)

        def choose(event):
            if event.inaxes is ax and event.button == 1:
                self.oblique.setChecked(False)
                self.slider.setValue(r.frame_at(event.xdata, event.ydata))
                dialog.accept()

        canvas.mpl_connect("button_press_event", choose)
        dialog.resize(
            C.QSize(1100, 645).boundedTo(
                self.screen().availableGeometry().size() * 0.93
            )
        )
        dialog.exec()
        dialog.deleteLater()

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
        if self.worker.isRunning() or self.reader.isRunning():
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
