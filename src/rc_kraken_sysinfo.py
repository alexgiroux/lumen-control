"""Fenêtre « Personnaliser les informations sur le système » (écran d'accueil du Kraken V4 Pro).
Trois diapositives de deux données, intervalle, unité de température, formats de date et d'heure."""
import copy
import json
import time

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QWidget)

import rc_kraken_home as kh
from rc_style import GREEN
import rc_common as rc

CONFIG = rc.CONFIG_DIR / "sysinfo.json"
DATE_FORMATS = ("mm/dd/yyyy", "dd/mm/yyyy", "yyyy/mm/dd")
NAMES = dict(kh.SYS_METRICS)
CHECKED = "QPushButton:checked { background: %s; color: #000000; }" % GREEN


def load_config():
    cfg = copy.deepcopy(kh.SYS_DEFAULT)
    try:
        cfg.update(json.loads(CONFIG.read_text()))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(cfg))
    except OSError:
        pass


def sample(metric, cfg):
    """(valeur d'exemple, légende) d'une donnée pour l'aperçu."""
    now = time.localtime()
    f = cfg.get("unit", "C") == "F"
    temp = lambda c: ("%d°F" % round(c * 9 / 5 + 32)) if f else ("%d°C" % c)
    if metric == 6:
        pat = {"mm/dd/yyyy": "%m/%d/%Y", "dd/mm/yyyy": "%d/%m/%Y", "yyyy/mm/dd": "%Y/%m/%d"}[cfg.get("date", DATE_FORMATS[0])]
        return time.strftime(pat, now), "DATE"
    if metric == 7:
        return time.strftime("%I:%M %p" if cfg.get("hour", "12H") == "12H" else "%H:%M", now), "TEMPS"
    return {1: ("25%", "CPU"), 2: (temp(35), "CPU TEMP"), 3: ("30%", "GPU"), 4: (temp(45), "GPU TEMP"),
            5: ("42%", "MÉMOIRE"), 8: ("80%", "BATT. PC"), 9: ("48%", "CASQUE")}.get(metric, ("--", ""))


