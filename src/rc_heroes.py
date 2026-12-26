"""Illustrations dessinées par code : clavier cliquable, souris à légendes, autres appareils."""
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QConicalGradient, QFont, QPainter, QPainterPath, QPen

import rc_common as rc
from rc_layout import KB_H, KB_W, KEYS
from rc_style import GREEN, TEXT, DottedArea

STATIC_LIKE = ("static", "breathing", "reactive", "starlight")


def _canon(name):
    try:
        return rc.canon(name) or name
    except ImportError:      # python-evdev absent : on garde le nom tel quel
        return name


class Hero(DottedArea):
    """Base : zone pointillée + lueur qui reprend l'effet d'éclairage courant."""

    def __init__(self):
        super().__init__()
        self.glow = ("static", [68, 214, 44])

    def set_glow(self, effect, color):
        self.glow = (effect, list(color))
        self.update()

    def glow_color(self, frac):
        """Couleur de lueur à une position relative (0..1)."""
        effect, (r, g, b) = self.glow
        if effect in STATIC_LIKE:
            return QColor(r, g, b)
        if effect == "none":
            return QColor("#3a3a3a")
        return QColor.fromHsv(int(frac * 300) % 360, 230, 255)

    def glow_pen(self, center, width):
        effect, (r, g, b) = self.glow
        if effect in STATIC_LIKE:
            brush = QBrush(QColor(r, g, b))
        elif effect == "none":
            brush = QBrush(QColor("#3a3a3a"))
        else:
            grad = QConicalGradient(center, 0)
            for i in range(7):
                grad.setColorAt(i / 6, QColor.fromHsv(int(i / 6 * 359), 230, 255))
            brush = QBrush(grad)
        return QPen(brush, width)

    def draw_glow_path(self, p, path, center, width=6):
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setOpacity(0.28)
        p.setPen(self.glow_pen(center, width * 3))
        p.drawPath(path)
        p.setOpacity(1.0)
        p.setPen(self.glow_pen(center, width))
        p.drawPath(path)


