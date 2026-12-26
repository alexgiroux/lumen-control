"""Grille de vignettes de l'écran d'accueil du Kraken V4 Pro (disposition façon Synapse).
Les aperçus sont dessinés ici (pas d'images de Razer) ; un clic choisit le mode ; pour Image et Animation,
un menu propose les modèles."""
from pathlib import Path

import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import (QDialog, QFileDialog, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QMessageBox,
                             QPushButton, QVBoxLayout, QWidget)

import rc_kraken_art as art
import rc_kraken_emoji as kemo
import rc_kraken_previews as kp
from rc_i18n import tr

import rc_kraken_home as kh
from rc_style import GREEN
import rc_common as rc

W, H = 240, 78
LAYOUT = (("Animation", kh.ANIMATION), ("Image", kh.IMAGE),
          ("Émoticône", kh.EMOJI), ("Bannière", kh.BANNER),
          ("Compteur audio", kh.AUDIO), ("Informations sur le système", kh.SYSINFO),
          ("Statut du casque", kh.STATUS))


def preset_pixmap(kind, index, w, h):
    """Aperçu importé (apercus/<kind>-N.png) mis à l'échelle, ou None."""
    f = PREVIEW_DIR / ("%s-%d.png" % (kind, index + 1))
    if f.is_file():
        pm = QPixmap(str(f))
        if not pm.isNull():
            return pm.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return None


