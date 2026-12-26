"""Fenêtre « Personnaliser le compteur audio » (écran d'accueil du Kraken V4 Pro), façon Synapse :
aperçu, informations multimédia (titre et artiste, en haut ou en bas), visualiseur avec trois styles.

Les réglages sont gardés dans ~/.config/lumen-control/audiometre.json et envoyés au casque par
rc_kraken_home.audio_params (commande 17 02 05 + 4 octets, relevée sur Synapse)."""
import copy
import json
import math

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QLabel, QPushButton, QRadioButton, QVBoxLayout,
                             QWidget)

from rc_style import GREEN, Toggle
import rc_common as rc

CONFIG = rc.CONFIG_DIR / "audiometre.json"
DEFAULT = {"info_on": True, "info_pos": "haut", "vis_on": True, "style": 0}
STYLES = 3
TRACK = "(Track Title - Artiste Name)"


def load_config():
    cfg = copy.deepcopy(DEFAULT)
    try:
        cfg.update(json.loads(CONFIG.read_text()))
    except (OSError, ValueError):
        pass
    if cfg.get("style") not in range(STYLES):
        cfg["style"] = 0
    if cfg.get("info_pos") not in ("haut", "bas"):
        cfg["info_pos"] = "haut"
    return cfg


def save_config(cfg):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(cfg))
    except OSError:
        pass


def draw_style(p, style, rect, phase=0.0):
    """Dessine un style de visualiseur (blanc sur fond noir) dans rect. Styles : 0 barres centrées fines,
    1 spectre en colonnes, 2 points sur une onde."""
    x0, y0, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    white = QColor("#f2f2f2")
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(white)
    if style == 0:
        n = 32
        step = w / n
        for i in range(n):
            t = i / (n - 1)
            amp = 0.12 + 0.88 * math.exp(-((t - 0.5 + 0.05 * math.sin(phase)) ** 2) / 0.03)
            bh = max(2.0, h * amp)
            p.drawRect(QRectF(x0 + i * step + 1, y0 + (h - bh) / 2, max(1.5, step - 2), bh))
    elif style == 1:
        n = 28
        step = w / n
        for i in range(n):
            t = i / (n - 1)
            amp = 0.10 + 0.9 * math.exp(-((t - 0.45) ** 2) / 0.05) * (0.7 + 0.3 * math.sin(i * 1.7 + phase))
            bh = max(2.0, h * min(1.0, amp))
            p.drawRect(QRectF(x0 + i * step + 1, y0 + h - bh, max(1.5, step - 2), bh))
    else:
        n = 36
        step = w / n
        for i in range(n):
            y = y0 + h / 2 + math.sin(i * 0.55 + phase) * h * 0.18 + math.sin(i * 1.9) * h * 0.06
            p.drawEllipse(QRectF(x0 + i * step + 1, y - 2, 4, 4))


