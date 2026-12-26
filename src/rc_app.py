"""Fenêtre principale façon Synapse 4 : onglets d'appareils, profils, pages
Personnaliser / Performances / Éclairage / Alimentation / Son.

S'appuie sur rc_style (thème), rc_heroes (clavier, souris, illustrations),
rc_backend (OpenRazer) et rc_remap_ui (profils, macros, dialogues)."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QGraphicsOpacityEffect, QColorDialog, QComboBox, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QSpinBox, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

import rc_backend as hw
import rc_common as rc
import rc_hyperflux as hf
import rc_kraken as kr
import rc_kraken_home as kh
import rc_kraken_son as ks
import rc_kraken_eq as keq
import rc_kraken_haptic as khp
from rc_kraken_tiles import HomeTiles
import rc_kraken_sysinfo as ksi
import rc_kraken_audiometre as kam
import rc_kraken_media as kmed
import rc_kraken_slides as kslides
import rc_kraken_emojisend as kemosend
import rc_kraken_banner as kban
from rc_kraken_bannerdlg import BannerDialog
from rc_kraken_progress import ProgressDialog
import rc_kraken_sysmon as ksm
import rc_kraken_langue as kl
import rc_i18n as ril
import rc_style as st
from rc_apps import GamesPage, pick_app_profile
from rc_art import (DIR_SLOTS, PAD_LABEL, PAD_SLOTS, WHEEL_NAME, KeypadView, LearnDialog, MouseLearnDialog,
                    PadPanels, SpeakerHero)
from rc_heroes import GenericHero, KeyboardView, MouseView
from rc_style import Card, GreenSlider, badge_icon, device_icon

try:
    import rc_remap_ui as ui          # nécessite python-evdev
    REMAP_ERROR = None
except ImportError as exc:
    ui = None
    REMAP_ERROR = str(exc)

KIND_ORDER = ["keyboard", "mouse", "keypad", "mousemat", "headset", "speaker", "base", "generic"]
KIND_LABEL = {"keyboard": "Clavier", "mouse": "Souris", "keypad": "Pavé de touches",
              "mousemat": "Tapis de souris", "headset": "Casque", "speaker": "Enceintes",
              "base": "Base de casque", "generic": "Accessoire"}
ICON_KIND = {}     # icônes d'appareil : voir rc_style.GLYPHS
LEFT_BUTTONS = [("BTN_LEFT", "Clic gauche (verrouillé)"), ("BTN_MIDDLE", "Clic de défilement"),
                ("HW_TILT_L", "Répéter Défiler vers la gauche")]
LEFT_END = [("HW_PROFILE", "Profil suivant")]
# actions que la souris gère elle-même (ou que l'application ne sait pas encore assigner) : affichées, non modifiables
HW_INFO = {"HW_TILT_L": "L'inclinaison de la molette n'est pas encore assignable sous Linux.",
           "HW_TILT_R": "L'inclinaison de la molette n'est pas encore assignable sous Linux.",
           "HW_WHEEL_UP": "La rotation de la molette n'est pas encore assignable sur la souris.",
           "HW_WHEEL_DOWN": "La rotation de la molette n'est pas encore assignable sur la souris.",
           "HW_PROFILE": "« Profil suivant » est géré par la souris elle-même.",
           "HW_SCROLLMODE": "« Changer le mode défilement » est géré par la souris elle-même.",
           "HW_DPI": "« Défiler niveaux de sensibilité » est géré par la souris elle-même."}
# boutons latéraux, de l'avant vers l'arrière de la souris : (position, libellé, bouton évdev par défaut)
MOUSE_SIDE = [("S1", "Embrayage De Sensibilité", "BTN_TASK"), ("S2", "Bouton 5 De La Souris", "BTN_EXTRA"),
              ("S3", "Bouton 4 De La Souris", "BTN_SIDE")]
RIGHT_BUTTONS = [("BTN_RIGHT", "Clic droit"), ("HW_WHEEL_UP", "Défiler vers le haut"),
                 ("HW_TILT_R", "Répéter Défiler vers la droite"), ("HW_WHEEL_DOWN", "Défiler vers le bas"),
                 ("HW_SCROLLMODE", "Changer le mode défilement"), ("HW_DPI", "Défiler Niveaux De Sensibilité")]

EXTRA_QSS = """
QFrame#subbar { background: #222222; border-bottom: 1px solid #000000; }
QWidget#capsule { background: #111111; border: 1px solid #555555; border-radius: 22px; }
QWidget#capsule QPushButton#pill { padding: 8px 28px; border-radius: 18px; font-size: 15px; letter-spacing: 0; }
QComboBox#profile { min-width: 320px; }
QComboBox::down-arrow { image: url(%ARROW%); width: 12px; height: 12px; }
QProgressBar { background: #232323; border: none; border-radius: 5px; max-height: 10px; min-height: 10px; }
QProgressBar::chunk { background: #44d62c; border-radius: 5px; }
QPushButton#swatch { border: 2px solid #666; min-width: 130px; }
QPushButton#primary { background: #44d62c; color: #000; border: none; font-weight: bold; padding: 9px 18px; }
QPushButton#primary:hover { background: #5be843; }
"""


# ------------------------------------------------------------------ utilitaires ----
def safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def kind_of(dev):
    n = dev.name.lower()
    if "nommo" in n:
        return "speaker"
    if "base station" in n:
        return "base"
    if "tartarus" in n:
        return "keypad"
    t = safe(lambda: dev.type, "")
    return t if t in ("keyboard", "mouse", "keypad", "mousemat", "headset") else "generic"


def battery(dev):
    """(niveau %, en charge) ou None."""
    try:
        if dev.has("battery"):
            return int(dev.battery_level), bool(dev.is_charging)
    except Exception:
        pass
    return None


def has_fx(dev, cap):
    return bool(safe(lambda: dev.fx.has(cap), False))


def note(text):
    lbl = QLabel(text)
    lbl.setObjectName("muted")
    lbl.setWordWrap(True)
    return lbl


def centered(widget, max_width=1000):
    holder = QWidget()
    h = QHBoxLayout(holder)
    h.setContentsMargins(30, 0, 30, 0)
    h.setSpacing(0)
    widget.setMaximumWidth(max_width)
    h.addStretch(1)
    h.addWidget(widget, 1000)
    h.addStretch(1)
    return holder


def _arrow_png():
    d = rc.CONFIG_DIR / "assets"
    try:
        d.mkdir(parents=True, exist_ok=True)
        path = d / "arrow.png"
        pm = QPixmap(24, 24)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#dddddd"), 2.4, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        path_ = QPainterPath()
        path_.moveTo(6, 9)
        path_.lineTo(12, 15)
        path_.lineTo(18, 9)
        p.drawPath(path_)
        p.end()
        pm.save(str(path))
        return path.as_posix()
    except OSError:
        return ""


def _check_png():
    """Coche noire pour les cases cochées (les cases vertes restent lisibles)."""
    d = rc.CONFIG_DIR / "assets"
    try:
        d.mkdir(parents=True, exist_ok=True)
        path = d / "check.png"
        pm = QPixmap(36, 36)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#000000"), 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        path_ = QPainterPath()
        path_.moveTo(9, 19)
        path_.lineTo(15, 25)
        path_.lineTo(27, 11)
        p.drawPath(path_)
        p.end()
        pm.save(str(path))
        return path.as_posix()
    except OSError:
        return ""


def apply_theme(app):
    app.setStyle("Fusion")
    pal = QPalette()
    for role, col in ((QPalette.ColorRole.Window, st.BG), (QPalette.ColorRole.WindowText, st.TEXT),
                      (QPalette.ColorRole.Base, "#181818"), (QPalette.ColorRole.AlternateBase, "#141414"),
                      (QPalette.ColorRole.Text, st.TEXT), (QPalette.ColorRole.Button, "#2a2a2a"),
                      (QPalette.ColorRole.ButtonText, st.TEXT), (QPalette.ColorRole.Highlight, "#1f5f14"),
                      (QPalette.ColorRole.HighlightedText, "#ffffff"),
                      (QPalette.ColorRole.ToolTipBase, st.PANEL), (QPalette.ColorRole.ToolTipText, st.TEXT)):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    arrow = _arrow_png()
    extra = EXTRA_QSS.replace("%ARROW%", arrow) if arrow else EXTRA_QSS.replace(
        "QComboBox::down-arrow { image: url(%ARROW%); width: 12px; height: 12px; }", "")
    check = _check_png()
    if check:
        extra += "QCheckBox::indicator:checked { image: url(%s); }\n" % check
    app.setStyleSheet(st.STYLE + extra)


# ------------------------------------------------------------------------ audio ----
def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def audio_get():
    """(volume %, muet) de la sortie audio par défaut, ou None."""
    if shutil.which("wpctl"):
        out = _run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
        m = re.search(r"([\d.]+)", out)
        if m:
            return round(float(m.group(1)) * 100), "MUTED" in out
    if shutil.which("pactl"):
        m = re.search(r"(\d+)%", _run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"]))
        if m:
            return int(m.group(1)), "yes" in _run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])
    return None


def audio_set(vol):
    if shutil.which("wpctl"):
        _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{vol / 100:.2f}"])
    elif shutil.which("pactl"):
        _run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{vol}%"])


def audio_mute(mute):
    if shutil.which("wpctl"):
        _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if mute else "0"])
    elif shutil.which("pactl"):
        _run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if mute else "0"])


def mic_get():
    """(volume %, muet) du micro par défaut, ou None."""
    if shutil.which("wpctl"):
        out = _run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"])
        m = re.search(r"([\d.]+)", out)
        if m:
            return round(float(m.group(1)) * 100), "MUTED" in out
    return None


def mic_set(vol=None, mute=None):
    if not shutil.which("wpctl"):
        return
    if vol is not None:
        _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", f"{vol / 100:.2f}"])
    if mute is not None:
        _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1" if mute else "0"])


# ------------------------------------------------------------------------ démon ----
def start_daemon():
    script = Path(__file__).with_name("lumen_remap.py")
    rc.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    log = open(rc.CONFIG_DIR / "daemon.log", "ab")
    subprocess.Popen([sys.executable, str(script)], stdin=subprocess.DEVNULL,
                     stdout=log, stderr=log, start_new_session=True)


def stop_daemon():
    s = ui.daemon_status() if ui else None
    if s:
        os.kill(s["pid"], signal.SIGTERM)


# --------------------------------------------------------------- widgets maison ----
class Pills(QWidget):
    """Rangée de pastilles exclusives (ou capsule « Standard / Hypershift »)."""

    changed = pyqtSignal(int)

    def __init__(self, labels, capsule=False, current=0):
        super().__init__()
        if capsule:
            self.setObjectName("capsule")
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        m = 4 if capsule else 0
        lay.setContentsMargins(m, m, m, m)
        lay.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons = []
        for i, text in enumerate(labels):
            b = QPushButton(text)
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.group.addButton(b, i)
            lay.addWidget(b)
            self.buttons.append(b)
        self.group.idClicked.connect(self.changed.emit)
        if self.buttons:
            self.buttons[min(current, len(self.buttons) - 1)].setChecked(True)

    def set_current(self, i):
        if 0 <= i < len(self.buttons):
            self.buttons[i].setChecked(True)

    def current(self):
        return self.group.checkedId()


class TabStrip(QWidget):
    """Barre d'onglets noire : « Synapse » fixe, puis le reste défilable avec ‹ ›."""

    changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("topbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(58)
        self.buttons, self.order, self.scrolled = {}, [], set()
        self.current_key = None
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 0, 8, 0)
        h.setSpacing(0)
        self.fixed = QHBoxLayout()
        self.fixed.setSpacing(0)
        h.addLayout(self.fixed)
        self.left = self._arrow("‹", -300)
        h.addWidget(self.left)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.viewport().setAutoFillBackground(False)
        inner = QWidget()
        self.inner = QHBoxLayout(inner)
        self.inner.setContentsMargins(0, 0, 0, 0)
        self.inner.setSpacing(2)
        self.inner.addStretch(1)
        self.area.setWidget(inner)
        h.addWidget(self.area, 1)
        self.right = self._arrow("›", 300)
        h.addWidget(self.right)

    def _arrow(self, glyph, dx):
        b = QToolButton()
        b.setObjectName("arrow")
        b.setText(glyph)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda *_: self._scroll(dx))
        return b

    def _scroll(self, dx):
        bar = self.area.horizontalScrollBar()
        bar.setValue(bar.value() + dx)

    def wheelEvent(self, e):
        self._scroll(-e.angleDelta().y() or -e.angleDelta().x())

    def add_tab(self, key, text, icon, fixed=False):
        b = QToolButton()
        b.setObjectName("tab")
        b.setText(text.upper())
        b.setIcon(icon)
        b.setIconSize(QSize(26, 26))
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        b.setCheckable(True)
        b.setAutoExclusive(True)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFixedHeight(46)
        b.clicked.connect(lambda *_, k=key: self.select(k))
        self.buttons[key] = b
        self.order.append(key)
        if fixed:
            self.fixed.addWidget(b)
        else:
            self.inner.insertWidget(self.inner.count() - 1, b)
            self.scrolled.add(key)

    def clear_prefix(self, prefix):
        for key in [k for k in self.buttons if k.startswith(prefix)]:
            b = self.buttons.pop(key)
            self.inner.removeWidget(b)
            b.deleteLater()
            self.order.remove(key)
            self.scrolled.discard(key)

    def set_current(self, key):
        b = self.buttons.get(key)
        if b:
            b.setChecked(True)
            self.current_key = key
            if key in self.scrolled:
                self.area.ensureWidgetVisible(b)

    def select(self, key):
        self.set_current(key)
        self.changed.emit(key)

    def step(self, d):
        if self.current_key in self.order:
            i = self.order.index(self.current_key) + d
            if 0 <= i < len(self.order):
                self.select(self.order[i])


class Page(QScrollArea):
    """Page défilante : une illustration pleine largeur, puis des cartes centrées."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.setWidget(inner)
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(0, 0, 0, 30)
        self.lay.setSpacing(18)

    def add_card(self, card, max_width=1000):
        self.lay.addWidget(centered(card, max_width))

    def finish(self):
        self.lay.addStretch(1)


def hero_for(kind, interactive=False):
    if kind == "keyboard":
        h = KeyboardView()
        h.set_interactive(interactive)
        return h
    if kind == "keypad":
        h = KeypadView()
        h.set_interactive(interactive)
        return h
    if kind == "mouse":
        return MouseView()
    if kind == "speaker":
        return SpeakerHero()
    return GenericHero(kind)


# ------------------------------------------------------------- Personnaliser ----
class CustomizePage(Page):
    """Clavier / souris cliquables : assignations du profil courant, couches Standard et Hypershift."""

    def __init__(self, kind, store, glow_from=None):
        super().__init__()
        self.kind, self.store = kind, store
        self.layer = "bindings"
        self.view = hero_for(kind, interactive=True)
        if glow_from:
            self.view.set_glow(*glow_from)
        if kind == "keyboard":
            self.view.keyClicked.connect(self.edit)
        elif kind == "mouse":
            self.view.buttonClicked.connect(self._mouse_clicked)
        else:
            self.view.slotClicked.connect(self.edit_pad)
        if kind == "keypad":     # pavé à gauche, molette et croix directionnelle à droite (comme Synapse)
            self.panels = PadPanels()
            self.panels.slotClicked.connect(self.edit_pad)
            row0 = QHBoxLayout()
            row0.setContentsMargins(28, 8, 28, 0)
            row0.setSpacing(22)
            from rc_pad_list import PadList
            self.side_list = PadList()               # liste des boutons : s'ouvre à gauche avec le bouton à côté de Standard
            self.side_list.slotClicked.connect(self.edit_pad)
            self.side_list.setVisible(False)
            row0.addWidget(self.side_list, 0)
            row0.addWidget(self.view, 6)
            row0.addWidget(self.panels, 4)
            self.lay.addLayout(row0)
        elif kind == "keyboard":
            from rc_pad_list import BindList
            self.side_list = BindList()
            self.side_list.slotClicked.connect(self.edit)
            self.side_list.setVisible(False)
            self.view.set_extras(True)               # roulette de volume + touche multimédia dessinées sur le clavier
            self.view.keyClicked.disconnect(self.edit)
            self.view.keyClicked.connect(self._kb_clicked)
            row0 = QHBoxLayout()
            row0.setContentsMargins(28, 8, 28, 0)
            row0.setSpacing(22)
            row0.addWidget(self.side_list, 0)
            row0.addWidget(self.view, 1)
            self.lay.addLayout(row0)
        else:
            self.lay.addWidget(self.view)

        self.layer_bar = Pills(["Standard", "Hypershift"], capsule=True)
        self.layer_bar.changed.connect(self._layer_changed)
        row = QHBoxLayout()
        row.addStretch(1)
        if kind in ("keypad", "keyboard"):
            self.list_btn = QToolButton()
            self.list_btn.setText("◧")
            self.list_btn.setCheckable(True)
            self.list_btn.setToolTip("Afficher la liste des boutons")
            self.list_btn.setStyleSheet("QToolButton{font-size:18px;color:#44d62c;border:2px solid #44d62c;border-radius:16px;"
                                        "padding:2px 10px;} QToolButton:checked{background:#0d3b0d;}")
            self.list_btn.toggled.connect(self.side_list.setVisible)
            row.addWidget(self.list_btn)
        row.addWidget(self.layer_bar)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.hint = note("")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.lay.addWidget(centered(self.hint))

        self.hs_card = Card("Touche Hypershift")
        r = QHBoxLayout()
        if kind == "keypad":
            self.hs_pick = QComboBox()
            self.hs_pick.addItem("(aucune)", "")
            for sid, label in PAD_SLOTS:
                self.hs_pick.addItem(f"Touche {label}", sid)
            cur = self._pad_slot_of(store.cfg.get("keypad_hypershift_key"))
            self.hs_pick.setCurrentIndex(max(self.hs_pick.findData(cur), 0))
        else:
            self.hs_pick = ui.KeyPicker(self, mouse=True)
            self.hs_pick.set_value(store.cfg.get("hypershift_key", "KEY_CAPSLOCK"))
        r.addWidget(self.hs_pick, 1)
        b = QPushButton("Définir")
        b.clicked.connect(self._set_hs_pad if kind == "keypad" else self._set_hs_key)
        r.addWidget(b)
        self.hs_card.body.addLayout(r)
        self.hs_card.body.addWidget(note(
            "Maintiens cette touche pour utiliser la couche Hypershift. Elle n'est interceptée que si "
            "la couche contient au moins une assignation."))
        self.add_card(self.hs_card)

        if kind == "mouse":
            self.side_card = Card("Boutons latéraux")
            self.side_card.body.addWidget(note(
                "Ta souris a trois boutons sur le côté. Si un bouton ne correspond pas au bon dessin, "
                "clique « Détecter » puis appuie sur chaque bouton, de l'avant vers l'arrière. Un bouton qui "
                "ne réagit pas à la détection n'envoie aucun événement (par ex. l'embrayage de sensibilité, "
                "géré par la souris) : il ne peut pas être remappé ici."))
            bd = QPushButton("Détecter les boutons latéraux")
            bd.setObjectName("primary")
            bd.clicked.connect(lambda *_: self._detect_mouse())
            br = QPushButton("Valeurs par défaut")
            br.clicked.connect(lambda *_: self._reset_mouse())
            rowm = QHBoxLayout()
            rowm.addWidget(bd)
            rowm.addWidget(br)
            rowm.addStretch(1)
            self.side_card.body.addLayout(rowm)
            self.side_card.body.addWidget(note(
                "Embrayage de sensibilité : la souris le gère elle-même ; pour lui assigner une touche, "
                "indique ici le DPI de l'embrayage (celui réglé dans Synapse, 400 par défaut)."))
            rowc = QHBoxLayout()
            rowc.addWidget(QLabel("DPI de l'embrayage"))
            self.clutch_spin = QSpinBox()
            self.clutch_spin.setRange(100, 30000)
            self.clutch_spin.setSingleStep(50)
            self.clutch_spin.setValue(int(store.cfg.get("clutch_dpi", 400) or 400))
            self.clutch_spin.editingFinished.connect(self._clutch_dpi)
            rowc.addWidget(self.clutch_spin)
            rowc.addStretch(1)
            self.side_card.body.addLayout(rowc)
            self.add_card(self.side_card)
        if kind == "keyboard":
            self.game_card = Card("Mode gaming", toggle=bool(store.cfg.get("gaming_mode")))
            self.game_card.toggle.toggled.connect(self._gaming)
            self.game_card.body.addWidget(note("Lorsque le mode Gaming est activé :"))
            self.game_opts = {}
            for key, label, default, works in (("gaming_win", "Désactiver la touche Windows", True, True),
                                               ("gaming_menu", "Désactiver la touche Menu", True, True),
                                               ("gaming_alttab", "Désactiver Alt + Tab", False, False),
                                               ("gaming_altf4", "Désactiver Alt + F4", False, False)):
                cb = QCheckBox(label)
                cb.setChecked(bool(store.cfg.get(key, default)))
                cb.setEnabled(works)
                if not works:
                    cb.setToolTip("Pas encore disponible sous Linux.")
                cb.toggled.connect(lambda on, k=key: self._gaming_opt(k, on))
                self.game_card.body.addWidget(cb)
                self.game_opts[key] = cb
            self.game_card.body.addWidget(note("Alt + Tab et Alt + F4 ne sont pas encore disponibles."))
            self.add_card(self.game_card)
        if kind == "keypad":
            self.pad_card = Card("Pavé Tartarus")
            self.pad_card.body.addWidget(note(
                "Le pavé envoie des touches normales : l'application doit savoir laquelle correspond à "
                "chaque position. Clique une position pour l'apprendre, ou apprends-les toutes d'un coup."))
            row2 = QHBoxLayout()
            b1 = QPushButton("Apprendre toutes les touches")
            b1.setObjectName("primary")
            b1.clicked.connect(lambda *_: self._learn(PAD_SLOTS))
            b2 = QPushButton("Oublier l'apprentissage")
            b2.clicked.connect(lambda *_: self._forget())
            row2.addWidget(b1)
            row2.addWidget(b2)
            row2.addStretch(1)
            self.pad_card.body.addLayout(row2)
            self.pad_card.body.addWidget(note("La molette (défilement et clic) se règle dans le panneau de droite ; ces actions n'ont pas besoin d'apprentissage."))
            self.add_card(self.pad_card)
        self.finish()
        store.changed.connect(lambda *_: self.refresh())
        store.switched.connect(self.refresh)
        self._layer_changed(0)

    def _binds(self):
        prof = self.store.cfg["profiles"].get(self.store.current)
        if prof is None:
            return {}
        if self.kind == "keypad":        # le pavé a ses propres tables, distinctes de celles du clavier
            return prof.setdefault("pad", {}).setdefault(self.layer, {})
        return prof.setdefault(self.layer, {})

    def _layer_changed(self, i):
        self.layer = "bindings" if i == 0 else "hypershift"
        self.hs_card.setVisible(i == 1)
        self.refresh()

    def refresh(self):
        b = self._binds()
        hs = self.layer == "hypershift"
        tips = {"keyboard": "Clique sur une touche pour la reprogrammer ; contour vert = assignée.",
                "keypad": "Clique sur une touche du pavé pour la reprogrammer (la première fois, appuie sur "
                          "la touche physique pour que l'application l'apprenne) ; contour vert = assignée.",
                "mouse": "Clique sur un bouton pour le reprogrammer. Molette, inclinaison, DPI et profil "
                         "sont gérés par la souris elle-même."}
        self.hint.setText(f"Profil « {self.store.current} » — couche {'Hypershift' if hs else 'Standard'}. "
                          + tips.get(self.kind, ""))
        if self.kind == "keyboard":
            ext = {"ROLLER": ("KEY_VOLUMEUP", "KEY_MUTE", "KEY_VOLUMEDOWN"),
                   "MEDIA_KEY": ("KEY_PLAYPAUSE", "KEY_NEXTSONG", "KEY_PREVIOUSSONG")}
            self.view.set_bound(set(b) | {k for k, names in ext.items() if any(n in b for n in names)})
            self.side_list.set_items([(n, ui.short(v)) for n, v in sorted(b.items())])
            self.view.set_selected(self.store.cfg.get("hypershift_key") if hs else None)
        elif self.kind == "keypad":
            kmap = self.store.cfg.get("keypad_map", {})
            labels, bound = {}, set()
            for sid, _ in PAD_SLOTS:
                name = kmap.get(sid)
                if name in b:
                    bound.add(sid)
                    labels[sid] = ui.short(b[name])
                elif name and sid not in DIR_SLOTS:       # les directions gardent leur nom français
                    labels[sid] = name.replace("KEY_", "").lower()
            for sid, name in WHEEL_NAME.items():          # molette : noms fixes, sans apprentissage
                if name in b:
                    bound.add(sid)
                    labels[sid] = ui.short(b[name])
            sel = self._pad_slot_of(self.store.cfg.get("keypad_hypershift_key")) if hs else None
            for w in (self.view, self.panels, self.side_list):
                w.set_labels(labels, bound)
                w.set_selected(sel)
        else:
            def entry(item):
                name, label = item
                return (name, label, ui.short(b[name]) if name in b else "")
            mb = self.store.cfg.get("mouse_buttons", {})
            left = LEFT_BUTTONS + [(mb.get(sid) or default, label) for sid, label, default in MOUSE_SIDE] + LEFT_END
            self.view.set_entries([entry(x) for x in left], [entry(x) for x in RIGHT_BUTTONS])

    KB_EXTRA = {"ROLLER": [("KEY_VOLUMEUP", "Volume +"), ("KEY_MUTE", "Volume Muet"), ("KEY_VOLUMEDOWN", "Volume -")],
                "MEDIA_KEY": [("KEY_PLAYPAUSE", "Lecture/Pause"), ("KEY_NEXTSONG", "Titre Suivant"),
                              ("KEY_PREVIOUSSONG", "Titre Précédent")]}

    def _kb_clicked(self, name):
        """Roulette / touche multimédia : liste des trois actions ; les autres touches s'éditent directement."""
        acts = self.KB_EXTRA.get(name)
        if not acts:
            return self.edit(name)
        from PyQt6.QtGui import QCursor
        b = self._binds()
        menu = QMenu(self)
        for evname, label in acts:
            txt = label + ("  →  " + ui.short(b[evname]) if evname in b else "")
            menu.addAction(txt).triggered.connect(lambda _c=False, n=evname: self.edit(n))
        menu.exec(QCursor.pos())

    def _mouse_clicked(self, name):
        if name in HW_INFO:
            return QMessageBox.information(self, "Bouton", HW_INFO[name])
        if name in rc.LOCKED:
            return QMessageBox.information(self, "Clic gauche", "Le clic gauche ne peut pas être modifié, "
                                           "pour éviter de perdre le clic par erreur.")
        self.edit(name)

    def edit(self, name):
        if name in rc.LOCKED:
            return
        binds = self._binds()
        d = ui.BindingDialog(self, self.store.cfg["macros"], name, binds.get(name))
        if not d.exec():
            return
        if d.removed:
            binds.pop(name, None)
        elif d.result_binding:
            src, b = d.result_binding
            if src != name:
                binds.pop(name, None)
            binds[src] = b
        else:
            return
        self.store.save(self)
        self.refresh()

    def _set_hs_key(self):
        k = self.hs_pick.value()
        if not k:
            return QMessageBox.warning(self, "Hypershift", "Touche invalide.")
        self.store.cfg["hypershift_key"] = k
        self.store.save(self)
        self.refresh()

    def _gaming_opt(self, key, on):
        self.store.cfg[key] = bool(on)
        self.store.save(self)

    def _gaming(self, on):
        self.store.cfg["gaming_mode"] = bool(on)
        self.store.save(self)

    # -- pavé (Tartarus)
    def _pad_slot_of(self, name):
        """Position du pavé qui émet la touche `name` (ou "")."""
        if name:
            for sid, n in self.store.cfg.get("keypad_map", {}).items():
                if n == name:
                    return sid
        return ""

    def _set_hs_pad(self):
        sid = self.hs_pick.currentData()
        name = self.store.cfg.get("keypad_map", {}).get(sid) if sid else ""
        if sid and not name:
            return QMessageBox.warning(self, "Hypershift", "Apprends d'abord cette touche du pavé.")
        self.store.cfg["keypad_hypershift_key"] = name or ""
        self.store.save(self)
        self.refresh()

    def edit_pad(self, sid):
        if sid in WHEEL_NAME:
            return self.edit(WHEEL_NAME[sid])
        name = self.store.cfg.get("keypad_map", {}).get(sid)
        if not name:
            if not self._learn([(sid, PAD_LABEL.get(sid, sid))]):
                return
            name = self.store.cfg.get("keypad_map", {}).get(sid)
            if not name:
                return
        self.edit(name)

    def _run_dialog(self, make):
        """Affiche un dialogue d'apprentissage ; le démon est arrêté pendant ce temps (il capturerait
        les événements ou réécrirait les touches déjà assignées), puis relancé."""
        was_running = ui.daemon_status() is not None
        if was_running:
            stop_daemon()
            time.sleep(0.8)
        d = make()
        ok = d.exec()
        if was_running:
            start_daemon()
        return d if ok else None

    def _learn(self, slots):
        d = self._run_dialog(lambda: LearnDialog(self, slots, self.store.cfg.get("keypad_map", {})))
        if d:
            self.store.cfg["keypad_map"] = dict(d.map)
            self.store.save(self)
            self.refresh()
        return bool(d)

    def _detect_mouse(self):
        pats = self.store.cfg.get("devices", ["razer"])
        d = self._run_dialog(lambda: MouseLearnDialog(self, [(sid, label) for sid, label, _ in MOUSE_SIDE],
                                                      {}, pats))
        if d:
            self.store.cfg["mouse_buttons"] = dict(d.map)
            self.store.save(self)
            self.refresh()

    def _clutch_dpi(self):
        self.store.cfg["clutch_dpi"] = int(self.clutch_spin.value())
        self.store.save(self)

    def _reset_mouse(self):
        self.store.cfg["mouse_buttons"] = {}
        self.store.save(self)
        self.refresh()

    def _forget(self):
        if QMessageBox.question(self, "Pavé", "Oublier les touches apprises du pavé ?") \
                != QMessageBox.StandardButton.Yes:
            return
        self.store.cfg["keypad_map"] = dict(rc.FACTORY_KEYPAD)      # retour à la disposition d'usine
        self.store.cfg["keypad_hypershift_key"] = ""
        self.store.save(self)
        self.refresh()


# ------------------------------------------------------------------ Éclairage ----
class LightingPage(Page):
    def __init__(self, dev, kind, stt, save, on_sync):
        super().__init__()
        self.dev, self.stt, self.save, self.on_sync = dev, stt, save, on_sync
        self.hero = hero_for(kind)
        self.lay.addWidget(self.hero)
        self._last = int(stt.get("brightness") or 100) or 100
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._push_brightness)
        self.avail = {}
        shown = False

        if safe(lambda: dev.has("brightness"), False):
            shown = True
            val = int(stt.get("brightness") or 0)
            self.bright_card = Card("Luminosité", toggle=val > 0)
            self.slider = GreenSlider(0, 100, val)
            self.slider.valueChanged.connect(self._bright)
            self.bright_card.toggle.toggled.connect(self._bright_toggle)
            self.bright_card.body.addWidget(self.slider)
            self.add_card(self.bright_card)

        avail = [(i, label, c, d) for (i, label, c, d) in hw.EFFECTS
                 if has_fx(dev, hw.FX_CAP.get(i, i))]
        if avail:
            shown = True
            self.avail = {i: (c, d) for i, _, c, d in avail}
            card = Card("Effets d'éclairage")
            form = QFormLayout()
            form.setHorizontalSpacing(24)
            form.setVerticalSpacing(14)
            self.effect = QComboBox()
            for i, label, _, _ in avail:
                self.effect.addItem(label, i)
            self.effect.setCurrentIndex(max(self.effect.findData(stt.get("effect")), 0))
            stt["effect"] = self.effect.currentData()
            self.effect.currentIndexChanged.connect(self._fx_changed)
            self.color_btn = QPushButton()
            self.color_btn.setObjectName("swatch")
            self.color_btn.clicked.connect(self._pick_color)
            self.dir = QComboBox()
            self.dir.addItems(["Vers la droite", "Vers la gauche"])
            self.dir.setCurrentIndex(int(stt.get("wave_dir") or 0))
            self.dir.currentIndexChanged.connect(self._dir_changed)
            form.addRow("Effet", self.effect)
            form.addRow("Couleur", self.color_btn)
            form.addRow("Direction", self.dir)
            card.body.addLayout(form)
            self.add_card(card)
            self._paint_color()
            self._toggle_rows()

            sync = Card("Synchronisation")
            b = QPushButton("Appliquer cet éclairage à tous les appareils")
            b.setObjectName("primary")
            b.clicked.connect(lambda *_: self.on_sync(self))
            sync.body.addWidget(b)
            self.add_card(sync)
        if not shown:
            self.lay.addWidget(centered(note("OpenRazer n'expose aucun réglage d'éclairage pour cet appareil.")))
        self.finish()
        self._glow()

    # -- aperçu
    def _glow(self):
        self.hero.set_glow(self.stt.get("effect", "static"), self.stt.get("color", [68, 214, 44]))

    def _paint_color(self):
        r, g, b = self.stt["color"]
        self.color_btn.setText(f"#{r:02x}{g:02x}{b:02x}")
        self.color_btn.setStyleSheet(f"background: rgb({r},{g},{b}); color: "
                                     f"{'#000' if r + g + b > 380 else '#fff'};")

    def _toggle_rows(self):
        needs_color, needs_dir = self.avail.get(self.stt.get("effect"), (False, False))
        self.color_btn.setEnabled(needs_color)
        self.dir.setEnabled(needs_dir)

    def _commit(self):
        hw.apply_effect(self.dev, self.stt)
        self._glow()
        self.save()

    # -- réglages
    def _fx_changed(self):
        self.stt["effect"] = self.effect.currentData()
        self._toggle_rows()
        self._commit()

    def _pick_color(self):
        r, g, b = self.stt["color"]
        c = QColorDialog.getColor(QColor(r, g, b), self, "Choisir une couleur")
        if c.isValid():
            self.stt["color"] = [c.red(), c.green(), c.blue()]
            self._paint_color()
            self._commit()

    def _dir_changed(self):
        self.stt["wave_dir"] = self.dir.currentIndex()
        self._commit()

    def _bright(self, v):
        self.stt["brightness"] = v
        if v:
            self._last = v
        self.bright_card.toggle.blockSignals(True)
        self.bright_card.toggle.setChecked(v > 0)
        self.bright_card.toggle.blockSignals(False)
        self._timer.start(70)

    def _bright_toggle(self, on):
        v = self._last if on else 0
        self.slider.setValue(v)
        self.stt["brightness"] = v
        self._push_brightness()

    def _push_brightness(self):
        try:
            self.dev.brightness = float(self.stt["brightness"])
        except Exception as exc:
            print(f"[{self.dev.name}] luminosité refusée: {exc}", file=sys.stderr)
        self.save()

    # -- synchronisation
    def look(self):
        return self.stt.get("effect"), list(self.stt.get("color", [0, 255, 0])), self.stt.get("wave_dir", 0)

    def set_look(self, effect, color, wave_dir):
        if effect not in self.avail:
            return
        self.stt["effect"], self.stt["color"], self.stt["wave_dir"] = effect, list(color), wave_dir
        for w in (self.effect, self.dir):
            w.blockSignals(True)
        self.effect.setCurrentIndex(max(self.effect.findData(effect), 0))
        self.dir.setCurrentIndex(int(wave_dir))
        for w in (self.effect, self.dir):
            w.blockSignals(False)
        self._paint_color()
        self._toggle_rows()
        self._commit()


