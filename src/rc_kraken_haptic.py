"""Onglet Haptiques du Kraken V4 Pro : profils audio en haptique et fenêtre « profil personnalisé »."""
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import (QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout,
                             QWidget)

from rc_style import GREEN, MUTED, TEXT, stepper

# clé, nom, description, ligne sur la voix, fréquence maximale par défaut (Hz)
PROFILES = (
    ("controlled", "CONTRÔLÉ",
     "Profil profond, axé sur les basses, avec une réponse semblable à celle d'un caisson de basse. Conçu pour "
     "renforcer la présence des basses par des sensations physiques.",
     "La voix déclenche rarement les haptiques (y compris dans le chat du jeu).", 80),
    ("balanced", "ÉQUILIBRÉE",
     "Profil équilibré avec immersion. Optimisé pour avoir une réponse en douceur pour les scènes légères, et des "
     "réponses fortes pour les événements de haute intensité.",
     "La voix peut déclencher légèrement les haptiques (y compris dans le chat du jeu).", 110),
    ("dynamic", "DYNAMIQUE",
     "Profil réactif optimisant l'immersion et la conscience spatiale. Les événements chargés d'action paraîtront "
     "plus vivants et plus présents.",
     "La voix peut souvent déclencher les haptiques (y compris dans le chat du jeu).", 200),
)
BASE_NAMES = {k: n.capitalize() for k, n, *_ in PROFILES}
F_MIN, F_MAX = 20, 200


def profile(key):
    return next(p for p in PROFILES if p[0] == key)


class HapticRange(QWidget):
    """Plage de fréquences (20 à 200 Hz) et gain : la poignée du haut règle le gain, celle de droite la fréquence max."""

    changed = pyqtSignal(int, int)         # fréquence max, gain %

    def __init__(self):
        super().__init__()
        self.fmax, self.gain = 200, 100
        self._drag = None
        self.setMinimumHeight(300)

    def set_values(self, fmax, gain):
        self.fmax = max(F_MIN + 10, min(F_MAX, int(fmax)))
        self.gain = max(0, min(100, int(gain)))
        self.update()

    def _plot(self):
        return QRectF(16, 10, max(100, self.width() - 16 - 60), 220)

    def _fx(self, f):
        r = self._plot()
        return r.left() + (f - F_MIN) / (F_MAX - F_MIN) * r.width()

    def _gy(self, g):
        r = self._plot()
        return r.bottom() - g / 100 * r.height()

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        x, y = e.position().x(), e.position().y()
        near_right = abs(x - self._fx(self.fmax)) < 14
        near_top = abs(y - self._gy(self.gain)) < 14 and self._fx(F_MIN) <= x <= self._fx(self.fmax)
        self._drag = "right" if near_right else "top" if near_top else None
        if self._drag:
            self.mouseMoveEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        r = self._plot()
        if self._drag == "right":
            f = F_MIN + (e.position().x() - r.left()) / r.width() * (F_MAX - F_MIN)
            self.fmax = int(max(F_MIN + 10, min(F_MAX, round(f / 10) * 10)))
        else:
            g = (r.bottom() - e.position().y()) / r.height() * 100
            self.gain = int(max(0, min(100, round(g))))
        self.update()
        self.changed.emit(self.fmax, self.gain)

    def mouseReleaseEvent(self, _e):
        self._drag = None

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._plot()
        small = QFont(self.font())
        small.setPointSizeF(8.5)
        p.setFont(small)
        p.fillRect(r, QColor("#050505"))
        x1, y1 = self._fx(self.fmax), self._gy(self.gain)
        grad = QLinearGradient(0, y1, 0, r.bottom())
        grad.setColorAt(0, QColor(40, 110, 30, 200))
        grad.setColorAt(1, QColor(10, 40, 10, 200))
        p.fillRect(QRectF(r.left(), y1, x1 - r.left(), r.bottom() - y1), grad)
        p.setPen(QPen(QColor("#1f3a1c"), 1))
        for i in range(19):                                  # quadrillage
            x = r.left() + i * r.width() / 18
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        for v in (0, 25, 50, 75, 100):
            y = self._gy(v)
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        p.setPen(QPen(QColor(GREEN), 2))
        p.drawLine(QPointF(r.left(), y1), QPointF(x1, y1))
        p.drawLine(QPointF(r.left(), y1), QPointF(r.left(), r.bottom()))
        p.drawLine(QPointF(x1, y1), QPointF(x1, r.bottom()))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(GREEN))
        p.drawRoundedRect(QRectF((r.left() + x1) / 2 - 14, y1 - 7, 28, 14), 3, 3)
        p.drawRect(QRectF(x1 - 5, r.bottom() + 2, 10, 10))
        p.drawRect(QRectF(r.left() - 5, r.bottom() + 2, 10, 10))
        p.setPen(QColor(TEXT))
        for v in (100, 75, 50, 25, 0):
            p.drawText(QRectF(r.right() + 8, self._gy(v) - 10, 50, 20),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, str(v))
        for f in (20, 40, 60, 80, 100, 120, 140, 160, 180, 200):
            p.drawText(QRectF(self._fx(f) - 25, r.bottom() + 14, 50, 18), Qt.AlignmentFlag.AlignCenter, f"{f}Hz")
        p.setPen(QColor(MUTED))
        p.fillRect(QRectF(r.left(), r.bottom() + 36, self._fx(60) - r.left(), 22), QColor("#1d1d1d"))
        p.fillRect(QRectF(self._fx(60) + 2, r.bottom() + 36, r.right() - self._fx(60) - 2, 22), QColor("#1d1d1d"))
        p.drawText(QRectF(r.left(), r.bottom() + 36, self._fx(60) - r.left(), 22), Qt.AlignmentFlag.AlignCenter, "SUB-BASSE")
        p.drawText(QRectF(self._fx(60) + 2, r.bottom() + 36, r.right() - self._fx(60), 22),
                   Qt.AlignmentFlag.AlignCenter, "BASSES")


