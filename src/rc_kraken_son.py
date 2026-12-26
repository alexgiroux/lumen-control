"""Page « Son » du Kraken V4 Pro façon Synapse : boîtier + casque dessinés, avec deux zones cliquables.

« Volume » (la molette du boîtier) ouvre un panneau : actions par défaut, ou modes d'accès rapide (les neuf modes
que la molette fait défiler). « Changer l'égaliseur de son » (le bouton du casque) ouvre un autre panneau : gestes du
bouton, et fonction audio assignée. Les panneaux se posent par-dessus les cartes de la page, comme dans Synapse."""
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from rc_heroes import Hero
from rc_style import GREEN, MUTED, TEXT, Toggle

# Les neuf modes de la molette, dans l'ordre des neuf indicateurs de la commande « 17 01 » relevée sur Synapse.
QUICK_MODES = (
    (1, "Volume"),
    (2, "Changer l'égaliseur de son"),
    (3, "Profil haptique"),
    (4, "Intensité haptique"),
    (5, "Source d'entrée"),
    (6, "Effet local du micro"),
    (7, "Équilibre chat"),
    (8, "Luminosité de l'éclairage"),
    (9, "Luminosité de l'écran OLED"),
)
# Fonction assignée au bouton du casque.
BUTTON_FUNCS = (
    ("eq", "Changer l'égaliseur de son"),
    ("monitor", "Activer/désactiver la surveillance du micro"),
)

STYLE_SIDE = f"""
QFrame#sidepanel {{ background: #161616; border: 1px solid #3a3a3a; }}
QFrame#siderail {{ background: #0e0e0e; }}
QLabel {{ background: transparent; }}
QLabel#sidetitle {{ color: {MUTED}; font-size: 14px; }}
QLabel#sidehead {{ color: {GREEN}; font-size: 15px; letter-spacing: 1px; }}
QLabel#sidesub {{ color: {TEXT}; font-size: 12px; letter-spacing: 1px; }}
QLabel#sidehint {{ color: {MUTED}; font-size: 12px; }}
QLabel#sidebox {{ background: #111111; border: 1px solid #3a3a3a; padding: 7px; color: {TEXT}; }}
QPushButton#railbtn {{ background: transparent; border: none; border-radius: 0; font-size: 18px; padding: 14px 0;
    color: {MUTED}; }}
QPushButton#railbtn:checked {{ color: {GREEN}; background: #1b1b1b; }}
QPushButton#sideclose {{ background: transparent; border: none; font-size: 16px; padding: 4px; }}
QPushButton#saveb {{ background: {GREEN}; color: #000000; border: none; }}
QPushButton#saveb:disabled {{ background: #1f3a1a; color: #3d6b33; }}
"""