# --------------------------------------------------------------- Performances ----
class PerfPage(Page):
    def __init__(self, dev, kind, stt, save):
        super().__init__()
        self.dev, self.stt, self.save = dev, stt, save
        self.lay.addWidget(hero_for(kind))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._push_dpi)
        if safe(lambda: dev.has("dpi"), False):
            hi = safe(lambda: int(dev.max_dpi), 30000)
            cur = stt.get("dpi") or safe(lambda: int(dev.dpi[0]), 800)
            card = Card("Sensibilité (DPI)")
            self.dpi = GreenSlider(100, hi, cur, step=50)
            self.dpi.valueChanged.connect(self._dpi)
            card.body.addWidget(self.dpi)
            self.add_card(card)
        if safe(lambda: dev.has("poll_rate"), False):
            card = Card("Taux d'interrogation")
            cur = stt.get("poll") or safe(lambda: int(dev.poll_rate), 1000)
            self.rates = [r for r in hw.POLL_RATES]
            idx = self.rates.index(cur) if cur in self.rates else self.rates.index(1000)
            self.poll = Pills([f"{r} Hz" for r in self.rates], current=idx)
            self.poll.changed.connect(self._poll)
            row = QHBoxLayout()
            row.addWidget(self.poll)
            row.addStretch(1)
            card.body.addLayout(row)
            self.add_card(card)
        self.finish()

    def _dpi(self, v):
        self.stt["dpi"] = v
        self._timer.start(150)

    def _push_dpi(self):
        try:
            self.dev.dpi = (int(self.stt["dpi"]), int(self.stt["dpi"]))
        except Exception as exc:
            print(f"[{self.dev.name}] DPI refusé: {exc}", file=sys.stderr)
        self.save()

    def _poll(self, i):
        self.stt["poll"] = self.rates[i]
        try:
            self.dev.poll_rate = self.rates[i]
        except Exception as exc:
            print(f"[{self.dev.name}] taux refusé: {exc}", file=sys.stderr)
        self.save()