class Preview(QWidget):
    clicked = pyqtSignal()
    edit = pyqtSignal()

    def __init__(self, mode, enabled=True):
        super().__init__()
        self.mode, self.selected, self.hover = mode, False, False
        self.preset = 0
        self.emoji = -1
        self.editable, self.mx = False, 0
        self.setFixedSize(W, H)
        self.setEnabled(enabled)
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.setMouseTracking(True)

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def mouseMoveEvent(self, e):
        self.mx = e.position().x()
        if self.editable:
            self.update()

    def mouseReleaseEvent(self, e):
        if self.isEnabled() and e.button() == Qt.MouseButton.LeftButton:
            if self.editable and e.position().x() < W / 2:
                self.edit.emit()
            else:
                self.clicked.emit()

    def _overlay(self, p):
        """Au survol : « MODIFIER » (crayon) à gauche, « APPLIQUER » (coche) à droite, comme dans Synapse."""
        p.fillRect(self.rect(), QColor(0, 0, 0, 200))
        left_hot = self.mx < W / 2
        f = QFont(self.font())
        f.setBold(True)
        f.setPixelSize(12)
        p.setFont(f)
        for k, (label, hot) in enumerate((("MODIFIER", left_hot), ("APPLIQUER", not left_hot))):
            cx = W / 4 + k * W / 2
            color = QColor("#ffffff") if (k == 0) else QColor(GREEN)
            if hot:
                color = color.lighter(130)
            p.setPen(QPen(color, 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            if k == 0:                                   # crayon
                p.drawLine(QPointF(cx - 9, 40), QPointF(cx + 7, 24))
                p.setBrush(color)
                p.drawPolygon(QPolygonF([QPointF(cx - 12, 44), QPointF(cx - 12, 38), QPointF(cx - 7, 43)]))
            else:                                        # coche
                p.drawPolyline(QPolygonF([QPointF(cx - 10, 33), QPointF(cx - 3, 41), QPointF(cx + 11, 23)]))
            p.setPen(color)
            p.drawText(QRectF(cx - 55, 50, 110, 22), Qt.AlignmentFlag.AlignCenter, label)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        white = QColor("#f2f2f2")
        f = QFont(self.font())
        f.setBold(True)
        m = self.mode
        if m in (kh.ANIMATION, kh.IMAGE):
            kind = "animation" if m == kh.ANIMATION else "image"
            pm = preset_pixmap(kind, self.preset, W, H)
            if pm is not None:
                p.drawPixmap(0, 0, pm)
            else:
                p.save()
                p.setClipRect(QRectF(0, 0, W, H))
                if m == kh.ANIMATION:
                    art.draw_animation(p, self.preset, W, H)
                else:
                    art.draw_image(p, self.preset, W, H)
                p.restore()
        elif m == kh.EMOJI:
            if self.emoji >= 0:
                pm = (kemo.frame_pixmap(self.emoji, time.monotonic()) or kemo.pixmap(self.emoji)).scaled(66, 66, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.FastTransformation)
                p.drawPixmap(int((W - pm.width()) / 2), int((H - pm.height()) / 2), pm)
            else:
                p.setPen(QPen(white, 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(W / 2, 30), 17, 17)
                p.drawPoint(QPointF(W / 2 - 6, 26))
                p.drawPoint(QPointF(W / 2 + 6, 26))
                p.drawArc(QRectF(W / 2 - 9, 26, 18, 12), 200 * 16, 140 * 16)
                p.setFont(f)
                p.drawText(QRectF(0, 52, W, 30), Qt.AlignmentFlag.AlignCenter, tr("choisir…"))
        elif m == kh.BANNER:
            p.fillRect(QRectF(0, 0, W, 26), white)
            p.setPen(QColor("#000000"))
            f.setPointSizeF(12)
            p.setFont(f)
            p.drawText(QRectF(10, 0, W, 26), Qt.AlignmentFlag.AlignVCenter, "B A N N I È R E")
            p.setPen(white)
            p.drawText(QRectF(10, 36, W, 40), Qt.AlignmentFlag.AlignVCenter, "Ton texte…")
        elif m == kh.AUDIO:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(white)
            hs = (3, 3, 3, 3, 3, 3, 5, 12, 20, 30, 38, 44, 36, 26, 14, 8, 5, 3, 3, 3, 3, 3, 3, 3)
            for i, h in enumerate(hs):
                p.drawRect(QRectF(12 + i * 10.2, 76 - h, 6, h))
        elif m == kh.SYSINFO:
            p.setPen(white)
            f.setPointSizeF(17)
            p.setFont(f)
            p.drawText(QRectF(0, 12, W / 2, 30), Qt.AlignmentFlag.AlignCenter, "35%")
            p.drawText(QRectF(W / 2, 12, W / 2, 30), Qt.AlignmentFlag.AlignCenter, "45°C")
            f.setPointSizeF(10)
            p.setFont(f)
            p.drawText(QRectF(0, 44, W / 2, 24), Qt.AlignmentFlag.AlignCenter, "CPU")
            p.drawText(QRectF(W / 2, 44, W / 2, 24), Qt.AlignmentFlag.AlignCenter, "CPU TEMP")
        elif m == kh.STATUS:
            p.setPen(QPen(white, 3))
            p.setBrush(white)
            p.drawRect(QRectF(26, 25, 8, 12))
            p.drawLine(QPointF(40, 22), QPointF(40, 40))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(W / 2 - 14, 26, 28, 10), 5, 5)
            p.drawRect(QRectF(W - 40, 20, 14, 22))
            f.setPointSizeF(11)
            p.setFont(f)
            p.setPen(white)
            for x, t in ((30, "26%"), (W / 2, "PC"), (W - 33, "81%")):
                p.drawText(QRectF(x - 30, 54, 60, 22), Qt.AlignmentFlag.AlignCenter, t)
        if not self.isEnabled():
            p.fillRect(self.rect(), QColor(0, 0, 0, 150))
        if self.editable and self.hover:
            self._overlay(p)
        p.setBrush(Qt.BrushStyle.NoBrush)
        on = self.selected
        p.setPen(QPen(QColor(GREEN) if on else (QColor("#5c5c5c") if self.hover else QColor("#2e2e2e")), 3 if on else 1))
        p.drawRect(QRectF(1, 1, W - 2, H - 2))


PREVIEW_DIR = rc.DATA_DIR / "apercus"
TW, TH = 210, 52


class PresetButton(QWidget):
    """Vignette d'un modèle d'image ou d'animation. Si ~/.local/share/lumen-control/apercus/image-N.png
    (ou animation-N.png) existe, il est affiché ; sinon un motif dessiné par l'application."""
    clicked = pyqtSignal()

    def __init__(self, kind, index, selected):
        super().__init__()
        self.kind, self.index, self.selected, self.hover = kind, index, selected, False
        self.setFixedSize(TW, TH)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pix = preset_pixmap(kind, index, TW, TH)

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        if self.pix is not None:
            p.drawPixmap(0, 0, self.pix)
        else:
            self._pattern(p)
        p.setPen(QColor("#ffffff"))
        f = QFont(self.font())
        f.setBold(True)
        p.setFont(f)
        p.fillRect(QRectF(0, TH - 16, 34, 16), QColor(0, 0, 0, 190))
        p.drawText(QRectF(0, TH - 16, 34, 16), Qt.AlignmentFlag.AlignCenter, str(self.index + 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        on = self.selected
        p.setPen(QPen(QColor(GREEN) if on else (QColor("#7a7a7a") if self.hover else QColor("#2e2e2e")), 3 if on else 1))
        p.drawRect(QRectF(1, 1, TW - 2, TH - 2))

    def _pattern(self, p):
        """Aperçu dessiné par l'application (inspiré, pas copié, des modèles de Synapse)."""
        p.save()
        p.setClipRect(QRectF(0, 0, TW, TH))
        if self.kind == "animation":
            art.draw_animation(p, self.index, TW, TH)
        else:
            art.draw_image(p, self.index, TW, TH)
        p.restore()


class PresetDialog(QDialog):
    """Fenêtre « Personnaliser l'image / l'animation » : grille de vignettes, un clic choisit."""

    def __init__(self, kind, count, current, parent=None):
        super().__init__(parent)
        self.kind, self.count, self.current = kind, count, current
        self.setWindowTitle("Choisir une image" if kind == "image" else "Choisir une animation")
        self.result_index = None
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Choisis un modèle d'origine du casque."))
        self.grid = QGridLayout()
        self.grid.setSpacing(10)
        v.addLayout(self.grid)
        self._fill()
        self.info = QLabel("")
        self.info.setWordWrap(True)
        v.addWidget(self.info)
        row = QHBoxLayout()
        imp = QPushButton("Importer les aperçus depuis une capture de Synapse…")
        imp.clicked.connect(self._import)
        row.addWidget(imp)
        row.addStretch(1)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        v.addLayout(row)

    def _fill(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        for i in range(self.count):
            b = PresetButton(self.kind, i, i == self.current)
            b.clicked.connect(lambda i=i: self._pick(i))
            self.grid.addWidget(b, i // 3, i % 3)

    def _pick(self, i):
        self.result_index = i
        self.accept()

    def _import(self):
        name = "image" if self.kind == "image" else "animation"
        QMessageBox.information(self, "Importer les aperçus",
                                "Dans Synapse, ouvre la fenêtre « Personnaliser %s » et fais une capture d'écran "
                                "de cette fenêtre (les vignettes doivent être entières). Si la liste défile, "
                                "fais une deuxième capture après avoir défilé.\n\nChoisis ensuite le fichier." %
                                ("l'image" if self.kind == "image" else "l'animation"))
        path, _ = QFileDialog.getOpenFileName(self, "Capture de Synapse", str(Path.home()),
                                              "Images (*.png *.jpg *.jpeg *.bmp)")
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            self.info.setText("Impossible de lire cette image.")
            return
        tiles = kp.detect_in_image(img)
        if not tiles:
            self.info.setText("Aucune vignette reconnue : fais une capture de toute la fenêtre de Synapse, sans zoom.")
            return
        first, ok = QInputDialog.getInt(self, "Numéro de la première vignette",
                                        "%d vignettes reconnues. Quel est le numéro de la première (en haut à gauche) "
                                        "sur cette capture ? (1 si la liste est tout en haut)" % len(tiles),
                                        1, 1, self.count)
        if not ok:
            return
        done = kp.crop_all(img, tiles[:max(0, self.count - first + 1)], name, first, PREVIEW_DIR)
        self.info.setText("%d aperçu(s) enregistré(s) dans %s." % (len(done), PREVIEW_DIR))
        self._fill()


class HomeTiles(QWidget):
    """Émet chosen(mode, index) quand on choisit un mode (index = modèle d'image / d'animation, sinon 0)."""
    chosen = pyqtSignal(int, int)
    edit_requested = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.mode, self.index = None, 0
        self.tiles = {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 6, 0, 0)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(8)
        for i, (name, mode) in enumerate(LAYOUT):
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(4)
            lab = QLabel(name.upper())
            lab.setObjectName("muted")
            pv = Preview(mode)
            pv.clicked.connect(lambda m=mode, w=pv: self._click(m, w))
            if mode != kh.STATUS:      # crayon = modifier, coche = appliquer (comme Synapse)
                pv.editable = True
                pv.edit.connect(lambda m=mode: self._edit(m))
            v.addWidget(lab)
            v.addWidget(pv)
            grid.addWidget(box, i // 4, i % 4)
            self.tiles[mode] = pv
        grid.setColumnStretch(4, 1)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(60)

    def _animate(self):
        t = self.tiles.get(kh.EMOJI)
        if t is not None and t.emoji >= 0 and t.isVisible() and kemo.animated(t.emoji):
            t.update()

    def select(self, mode, index=0):
        self.mode, self.index = mode, index
        if mode in (kh.IMAGE, kh.ANIMATION):
            self.tiles[mode].preset = index
        elif mode == kh.EMOJI:
            self.tiles[mode].emoji = index
        for m, t in self.tiles.items():
            t.selected = (m == mode)
            t.update()

    def _edit(self, mode):
        if mode in (kh.SYSINFO, kh.AUDIO, kh.BANNER):
            self.edit_requested.emit(mode)
        else:
            self._choose(mode)

    def _click(self, mode, widget):
        """Coche : applique tel quel le réglage courant de la vignette."""
        t = self.tiles[mode]
        if mode == kh.EMOJI:
            if t.emoji >= 0:
                self.chosen.emit(mode, t.emoji)
            else:
                self._choose(mode)
        elif mode in (kh.IMAGE, kh.ANIMATION):
            self.chosen.emit(mode, t.preset)
        else:
            self.chosen.emit(mode, 0)

    def _choose(self, mode):
        if mode == kh.EMOJI:
            dlg = kemo.EmojiDialog(self.index if self.mode == mode else -1, self)
            if dlg.exec() and dlg.result_index is not None:
                self.chosen.emit(mode, dlg.result_index)
            return
        n = {kh.IMAGE: kh.N_IMAGES, kh.ANIMATION: kh.N_ANIMATIONS}.get(mode, 0)
        if not n:
            self.chosen.emit(mode, 0)
            return
        kind = "image" if mode == kh.IMAGE else "animation"
        cur = self.index if self.mode == mode else -1
        dlg = PresetDialog(kind, n, cur, self)
        if dlg.exec() and dlg.result_index is not None:
            self.chosen.emit(mode, dlg.result_index)