# ----------------------------------------------------------------- clavier ----
class KeyboardView(Hero):
    keyClicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(340)
        self.setMouseTracking(True)
        self.interactive = True
        self.bound = set()
        self.selected = None
        self.hover = None
        self._rects = []
        self.keys = [(_canon(n) if n else None, lab, x, y, w, h) for n, lab, x, y, w, h in KEYS]
        self.extras = False                # roulette de volume + touche multimédia (DeathStalker V2 Pro)

    def set_interactive(self, value):
        self.interactive = value

    def set_extras(self, on):
        self.extras = bool(on)
        self.update()

    def set_bound(self, names):
        self.bound = {_canon(n) for n in names}
        self.update()

    def set_selected(self, name):
        self.selected = _canon(name) if name else None
        self.update()

    def _key_at(self, pos):
        for name, rect in self._rects:
            if rect.contains(pos):
                return name
        return None

    def mouseMoveEvent(self, e):
        if not self.interactive:
            return
        name = self._key_at(e.position())
        if name != self.hover:
            self.hover = name
            self.setCursor(Qt.CursorShape.PointingHandCursor if name else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if self.interactive and e.button() == Qt.MouseButton.LeftButton:
            name = self._key_at(e.position())
            if name:
                self.keyClicked.emit(name)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        tw = KB_W
        unit = max(10.0, min((W - 100) / tw, (H - 70) / KB_H))
        x0, y0 = (W - tw * unit) / 2, (H - KB_H * unit) / 2
        p.setPen(QPen(QColor("#2a2a2a"), 1))
        p.setBrush(QColor("#101214"))
        p.drawRoundedRect(QRectF(x0 - 14, y0 - 14, tw * unit + 28, KB_H * unit + 28), 12, 12)
        font = QFont()
        font.setPixelSize(max(8, int(unit * 0.27)))
        p.setFont(font)
        self._rects = []
        for name, label, x, y, w, h in self.keys:
            r = QRectF(x0 + x * unit + 2, y0 + y * unit + 2, w * unit - 4, h * unit - 4)
            border, width = QColor("#2b2e33"), 1.0
            if not self.interactive:
                border, width = self.glow_color(x / KB_W), 1.6
            if name in self.bound:
                border, width = QColor(GREEN), 1.8
            if name is not None and name == self.hover and name not in self.bound:
                border = QColor("#8a8a8a")
            if name is not None and name == self.selected:
                border, width = QColor(GREEN), 2.6
            p.setPen(QPen(border, width))
            p.setBrush(QColor("#1a1c20"))
            p.drawRoundedRect(r, 5, 5)
            p.setPen(QColor("#b4b7bd") if name else QColor("#6c6f75"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
            if name:
                self._rects.append((name, r))
        if self.extras:
            self._draw_extras(p, x0, y0, unit)

    def _draw_extras(self, p, x0, y0, unit):
        """Touche multimédia et roulette de volume, à droite de la rangée des touches de fonction."""
        for name, label, x, y, w, h in (("MEDIA_KEY", "◉", 19.25, 0.0, 1.0, 1.0),
                                        ("ROLLER", "▲▼", 20.75, 0.0, 1.0, 1.0)):
            r = QRectF(x0 + x * unit + 2, y0 + y * unit + 2, w * unit - 4, h * unit - 4)
            on = name in self.bound
            border, width = (QColor(GREEN), 1.8) if on else (QColor("#2b2e33"), 1.0)
            if name == self.hover and not on:
                border = QColor("#8a8a8a")
            p.setPen(QPen(border, width))
            p.setBrush(QColor("#1a1c20"))
            p.drawRoundedRect(r, 5, 5)
            p.setPen(QColor("#b4b7bd"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
            self._rects.append((name, r))


# ------------------------------------------------------------------ souris ----
ANCHORS = {"BTN_LEFT": (-34, -85), "BTN_RIGHT": (34, -85), "BTN_MIDDLE": (0, -76)}
SIDE_ANCHORS = [(-71, -21), (-71, 6), (-71, 33)]     # boutons latéraux, de l'avant vers l'arrière
# points d'attache par rang (haut -> bas) : Basilisk V3 Pro, 7 boutons à gauche, 6 à droite
LEFT_ANCH = [(-34, -85), (0, -76), (-5, -60), (-71, -21), (-71, 6), (-71, 33), (-52, 72)]
RIGHT_ANCH = [(34, -85), (3, -72), (5, -60), (3, -48), (4, -34), (5, -20)]


class MouseView(Hero):
    buttonClicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(420)
        self.setMouseTracking(True)
        self.left, self.right = [], []   # [(nom evdev, libellé, action assignée ou "")]
        self.hover = None
        self._hits = []

    def set_entries(self, left, right):
        self.left, self.right = list(left), list(right)
        self.update()

    def _hit(self, pos):
        for name, rect in self._hits:
            if rect.contains(pos):
                return name
        return None

    def mouseMoveEvent(self, e):
        name = self._hit(e.position())
        if name != self.hover:
            self.hover = name
            self.setCursor(Qt.CursorShape.PointingHandCursor if name else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            name = self._hit(e.position())
            if name:
                self.buttonClicked.emit(name)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2

        body = QPainterPath()
        body.addRoundedRect(QRectF(cx - 70, cy - 120, 140, 235), 62, 62)
        self.draw_glow_path(p, body, QPointF(cx, cy), 6)
        p.setPen(QPen(QColor("#2f3237"), 2))
        p.setBrush(QColor("#17191c"))
        p.drawPath(body)
        p.drawLine(QPointF(cx, cy - 118), QPointF(cx, cy - 50))
        p.drawLine(QPointF(cx - 64, cy - 50), QPointF(cx + 64, cy - 50))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#2d7a1f"))
        p.drawRoundedRect(QRectF(cx - 7, cy - 95, 14, 38), 6, 6)
        p.setBrush(QColor("#22262a"))
        for dy in (-32, -5, 22):                      # trois boutons latéraux
            p.drawRoundedRect(QRectF(cx - 76, cy + dy, 10, 22), 4, 4)

        self._hits = []
        big, small = QFont(), QFont()
        big.setPixelSize(15)
        small.setPixelSize(12)
        for side, entries in ((-1, self.left), (1, self.right)):
            for i, (name, label, assigned) in enumerate(entries):
                ty = cy - 150 + i * 50
                table = LEFT_ANCH if side < 0 else RIGHT_ANCH
                ax, ay = table[min(i, len(table) - 1)]
                anchor = QPointF(cx + ax, cy + ay)
                edge = QPointF(cx + side * 192, ty)
                hov = name == self.hover
                p.setPen(QPen(QColor(GREEN if hov else "#5a5a5a"), 1))
                p.drawLine(edge, anchor)
                p.setBrush(QColor(GREEN if hov else "#5a5a5a"))
                p.drawEllipse(anchor, 2.5, 2.5)
                if side < 0:
                    rect = QRectF(cx - 200 - 250, ty - 22, 250, 44)
                    align = Qt.AlignmentFlag.AlignRight
                else:
                    rect = QRectF(cx + 200, ty - 22, 270, 44)
                    align = Qt.AlignmentFlag.AlignLeft
                p.setFont(big)
                p.setPen(QColor(GREEN if hov else TEXT))
                p.drawText(QRectF(rect.x(), rect.y(), rect.width(), 26),
                           align | Qt.AlignmentFlag.AlignVCenter, label)
                if assigned:
                    p.setFont(small)
                    p.setPen(QColor(GREEN))
                    p.drawText(QRectF(rect.x(), rect.y() + 24, rect.width(), 22),
                               align | Qt.AlignmentFlag.AlignVCenter, "→ " + assigned)
                self._hits.append((name, rect))


# ------------------------------------------------------- autres appareils ----
class GenericHero(Hero):
    """Silhouette stylisée : tapis, casque, enceintes, base de casque."""

    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        self.setMinimumHeight(320)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        c = QPointF(cx, cy)
        edge, fill = QPen(QColor("#2f3237"), 2), QColor("#15171a")

        if self.kind == "mousemat":
            path = QPainterPath()
            path.addRoundedRect(QRectF(cx - 140, cy - 90, 280, 180), 20, 20)
            p.setPen(edge)
            p.setBrush(fill)
            p.drawPath(path)
            self.draw_glow_path(p, path, c, 5)
        elif self.kind == "headset":
            band = QPainterPath()
            band.arcMoveTo(QRectF(cx - 95, cy - 120, 190, 210), 0)
            band.arcTo(QRectF(cx - 95, cy - 120, 190, 210), 0, 180)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#202327"), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(band)
            for dx in (-115, 77):
                cup = QPainterPath()
                cup.addRoundedRect(QRectF(cx + dx, cy - 25, 38, 90), 16, 16)
                p.setPen(edge)
                p.setBrush(fill)
                p.drawPath(cup)
                self.draw_glow_path(p, cup, QPointF(cx + dx + 19, cy + 20), 4)
        elif self.kind == "speaker":
            for dx in (-95, 95):
                body = QPainterPath()
                body.addRoundedRect(QRectF(cx + dx - 48, cy - 80, 96, 120), 30, 30)
                p.setPen(edge)
                p.setBrush(fill)
                p.drawPath(body)
                p.setBrush(QColor("#0c0d0f"))
                p.drawEllipse(QRectF(cx + dx - 28, cy - 58, 56, 56))
                base = QPainterPath()
                base.addEllipse(QRectF(cx + dx - 54, cy + 46, 108, 28))
                self.draw_glow_path(p, base, QPointF(cx + dx, cy + 60), 4)
        elif self.kind == "base":
            p.setPen(edge)
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(cx - 9, cy - 110, 18, 150), 6, 6)
            p.drawRoundedRect(QRectF(cx - 40, cy - 116, 80, 14), 6, 6)
            slab = QPainterPath()
            slab.addRoundedRect(QRectF(cx - 100, cy + 36, 200, 34), 10, 10)
            p.setBrush(fill)
            p.drawPath(slab)
            self.draw_glow_path(p, slab, QPointF(cx, cy + 53), 4)
        else:
            path = QPainterPath()
            path.addRoundedRect(QRectF(cx - 100, cy - 70, 200, 140), 20, 20)
            p.setPen(edge)
            p.setBrush(fill)
            p.drawPath(path)
            self.draw_glow_path(p, path, c, 4)
