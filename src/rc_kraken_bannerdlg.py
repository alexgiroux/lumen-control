"""Fenêtre « PERSONNALISER LA BANNIÈRE » calquée sur Synapse : aperçu (lecture / pause), interrupteur Image, grille des
8 images du casque, position Haut/Bas, texte, police, taille, style, sens de défilement, ANNULER / APPLIQUER."""
import copy

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QFontComboBox, QGridLayout, QHBoxLayout, QLabel,
                             QPlainTextEdit, QPushButton, QRadioButton, QVBoxLayout, QWidget)

import rc_kraken_banner as kb
from rc_style import GREEN, Toggle
import rc_common as rc

SIZES = (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 30, 36)
# dessins approchés des 8 images du casque (ordre de la grille de Synapse) : (texte, style)
IMAGES = (("R A Z E R", "razer"), ("R A Z E R", "razer2"), ("FOR GAMERS. BY GAMERS.", "plain"), ("SNEKI SNEK", "snek"),
          ("G A M E  O N", "wave"), ("A F K  B R B", "lines"), ("G G  E Z", "check"), ("A I M B O T", "lines"))
TW, TH = 232, 22


_pix = {}


def _custom(n):
    """~/.local/share/lumen-control/apercus/banniere-N.png (N de 1 à 8), si présent, remplace le dessin approché."""
    if n not in _pix:
        f = rc.DATA_DIR / "apercus" / ("banniere-%d.png" % (n + 1))
        pm = QPixmap(str(f)) if f.exists() else None
        _pix[n] = pm if pm is not None and not pm.isNull() else None
    return _pix[n]


def draw_image(p, n, rect):
    """Dessine l'image n dans rect : le fichier d'aperçu s'il existe, sinon un bandeau approché."""
    pm = _custom(n)
    if pm is not None:
        p.drawPixmap(rect.toRect(), pm)
        return
    text, style = IMAGES[n]
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    p.fillRect(rect, QColor("#f4f4f4") if style in ("razer", "razer2", "plain", "snek") else QColor("#000000"))
    f = QFont()
    f.setBold(True)
    f.setPixelSize(int(h * 0.55))
    p.setFont(f)
    dark = style in ("razer", "razer2", "plain", "snek")
    p.setPen(QColor("#000000") if dark else QColor("#f4f4f4"))
    if style in ("lines", "wave", "check"):
        pen = QPen(QColor("#f4f4f4"), 1)
        p.setPen(pen)
        for k in range(0, int(h), 4):
            if style == "lines":
                p.drawLine(QPointF(x, y + k), QPointF(x + w, y + k))
        if style == "check":
            for i in range(0, int(w), 8):
                for j in range(0, int(h), 8):
                    if (i // 8 + j // 8) % 2 == 0:
                        p.fillRect(QRectF(x + i, y + j, 4, 4), QColor("#808080"))
        p.fillRect(QRectF(x + w * 0.3, y + 2, w * 0.4, h - 4), QColor("#000000"))
        p.setPen(QColor("#f4f4f4"))
    p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)


class Thumb(QWidget):
    clicked = pyqtSignal(int)

    def __init__(self, n):
        super().__init__()
        self.n, self.on = n, False
        self.setFixedSize(TW + 4, TH + 4)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.n)

    def paintEvent(self, _):
        p = QPainter(self)
        draw_image(p, self.n, QRectF(2, 2, TW, TH))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(GREEN), 2) if self.on else QPen(QColor("#2e2e2e"), 1))
        p.drawRect(QRectF(1, 1, TW + 2, TH + 2))


class Preview(QWidget):
    """Écran du casque (232 x 64) : image en haut ou en bas, texte qui défile."""

    def __init__(self, dlg):
        super().__init__()
        self.dlg, self.t, self.playing = dlg, 0, True
        self.setFixedSize(kb.WIDTH + 2, 66)

    def paintEvent(self, _):
        c = self.dlg.config()
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#000000"))
        text = QPixmap.fromImage(kb.text_image(c))
        if c["image_on"]:
            iy = 1 if not c["bottom"] else 1 + 44
            draw_image(p, c["image"], QRectF(1, iy, kb.WIDTH, 20))
            ty = 21 if not c["bottom"] else 1
        else:
            ty = 11
        p.setClipRect(QRectF(1, ty, kb.WIDTH, 44) if c["image_on"] else QRectF(1, 1, kb.WIDTH, 64))
        n = (self.t * 3) % (kb.WIDTH if c["scroll"] < 2 else 44)
        d = c["scroll"]
        if d < 2:
            p.drawPixmap(QPoint(1 + (-n if d == 0 else n), ty), text)
        else:
            p.drawPixmap(QPoint(1, ty + (-n if d == 2 else n)), text)
        p.setClipping(False)
        p.setPen(QColor("#5c5c5c"))
        p.drawRect(0, 0, self.width() - 1, self.height() - 1)


