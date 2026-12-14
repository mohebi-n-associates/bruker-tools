"""Shared presentation for the desktop windows."""

from PyQt6 import QtWidgets as Q, QtCore as C, QtGui as G

STYLE = """
QWidget { color:#183746; font-size:13px; selection-background-color:#087b74; selection-color:white; }
QWidget#workspace, QDialog#analysis { background:#edf3f6; }
QFrame#banner { background:#102e40; border:0; }
QLabel#brand { color:#ffffff; font-size:20px; font-weight:700; }
QLabel#context { color:#acd3dc; font-size:12px; }
QLabel#hint { color:#516b79; font-size:12px; }
QLabel#label { color:#254556; font-weight:600; }
QLabel#warning { color:#984514; font-size:12px; }
QLabel#headline { color:#12374b; font-size:17px; font-weight:700; }
QFrame#panel { background:white; border:1px solid #d7e4ea; border-radius:10px; }
QLineEdit,QComboBox,QPushButton { min-height:20px; padding:5px 11px; border:1px solid #c7d7df; border-radius:6px; background:white; }
QComboBox::drop-down { border:0; width:24px; }
QComboBox::down-arrow { image:none; width:0; }
QLineEdit { background:#f7fafc; padding:5px 9px; }
QLineEdit:focus,QComboBox:focus,QPushButton:focus { border-color:#009084; }
QPushButton { font-weight:600; }
QPushButton:hover,QComboBox:hover { background:#e6f5f2; border-color:#76bcb5; color:#00695f; }
QPushButton:pressed { background:#d1ece9; }
QPushButton#primary { background:#07766e; color:white; border-color:#07766e; padding:5px 16px; }
QPushButton#primary:hover { background:#005c58; }
QPushButton#primary:pressed { background:#004842; }
QPushButton#secondary { background:#e4f6f2; color:#08655e; border-color:#aedfd6; }
QPushButton#secondary:hover { background:#c8eee7; }
QPushButton:disabled,QPushButton#primary:disabled,QPushButton#secondary:disabled,QLineEdit:disabled { background:#edf2f5; border-color:#dfe7ec; color:#8195a2; }
QCheckBox { spacing:7px; }
QCheckBox:disabled {color:#8296a1;}
QTabBar::tab { border:0; background:transparent; color:#516c7a; padding:9px 16px; border-bottom:3px solid transparent; font-weight:600; }
QTabBar::tab:selected { color:#006c65; border-bottom-color:#00877c; background:#e6f6f3; }
QTabBar::tab:hover:!selected { background:#f1f7f9; }
QTabBar::tab:disabled { color:#869ba6; }
QSlider::groove:horizontal { height:5px; border-radius:2px; background:#dbe7eb; }
QSlider::sub-page:horizontal { background:#078379; border-radius:2px; }
QSlider::handle:horizontal { width:13px; margin:-6px 0; border:2px solid #087970; border-radius:8px; background:white; }
QSlider::handle:horizontal:disabled {border-color:#9babb3;}
QToolTip {background:#103043;color:white;padding:4px;border:0;}
"""