class HapticDialog(QDialog):
    """« Audio en haptique : profil personnalisé »."""

    def __init__(self, parent, base, fmax, gain):
        super().__init__(parent)
        self.setWindowTitle("Audio en haptique : profil personnalisé")
        self.setMinimumSize(780, 700)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        top = QHBoxLayout()
        top.addWidget(QLabel("Personnaliser sur la base de"))
        self.base = QComboBox()
        for k, n, *_ in PROFILES:
            self.base.addItem(n.capitalize(), k)
        i = self.base.findData(base)
        self.base.setCurrentIndex(i if i >= 0 else 2)
        self.base.activated.connect(lambda _i: self._reset())
        top.addWidget(self.base)
        top.addStretch(1)
        reset = QPushButton("RÉINITIALISER")
        reset.clicked.connect(self._reset)
        top.addWidget(reset)
        lay.addLayout(top)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setObjectName("muted")
        lay.addWidget(self.info)
        self.graph = HapticRange()
        self.graph.changed.connect(self._graph_moved)
        lay.addWidget(self.graph)
        sig = QFrame()
        sig.setObjectName("card")
        sl = QHBoxLayout(sig)
        sl.addWidget(QLabel("PLAGE D'ENTRÉE AUDIO  — Min. (Hz) 20   Max. (Hz)"))
        self.sp_max = QSpinBox()
        self.sp_max.setRange(F_MIN + 10, F_MAX)
        self.sp_max.setSingleStep(10)
        sl.addWidget(stepper(self.sp_max))
        sl.addWidget(QLabel("GAIN HAPTIQUE  — Niveau de gain (%)"))
        self.sp_gain = QSpinBox()
        self.sp_gain.setRange(0, 100)
        sl.addWidget(stepper(self.sp_gain))
        sl.addStretch(1)
        lay.addWidget(sig)
        lay.addStretch(1)
        close = QPushButton("ENREGISTRER ET FERMER")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self.sp_max.valueChanged.connect(self._spin_moved)
        self.sp_gain.valueChanged.connect(self._spin_moved)
        self._set(fmax, gain)
        self._text()

    def _set(self, fmax, gain):
        for w in (self.sp_max, self.sp_gain):
            w.blockSignals(True)
        self.sp_max.setValue(int(fmax))
        self.sp_gain.setValue(int(gain))
        for w in (self.sp_max, self.sp_gain):
            w.blockSignals(False)
        self.graph.set_values(fmax, gain)

    def _text(self):
        _k, _n, desc, voice, _f = profile(self.base.currentData())
        self.info.setText(f"{desc}\n{voice}")

    def _reset(self):
        self._set(profile(self.base.currentData())[4], 100)
        self._text()

    def _graph_moved(self, fmax, gain):
        self._set(fmax, gain)

    def _spin_moved(self, *_):
        self.graph.set_values(self.sp_max.value(), self.sp_gain.value())

    def result_values(self):
        return self.base.currentData(), self.sp_max.value(), self.sp_gain.value()