class ArrowButton(QPushButton):
    """Bouton de sens de défilement (0 ←, 1 →, 2 ↑, 3 ↓)."""

    def __init__(self, i):
        super().__init__()
        self.i = i
        self.setCheckable(True)
        self.setFixedSize(46, 28)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor(GREEN) if self.isChecked() else QColor("#d0d0d0")
        p.setPen(QPen(col, 2))
        c = QPointF(self.width() / 2, self.height() / 2)
        horiz = self.i < 2
        sgn = -1 if self.i in (0, 2) else 1
        if horiz:
            p.drawLine(c + QPointF(-9, 0), c + QPointF(9, 0))
            p.drawPolyline(QPolygonF([c + QPointF(sgn * 9 - sgn * 4, -4), c + QPointF(sgn * 9, 0), c + QPointF(sgn * 9 - sgn * 4, 4)]))
        else:
            p.drawLine(c + QPointF(0, -8), c + QPointF(0, 8))
            p.drawPolyline(QPolygonF([c + QPointF(-4, sgn * 8 - sgn * 4), c + QPointF(0, sgn * 8), c + QPointF(4, sgn * 8 - sgn * 4)]))


def _label(text):
    lab = QLabel(text)
    lab.setStyleSheet("color:#cfcfcf; font-size:11px;")
    return lab