class Selector(Q.QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        pen = G.QPainter(self)
        pen.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        pen.setPen(G.QPen(G.QColor("#446877"), 1.6))
        pen.translate(self.width() - 14, self.height() // 2)
        pen.drawPolyline(
            G.QPolygon([C.QPoint(-4, -2), C.QPoint(0, 2), C.QPoint(4, -2)])
        )
        pen.end()


def label(text, role="hint"):
    item = Q.QLabel(text)
    item.setObjectName(role)
    return item


def header(container, title, context):
    frame = Q.QFrame()
    frame.setObjectName("banner")
    row = Q.QHBoxLayout(frame)
    row.setContentsMargins(21, 9, 21, 9)
    row.setSpacing(12)
    mark = Q.QLabel()
    pix = G.QPixmap(80, 80)
    pix.fill(C.Qt.GlobalColor.transparent)
    paint = G.QPainter(pix)
    paint.setRenderHint(G.QPainter.RenderHint.Antialiasing)
    for i, fill in enumerate(("#268288", "#4ac9bb", "#a3ffde")):
        y = 54 - i * 14
        paint.setPen(G.QPen(G.QColor("#102e40"), 3))
        paint.setBrush(G.QColor(fill))
        paint.drawPolygon(
            G.QPolygon(
                [
                    C.QPoint(3, y),
                    C.QPoint(40, y - 19),
                    C.QPoint(77, y),
                    C.QPoint(40, y + 18),
                ]
            )
        )
    paint.end()
    pix.setDevicePixelRatio(2)
    mark.setPixmap(pix)
    row.addWidget(mark)
    row.addWidget(label(title, "brand"))
    subtitle = label(context, "context")
    subtitle.setSizePolicy(Q.QSizePolicy.Policy.Ignored, Q.QSizePolicy.Policy.Preferred)
    subtitle.setToolTip(context)
    row.addWidget(subtitle, 1)
    container.addWidget(frame)
    return row


def panel(parent, kind=Q.QVBoxLayout):
    frame = Q.QFrame()
    frame.setObjectName("panel")
    parent.addWidget(frame)
    box = kind(frame)
    box.setContentsMargins(16, 12, 16, 12)
    box.setSpacing(9)
    return frame, box


def workspace(window):
    window.setObjectName(
        "workspace" if not isinstance(window, Q.QDialog) else "analysis"
    )
    palette = window.palette()
    for role, color in (
        ("Base", "#ffffff"),
        ("Text", "#183746"),
        ("WindowText", "#183746"),
        ("PlaceholderText", "#647b88"),
        ("Window", "#edf3f6"),
        ("ButtonText", "#183746"),
    ):
        palette.setColor(getattr(G.QPalette.ColorRole, role), G.QColor(color))
    window.setPalette(palette)
    window.setStyleSheet(STYLE)
    outer = Q.QVBoxLayout(window)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    return outer


def body(outer):
    scroll = Q.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(Q.QFrame.Shape.NoFrame)
    content = Q.QWidget()
    content.setObjectName("workspace")
    layout = Q.QVBoxLayout(content)
    layout.setSizeConstraint(Q.QLayout.SizeConstraint.SetMinimumSize)
    scroll.setWidget(content)
    layout.setContentsMargins(16, 12, 16, 14)
    layout.setSpacing(10)
    outer.addWidget(scroll, 1)
    return layout


def welcome(fig):
    """Decorative wireframe of a stack in the unpopulated plotting area."""
    import numpy as np

    fig.clear()
    ax = fig.add_axes([0.09, 0.15, 0.32, 0.7])
    ax.set_aspect("equal")
    ax.set_axis_off()
    u = np.linspace(-1, 1, 70)
    for i in range(6):
        for v in np.linspace(-1, 1, 16):
            x = u + 0.54 * v
            y = 0.36 * v + 0.13 * u + 0.24 * i + 0.13 * np.sin(3 * u + v * 2)
            ax.plot(
                x,
                y,
                color="#038278" if i == 4 else "#618fa2",
                alpha=0.89 if i == 4 else 0.26,
                lw=1.4 if i == 4 else 0.8,
            )
    for y, text, size, color, weight in [
        (0.66, "Match a plane", 16, "#12374b", "bold"),
        (
            0.60,
            "Choose a reference and stack, then click Find plane.",
            10,
            "#506b7b",
            "normal",
        ),
        (0.44, "Inspect a Z-stack", 16, "#12374b", "bold"),
        (
            0.38,
            "See depth and brightness in Slab Geometry.",
            10,
            "#506b7b",
            "normal",
        ),
    ]:
        fig.text(0.46, y, text, fontsize=size, color=color, weight=weight)