# ---------------------------------------------------------------- Alimentation ----
class PowerPage(Page):
    def __init__(self, dev, kind):
        super().__init__()
        self.dev = dev
        self.lay.addWidget(hero_for(kind))
        card = Card("Batterie")
        self.value = QLabel("—")
        self.value.setObjectName("bigvalue")
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.state = note("")
        for w in (self.value, self.bar, self.state):
            card.body.addWidget(w)
        self.add_card(card)
        self.finish()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(20000)
        self.refresh()

    def refresh(self):
        b = battery(self.dev)
        if b is None:
            self.value.setText("—")
            self.state.setText("Niveau de batterie indisponible.")
            return
        lvl, charging = b
        self.value.setText(f"{lvl} %")
        self.bar.setValue(lvl)
        self.state.setText("En charge" if charging else "Sur batterie")


# ------------------------------------------------------------------------- Son ----
class SoundPage(Page):
    def __init__(self):
        super().__init__()
        self.lay.addWidget(hero_for("speaker"))
        cur = audio_get()
        card = Card("Volume", toggle=(not cur[1]) if cur else True)
        self.slider = GreenSlider(0, 100, cur[0] if cur else 0)
        self.slider.setEnabled(cur is not None)
        card.toggle.setEnabled(cur is not None)
        self.slider.valueChanged.connect(self._vol)
        card.toggle.toggled.connect(lambda on: audio_mute(not on))
        card.body.addWidget(self.slider)
        card.body.addWidget(note(
            "Règle le volume de la sortie audio par défaut du système (pas seulement les enceintes)."
            if cur else "Aucun outil audio trouvé (wpctl ou pactl) : le volume ne peut pas être réglé ici."))
        self.add_card(card)
        self.finish()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: audio_set(self.slider.value()))

    def _vol(self, _v):
        self._timer.start(60)


# ------------------------------------------------------------ page d'un appareil ----
class DevicePage(QWidget):
    def __init__(self, dev, kind, stt, save, store, on_sync, on_manage):
        super().__init__()
        self.dev, self.kind, self.store = dev, kind, store
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("subbar")
        bar.setFixedHeight(64)
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 0, 24, 0)
        row.setSpacing(12)
        self.combo = None
        panes = []
        remap_kind = kind in ("keyboard", "mouse", "keypad")
        if remap_kind and ui is not None and store is not None:
            self.combo = QComboBox()
            self.combo.setObjectName("profile")
            self.combo.textActivated.connect(store.set_current)
            row.addWidget(self.combo)
            more = QToolButton()
            more.setObjectName("more")
            more.setText("•••")
            more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = QMenu(self)
            menu.addAction("Nouveau profil…", self._new_profile)
            menu.addAction("Dupliquer le profil…", self._dup_profile)
            menu.addAction("Supprimer le profil", self._del_profile)
            menu.addSeparator()
            add_lighting_menu(menu, store)
            menu.addAction("Gérer les profils par application…", on_manage)
            more.setMenu(menu)
            row.addWidget(more)
            assoc = QPushButton("Associer à un programme…")
            assoc.setToolTip("Crée un profil lié à un programme : il s'active tout seul quand tu l'utilises.")
            assoc.clicked.connect(lambda *_: pick_app_profile(self, store))
            row.addWidget(assoc)
            row.addSpacing(10)
            glow = (stt.get("effect", "static"), stt.get("color", [68, 214, 44]))
            panes.append(("Personnaliser", CustomizePage(kind, store, glow)))
            store.changed.connect(self.refill)
            store.switched.connect(self.refill)
            self.refill()
        elif remap_kind:
            panes.append(("Personnaliser", self._unavailable()))
        if kind == "mouse" and safe(lambda: dev.has("dpi") or dev.has("poll_rate"), False):
            panes.append(("Performances", PerfPage(dev, kind, stt, save)))
        if kind == "speaker":
            panes.insert(0, ("Son", SoundPage()))
        self.lighting = LightingPage(dev, kind, stt, save, on_sync)
        panes.append(("Éclairage", self.lighting))
        self.battery = battery(dev)
        if self.battery is not None and kind in ("keyboard", "mouse", "headset"):
            panes.append(("Alimentation", PowerPage(dev, kind)))

        self.stack = QStackedWidget()
        for _, w in panes:
            self.stack.addWidget(w)
        self.pills = Pills([n.upper() for n, _ in panes])
        self.pills.changed.connect(self.stack.setCurrentIndex)
        row.addWidget(self.pills)
        row.addStretch(1)
        self.batt = QLabel()
        self.batt.setObjectName("battery")
        row.addWidget(self.batt)
        self.batt_icon = BatteryIcon()
        row.addWidget(self.batt_icon)
        v.addWidget(bar)
        v.addWidget(self.stack, 1)
        self._batt_timer = QTimer(self)
        self._batt_timer.timeout.connect(self.refresh_battery)
        self._batt_timer.start(5000 if str(getattr(dev, "serial", "")).startswith("via") else 30000)
        self.refresh_battery()

    def _unavailable(self):
        p = Page()
        p.lay.addWidget(centered(note(
            "Le remappage est indisponible : python-evdev est manquant "
            f"({REMAP_ERROR or 'module evdev'}). Installe-le puis relance l'application.")))
        p.finish()
        return p

    def refresh_battery(self):
        b = battery(self.dev)
        self.batt.setText("" if b is None else f"{b[0]} %" + (" — charge suspendue (limite)" if getattr(self.dev, "charge_held", False) else ""))
        self.batt_icon.setVisible(b is not None)
        if b is not None:
            self.batt_icon.set_state(b[0], b[1], bool(getattr(self.dev, "charge_held", False)))

    def refill(self, *_):
        if self.combo is None:
            return
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems(list(self.store.cfg["profiles"]))
        self.combo.setCurrentText(self.store.current)
        self.combo.blockSignals(False)

    # -- menu « ••• »
    def _new_profile(self):
        name, ok = QInputDialog.getText(self, "Nouveau profil", "Nom du profil :")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.store.cfg["profiles"]:
            return QMessageBox.warning(self, "Profil", "Ce nom existe déjà.")
        self.store.cfg["profiles"][name] = {"enabled": True, "match": {"class": "", "title": ""},
                                            "bindings": {}, "hypershift": {}}
        self.store.current = name
        self.store.save(self)
        self.store.auto_link(name)
        self.store.switched.emit()

    def _dup_profile(self):
        src = self.store.current
        name, ok = QInputDialog.getText(self, "Dupliquer", "Nom de la copie :", text=f"{src} (copie)")
        name = name.strip()
        if not ok or not name or name in self.store.cfg["profiles"]:
            return
        cp = json.loads(json.dumps(self.store.cfg["profiles"][src]))
        if cp.get("match") is None:
            cp["match"] = {"class": "", "title": ""}
        self.store.cfg["profiles"][name] = cp
        self.store.current = name
        self.store.save(self)
        self.store.auto_link(name)
        self.store.switched.emit()

    def _del_profile(self):
        name = self.store.current
        if self.store.cfg["profiles"][name].get("match") is None:
            return QMessageBox.information(self, "Profil", "Le profil Global ne peut pas être supprimé.")
        if QMessageBox.question(self, "Supprimer", f"Supprimer le profil « {name} » ?") \
                != QMessageBox.StandardButton.Yes:
            return
        del self.store.cfg["profiles"][name]
        self.store.current = "Global"
        self.store.save(self)
        self.store.switched.emit()


