"""Égaliseur à dix points façon Synapse : on tire chaque point vers le haut ou le bas (de -6 à +6 dB)."""
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from rc_style import GREEN, MUTED, TEXT

BANDS = ("31Hz", "63Hz", "125Hz", "250Hz", "500Hz", "1kHz", "2kHz", "4kHz", "8kHz", "16kHz")
# Réglages relevés sur les courbes de Synapse (31 Hz -> 16 kHz).
PRESETS = (
    ("game", "JEU", (-4, -1, 1, 2, 3, 3, 3, 3, 3, 2)),
    ("movie", "FILM", (5, 5, 0, -2, -2, 1, 4, 5, 4, 2)),
    ("music", "MUSIQUE", (4, 3, 2, 1, 1, 1, 2, 2, 1, 0)),
)
LIMIT = 6
# Groupes de fréquences affichés sous la courbe : (nom, bord gauche, bord droit) en « numéro de bande ».
GROUPS = (("SUB-BASSE", -0.36, 0.76), ("BASSES", 0.78, 2.88), ("BASSES MOYENNES", 2.9, 4.36),
          ("GAMME MOYENNE", 4.38, 6.39), ("MOYENNE SUPÉRIEURE", 6.41, 7.76), ("AIGUS", 7.78, 9.56))


def preset_of(gains):
    """Identifiant du préréglage correspondant à ces gains, sinon « custom »."""
    g = tuple(int(x) for x in gains)
    for key, _label, vals in PRESETS:
        if g == vals:
            return key
    return "custom"


class EqGraph(QWidget):
    changed = pyqtSignal(list)         # pendant le glissement
    released = pyqtSignal(list)        # à la fin du glissement

    def __init__(self):
        super().__init__()
        self.vals = [0] * 10
        self._drag = None
        self.setMinimumHeight(360)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def values(self):
        return list(self.vals)

    def set_values(self, vals):
        self.vals = [max(-LIMIT, min(LIMIT, int(v))) for v in list(vals)[:10]]
        self.vals += [0] * (10 - len(self.vals))
        self.update()

    # -- géométrie
    def _plot(self):
        return QRectF(46, 10, max(100, self.width() - 46 - 110), self.height() - 100)

    def _x(self, i):
        r = self._plot()
        return r.left() + (i + 0.5) * r.width() / 10

    def _y(self, v):
        r = self._plot()
        return r.top() + (LIMIT - v) / (2 * LIMIT) * r.height()

    def _value_at(self, y):
        r = self._plot()
        v = LIMIT - (y - r.top()) / r.height() * 2 * LIMIT
        return int(max(-LIMIT, min(LIMIT, round(v))))

    def _band_at(self, x):
        r = self._plot()
        return int(max(0, min(9, (x - r.left()) / r.width() * 10)))

    # -- souris
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = self._band_at(e.position().x())
            self._move(e.position().y())

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self._move(e.position().y())

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.released.emit(self.values())

    def _move(self, y):
        v = self._value_at(y)
        if v != self.vals[self._drag]:
            self.vals[self._drag] = v
            self.update()
            self.changed.emit(self.values())

    # -- dessin
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._plot()
        small = QFont(self.font())
        small.setPointSizeF(8.5)
        p.setFont(small)
        for i in range(10):                                   # lignes verticales et repères du zéro
            x = self._x(i)
            p.setPen(QPen(QColor("#2c2c2c"), 2))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(QPen(QColor("#27531f"), 4))
            p.drawPoint(QPointF(x, self._y(0)))
            p.setPen(QColor(TEXT))
            p.drawText(QRectF(x - 40, r.bottom() + 10, 80, 20), Qt.AlignmentFlag.AlignCenter, BANDS[i])
        p.setPen(QColor(TEXT))                                # graduations à droite
        for v, txt in ((6, "+6dB"), (3, "+3dB"), (0, "0"), (-3, "-3dB"), (-6, "-6dB")):
            p.drawText(QRectF(r.right() + 8, self._y(v) - 10, 60, 20),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, txt)
        pts = [QPointF(self._x(i), self._y(v)) for i, v in enumerate(self.vals)]
        p.setPen(QPen(QColor(GREEN), 2))
        for a, b in zip(pts, pts[1:]):
            p.drawLine(a, b)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(GREEN))
        for pt in pts:
            p.drawEllipse(pt, 7.5, 7.5)
        p.setBrush(QColor("#1d1d1d"))                         # étiquettes de groupes
        step = r.width() / 10
        for name, a, b in GROUPS:
            x0, x1 = r.left() + (a + 0.5) * step, r.left() + (b + 0.5) * step
            box = QRectF(x0, r.bottom() + 36, x1 - x0, 24)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRect(box)
            p.setPen(QColor(MUTED))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, name)


