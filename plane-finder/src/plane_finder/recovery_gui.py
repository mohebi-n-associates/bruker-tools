"""On-demand reference preparation and cross-session recovery."""

from datetime import datetime
from pathlib import Path
from PyQt6 import QtWidgets as Q, QtCore as C
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from . import theme
from .reference import MissingScale, suite2p, save_reference, load_reference
from .recovery import recover
from .recovery_view import TABS, preview, draw, export


def import_suite2p(path):
    try:
        return suite2p(path)
    except MissingScale as exc:
        return exc


class RecoveryDialog(Q.QDialog):
    def __init__(self, parent, worker):
        super().__init__(parent)
        self.setWindowTitle("ROI Recovery")
        self.resize(
            C.QSize(1210, 920).boundedTo(
                parent.screen().availableGeometry().size() * 0.95
            )
        )
        self.worker = worker(self)
        self.worker.done.connect(self.display)
        self.ref = self.result = self.chart = self.frame = None
        outer = theme.workspace(self)
        top = theme.header(
            outer, "ROI Recovery", "First-day Suite2p masks  /  new Z-stack"
        )
        self.save = Q.QPushButton("Save report…")
        self.save.clicked.connect(lambda: self.write(False))
        top.addWidget(self.save)
        layout = theme.body(outer)
        self.controls, box = theme.panel(layout)

        def row():
            bar = Q.QHBoxLayout()
            box.addLayout(bar)
            return bar

        def button(bar, label, action):
            b = Q.QPushButton(label)
            b.clicked.connect(action)
            bar.addWidget(b)
            return b

        bar = row()
        button(bar, "Import Suite2p…", self.import_folder)
        button(bar, "Open reference…", self.open_reference)
        self.save_ref = button(bar, "Save reference…", lambda: self.write(True))
        self.source = theme.label(
            "Start with a trusted Suite2p plane folder or reference.npz."
        )
        self.source.setSizePolicy(
            Q.QSizePolicy.Policy.Ignored, Q.QSizePolicy.Policy.Preferred
        )
        bar.addWidget(self.source, 1)
        bar = row()
        bar.addWidget(theme.label("Z-stack", "label"))
        self.path = Q.QLineEdit(parent.paths[1].text())
        self.path.setPlaceholderText("Prairie View XML or grayscale stack TIFF")
        self.path.textChanged.connect(self.clear)
        bar.addWidget(self.path, 1)
        button(bar, "Browse…", self.browse)
        self.fields = []
        for field, unit in zip(parent.fields[1:], ["µm/px", "µm/step"]):
            line = Q.QLineEdit(field.text())
            line.setMaximumWidth(126)
            line.setPlaceholderText("Auto " + unit)
            line.textChanged.connect(self.clear)
            bar.addWidget(line)
            self.fields.append(line)
        bar = row()
        self.group = theme.Selector()
        self.group.addItems(
            ["All cells", "High confidence", "High activity", "Task IDs", "Manual IDs"]
        )
        self.group.currentIndexChanged.connect(self.clear)
        bar.addWidget(self.group)
        self.scheme = theme.Selector()
        self.scheme.addItems(["Suite2p row", "Curated cell ID"])
        self.scheme.currentIndexChanged.connect(self.clear)
        bar.addWidget(self.scheme)
        self.ids = Q.QLineEdit()
        self.ids.setPlaceholderText("Comma-separated IDs")
        self.ids.textChanged.connect(self.clear)
        bar.addWidget(self.ids, 1)
        bar.addWidget(theme.label("Minimum r", "label"))
        self.minimum = Q.QDoubleSpinBox()
        self.minimum.setRange(0.05, 1)
        self.minimum.setSingleStep(0.05)
        self.minimum.setValue(0.45)
        self.minimum.valueChanged.connect(self.clear)
        bar.addWidget(self.minimum)
        self.run = button(bar, "Predict recovery", self.start)
        self.run.setObjectName("primary")
        bar = row()
        self.tabs = Q.QTabBar()
        for title in TABS:
            self.tabs.addTab(title)
        self.tabs.currentChanged.connect(self.select)
        bar.addWidget(self.tabs)
        bar.addStretch()
        self.inspector = theme.Selector()
        self.inspector.currentIndexChanged.connect(self.select)
        bar.addWidget(self.inspector)
        _, surface = theme.panel(layout)
        self.canvas = FigureCanvasQTAgg(Figure(figsize=(11, 7)))
        self.canvas.setMinimumSize(890, 500)
        self.canvas.setSizePolicy(
            Q.QSizePolicy.Policy.Ignored, Q.QSizePolicy.Policy.Ignored
        )
        self.canvas.mpl_connect("button_press_event", self.clicked)
        surface.addWidget(self.canvas, 1)
        self.status = theme.label("")
        self.status.setWordWrap(True)
        surface.addWidget(self.status)
        self.clear()

    def clear(self):
        self.result = self.frame = self.chart = None
        self.save.setEnabled(False)
        self.save_ref.setEnabled(self.ref is not None)
        self.run.setEnabled(self.ref is not None and bool(self.path.text().strip()))
        self.tabs.hide()
        self.inspector.hide()
        self.ids.setEnabled(self.group.currentIndex() >= 3)
        self.scheme.setEnabled(self.ids.isEnabled())
        self.status.setText(
            "The new session needs only a completed stack. No functional recording required."
        )
        if self.ref:
            preview(self.canvas.figure, self.ref)
        else:
            fig = self.canvas.figure
            fig.clear()
            for y, title, body in [
                (
                    0.67,
                    "1    Build your reference once",
                    "Import an existing Suite2p plane folder and save the reusable reference.",
                ),
                (
                    0.37,
                    "2    Return to the field",
                    "Open reference.npz, select a new stack and predict candidate visibility.",
                ),
            ]:
                fig.text(0.11, y, title, size=18, color="#006e66", weight="bold")
                fig.text(0.11, y - 0.09, body, size=12, color="#486776")
        self.canvas.draw_idle()

    def browse(self):
        path, _ = Q.QFileDialog.getOpenFileName(
            self, "Select stack", "", "Z-stack (*.xml *.tif *.tiff)"
        )
        if path:
            self.path.setText(path)
            for line in self.fields:
                line.clear()

    def import_folder(self):
        path = Q.QFileDialog.getExistingDirectory(
            self, "Select a trusted Suite2p plane folder, e.g. plane0"
        )
        if not path:
            return
        if (
            Q.QMessageBox.question(
                self,
                "Trusted Suite2p data",
                "Suite2p object files can execute code. Import only a folder you trust. Continue?",
                Q.QMessageBox.StandardButton.Yes | Q.QMessageBox.StandardButton.No,
                Q.QMessageBox.StandardButton.No,
            )
            != Q.QMessageBox.StandardButton.Yes
        ):
            return
        self.submit(import_suite2p, (path,))

    def manual_scale(self, reason):
        pixel, ok = Q.QInputDialog.getDouble(
            self,
            "Reference scale",
            f"{reason}\nEnter the registered reference image’s µm/pixel.",
            0,
            0,
            10000,
            8,
        )
        if ok and pixel > 0:
            self.submit(suite2p, (self.worker.params[0], pixel))
        else:
            self.status.setText(
                "Import canceled. A positive reference pixel size is required."
            )

    def open_reference(self):
        path, _ = Q.QFileDialog.getOpenFileName(
            self, "Open saved ROI reference", "", "Reference (*.npz)"
        )
        if path:
            self.submit(load_reference, (path,))

    def start(self):
        try:
            xy, step = [
                float(f.text()) if f.text().strip() else None for f in self.fields
            ]
        except ValueError:
            self.status.setText(
                "Enter numeric calibration or leave blank for metadata."
            )
            return
        self.submit(
            recover,
            (
                self.ref,
                self.path.text().strip(),
                xy,
                step,
                self.group.currentText(),
                self.ids.text(),
                bool(self.scheme.currentIndex()),
                self.minimum.value(),
            ),
        )

    def submit(self, fn, args):
        if self.worker.isRunning():
            return
        if fn is not recover:
            self.ref = None
            self.source.setText("")
            self.ids.clear()
            self.group.setCurrentIndex(0)
        self.clear()
        self.controls.setEnabled(False)
        self.status.setText(
            "Registering the stack and testing masks…"
            if fn is recover
            else "Reading reference…"
        )
        self.worker.calculate = fn
        self.worker.params = args
        self.worker.start()

    def display(self, value):
        self.controls.setEnabled(True)
        if isinstance(value, MissingScale):
            self.manual_scale(value)
        elif isinstance(value, str):
            self.status.setText(value)
        elif self.worker.calculate is recover:
            self.inspector.clear()
            for row in value.rows:
                label = f"ROI {row['suite2p_id']}"
                if row["cell_id"] >= 0:
                    label += f"  ·  cell {row['cell_id']}"
                self.inspector.addItem(label)
            self.tabs.setCurrentIndex(0)
            self.tabs.show()
            self.result = value
            self.save.setEnabled(True)
            self.select()
        else:
            self.ref = value
            label = (
                f"{value.pixel_um:.8g} µm/px · {value.scale_source} · {value.source}"
            )
            self.source.setText(label)
            self.source.setToolTip(label)
            self.clear()

    def clicked(self, event):
        if (
            self.result
            and self.tabs.currentIndex() == 0
            and event.inaxes is self.canvas.figure.axes[1]
            and event.xdata is not None
            and event.ydata is not None
        ):

            def distance(mask):
                y, x = mask
                return ((x - event.xdata) ** 2 + (y - event.ydata) ** 2).min()

            i = min(
                range(len(self.result.masks)),
                key=lambda j: distance(self.result.masks[j]),
            )
            if distance(self.result.masks[i]) <= 25:
                self.inspector.setCurrentIndex(i)
                self.tabs.setCurrentIndex(1)
            return
        if (
            self.result
            and event.inaxes is self.chart
            and self.tabs.currentIndex() != 2
            and event.xdata is not None
        ):
            self.frame = max(
                0, min(len(self.result.visible) - 1, round(event.xdata) - 1)
            )
            self.render()

    def select(self):
        self.frame = None
        if self.result:
            self.render()

    def render(self):
        tab = self.tabs.currentIndex()
        self.inspector.setVisible(tab == 1)
        self.chart = draw(
            self.canvas.figure,
            self.result,
            tab,
            self.inspector.currentIndex(),
            self.frame,
        )
        self.canvas.draw_idle()
        d = self.result.summary
        self.status.setText(
            "Candidate visibility only. Verify landmarks and masks. "
            + ("Click a mask to inspect it. " if tab == 0 else "")
            + " ".join(d["warnings"])
        )

    def write(self, reference):
        path = Q.QFileDialog.getExistingDirectory(self, "Choose a parent folder")
        if not path:
            return
        out = Path(path) / datetime.now().strftime(
            ("Reference" if reference else "Recovery") + "-%Y%m%d-%H%M%S"
        )
        try:
            if reference:
                save_reference(self.ref, out)
            else:
                export(self.result, out)
            Q.QMessageBox.information(self, "Saved", str(out))
        except Exception as exc:
            Q.QMessageBox.warning(self, "Save failed", str(exc))

    def reject(self):
        if not self.worker.isRunning():
            super().reject()
        else:
            self.status.setText("Wait for processing to finish before closing.")
