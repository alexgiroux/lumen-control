"""Thème façon Synapse 4 : feuille de style, widgets personnalisés, icônes."""
import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

GREEN = "#44d62c"
GREEN_DIM = "#1f5f14"
BG = "#1d1d1d"
PANEL = "#111111"
BAR = "#000000"
TEXT = "#e8e8e8"
MUTED = "#8c8c8c"
LINE = "#2c2c2c"

STYLE = f"""
QWidget {{ color: {TEXT}; font-size: 13px; }}
QWidget#root, QDialog, QMessageBox, QInputDialog {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#title {{ color: {MUTED}; font-size: 16px; letter-spacing: 1px; }}
QLabel#cardTitle {{ color: {GREEN}; font-size: 17px; letter-spacing: 1px; }}
QLabel#battery {{ font-size: 16px; letter-spacing: 1px; }}
QLabel#bigvalue {{ font-size: 34px; color: {TEXT}; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {LINE}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QFrame#card {{ background: {PANEL}; border-radius: 8px; }}

QWidget#topbar {{ background: {BAR}; }}
QToolButton#tab {{ background: transparent; border: 1px solid transparent; border-radius: 4px;
    padding: 9px 16px; color: {TEXT}; font-size: 14px; letter-spacing: 1px; }}
QToolButton#tab:hover {{ color: {GREEN}; }}
QToolButton#tab:checked {{ border: 1px solid {GREEN}; background: #0a0a0a; }}
QToolButton#arrow {{ background: transparent; border: none; color: {TEXT}; font-size: 22px; padding: 0 8px; }}
QToolButton#arrow:hover {{ color: {GREEN}; }}
QToolButton#more {{ background: transparent; border: none; color: {TEXT}; font-size: 18px; padding: 4px 10px; }}
QToolButton#more::menu-indicator {{ image: none; }}
QToolButton#tile {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 8px; color: {TEXT};
    padding: 12px; font-size: 14px; letter-spacing: 1px; }}
QToolButton#tile:hover {{ border-color: {GREEN}; }}

QPushButton {{ background: #2a2a2a; border: 1px solid #3a3a3a; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {GREEN}; }}
QPushButton:disabled {{ color: #666; }}
QPushButton#pill {{ background: transparent; border: none; border-radius: 15px; padding: 7px 22px;
    color: {TEXT}; font-size: 14px; letter-spacing: 1px; }}
QPushButton#pill:hover {{ color: {GREEN}; }}
QPushButton#pill:checked {{ background: {GREEN}; color: #000; }}

QComboBox, QLineEdit, QSpinBox {{ background: #181818; border: 1px solid #3a3a3a; border-radius: 3px; padding: 6px 10px; }}
QComboBox#profile {{ font-size: 15px; font-weight: bold; letter-spacing: 1px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: #181818; border: 1px solid #3a3a3a;
    selection-background-color: {GREEN}; selection-color: #000; }}

QListWidget, QTableWidget {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 4px; }}
QListWidget::item, QTableWidget::item {{ padding: 5px; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: #1f3a1a; color: {TEXT}; }}
QHeaderView::section {{ background: #181818; color: {MUTED}; border: none; padding: 6px; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 8px 16px; color: {MUTED}; }}
QTabBar::tab:selected {{ color: {GREEN}; border-bottom: 2px solid {GREEN}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid #8a8a8a; border-radius: 3px; background: #181818; }}
QCheckBox::indicator:hover {{ border-color: {GREEN}; }}
QCheckBox::indicator:checked {{ background: {GREEN}; border-color: {GREEN}; }}
QCheckBox::indicator:disabled {{ border-color: #444; background: #202020; }}
QRadioButton {{ spacing: 8px; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid #8a8a8a; border-radius: 9px; background: #181818; }}
QRadioButton::indicator:checked {{ background: {GREEN}; border: 1px solid {GREEN}; }}

QSpinBox, QDoubleSpinBox {{ background: #1b1b1b; color: #ffffff; border: 1px solid #8a8a8a; border-radius: 3px;
    padding: 4px 8px; font-size: 14px; min-height: 22px; }}
QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus, QComboBox:focus {{ border: 1px solid {GREEN}; }}
QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: #666; border-color: #3a3a3a; }}
QPushButton#step {{ background: #2a2a2a; color: {GREEN}; border: 1px solid {GREEN}; border-radius: 3px; font-size: 18px;
    font-weight: bold; min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px; padding: 0; }}
QPushButton#step:hover {{ background: {GREEN}; color: #000000; }}
QPushButton#step:pressed {{ background: #2fa01c; color: #000000; }}

QSlider::groove:horizontal {{ height: 6px; background: #5a5a5a; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {GREEN}; border-radius: 3px; }}
QSlider::add-page:horizontal {{ background: #5a5a5a; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {GREEN}; border: 2px solid #ffffff; width: 14px; height: 14px; margin: -8px 0; border-radius: 9px; }}
QSlider::groove:vertical {{ width: 6px; background: #5a5a5a; border-radius: 3px; }}
QSlider::sub-page:vertical {{ background: #5a5a5a; border-radius: 3px; }}
QSlider::add-page:vertical {{ background: {GREEN}; border-radius: 3px; }}
QSlider::handle:vertical {{ background: {GREEN}; border: 2px solid #ffffff; width: 14px; height: 14px; margin: 0 -8px; border-radius: 9px; }}
QSlider::handle:horizontal:disabled, QSlider::handle:vertical:disabled {{ background: #555555; border-color: #777777; }}

QPushButton:checked {{ background: #1f3a1a; border-color: {GREEN}; color: {GREEN}; }}
QPushButton#primary {{ background: {GREEN}; color: #000; border: none; font-weight: bold; padding: 9px 18px; }}
QPushButton#primary:hover {{ background: #5be843; }}
QGroupBox {{ border: 1px solid {LINE}; border-radius: 6px; margin-top: 14px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {GREEN}; letter-spacing: 1px; }}
QDialogButtonBox QPushButton {{ min-width: 90px; }}

QMenu {{ background: {PANEL}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 7px 22px; }}
QMenu::item:selected {{ background: {GREEN}; color: #000; }}

QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #444; border-radius: 4px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: #444; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


# ------------------------------------------------------------------ icônes ----
# Pictogrammes dans le style de l'icône de l'application (badge vert + trait noir arrondi + nœuds).
# Primitives en coordonnées 256×256 : rect(x,y,w,h,r) trait, fillrect plein, line, dot (plein), circle (trait), arc (demi-cercle haut).
INK = "#0a0a0a"
_NODES = [(128 + 70 * math.cos(math.radians(a)), 128 + 70 * math.sin(math.radians(a))) for a in (-90, -18, 54, 126, 198)]
GLYPHS = {
    "keyboard": [("rect", 52, 90, 152, 80, 18), ("dot", 88, 118, 8), ("dot", 128, 118, 8), ("dot", 168, 118, 8),
                 ("line", 92, 150, 164, 150)],
    "keypad": [("dot", 128 + dx, 128 + dy, 13) for dy in (-44, 0, 44) for dx in (-44, 0, 44)],
    "mouse": [("rect", 90, 50, 76, 156, 38), ("line", 128, 58, 128, 112), ("dot", 128, 86, 8)],
    "mousemat": [("rect", 40, 84, 176, 92, 20), ("fillrect", 112, 100, 32, 60, 16)],
    "headset": [("arc", 128, 134, 62), ("fillrect", 56, 128, 26, 52, 12), ("fillrect", 174, 128, 26, 52, 12)],
    "speaker": [("rect", 84, 48, 88, 160, 20), ("circle", 128, 150, 22), ("dot", 128, 86, 9)],
    "base": [("line", 128, 56, 128, 170), ("line", 98, 56, 158, 56), ("fillrect", 66, 170, 124, 24, 10)],
    "neuron": [("line", 128, 128, x, y) for x, y in _NODES] + [("dot", x, y, 12) for x, y in _NODES] + [("dot", 128, 128, 22)],
}


def device_icon(kind, size=26, color=None):
    """Icône d'appareil : pastille verte + pictogramme noir (même style que le logo)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    k = size / 256.0
    ink = QColor(INK)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(GREEN))
    p.drawEllipse(QRectF(10 * k, 10 * k, 236 * k, 236 * k))
    pen = QPen(ink, max(1.4, 14 * k))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    for g in GLYPHS.get(kind, GLYPHS["neuron"]):
        op = g[0]
        if op in ("rect", "circle", "line", "arc"):
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ink)
        if op == "rect":
            p.drawRoundedRect(QRectF(g[1] * k, g[2] * k, g[3] * k, g[4] * k), g[5] * k, g[5] * k)
        elif op == "fillrect":
            p.drawRoundedRect(QRectF(g[1] * k, g[2] * k, g[3] * k, g[4] * k), g[5] * k, g[5] * k)
        elif op == "line":
            p.drawLine(QPointF(g[1] * k, g[2] * k), QPointF(g[3] * k, g[4] * k))
        elif op in ("dot", "circle"):
            r = g[3]
            p.drawEllipse(QRectF((g[1] - r) * k, (g[2] - r) * k, 2 * r * k, 2 * r * k))
        elif op == "arc":
            r = g[3]
            p.drawArc(QRectF((g[1] - r) * k, (g[2] - r) * k, 2 * r * k, 2 * r * k), 0, 180 * 16)
    p.end()
    return QIcon(pm)


