"""Illustrations détaillées dessinées par code : enceintes Nommo (cylindres sur pied, base
lumineuse) et pavé Tartarus V2 (touches 01-20 cliquables, croix du pouce, molette), plus le
dialogue qui apprend quelle touche physique correspond à chaque position du pavé."""
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF,
                         QRadialGradient)
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import rc_common as rc
from rc_heroes import Hero
from rc_style import GREEN

# ------------------------------------------------------------------- pavé Tartarus ----
PAD_W, PAD_H = 8.1, 6.6
PAD_KEYS = {}      # position -> (x, y, largeur, hauteur) en unités de touche (plan à plat)
for _i in range(5):
    PAD_KEYS[f"{_i + 1:02d}"] = (0.5 + _i * 1.05, 0.4, 0.95, 0.95)
    PAD_KEYS[f"{_i + 6:02d}"] = (0.5 + _i * 1.05, 1.5, 0.95, 0.95)
    PAD_KEYS[f"{_i + 11:02d}"] = (0.5 + _i * 1.05, 2.6, 0.95, 0.95)
for _i in range(4):
    PAD_KEYS[f"{_i + 16:02d}"] = (1.0 + _i * 1.05, 3.7, 0.95, 0.95)
PAD_KEYS["20"] = (6.0, 5.0, 1.9, 0.85)
PAD_HINT = {"08": "▲", "12": "◀", "13": "▼", "14": "▶"}   # repères WASD gravés sur le pavé
PAD_WHEEL = [("WHEEL_UP", "Défiler vers le haut"), ("WHEEL_CLICK", "Clic de la molette"),
             ("WHEEL_DOWN", "Défiler vers le bas")]
# noms fixes (pas d'apprentissage) : crans de molette et clic central
WHEEL_NAME = {"WHEEL_UP": "REL_WHEEL_UP", "WHEEL_CLICK": "BTN_MIDDLE", "WHEEL_DOWN": "REL_WHEEL_DOWN"}
DIR_SLOTS = ("HAUT", "BAS", "GAUCHE", "DROITE")
PAD_LABEL = {**{k: k for k in PAD_KEYS},
             "HAUT": "Haut\u200b", "BAS": "Bas\u200b", "GAUCHE": "Gauche", "DROITE": "Droite", **dict(PAD_WHEEL)}
PAD_SLOTS = [(k, PAD_LABEL[k]) for k in sorted(PAD_KEYS)] + \
            [(k, PAD_LABEL[k]) for k in ("HAUT", "GAUCHE", "DROITE", "BAS")]

# coins de l'image finale (fractions de la zone) : léger effet de perspective, comme sur Synapse
_QUAD = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))   # à plat, comme le clavier (HG, HD, BD, BG)


def _rpoly(x, y, w, h, r, n=5):
    """Contour d'un rectangle arrondi, en points du plan à plat."""
    import math
    r = min(r, w / 2, h / 2)
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _circle(cx, cy, r, n=28):
    import math
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n))
            for k in range(n)]


def _inside(pts, p):
    """Point dans un polygone convexe (produits vectoriels de même signe)."""
    sign = 0
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        c = (b.x() - a.x()) * (p.y() - a.y()) - (b.y() - a.y()) * (p.x() - a.x())
        if c:
            s = 1 if c > 0 else -1
            if sign and s != sign:
                return False
            sign = s
    return True