class ChoiceRow(QWidget):
    """Rangée de petits boutons à choix unique ; même interface que QComboBox pour le code existant."""

    activated = pyqtSignal(int)

    def __init__(self, choices):
        super().__init__()
        from PyQt6.QtWidgets import QButtonGroup
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.data = list(choices)
        self.btns = []
        self.grp = QButtonGroup(self)
        for i, v in enumerate(self.data):
            b = QPushButton(str(v))
            b.setCheckable(True)
            b.setMinimumWidth(48)
            b.setFixedHeight(30)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton{background:#222222;border:1px solid #4a4a4a;border-radius:2px;color:#e6e6e6;}"
                "QPushButton:hover{border:1px solid #8a8a8a;}"
                "QPushButton:checked{border:2px solid #44d62c;color:#ffffff;background:#1a1a1a;}")
            self.grp.addButton(b)
            b.clicked.connect(lambda _c=False, i=i: self.activated.emit(i))
            self.btns.append(b)
            lay.addWidget(b)
        lay.addStretch(1)

    def findData(self, v):
        return self.data.index(v) if v in self.data else -1

    def setCurrentIndex(self, i):
        if 0 <= i < len(self.btns):
            self.btns[i].setChecked(True)

    def currentData(self):
        return next((v for v, b in zip(self.data, self.btns) if b.isChecked()), self.data[0])


class _SaverButton(QPushButton):
    """Grande case d'économiseur d'écran : fond noir, dessin au centre, contour vert si choisie."""

    def __init__(self, kind, text):
        super().__init__()
        self.kind, self.label = kind, text
        self.setCheckable(True)
        self.setMinimumHeight(52)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _):
        from PyQt6.QtCore import QPointF, QRectF
        from PyQt6.QtGui import QColor, QFont, QPainter, QPen
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        w, h = self.width(), self.height()
        light = QColor("#cfcfcf")
        f = QFont(self.font())
        if self.kind == "none":
            f.setPixelSize(11)
            p.setFont(f)
            p.setPen(QColor("#bdbdbd"))
            p.drawText(QRectF(0, 0, w, h), int(Qt.AlignmentFlag.AlignCenter), self.label)
        elif self.kind in ("logo", "razer"):          # du texte seulement : pas de dessin du logo de Razer
            f.setPixelSize(13)
            f.setBold(True)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 5)
            p.setFont(f)
            p.setPen(QColor("#f2f2f2"))
            p.drawText(QRectF(0, 0, w, h), int(Qt.AlignmentFlag.AlignCenter), self.kind.upper())
        else:                                   # orbe
            p.setPen(QPen(light, 2))
            p.setBrush(QColor("#555555"))
            c = QPointF(w * 0.5, h * 0.5)
            p.drawEllipse(c, 9, 9)
            p.setBrush(QColor("#000000"))
            p.drawEllipse(c + QPointF(2, -1), 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        on = self.isChecked()
        p.setPen(QPen(QColor("#44d62c") if on else QColor("#3a3a3a"), 2 if on else 1))
        p.drawRect(QRectF(1, 1, w - 2, h - 2))


class TileChoice(QWidget):
    """Grille de grandes cases à choix unique (économiseur d'écran) ; `kinds` donne le dessin de chaque case."""

    chosen = pyqtSignal(int)

    def __init__(self, labels, kinds=None):
        super().__init__()
        from PyQt6.QtWidgets import QButtonGroup, QGridLayout
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(10)
        self.btns = []
        self.grp = QButtonGroup(self)
        kinds = kinds or ["none"] * len(labels)
        for i, t in enumerate(labels):
            b = _SaverButton(kinds[i], t)
            self.grp.addButton(b)
            b.clicked.connect(lambda _c=False, i=i: self.chosen.emit(i))
            self.btns.append(b)
            g.addWidget(b, i // 2, i % 2)

    def select(self, i):
        if 0 <= i < len(self.btns):
            self.btns[i].setChecked(True)
            for b in self.btns:
                b.update()