def badge_icon(letter, size=28):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(GREEN))
    p.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    f = QFont()
    f.setBold(True)
    f.setPixelSize(int(size * 0.5))
    p.setFont(f)
    p.setPen(QColor("#000"))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, letter)
    p.end()
    return QIcon(pm)


# ----------------------------------------------------------------- widgets ----
class Toggle(QAbstractButton):
    """Interrupteur vert façon Synapse."""

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 24)

    def sizeHint(self):
        return QSize(46, 24)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(GREEN if on else "#3a3a3a"))
        p.drawRoundedRect(QRectF(0, 0, 46, 24), 12, 12)
        p.setBrush(QColor("#111111" if on else "#9a9a9a"))
        p.drawEllipse(QRectF(25 if on else 3, 3, 18, 18))


class GreenSlider(QWidget):
    """Curseur vert avec bulle de valeur au-dessus de la poignée."""

    valueChanged = pyqtSignal(int)
    sliderReleased = pyqtSignal(int)

    def __init__(self, lo=0, hi=100, value=0, step=1, parent=None):
        super().__init__(parent)
        self.lo, self.hi, self.step = lo, hi, step
        self._drag = False
        self._v = 0
        self._v = self._clamp(value)
        self.setMinimumHeight(64)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def value(self):
        return self._v

    def setValue(self, v):
        """Change la valeur sans émettre de signal."""
        v = self._clamp(v)
        if v != self._v:
            self._v = v
            self.update()

    def _clamp(self, v):
        v = round((v - self.lo) / self.step) * self.step + self.lo
        return int(max(self.lo, min(self.hi, v)))

    def _x_of(self, v):
        left, right = 16, self.width() - 16
        return left + (v - self.lo) / max(1, self.hi - self.lo) * (right - left)

    def _value_at(self, x):
        left, right = 16, self.width() - 16
        return self._clamp(self.lo + (x - left) / max(1, right - left) * (self.hi - self.lo))

    def _from_mouse(self, x):
        v = self._value_at(x)
        if v != self._v:
            self._v = v
            self.update()
            self.valueChanged.emit(v)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._drag = True
            self._from_mouse(e.position().x())

    def mouseMoveEvent(self, e):
        if self._drag:
            self._from_mouse(e.position().x())

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = False
            self.sliderReleased.emit(self._v)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.4)
        w = self.width()
        cy = 46.0
        left, right = 16.0, w - 16.0
        hx = self._x_of(self._v)
        solid, rnd = Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
        p.setPen(QPen(QColor("#5a5a5a"), 6, solid, rnd))                 # rail bien visible sur le fond sombre
        p.drawLine(QPointF(left, cy), QPointF(right, cy))
        p.setPen(QPen(QColor(GREEN), 6, solid, rnd))
        p.drawLine(QPointF(left, cy), QPointF(hx, cy))
        p.setPen(QPen(QColor("#ffffff"), 2))                                # poignée : disque vert cerclé de blanc
        p.setBrush(QColor(GREEN))
        p.drawEllipse(QPointF(hx, cy), 11, 11)
        p.setPen(Qt.PenStyle.NoPen)
        text = str(self._v)
        bw = max(40.0, p.fontMetrics().horizontalAdvance(text) + 20.0)
        bx = min(max(hx - bw / 2, 0.0), w - bw)
        rect = QRectF(bx, 6, bw, 24)
        p.drawRoundedRect(rect, 4, 4)
        p.setPen(QColor("#000000"))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(left - 4, cy + 14, 90, 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, str(self.lo))
        p.drawText(QRectF(right - 86, cy + 14, 90, 20),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(self.hi))