class KeypadView(Hero):
    """Pavé Tartarus V2 en perspective : 19 touches, touche pouce « 20 », molette, stick du pouce."""

    slotClicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(430)
        self.setMouseTracking(True)
        self.interactive = True
        self.labels, self.bound = {}, set()
        self.selected = None
        self.hover = None
        self._hits = []

    def set_interactive(self, value):
        self.interactive = value

    def set_labels(self, labels, bound):
        self.labels, self.bound = dict(labels), set(bound)
        self.update()

    def set_selected(self, slot):
        self.selected = slot
        self.update()

    def _slot_at(self, pos):
        for sid, pts in reversed(self._hits):
            if _inside(pts, pos):
                return sid
        return None

    def mouseMoveEvent(self, e):
        if not self.interactive:
            return
        sid = self._slot_at(e.position())
        if sid != self.hover:
            self.hover = sid
            self.setCursor(Qt.CursorShape.PointingHandCursor if sid else Qt.CursorShape.ArrowCursor)
            self.setToolTip(f"Touche {PAD_LABEL[sid]}" if sid else "")
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if self.interactive and e.button() == Qt.MouseButton.LeftButton:
            sid = self._slot_at(e.position())
            if sid:
                self.slotClicked.emit(sid)

    def _border(self, sid, frac):
        border, width = QColor("#34373d"), 1.2
        if not self.interactive:
            return self.glow_color(frac), 2.0
        if sid in self.bound:
            border, width = QColor(GREEN), 2.0
        if sid == self.hover and sid not in self.bound:
            border = QColor("#9a9a9a")
        if sid == self.selected:
            border, width = QColor(GREEN), 2.8
        return border, width

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()
        s = max(10.0, min((W - 70) / PAD_W, (H - 50) / PAD_H))
        aw, ah = PAD_W * s, PAD_H * s
        ax, ay = (W - aw) / 2, (H - ah) / 2
        (x1, y1), (x2, y2), (x3, y3), (x4, y4) = _QUAD

        def P(x, y):
            fx, fy = x / PAD_W, y / PAD_H
            top_x, top_y = x1 + (x2 - x1) * fx, y1 + (y2 - y1) * fx
            bot_x, bot_y = x4 + (x3 - x4) * fx, y4 + (y3 - y4) * fx
            return QPointF(ax + (top_x + (bot_x - top_x) * fy) * aw,
                           ay + (top_y + (bot_y - top_y) * fy) * ah)

        def poly(pts, dy=0.0):
            return QPolygonF([QPointF(q.x(), q.y() + dy) for q in (P(a, b) for a, b in pts)])

        def shape(pts, fill, line, width=1.5, depth=0.0, side="#08090a"):
            p.setPen(QPen(QColor(line), width))
            p.setBrush(fill)
            p.drawPolygon(poly(pts))

        def vgrad(pts, top, bottom):
            return QColor(bottom)                # aplat : même style que le clavier

        # corps : palpeur, plaque des touches, colonne de la molette
        pad_rest = _rpoly(0.1, 4.8, 5.3, 1.8, 0.85)
        shape(pad_rest, vgrad(pad_rest, "", "#101214"), "#2a2d31", 1.6, 0.18)
        plate = _rpoly(0.0, 0.0, 6.0, 4.95, 0.4)
        shape(plate, vgrad(plate, "", "#101214"), "#2c2f34", 1.6, 0.22)
        arm = _rpoly(6.05, 0.15, 1.95, 4.5, 0.7)
        shape(arm, vgrad(arm, "", "#101214"), "#2a2d31", 1.6, 0.2)

        # molette (décorative : sa rotation n'est pas une touche)
        wheel = _rpoly(6.35, 0.5, 0.75, 1.5, 0.3)
        shape(wheel, vgrad(wheel, "", "#1a1c20"), "#3a3d42", 1.4, 0.1)
        p.setPen(QPen(QColor("#4a4d53"), 1.2))
        for i in range(1, 8):
            yy = 0.5 + 1.5 * i / 8
            p.drawLine(P(6.45, yy), P(7.0, yy))

        # stick du pouce (décoratif)
        base = _circle(7.0, 3.1, 0.95)
        shape(base, vgrad(base, "", "#16181b"), "#34373d", 1.5, 0.15)
        cap = _circle(7.0, 2.95, 0.62)
        shape(cap, vgrad(cap, "", "#1a1c20"), "#4a4d53", 1.4, 0.12)
        dish = _circle(7.0, 2.95, 0.34)
        p.setPen(QPen(QColor("#2b2e33"), 1))
        p.setBrush(QColor("#1b1d21"))
        p.drawPolygon(poly(dish))

        num_font, name_font = QFont(), QFont()
        num_font.setPixelSize(max(8, int(s * 0.21)))
        name_font.setPixelSize(max(8, int(s * 0.24)))
        self._hits = []

        for sid, (x, y, w, h) in PAD_KEYS.items():
            pts = _rpoly(x + 0.02, y + 0.02, w - 0.04, h - 0.04, 0.16, 3)
            border, width = self._border(sid, x / PAD_W)
            bound = sid in self.bound
            shape(pts, vgrad(pts, "", "#1a1c20" if not bound else "#16301b"),
                  border.name(), width, 0.13, "#050607")
            q = poly(pts)
            self._hits.append((sid, [q.at(i) for i in range(q.count())]))
            c = P(x + w / 2, y + h / 2)
            text = self.labels.get(sid, "")
            p.setFont(num_font)
            p.setPen(QColor("#a2a5ab" if not text else "#6c6f75"))
            if text:
                top = P(x + w / 2, y + h * 0.27)
                p.drawText(QRectF(top.x() - s * 0.4, top.y() - s * 0.12, s * 0.8, s * 0.24),
                           Qt.AlignmentFlag.AlignCenter, sid)
                p.setFont(name_font)
                p.setPen(QColor(GREEN if bound else "#b4b7bd"))
                p.drawText(QRectF(c.x() - s * 0.48, c.y() - s * 0.02, s * 0.96, s * 0.34),
                           Qt.AlignmentFlag.AlignCenter, text)
            else:
                p.drawText(QRectF(c.x() - s * 0.4, c.y() - s * 0.2, s * 0.8, s * 0.3),
                           Qt.AlignmentFlag.AlignCenter, sid)
                hint = PAD_HINT.get(sid)
                if hint:
                    hp = P(x + w / 2, y + h * 0.76)
                    p.setPen(QColor("#585b61"))
                    p.drawText(QRectF(hp.x() - s * 0.3, hp.y() - s * 0.13, s * 0.6, s * 0.26),
                               Qt.AlignmentFlag.AlignCenter, hint)


