"""Chroma Studio : zone de travail où tous les produits Razer sont placés librement, avec une couleur par LED
(comme Synapse 4). Outils : sélection, crayon, pot de peinture, déplacer, gomme ; couleur à droite ;
annuler / rétablir ; zoom ; enregistrement de la disposition et des couleurs ; envoi en direct aux appareils."""
import time

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PyQt6.QtWidgets import (QButtonGroup, QFrame, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                             QMenu, QMessageBox, QPushButton, QScrollArea, QSlider, QSpinBox, QToolButton,
                             QVBoxLayout, QWidget)

import rc_chroma
import rc_chroma_effects as fx
import rc_chroma_model as cm
from rc_i18n import tr
from rc_style import stepper
import rc_common as rc

SWATCHES = [(255, 0, 0), (255, 128, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255), (255, 0, 255),
            (255, 255, 255), (0, 0, 0)]
TOOLS = [("select", "Sélection", "Clic ou rectangle pour choisir des LED (Maj : ajouter). La couleur choisie s'applique à la sélection."),
         ("pencil", "Crayon", "Colore chaque LED sur laquelle on passe."),
         ("fill", "Remplir", "Remplace la zone de LED de même couleur."),
         ("move", "Déplacer", "Glisse un appareil pour le placer où tu veux (le fond se déplace aussi)."),
         ("erase", "Gomme", "Éteint chaque LED sur laquelle on passe.")]


def glyph_icon(ch, on=True, size=40):
    """Pastille ronde avec un symbole (icône d'effet)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("#9a9a9a" if on else "#555555"), 1.6))
    p.drawEllipse(2, 2, size - 4, size - 4)
    f = QFont()
    f.setPixelSize(int(size * 0.48))
    p.setFont(f)
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter.value, ch)
    p.end()
    return QIcon(pm)


def shown_name(dev, controllable=True):
    """Nom affiché d'un appareil, traduit (« Razer Nommo Chroma — gauche » : le nom enregistré reste en français)."""
    base, sep, side = dev.name.partition(" — ")
    return base + sep + (tr(side) if side else "") + ("" if controllable else "  " + tr("(verrouillé)"))


class LayerRow(QWidget):
    """Une couche d'effet : nom (vert si sélectionnée), menu « ••• » (renommer, modifier, dupliquer, supprimer) et œil
    (arrête / relance l'effet), comme dans Synapse."""

    def __init__(self, index, layer, name, glyph, selected, handlers):
        super().__init__()
        self.index, self.hidden, self.selected = index, bool(layer.get("hidden")), selected
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 0, 4, 0)
        row.setSpacing(2)
        self.name_b = QPushButton(name)
        self.name_b.setIcon(glyph_icon(glyph, not self.hidden, 26))
        self.name_b.setIconSize(QSize(22, 22))
        col = "#44d62c" if selected else ("#6a6a6a" if self.hidden else "#e0e0e0")
        self.name_b.setStyleSheet("QPushButton{text-align:left;border:none;padding:7px 4px;font-size:13px;color:%s;}" % col)
        self.name_b.clicked.connect(lambda _c=False: handlers["select"](index))
        row.addWidget(self.name_b, 1)
        self.more = QToolButton()
        self.more.setText("•••")
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more.setStyleSheet("QToolButton{border:none;color:%s;font-size:12px;} QToolButton::menu-indicator{image:none;}"
                                % ("#44d62c" if selected else "#9a9a9a"))
        menu = QMenu(self.more)
        for label, key in (("Renommer\tCtrl+E", "rename"), ("Modifier l'effet", "edit"), ("Dupliquer\tCtrl+D", "dup"), (None, None),
                           ("Supprimer", "delete")):
            if label is None:
                menu.addSeparator()
            else:
                menu.addAction(label).triggered.connect(
                    lambda _c=False, k=key: QTimer.singleShot(0, lambda: handlers[k](index)))   # après la fermeture du menu
        self.more.setMenu(menu)
        self.eye = QToolButton()
        self.eye.setText("⦸" if self.hidden else "◉")
        self.eye.setToolTip("Réactiver l'effet" if self.hidden else "Arrêter l'effet")
        self.eye.setStyleSheet("QToolButton{border:none;font-size:15px;color:%s;}" % ("#44d62c" if self.hidden else "#cfcfcf"))
        self.eye.clicked.connect(lambda _c=False: handlers["toggle"](index))
        row.addWidget(self.more)
        row.addWidget(self.eye)
        self.setMinimumHeight(36)
        self._show(selected or self.hidden)
        self.set_selected(selected)

    def set_name(self, name):
        self.name_b.setText(name)

    def set_selected(self, selected):
        """Met la surbrillance à jour sans reconstruire la ligne (le clic ne détruit plus le bouton qui l'a émis)."""
        self.selected = bool(selected)
        col = "#44d62c" if selected else ("#6a6a6a" if self.hidden else "#e0e0e0")
        self.name_b.setStyleSheet("QPushButton{text-align:left;border:none;padding:7px 4px;font-size:13px;color:%s;}" % col)
        self.more.setStyleSheet("QToolButton{border:none;color:%s;font-size:12px;} QToolButton::menu-indicator{image:none;}"
                                % ("#44d62c" if selected else "#9a9a9a"))
        self.setStyleSheet("LayerRow{background:#262626;}" if selected else "LayerRow{background:transparent;}")
        self._show(self.selected or self.hidden)

    def _show(self, on):
        self.more.setVisible(bool(on))
        self.eye.setVisible(bool(on) or self.hidden)

    def enterEvent(self, _e):
        self._show(True)

    def leaveEvent(self, _e):
        self._show(self.selected or self.hidden)