class MeterPreview(QWidget):
    """Aperçu de l'écran du casque (comme l'encadré « Aperçu » de Synapse)."""

    def __init__(self, w=234, h=66):
        super().__init__()
        self.setFixedSize(w, h)
        self.cfg = copy.deepcopy(DEFAULT)

    def show_cfg(self, cfg):
        self.cfg = cfg
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#000000"))
        c = self.cfg
        text_h = 15 if c["info_on"] else 0
        top = text_h if (c["info_on"] and c["info_pos"] == "haut") else 0
        if c["vis_on"]:
            draw_style(p, c["style"], QRectF(6, top + 4, w - 12, h - text_h - 8))
        if c["info_on"]:
            f = QFont(self.font())
            f.setPixelSize(11)
            p.setFont(f)
            p.setPen(QColor("#f2f2f2"))
            y = 1 if c["info_pos"] == "haut" else h - text_h - 1
            p.drawText(QRectF(3, y, w - 6, text_h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, TRACK)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#555555"), 1))
        p.drawRect(0, 0, w - 1, h - 1)


class StyleTile(QWidget):
    """Vignette cliquable d'un style de visualiseur."""
    clicked = pyqtSignal()

    def __init__(self, style):
        super().__init__()
        self.style, self.selected, self.hover = style, False, False
        self.setFixedSize(176, 48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if self.isEnabled() and e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        draw_style(p, self.style, QRectF(5, 4, self.width() - 10, self.height() - 8), phase=self.style * 1.3)
        p.setBrush(Qt.BrushStyle.NoBrush)
        on = self.selected
        p.setPen(QPen(QColor(GREEN) if on else (QColor("#7a7a7a") if self.hover else QColor("#3a3a3a")), 3 if on else 1))
        p.drawRect(QRectF(1, 1, self.width() - 2, self.height() - 2))


class AudioMeterDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Personnaliser le compteur audio")
        self.cfg = copy.deepcopy(cfg)
        v = QVBoxLayout(self)
        v.setSpacing(10)

        v.addWidget(QLabel("APERÇU"))
        row = QHBoxLayout()
        self.preview = MeterPreview()
        row.addWidget(self.preview)
        row.addSpacing(12)
        reset = QPushButton("Réinitialiser aux valeurs par défaut")
        reset.setFlat(True)
        reset.clicked.connect(self._reset)
        row.addWidget(reset)
        row.addStretch(1)
        v.addLayout(row)

        head = QHBoxLayout()
        head.addWidget(QLabel("INFORMATIONS MULTIMÉDIA"))
        self.info_toggle = Toggle(self.cfg["info_on"])
        self.info_toggle.toggled.connect(lambda on: self._set("info_on", bool(on)))
        head.addWidget(self.info_toggle)
        head.addStretch(1)
        v.addLayout(head)
        v.addWidget(self._note("Affiche le titre de la piste et le nom de l'artiste de la musique ou du contenu "
                               "multimédia en cours de lecture."))
        pos = QHBoxLayout()
        self.pos_group = QButtonGroup(self)
        self.pos_btns = {}
        for key, text in (("haut", "Haut"), ("bas", "Bas")):
            r = QRadioButton(text)
            r.setChecked(self.cfg["info_pos"] == key)
            r.clicked.connect(lambda _, key=key: self._set("info_pos", key))
            self.pos_group.addButton(r)
            self.pos_btns[key] = r
            pos.addWidget(r)
        pos.addStretch(1)
        self.pos_holder = QWidget()
        self.pos_holder.setLayout(pos)
        v.addWidget(self.pos_holder)

        head2 = QHBoxLayout()
        head2.addWidget(QLabel("VISUALISEUR"))
        self.vis_toggle = Toggle(self.cfg["vis_on"])
        self.vis_toggle.toggled.connect(lambda on: self._set("vis_on", bool(on)))
        head2.addWidget(self.vis_toggle)
        head2.addStretch(1)
        v.addLayout(head2)
        v.addWidget(self._note("Affiche des formes d'ondes sensibles à l'audio lors de la lecture de musique ou de "
                               "contenu multimédia."))
        tiles = QHBoxLayout()
        self.tiles = []
        for i in range(STYLES):
            t = StyleTile(i)
            t.clicked.connect(lambda i=i: self._set("style", i))
            tiles.addWidget(t)
            self.tiles.append(t)
        tiles.addStretch(1)
        self.tiles_holder = QWidget()
        self.tiles_holder.setLayout(tiles)
        v.addWidget(self.tiles_holder)

        v.addStretch(1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Appliquer")
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        btns.addStretch(1)
        v.addLayout(btns)
        self._refresh()

    @staticmethod
    def _note(text):
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setObjectName("muted")
        return lab

    def _set(self, key, value):
        self.cfg[key] = value
        self._refresh()

    def _reset(self):
        self.cfg = copy.deepcopy(DEFAULT)
        for tog, key in ((self.info_toggle, "info_on"), (self.vis_toggle, "vis_on")):
            tog.blockSignals(True)
            tog.setChecked(self.cfg[key])
            tog.blockSignals(False)
        for key, r in self.pos_btns.items():
            r.setChecked(key == self.cfg["info_pos"])
        self._refresh()

    def _refresh(self):
        c = self.cfg
        self.pos_holder.setEnabled(c["info_on"])
        self.tiles_holder.setEnabled(c["vis_on"])
        for i, t in enumerate(self.tiles):
            t.selected = (i == c["style"])
            t.setEnabled(c["vis_on"])
            t.update()
        self.preview.show_cfg(c)

    def config(self):
        return copy.deepcopy(self.cfg)