class _Panel(QWidget):
    """Fond sombre arrondi, comme les cartes de droite de Synapse."""

    def paintBackground(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#1f2226"), 1))
        p.setBrush(QColor("#101214"))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 10, 10)


class WheelPanel(_Panel):
    """Molette : défilement haut / clic / défilement bas, chaque ligne est cliquable."""

    slotClicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(150)
        self.setMouseTracking(True)
        self.labels, self.bound = {}, set()
        self.hover = None
        self._rects = {}

    def set_labels(self, labels, bound):
        self.labels, self.bound = dict(labels), set(bound)
        self.update()

    def _slot_at(self, pos):
        for sid, r in self._rects.items():
            if r.contains(pos):
                return sid
        return None

    def mouseMoveEvent(self, e):
        sid = self._slot_at(e.position())
        if sid != self.hover:
            self.hover = sid
            self.setCursor(Qt.CursorShape.PointingHandCursor if sid else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            sid = self._slot_at(e.position())
            if sid:
                self.slotClicked.emit(sid)

    def paintEvent(self, e):
        p = QPainter(self)
        self.paintBackground(p)
        W, H = self.width(), self.height()
        cx, cy = W * 0.28, H / 2
        wheel = QRectF(cx - 14, cy - 34, 28, 68)
        p.setPen(QPen(QColor("#3a3d42"), 1.5))
        g = QLinearGradient(wheel.left(), 0, wheel.right(), 0)
        g.setColorAt(0, QColor("#3a3d42"))
        g.setColorAt(0.5, QColor("#1b1d21"))
        g.setColorAt(1, QColor("#0d0e10"))
        p.setBrush(g)
        p.drawRoundedRect(wheel, 9, 9)
        p.setPen(QPen(QColor("#55585e"), 1.2))
        for i in range(1, 9):
            yy = wheel.top() + wheel.height() * i / 9
            p.drawLine(QPointF(wheel.left() + 5, yy), QPointF(wheel.right() - 5, yy))
        f = QFont()
        f.setPixelSize(15)
        p.setFont(f)
        x = W * 0.45
        self._rects = {}
        for dy, (sid, default) in zip((-46, 0, 46), PAD_WHEEL):
            r = QRectF(x - 8, cy + dy - 16, W - x - 4, 32)
            self._rects[sid] = r
            if sid == self.hover:
                p.setPen(QPen(QColor("#8a8a8a"), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 8, 8)
            p.setPen(QColor(GREEN if sid in self.bound else "#d6d8dc"))
            p.drawText(r.adjusted(8, 0, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       self.labels.get(sid) or default)


class DPadPanel(_Panel):
    """Croix du pouce : Haut / Gauche / Droite / Bas, cliquables."""

    slotClicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(300)
        self.setMouseTracking(True)
        self.labels, self.bound = {}, set()
        self.selected = None
        self.hover = None
        self._rects = {}

    def set_labels(self, labels, bound):
        self.labels, self.bound = dict(labels), set(bound)
        self.update()

    def set_selected(self, slot):
        self.selected = slot
        self.update()

    def _slot_at(self, pos):
        for sid, r in self._rects.items():
            if r.contains(pos):
                return sid
        return None

    def mouseMoveEvent(self, e):
        sid = self._slot_at(e.position())
        if sid != self.hover:
            self.hover = sid
            self.setCursor(Qt.CursorShape.PointingHandCursor if sid else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            sid = self._slot_at(e.position())
            if sid:
                self.slotClicked.emit(sid)

    def paintEvent(self, e):
        p = QPainter(self)
        self.paintBackground(p)
        W, H = self.width(), self.height()
        cx, cy = W / 2, H / 2
        # croix
        p.setPen(QPen(QColor("#34373d"), 1.5))
        p.setBrush(QColor("#17191c"))
        p.drawEllipse(QPointF(cx, cy), 56, 56)
        p.setBrush(QColor("#25282d"))
        p.drawRoundedRect(QRectF(cx - 17, cy - 50, 34, 100), 7, 7)
        p.drawRoundedRect(QRectF(cx - 50, cy - 17, 100, 34), 7, 7)
        p.setBrush(QColor("#17191c"))
        p.drawEllipse(QPointF(cx, cy), 12, 12)
        p.setPen(QColor("#6c6f75"))
        f = QFont()
        f.setPixelSize(13)
        p.setFont(f)
        for dx, dy, g in ((0, -36, "▲"), (0, 36, "▼"), (-36, 0, "◀"), (36, 0, "▶")):
            p.drawText(QRectF(cx + dx - 10, cy + dy - 9, 20, 18), Qt.AlignmentFlag.AlignCenter, g)
        # points repères
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#4a4d53"))
        for dx, dy in ((0, -78), (0, 78), (-78, 0), (78, 0)):
            p.drawEllipse(QPointF(cx + dx, cy + dy), 3, 3)
        # libellés cliquables
        f.setPixelSize(16)
        p.setFont(f)
        self._rects = {}
        for sid, (dx, dy) in {"HAUT": (0, -104), "BAS": (0, 104),
                              "GAUCHE": (-(W * 0.5 - 70), 0), "DROITE": (W * 0.5 - 70, 0)}.items():
            r = QRectF(cx + dx - 62, cy + dy - 16, 124, 32)
            self._rects[sid] = r
            if sid == self.hover or sid == self.selected:
                p.setPen(QPen(QColor(GREEN if sid == self.selected else "#8a8a8a"), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 8, 8)
            bound = sid in self.bound
            p.setPen(QColor(GREEN if bound else "#d6d8dc"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.labels.get(sid) or PAD_LABEL[sid])


class PadPanels(QWidget):
    """Colonne de droite de la page du pavé : molette puis croix directionnelle."""

    slotClicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        self.wheel = WheelPanel()
        self.dpad = DPadPanel()
        self.dpad.slotClicked.connect(self.slotClicked.emit)
        self.wheel.slotClicked.connect(self.slotClicked.emit)
        lay.addWidget(self.wheel)
        lay.addWidget(self.dpad, 1)

    def set_labels(self, labels, bound):
        self.dpad.set_labels({k: v for k, v in labels.items() if k in DIR_SLOTS}, bound)
        self.wheel.set_labels({k: v for k, v in labels.items() if k in WHEEL_NAME}, bound)

    def set_selected(self, slot):
        self.dpad.set_selected(slot)


# ---------------------------------------------------------------- enceintes Nommo ----
class SpeakerHero(Hero):
    """Deux enceintes cylindriques sur pied, base ovale à anneau lumineux."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(360)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        # câble de l'enceinte de droite
        p.setPen(QPen(QColor("#202227"), 3))
        p.drawLine(QPointF(cx + 150, cy + 80), QPointF(cx + 330, cy + 20))
        self._speaker(p, cx - 130, cy - 20, 0.86)
        self._speaker(p, cx + 80, cy + 10, 1.0)

    def _speaker(self, p, x, y, s):
        p.save()
        p.translate(x, y)
        p.scale(s, s)

        # base ovale + anneau lumineux
        base = QPainterPath()
        base.addEllipse(QRectF(-78, 96, 156, 44))
        g = QRadialGradient(QPointF(-10, 104), 90)
        g.setColorAt(0, QColor("#2a2c31"))
        g.setColorAt(1, QColor("#0b0c0e"))
        p.setPen(QPen(QColor("#2f3237"), 2))
        p.setBrush(g)
        p.drawPath(base)
        ring = QPainterPath()
        ring.addEllipse(QRectF(-68, 102, 136, 32))
        self.draw_glow_path(p, ring, QPointF(0, 118), 4)

        # pied incliné
        stem = QPainterPath()
        stem.moveTo(-15, 112)
        stem.lineTo(15, 112)
        stem.lineTo(26, 38)
        stem.lineTo(-6, 38)
        stem.closeSubpath()
        sg = QLinearGradient(-15, 0, 26, 0)
        sg.setColorAt(0, QColor("#2b2d32"))
        sg.setColorAt(1, QColor("#0e0f11"))
        p.setPen(QPen(QColor("#2a2d31"), 1.5))
        p.setBrush(sg)
        p.drawPath(stem)

        # corps cylindrique, incliné vers l'avant-gauche
        p.rotate(-10)
        body = QPainterPath()
        body.moveTo(-60, -52)
        body.lineTo(70, -50)
        body.arcTo(QRectF(50, -50, 40, 100), 90, -180)
        body.lineTo(-60, 52)
        body.closeSubpath()
        bg = QLinearGradient(0, -52, 0, 52)
        bg.setColorAt(0.0, QColor("#3b3e44"))
        bg.setColorAt(0.35, QColor("#1c1e22"))
        bg.setColorAt(1.0, QColor("#07080a"))
        p.setPen(QPen(QColor("#2a2d31"), 2))
        p.setBrush(bg)
        p.drawPath(body)
        p.setPen(QPen(QColor(255, 255, 255, 38), 2))
        p.drawLine(QPointF(-50, -44), QPointF(66, -42))

        # face avant : haut-parleur
        face = QRadialGradient(QPointF(-66, -10), 80)
        face.setColorAt(0, QColor("#2a2d32"))
        face.setColorAt(1, QColor("#0d0e10"))
        p.setPen(QPen(QColor("#3b3f45"), 2))
        p.setBrush(face)
        p.drawEllipse(QRectF(-92, -52, 64, 104))
        p.setBrush(QColor("#08090b"))
        p.setPen(QPen(QColor("#23262a"), 2))
        p.drawEllipse(QRectF(-86, -44, 52, 88))
        p.setPen(QPen(QColor("#2a2d32"), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(-80, -34, 40, 68))
        cap = QRadialGradient(QPointF(-62, -8), 22)
        cap.setColorAt(0, QColor("#2b2e33"))
        cap.setColorAt(1, QColor("#050506"))
        p.setPen(QPen(QColor("#33363b"), 1.5))
        p.setBrush(cap)
        p.drawEllipse(QRectF(-72, -16, 20, 32))
        p.restore()


# ------------------------------------------------------------- apprentissage du pavé ----
class LearnDialog(QDialog):
    """Apprend quelle touche (nom evdev) est émise par chaque position du pavé."""

    NOUN, PROMPT = "Touche", "Appuie sur cette touche du pavé…"

    def __init__(self, parent, slots, current):
        super().__init__(parent)
        self.setWindowTitle("Apprentissage des touches du pavé")
        self.setMinimumWidth(460)
        self.slots, self.map, self.i = list(slots), dict(current), 0
        self.names = dict(self.slots)
        lay = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setObjectName("cardTitle")
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.note = QLabel("Appuie sur la touche physique du pavé qui correspond à la position demandée. "
                           "Le démon de remappage est arrêté pendant l'apprentissage, puis relancé.")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        for w in (self.title, self.info, self.note):
            lay.addWidget(w)
        row = QHBoxLayout()
        for text, slot in (("Précédent", self._back), ("Passer", self._next),
                           ("Terminer", self.accept), ("Annuler", self.reject)):
            b = QPushButton(text)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # sinon Espace / Entrée activeraient le bouton
            b.clicked.connect(slot)
            row.addWidget(b)
        lay.addLayout(row)
        self._show()

    def _show(self, message=""):
        sid, label = self.slots[self.i]
        self.title.setText(f"{self.NOUN} {label}   ({self.i + 1}/{len(self.slots)})")
        cur = self.map.get(sid)
        self.info.setText(message or (self.PROMPT
                                      + (f"\nActuellement : {cur}" if cur else "")))

    def _next(self, *_):
        if self.i + 1 >= len(self.slots):
            self.accept()
        else:
            self.i += 1
            self._show()

    def _back(self, *_):
        if self.i > 0:
            self.i -= 1
            self._show()

    def keyPressEvent(self, e):
        if e.isAutoRepeat():
            return
        self._take(rc.name_of(e.nativeScanCode() - 8))    # code xkb = code evdev + 8

    def _take(self, name):
        if not name:
            return
        sid = self.slots[self.i][0]
        used = [s for s, n in self.map.items() if n == name and s != sid]
        if used:
            self._show(f"{name} est déjà utilisé(e) par « {self.names.get(used[0], used[0])} ». "
                       "Appuie sur un autre bouton.")
            return
        self.map[sid] = name
        self._next()


class MouseLearnDialog(LearnDialog):
    """Détecte les boutons latéraux de la souris en lisant directement les événements evdev
    (Qt ne distingue pas fiablement les boutons 4 à 8). Le démon doit être arrêté."""

    NOUN, PROMPT = "Bouton", "Appuie sur ce bouton de la souris…"
    IGNORE = ("BTN_LEFT", "BTN_RIGHT", "BTN_MIDDLE", "BTN_TOUCH")

    def __init__(self, parent, slots, current, patterns):
        super().__init__(parent, slots, current)
        self.setWindowTitle("Détection des boutons latéraux")
        self.note.setText("Appuie sur le bouton physique demandé (de l'avant vers l'arrière de la souris). "
                          "Le démon de remappage est arrêté pendant la détection, puis relancé.")
        self.devs = self._open(patterns)
        if not self.devs:
            self.info.setText("Aucune souris lisible : vérifie que tu es dans le groupe « input » "
                              "(déconnexion/reconnexion après l'installation).")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.timer.start(15)

    @staticmethod
    def _open(patterns):
        from evdev import InputDevice, ecodes, list_devices
        out = []
        for path in list_devices():
            try:
                dev = InputDevice(path)
            except OSError:
                continue
            keys = dev.capabilities().get(ecodes.EV_KEY, [])
            if (ecodes.BTN_LEFT in keys and not dev.name.startswith("lumen-control")
                    and any(p and p.lower() in dev.name.lower() for p in patterns)):
                out.append(dev)
            else:
                dev.close()
        return out

    def _poll(self):
        for dev in self.devs:
            try:
                events = list(dev.read())
            except (BlockingIOError, OSError):
                continue
            for ev in events:
                if ev.type == 1 and ev.value == 1:        # EV_KEY, appui
                    name = rc.name_of(ev.code)
                    if name and name.startswith("BTN_") and name not in self.IGNORE:
                        self._take(name)

    def keyPressEvent(self, e):
        pass

    def done(self, r):
        self.timer.stop()
        for dev in self.devs:
            try:
                dev.close()
            except OSError:
                pass
        self.devs = []
        super().done(r)