class DottedArea(QWidget):
    """Fond pointillé des zones d'illustration."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setPen(QPen(QColor("#2f2f2f"), 2))
        for x in range(12, self.width(), 24):
            for y in range(12, self.height(), 24):
                p.drawPoint(x, y)


class Card(QFrame):
    """Panneau sombre à titre vert, avec interrupteur optionnel."""

    def __init__(self, title="", toggle=None, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 26, 40, 26)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(14)
        self.title = QLabel(title.upper())
        self.title.setObjectName("cardTitle")
        self.title.setWordWrap(True)
        head.addWidget(self.title, 1 if toggle is None else 0)
        self.toggle = None
        if toggle is not None:
            self.toggle = Toggle(bool(toggle))
            head.addWidget(self.toggle)
        head.addStretch(1)
        lay.addLayout(head)
        self.body_widget = QWidget()
        self.body = QVBoxLayout(self.body_widget)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(10)
        lay.addWidget(self.body_widget)
        self.dims = False

    def enable_dim(self):
        """Grise le contenu de la carte quand son interrupteur est éteint."""
        if self.toggle is not None and not self.dims:
            self.dims = True
            self.toggle.toggled.connect(lambda _on: self.refresh_dim())
        self.refresh_dim()

    def refresh_dim(self):
        if not self.dims or self.toggle is None:
            return
        from PyQt6.QtWidgets import QGraphicsOpacityEffect
        on = bool(self.toggle.isChecked())
        eff = QGraphicsOpacityEffect(self.body_widget)
        eff.setOpacity(1.0 if on else 0.35)
        self.body_widget.setGraphicsEffect(eff)
        self.body_widget.setEnabled(on)


def stepper(spin):
    """Entoure une boîte numérique de boutons « − » et « + » bien visibles (la boîte garde ses propres flèches cachées)."""
    from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QSpinBox, QWidget
    spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
    box = QWidget()
    row = QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(4)
    minus, plus = QPushButton("\u2212"), QPushButton("+")
    for b, d in ((minus, -1), (plus, 1)):
        b.setObjectName("step")
        b.setAutoRepeat(True)
        b.setAutoRepeatInterval(80)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _c=False, d=d: spin.stepBy(d))
    row.addWidget(minus)
    row.addWidget(spin)
    row.addWidget(plus)
    return box