# ---------------------------------------------------------------- égaliseur du micro ----
MIC_LIMIT = 12
MIC_PRESETS = (
    ("voice", "🎙", (2, 4, 6, 7, 7, 7, 7, 6, 4, 2)),
    ("broadcast", "📢", (4, 4, 4, 3, -2, -7, -4, -2, -3, -5)),
    ("group", "👥", (-7, -5, -4, -3, -1, 1, 3, 2, 1, 0)),
)


def mic_preset_of(gains):
    g = tuple(int(x) for x in gains)
    for key, _icon, vals in MIC_PRESETS:
        if g == vals:
            return key
    return "custom"


class MicEq(QWidget):
    """Dix barres verticales (de -12 à +12 dB) : on clique ou on tire pour régler chacune."""

    changed = pyqtSignal(list)
    released = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.vals = [0] * 10
        self._drag = None
        self.setMinimumHeight(330)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def values(self):
        return list(self.vals)

    def set_values(self, vals):
        v = [max(-MIC_LIMIT, min(MIC_LIMIT, int(x))) for x in list(vals)[:10]]
        self.vals = v + [0] * (10 - len(v))
        self.update()

    def _plot(self):
        return QRectF(10, 8, max(100, self.width() - 10 - 70), self.height() - 50)

    def _x(self, i):
        r = self._plot()
        return r.left() + (i + 0.5) * r.width() / 10

    def _y(self, v):
        r = self._plot()
        return r.top() + (MIC_LIMIT - v) / (2 * MIC_LIMIT) * r.height()

    def _value_at(self, y):
        r = self._plot()
        v = MIC_LIMIT - (y - r.top()) / r.height() * 2 * MIC_LIMIT
        return int(max(-MIC_LIMIT, min(MIC_LIMIT, round(v))))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            r = self._plot()
            self._drag = int(max(0, min(9, (e.position().x() - r.left()) / r.width() * 10)))
            self._move(e.position().y())

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self._move(e.position().y())

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.released.emit(self.values())

    def _move(self, y):
        v = self._value_at(y)
        if v != self.vals[self._drag]:
            self.vals[self._drag] = v
            self.update()
            self.changed.emit(self.values())

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._plot()
        small = QFont(self.font())
        small.setPointSizeF(8.5)
        p.setFont(small)
        for i, v in enumerate(self.vals):
            x = self._x(i)
            p.setPen(QPen(QColor("#3a3a3a"), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(QPen(QColor("#e6e6e6"), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x, self._y(v)), QPointF(x, r.bottom()))
            p.setPen(QColor(TEXT))
            p.drawText(QRectF(x - 30, r.bottom() + 12, 60, 20), Qt.AlignmentFlag.AlignCenter, BANDS[i])
        p.setPen(QColor(TEXT))
        for v in (12, 6, 0, -6, -12):
            txt = f"{v:+d}dB" if v else "0dB"
            p.drawText(QRectF(r.right() + 8, self._y(v) - 10, 60, 20),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, txt)