# ------------------------------------------------------------------ illustration ----
class HubHero(Hero):
    """Boîtier OLED (avec sa molette) et casque. Les deux légendes, et les points qu'elles désignent, sont cliquables."""

    clicked = pyqtSignal(str)          # "volume" ou "eq"

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(400)
        self.setMouseTracking(True)
        self.hover = None
        self.selected = None

    def set_selected(self, name):
        self.selected = name
        self.update()

    # -- géométrie : tout est relatif au centre pour suivre la largeur de la fenêtre
    def _geo(self):
        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h * 0.58
        hub = QPointF(cx - 150, cy + 36)
        knob = QPointF(hub.x() + 46, hub.y())
        cup = QPointF(cx + 150, cy - 4)
        button = QPointF(cup.x() + 34, cup.y() + 44)
        vol_label = QRectF(max(10.0, cx - 330), cy - 150, 120, 34)
        eq_label = QRectF(min(w - 270.0, cx + 230), cy - 150, 260, 34)
        return {"hub": hub, "knob": knob, "cup": cup, "button": button, "vol": vol_label, "eq": eq_label}

    def _hit(self, pos):
        g = self._geo()
        if g["vol"].contains(pos) or (pos - g["knob"]).manhattanLength() < 40:
            return "volume"
        if g["eq"].contains(pos) or (pos - g["button"]).manhattanLength() < 26:
            return "eq"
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
                self.clicked.emit(name)

    # -- dessin
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = self._geo()
        self._draw_headset(p, g["cup"])
        self._draw_hub(p, g["hub"], g["knob"])
        self._callout(p, "volume", "Volume", g["vol"], g["knob"])
        self._callout(p, "eq", "Changer l'égaliseur de son", g["eq"], g["button"])

    def _draw_hub(self, p, hub, knob):
        body = QRectF(hub.x() - 90, hub.y() - 40, 180, 80)
        grad = QLinearGradient(body.left(), body.top(), body.left(), body.bottom())
        grad.setColorAt(0.0, QColor("#2a2c31"))
        grad.setColorAt(1.0, QColor("#0c0d0f"))
        p.setPen(QPen(QColor("#33363b"), 1.5))
        p.setBrush(grad)
        p.drawRoundedRect(body, 10, 10)
        screen = QRectF(body.left() + 14, body.top() + 20, 78, 38)
        p.setPen(QPen(QColor("#23262a"), 1))
        p.setBrush(QColor("#050607"))
        p.drawRoundedRect(screen, 3, 3)
        p.setPen(QPen(QColor("#3b6b33"), 2))
        for i in range(4):                       # quelques « pixels » de texte sur l'écran
            x = screen.left() + 8 + i * 17
            p.drawLine(QPointF(x, screen.center().y() - 6), QPointF(x + 9, screen.center().y() - 6))
        rg = QRadialGradient(knob, 30)
        rg.setColorAt(0.0, QColor("#3b3e44"))
        rg.setColorAt(1.0, QColor("#0e0f11"))
        p.setPen(QPen(QColor("#4a4d53"), 2))
        p.setBrush(rg)
        p.drawEllipse(knob, 29, 29)
        p.setPen(QPen(QColor("#23262a"), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(knob, 22, 22)
        p.setPen(QPen(QColor("#70747b"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(knob.x(), knob.y() - 22), QPointF(knob.x(), knob.y() - 14))

    def _draw_headset(self, p, cup):
        band = QPainterPath()
        band.moveTo(cup.x() + 8, cup.y() - 54)
        band.cubicTo(cup.x() + 8, cup.y() - 170, cup.x() - 120, cup.y() - 170, cup.x() - 120, cup.y() - 66)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#1c1e22"), 16, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(band)
        p.setPen(QPen(QColor("#2a2d32"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(band)
        p.setPen(QPen(QColor("#4a4d53"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))      # perche du micro
        p.drawLine(QPointF(cup.x() - 36, cup.y() + 42), QPointF(cup.x() - 104, cup.y() + 84))
        p.setPen(QPen(QColor("#6a6d73"), 1.5))
        p.setBrush(QColor("#3a3d43"))
        p.drawEllipse(QPointF(cup.x() - 110, cup.y() + 88), 9, 6)                                 # capsule du micro
        rg = QRadialGradient(QPointF(cup.x() - 10, cup.y() - 14), 70)
        rg.setColorAt(0.0, QColor("#2a2d32"))
        rg.setColorAt(1.0, QColor("#0b0c0e"))
        p.setPen(QPen(QColor("#33363b"), 2))
        p.setBrush(rg)
        p.drawEllipse(cup, 52, 58)
        ring = QPainterPath()
        ring.addEllipse(cup, 38, 44)
        self.draw_glow_path(p, ring, cup, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(GREEN))
        p.drawEllipse(cup, 6, 6)

    def _callout(self, p, name, text, rect, target):
        on = self.hover == name or self.selected == name
        color = QColor(GREEN if on else "#8a8d93")
        p.setPen(QPen(color, 1.4))
        p.drawLine(QPointF(rect.center().x(), rect.bottom()), target)
        p.setBrush(color)
        p.drawEllipse(target, 4, 4)
        p.setBrush(QColor("#111111") if on else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 5, 5)
        f = QFont()
        f.setPixelSize(14)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


# --------------------------------------------------------------------- panneaux ----
class _Side(QFrame):
    """Panneau latéral : titre et croix, colonne de pages à gauche, contenu, ANNULER / ENREGISTRER."""

    saved = pyqtSignal()
    closed = pyqtSignal()

    def __init__(self, parent, title):
        super().__init__(parent)
        self.setObjectName("sidepanel")
        self.setStyleSheet(STYLE_SIDE)
        self.setFixedSize(300, 540)
        self._rail_btns = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(8, 8, 8, 8)
        t = QLabel(title)
        t.setObjectName("sidetitle")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        x = QPushButton("✕")
        x.setObjectName("sideclose")
        x.setFixedWidth(34)
        x.clicked.connect(lambda *_: self.close_panel())
        head.addSpacing(34)
        head.addWidget(t, 1)
        head.addWidget(x)
        root.addLayout(head)
        mid = QHBoxLayout()
        mid.setSpacing(0)
        self.rail = QFrame()
        self.rail.setObjectName("siderail")
        self.rail.setFixedWidth(40)
        self.rail_lay = QVBoxLayout(self.rail)
        self.rail_lay.setContentsMargins(0, 0, 0, 0)
        self.rail_lay.setSpacing(0)
        self.rail_lay.addStretch(1)
        self.stack = QStackedWidget()
        mid.addWidget(self.rail)
        mid.addWidget(self.stack, 1)
        root.addLayout(mid, 1)
        foot = QHBoxLayout()
        foot.setContentsMargins(16, 10, 16, 16)
        foot.setSpacing(8)
        self.cancel_btn = QPushButton("ANNULER")
        self.cancel_btn.clicked.connect(lambda *_: self.close_panel())
        self.save_btn = QPushButton("ENREGISTRER")
        self.save_btn.setObjectName("saveb")
        self.save_btn.clicked.connect(lambda *_: self._save())
        foot.addWidget(self.cancel_btn)
        foot.addWidget(self.save_btn)
        root.addLayout(foot)
        self.hide()

    # -- contenu
    @staticmethod
    def new_page():
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 6, 16, 0)
        lay.setSpacing(6)
        return w, lay

    @staticmethod
    def head(lay, text):
        lbl = QLabel(text)
        lbl.setObjectName("sidehead")
        lay.addWidget(lbl)

    @staticmethod
    def action(lay, when, what):
        a = QLabel(when)
        a.setObjectName("sidesub")
        b = QLabel(what)
        b.setObjectName("sidehint")
        b.setWordWrap(True)
        lay.addSpacing(8)
        lay.addWidget(a)
        lay.addWidget(b)

    def add_page(self, glyph, tip, widget):
        n = self.stack.addWidget(widget)
        b = QPushButton(glyph)
        b.setObjectName("railbtn")
        b.setCheckable(True)
        b.setToolTip(tip)
        b.clicked.connect(lambda *_, i=n: self.show_page(i))
        self._rail_btns.append(b)
        self.rail_lay.insertWidget(len(self._rail_btns) - 1, b)

    def show_page(self, n):
        self.stack.setCurrentIndex(n)
        for i, b in enumerate(self._rail_btns):
            b.setChecked(i == n)
        self.update_save()

    # -- à définir par les panneaux
    def update_save(self):
        self.save_btn.setEnabled(True)

    def on_save(self):
        pass

    def _save(self):
        self.on_save()
        self.saved.emit()
        self.close_panel()

    def close_panel(self):
        was_open = self.isVisible()
        self.hide()
        if was_open:
            self.closed.emit()


class VolumePanel(_Side):
    """Page 1 : actions par défaut de la molette. Page 2 : modes d'accès rapide (un clic de molette les fait défiler)."""

    def __init__(self, parent):
        super().__init__(parent, "Volume")
        self.base = {1}
        self.result = {1}
        self.toggles = {}
        # par défaut : volume seul
        d, dl = self.new_page()
        self.head(dl, "PAR DÉFAUT")
        box = QLabel("Volume")
        box.setObjectName("sidebox")
        box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dl.addWidget(box)
        self.action(dl, "↻  DANS LE SENS HORAIRE", "Volume +")
        self.action(dl, "↺  DANS LE SENS ANTIHORAIRE", "Volume -")
        self.action(dl, "◉  PRESSION SIMPLE", "Couper/Rétablir le son")
        dl.addStretch(1)
        # modes d'accès rapide
        c, cl = self.new_page()
        self.head(cl, "BOUTON DE COMMANDE")
        sub = QLabel("MODES ACCÈS RAPIDE")
        sub.setObjectName("sidesub")
        cl.addWidget(sub)
        for num, label in QUICK_MODES:
            row = QHBoxLayout()
            lbl = QLabel(label)
            lbl.setWordWrap(True)
            t = Toggle(False)
            t.toggled.connect(lambda *_: self.update_save())
            self.toggles[num] = t
            row.addWidget(lbl, 1)
            row.addWidget(t)
            cl.addLayout(row)
        hint = QLabel("Un clic sur la molette fait défiler les modes actifs. Avec le volume seul, il coupe le son.")
        hint.setObjectName("sidehint")
        hint.setWordWrap(True)
        cl.addWidget(hint)
        cl.addStretch(1)
        self.add_page("↻", "Par défaut", d)
        self.add_page("◉", "Bouton de commande", c)

    def chosen(self):
        if self.stack.currentIndex() == 0:
            return {1}
        return {n for n, t in self.toggles.items() if t.isChecked()}

    def open_with(self, active):
        self.base = {int(n) for n in active} or {1}
        for n, t in self.toggles.items():
            t.blockSignals(True)
            t.setChecked(n in self.base)
            t.blockSignals(False)
        self.show()
        self.raise_()
        self.show_page(0 if self.base == {1} else 1)

    def update_save(self):
        c = self.chosen()
        self.save_btn.setEnabled(bool(c) and c != self.base)

    def on_save(self):
        self.result = self.chosen()


class EqPanel(_Side):
    """Page 1 : gestes du bouton du casque. Page 2 : fonction audio assignée au bouton."""

    def __init__(self, parent):
        super().__init__(parent, "Changer l'égaliseur de son")
        self.base = "eq"
        self.result = "eq"
        d, dl = self.new_page()
        self.head(dl, "PAR DÉFAUT")
        box = QLabel("Changer l'égaliseur de son")
        box.setObjectName("sidebox")
        box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.setWordWrap(True)
        dl.addWidget(box)
        self.action(dl, "DOUBLE PRESSION", "Passer d'une source audio à l'autre : 2,4 GHz > Bluetooth > Sources mixtes.")
        self.action(dl, "MAINTENIR APPUYÉ (2 SEC.)",
                    "Activer ou désactiver le mode Gaming Bluetooth (audio à faible latence).")
        self.action(dl, "MAINTENIR APPUYÉ (5 SEC.)", "Activer le mode synchronisation.")
        dl.addStretch(1)
        f, fl = self.new_page()
        self.head(fl, "FONCTION AUDIO")
        self.combo = QComboBox()
        for key, label in BUTTON_FUNCS:
            self.combo.addItem(label, key)
        self.combo.activated.connect(lambda *_: self.update_save())
        fl.addWidget(self.combo)
        hint = QLabel("Le choix est gardé dans l'application. L'envoi de cette fonction au casque n'est pas "
                      "encore géré : le casque garde sa fonction actuelle.")
        hint.setObjectName("sidehint")
        hint.setWordWrap(True)
        fl.addSpacing(8)
        fl.addWidget(hint)
        fl.addStretch(1)
        self.add_page("↻", "Par défaut", d)
        self.add_page("♪", "Fonction audio", f)

    def chosen(self):
        if self.stack.currentIndex() == 0:
            return "eq"
        return self.combo.currentData() or "eq"

    def open_with(self, func):
        self.base = func if func in dict(BUTTON_FUNCS) else "eq"
        i = self.combo.findData(self.base)
        self.combo.setCurrentIndex(i if i >= 0 else 0)
        self.show()
        self.raise_()
        self.show_page(0 if self.base == "eq" else 1)

    def update_save(self):
        self.save_btn.setEnabled(self.chosen() != self.base)

    def on_save(self):
        self.result = self.chosen()