class SlidePreview(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(262, 86)
        self.pair, self.cfg = [0, 0], kh.SYS_DEFAULT

    def show_pair(self, pair, cfg):
        self.pair, self.cfg = pair, cfg
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#000000"))
        p.setPen(QColor("#555555"))
        p.drawRect(0, 0, 261, 85)
        f = QFont(self.font())
        f.setBold(True)
        shown = [m for m in self.pair if m]
        w = 262 / max(1, len(shown))
        for k, m in enumerate(shown):
            val, lab = sample(m, self.cfg)
            p.setPen(QColor("#f2f2f2"))
            f.setPixelSize(22 if len(val) < 7 else 16)
            p.setFont(f)
            p.drawText(int(k * w), 12, int(w), 36, Qt.AlignmentFlag.AlignCenter, val)
            f.setPixelSize(13)
            p.setFont(f)
            p.drawText(int(k * w), 48, int(w), 24, Qt.AlignmentFlag.AlignCenter, lab)


class SysInfoDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Personnaliser les informations sur le système")
        self.cfg = copy.deepcopy(cfg)
        self.slides = [list(s) + [0] * (2 - len(s)) for s in self.cfg["slides"]]
        v = QVBoxLayout(self)
        v.setSpacing(10)

        v.addWidget(QLabel("APERÇU"))
        row = QHBoxLayout()
        self.preview = SlidePreview()
        row.addWidget(self.preview)
        row.addStretch(1)
        reset = QPushButton("Réinitialiser aux valeurs par défaut")
        reset.clicked.connect(self._reset)
        row.addWidget(reset)
        v.addLayout(row)
        dots = QHBoxLayout()
        self.dot_btns = []
        for i in range(3):
            b = QPushButton("●")
            b.setFlat(True)
            b.setFixedWidth(26)
            b.clicked.connect(lambda _, i=i: self._show(i))
            dots.addWidget(b)
            self.dot_btns.append(b)
        dots.addStretch(1)
        v.addLayout(dots)

        v.addWidget(QLabel("INFORMATIONS SUR LE SYSTÈME  (clique une donnée pour l'ajouter à la première place libre)"))
        chips = QGridLayout()
        self.chips = {}
        for k, (mid, name) in enumerate(kh.SYS_METRICS):
            b = QPushButton(name)
            b.clicked.connect(lambda _, m=mid: self._add(m))
            chips.addWidget(b, k // 3, k % 3)
            self.chips[mid] = b
        v.addLayout(chips)

        slides = QGridLayout()
        self.slots = []
        for i in range(3):
            slides.addWidget(QLabel("DIAPOSITIVE %d" % (i + 1)), 0, i * 2, 1, 2)
            for j in range(2):
                b = QPushButton()
                b.setMinimumWidth(150)
                b.clicked.connect(lambda _, i=i, j=j: self._clear(i, j))
                slides.addWidget(b, 1, i * 2 + j)
                self.slots.append(b)
        v.addLayout(slides)

        opts = QGridLayout()
        opts.addWidget(QLabel("INTERVALLE ENTRE LES DIAPOSITIVES (s)"), 0, 0)
        opts.addWidget(QLabel("AFFICHAGE DE LA TEMPÉRATURE"), 0, 1)
        opts.addWidget(QLabel("FORMAT DE LA DATE"), 0, 2)
        opts.addWidget(QLabel("FORMAT DE L'HEURE"), 0, 3)
        self.interval_group = self._toggle_group(opts, 1, 0, [(str(n), n) for n in kh.SYS_INTERVALS],
                                                 self.cfg["interval"], "interval")
        self.unit_group = self._toggle_group(opts, 1, 1, [("°F", "F"), ("°C", "C")], self.cfg["unit"], "unit")
        self.date_box = QComboBox()
        self.date_box.addItems(DATE_FORMATS)
        self.date_box.setCurrentText(self.cfg["date"])
        self.date_box.currentTextChanged.connect(lambda t: self._set("date", t))
        opts.addWidget(self.date_box, 1, 2)
        self.hour_group = self._toggle_group(opts, 1, 3, [("12H", "12H"), ("24H", "24H")], self.cfg["hour"], "hour")
        v.addLayout(opts)

        self.note = QLabel("Les cases choisies (les cases vides restent vides) et l'intervalle sont envoyés au casque. Synapse "
                           "n'envoie rien au casque pour l'unité et les formats : ils sont gardés ici.")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Appliquer")
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        v.addLayout(row)
        self.cur = 0
        self._refresh()

    def _toggle_group(self, grid, r, c, items, current, key):
        box = QHBoxLayout()
        grp = QButtonGroup(self)
        grp.setExclusive(True)
        for text, val in items:
            b = QPushButton(text)
            b.setCheckable(True)
            b.setStyleSheet(CHECKED)
            b.setChecked(val == current)
            b.clicked.connect(lambda _, val=val: self._set(key, val))
            grp.addButton(b)
            box.addWidget(b)
        holder = QWidget()
        holder.setLayout(box)
        grid.addWidget(holder, r, c)
        return grp

    def _set(self, key, val):
        self.cfg[key] = val
        self._refresh()

    def _show(self, i):
        self.cur = i
        self._refresh()

    def _add(self, mid):
        if any(mid in s for s in self.slides):
            return
        for i, s in enumerate(self.slides):
            for j in range(2):
                if not s[j]:
                    s[j] = mid
                    self.cur = i
                    self._refresh()
                    return

    def _clear(self, i, j):
        self.slides[i][j] = 0
        self.cur = i
        self._refresh()

    def _reset(self):
        self.slides = [list(s) for s in kh.SYS_DEFAULT["slides"]]
        self.cfg = copy.deepcopy(kh.SYS_DEFAULT)
        for grp, key in ((self.interval_group, "interval"), (self.unit_group, "unit"), (self.hour_group, "hour")):
            for b in grp.buttons():
                b.setChecked({"interval": str(self.cfg["interval"]), "unit": "°" + self.cfg["unit"],
                              "hour": self.cfg["hour"]}[key] == b.text())
        self.date_box.setCurrentText(self.cfg["date"])
        self._refresh()

    def _refresh(self):
        used = {m for s in self.slides for m in s if m}
        for mid, b in self.chips.items():
            b.setEnabled(mid not in used)
        for k, b in enumerate(self.slots):
            m = self.slides[k // 2][k % 2]
            b.setText(NAMES.get(m, "— vide —") if m else "— vide —")
        for i, b in enumerate(self.dot_btns):
            b.setStyleSheet("color: %s;" % (GREEN if i == self.cur else "#777777"))
        self.preview.show_pair(self.slides[self.cur], self.cfg)

    def config(self):
        out = copy.deepcopy(self.cfg)
        out["slides"] = [list(s) for s in self.slides]
        return out
