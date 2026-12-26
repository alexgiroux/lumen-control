"""Fenêtre « Sélectionner une émoticône » (écran d'accueil du Kraken V4 Pro), façon Synapse :
champ de recherche, grille de vignettes (dessin + nom), boutons ANNULER / APPLIQUER."""
import base64
import time
import unicodedata
import zlib

from PyQt6.QtCore import QPoint, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                             QVBoxLayout, QWidget)

from rc_kraken_emotes import ANIMATIONS, EMOJIS, PREVIEWS
from rc_style import GREEN

COLUMNS = 5
TILE_W, TILE_H, LABEL_H = 132, 46, 30
_cache = {}


def count():
    return len(EMOJIS)


def name(index):
    return EMOJIS[index][0]


_LEVELS = (1, 6, 8, 13, 15)         # niveaux du casque et gris correspondants à l'écran (relevés sur Synapse)
_GRAYS = (16, 111, 128, 223, 255)
SCALE = 4


def gray(level):
    for (l0, g0), (l1, g1) in zip(zip(_LEVELS, _GRAYS), zip(_LEVELS[1:], _GRAYS[1:])):
        if level <= l1:
            return round(g0 + (g1 - g0) * (max(level, l0) - l0) / (l1 - l0))
    return 255


def pixmap(index):
    """Dessin de l'émoticône (8 x 8 cases agrandies, blanc sur noir)."""
    pm = _cache.get(index)
    if pm is None:
        img = QImage(8, 8, QImage.Format.Format_RGB32)
        for n, c in enumerate(EMOJIS[index][1]):
            g = gray(int(c, 16))
            img.setPixelColor(n % 8, n // 8, QColor(g, g, g))
        pm = QPixmap.fromImage(img).scaled(8 * SCALE, 8 * SCALE, Qt.AspectRatioMode.IgnoreAspectRatio,
                                           Qt.TransformationMode.FastTransformation)
        _cache[index] = pm
    return pm


_prev_cache = {}
EXACT = set(ANIMATIONS)      # images relevées sur capture (70 ms) ; les autres viennent de la vidéo (125 ms)


def animated(index):
    return EMOJIS[index][0] in PREVIEWS


def frame_pixmap(index, now):
    """Image de l'aperçu animé de l'émoticône à l'instant `now` (secondes), ou None si elle n'est pas animée."""
    name_ = EMOJIS[index][0]
    entry = PREVIEWS.get(name_)
    if not entry:
        return None
    frames = _prev_cache.get(name_)
    if frames is None:
        n, blob = entry
        raw = zlib.decompress(base64.b64decode(blob))
        frames = []
        for f in range(n):
            img = QImage(28, 28, QImage.Format.Format_RGB32)
            chunk = raw[f * 784:(f + 1) * 784]
            for k, g in enumerate(chunk):
                img.setPixelColor(k % 28, k // 28, QColor(g, g, g))
            frames.append(QPixmap.fromImage(img))
        _prev_cache[name_] = frames
    period = 0.070 if name_ in EXACT else 0.125
    return frames[int(now / period) % len(frames)]


def _plain(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("œ", "oe")) if c.isalnum())


def matches(query, index):
    """Vrai si le nom de l'émoticône contient la recherche (sans accents ni majuscules)."""
    q = _plain(query)
    return not q or q in _plain(name(index))


class Tile(QWidget):
    clicked = pyqtSignal(int)

    def __init__(self, index):
        super().__init__()
        self.index, self.selected, self.hover = index, False, False
        self.setFixedSize(TILE_W, TILE_H + LABEL_H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setToolTip(name(index))

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.index)

    def paintEvent(self, _):
        p = QPainter(self)
        box = QRectF(0.5, 0.5, TILE_W - 1, TILE_H - 1)
        p.fillRect(box, QColor("#101010"))
        pm = frame_pixmap(self.index, time.monotonic()) or pixmap(self.index)
        p.drawPixmap(QPoint((TILE_W - pm.width()) // 2, (TILE_H - pm.height()) // 2), pm)
        color = QColor(GREEN) if self.selected else (QColor("#8a8a8a") if self.hover else QColor("#5d5d5d"))
        p.setPen(QPen(color, 2 if self.selected else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(box)
        f = QFont(self.font())
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(GREEN) if self.selected else QColor("#d8d8d8"))
        p.drawText(QRectF(0, TILE_H + 2, TILE_W, LABEL_H - 2),
                   int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                   name(self.index))


class EmojiDialog(QDialog):
    """result_index : numéro de l'émoticône choisie (None si annulé)."""

    def __init__(self, current=-1, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sélectionner une émoticône")
        self.result_index = None
        self.tiles = []
        self.sel = current if 0 <= current < count() else -1
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(12)
        title = QLabel("SÉLECTIONNER UNE ÉMOTICÔNE")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(290)
        self.search.textChanged.connect(self._filter)
        lay.addWidget(self.search)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QScrollArea.Shape.NoFrame)
        holder = QWidget()
        self.grid = QGridLayout(holder)
        self.grid.setHorizontalSpacing(16)
        self.grid.setVerticalSpacing(10)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        for i in range(count()):
            t = Tile(i)
            t.selected = (i == self.sel)
            t.clicked.connect(self._pick)
            self.tiles.append(t)
        self.empty = QLabel("Aucune émoticône ne correspond.")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.hide()
        self.area.setWidget(holder)
        lay.addWidget(self.area, 1)
        lay.addWidget(self.empty)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("ANNULER")
        cancel.clicked.connect(self.reject)
        self.ok = QPushButton("APPLIQUER")
        self.ok.setDefault(True)
        self.ok.setEnabled(self.sel >= 0)
        self.ok.clicked.connect(self._apply)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        row.addStretch(1)
        lay.addLayout(row)
        self.resize(5 * TILE_W + 4 * 16 + 80, 720)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._animate)
        self.timer.start(60)
        self._filter("")
        if self.sel >= 0:
            self.area.ensureWidgetVisible(self.tiles[self.sel])

    def _animate(self):
        for t in self.tiles:
            if t.isVisible() and animated(t.index):
                t.update()

    def _filter(self, text):
        shown = [t for t in self.tiles if matches(text, t.index)]
        for t in self.tiles:
            t.setVisible(False)
            self.grid.removeWidget(t)
        for n, t in enumerate(shown):
            self.grid.addWidget(t, n // COLUMNS, n % COLUMNS)
            t.setVisible(True)
        self.empty.setVisible(not shown)
        self.area.setVisible(bool(shown))

    def _pick(self, index):
        self.sel = index
        for t in self.tiles:
            t.selected = (t.index == index)
            t.update()
        self.ok.setEnabled(True)

    def _apply(self):
        if self.sel >= 0:
            self.result_index = self.sel
            self.accept()