# ------------------------------------------------------------------- page Synapse ----
class BatteryIcon(QWidget):
    """Icône de batterie : grise à l'arrêt, remplissage vert qui monte avec un éclair quand elle charge (comme Synapse)."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(22, 34)
        self.level, self.charging, self.held, self.step = 100, False, False, 0
        self._t = QTimer(self)
        self._t.timeout.connect(self._tick)

    def set_state(self, level, charging, held=False):
        self.level, self.charging, self.held = level, charging, held
        if charging:
            if not self._t.isActive():
                self._t.start(350)
        else:
            self._t.stop()
        self.update()

    def _tick(self):
        self.step = (self.step + 1) % 5
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        body = (3, 5, 16, 27)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#555" if self.charging else "#c8c8c8"))
        p.drawRect(7, 2, 8, 3)
        p.drawRoundedRect(*body, 2, 2)
        if self.held:                                   # charge suspendue pour préserver la batterie : vert plein + cœur
            p.setBrush(QColor("#44d62c"))
            p.drawRoundedRect(*body, 2, 2)
            heart = QPainterPath()
            heart.moveTo(11, 25)
            heart.cubicTo(3, 19, 4, 11, 8, 13)
            heart.cubicTo(9.5, 13.5, 10.5, 14.5, 11, 15.5)
            heart.cubicTo(11.5, 14.5, 12.5, 13.5, 14, 13)
            heart.cubicTo(18, 11, 19, 19, 11, 25)
            p.setBrush(QColor("#111"))
            p.drawPath(heart)
            return
        frac = self.step / 4 if self.charging else self.level / 100
        if frac > 0:
            h = int(25 * frac)
            p.setBrush(QColor("#44d62c") if self.charging else QColor("#8a8a8a"))
            p.drawRect(4, 6 + 25 - h, 14, h)
        if self.charging:
            p.setPen(QPen(QColor("#111"), 2))
            p.drawLine(12, 11, 8, 20)
            p.drawLine(8, 20, 14, 20)
            p.drawLine(14, 20, 10, 29)


PRESENCE_PAUSED = False        # vrai pendant la fenêtre de synchronisation (évite de reconstruire les pages)


_VIA_MISS = {}                                  # pid -> nombre de lectures consécutives où l'appareil manquait
_VIA_STABLE = set()
VIA_GRACE = 4                                   # lectures ratées tolérées avant de le dire éteint (~12 s)


def _via_raw():
    try:
        import rc_hyperflux_sync as _hs
        path = hf.find_hidraw()
        return {p for flag, p in _hs.paired(path) if flag == 1} if path else set()
    except Exception:                                   # noqa: BLE001
        return None


def via_online():
    """{pid} des appareils jumelés au tapis et allumés. Une lecture isolée ratée (le dongle est aussi utilisé par
    l'éclairage) ne fait pas disparaître un appareil : il faut VIA_GRACE absences d'affilée."""
    raw = _via_raw()
    if raw is None:                                     # lecture impossible : on garde l'état précédent
        return set(_VIA_STABLE) if _VIA_STABLE else None
    for pid in raw:                                     # présent : tout de suite
        _VIA_MISS[pid] = 0
        _VIA_STABLE.add(pid)
    for pid in list(_VIA_STABLE - raw):                 # absent : seulement après plusieurs lectures
        _VIA_MISS[pid] = _VIA_MISS.get(pid, 0) + 1
        if _VIA_MISS[pid] >= VIA_GRACE:
            _VIA_STABLE.discard(pid)
    return set(_VIA_STABLE)


class PadPage(Page):
    """Tapis HyperFlux V2 : même disposition que Synapse (Personnaliser, synchronisation, optimiseur de batterie)."""

    def __init__(self):
        super().__init__()
        self.lighting = None
        self.lay.setContentsMargins(0, 24, 0, 30)
        top = QPushButton("PERSONNALISER")
        top.setCursor(Qt.CursorShape.PointingHandCursor)
        top.setStyleSheet("QPushButton{background:#44d62c;color:#000;border:none;border-radius:13px;padding:5px 14px;"
                          "font-weight:600;}")
        top.setToolTip("L'éclairage du tapis n'est pas encore disponible.")
        top.clicked.connect(lambda: self.opt_msg.setText("L'éclairage du tapis n'est pas encore disponible dans cette application."))
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(top)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.lay.addWidget(hero_for("mousemat"))
        cols = QHBoxLayout()
        cols.setSpacing(20)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(20)
        right.setSpacing(20)
        # synchronisation automatique facile
        sync = Card("Synchronisation automatique facile", toggle=False)
        sync.toggle.setEnabled(False)
        sync.toggle.setToolTip("Pas encore disponible dans cette application.")
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.RichText)
        sync.body.addWidget(self.info)
        unsync = QPushButton("DÉSYNCHRONISATION")
        unsync.clicked.connect(self._open_sync_tool)
        sync.body.addWidget(unsync, 0, Qt.AlignmentFlag.AlignRight)
        sync.body.addWidget(note("Utilisez l'utilitaire de synchronisation pour plusieurs appareils pour synchroniser votre appareil."))
        refresh = QPushButton("Actualiser")
        refresh.clicked.connect(self.reload)
        sync.body.addWidget(refresh, 0, Qt.AlignmentFlag.AlignLeft)
        left.addWidget(sync)
        # optimiseur d'état de la batterie
        self.opt = Card("Optimiseur d'état de la batterie", toggle=False)
        self.opt.body.addWidget(QLabel("Lorsque le pourcentage défini est atteint, le tapis de souris arrête de charger l'appareil."))
        crow = QHBoxLayout()
        self.opt_combo = QComboBox()
        for v in range(hf.LIMIT_MIN, hf.LIMIT_MAX + 1, hf.LIMIT_STEP):
            self.opt_combo.addItem(str(v), v)
        crow.addWidget(self.opt_combo)
        crow.addWidget(QLabel("%"))
        crow.addStretch(1)
        self.opt.body.addLayout(crow)
        self.opt_slider = GreenSlider(hf.LIMIT_MIN, hf.LIMIT_MAX, 80, step=hf.LIMIT_STEP)
        self.opt.body.addWidget(self.opt_slider)
        rng = QHBoxLayout()
        span = hf.LIMIT_MAX - hf.LIMIT_MIN
        prev = hf.LIMIT_MIN
        for t in (hf.LIMIT_MIN, 80, hf.LIMIT_MAX):          # graduations à leur vraie place sur la glissière
            if t != hf.LIMIT_MIN:
                rng.addStretch(max(1, round((t - prev) * 100 / span)))
            rng.addWidget(QLabel(str(t)))
            prev = t
        self.opt.body.addLayout(rng)
        self.opt_msg = QLabel("")
        self.opt_msg.setWordWrap(True)
        self.opt.body.addWidget(self.opt_msg)
        self.opt.toggle.toggled.connect(lambda _on: self.apply_limit())
        self.opt_slider.valueChanged.connect(lambda v: self._sync_combo(v))
        self.opt_slider.sliderReleased.connect(lambda _v: self.apply_limit())
        self.opt_combo.activated.connect(lambda _i: (self.opt_slider.setValue(self.opt_combo.currentData()), self.apply_limit()))
        left.addWidget(self.opt)
        left.addStretch(1)
        # synchronisation HyperSpeed pour plusieurs appareils
        hs = Card("Synchronisation HyperSpeed pour plusieurs appareils")
        link = QPushButton("Ouvrir l'utilitaire de synchronisation")
        link.setFlat(True)
        link.setStyleSheet("text-decoration: underline; border:none; text-align:left;")
        link.setCursor(Qt.CursorShape.PointingHandCursor)
        link.clicked.connect(self._open_sync_tool)
        hs.body.addWidget(link, 0, Qt.AlignmentFlag.AlignLeft)
        right.addWidget(hs)
        right.addStretch(1)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        holder = QWidget()
        holder.setLayout(cols)
        self.lay.addWidget(centered(holder, 1220))
        self.finish()
        self.reload()

    def _sync_combo(self, v):
        i = self.opt_combo.findData(int(v))
        if i >= 0:
            self.opt_combo.setCurrentIndex(i)

    def _open_sync_tool(self):
        global PRESENCE_PAUSED
        from rc_hyperflux_syncdlg import SyncDialog
        PRESENCE_PAUSED = True
        try:
            SyncDialog(self).exec()
        finally:
            PRESENCE_PAUSED = False
        self.reload()

    def _opt_enable(self, on):
        self.opt.toggle.setEnabled(on)
        self.opt_slider.setEnabled(on)

    def load_limit(self):
        try:
            enabled, pct = hf.get_charge_limit()
        except hf.PadError as e:
            self._opt_enable(False)
            self.opt_msg.setText(f"Réglage indisponible : {e}")
            return
        self._opt_enable(True)
        self.opt.toggle.blockSignals(True)
        self.opt.toggle.setChecked(enabled)
        self.opt.toggle.blockSignals(False)
        self.opt_slider.setValue(pct)
        self.opt_msg.setText(f"Limite actuelle : {pct} % ({'activée' if enabled else 'désactivée'}).")

    def apply_limit(self):
        try:
            enabled, pct = hf.set_charge_limit(self.opt.toggle.isChecked(), self.opt_slider.value())
        except hf.PadError as e:
            self.opt_msg.setText(f"Échec : {e}")
            return
        self.opt_msg.setText(f"Limite enregistrée dans le tapis : {pct} % ({'activée' if enabled else 'désactivée'}).")

    def reload(self):
        self.load_limit()
        devs = hf.ctl_devices()
        if devs is None:
            try:
                import rc_hyperflux_sync as _hs
                pl = _hs.paired(hf.find_hidraw())
            except Exception:                           # noqa: BLE001
                pl = []
            self.info.setText("<br>".join("Synchronisé avec <b>%s</b>" % _hs.name(p) for _i, p in pl) if pl else
                              "Aucun appareil synchronisé (ou tapis non lisible). Utilise l'utilitaire de synchronisation.")
            return
        if not devs:
            self.info.setText("Aucun appareil appairé au récepteur pour le moment.")
            return
        from html import escape
        lines = []
        for d in devs:
            bat, stale = hf.battery_text(d)
            pres = hf.fr(d.get("presence", "état inconnu"))
            line = f"Synchronisé avec <b>{escape(d['name'])}</b> — {escape(pres)} — batterie : {escape(bat)}"
            lines.append(f'<span style="color:#8a8a8a">{line}</span>' if stale else line)
        self.info.setText("<br>".join(lines))


class ViaPage(Page):
    """Souris ou clavier synchronisé avec le dongle du tapis HyperFlux V2 (OpenRazer ne les voit pas)."""

    def __init__(self, kind, name):
        super().__init__()
        import rc_hyperflux_devices as hd
        self.hd, self.kind, self.name = hd, kind, name
        self.ch = hd.MOUSE if kind == "mouse" else hd.KEYBOARD
        self.stages = []
        self.lay.setContentsMargins(0, 24, 0, 30)
        self.lay.addWidget(hero_for(kind))
        holder = QWidget()
        col = QVBoxLayout(holder)
        col.setSpacing(20)
        bat = Card("Batterie", toggle=None)
        self.bat = QLabel("")
        bat.body.addWidget(self.bat)
        col.addWidget(bat)
        if kind == "mouse":
            dpi = Card("Sensibilité (DPI)", toggle=None)
            self.dpi_row = QHBoxLayout()
            dpi.body.addLayout(self.dpi_row)
            prow = QHBoxLayout()
            prow.addWidget(QLabel("Fréquence d'interrogation :"))
            for hz in (125, 500, 1000):
                b = QPushButton("%d Hz" % hz)
                b.clicked.connect(lambda _c=False, h=hz: self._poll(h))
                prow.addWidget(b)
            prow.addStretch(1)
            dpi.body.addLayout(prow)
            col.addWidget(dpi)
        lum = Card("Luminosité", toggle=None)
        self.lum = GreenSlider(0, 100, 100, step=5)
        lum.body.addWidget(self.lum)
        self.lum.sliderReleased.connect(lambda _v: self._bright())
        col.addWidget(lum)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        col.addWidget(self.msg)
        ref = QPushButton("Actualiser")
        ref.clicked.connect(self.reload)
        col.addWidget(ref, 0, Qt.AlignmentFlag.AlignLeft)
        self.lay.addWidget(centered(holder, 800))
        self.finish()
        self.reload()

    def reload(self):
        try:
            pct, chg = self.hd.battery(self.ch)
            self.bat.setText("%d %%%s" % (pct, " ⚡ en charge" if chg else ""))
        except Exception as e:                          # noqa: BLE001
            self.bat.setText("Indisponible : %s" % e)
        if self.kind != "mouse":
            return
        while self.dpi_row.count():
            w = self.dpi_row.takeAt(0).widget()
            if w:
                w.deleteLater()
        try:
            active, self.stages = self.hd.get_dpi()
        except Exception:                               # noqa: BLE001
            return
        for i, v in enumerate(self.stages, 1):
            b = QPushButton(str(v))
            b.setCheckable(True)
            b.setChecked(i == active)
            b.clicked.connect(lambda _c=False, n=i: self._dpi(n))
            self.dpi_row.addWidget(b)
        self.dpi_row.addStretch(1)

    def _dpi(self, n):
        try:
            self.hd.set_dpi(self.stages, n)
            self.msg.setText("Étage de DPI %d activé." % n)
        except Exception as e:                          # noqa: BLE001
            self.msg.setText("Échec : %s" % e)
        self.reload()

    def _poll(self, hz):
        try:
            self.hd.set_polling(hz)
            self.msg.setText("Fréquence : %d Hz." % hz)
        except Exception as e:                          # noqa: BLE001
            self.msg.setText("Échec : %s" % e)

    def _bright(self):
        try:
            self.hd.set_brightness(self.ch, self.lum.value() * 255 / 100)
            self.msg.setText("Luminosité : %d %%." % self.lum.value())
        except Exception as e:                          # noqa: BLE001
            self.msg.setText("Échec : %s" % e)


# ---------------------------------------------------------------------- Chroma ----
class ChromaPage(Page):
    """Chroma : Studio (effets appliqués aux appareils choisis) et Visualizer (éclairage qui suit la musique)."""

    def __init__(self):
        super().__init__()
        import rc_chroma
        self.ch = rc_chroma
        self.runner, self.keeper = None, None
        self.studio_color, self.viz_color = [68, 214, 44], [68, 214, 44]
        self.lay.setContentsMargins(0, 24, 0, 30)
        top = QHBoxLayout()
        top.addStretch(1)
        self.pills = Pills(["STUDIO", "EFFETS", "VISUALIZER"])
        top.addWidget(self.pills)
        top.addStretch(1)
        self.lay.addLayout(top)
        # -- appareils
        from rc_chroma_studio import StudioWidget
        self.msg = QLabel("")
        self.studio = StudioWidget(lambda t: self.msg.setText(t))
        self.lay.addWidget(self.studio)
        self.devs_card = Card("Appareils", toggle=None)
        self.dev_boxes = []                              # [(case, clé)]
        self.devs_card.body.addWidget(note("Choisis les appareils concernés."))
        self.devs_holder = centered(self.devs_card, 800)
        self.lay.addWidget(self.devs_holder)
        self.stack = QStackedWidget()
        self.stack_holder = centered(self.stack, 800)
        self.lay.addWidget(self.stack_holder)
        from rc_chroma_viz_ui import VisualizerWidget
        self.viz = VisualizerWidget(self.studio, lambda t: self.msg.setText(t))
        self.studio.hold = lambda: bool(self.viz.player is not None and self.viz.player.running())
        self.viz_holder = centered(self.viz, 1000)
        self.lay.addWidget(self.viz_holder)
        self.pills.changed.connect(self._show_section)
        # -- Studio
        st = QWidget()
        sv = QVBoxLayout(st)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(20)
        card = Card("Chroma Studio", toggle=None)
        form = QFormLayout()
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(14)
        self.effect = QComboBox()
        for i, label, _c, _d in hw.EFFECTS:
            self.effect.addItem(label, i)
        self.s_color = QPushButton()
        self.s_color.setObjectName("swatch")
        self.s_color.clicked.connect(lambda: self._pick(self.studio_color, self.s_color))
        self.dir = QComboBox()
        self.dir.addItems(["Vers la droite", "Vers la gauche"])
        self.bright = GreenSlider(0, 100, 100, step=5)
        form.addRow("Effet", self.effect)
        form.addRow("Couleur", self.s_color)
        form.addRow("Direction", self.dir)
        form.addRow("Luminosité", self.bright)
        card.body.addLayout(form)
        row = QHBoxLayout()
        ap = QPushButton("Appliquer")
        ap.setObjectName("primary")
        ap.clicked.connect(self.apply_studio)
        off = QPushButton("Éteindre")
        off.clicked.connect(self.studio_off)
        row.addWidget(ap)
        row.addWidget(off)
        row.addStretch(1)
        card.body.addLayout(row)
        sv.addWidget(card)
        self.stack.addWidget(st)
        # -- Visualizer
        vz = QWidget()
        vv = QVBoxLayout(vz)
        vv.setContentsMargins(0, 0, 0, 0)
        vv.setSpacing(20)
        vcard = Card("Visualizer", toggle=None)
        vcard.body.addWidget(note("L'éclairage suit le son de l'ordinateur (volume et fréquences)."))
        vform = QFormLayout()
        vform.setHorizontalSpacing(24)
        vform.setVerticalSpacing(14)
        self.mode = QComboBox()
        for k, label in rc_chroma.MODES:
            self.mode.addItem(label, k)
        self.v_color = QPushButton()
        self.v_color.setObjectName("swatch")
        self.v_color.clicked.connect(lambda: self._pick(self.viz_color, self.v_color))
        self.sens = GreenSlider(50, 200, 100, step=10)
        vform.addRow("Mode", self.mode)
        vform.addRow("Couleur", self.v_color)
        vform.addRow("Sensibilité (%)", self.sens)
        vcard.body.addLayout(vform)
        self.meter = QProgressBar()
        self.meter.setRange(0, 100)
        self.meter.setTextVisible(False)
        vcard.body.addWidget(self.meter)
        self.go = QPushButton("Démarrer")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.toggle_viz)
        vcard.body.addWidget(self.go, 0, Qt.AlignmentFlag.AlignLeft)
        vv.addWidget(vcard)
        self.stack.addWidget(vz)
        self.msg.setWordWrap(True)
        self.lay.addWidget(centered(self.msg, 800))
        self.finish()
        self._show_section(0)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(100)
        self._paint(self.studio_color, self.s_color)
        self._paint(self.viz_color, self.v_color)
        self.refresh_devices()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_studio()

    def _fit_studio(self):
        """Le Studio occupe toute la hauteur disponible (pas de grand vide dessous)."""
        try:
            self.studio.setFixedHeight(max(480, self.viewport().height() - 150))
        except Exception:                               # noqa: BLE001
            pass

    def _show_section(self, i):
        """0 = Studio (zone de travail pleine largeur) ; 1 = Effets ; 2 = Visualizer."""
        self.studio.setVisible(i == 0)
        self._fit_studio()
        self.viz_holder.setVisible(i == 2)
        self.devs_holder.setVisible(i == 1)
        self.stack_holder.setVisible(i == 1)
        if i:
            self.stack.setCurrentIndex(min(i - 1, 1))

    # -- appareils
    def refresh_devices(self):
        for box, _k in self.dev_boxes:
            box.setParent(None)
        self.dev_boxes = []
        mgr, _err = hw.get_manager()
        handles = list(mgr.devices) if mgr is not None else []
        for d in handles:
            self._add_box(d.name, ("razer", d))
        try:                                             # Studio : TOUS les produits Razer présents
            import rc_chroma_model as _cm
            import rc_hyperflux_sync as _hs
            via = []
            if hf.usb_present():
                for pid in sorted(via_online() or ()):
                    kind = {0x00AB: "mouse", 0x0290: "keyboard"}.get(pid)
                    if kind:
                        via.append((f"via{pid:04x}", _hs.name(pid), kind))
            self.studio.refresh(_cm.detect(handles, hf.usb_present(), via, kr.usb_present()))
        except Exception as e:                           # noqa: BLE001
            import traceback
            fr = traceback.extract_tb(e.__traceback__)[-1]
            where = "%s:%d (%s)" % (os.path.basename(fr.filename), fr.lineno, fr.name)
            self.msg.setText(f"Studio : détection impossible — {type(e).__name__}: {e} — {where}")
            try:
                with open(rc.CONFIG_DIR / "startup.log", "a") as f:
                    f.write("détection Studio : " + traceback.format_exc() + "\n")
            except OSError:
                pass

    def _add_box(self, label, key):
        b = QCheckBox(label)
        b.setChecked(True)
        self.devs_card.body.addWidget(b)
        self.dev_boxes.append((b, key))

    def selected(self):
        return [k for b, k in self.dev_boxes if b.isChecked() and b.isEnabled()]

    # -- couleurs
    def _paint(self, col, btn):
        r, g, b = col
        btn.setText(f"#{r:02x}{g:02x}{b:02x}")
        btn.setStyleSheet(f"background: rgb({r},{g},{b}); color: {'#000' if r + g + b > 380 else '#fff'};")

    def _pick(self, col, btn):
        c = QColorDialog.getColor(QColor(*col), self, "Choisir une couleur")
        if c.isValid():
            col[:] = [c.red(), c.green(), c.blue()]
            self._paint(col, btn)

    # -- Studio
    def apply_studio(self):
        eff = self.effect.currentData()
        stt = {"effect": eff, "color": list(self.studio_color), "wave_dir": self.dir.currentIndex(),
               "brightness": self.bright.value()}
        done, notes = [], []
        for kind, dev in self.selected():
            if kind == "razer":
                ok = hw.apply_effect(dev, stt)
                try:
                    if dev.has("brightness"):
                        dev.brightness = float(stt["brightness"])
                except Exception:                       # noqa: BLE001
                    pass
                (done if ok else notes).append(dev.name if ok else f"{dev.name} (effet non pris en charge)")
            elif kind == "mat":
                if eff in ("static", "none"):
                    if self.keeper is None:
                        self.keeper = self.ch.MatKeeper()
                    k = self.bright.value() / 100
                    self.keeper.set((0, 0, 0) if eff == "none" else tuple(int(c * k) for c in self.studio_color))
                    done.append("tapis")
                else:
                    notes.append("tapis (seuls « Statique » et « Éteint » sont disponibles)")
        self.msg.setText("Appliqué : " + (", ".join(done) or "—") + ("." if not notes else ". Non appliqué : " + "; ".join(notes) + "."))

    def studio_off(self):
        self.effect.setCurrentIndex(max(self.effect.findData("none"), 0))
        self.apply_studio()
        if self.keeper is not None:
            QTimer.singleShot(400, self.keeper.stop)

    # -- Visualizer
    def toggle_viz(self):
        if self.runner is not None and self.runner.running():
            self.runner.stop()
            self.go.setText("Démarrer")
            self.msg.setText("Visualizer arrêté.")
            return
        if not self.ch.AudioSource.available():
            self.msg.setText("Le Visualizer a besoin de « parec » (paquet pulseaudio-utils) pour lire le son de l'ordinateur.")
            return
        if self.keeper is not None:
            self.keeper.stop()
        sinks = []
        razer = [d for k, d in self.selected() if k == "razer"]
        if razer:
            sinks.append(self.ch.OpenRazerSink(razer))
        if any(k == "mat" for k, _d in self.selected()):
            sinks.append(self.ch.MatSink())
        if not sinks:
            self.msg.setText("Choisis au moins un appareil.")
            return
        mapper = self.ch.Mapper(self.mode.currentData(), self.viz_color, self.sens.value() / 100)
        self._mapper = mapper
        self.runner = self.ch.Runner(sinks, mapper)
        self.runner.start()
        self.go.setText("Arrêter")
        self.msg.setText("Visualizer en cours…")

    def _tick(self):
        r = self.runner
        if r is None:
            return
        m = getattr(self, "_mapper", None)
        if m is not None:                                # réglages modifiés en direct
            m.mode, m.color, m.sens = self.mode.currentData(), tuple(self.viz_color), self.sens.value() / 100
        self.meter.setValue(int(r.level * 100) if r.running() else 0)
        if not r.running() and self.go.text() == "Arrêter":
            self.go.setText("Démarrer")
            if r.error:
                self.msg.setText("Visualizer arrêté : " + r.error)

    def shutdown(self):
        self.studio.shutdown()
        self.viz.shutdown()
        if self.runner is not None:
            self.runner.stop()
        if self.keeper is not None:
            self.keeper.stop()


def add_lighting_menu(menu, store):
    """Sous-menu « Profil d'éclairage » : choisit le profil Chroma Studio appliqué avec le profil d'appareil courant."""
    sub = menu.addMenu("Profil d'éclairage")

    def fill():
        sub.clear()
        cur = store.lighting_for(store.current)
        a = sub.addAction("Aucun (ne pas changer l'éclairage)")
        a.setCheckable(True)
        a.setChecked(cur is None)
        a.triggered.connect(lambda _c=False: store.link_lighting(store.current, ""))
        for n in store.lighting_names():
            a = sub.addAction(n)
            a.setCheckable(True)
            a.setChecked(n == cur)
            a.triggered.connect(lambda _c=False, n=n: (store.link_lighting(store.current, n), store.switched.emit()))
        sub.addSeparator()
        sub.addAction("Nouveau profil d'éclairage « %s »" % store.current).triggered.connect(
            lambda _c=False: (store.auto_link(store.current), store.switched.emit()))
    sub.aboutToShow.connect(fill)
    return sub


class KrakenPage(DevicePage):
    """Casque Kraken V4 Pro : même présentation que les autres appareils (profil, programme, onglets).
    Les réglages sont enregistrés dans le profil choisi ; le démon les envoie au casque quand l'application
    de ce profil passe au premier plan."""

    DEFAULTS = {"eq": [0] * 10, "eq_preset": kr.PRESET_CUSTOM, "haptic_on": True, "haptic_level": 3, "oled": 100,
                "home_delay": 10, "dim_delay": 1, "power_save": 0, "quick_modes": None,
                "eq_button": "eq", "chat_balance": 50,
                "enh_on": True, "enh_mode": "normalize", "enh_level": 55,
                "mic_on": True, "mic_vol": 80, "mic_enh_on": True, "mic_enh_mode": "normalize", "mic_enh_level": 55,
                "mic_gate": 0, "mic_eq": list(keq.MIC_PRESETS[1][2]), "mon_on": False, "mon_level": 8,
                "hap_profile": "controlled", "hap_base": "dynamic", "hap_max": 200, "hap_gain": 100, "hap_audio": True, "oled_saver": 0,
                "lt_on": True, "lt_level": 23}

    def __init__(self, store=None, on_manage=None):
        QWidget.__init__(self)
        self.dev, self.kind, self.store = kr.KrakenDevice(), "headset", store
        self.lighting = None
        self.vals = {}
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("subbar")
        bar.setFixedHeight(64)
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 0, 24, 0)
        row.setSpacing(12)
        self.combo = None
        if store is not None:
            self.combo = QComboBox()
            self.combo.setObjectName("profile")
            self.combo.textActivated.connect(store.set_current)
            row.addWidget(self.combo)
            more = QToolButton()
            more.setObjectName("more")
            more.setText("•••")
            more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = QMenu(self)
            menu.addAction("Nouveau profil…", self._new_profile)
            menu.addAction("Dupliquer le profil…", self._dup_profile)
            menu.addAction("Supprimer le profil", self._del_profile)
            menu.addSeparator()
            add_lighting_menu(menu, store)
            menu.addAction("Retirer les réglages du casque de ce profil", self.prof_remove)
            if on_manage is not None:
                menu.addAction("Gérer les profils par application…", on_manage)
            more.setMenu(menu)
            row.addWidget(more)
            assoc = QPushButton("Associer à un programme…")
            assoc.setToolTip("Crée un profil lié à un programme : il s'active tout seul quand tu l'utilises.")
            assoc.clicked.connect(lambda *_: pick_app_profile(self, store))
            row.addWidget(assoc)
            row.addSpacing(10)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        self.lang_state = None
        self.lang_status = QLabel("")
        self.lang_status.setWordWrap(True)
        self.lang_combo = QComboBox()
        _have = set(kl.available_codes())
        for _c, _n in ril.LANGS:
            if _c == "zh" and (_c in _have or (kl.DATA_DIR / "atlas_zh.bin").is_file()):
                self.lang_combo.addItem(_n + (" — Synapse" if (kl.DATA_DIR / "atlas_zh.bin").is_file() else ""), "zh")
            elif _c in _have or (_c == "fr" and (kl.DATA_DIR / "atlas_fr.bin").is_file()):
                self.lang_combo.addItem(_n, "francais" if _c == "fr" else _c)
        _cur = ril.active()
        _ix = self.lang_combo.findData("francais" if _cur == "fr" else _cur)
        if _ix >= 0:
            self.lang_combo.setCurrentIndex(_ix)
        self.lang_btn = QPushButton("Envoyer au casque")
        self.lang_btn.clicked.connect(lambda *_: self.lang_start(self.lang_combo.currentData()))
        self.lang_timer = QTimer(self)
        self.lang_timer.timeout.connect(self.lang_poll)
        self._build_controls()
        panes = [("Son", self._pane_sound()), ("Amélioration", self._compact(self._pane_enhance())),
                 ("Micro", self._compact(self._pane_mic())), ("Haptiques", self._compact(self._pane_haptic())),
                 ("OLED", self._compact(self._pane_screen())),
                 ("Éclairage", self._compact(self._pane_light())), ("Alimentation", self._compact(self._pane_power()))]
        self.stack = QStackedWidget()
        for _, w in panes:
            self.stack.addWidget(w)
        self.pills = Pills([n.upper() for n, _ in panes])
        self.pills.changed.connect(self.stack.setCurrentIndex)
        row.addWidget(self.pills)
        row.addStretch(1)
        self.batt = QLabel()
        self.batt.setObjectName("battery")
        row.addWidget(self.batt)
        v.addWidget(bar)
        v.addWidget(self.stack, 1)
        v.addWidget(self.msg)
        if store is not None:
            store.changed.connect(self.refill)
            store.switched.connect(self.on_switch)
            self.refill()
        self._auto_dim()
        self.load_vals()
        self._batt_timer = QTimer(self)
        self._batt_timer.timeout.connect(self.refresh_battery)
        self._batt_timer.start(30000)
        QTimer.singleShot(300, self.refresh_battery)

    # -- valeurs : celles du profil choisi, sinon les derniers réglages manuels
    def load_vals(self):
        vals = dict(self.DEFAULTS)
        vals.update({k: v for k, v in kr.load_saved().items() if k in vals})
        if self.store is not None:
            prof = self.store.cfg.get("profiles", {}).get(self.store.current, {})
            if isinstance(prof, dict) and prof.get("kraken"):
                vals.update({k: v for k, v in prof["kraken"].items() if k in vals})
        self.vals = vals
        self.set_controls()

    def on_switch(self):
        self.load_vals()
        self.refill()

    def set_controls(self):
        v = self.vals
        self.eq_graph.set_values(v["eq"])
        self._eq_buttons()
        self.bal_slider.setValue(int(v.get("chat_balance", 50)))
        self.enh_toggle.blockSignals(True)
        self.enh_toggle.setChecked(bool(v.get("enh_on", True)))
        self.enh_toggle.blockSignals(False)
        self.enh_btns.get(v.get("enh_mode"), self.enh_btns["normalize"]).setChecked(True)
        self.enh_slider.setValue(int(v.get("enh_level", 55)))
        self._enh_text()
        self._mic_load()
        self._hap_load()
        self.hap_toggle.blockSignals(True)
        self.hap_toggle.setChecked(bool(v["haptic_on"]))
        self.hap_toggle.blockSignals(False)
        self.hap_slider.setValue(int(v["haptic_level"]))
        self.oled_slider.setValue(int(v["oled"]))
        self._select(self.home_combo, v["home_delay"])
        self._select(self.dim_combo, v["dim_delay"])
        self.saver_tiles.select(int(v.get("oled_saver", 0)))
        self.pw_toggle.blockSignals(True)
        self.pw_toggle.setChecked(bool(v["power_save"]))
        self.pw_toggle.blockSignals(False)
        self._select(self.pw_row, v["power_save"])
        self._lt_load()
        self._refresh_dims()

    @staticmethod
    def _select(combo, value):
        i = combo.findData(value)
        combo.setCurrentIndex(i if i >= 0 else 0)

    def _build_controls(self):
        self.eq_graph = keq.EqGraph()
        self.eq_graph.changed.connect(lambda _g: self._eq_buttons())
        self.eq_graph.released.connect(lambda _g: self.apply_eq())
        self.hap_slider = GreenSlider(1, kr.HAPTIC_MAX, 3)
        self.hap_slider.sliderReleased.connect(lambda _v: self.apply_haptic())
        self.oled_slider = GreenSlider(kr.OLED_MIN, kr.OLED_MAX, 100)
        self.oled_slider.sliderReleased.connect(lambda v: self.apply_oled("oled", v))
        self.home_combo = khp.ChoiceRow(kr.HOME_DELAY_CHOICES)
        self.home_combo.activated.connect(lambda _i: self.apply_oled("home_delay", self.home_combo.currentData()))
        self.acc_tiles = HomeTiles()
        self.acc_tiles.chosen.connect(self.acc_choose)
        self.acc_tiles.edit_requested.connect(self.acc_edit)
        self.sys_cfg = ksi.load_config()
        self.audio_cfg = kam.load_config()
        self.banner_cfg = kban.load_config()
        self.acc_last = (kh.STATUS, 0)
        self.acc_tiles.select(*self.acc_last)
        self._media_text = None
        self._media_timer = QTimer(self)
        self._media_timer.timeout.connect(self.media_tick)
        self._media_timer.start(2000)
        self._sysmon = ksm.SysMon()
        self._sysmon_err = None
        self._sysmon_timer = QTimer(self)
        self._sysmon_timer.timeout.connect(self.sysmon_tick)
        self._sysmon_timer.start(1000)
        self.dim_combo = khp.ChoiceRow(kr.DIM_DELAY_CHOICES)
        self.saver_tiles = khp.TileChoice(["(Pas d'économiseur d'écran)", "Logo Razer", "RAZER", "Orbe"],
                                          ["none", "logo", "razer", "orb"])
        self.saver_tiles.chosen.connect(self.saver_set)
        self.dim_combo.activated.connect(lambda _i: self.apply_oled("dim_delay", self.dim_combo.currentData()))
        self.pw_row = khp.ChoiceRow([m for m in kr.POWER_SAVE_CHOICES if m])
        self.pw_row.activated.connect(lambda _i: self.apply_power())

    # -- onglets
    def _pane_sound(self):
        p = Page()
        p.lay.setContentsMargins(0, 24, 0, 30)
        self.son_page = p
        self.son_hero = ks.HubHero()
        self.vol_panel = ks.VolumePanel(p.widget())
        self.eq_panel = ks.EqPanel(p.widget())
        self.son_hero.clicked.connect(self.son_open)
        self.vol_panel.saved.connect(self.vol_saved)
        self.eq_panel.saved.connect(self.eq_saved)
        for panel in (self.vol_panel, self.eq_panel):
            panel.closed.connect(lambda: self.son_hero.set_selected(None))
        p.lay.addWidget(self.son_hero)
        eq = Card("Égaliseur audio")
        eq.body.addWidget(note("Sélectionnez un préréglage audio ou personnalisez-en un selon vos préférences."))
        row = QHBoxLayout()
        self.eq_btns = {}
        grp2 = QButtonGroup(self)
        for key, label, gains in (*keq.PRESETS, ("custom", "PERSONNALISÉ", None)):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setMinimumHeight(36)
            grp2.addButton(b)
            if gains is not None:
                b.clicked.connect(lambda _c=False, g=gains: self.eq_preset(g, kr.PRESET_CUSTOM))
            else:
                b.clicked.connect(lambda _c=False: self._eq_buttons())
            self.eq_btns[key] = b
            row.addWidget(b, 1)
        reset = QPushButton("Réinitialiser")
        reset.setFlat(True)
        reset.clicked.connect(lambda: self.eq_preset([0] * 10, kr.PRESET_CUSTOM))
        row.addWidget(reset)
        eq.body.addLayout(row)
        eq.body.addWidget(self.eq_graph)
        p.add_card(eq, 1220)
        cols = QHBoxLayout()
        cols.setSpacing(20)
        gp = Card("Profils de jeu")
        gp.body.addWidget(note("Votre égaliseur audio préféré se charge automatiquement lorsqu'un jeu est en tête de "
                               "liste. Les profils par application se règlent dans l'onglet « Jeux associés »."))
        gp.body.addStretch(1)
        left = QVBoxLayout()
        left.addWidget(gp, 1)
        right = QVBoxLayout()
        right.setSpacing(20)
        vc = Card("Volume", toggle=True)
        self.sys_vol = vc.toggle
        cur = audio_get()
        self.sys_vol.setChecked(not cur[1] if cur else True)
        self.sys_vol.toggled.connect(lambda on: audio_mute(not on))
        self.vol_slider = GreenSlider(0, 100, cur[0] if cur else 0)
        self.vol_slider.setEnabled(cur is not None)
        self.vol_timer = QTimer(self)
        self.vol_timer.setSingleShot(True)
        self.vol_timer.timeout.connect(lambda: audio_set(self.vol_slider.value()))
        self.vol_slider.valueChanged.connect(lambda _v: self.vol_timer.start(60))
        vc.body.addWidget(self.vol_slider)
        vc.body.addWidget(self._link("Mixeur de volume", ("pavucontrol", "gnome-control-center sound")))
        vc.body.addWidget(QLabel("ÉQUILIBRE JEU/CHAT"))
        self.bal_slider = GreenSlider(0, 100, 50)
        self.bal_slider.sliderReleased.connect(self.balance_set)
        vc.body.addWidget(self.bal_slider)
        lab = QHBoxLayout()
        lab.addWidget(QLabel("PLUS DE CHAT"))
        lab.addStretch(1)
        lab.addWidget(QLabel("PLUS DE JEU"))
        vc.body.addLayout(lab)
        right.addWidget(vc)
        pc = Card("Propriétés du son")
        pc.body.addWidget(self._link("Ouvrir les paramètres de son du système",
                                     ("gnome-control-center sound", "pavucontrol")))
        right.addWidget(pc)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        holder = QWidget()
        holder.setLayout(cols)
        p.lay.addWidget(centered(holder, 1220))
        p.finish()
        return p

    ENH_MODES = (
        ("normalize", "NORMALISATION DU SON",
         "Amplifie les sons faibles tels que les pas et les dialogues à voix basse.", ""),
        ("bass", "BOOST DES BASSES", "Améliore les sons basse fréquence de votre appareil.", ""),
        ("voice", "CLARTÉ VOCALE", "Améliore la qualité audio pour des discussions claires et facilement compréhensibles.",
         "Remarque : les niveaux de basse seront réduits."),
    )

    def _pane_enhance(self):
        p = Page()
        p.lay.setContentsMargins(0, 24, 0, 30)
        c = Card("Amélioration de l'audio", toggle=True)
        self.enh_toggle = c.toggle
        self.enh_toggle.toggled.connect(lambda _o: self.enh_save())
        row = QHBoxLayout()
        self.enh_btns = {}
        grp = QButtonGroup(self)
        for key, label, _d, _n in self.ENH_MODES:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setMinimumHeight(40)
            grp.addButton(b)
            b.clicked.connect(lambda _c=False: self.enh_save())
            self.enh_btns[key] = b
            row.addWidget(b, 1)
        c.body.addLayout(row)
        self.enh_desc = QLabel()
        self.enh_desc.setWordWrap(True)
        c.body.addWidget(self.enh_desc)
        self.enh_slider = GreenSlider(0, 100, 55)
        self.enh_slider.sliderReleased.connect(lambda _v: self.enh_save())
        c.body.addWidget(self.enh_slider)
        lab = QHBoxLayout()
        lab.addWidget(QLabel("BASSE"))
        lab.addStretch(1)
        lab.addWidget(QLabel("ÉLEVÉE"))
        c.body.addLayout(lab)
        p.add_card(c, 640)
        p.finish()
        return p

    def _enh_mode(self):
        return next((k for k, b in self.enh_btns.items() if b.isChecked()), "normalize")

    def _enh_text(self):
        for key, _l, desc, extra in self.ENH_MODES:
            if key == self._enh_mode():
                self.enh_desc.setText(desc + (f"<br><span style='color:#9a9a9a'>{extra}</span>" if extra else ""))

    def enh_save(self):
        self.vals["enh_on"] = bool(self.enh_toggle.isChecked())
        self.vals["enh_mode"] = self._enh_mode()
        self.vals["enh_level"] = int(self.enh_slider.value())
        for k in ("enh_on", "enh_mode", "enh_level"):
            kr.save_value(k, self.vals[k])
        self._enh_text()
        self.msg.setText("Amélioration de l'audio enregistrée dans l'application (pas encore envoyée au casque).")

    MIC_MODES = (
        ("normalize", "NORMALISATION\nDU VOLUME",
         "La Normalisation du volume garantit des niveaux de sortie audio constants en réduisant les bruits forts "
         "soudains et en augmentant les sons plus doux."),
        ("clarity", "CLARTÉ VOCALE", "La Clarté vocale isole et augmente le volume de la plage vocale pour le micro."),
        ("noise", "ANNULATION DU\nBRUIT DU MICRO",
         "L'annulation active du bruit du micro utilise un microphone discret pour éliminer le bruit environnant et "
         "assurer des communications claires comme de l'eau de roche."),
        ("gate", "PORTAIL VOCAL", "Contrôler le seuil de l'entrée microphone. Un seuil plus bas permettra "
                                  "d'enregistrer plus de sons."),
    )

    def _dim(self, widget, on):
        eff = QGraphicsOpacityEffect(widget)
        eff.setOpacity(1.0 if on else 0.35)
        widget.setGraphicsEffect(eff)
        widget.setEnabled(on)

    def _pane_mic(self):
        p = Page()
        p.lay.setContentsMargins(0, 24, 0, 30)
        cols = QHBoxLayout()
        cols.setSpacing(20)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(20)
        right.setSpacing(20)
        # Microphone
        mc = Card("Microphone", toggle=True)
        self.mic_toggle = mc.toggle
        self.mic_toggle.toggled.connect(self.mic_save)
        cur = mic_get()
        self.mic_slider = GreenSlider(0, 100, cur[0] if cur else 80)
        self.mic_slider.sliderReleased.connect(lambda _v: self.mic_save())
        mc.body.addWidget(self.mic_slider)
        mrow = QHBoxLayout()
        test = QPushButton("TEST DU MICRO")
        test.setEnabled(False)
        test.setToolTip("Pas encore géré : utilise les paramètres de son du système pour tester le micro.")
        mrow.addWidget(test)
        mrow.addWidget(note("À activer pour tester les paramètres audio du micro"), 1)
        mc.body.addLayout(mrow)
        left.addWidget(mc)
        # Amélioration du micro
        ec = Card("Amélioration du micro", toggle=True)
        self.mic_enh_toggle = ec.toggle
        self.mic_enh_toggle.toggled.connect(self.mic_save)
        self.mic_enh_body = QWidget()
        eb = QVBoxLayout(self.mic_enh_body)
        eb.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.mic_enh_btns = {}
        grp = QButtonGroup(self)
        for key, label, _d in self.MIC_MODES:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setMinimumHeight(56)
            grp.addButton(b)
            b.clicked.connect(lambda _c=False: self.mic_save())
            self.mic_enh_btns[key] = b
            row.addWidget(b, 1)
        eb.addLayout(row)
        self.mic_enh_desc = QLabel()
        self.mic_enh_desc.setWordWrap(True)
        eb.addWidget(self.mic_enh_desc)
        self.mic_enh_level = QWidget()
        lv = QVBoxLayout(self.mic_enh_level)
        lv.setContentsMargins(0, 0, 0, 0)
        self.mic_enh_slider = GreenSlider(0, 100, 55)
        self.mic_enh_slider.sliderReleased.connect(lambda _v: self.mic_save())
        lv.addWidget(self.mic_enh_slider)
        lab = QHBoxLayout()
        lab.addWidget(QLabel("BASSE"))
        lab.addStretch(1)
        lab.addWidget(QLabel("ÉLEVÉE"))
        lv.addLayout(lab)
        eb.addWidget(self.mic_enh_level)
        self.mic_gate_box = QWidget()
        gl = QHBoxLayout(self.mic_gate_box)
        gl.setContentsMargins(0, 0, 0, 0)
        self.mic_gate_btns = []
        g2 = QButtonGroup(self)
        for label in ("Basse", "Moyen", "Élevée"):
            b = QPushButton(label)
            b.setObjectName("pill")
            b.setCheckable(True)
            g2.addButton(b)
            b.clicked.connect(lambda _c=False: self.mic_save())
            self.mic_gate_btns.append(b)
            gl.addWidget(b)
        gl.addStretch(1)
        eb.addWidget(self.mic_gate_box)
        ec.body.addWidget(self.mic_enh_body)
        left.addWidget(ec)
        left.addStretch(1)
        # Égaliseur du micro
        qc = Card("Égaliseur du micro")
        prow = QHBoxLayout()
        self.mic_eq_btns = {}
        g3 = QButtonGroup(self)
        for key, icon, gains in keq.MIC_PRESETS:
            b = QPushButton(icon)
            b.setCheckable(True)
            b.setMinimumHeight(36)
            g3.addButton(b)
            b.clicked.connect(lambda _c=False, g=gains: self.mic_eq_set(g))
            self.mic_eq_btns[key] = b
            prow.addWidget(b, 1)
        qc.body.addLayout(prow)
        self.mic_eq = keq.MicEq()
        self.mic_eq.changed.connect(lambda _g: self._mic_eq_buttons())
        self.mic_eq.released.connect(lambda _g: self.mic_save())
        qc.body.addWidget(self.mic_eq)
        right.addWidget(qc)
        # Surveillance du micro
        sc = Card("Surveillance du micro (effet local)", toggle=False)
        self.mon_toggle = sc.toggle
        self.mon_toggle.toggled.connect(self.mic_save)
        self.mon_body = QWidget()
        sb = QVBoxLayout(self.mon_body)
        sb.setContentsMargins(0, 0, 0, 0)
        sb.addWidget(note("Écoutez votre microphone directement par le biais de votre casque sans aucune amplification."))
        sb.addWidget(note("Lorsque cette option est activée, le microphone reste actif et l'appareil ne passe pas en "
                          "mode Économie d'énergie sans fil."))
        self.mon_slider = GreenSlider(0, 15, 8)
        self.mon_slider.sliderReleased.connect(lambda _v: self.mic_save())
        sb.addWidget(self.mon_slider)
        ml = QHBoxLayout()
        ml.addWidget(QLabel("0"))
        ml.addStretch(1)
        ml.addWidget(QLabel("15"))
        sb.addLayout(ml)
        sc.body.addWidget(self.mon_body)
        right.addWidget(sc)
        right.addStretch(1)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        holder = QWidget()
        holder.setLayout(cols)
        p.lay.addWidget(centered(holder, 1220))
        p.finish()
        return p

    def _mic_mode(self):
        return next((k for k, b in self.mic_enh_btns.items() if b.isChecked()), "normalize")

    def _mic_eq_buttons(self):
        key = keq.mic_preset_of(self.mic_eq.values())
        if key in self.mic_eq_btns:
            self.mic_eq_btns[key].setChecked(True)
        else:
            for b in self.mic_eq_btns.values():
                b.setAutoExclusive(False)
                b.setChecked(False)
                b.setAutoExclusive(True)

    def _mic_view(self):
        """Montre ou grise les zones selon les interrupteurs et le mode choisi."""
        mode = self._mic_mode()
        self.mic_enh_desc.setText(next(d for k, _l, d in self.MIC_MODES if k == mode))
        self.mic_enh_level.setVisible(mode != "gate")
        self.mic_gate_box.setVisible(mode == "gate")
        self._dim(self.mic_enh_body, bool(self.mic_enh_toggle.isChecked()))
        self._dim(self.mon_body, bool(self.mon_toggle.isChecked()))

    def _mic_load(self):
        v = self.vals
        widgets = (self.mic_toggle, self.mic_enh_toggle, self.mon_toggle)
        for w in widgets:
            w.blockSignals(True)
        self.mic_toggle.setChecked(bool(v.get("mic_on", True)))
        self.mic_enh_toggle.setChecked(bool(v.get("mic_enh_on", True)))
        self.mon_toggle.setChecked(bool(v.get("mon_on", False)))
        for w in widgets:
            w.blockSignals(False)
        self.mic_slider.setValue(int(v.get("mic_vol", 80)))
        self.mic_enh_btns.get(v.get("mic_enh_mode"), self.mic_enh_btns["normalize"]).setChecked(True)
        self.mic_enh_slider.setValue(int(v.get("mic_enh_level", 55)))
        self.mic_gate_btns[max(0, min(2, int(v.get("mic_gate", 0))))].setChecked(True)
        self.mic_eq.set_values(v.get("mic_eq") or keq.MIC_PRESETS[1][2])
        self._mic_eq_buttons()
        self.mon_slider.setValue(int(v.get("mon_level", 8)))
        self._mic_view()

    def mic_eq_set(self, gains):
        self.mic_eq.set_values(gains)
        self._mic_eq_buttons()
        self.mic_save()

    def mic_save(self, *_):
        self.vals["mic_on"] = bool(self.mic_toggle.isChecked())
        self.vals["mic_vol"] = int(self.mic_slider.value())
        self.vals["mic_enh_on"] = bool(self.mic_enh_toggle.isChecked())
        self.vals["mic_enh_mode"] = self._mic_mode()
        self.vals["mic_enh_level"] = int(self.mic_enh_slider.value())
        self.vals["mic_gate"] = next((i for i, b in enumerate(self.mic_gate_btns) if b.isChecked()), 0)
        self.vals["mic_eq"] = self.mic_eq.values()
        self.vals["mon_on"] = bool(self.mon_toggle.isChecked())
        self.vals["mon_level"] = int(self.mon_slider.value())
        for k in ("mic_on", "mic_vol", "mic_enh_on", "mic_enh_mode", "mic_enh_level", "mic_gate", "mic_eq",
                  "mon_on", "mon_level"):
            kr.save_value(k, self.vals[k])
        mic_set(self.vals["mic_vol"], not self.vals["mic_on"])      # le volume et le muet du micro passent par le système
        self._mic_view()
        self.msg.setText("Micro : volume et coupure appliqués au système ; le reste est enregistré dans l'application "
                         "(pas encore envoyé au casque).")

    def _auto_dim(self):
        """Toutes les cartes à interrupteur se grisent quand il est éteint (sauf celles du micro, qui le font déjà)."""
        own = (self.mic_enh_toggle, self.mon_toggle)
        for card in self.findChildren(Card):
            if card.toggle is not None and card.toggle not in own:
                card.enable_dim()

    def _refresh_dims(self):
        for card in self.findChildren(Card):
            card.refresh_dim()

    @staticmethod
    def _compact(page):
        """Resserre les cartes pour que l'onglet tienne dans la fenêtre sans défilement."""
        page.lay.setContentsMargins(0, 10, 0, 14)
        for card in page.widget().findChildren(Card):
            card.layout().setContentsMargins(28, 14, 28, 14)
            card.layout().setSpacing(6)
            card.body.setSpacing(6)
        return page

    def _pane_haptic(self):
        p = Page()
        p.lay.setContentsMargins(0, 24, 0, 30)
        cols = QHBoxLayout()
        cols.setSpacing(20)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(20)
        right.setSpacing(20)
        # Intensité haptique
        hc = Card("Intensité haptique", toggle=True)
        self.hap_toggle = hc.toggle
        self.hap_toggle.toggled.connect(lambda _o: self.apply_haptic())
        hc.body.addWidget(note("Permet de régler la force de l'haptique de l'appareil."))
        hc.body.addWidget(self.hap_slider)
        lab = QHBoxLayout()
        lab.addWidget(QLabel("BASSE"))
        lab.addStretch(1)
        lab.addWidget(QLabel("ÉLEVÉE"))
        hc.body.addLayout(lab)
        self.hap_audio = QCheckBox("Audio en haptique (cet appareil)")
        self.hap_audio.toggled.connect(lambda _o: self.hap_save())
        hc.body.addWidget(self.hap_audio)
        left.addWidget(hc)
        left.addStretch(1)
        # Profil audio en haptique
        pc = Card("Profil audio en haptique")
        pc.body.addWidget(note("Sélectionnez la façon dont Haptiques HD Razer Sensa convertit l'audio en haptique en "
                               "utilisant des préréglages ou en personnalisant les vôtres."))
        body = QHBoxLayout()
        btns = QVBoxLayout()
        self.hap_btns = {}
        grp = QButtonGroup(self)
        for key, label in [(k, n) for k, n, *_ in khp.PROFILES] + [("custom", "PERSONNALISÉ")]:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setMinimumHeight(36)
            grp.addButton(b)
            b.clicked.connect(lambda _c=False, k=key: self.hap_profile_set(k))
            self.hap_btns[key] = b
            btns.addWidget(b)
        btns.addStretch(1)
        body.addLayout(btns, 1)
        info = QFrame()
        info.setObjectName("card")
        il = QVBoxLayout(info)
        self.hap_info = QLabel()
        self.hap_info.setWordWrap(True)
        self.hap_info.setObjectName("muted")
        il.addWidget(self.hap_info)
        custom = QPushButton("PERSONNALISER")
        custom.clicked.connect(self.hap_customize)
        il.addWidget(custom, 0, Qt.AlignmentFlag.AlignHCenter)
        il.addStretch(1)
        body.addWidget(info, 1)
        pc.body.addLayout(body)
        right.addWidget(pc)
        gc = Card("Profils haptiques pour les jeux")
        gc.body.addWidget(note("Votre profil Audio en haptique préféré se chargera automatiquement lorsqu'un jeu sera "
                               "au premier plan. Les profils par application se règlent dans l'onglet « Jeux associés »."))
        right.addWidget(gc)
        right.addStretch(1)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        holder = QWidget()
        holder.setLayout(cols)
        p.lay.addWidget(centered(holder, 1220))
        p.finish()
        return p

    def _hap_info(self):
        key = self.vals.get("hap_profile", "controlled")
        if key == "custom":
            base = self.vals.get("hap_base", "dynamic")
            voice = khp.profile(base)[3]
            self.hap_info.setText(f"Sur la base du : préréglage {khp.BASE_NAMES[base]}\n\n{voice}")
        else:
            _k, _n, desc, voice, _f = khp.profile(key)
            self.hap_info.setText(f"{desc}\n\n{voice}")

    def _hap_load(self):
        key = self.vals.get("hap_profile", "controlled")
        self.hap_btns.get(key, self.hap_btns["controlled"]).setChecked(True)
        self.hap_audio.blockSignals(True)
        self.hap_audio.setChecked(bool(self.vals.get("hap_audio", True)))
        self.hap_audio.blockSignals(False)
        self._hap_info()

    def hap_save(self):
        self.vals["hap_audio"] = bool(self.hap_audio.isChecked())
        for k in ("hap_profile", "hap_base", "hap_max", "hap_gain", "hap_audio"):
            kr.save_value(k, self.vals[k])
        self._hap_info()
        self.msg.setText("Profil haptique enregistré dans l'application (pas encore envoyé au casque).")

    def hap_profile_set(self, key):
        if key == "custom":
            self.vals["hap_profile"] = "custom"
            self.hap_save()
            return
        self.vals["hap_profile"] = key
        self.vals["hap_base"] = key
        self.vals["hap_max"] = khp.profile(key)[4]
        self.vals["hap_gain"] = 100
        self.hap_save()
        self._commit("hap_profile", key, "Profil haptique", lambda: kr.send(kr.cmd_haptic_profile(kr.HAPTIC_PROFILES[key])))

    def hap_customize(self):
        dlg = khp.HapticDialog(self, self.vals.get("hap_base", "dynamic"), int(self.vals.get("hap_max", 200)),
                               int(self.vals.get("hap_gain", 100)))
        if dlg.exec():
            base, fmax, gain = dlg.result_values()
            self.vals.update({"hap_profile": "custom", "hap_base": base, "hap_max": fmax, "hap_gain": gain})
            self.hap_btns["custom"].setChecked(True)
            self.hap_save()

    def _pane_screen(self):
        p = Page()
        p.lay.setContentsMargins(0, 24, 0, 30)
        ac = Card("Affichage de l'écran d'accueil", toggle=True)
        self.acc_on = ac.toggle
        self.acc_on.toggled.connect(self.acc_toggled)
        ac.body.addWidget(note("Personnalisez l'affichage de l'écran d'accueil qui apparaît après une période d'inactivité. "
                               "Les images et animations personnelles ne sont pas encore gérées : seuls les modèles "
                               "d'origine sont proposés."))
        ac.body.addWidget(self.acc_tiles)
        p.add_card(ac, 1220)
        cols = QHBoxLayout()
        cols.setSpacing(20)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(20)
        right.setSpacing(20)
        c = Card("Luminosité de l'écran OLED")
        c.body.addWidget(note("Cette fonction s'applique à l'ensemble de l'écran OLED."))
        c.body.addWidget(self.oled_slider)
        rng = QHBoxLayout()
        rng.addWidget(QLabel(str(kr.OLED_MIN)))
        rng.addStretch(1)
        rng.addWidget(QLabel(str(kr.OLED_MAX)))
        c.body.addLayout(rng)
        left.addWidget(c)
        lc = Card("Langue de l'écran OLED")
        lc.body.addWidget(QLabel("Sélectionnez une langue"))
        lrow = QHBoxLayout()
        lrow.addWidget(self.lang_combo, 1)
        lrow.addWidget(self.lang_btn)
        lc.body.addLayout(lrow)
        lc.body.addWidget(note("La mise à jour de la langue de l'écran OLED peut prendre jusqu'à 5 minutes. Assurez-vous "
                               "que votre appareil est connecté et ne touchez pas au casque pendant ce temps."))
        lc.body.addWidget(self.lang_status)
        if self.lang_combo.count():                     # images de langue présentes (voir rc_extras)
            left.addWidget(lc)
        else:
            lc.setParent(self)
            lc.hide()
        left.addStretch(1)
        dc = Card("Délai d'affichage de l'écran d'accueil")
        dc.body.addWidget(note("Personnalisez le délai (secondes) avant l'affichage de l'écran d'accueil."))
        dc.body.addWidget(self.home_combo)
        right.addWidget(dc)
        rc_ = Card("Réduire la luminosité de l'écran OLED")
        rc_.body.addWidget(note("Réduire la luminosité de l'écran OLED après (minutes) d'inactivité."))
        rc_.body.addWidget(self.dim_combo)
        right.addWidget(rc_)
        tc = Card("Options de temporisation de l'écran")
        tc.body.addWidget(note("Réglez l'économiseur d'écran qui apparaîtra lorsque l'écran OLED s'estompera. "
                               ""))
        tc.body.addWidget(self.saver_tiles)
        right.addWidget(tc)
        right.addStretch(1)
        cols.addLayout(left, 1)
        cols.addLayout(right, 1)
        holder = QWidget()
        holder.setLayout(cols)
        p.lay.addWidget(centered(holder, 1220))
        p.finish()
        return p

    def saver_set(self, i):
        self.vals["oled_saver"] = int(i)
        kr.save_value("oled_saver", int(i))
        self._commit("oled_saver", int(i), "Économiseur d'écran", lambda: kr.set_saver(int(i)))

    # -- langue de l'écran : envoi long, fait dans un fil séparé ; la fenêtre lit l'avancement toutes les 300 ms
    def lang_start(self, name):
        if self.lang_state is not None and self.lang_state.get("end") is None:
            return
        texte = "en anglais (d'origine)" if name == "anglais" else "en " + self.lang_combo.currentText().split(" — ")[0]
        if QMessageBox.question(self, "Langue de l'écran",
                                f"Mettre l'écran du casque {texte} ?\n\nL'envoi dure environ 5 minutes. "
                                "Ne débranche pas et n'éteins pas le casque pendant ce temps.") \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            data = kl.load_named(name)
        except kr.KrakenError as e:
            self.lang_status.setText(f"Échec : {e}")
            return
        state = {"done": 0, "total": 1, "text": "Démarrage…", "end": None}
        self.lang_state = state

        def progress(done, total, text):
            state.update(done=done, total=total, text=text)

        def work():
            try:
                kl.upload(data, kl.index_for(name), progress=progress)
                state["end"] = ""
            except Exception as e:  # noqa: BLE001 — affiché tel quel à l'écran
                state["end"] = str(e) or e.__class__.__name__
        self.lang_combo.setEnabled(False)
        self.lang_btn.setEnabled(False)
        threading.Thread(target=work, daemon=True).start()
        self.lang_timer.start(300)
        self.lang_poll()

    def lang_poll(self):
        st_ = self.lang_state
        if st_ is None:
            return
        if st_["end"] is None:
            self.lang_status.setText(st_["text"])
            return
        self.lang_timer.stop()
        self.lang_combo.setEnabled(True)
        self.lang_btn.setEnabled(True)
        if st_["end"] == "":
            self.lang_status.setText("Langue envoyée. Si l'écran affiche encore l'ancienne langue, éteins puis rallume le casque.")
        else:
            self.lang_status.setText(f"Échec : {st_['end']}. Relance l'envoi (ou reviens à l'anglais d'origine).")

    def _pane_light(self):
        p = Page()
        p.lay.setContentsMargins(0, 24, 0, 30)
        bc = Card("Luminosité", toggle=True)
        self.lt_on = bc.toggle
        self.lt_on.toggled.connect(lambda _o: self.lt_save())
        self.lt_slider = GreenSlider(0, 100, 23)
        self.lt_slider.sliderReleased.connect(lambda _v: self.lt_save())
        bc.body.addWidget(self.lt_slider)
        rng = QHBoxLayout()
        rng.addWidget(QLabel("0"))
        rng.addStretch(1)
        rng.addWidget(QLabel("100"))
        bc.body.addLayout(rng)
        p.add_card(bc, 1220)
        ec = Card("Effets")
        ec.body.addWidget(note("Les couleurs et les effets du casque se règlent dans l'onglet Chroma, avec les autres appareils."))
        p.add_card(ec, 1220)
        p.finish()
        return p

    def _lt_load(self):
        self.lt_on.blockSignals(True)
        self.lt_on.setChecked(bool(self.vals.get("lt_on", True)))
        self.lt_on.blockSignals(False)
        self.lt_slider.setValue(int(self.vals.get("lt_level", 23)))

    def lt_save(self, *_):
        on, level = bool(self.lt_on.isChecked()), int(self.lt_slider.value())
        self.vals["lt_on"] = on
        kr.save_value("lt_on", on)
        self._commit("lt_level", level, "Luminosité", lambda: kr.set_light_brightness(level, on))

    def _pane_power(self):
        p = Page()
        p.lay.setContentsMargins(0, 24, 0, 30)
        c = Card("Économie d'énergie sans fil", toggle=True)
        self.pw_toggle = c.toggle
        self.pw_toggle.toggled.connect(lambda _o: self.apply_power())
        c.body.addWidget(note("L'appareil s'éteint après (minutes) d'inactivité lorsqu'il fonctionne sur batterie."))
        c.body.addWidget(self.pw_row)
        p.add_card(c, 640)
        p.finish()
        return p

    # -- panneaux de la page Son
    def _eq_buttons(self):
        """Allume le bouton du préréglage qui correspond à la courbe affichée."""
        key = keq.preset_of(self.eq_graph.values())
        if key in self.eq_btns:
            self.eq_btns[key].setChecked(True)

    def balance_set(self, v):
        self._commit("chat_balance", int(v), "Équilibre jeu/chat", lambda: kr.send(kr.cmd_chat_balance(int(v))))

    @staticmethod
    def _link(text, commands):
        b = QPushButton(text)
        b.setFlat(True)
        b.setStyleSheet("text-align: left; text-decoration: underline; border: none; padding: 2px 0;")

        def go():
            for c in commands:
                parts = c.split()
                if shutil.which(parts[0]):
                    subprocess.Popen(parts, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                    return
        b.clicked.connect(go)
        return b

    def son_open(self, which):
        """Ouvre le panneau du côté cliqué, juste sous le haut de l'illustration, par-dessus les cartes."""
        inner = self.son_page.widget()
        top = self.son_hero.mapTo(inner, QPoint(0, 0)).y() + 8
        width = inner.width()
        self.vol_panel.close_panel()
        self.eq_panel.close_panel()
        if which == "volume":
            self.vol_panel.move(max(10, width // 2 - 640), top)
            self.vol_panel.open_with(self.vals.get("quick_modes") or [1])
        else:
            self.eq_panel.move(max(10, min(width - 310, width // 2 + 340)), top)
            self.eq_panel.open_with(self.vals.get("eq_button") or "eq")
        self.son_hero.set_selected(which)

    def vol_saved(self):
        modes = sorted(self.vol_panel.result)
        self._commit("quick_modes", modes, "Modes d'accès rapide", lambda: kr.set_quick_modes(modes))

    def eq_saved(self):
        func = self.eq_panel.result
        self.vals["eq_button"] = func
        kr.save_value("eq_button", func)
        if self.store is not None:
            prof = self.store.cfg["profiles"].get(self.store.current)
            if isinstance(prof, dict):
                prof["kraken"] = dict(self.vals)
                self.store.save(self)
        self.msg.setText("Bouton du casque : enregistré (pas encore envoyé au casque).")

    # -- actions
    def refresh_battery(self):
        b = kr.battery()
        self.batt.setText("" if b is None else f"{b} %")

    def _commit(self, key, value, label, fn):
        self.vals[key] = value
        kr.save_value(key, value)
        if self.store is not None:
            prof = self.store.cfg["profiles"].get(self.store.current)
            if isinstance(prof, dict):
                prof["kraken"] = dict(self.vals)
                self.store.save(self)
        try:
            n = fn()
        except kr.KrakenError as e:
            self.msg.setText(f"Échec : {e}")
            return
        self.msg.setText(f"{label} : envoyé au casque." if n else f"{label} : envoyé, mais le casque n'a pas confirmé.")

    def apply_eq(self):
        gains = self.eq_graph.values()
        self._commit("eq", gains, "Égaliseur", lambda: kr.set_eq(gains))

    def eq_preset(self, gains, preset):
        gains = list(gains)
        self.eq_graph.set_values(gains)
        self._eq_buttons()
        self._commit("eq", gains, "Égaliseur", lambda: kr.set_eq(gains, preset))

    def apply_haptic(self):
        on, lvl = bool(self.hap_toggle.isChecked()), int(self.hap_slider.value())
        self.vals["haptic_on"] = on
        self._commit("haptic_level", lvl, "Haptique", lambda: kr.set_haptic(on, lvl))

    def apply_oled(self, key, value):
        fn = {"oled": lambda: kr.set_oled(brightness=value), "home_delay": lambda: kr.set_oled(home_delay=value),
              "dim_delay": lambda: kr.set_oled(dim_delay=value)}[key]
        self._commit(key, value, "Écran OLED", fn)

    def _acc_send(self, mode, idx, label):
        try:
            if mode == kh.SYSINFO:
                kslides.sync(self.sys_cfg)
                self._slide_date = kslides.date_text(self.sys_cfg)
            if mode == kh.EMOJI:
                return self._emoji_async(idx)
            elif mode == kh.BANNER:
                sig = kban.signature(self.banner_cfg)
                n = kban.send(self.banner_cfg, image=sig != getattr(self, "_banner_sig", None))
                self._banner_sig = sig
            else:
                n = kh.set_home(mode, idx, cfg=self.sys_cfg if mode == kh.SYSINFO else (self.audio_cfg if mode == kh.AUDIO else None))
        except kr.KrakenError as e:
            self.msg.setText(f"Échec : {e}")
            return False
        self.msg.setText(f"{label} : envoyé au casque." if n else f"{label} : envoyé, mais le casque n'a pas confirmé.")
        return True

    def _emoji_async(self, idx):
        """Envoie l'émoticône en arrière-plan (environ 10 secondes : la fenêtre ne doit pas se figer)."""
        th = getattr(self, "_emoji_thread", None)
        if th is not None and th.is_alive():
            self.msg.setText("Une émoticône est déjà en cours d'envoi, patiente quelques secondes.")
            return False
        self._emoji_res = None

        self._emoji_prog = (0, 1)
        self._emoji_t0 = time.monotonic()
        self._emoji_dlg = ProgressDialog(self)

        def work():
            try:
                self._emoji_res = ("ok", kemosend.send(
                    idx, progress=lambda d, t: setattr(self, "_emoji_prog", (d, t)),
                    cancel=lambda: self._emoji_dlg.cancelled))
            except Exception as e:  # noqa: BLE001 : le résultat est montré à l'utilisateur
                self._emoji_res = ("err", str(e))

        self._emoji_thread = threading.Thread(target=work, daemon=True)
        self._emoji_thread.start()
        long = kemosend.animation(idx) is not None
        self.msg.setText("Émoticône animée : envoi au casque (environ 2 minutes, ne touche pas au boîtier)…" if long
                         else "Émoticône : envoi au casque (une dizaine de secondes)…")
        QTimer.singleShot(150, self._emoji_poll)
        self._emoji_dlg.show()
        return True

    def _emoji_poll(self):
        if self._emoji_thread.is_alive():
            d, t = self._emoji_prog
            if d <= 1:     # le casque efface l'ancienne image (6 à 10 s) avant d'accuser : la barre avance doucement
                self._emoji_dlg.set_progress(min(0.45, (time.monotonic() - self._emoji_t0) / 9 * 0.45), 1)
            else:
                self._emoji_dlg.set_progress(0.5 + 0.5 * d / t, 1)
            QTimer.singleShot(150, self._emoji_poll)
            return
        self._emoji_dlg.finish(bool(self._emoji_res and self._emoji_res[0] == "ok"))
        kind, val = self._emoji_res or ("err", "envoi interrompu")
        self.msg.setText("Émoticône : envoyée au casque." if kind == "ok" else f"Émoticône : échec : {val}")

    def sysmon_tick(self):
        """Informations système : le boîtier dessine les chiffres, l'ordinateur les lui envoie chaque seconde."""
        on = getattr(self, "acc_on", None)
        if self.acc_last[0] != kh.SYSINFO or (on is not None and not on.isChecked()):
            return
        try:
            if getattr(self, "_slide_date", None) not in (None, kslides.date_text(self.sys_cfg)):
                kslides.sync(self.sys_cfg)  # minuit passé : la date dessinée dans l'image a changé
                self._slide_date = kslides.date_text(self.sys_cfg)
            ksm.send_values(self._sysmon, unit=self.sys_cfg.get("unit", "C"))
            self._sysmon_err = None
        except kr.KrakenError as e:
            if str(e) != self._sysmon_err:
                self._sysmon_err = str(e)
                self.msg.setText(f"Informations système non envoyées : {e}")

    def media_tick(self):
        """Compteur audio : envoie au casque le titre du morceau en cours dès qu'il change (informations multimédia)."""
        on = getattr(self, "acc_on", None)
        if self.acc_last[0] != kh.AUDIO or (on is not None and not on.isChecked()) \
                or not self.audio_cfg.get("info_on", True):
            return
        text = kmed.track_text(kmed.current_track())
        if text == self._media_text:
            return
        blank_start = not text and not self._media_text
        self._media_text = text
        if blank_start:
            return
        try:
            kh.set_home(kh.AUDIO, 0, cfg=self.audio_cfg, wait_ack=False)
            kmed.send_text(text)
            kh.set_home(kh.AUDIO, 0, cfg=self.audio_cfg, wait_ack=False)
        except kr.KrakenError as e:
            self.msg.setText(f"Titre du morceau non envoyé : {e}")

    def acc_choose(self, mode, idx):
        if self._acc_send(mode, idx, "Écran d'accueil"):
            self.acc_last = (mode, idx)
            self._media_text = None
            self.acc_tiles.select(mode, idx)
            if not self.acc_on.isChecked():
                self.acc_on.blockSignals(True)
                self.acc_on.setChecked(True)
                self.acc_on.blockSignals(False)

    def acc_edit(self, mode):
        if mode == kh.AUDIO:
            dlg = kam.AudioMeterDialog(self.audio_cfg, self)
            if dlg.exec():
                self.audio_cfg = dlg.config()
                kam.save_config(self.audio_cfg)
                self.acc_choose(kh.AUDIO, 0)
                self.msg.setText("Compteur audio envoyé au casque avec vos options (informations multimédia, position, visualiseur, style).")
            return
        if mode == kh.BANNER:
            dlg = BannerDialog(self.banner_cfg, self)
            if dlg.exec():
                self.banner_cfg = dlg.config()
                kban.save_config(self.banner_cfg)
                self.acc_choose(kh.BANNER, 0)
            return
        if mode != kh.SYSINFO:
            return
        dlg = ksi.SysInfoDialog(self.sys_cfg, self)
        if dlg.exec():
            self.sys_cfg = dlg.config()
            ksi.save_config(self.sys_cfg)
            self.acc_choose(kh.SYSINFO, 0)

    def acc_toggled(self, on):
        mode, idx = self.acc_last if on else (kh.OFF, 0)
        self._acc_send(mode, idx, "Écran d'accueil")

    def apply_power(self):
        m = self.pw_row.currentData() if self.pw_toggle.isChecked() else 0
        self._commit("power_save", m, "Économie d'énergie", lambda: kr.set_power_save(m))

    def prof_remove(self):
        if self.store is None:
            return
        prof = self.store.cfg["profiles"].get(self.store.current)
        if isinstance(prof, dict) and prof.pop("kraken", None) is not None:
            self.store.save(self)
            self.msg.setText(f"Réglages du casque retirés du profil « {self.store.current} ».")
            self.load_vals()


class HomePage(Page):
    def __init__(self, main):
        super().__init__()
        self.main = main
        head = QLabel("APPAREILS DÉTECTÉS")
        head.setObjectName("cardTitle")
        self.lay.setContentsMargins(0, 24, 0, 30)
        self.lay.addWidget(centered(head))
        self.grid_holder = QWidget()
        self.grid = QGridLayout(self.grid_holder)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(14)
        self.lay.addWidget(centered(self.grid_holder))
        self.msg = note("")
        self.lay.addWidget(centered(self.msg))

        self.finish()

    def refresh(self, devs, error):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for i, dev in enumerate(devs):
            kind = kind_of(dev)
            t = QToolButton()
            t.setObjectName("tile")
            t.setIcon(device_icon(ICON_KIND.get(kind, kind), 40))
            t.setIconSize(QSize(40, 40))
            t.setText(f"{dev.name}\n{__import__('rc_i18n').tr(KIND_LABEL[kind])}")
            t.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            t.setFixedSize(230, 120)
            t.setCursor(Qt.CursorShape.PointingHandCursor)
            t.clicked.connect(lambda *_, k=f"dev:{dev.serial}": self.main.open_page(k))
            self.grid.addWidget(t, i // 3, i % 3)
        if error:
            self.msg.setText(error)
        elif not devs:
            self.msg.setText("Aucun appareil Razer détecté par OpenRazer.")
        else:
            self.msg.setText("")


# ------------------------------------------------------------------- fenêtre ----
class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Lumen Control")
        self.resize(1220, 800)
        self.store = ui.Store() if ui else None
        self.hwstate = hw.load_state()
        self.pages, self.dev_keys = {}, []
        root = QWidget()
        root.setObjectName("root")
        root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.tabs = TabStrip()
        v.addWidget(self.tabs)
        v.addWidget(self._header())
        self.stack = QStackedWidget()
        v.addWidget(self.stack, 1)

        self.home = HomePage(self)
        self._add_page("home", "LUMEN CONTROL", self.home)
        self.tabs.add_tab("home", "Lumen", device_icon("neuron", 28), fixed=True)
        if ui is not None:
            self.macros = ui.MacrosPage(self.store)
            self.games = GamesPage(self.store)
            self.store.changed.connect(self._refresh_games)
            self.store.switched.connect(lambda: self._refresh_games(None))
        else:
            self.macros = self._notice("Macros")
            self.games = self._notice("Jeux associés")
        self._add_page("macro", "MACROS", self.macros)
        self.chroma = ChromaPage()
        self._add_page("chroma", "CHROMA", self.chroma)
        self._light_key = None
        if self.store is not None:
            self.store.lighting = self.chroma.studio          # le widget du Studio
            self.chroma.studio.store = self.store
            try:
                sw = self.chroma.studio
                sw.sync_with_store()
                cur = self.store.lighting_for(self.store.current)
                if cur and cur != sw.studio.profile and sw.studio.switch_profile(cur):
                    sw._profile_changed()
            except Exception as e:                       # noqa: BLE001
                print("Profils d'éclairage :", e, file=sys.stderr)
            self.store.switched.connect(self._follow_lighting)
            self.store.changed.connect(self._sync_lighting_names)       # tout profil créé (appareil, programme, jeu…)
            self._light_timer = QTimer(self)
            self._light_timer.timeout.connect(self._daemon_lighting_tick)
            self._light_timer.start(1500)
        self._add_page("games", "JEUX ASSOCIÉS", self.games)
        self.tabs.add_tab("macro", "Macro", badge_icon("M"))
        self.tabs.add_tab("chroma", "Chroma", badge_icon("C"))
        self.tabs.add_tab("games", "Jeux associés", badge_icon("J"))
        self.tabs.changed.connect(self.show_page)
        self._via_seen = set()
        self.tabs.select("home")
        self._presence = QTimer(self)
        self._presence.timeout.connect(self._presence_tick)
        # la fenêtre s'affiche d'abord ; la recherche des appareils (lente : DBus, USB, hidraw) se fait juste après
        QTimer.singleShot(120, self._first_scan)
        self._watch_wake()

    def _watch_wake(self):
        """Réapplique les réglages quand la session est déverrouillée ou que le PC sort de veille : le tapis /
        les appareils sans fil remettent alors leur éclairage par défaut. Filet de sécurité : toutes les 60 s la
        luminosité des appareils du dongle est renvoyée (sans effet visible si elle est déjà bonne)."""
        def wake(*_):
            QTimer.singleShot(2500, self._reapply_all)
        try:
            from PyQt6.QtDBus import QDBusConnection
            ses, sysb = QDBusConnection.sessionBus(), QDBusConnection.systemBus()
            for svc, path, iface in (("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver"),
                                     ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver"),
                                     ("org.cinnamon.ScreenSaver", "/org/cinnamon/ScreenSaver", "org.cinnamon.ScreenSaver")):
                ses.connect(svc, path, iface, "ActiveChanged", lambda active=True: (not active) and wake())
            sysb.connect("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager",
                         "PrepareForSleep", lambda going=True: (not going) and wake())
        except Exception:                                 # noqa: BLE001
            pass
        self._wake_timer = QTimer(self)
        self._wake_timer.timeout.connect(self._keepalive_via)
        self._wake_timer.start(60000)
        self._last_wall = time.time()

    def _reapply_all(self):
        try:
            self._applied = set()
            self.chroma.studio.ensure_playing()
            self._apply_saved(getattr(self, "devs", []) or [])
        except Exception:                                 # noqa: BLE001
            pass

    def _keepalive_via(self):
        try:
            now = time.time()
            jumped = now - getattr(self, "_last_wall", now) > 120   # le PC a dormi
            self._last_wall = now
            if jumped:
                self._reapply_all()
                return
            for d in getattr(self, "devs", []) or []:
                sn = getattr(d, "serial", "") or ""
                st = self.hwstate.get(sn)
                if sn.startswith("via") and st and st.get("brightness") is not None:
                    safe(lambda d=d, st=st: setattr(d, "brightness", float(st["brightness"])))
        except Exception:                                 # noqa: BLE001
            pass

    def _sync_lighting_names(self, *_):
        try:
            self.chroma.studio.sync_with_store()
        except Exception as e:                           # noqa: BLE001
            print("Profils d'éclairage :", e, file=sys.stderr)

    def _lighting_note(self, text):
        try:
            self.chroma.msg.setText(text)
            with open(rc.CONFIG_DIR / "startup.log", "a") as f:
                import time as _t
                f.write("%s éclairage lié : %s\n" % (_t.strftime("%H:%M:%S"), text))
        except Exception:                                # noqa: BLE001
            pass

    def _follow_lighting(self, profile=None):
        """Le profil d'appareil change : le profil d'éclairage lié est appliqué."""
        try:
            self.chroma.studio.sync_with_store()
            prof = profile or self.store.current
            name = self.store.lighting_for(prof)
            if not name:
                self._lighting_note("profil « %s » : aucun profil d'éclairage lié" % prof)
                return
            ok = self.chroma.studio.apply_lighting(name)
            self._lighting_note("profil « %s » → éclairage « %s » %s" % (prof, name, "appliqué" if ok else "NON appliqué"))
        except Exception as e:                           # noqa: BLE001
            self._lighting_note("erreur : %s: %s" % (type(e).__name__, e))

    def _daemon_lighting_tick(self):
        """Le démon active le profil d'un programme (jeu au premier plan) : son éclairage suit."""
        try:
            st = ui.daemon_status() if ui else None
            if not st:
                return
            profs = list(st.get("profiles") or [])
            key = tuple(profs)
            if key == self._light_key:
                return
            first = self._light_key is None
            self._light_key = key
            if first or not profs:
                return
            self._follow_lighting(profs[-1])            # le plus spécifique : le dernier de la liste
        except Exception as e:                           # noqa: BLE001
            self._lighting_note("erreur : %s: %s" % (type(e).__name__, e))

    def _first_scan(self):
        import time as _t
        t0 = _t.time()
        try:
            self.rescan()
        finally:
            dt = _t.time() - t0
            try:
                with open(rc.CONFIG_DIR / "startup.log", "a") as f:
                    f.write("%s première recherche des appareils : %.2f s\n" % (_t.strftime("%Y-%m-%d %H:%M:%S"), dt))
            except OSError:
                pass
            self._presence.start(3000)
            QTimer.singleShot(2500, self.chroma.studio.ensure_playing)

    def _presence_tick(self):
        """Fait apparaître / disparaître la souris et le clavier du tapis selon qu'ils sont allumés."""
        if PRESENCE_PAUSED:
            return
        kr_now = kr.usb_present()                       # casque branché / débranché : apparaît tout seul
        if kr_now != getattr(self, "_kr_seen", kr_now):
            self._kr_seen = kr_now
            self.rescan()
            return
        self._kr_seen = kr_now
        serials = razer_serials()                       # appareil OpenRazer (enceintes, base…) branché / rebranché
        if serials is not None:
            before, self._razer_seen = getattr(self, "_razer_seen", None), serials
            if before is not None and serials != before:
                self.rescan()
                return
        if not hf.usb_present():
            return
        now = via_online()
        if now is not None and now != self._via_seen:
            self.rescan()

    def _notice(self, name):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(note(f"« {name} » est indisponible : python-evdev est manquant ({REMAP_ERROR}). "
                           "Installe-le (paquet python3-evdev) puis relance l'application."))
        lay.addStretch(1)
        return w

    def _header(self):
        bar = QFrame()
        bar.setObjectName("subbar")
        bar.setFixedHeight(50)
        h = QHBoxLayout(bar)
        h.setContentsMargins(20, 0, 20, 0)
        for glyph, slot in (("‹", lambda *_: self.tabs.step(-1)), ("›", lambda *_: self.tabs.step(1)),
                            ("⟳", lambda *_: self.refresh_all())):
            b = QToolButton()
            b.setObjectName("arrow")
            b.setText(glyph)
            b.clicked.connect(slot)
            h.addWidget(b)
        h.addStretch(1)
        self.title = QLabel("LUMEN CONTROL")
        self.title.setObjectName("title")
        h.addWidget(self.title)
        h.addStretch(1)
        gear = QToolButton()
        gear.setObjectName("arrow")
        gear.setText("⚙")
        gear.setToolTip("Paramètres : périphériques interceptés, OpenRazer")
        gear.clicked.connect(lambda *_: self.settings())
        h.addWidget(gear)
        return bar

    def _add_page(self, key, title, widget):
        self.stack.addWidget(widget)
        self.pages[key] = (widget, title)

    hide_on_close = False     # vrai quand l'icône de la zone de notification est active

    def closeEvent(self, ev):
        if self.hide_on_close:
            ev.ignore()
            self.hide()
        else:
            try:
                self.chroma.shutdown()
            except Exception:                           # noqa: BLE001
                pass
            ev.accept()

    def show_page(self, key):
        if key in self.pages:
            widget, title = self.pages[key]
            self.stack.setCurrentWidget(widget)
            self.title.setText(title)

    def open_page(self, key):
        self.tabs.select(key)

    def _refresh_games(self, source):
        if ui is not None and source is not self.games:
            self.games.reload_profiles(self.games.cur_profile())

    # -- appareils
    def rescan(self):
        for key in self.dev_keys:
            widget, _ = self.pages.pop(key)
            self.stack.removeWidget(widget)
            widget.deleteLater()
        self.dev_keys = []
        self.tabs.clear_prefix("dev:")
        mgr, error = hw.get_manager()
        devs = list(mgr.devices) if mgr is not None else []
        devs.sort(key=lambda d: KIND_ORDER.index(kind_of(d)))
        for dev in devs:
            kind = kind_of(dev)
            key = f"dev:{dev.serial}"
            stt = self.hwstate.setdefault(dev.serial, hw.default_dev_state())
            page = DevicePage(dev, kind, stt, self.save_hw, self.store, self.sync_lighting,
                              lambda *_: self.open_page("games"))
            self._add_page(key, dev.name.upper(), page)
            self.dev_keys.append(key)
            self.tabs.add_tab(key, dev.name, device_icon(ICON_KIND.get(kind, kind), 26))
        if hf.usb_present():
            pad = hf.PadDevice()
            key = f"dev:{pad.serial}"
            self._add_page(key, pad.name.upper(), PadPage())
            self.dev_keys.append(key)
            self.tabs.add_tab(key, pad.name, device_icon("mousemat", 26))
            devs.append(pad)
            devs.sort(key=lambda d: KIND_ORDER.index(kind_of(d)))
            try:
                import rc_hyperflux_sync as _hs
                known = " ".join(str(getattr(d, "name", "")).lower() for d in devs)
                self._via_seen = via_online() or set()
                for pid in sorted(self._via_seen):
                    kind = {0x00AB: "mouse", 0x0290: "keyboard"}.get(pid)
                    nm = _hs.name(pid)
                    if kind is None or nm.split("Razer ")[-1].lower() in known:
                        continue
                    import rc_hyperflux_devices as _hd
                    vdev = _hd.ViaDevice(pid, nm, kind)
                    vkey = "dev:" + vdev.serial
                    vst = self.hwstate.setdefault(vdev.serial, hw.default_dev_state())
                    self._add_page(vkey, nm.upper(), DevicePage(vdev, kind, vst, self.save_hw, self.store,
                                                                self.sync_lighting, lambda *_: self.open_page("games")))
                    self.dev_keys.append(vkey)
                    self.tabs.add_tab(vkey, nm, device_icon(ICON_KIND.get(kind, kind), 26))
                    devs.append(vdev)
                devs.sort(key=lambda d: KIND_ORDER.index(kind_of(d)))
            except Exception:                           # noqa: BLE001
                pass
        if kr.usb_present():
            hs = kr.KrakenDevice()
            dup = any("kraken" in str(getattr(d, "name", "")).lower() for d in devs)
            title = hs.name + (" (réglages)" if dup else "")
            key = f"dev:{hs.serial}"
            self._add_page(key, title.upper(), KrakenPage(self.store, lambda *_: self.open_page("games")))
            self.dev_keys.append(key)
            self.tabs.add_tab(key, title, device_icon("headset", 26))
            if not dup:
                devs.append(hs)
                devs.sort(key=lambda d: KIND_ORDER.index(kind_of(d)))
        self.devs = devs
        self._razer_seen = frozenset(str(d.serial) for d in mgr.devices) if mgr is not None else None
        self._apply_saved(devs)
        self.home.refresh(devs, error)
        try:
            self.chroma.refresh_devices()
        except Exception:                               # noqa: BLE001
            pass
        if self.tabs.current_key and self.tabs.current_key not in self.pages:
            self.tabs.select("home")

    def _apply_saved(self, devs):
        """Réapplique luminosité / DPI / fréquence enregistrés aux appareils qui viennent d'apparaître (démarrage,
        réveil du clavier ou de la souris sans fil). Un appareil jamais réglé n'est pas touché."""
        try:
            applied = getattr(self, "_applied", None)
            if applied is None:
                applied = self._applied = set()
            present = {getattr(d, "serial", None) for d in devs}
            applied &= present                            # parti puis revenu : à refaire
            todo = []
            for d in devs:
                sn = getattr(d, "serial", None)
                st = self.hwstate.get(sn)
                if sn in applied or not st:
                    continue
                applied.add(sn)
                if st == hw.default_dev_state():
                    continue
                todo.append((d, st))
            if todo:
                def run():
                    for d, st in todo:
                        safe(lambda d=d, st=st: hw.apply_state(d, st))
                QTimer.singleShot(1500, run)
        except Exception:                                 # noqa: BLE001
            pass

    def refresh_all(self):
        if self.store is not None:
            self.store.cfg = rc.load_config()
            if self.store.current not in self.store.cfg["profiles"]:
                self.store.current = "Global"
            self.store.save(self)
        self.rescan()

    def save_hw(self):
        try:
            hw.save_state(self.hwstate)
        except OSError as exc:
            print(f"Sauvegarde de l'éclairage impossible : {exc}", file=sys.stderr)

    def sync_lighting(self, src):
        look = src.look()
        for key in self.dev_keys:
            page = self.pages[key][0]
            if getattr(page, "lighting", None) is not None and page.lighting is not src:
                page.lighting.set_look(*look)

    def settings(self):
        if self.store is None:
            return
        from rc_openrazer import OpenRazerDialog
        dlg = OpenRazerDialog(", ".join(self.store.cfg.get("devices", ["razer"])), self)
        if dlg.exec():
            words = [w.strip() for w in dlg.text().split(",") if w.strip()]
            self.store.cfg["devices"] = words or ["razer"]
            self.store.save(self)
        if getattr(dlg, "language_changed", False):
            import rc_i18n_qt
            rc_i18n_qt.apply()


def razer_serials():
    """Numéros de série vus par le démon OpenRazer (appel DBus léger), ou None s'il ne répond pas."""
    try:
        import dbus
        obj = dbus.SessionBus().get_object("org.razer", "/org/razer")
        return frozenset(str(s) for s in obj.getDevices(dbus_interface="razer.devices", timeout=1))
    except Exception:                                   # noqa: BLE001
        return None


def apply_saved_lighting():
    """Réapplique éclairage / DPI enregistrés (utile au démarrage de session)."""
    mgr, _ = hw.get_manager()
    if mgr is None:
        return
    state = hw.load_state()
    for dev in mgr.devices:
        stt = state.get(dev.serial)
        if stt:
            safe(lambda d=dev, t=stt: hw.apply_state(d, t))


def battery_label(dev):
    if isinstance(dev, hf.PadDevice):
        return "tapis de recharge"
    b = battery(dev)
    if b is None:
        return "—"
    return f"{b[0]} %" + (" ⚡" if b[1] else "")


class Tray:
    """Icône de la zone de notification : appareils + batterie, ouverture, quitter."""

    def __init__(self, app, win):
        from PyQt6.QtWidgets import QMenu, QSystemTrayIcon
        import rc_icon
        self.app, self.win = app, win
        self.icon = QSystemTrayIcon(rc_icon.qicon(), win)
        self.icon.setToolTip("Lumen Control")
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self.fill)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        self.icon.show()

    def _activated(self, reason):
        # clic gauche sur les bureaux qui le transmettent (sinon le menu s'ouvre tout seul)
        if reason == self.icon.ActivationReason.Trigger and not self.menu.isVisible():
            self.show_window()

    def show_window(self, key=None):
        self.win.showNormal()
        self.win.raise_()
        self.win.activateWindow()
        if key:
            self.win.open_page(key)

    def fill(self):
        m = self.menu
        m.clear()
        m.addAction("Périphériques").setEnabled(False)
        devs = getattr(self.win, "devs", [])
        if not devs:
            m.addAction("Aucun appareil détecté").setEnabled(False)
        for dev in devs:
            act = m.addAction(device_icon(kind_of(dev), 22), f"{dev.name}  —  {battery_label(dev)}")
            act.triggered.connect(lambda *_, k=f"dev:{dev.serial}": self.show_window(k))
        m.addSeparator()
        if ui is not None:
            running = ui.daemon_status() is not None
            t = m.addAction("● Remappage actif — désactiver" if running else "○ Remappage arrêté — activer")
            t.triggered.connect(lambda *_: safe(stop_daemon if running else start_daemon))
            m.addSeparator()
        m.addAction("Ouvrir Lumen Control").triggered.connect(lambda *_: self.show_window())
        m.addAction("Quitter").triggered.connect(lambda *_: self.quit())

    def quit(self):
        safe(stop_daemon)
        player = safe(lambda: self.win.chroma.studio.player)
        safe(self.win.chroma.shutdown)                  # enregistre et arrête l'envoi des couleurs
        thread = getattr(player, "thread", None)
        if thread is not None:
            thread.join(1.5)                            # laisse le temps de rendre les LED au casque
        self.win.hide_on_close = False
        self.icon.hide()
        self.app.quit()


def ensure_window_detection(app, interactive=True):
    """GNOME (Wayland) ne donne pas la fenêtre active aux programmes : on installe et active notre petite extension
    la première fois. Elle ne se charge qu'à la prochaine ouverture de session (limite de GNOME sous Wayland)."""
    try:
        if "gnome" not in os.environ.get("XDG_CURRENT_DESKTOP", "").lower():
            return
        import shutil
        import subprocess
        import rc_gnome_ext
        if not shutil.which("gnome-extensions"):
            return
        r = subprocess.run(["gnome-extensions", "list", "--enabled"], capture_output=True, text=True, timeout=10)
        if rc_gnome_ext.UUID in r.stdout.split():
            return                                       # déjà installée et activée
        if (rc_gnome_ext.TARGET / "metadata.json").exists():
            e = subprocess.run(["gnome-extensions", "enable", rc_gnome_ext.UUID], capture_output=True, timeout=10)
            if e.returncode != 0:
                rc_gnome_ext._add_to_enabled_list()
        else:
            rc_gnome_ext.install()
        marker = rc.CONFIG_DIR / "ext_notice"
        if interactive and not marker.exists():
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("1")
            QMessageBox.information(
                None, "Lumen Control",
                "Pour que les profils par application détectent le programme que tu utilises, "
                "une extension GNOME vient d'être installée.\n\n"
                "Déconnecte-toi puis reconnecte-toi une seule fois pour l'activer (obligatoire sous Wayland).")
    except Exception:                                    # noqa: BLE001 - jamais bloquant
        pass


def first_run_language(app):
    """Premier démarrage (aucun réglage de langue enregistré) : demande la langue de l'interface."""
    if ril.FILE.exists():
        return
    from PyQt6.QtWidgets import QDialog, QListWidget, QVBoxLayout, QPushButton
    d = QDialog()
    d.setWindowTitle("Language · Langue · 语言 · اللغة")
    d.setMinimumSize(380, 520)
    lay = QVBoxLayout(d)
    title = QLabel("Choose your language\nChoisissez votre langue")
    title.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(title)
    lst = QListWidget()
    guess = ril.code_for_locale(ril.system_locale())          # « fr » si la langue du système n'est pas dans la liste
    lst.addItem("🌐  Langue du système · System language  (%s)" % ril.native_name(guess))
    lst.item(0).setData(Qt.ItemDataRole.UserRole, "auto")
    for i, (code, name) in enumerate(ril.LANGS, start=1):
        lst.addItem(name)
        lst.item(i).setData(Qt.ItemDataRole.UserRole, code)
    lst.setCurrentRow(0)
    lst.itemDoubleClicked.connect(lambda *_: d.accept())
    lay.addWidget(lst, 1)
    ok = QPushButton("OK")
    ok.clicked.connect(d.accept)
    lay.addWidget(ok)
    d.exec()
    it = lst.currentItem()
    val = it.data(Qt.ItemDataRole.UserRole) if it else "auto"
    if val == "auto":
        ril.save_settings(True, guess)                        # suit le système (français si langue absente)
    else:
        ril.save_settings(False, val)


def run():
    from PyQt6.QtNetwork import QLocalServer, QLocalSocket
    from PyQt6.QtWidgets import QSystemTrayIcon
    background = "--background" in sys.argv
    app = QApplication(sys.argv)
    app.setApplicationName("Lumen Control")
    app.setDesktopFileName("lumen-control")   # lie la fenêtre au lanceur → icône du dock
    try:
        import rc_icon
        app.setWindowIcon(rc_icon.qicon())
    except Exception:
        pass

    # une seule instance : un second lancement ouvre simplement la fenêtre de la première
    srv_name = f"lumen-control-{os.getuid()}"
    sock = QLocalSocket()
    sock.connectToServer(srv_name)
    if sock.waitForConnected(300):
        if not background:
            sock.write(b"show")
            sock.flush()
            sock.waitForBytesWritten(500)
        return
    QLocalServer.removeServer(srv_name)
    server = QLocalServer()
    server.listen(srv_name)

    apply_theme(app)
    if not background:
        first_run_language(app)
    ensure_window_detection(app, interactive=not background)
    try:
        import rc_i18n_qt
        rc_i18n_qt.apply(app)                       # langue choisie ou langue du système (français par défaut)
    except Exception as e:                           # noqa: BLE001
        print("Traduction :", e, file=sys.stderr)
    w = Main()
    tray = None
    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = Tray(app, w)
        w.hide_on_close = True
        app.setQuitOnLastWindowClosed(False)

    def on_connection():
        if server.nextPendingConnection() is None:
            return
        if tray is not None:
            tray.show_window()
        else:
            w.show()
            w.raise_()
            w.activateWindow()

    server.newConnection.connect(on_connection)

    if ui is not None and ui.daemon_status() is None:     # le remappage démarre tout seul
        safe(start_daemon)
    if background:
        QTimer.singleShot(4000, lambda: safe(apply_saved_lighting))
        QTimer.singleShot(20000, lambda: safe(apply_saved_lighting))
    if not background or tray is None:    # sans icône de notification, la fenêtre reste le seul accès
        w.show()
    sys.exit(app.exec())