class ColorArea(QWidget):
    """Teinte (horizontal) et saturation (vertical)."""

    picked = pyqtSignal(int, int, int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(220, 120)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.value = 1.0
        self._img, self._key = None, None

    def set_value(self, v):
        self.value = max(0.0, min(1.0, v))
        self._img = None
        self.update()

    def _build(self):
        w, h = max(2, self.width()), max(2, self.height())
        img = QImage(w, h, QImage.Format.Format_RGB32)
        step = 2                                         # une teinte par 2 pixels suffit
        for x in range(0, w, step):
            for y in range(0, h, step):
                col = QColor.fromHsvF(min(0.999, x / (w - 1)), 1 - y / (h - 1), self.value)
                for dx in range(step):
                    for dy in range(step):
                        if x + dx < w and y + dy < h:
                            img.setPixelColor(x + dx, y + dy, col)
        self._img, self._key = img, (w, h)

    def paintEvent(self, _e):
        if self._img is None or self._key != (self.width(), self.height()):
            self._build()
        p = QPainter(self)
        p.drawImage(0, 0, self._img)

    def _pick(self, e):
        w, h = max(2, self.width()), max(2, self.height())
        x = max(0, min(w - 1, e.position().x()))
        y = max(0, min(h - 1, e.position().y()))
        c = QColor.fromHsvF(min(0.999, x / (w - 1)), 1 - y / (h - 1), self.value)
        self.picked.emit(c.red(), c.green(), c.blue())

    def mousePressEvent(self, e):
        self._pick(e)

    def mouseMoveEvent(self, e):
        self._pick(e)


class Canvas(QWidget):
    """Zone de travail : dessin des appareils, déplacement, peinture LED par LED, zoom."""

    changed = pyqtSignal()
    info = pyqtSignal(str)

    def __init__(self, studio, get_color):
        super().__init__()
        self.s, self.get_color, self.tool = studio, get_color, "select"
        self.off = [20.0, 20.0]
        self.drag, self.band = None, None
        self._dirty = False
        self._user_view = False
        self.setMinimumHeight(480)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    # ---- vue
    def fit(self):
        x0, y0, x1, y1 = self.s.bounds()
        bw, bh = max(1.0, x1 - x0), max(1.0, y1 - y0)
        w, h = max(100, self.width()), max(100, self.height())
        self.s.zoom = max(0.2, min(1.6, (w - 60) / bw, (h - 80) / bh))
        self.off = [(w - bw * self.s.zoom) / 2 - x0 * self.s.zoom, (h - bh * self.s.zoom) / 2 - y0 * self.s.zoom + 10]
        self._user_view = False
        self.update()

    def set_zoom(self, z, cx=None, cy=None):
        old = self.s.zoom
        z = max(0.2, min(3.0, z))
        cx = self.width() / 2 if cx is None else cx
        cy = self.height() / 2 if cy is None else cy
        self.off[0] = cx - (cx - self.off[0]) * z / old
        self.off[1] = cy - (cy - self.off[1]) * z / old
        self.s.zoom = z
        self._user_view = True
        self.update()

    def resizeEvent(self, _e):
        if not self._user_view:
            self.fit()

    def to_scene(self, pos):
        return ((pos.x() - self.off[0]) / self.s.zoom, (pos.y() - self.off[1]) / self.s.zoom)

    # ---- dessin
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#303030"))
        z = self.s.zoom
        self._now, self._b = time.monotonic(), self.s.scene_bounds()
        p.translate(self.off[0], self.off[1])
        p.scale(z, z)
        for d in self.s.devices:
            self._draw_device(p, d)
        if self.band:
            (x0, y0), (x1, y1) = self.band
            p.setPen(QPen(QColor("#44d62c"), 1 / z))
            p.setBrush(QColor(68, 214, 44, 40))
            p.drawRect(QRectF(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)))

    def _col(self, d, r, c):
        """Couleur affichée de la LED (effets compris), ou None si elle est éteinte."""
        v = self.s.live(d, r, c, getattr(self, "_now", None), getattr(self, "_b", None))
        return v if v and any(v) else None

    def _draw_speaker(self, p, d):
        """Enceinte Nommo : panneau sombre, couronne de segments lumineux, lettre G / D."""
        u, ox, oy = d.unit, d.x + 14, d.y + 14
        n = d.cols
        cx, cy, rad = ox + 2.5 * u, oy + 2.9 * u, 2.3 * u
        p.setPen(QPen(QColor("#2e2e2e"), 1))
        p.setBrush(QColor("#111111"))
        p.drawRoundedRect(QRectF(ox + 0.65 * u, oy + 0.1 * u, 3.7 * u, 5.6 * u), 4, 4)
        p.setBrush(QColor("#0c0c0c"))
        p.drawRoundedRect(QRectF(ox + 1.75 * u, oy - 0.1 * u, 0.5 * u, 0.25 * u), 2, 2)          # petit repère du haut
        span = 360.0 / n
        ring = QRectF(cx - rad, cy - rad, 2 * rad, 2 * rad)
        for i in range(n):
            col = self._col(d, 0, i)
            sel = (d.key, 0, i) in self.s.selection
            pen_col = QColor("#ffffff") if sel else (QColor(*col) if col else QColor("#3b3b3b"))
            p.setPen(QPen(pen_col, 6 if sel else 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            start = 90 - (cm.speaker_segment(i, n) + 1) * span + 1.2   # Qt : 0° à 3 h, sens anti-horaire
            p.drawArc(ring, int(start * 16), int((span - 2.4) * 16))
        f = QFont()
        f.setPixelSize(max(11, int(u * 0.45)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#6a6a6a"))
        p.drawText(QRectF(cx - u, cy + 1.45 * u, 2 * u, 0.7 * u), Qt.AlignmentFlag.AlignCenter.value, tr(d.label))

    def _draw_stand(self, p, d):
        """Base Station Chroma : socle sombre avec le câble, entouré des LED en U."""
        u, ox, oy = d.unit, d.x + 14, d.y + 14
        w, h = d._ext[0] * u, d._ext[1] * u
        p.setPen(QPen(QColor("#2e2e2e"), 1))
        p.setBrush(QColor("#111111"))
        p.drawRoundedRect(QRectF(ox + 0.35 * w, oy + 0.0 * h, 0.3 * w, 0.14 * h), 3, 3)            # câble
        p.drawRoundedRect(QRectF(ox + 0.12 * w, oy + 0.02 * h, 0.76 * w, 0.82 * h), 10, 10)        # socle
        p.drawPolygon([QPointF(ox + 0.05 * w, oy), QPointF(ox + 0.2 * w, oy), QPointF(ox + 0.2 * w, oy + 0.35 * h)])
        p.drawPolygon([QPointF(ox + 0.95 * w, oy), QPointF(ox + 0.8 * w, oy), QPointF(ox + 0.8 * w, oy + 0.35 * h)])
        p.setBrush(QColor("#1a1a1a"))
        p.setPen(QPen(QColor("#262626"), 1))
        p.drawRoundedRect(QRectF(ox + 0.22 * w, oy + 0.3 * h, 0.56 * w, 0.46 * h), 14, 14)          # creux central

    def _draw_device(self, p, d):
        ok = d.controllable
        if d.shapes and d.kind in ("speaker", "stand"):
            (self._draw_speaker if d.kind == "speaker" else self._draw_stand)(p, d)
            f = QFont()
            f.setPixelSize(13)
            p.setFont(f)
            p.setPen(QColor("#b5b5b5"))
            if d.kind == "speaker":
                mid = d.x + 14 + 2.5 * d.unit
            else:
                mid = d.x + 14 + d._ext[0] * d.unit / 2
            p.drawText(QRectF(mid - 150, d.y - 24, 300, 18), Qt.AlignmentFlag.AlignCenter.value, shown_name(d))
            if d.kind == "speaker":
                return
            for r, c in sorted(d.shapes):
                x, y, w, h = d.led_rect(r, c)
                col = self._col(d, r, c)
                sel = (d.key, r, c) in self.s.selection
                p.setPen(QPen(QColor("#ffffff") if sel else QColor("#3c8f3c" if col else "#4a4a4a"), 2.4 if sel else 1.2))
                p.setBrush(QColor(*col) if col else QColor("#242424"))
                p.drawRoundedRect(QRectF(x + 1, y + 1, w - 2, h - 2), 4, 4)
            return
        p.setPen(QPen(QColor("#4a4a4a" if ok else "#3a3a3a"), 1.5))
        p.setBrush(QColor("#161616" if ok else "#202020"))
        rad = min(d.width, d.height) * 0.42 if (d.kind == "mouse" and d.shapes) else 12
        p.drawRoundedRect(QRectF(d.x, d.y, d.width, d.height), rad, rad)
        if d.kind == "mouse" and d.shapes:                # boutons : séparation gauche/droite et ligne du haut
            p.setPen(QPen(QColor("#3a3a3a"), 1.2))
            cx = d.x + d.width / 2
            top = d.y + 6
            p.drawLine(QPointF(cx, top), QPointF(cx, d.y + d.height * 0.16))
            p.drawLine(QPointF(d.x + d.width * 0.12, d.y + d.height * 0.3), QPointF(d.x + d.width * 0.88, d.y + d.height * 0.3))
        if d.kind == "headset" and d.shapes:
            self._draw_headset(p, d)
        f = QFont()
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QColor("#b5b5b5" if ok else "#7a7a7a"))
        mid = d.x + d.width / 2 if d.kind != "keyboard" else d.x + 2
        if d.kind == "keyboard":
            p.drawText(QPointF(mid, d.y - 7), shown_name(d, ok))
        else:
            p.drawText(QRectF(mid - 150, d.y - 24, 300, 18), Qt.AlignmentFlag.AlignCenter.value, shown_name(d, ok))
        cells = sorted(d.shapes) if d.shapes else [(r, c) for r in range(d.rows) for c in range(d.cols) if d.valid(r, c)]
        f.setPixelSize(max(9, int(d.unit * 0.3)) if d.shapes else 10)
        p.setFont(f)
        for r, c in cells:
            x, y, w, h = d.led_rect(r, c)
            col = self._col(d, r, c)
            sel = (d.key, r, c) in self.s.selection
            if sel:
                p.setPen(QPen(QColor("#ffffff"), 2.4))
            else:
                p.setPen(QPen(QColor("#3c8f3c" if (ok and col) else "#4a4a4a"), 1.2))
            p.setBrush(QColor(*col) if col else QColor("#242424"))
            rect = QRectF(x + 2, y + 2, w - 4, h - 4)
            rr = min(w, h) / 2 if d.kind == "headset" else 5
            p.drawRoundedRect(rect, rr, rr)
            if d.shapes:
                label = d.shapes[(r, c)][0]
                lit = col and (col[0] * 0.3 + col[1] * 0.6 + col[2] * 0.1) > 140
                p.setPen(QColor("#000000" if lit else "#c8c8c8"))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter.value, label)
        if d.note and (not ok or d.rows * d.cols == 1):
            f.setPixelSize(11)
            p.setFont(f)
            p.setPen(QColor("#8a8a8a"))
            p.drawText(QRectF(d.x, d.y + d.height + 4, max(d.width, 240), 32),
                       Qt.AlignmentFlag.AlignLeft.value | Qt.TextFlag.TextWordWrap.value, d.note)

    def _draw_headset(self, p, d):
        """Arceau et deux écouteurs (les LED de chaque couronne et le logo sont dessinés par-dessus, cliquables)."""
        u = d.unit
        ox, oy = d.x + 14, d.y + 14
        p.setBrush(QColor("#1d1d1d"))
        p.setPen(QPen(QColor("#4a4a4a"), 1.5))
        band = QRectF(ox + 0.55 * u, oy + 0.1 * u, 5.6 * u, 4.6 * u)           # arceau
        p.drawArc(band, 0, 180 * 16)
        for cx in (1.55, 5.15):                                                # écouteurs
            c = QPointF(ox + cx * u, oy + 3.2 * u)
            p.setBrush(QColor("#161616"))
            p.setPen(QPen(QColor("#4a4a4a"), 1.5))
            p.drawEllipse(c, 1.45 * u, 1.55 * u)

    # ---- souris
    def _led_under(self, sx, sy):
        d = self.s.hit(sx, sy)
        if d is None or not d.controllable:
            return d, None
        return d, d.led_at(sx, sy)

    def mousePressEvent(self, e):
        self.setFocus()
        sx, sy = self.to_scene(e.position())
        shift = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if e.button() == Qt.MouseButton.MiddleButton:
            self.drag = ("pan", e.position().x(), e.position().y())
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        d, led = self._led_under(sx, sy)
        t = self.tool
        if t == "move":
            if d is not None:
                self.s.checkpoint()
                self._dirty = False
                self.drag = ("dev", d, sx - d.x, sy - d.y)        # point de saisie dans l'appareil
            else:
                self.drag = ("pan", e.position().x(), e.position().y())
        elif t == "select":
            if led is not None:
                keys = set(self.s.led_keys(d, *led))
                if shift:
                    self.s.selection ^= keys
                else:
                    self.s.selection = keys
                self.drag = ("sel",)
            else:
                if not shift:
                    self.s.selection = set()
                self.band = ((sx, sy), (sx, sy))
                self.drag = ("band", shift)
        elif t in ("pencil", "erase"):
            self.s.checkpoint()
            self._dirty = False
            self.drag = ("paint",)
            self._paint_at(sx, sy)
        elif t == "fill":
            if led is not None:
                self.s.checkpoint()
                n = self.s.fill_region(d, led[0], led[1], self.get_color())
                if n:
                    self.changed.emit()
                else:
                    self.s.undo_stack.pop()
        self.update()

    def _paint_at(self, sx, sy):
        d, led = self._led_under(sx, sy)
        if led is None:
            return
        rgb = None if self.tool == "erase" else self.get_color()
        if self.s.paint(d, led[0], led[1], rgb):
            self._dirty = True
            self.changed.emit()

    def mouseMoveEvent(self, e):
        sx, sy = self.to_scene(e.position())
        if self.drag is None:
            d = self.s.hit(sx, sy)
            self.setCursor(Qt.CursorShape.OpenHandCursor if (self.tool == "move" and d) else Qt.CursorShape.ArrowCursor)
            return
        k = self.drag[0]
        if k == "pan":
            self.off[0] += e.position().x() - self.drag[1]
            self.off[1] += e.position().y() - self.drag[2]
            self.drag = ("pan", e.position().x(), e.position().y())
            self._user_view = True
        elif k == "dev":
            _k, d, gx, gy = self.drag
            if self.s.move_to(d, sx - gx, sy - gy):
                self._dirty = True
        elif k == "band":
            self.band = (self.band[0], (sx, sy))
        elif k == "paint":
            self._paint_at(sx, sy)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is None:
            return
        k = self.drag[0]
        if k == "band" and self.band:
            (x0, y0), (x1, y1) = self.band
            self.s.select_rect(x0, y0, x1, y1, add=self.drag[1])
            self.band = None
            self.info.emit(f"{len(self.s.selection)} LED sélectionnée(s)")
        elif k in ("paint", "dev"):
            if not self._dirty and self.s.undo_stack:
                self.s.undo_stack.pop()                  # rien n'a changé : pas d'étape d'annulation
            else:
                self.changed.emit()
        self.drag = None
        self.update()

    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120
        if steps:
            self.set_zoom(self.s.zoom * (1.1 ** steps), e.position().x(), e.position().y())

    def keyPressEvent(self, e):
        key = e.key()
        ctrl = bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.s.selection:
            self.s.checkpoint()
            self.s.paint_selection(None)
            self.changed.emit()
        elif ctrl and key == Qt.Key.Key_Z:
            if self.s.undo():
                self.changed.emit()
        elif ctrl and key == Qt.Key.Key_Y:
            if self.s.redo():
                self.changed.emit()
        self.update()


class StudioWidget(QWidget):
    """Page Studio complète : liste des appareils, outils, zone de travail, couleur, barre du bas."""

    def __init__(self, status=None):
        super().__init__()
        self.studio = cm.Studio()
        self.color = (68, 214, 44)
        self.say = status or (lambda _t: None)
        self.player = rc_chroma.StudioPlayer(self.studio, lambda: self.bright.value() / 100)
        self.monitor = rc_chroma.LevelMonitor()
        self._loaded = False
        self._saver = QTimer(self)
        self._saver.setSingleShot(True)
        self._saver.timeout.connect(self.save)
        self._watch = QTimer(self)
        self._watch.timeout.connect(self._watch_player)
        self._watch.start(700)
        self.setMinimumHeight(480)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 0, 16, 0)
        outer.setSpacing(8)
        # -- haut : profil
        top = QHBoxLayout()
        self.profile_cb = QComboBox()
        self.profile_cb.setMinimumWidth(190)
        self.profile_cb.activated.connect(self._profile_chosen)
        top.addWidget(self.profile_cb)
        more = QToolButton()
        more.setText("•••")
        more.setToolTip("Profils et disposition")
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(more)
        for item in (("Nouveau profil", lambda: self.profile_new(False)),
                          ("Dupliquer le profil", lambda: self.profile_new(True)),
                          ("Renommer le profil…", self.profile_rename),
                          ("Supprimer le profil", self.profile_delete), None,
                          ("Disposer les appareils automatiquement", self.auto_layout),
                          ("Tout remplir de la couleur choisie", self.fill_all),
                          ("Tout éteindre", self.all_off)):
            if item is None:
                menu.addSeparator()
            else:
                menu.addAction(item[0]).triggered.connect(lambda _c=False, f=item[1]: f())
        more.setMenu(menu)
        top.addWidget(more)
        top.addStretch(1)
        outer.addLayout(top)
        root = QHBoxLayout()
        root.setSpacing(12)
        outer.addLayout(root, 1)
        # -- colonne gauche : couches d'effet + ajouter un effet
        left = QVBoxLayout()
        lt = QLabel("COUCHES D'EFFET")
        lt.setObjectName("cardTitle")
        left.addWidget(lt)
        self.layer_box = QVBoxLayout()
        self.layer_box.setSpacing(2)
        self.layer_box.setContentsMargins(0, 0, 0, 0)
        self.layer_box.setAlignment(Qt.AlignmentFlag.AlignTop)
        lw = QWidget()
        lw.setLayout(self.layer_box)
        self.layer_scroll = QScrollArea()
        self.layer_scroll.setWidgetResizable(True)
        self.layer_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.layer_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.layer_scroll.setMinimumHeight(150)
        self.layer_scroll.setWidget(lw)
        left.addWidget(self.layer_scroll, 1)
        at = QLabel("AJOUTER UN EFFET")
        at.setObjectName("cardTitle")
        left.addWidget(at)
        grid = QGridLayout()
        grid.setSpacing(2)
        for i, (key, label, glyph, ok) in enumerate(fx.EFFECTS):
            t = QToolButton()
            t.setText(label)
            t.setIcon(glyph_icon(glyph, ok))
            t.setIconSize(QSize(38, 38))
            t.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            t.setFixedSize(76, 84)
            t.setAutoRaise(True)
            t.setStyleSheet("QToolButton{color:%s;font-size:10px;border:none;} QToolButton:hover{color:#ffffff;}"
                            % ("#9a9a9a" if ok else "#5a5a5a"))
            t.setEnabled(ok)
            if not ok:
                t.setToolTip("Pas encore disponible")
            t.clicked.connect(lambda _c=False, k=key: self.add_effect(k))
            grid.addWidget(t, i // 3, i % 3)
        gw = QWidget()
        gw.setLayout(grid)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QScrollArea.Shape.NoFrame)
        sc.setWidget(gw)
        sc.setMinimumHeight(180)
        left.addWidget(sc, 3)
        lw = QFrame()
        lw.setObjectName("card")                         # mêmes cartes sombres que les autres pages
        left.setContentsMargins(12, 12, 12, 12)
        lw.setLayout(left)
        lw.setFixedWidth(262)
        root.addWidget(lw)
        # -- centre
        mid = QVBoxLayout()
        bar = QHBoxLayout()
        quick = QToolButton()
        quick.setText("Sélections rapides  ▾")
        quick.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.quick_menu = QMenu(quick)
        quick.setMenu(self.quick_menu)
        self.quick_menu.aboutToShow.connect(self._fill_quick)
        bar.addWidget(quick)
        bar.addStretch(1)
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_buttons = {}
        glyphs = {"select": "⬉", "pencil": "✎", "fill": "◩", "move": "✥", "erase": "⌫"}
        for i, (key, label, tip) in enumerate(TOOLS):
            b = QToolButton()
            b.setText(glyphs[key])
            b.setCheckable(True)
            b.setToolTip(label + " — " + tip)
            b.setChecked(key == "select")
            b.setFixedSize(36, 32)
            b.setStyleSheet("QToolButton{font-size:17px;border:none;color:#bdbdbd;} QToolButton:checked{color:#44d62c;}"
                            "QToolButton:hover{color:#ffffff;}")
            self.tool_group.addButton(b, i)
            b.clicked.connect(lambda _c=False, k=key: self.set_tool(k))
            bar.addWidget(b)
            self.tool_buttons[key] = b
        trash = QToolButton()
        trash.setText("⊗")
        trash.setToolTip("Supprimer la couche sélectionnée")
        trash.setFixedSize(36, 32)
        trash.setStyleSheet("QToolButton{font-size:17px;border:none;color:#bdbdbd;} QToolButton:hover{color:#ffffff;}")
        trash.clicked.connect(self.delete_layer)
        bar.addWidget(trash)
        bar.addStretch(1)
        self.undo_b, self.redo_b = QToolButton(), QToolButton()
        for b, g, tip, fn in ((self.undo_b, "↶", "Annuler (Ctrl+Z)", self.do_undo),
                              (self.redo_b, "↷", "Rétablir (Ctrl+Y)", self.do_redo)):
            b.setText(g)
            b.setToolTip(tip)
            b.setFixedSize(34, 32)
            b.setStyleSheet("QToolButton{font-size:18px;border:none;color:#bdbdbd;} QToolButton:disabled{color:#555;}"
                            "QToolButton:hover{color:#ffffff;}")
            b.clicked.connect(fn)
            bar.addWidget(b)
        mid.addLayout(bar)
        self.canvas = Canvas(self.studio, lambda: self.color)
        self.canvas.changed.connect(self.on_changed)
        self.canvas.info.connect(self.say)
        mid.addWidget(self.canvas, 1)
        foot = QHBoxLayout()
        self.play = QPushButton("Arrêter l'envoi aux appareils")
        self.play.setToolTip("Les effets et couleurs ne sont envoyés aux appareils que quand tu cliques sur ENREGISTRER.")
        self.play.setEnabled(False)
        self.play.clicked.connect(self.toggle_play)
        foot.addWidget(self.play)
        foot.addStretch(1)
        foot.addWidget(QLabel("Luminosité"))
        self.bright = QSlider(Qt.Orientation.Horizontal)
        self.bright.setRange(0, 100)
        self.bright.setValue(100)
        self.bright.setFixedWidth(120)
        foot.addWidget(self.bright)
        zo, zi, zf = QPushButton("−"), QPushButton("+"), QPushButton("Ajuster")
        zo.clicked.connect(lambda: self.canvas.set_zoom(self.studio.zoom / 1.2))
        zi.clicked.connect(lambda: self.canvas.set_zoom(self.studio.zoom * 1.2))
        zf.clicked.connect(self.canvas.fit)
        for w in (zo, zi, zf):
            foot.addWidget(w)
        self.zoom_lbl = QLabel("")
        foot.addWidget(self.zoom_lbl)
        mid.addLayout(foot)
        root.addLayout(mid, 1)
        # -- colonne droite : réglages de la couche sélectionnée (couleur quand l'effet est « Statique »)
        right = QVBoxLayout()
        head = QHBoxLayout()
        self.rp_title = QLabel("Statique")
        self.rp_title.setObjectName("cardTitle")
        head.addWidget(self.rp_title, 1)
        rst = QToolButton()
        rst.setText("↺")
        rst.setToolTip("Réinitialiser la couche")
        rst.setStyleSheet("QToolButton{font-size:17px;border:none;color:#bdbdbd;} QToolButton:hover{color:#ffffff;}")
        rst.clicked.connect(self.reset_layer)
        head.addWidget(rst)
        right.addLayout(head)
        self.colorbox = QWidget()
        cb = QVBoxLayout(self.colorbox)
        cb.setContentsMargins(0, 0, 0, 0)
        ct = QLabel("COULEUR")
        ct.setObjectName("muted")
        cb.addWidget(ct)
        self.area = ColorArea()
        self.area.picked.connect(lambda r, g, b: self.set_color((r, g, b)))
        cb.addWidget(self.area)
        self.val = QSlider(Qt.Orientation.Horizontal)
        self.val.setRange(0, 100)
        self.val.setValue(100)
        self.val.valueChanged.connect(lambda v: self.area.set_value(v / 100))
        cb.addWidget(self.val)
        self.preview = QPushButton()
        self.preview.setObjectName("swatch")
        self.preview.setEnabled(False)
        cb.addWidget(self.preview)
        self.hex = QLineEdit()
        self.hex.setMaxLength(7)
        self.hex.editingFinished.connect(self.hex_edited)
        cb.addWidget(self.hex)
        row = QHBoxLayout()
        self.spin = []
        for i in range(3):
            sp = QSpinBox()
            sp.setRange(0, 255)
            sp.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            sp.setToolTip("Rouge" if i == 0 else "Vert" if i == 1 else "Bleu")
            sp.valueChanged.connect(lambda _v: self.spin_edited())
            self.spin.append(sp)
            row.addWidget(sp)
        cb.addLayout(row)
        sw = QHBoxLayout()
        for rgb in SWATCHES:
            b = QPushButton()
            b.setFixedSize(22, 22)
            b.setToolTip("Éteint" if rgb == (0, 0, 0) else "#%02x%02x%02x" % rgb)
            b.setStyleSheet("background: rgb(%d,%d,%d); border: 1px solid #666; border-radius: 3px;" % rgb)
            b.clicked.connect(lambda _c=False, c=rgb: self.set_color(c))
            sw.addWidget(b)
        sw.addStretch(1)
        cb.addLayout(sw)
        right.addWidget(self.colorbox)
        self.propbox = QWidget()                         # réglages propres à l'effet (comme dans Synapse)
        self.prop_l = QVBoxLayout(self.propbox)
        self.prop_l.setContentsMargins(0, 0, 0, 0)
        self.prop_l.setSpacing(6)
        right.addWidget(self.propbox)
        right.addStretch(1)
        self.save_b = QPushButton("ENREGISTRER")
        self.save_b.setObjectName("primary")
        self.save_b.clicked.connect(self.save_clicked)
        right.addWidget(self.save_b)
        rw = QFrame()
        rw.setObjectName("card")
        right.setContentsMargins(12, 12, 12, 12)
        rw.setLayout(right)
        rw.setFixedWidth(262)
        root.addWidget(rw)
        self.layer_i = 0
        self.set_color(self.color)
        self._zoomtxt()
        self.refresh_profiles()
        self.refresh_layers()
        for key, fn in (("Ctrl+E", self.rename_layer), ("Ctrl+D", self.duplicate_layer)):
            QShortcut(QKeySequence(key), self).activated.connect(lambda f=fn: f())
        self._anim = QTimer(self)                        # aperçu animé quand une couche d'effet est active
        self._anim.timeout.connect(lambda: self.studio.has_effects() and self.canvas.update())
        self._anim.start(80)

    # ---- appareils
    def refresh(self, devices):
        """Nouvelle détection : tous les produits présents apparaissent, avec leurs positions et couleurs gardées."""
        self.studio.set_devices(devices)
        if not self._loaded:
            self.studio.load()
            self._loaded = True
        self.studio.auto_place()
        self.studio.resolve_overlaps()                   # d'anciennes positions enregistrées peuvent se chevaucher
        self._fill_list()
        self.canvas.fit()
        self._zoomtxt()
        self._refresh_player()

    def _refresh_player(self):
        """L'envoi en cours utilise une copie figée des appareils : on y met ceux qui viennent d'être (re)branchés.
        Les appareils déjà envoyés gardent leurs couleurs (les modifications attendent toujours ENREGISTRER)."""
        if not self.player.running() or self.hold():
            return
        old, new = self.player.studio, self.studio.snapshot()
        new.layers = old.layers
        for d in new.devices:
            o = old.device(d.key)
            if o is not None:
                d.leds = dict(o.leds)
        self.player.studio = new

    def _fill_list(self):
        self.refresh_profiles()
        self.refresh_layers()
        if not self.studio.devices:
            self.say("Aucun appareil détecté.")

    # ---- profils
    def refresh_profiles(self):
        self.profile_cb.blockSignals(True)
        self.profile_cb.clear()
        for n in self.studio.profile_names():
            self.profile_cb.addItem(n)
        self.profile_cb.setCurrentText(self.studio.profile)
        self.profile_cb.blockSignals(False)

    def _profile_changed(self):
        self.layer_i = 0
        self.refresh_profiles()
        self.refresh_layers()
        self.canvas.update()
        self.on_changed()

    def _profile_chosen(self, _i):
        name = self.profile_cb.currentText()
        st = self.store
        if st is not None and name in st.cfg["profiles"] and name != st.current:
            st.set_current(name)          # change aussi le profil des appareils ; l'éclairage suit (voir la fenêtre)
            if name != self.studio.profile and self.studio.switch_profile(name):
                self._profile_changed()
            return
        if self.studio.switch_profile(name):
            self._profile_changed()

    def ensure_lighting(self, name):
        """Crée (sans y basculer) un profil d'éclairage de ce nom, copie de l'éclairage courant, s'il n'existe pas."""
        import json as _json
        if name in self.studio.profile_names():
            return
        self.studio.profiles[self.studio.profile] = self.studio.to_json()
        self.studio.profiles[name] = _json.loads(_json.dumps(self.studio.profiles[self.studio.profile]))
        self.refresh_profiles()
        self.save()

    def apply_lighting(self, name):
        """Active un profil d'éclairage et l'envoie aux appareils (suivi du profil d'appareil)."""
        if name not in self.studio.profile_names():
            return False
        if name != self.studio.profile:
            if not self.studio.switch_profile(name):
                return False
            self._profile_changed()
        if self.hold():                       # le Visualizer envoie déjà ses images : on prépare, sans l'interrompre
            if self.save():
                self.player.studio = self.studio.snapshot()
            return True
        self.save_clicked()
        return True

    hold = staticmethod(lambda: False)      # vrai quand le Visualizer joue (renseigné par la page Chroma)
    store = None            # profils d'appareils (Store) : les deux listes de profils sont la même

    def sync_with_store(self):
        """Un profil d'éclairage par profil d'appareil, avec le même nom (le premier « Profil 1 » devient « Global »)."""
        st = self.store
        if st is None:
            return
        names = list(st.cfg["profiles"])
        if self.studio.profile_names() == ["Profil 1"] and "Global" in names:
            self.studio.rename_profile("Global")
        for n in names:
            self.ensure_lighting(n)
        self.refresh_profiles()

    def _device_profile(self, name):
        return {"enabled": True, "match": {"class": "", "title": ""}, "bindings": {}, "hypershift": {}}

    def profile_new(self, copy):
        self.studio.new_profile(copy=copy)
        name = self.studio.profile
        st = self.store
        if st is not None and name not in st.cfg["profiles"]:
            st.cfg["profiles"][name] = self._device_profile(name)      # le profil d'appareil du même nom
            st.current = name
            st.save(self)
            st.switched.emit()
        self._profile_changed()

    def profile_rename(self):
        old = self.studio.profile
        st = self.store
        if st is not None and st.cfg["profiles"].get(old, {}).get("match", 1) is None:
            self.say("Le profil Global ne peut pas être renommé.")
            return
        name, ok = QInputDialog.getText(self, "Renommer le profil", "Nom du profil :", text=old)
        if ok and self.studio.rename_profile(name):
            new = self.studio.profile
            if st is not None and old in st.cfg["profiles"] and new not in st.cfg["profiles"]:
                st.cfg["profiles"] = {(new if k == old else k): v for k, v in st.cfg["profiles"].items()}
                if st.current == old:
                    st.current = new
                st.save(self)
                st.switched.emit()
            self.refresh_profiles()
            self.on_changed()
        elif ok:
            self.say("Nom vide ou déjà utilisé.")

    def profile_delete(self):
        old = self.studio.profile
        st = self.store
        if st is not None and st.cfg["profiles"].get(old, {}).get("match", 1) is None:
            self.say("Le profil Global ne peut pas être supprimé.")
            return
        if len(self.studio.profile_names()) < 2:
            self.say("Il faut garder au moins un profil.")
            return
        if QMessageBox.question(self, "Supprimer le profil", "Supprimer « %s » (éclairage et profil d'appareil) ?" % old) == \
                QMessageBox.StandardButton.Yes:
            if self.studio.delete_profile():
                if st is not None and old in st.cfg["profiles"]:
                    del st.cfg["profiles"][old]
                    st.current = "Global" if st.current == old else st.current
                    st.save(self)
                    st.switched.emit()
                self._profile_changed()

    # ---- couches d'effet
    def cur_layer(self):
        L = self.studio.layers
        return L[self.layer_i] if 0 <= self.layer_i < len(L) else None

    def refresh_layers(self):
        # Nouveau conteneur à chaque fois : l'ancien (et toutes ses lignes) est détruit d'un bloc, le nouveau est affiché.
        bar = self.layer_scroll.verticalScrollBar()
        keep = bar.value()
        lw = QWidget()
        box = QVBoxLayout(lw)
        box.setSpacing(2)
        box.setContentsMargins(0, 0, 0, 0)
        box.setAlignment(Qt.AlignmentFlag.AlignTop)
        glyph = {k: g for k, _n, g, _a in fx.EFFECTS}
        h = {"select": self.select_layer, "rename": self.rename_layer, "edit": self.select_layer,
             "dup": self.duplicate_layer, "delete": self.delete_layer, "toggle": self.toggle_layer}
        for i, L in reversed(list(enumerate(self.studio.layers))):         # la couche du dessus en premier
            box.addWidget(LayerRow(i, L, L.get("name") or fx.NAMES[L["effect"]], glyph[L["effect"]], i == self.layer_i, h))
        self.layer_box = box
        self.layer_scroll.setWidget(lw)
        lw.show()
        bar.setValue(keep)
        self._safe_update_right()

    def _safe_update_right(self):
        try:
            self.update_right()
        except Exception as e:                                   # ne jamais laisser le clic sans réponse
            import traceback
            tb = traceback.extract_tb(e.__traceback__)[-1]
            msg = "%s: %s — %s:%s" % (type(e).__name__, e, tb.filename.split("/")[-1], tb.lineno)
            self.say("Couche : " + msg)
            try:
                import time as _t
                with open(rc.CONFIG_DIR / "startup.log", "a") as f:
                    f.write("%s update_right %s\n%s\n" % (_t.strftime("%H:%M:%S"), msg, traceback.format_exc()))
            except Exception:
                pass

    def select_layer(self, i):
        self.layer_i = i
        n = self.layer_box.count()
        for k in range(n):
            w = self.layer_box.itemAt(k).widget()
            if isinstance(w, LayerRow):
                w.set_selected(w.index == i)
        self._safe_update_right()

    def toggle_layer(self, i):
        L = self.studio.layers[i]
        L["hidden"] = not L.get("hidden")
        if not L["hidden"]:
            L.pop("hidden")
        self.refresh_layers()
        self.on_changed()

    def rename_layer(self, i=None):
        i = self.layer_i if i is None else i
        if not 0 <= i < len(self.studio.layers):
            return
        L = self.studio.layers[i]
        name, ok = QInputDialog.getText(self, "Renommer la couche", "Nom :", text=L.get("name") or fx.NAMES[L["effect"]])
        if ok and name.strip():
            L["name"] = name.strip()[:40]
            for k in range(self.layer_box.count()):
                w = self.layer_box.itemAt(k).widget()
                if isinstance(w, LayerRow) and w.index == i:
                    w.set_name(L["name"])
            self.on_changed()

    def duplicate_layer(self, i=None):
        import copy
        i = self.layer_i if i is None else i
        if not 0 <= i < len(self.studio.layers):
            return
        if self.studio.layers[i]["effect"] == "static":
            self.say("Il n'y a qu'une couche Statique : elle porte les couleurs peintes LED par LED.")
            return
        self.studio.layers.insert(i + 1, copy.deepcopy(self.studio.layers[i]))
        self.layer_i = i + 1
        self.refresh_layers()
        self.on_changed()

    def add_effect(self, key):
        if key == "static":
            for i, L in enumerate(self.studio.layers):
                if L["effect"] == "static":
                    self.select_layer(i)
                    return
        self.studio.layers.append(fx.new_layer(key) if key != "static" else dict(fx.DEFAULT_LAYER))
        self.layer_i = len(self.studio.layers) - 1
        self.refresh_layers()
        self.on_changed()

    def delete_layer(self, i=None):
        i = self.layer_i if i is None else i
        if not 0 <= i < len(self.studio.layers):
            return
        del self.studio.layers[i]
        self.layer_i = max(0, min(self.layer_i if self.layer_i < i else self.layer_i - (1 if self.layer_i > i else 0),
                                  len(self.studio.layers) - 1))
        self.refresh_layers()
        self.on_changed()

    def _section(self, text):
        lbl = QLabel(text)
        lbl.setObjectName("muted")
        lbl.setStyleSheet("margin-top:8px;")
        self.prop_l.addWidget(lbl)

    def _clear_props(self):
        self._drop_items(self.prop_l)

    def _drop_items(self, lay):
        """Vide un layout, y compris les layouts imbriqués (sinon des réglages d'un autre effet restent affichés)."""
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif it.layout() is not None:
                self._drop_items(it.layout())

    def _swatch(self, L, key, caption=""):
        box = QVBoxLayout()
        if caption:
            box.addWidget(QLabel(caption))
        b = QPushButton()
        b.setFixedSize(54, 28)
        b.setStyleSheet("background: rgb(%d,%d,%d); border: 1px solid #666; border-radius: 2px;" % tuple(L[key]))

        def pick():
            c = QColorDialog.getColor(QColor(*L[key]), self, "Couleur")
            if c.isValid():
                L[key] = [c.red(), c.green(), c.blue()]
                b.setStyleSheet("background: rgb(%d,%d,%d); border: 1px solid #666; border-radius: 2px;" % tuple(L[key]))
                self.on_changed()
        b.clicked.connect(pick)
        box.addWidget(b)
        return box

    def _slider(self, L, key, name, lo, hi, div, low, high):
        self.prop_l.addWidget(QLabel(name))
        row = QHBoxLayout()
        if div > 1:
            sp = QDoubleSpinBox()
            sp.setDecimals(2)
            sp.setRange(lo / div, hi / div)
            sp.setSingleStep(0.05)
            sp.setValue(L[key] / div)
        else:
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setValue(int(L[key]))
        sp.setFixedWidth(70)
        row.addWidget(stepper(sp))
        row.addStretch(1)
        self.prop_l.addLayout(row)
        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(int(L[key]))
        self.prop_l.addWidget(sl)
        if low or high:
            cap = QHBoxLayout()
            cap.addWidget(QLabel(low))
            cap.addStretch(1)
            cap.addWidget(QLabel(high))
            self.prop_l.addLayout(cap)

        def from_slider(v):
            L[key] = int(v)
            sp.blockSignals(True)
            sp.setValue(v / div if div > 1 else v)
            sp.blockSignals(False)
            self.on_changed()

        def from_spin(v):
            L[key] = int(round(v * div)) if div > 1 else int(v)
            sl.blockSignals(True)
            sl.setValue(L[key])
            sl.blockSignals(False)
            self.on_changed()
        sl.valueChanged.connect(from_slider)
        sp.valueChanged.connect(from_spin)

    def _bar(self, css, low="", high=""):
        bar = QLabel()
        bar.setFixedHeight(22)
        bar.setStyleSheet("border:1px solid #666; background: " + css)
        self.prop_l.addWidget(bar)
        if low or high:
            cap = QHBoxLayout()
            cap.addWidget(QLabel(low))
            cap.addStretch(1)
            cap.addWidget(QLabel(high))
            self.prop_l.addLayout(cap)

    def update_right(self):
        L = self.cur_layer()
        e = L["effect"] if L else None
        self.rp_title.setText(fx.NAMES[e] if e else "Aucune couche")
        self.colorbox.setVisible(e == "static")
        self._clear_props()
        self.propbox.setVisible(bool(e) and e != "static")
        if not e or e == "static":
            self._sync_audio()
            return
        sp = fx.SPEC.get(e, {})
        if sp.get("colors") or sp.get("rainbow") or sp.get("gradient"):
            self._section("COULEUR")
        if sp.get("rainbow"):
            self._bar("qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #f0f, stop:0.17 #f00, stop:0.33 #ff0, stop:0.5 #0f0,"
                      " stop:0.67 #0ff, stop:0.83 #00f, stop:1 #f0f)")
        if sp.get("gradient"):
            self._bar("qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #00f, stop:0.5 #fff, stop:1 #f00)", "Bas", "Élevé")
        if sp.get("colors"):
            row = QHBoxLayout()
            for key, cap in sp["colors"]:
                row.addLayout(self._swatch(L, key, cap))
            if sp.get("random"):
                ck = QCheckBox("Aléatoire")
                ck.setChecked(bool(L.get("random")))
                ck.toggled.connect(lambda v: (L.__setitem__("random", bool(v)), self.on_changed()))
                row.addWidget(ck)
            row.addStretch(1)
            self.prop_l.addLayout(row)
        elif sp.get("random"):
            ck = QCheckBox("Aléatoire")
            ck.setChecked(bool(L.get("random")))
            ck.toggled.connect(lambda v: (L.__setitem__("random", bool(v)), self.on_changed()))
            self.prop_l.addWidget(ck)
        if sp.get("sliders") or sp.get("direction") or sp.get("auto"):
            self._section("PROPRIÉTÉS")
        for key, name, lo, hi, _d, div, low, high in sp.get("sliders", []):
            self._slider(L, key, name, lo, hi, div, low, high)
        if sp.get("auto"):
            ck = QCheckBox("Auto (gain automatique)")
            ck.setChecked(bool(L.get("auto")))
            ck.toggled.connect(lambda v: (L.__setitem__("auto", bool(v)), self.on_changed()))
            self.prop_l.addWidget(ck)
        if sp.get("direction"):
            self.prop_l.addWidget(QLabel("Direction"))
            row = QHBoxLayout()
            grp = QButtonGroup(self.propbox)
            for val, txt, tip in ((0, "↔", "Vers l'extérieur / de gauche à droite"), (1, "→←", "Vers l'intérieur / de droite à gauche")):
                b = QPushButton(txt)
                b.setCheckable(True)
                b.setToolTip(tip)
                b.setChecked(int(L.get("dir", 0)) == val)
                b.setFixedWidth(60)
                grp.addButton(b)
                b.clicked.connect(lambda _c=False, v=val: (L.__setitem__("dir", v), self.on_changed()))
                row.addWidget(b)
            row.addStretch(1)
            self.prop_l.addLayout(row)
        if sp.get("play"):
            self._section("LECTURE")
            for lab, items in (("Début", ["À des moments aléatoires", "Sur toute touche appuyée"]), ("Fin", ["Jamais", "Après"])):
                self.prop_l.addWidget(QLabel(lab))
                cb = QComboBox()
                cb.addItems(items)
                cb.setEnabled(False)
                self.prop_l.addWidget(cb)
            note = QLabel("Début et fin : pas encore actifs (l'effet joue en continu).")
            note.setWordWrap(True)
            note.setObjectName("muted")
            self.prop_l.addWidget(note)
        self.prop_l.addStretch(1)
        self._sync_audio()

    def _audio_params(self):
        L = next((x for x in self.studio.layers if x["effect"] == "audio"), None)
        if L is None:
            return {}
        return dict(amp=L.get("amp", 100) / 100.0, decay=L.get("decay", 100) / 100.0, auto=bool(L.get("auto")))

    def _sync_audio(self):
        """Démarre / arrête la mesure du son selon la présence d'un « Compteur audio »."""
        L = next((x for x in self.studio.layers if x["effect"] == "audio"), None)
        if L is None:
            self.monitor.stop()
            return
        fx.AUDIO.update(amp=L.get("amp", 100) / 100.0, decay=L.get("decay", 100) / 100.0, auto=bool(L.get("auto")))
        self.monitor.start()

    def reset_layer(self):
        L = self.cur_layer()
        if L is None:
            return
        if L["effect"] == "static":
            self.all_off()
        else:
            self.studio.layers[self.layer_i] = fx.new_layer(L["effect"])
            self.update_right()
            self.on_changed()

    def _fill_quick(self):
        m = self.quick_menu
        m.clear()
        m.addAction("Tout sélectionner").triggered.connect(lambda: self._select_devices(self.studio.devices))
        m.addAction("Aucune sélection").triggered.connect(lambda: self._select_devices([]))
        m.addSeparator()
        for d in self.studio.devices:
            if d.controllable:
                m.addAction(d.name).triggered.connect(lambda _c=False, dev=d: self._select_devices([dev]))

    def _select_devices(self, devs):
        sel = set()
        for d in devs:
            if d.controllable:
                cells = sorted(d.shapes) if d.shapes else [(r, c) for r in range(d.rows) for c in range(d.cols)]
                sel |= {(d.key, r, c) for r, c in cells if d.valid(r, c)}
        self.studio.selection = sel
        self.canvas.update()

    def auto_layout(self):
        self.studio.checkpoint()
        for d in self.studio.devices:
            d.x = d.y = 0.0
        self.studio.auto_place()
        self.canvas.fit()
        self.on_changed()

    # ---- outils
    def set_tool(self, key):
        self.canvas.tool = key
        self.say(dict((k, t) for k, _l, t in TOOLS)[key])

    def do_undo(self):
        if self.studio.undo():
            self.on_changed()

    def do_redo(self):
        if self.studio.redo():
            self.on_changed()

    def fill_all(self):
        self.studio.checkpoint()
        self.studio.fill_all(self.color)
        self.on_changed()

    def all_off(self):
        self.studio.checkpoint()
        self.studio.fill_all(None)
        self.on_changed()

    def on_changed(self):
        fx.AUDIO.update(**{k: v for k, v in self._audio_params().items()})
        self.canvas.update()
        self._saver.start(700)                           # enregistre seul, après une courte pause
        self.undo_b.setEnabled(bool(self.studio.undo_stack))
        self.redo_b.setEnabled(bool(self.studio.redo_stack))
        self._zoomtxt()

    def _zoomtxt(self):
        self.zoom_lbl.setText("%d %%" % round(self.studio.zoom * 100))

    # ---- couleur
    def set_color(self, rgb):
        self.color = cm.clamp(rgb)
        r, g, b = self.color
        self.preview.setStyleSheet("background: rgb(%d,%d,%d);" % self.color)
        self.hex.setText("#%02x%02x%02x" % self.color)
        for sp, v in zip(self.spin, self.color):
            sp.blockSignals(True)
            sp.setValue(v)
            sp.blockSignals(False)
        L = self.cur_layer()
        if L is not None and L["effect"] != "static":     # le sélecteur ne sert qu'à la couche Statique
            return
        if self.studio.selection:                        # la couleur choisie s'applique à la sélection
            self.studio.checkpoint()
            if self.studio.paint_selection(self.color):
                self.on_changed()
            else:
                self.studio.undo_stack.pop()

    def hex_edited(self):
        t = self.hex.text().strip().lstrip("#")
        if len(t) == 6:
            try:
                self.set_color((int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16)))
            except ValueError:
                pass

    def spin_edited(self):
        self.set_color(tuple(sp.value() for sp in self.spin))

    # ---- appareils réels
    def toggle_play(self):
        """Arrête l'envoi aux appareils (les effets ne partent que sur ENREGISTRER)."""
        self.player.stop()
        self.play.setEnabled(False)
        self.say("Envoi arrêté.")

    def _watch_player(self):
        """Affiche les échecs d'envoi (appareil introuvable, permission…) au lieu de les cacher."""
        if not self.player.running():
            return
        if self.player.error:
            self.say("Envoi impossible — " + self.player.error)
        elif self.player.frames:
            self.say("Envoi en cours : %d images (%s)." % (self.player.frames, self.player.info))

    def save(self):
        try:
            self.studio.save()
            return True
        except OSError as e:
            self.say("Enregistrement impossible : %s" % e)
            return False

    def save_clicked(self):
        """ENREGISTRER : enregistre le profil ET applique cet état aux appareils (rien n'est envoyé avant)."""
        if not self.save():
            return
        self.player.studio = self.studio.snapshot()
        if self.hold():
            self.say("Enregistré. Le Visualizer est en cours : il s'applique à son arrêt.")
            return
        self.player.frames, self.player.error = 0, None
        self.player.start()
        self.play.setEnabled(True)
        self.say("Enregistré et appliqué aux appareils.")

    def ensure_playing(self):
        """Démarrage / réveil : renvoie le profil enregistré aux appareils sans que l'utilisateur ait à cliquer."""
        try:
            if self.hold() or self.player.running():
                return
            self.player.studio = self.studio.snapshot()
            self.player.frames, self.player.error = 0, None
            self.player.start()
            self.play.setEnabled(True)
        except Exception:                                   # noqa: BLE001
            pass

    def shutdown(self):
        self.player.stop()
        self.monitor.stop()
        self._saver.stop()
        self.save()