class BannerDialog(QDialog):
    def __init__(self, cfg=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Personnaliser la bannière")
        self.cfg = copy.deepcopy(cfg or kb.load_config())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 16, 28, 18)
        lay.setSpacing(10)
        title = QLabel("PERSONNALISER LA BANNIÈRE")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        # aperçu
        top = QHBoxLayout()
        top.addStretch(1)
        col = QVBoxLayout()
        col.addWidget(_label("APERÇU"))
        self.preview = Preview(self)
        col.addWidget(self.preview)
        top.addLayout(col)
        ctl = QVBoxLayout()
        row = QHBoxLayout()
        back = QPushButton("⏮")
        self.play = QPushButton("⏸")
        back.setFixedWidth(34)
        self.play.setFixedWidth(34)
        back.clicked.connect(lambda: setattr(self.preview, "t", 0))
        self.play.clicked.connect(self._toggle_play)
        row.addWidget(back)
        row.addWidget(self.play)
        ctl.addLayout(row)
        reset = QPushButton("Réinitialiser aux valeurs par défaut")
        reset.setFlat(True)
        reset.setStyleSheet("text-decoration: underline; border:none; text-align:left;")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(self._reset)
        ctl.addWidget(reset)
        top.addLayout(ctl)
        top.addStretch(1)
        lay.addLayout(top)
        # image
        irow = QHBoxLayout()
        self.image_on = Toggle(self.cfg["image_on"])
        irow.addWidget(_label("IMAGE"))
        irow.addWidget(self.image_on)
        irow.addStretch(1)
        lay.addLayout(irow)
        mid = QHBoxLayout()
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        self.thumbs = []
        for n in range(len(IMAGES)):
            t = Thumb(n)
            t.clicked.connect(self._pick)
            self.thumbs.append(t)
            grid.addWidget(t, n // 2, n % 2)
        mid.addLayout(grid)
        pos = QVBoxLayout()
        pos.addWidget(_label("POSITION DE L'IMAGE"))
        self.pos = QButtonGroup(self)
        hi, lo = QRadioButton("Haut"), QRadioButton("Bas")
        (lo if self.cfg["bottom"] else hi).setChecked(True)
        self.pos.addButton(hi, 0)
        self.pos.addButton(lo, 1)
        pos.addWidget(hi)
        pos.addWidget(lo)
        pos.addStretch(1)
        mid.addLayout(pos)
        lay.addLayout(mid)
        # texte
        lay.addWidget(_label("TEXTE"))
        bottom = QHBoxLayout()
        tcol = QVBoxLayout()
        self.text = QPlainTextEdit(self.cfg["text"].replace("\n", " "))
        self.text.setFixedHeight(100)
        tcol.addWidget(self.text)
        self.count = _label("")
        tcol.addWidget(self.count)
        bottom.addLayout(tcol, 3)
        g = QGridLayout()
        g.setHorizontalSpacing(16)
        self.font = QFontComboBox()
        if self.cfg["font"]:
            self.font.setCurrentFont(QFont(self.cfg["font"]))
        self.size = QComboBox()
        for s in SIZES:
            self.size.addItem("%dpx" % s, s)
        i = self.size.findData(self.cfg["size"])
        self.size.setCurrentIndex(i if i >= 0 else SIZES.index(16))
        bigger, smaller = QPushButton("A⌃"), QPushButton("A⌄")
        bigger.setFlat(True)
        smaller.setFlat(True)
        bigger.clicked.connect(lambda: self._step(1))
        smaller.clicked.connect(lambda: self._step(-1))
        g.addWidget(_label("TYPE DE POLICE"), 0, 0)
        g.addWidget(self.font, 1, 0)
        g.addWidget(_label("TAILLE DE LA POLICE"), 0, 1, 1, 3)
        g.addWidget(self.size, 1, 1)
        g.addWidget(bigger, 1, 2)
        g.addWidget(smaller, 1, 3)
        self.style = {}
        srow = QHBoxLayout()
        for key, label in (("bold", "B"), ("italic", "I"), ("underline", "U")):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(self.cfg[key])
            b.setFixedSize(46, 28)
            f = b.font()
            f.setBold(key == "bold")
            f.setItalic(key == "italic")
            f.setUnderline(key == "underline")
            b.setFont(f)
            self.style[key] = b
            srow.addWidget(b)
        g.addWidget(_label("STYLE"), 2, 0)
        g.addLayout(srow, 3, 0)
        self.dirs = QButtonGroup(self)
        drow = QHBoxLayout()
        for i in range(4):
            b = ArrowButton(i)
            b.setChecked(i == self.cfg["scroll"])
            self.dirs.addButton(b, i)
            drow.addWidget(b)
        g.addWidget(_label("SENS DE DÉFILEMENT"), 2, 1, 1, 3)
        g.addLayout(drow, 3, 1, 1, 3)
        bottom.addLayout(g, 4)
        lay.addLayout(bottom)
        tip = _label("Astuce : utilisez une taille de police plus petite ou modifiez le type de police pour afficher plus de texte.")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("ANNULER")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("APPLIQUER")
        ok.setDefault(True)
        ok.setStyleSheet("background:%s; color:#000; font-weight:600; padding:6px 16px;" % GREEN)
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.size.currentIndexChanged.connect(self._changed)
        self.font.currentFontChanged.connect(self._changed)
        self.text.textChanged.connect(self._changed)
        self.image_on.toggled.connect(self._changed)
        self.pos.buttonClicked.connect(self._changed)
        self.dirs.buttonClicked.connect(self._changed)
        for b in self.style.values():
            b.toggled.connect(self._changed)
        self.sel = min(self.cfg["image"], len(IMAGES) - 1)
        self.resize(850, 740)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(60)
        self._pick(self.sel)

    def _toggle_play(self):
        self.preview.playing = not self.preview.playing
        self.play.setText("⏸" if self.preview.playing else "▶")

    def _step(self, d):
        i = max(0, min(self.size.count() - 1, self.size.currentIndex() + d))
        self.size.setCurrentIndex(i)

    def _tick(self):
        if self.preview.playing:
            self.preview.t += 1
            self.preview.update()

    def _pick(self, n):
        self.sel = n
        for t in self.thumbs:
            t.on = (t.n == n)
            t.update()
        self._changed()

    def _changed(self, *_):
        self.count.setText("%d caractère(s)" % len(self.text.toPlainText()))
        self.preview.t = 0
        self.preview.update()

    def _reset(self):
        d = kb.DEFAULT
        self.text.setPlainText(d["text"])
        self.size.setCurrentIndex(self.size.findData(d["size"]))
        for k, b in self.style.items():
            b.setChecked(d[k])
        self.dirs.button(d["scroll"]).setChecked(True)
        self.pos.button(0).setChecked(True)
        self.image_on.setChecked(d["image_on"])
        self._pick(d["image"])

    def config(self):
        return {"text": self.text.toPlainText().replace("\n", " "), "font": self.font.currentFont().family(),
                "size": self.size.currentData() or 16, "bold": self.style["bold"].isChecked(),
                "italic": self.style["italic"].isChecked(), "underline": self.style["underline"].isChecked(),
                "scroll": max(0, self.dirs.checkedId()), "image_on": self.image_on.isChecked(), "image": self.sel,
                "bottom": self.pos.checkedId() == 1}
