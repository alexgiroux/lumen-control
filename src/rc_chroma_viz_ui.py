"""Onglet VISUALIZER de Chroma, disposé comme dans Synapse : activation + aperçu en haut ; visualisation,
arrière-plan et propriétés en dessous."""
import time

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                             QSpinBox, QWidget)

import rc_chroma
import rc_chroma_viz as vz
from rc_style import Card, GreenSlider, stepper


class Preview(QWidget):
    COLS, ROWS = 64, 24

    def __init__(self, params, state):
        super().__init__()
        self.p, self.st = params, state
        self.setFixedHeight(230)
        self.setMinimumWidth(300)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        w, h = self.width() / self.COLS, self.height() / self.ROWS
        now = time.monotonic()
        for r in range(self.ROWS):
            for c in range(self.COLS):
                col = vz.shade(self.p, self.st, now, (c + 0.5) / self.COLS, (r + 0.5) / self.ROWS)
                if any(col):
                    p.fillRect(int(c * w) + 1, int(r * h) + 1, max(1, int(w) - 2), max(1, int(h) - 2), QColor(*col))


class VisualizerWidget(QWidget):
    def __init__(self, studio_widget, say=lambda t: None):
        super().__init__()
        self.sw, self.say = studio_widget, say
        self.p = vz.load()
        self.state = vz.VizState(self.p)
        self.monitor = rc_chroma.LevelMonitor()
        self.player = None
        self._resume = False
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(20)

        # -- Chroma Visualizer
        self.main = Card("Chroma Visualizer", toggle=False)
        self.main.toggle.toggled.connect(self.set_on)
        d = QLabel("Les appareils pris en charge fonctionneront comme un écran audio-réactif lors de la lecture "
                   "de musique ou d'autres contenus multimédias.")
        d.setWordWrap(True)
        self.main.body.addWidget(d)
        self.dev = QComboBox()
        for key, label in vz.sinks():
            self.dev.addItem(label, key)
        i = self.dev.findData(self.p["device"])
        self.dev.setCurrentIndex(max(0, i))
        self.dev.currentIndexChanged.connect(self._device)
        self.main.body.addWidget(self.dev)
        apps = QCheckBox("Activer pour les applications sélectionnées")
        apps.setEnabled(False)
        apps.setToolTip("Pas encore disponible : le Visualizer suit tout le son de l'ordinateur.")
        self.main.body.addWidget(apps)
        self.main.body.addStretch(1)
        grid.addWidget(self.main, 0, 0, 1, 3)

        # -- Aperçu
        self.prev_card = Card("Aperçu", toggle=bool(self.p["preview"]))
        self.prev_card.toggle.toggled.connect(self._preview_toggled)
        self.preview = Preview(self.p, self.state)
        self.prev_card.body.addWidget(self.preview)
        grid.addWidget(self.prev_card, 0, 3, 1, 3)

        # -- Visualisation
        vc = Card("Visualisation")
        vc.body.addWidget(QLabel("Effet"))
        self.effect = QComboBox()
        for k, lbl in vz.EFFECTS:
            self.effect.addItem(lbl, k)
        self.effect.setCurrentIndex(max(0, self.effect.findData(self.p["effect"])))
        self.effect.currentIndexChanged.connect(self._effect_changed)
        vc.body.addWidget(self.effect)
        self.fg_color = QPushButton()
        self.fg_color.setObjectName("swatch")
        self.fg_color.clicked.connect(lambda: self._pick("color", self.fg_color))
        vc.body.addWidget(self.fg_color)
        self.patterns = self._pattern_row()
        vc.body.addWidget(self.patterns)
        vc.body.addStretch(1)
        vc.body.addWidget(QLabel("Luminosité"))
        self._number(vc, "bright", 1, 100)
        grid.addWidget(vc, 1, 0, 1, 2)

        # -- Arrière-plan
        bc = Card("Arrière-plan")
        bc.body.addWidget(QLabel("Effet"))
        self.bg = QComboBox()
        for k, lbl in vz.BACKGROUNDS:
            self.bg.addItem(lbl, k)
        self.bg.setCurrentIndex(max(0, self.bg.findData(self.p["bg"])))
        self.bg.currentIndexChanged.connect(self._bg_changed)
        bc.body.addWidget(self.bg)
        self.bg_color = QPushButton()
        self.bg_color.setObjectName("swatch")
        self.bg_color.clicked.connect(lambda: self._pick("bg_color", self.bg_color))
        bc.body.addWidget(self.bg_color)
        self.react = QCheckBox("Arrière-plan réactif")
        self.react.setChecked(self.p["bg_reactive"])
        self.react.toggled.connect(lambda on: self._set("bg_reactive", bool(on)))
        bc.body.addWidget(self.react)
        self.bg_lbl = QLabel("Luminosité")
        bc.body.addWidget(self.bg_lbl)
        self.bg_num = self._number(bc, "bg_bright", 1, 100)
        grid.addWidget(bc, 1, 2, 1, 2)

        # -- Propriétés
        pc = Card("Propriétés")
        pc.body.addWidget(QLabel("Affaiblissement"))
        self._number(pc, "decay", 1, 10, ends=("Lent", "Rapide"))
        pc.body.addWidget(QLabel("Mettre à l'échelle"))
        self._number(pc, "scale", 1, 10, ends=("1", "10"))
        grid.addWidget(pc, 1, 4, 1, 2)
        for col in range(6):
            grid.setColumnStretch(col, 1)
        self._bg_enable()
        self._effect_enable()
        self._paint("color", self.fg_color)
        self._paint("bg_color", self.bg_color)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(100)

    # ---------------------------------------------------------------- aides
    def _number(self, card, key, lo, hi, ends=None):
        row = QHBoxLayout()
        spin = QSpinBox()
        spin.setRange(lo, hi)
        spin.setValue(self.p[key])
        spin.setFixedWidth(64)
        row.addWidget(stepper(spin))
        row.addStretch(1)
        card.body.addLayout(row)
        sl = GreenSlider(lo, hi, self.p[key], step=1)
        card.body.addWidget(sl)
        if ends:
            e = QHBoxLayout()
            e.addWidget(QLabel(ends[0]))
            e.addStretch(1)
            e.addWidget(QLabel(ends[1]))
            card.body.addLayout(e)
        else:
            e = QHBoxLayout()
            e.addWidget(QLabel(str(lo)))
            e.addStretch(1)
            e.addWidget(QLabel(str(hi)))
            card.body.addLayout(e)

        def from_spin(v):
            sl.setValue(v)
            self._set(key, int(v))

        def from_slider(v):
            spin.blockSignals(True)
            spin.setValue(v)
            spin.blockSignals(False)
            self._set(key, int(v))
        spin.valueChanged.connect(from_spin)
        sl.valueChanged.connect(from_slider)
        return spin, sl

    def _set(self, key, value):
        self.p[key] = value
        vz.save(self.p)

    def _paint(self, key, btn):
        r, g, b = self.p[key]
        btn.setStyleSheet("QPushButton{background:rgb(%d,%d,%d);min-height:26px;border:1px solid #555;}" % (r, g, b))

    def _pick(self, key, btn):
        c = QColorDialog.getColor(QColor(*self.p[key]), self)
        if c.isValid():
            self.p[key] = [c.red(), c.green(), c.blue()]
            vz.save(self.p)
            self._paint(key, btn)

    def _pattern_row(self):
        """« Motifs » de l'effet Personnalisé : petits dégradés à choisir."""
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("Motifs"))
        self.pat_btns = []
        for i, stops in enumerate(vz.PATTERNS):
            b = QPushButton()
            b.setFixedSize(34, 22)
            css = ",".join("stop:%.2f rgb(%d,%d,%d)" % (pos, *col) for pos, col in stops)
            b._css = "QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,%s);border:2px solid %%s;}" % css
            b.clicked.connect(lambda _c=False, k=i: self._pattern(k))
            row.addWidget(b)
            self.pat_btns.append(b)
        row.addStretch(1)
        self._pattern_marks()
        return box

    def _pattern_marks(self):
        for i, b in enumerate(self.pat_btns):
            b.setStyleSheet(b._css % ("#44d62c" if i == self.p["pattern"] else "#444"))

    def _pattern(self, i):
        self._set("pattern", i)
        self._pattern_marks()

    def _effect_changed(self, *_a):
        self._set("effect", self.effect.currentData())
        self._effect_enable()

    def _effect_enable(self):
        self.fg_color.setVisible(self.p["effect"] == "static")
        self.patterns.setVisible(self.p["effect"] == "custom")

    def _bg_changed(self, *_a):
        self.p["bg"] = self.bg.currentData()
        vz.save(self.p)
        self._bg_enable()

    def _bg_enable(self):
        on = self.p["bg"] != "off"
        self.bg_color.setVisible(self.p["bg"] == "static")
        for w in (self.react, self.bg_lbl, self.bg_num[0], self.bg_num[1]):
            w.setEnabled(on)

    # ---------------------------------------------------------------- son
    def _want_audio(self):
        return self.main.toggle.isChecked() or self.prev_card.toggle.isChecked()

    def _sync_audio(self):
        if self._want_audio():
            if not rc_chroma.AudioSource.available():
                self.say("Le Visualizer a besoin de « parec » (paquet pulseaudio-utils) pour lire le son.")
                return
            self.monitor.device = self.dev.currentData() or ""
            self.monitor.start()
        else:
            self.monitor.stop()

    def _device(self, _i):
        self._set("device", self.dev.currentData() or "")
        if self.monitor.running():
            self.monitor.stop()
            QTimer.singleShot(300, self._sync_audio)

    def _preview_toggled(self, on):
        self._set("preview", bool(on))
        self._sync_audio()

    def set_on(self, on):
        studio_player = self.sw.player
        if on:
            self._resume = studio_player.running()
            studio_player.stop()
            self._sync_audio()
            scene = vz.VizScene(self.sw.studio, self.p, self.state)
            self.player = rc_chroma.StudioPlayer(scene, lambda: 1.0)
            self.player.start()
            self.say("Visualizer en cours : les appareils suivent le son.")
        else:
            if self.player is not None:
                self.player.stop()
                self.player = None
            self._sync_audio()
            if self._resume:
                QTimer.singleShot(300, studio_player.start)
            self.say("Visualizer arrêté.")

    def _tick(self):
        if not self.isVisible() and not (self.player and self.player.running()):
            return
        self.state.update()
        if self.isVisible() and self.prev_card.toggle.isChecked():
            self.preview.update()
        if self.player is not None and self.player.error:
            self.say("Envoi impossible — " + self.player.error)

    def shutdown(self):
        if self.player is not None:
            self.player.stop()
        self.monitor.stop()
