"""Utilitaire « Synchronisation pour plusieurs appareils » du tapis HyperFlux V2 (même disposition que Synapse)."""
import os
import threading
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import rc_hyperflux as hf
import rc_hyperflux_sync as hs
import rc_common as rc

CONDITIONS = ("Assurez-vous que l'appareil est réglé sur le mode HyperSpeed (2,4 G)",
              "Assurez-vous que l'appareil n'est pas connecté via USB",
              "Retirez le dongle du périphérique s'il est connecté au système.",
              "Rapprochez l'appareil du dongle HyperSpeed",
              "Maintenez n'importe quelle touche enfoncée sur l'appareil afin qu'il soit détectable.")


LOG = str(rc.CONFIG_DIR / "sync.log")


def _log(*a):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
    except OSError:
        pass


class SyncDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Synchronisation pour plusieurs appareils")
        self.resize(900, 420)
        # fond et textes : thème global de l'application
        self._job = None
        self._res = {}
        self._paired = []
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(14)
        top = QHBoxLayout()
        left = QVBoxLayout()
        t = QLabel("SYNCHRONISATION POUR PLUSIEURS APPAREILS")
        t.setStyleSheet("color:#44d62c;font-size:16px;")
        left.addWidget(t)
        d = QLabel("Associe deux appareils compatibles avec un seul Razer HyperPolling Wireless Dongle, "
                   "et garde ton poste de combat propre et sans câble.")
        d.setWordWrap(True)
        left.addWidget(d)
        left.addStretch(1)
        top.addLayout(left, 1)
        right = QVBoxLayout()
        right.addWidget(QLabel("Assure-toi que ces conditions sont remplies lors du jumelage :"))
        for c in CONDITIONS:
            right.addWidget(QLabel("•  " + c))
        top.addLayout(right, 1)
        root.addLayout(top)
        root.addWidget(QLabel("Sélectionnez votre appareil compatible :"))
        self.cards = QHBoxLayout()
        self.cards.setSpacing(12)
        holder = QWidget()
        holder.setLayout(self.cards)
        root.addWidget(holder)
        root.addStretch(1)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        root.addWidget(self.msg)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.refresh()

    # --- affichage -------------------------------------------------------
    def _card(self, pid, idx):
        f = QFrame()
        f.setFixedSize(230, 150)
        f.setStyleSheet("QFrame{background:#242424;border-radius:6px;}")
        v = QVBoxLayout(f)
        b = QLabel("✔ Synchronisé")
        b.setStyleSheet("background:#0e3d0a;color:#44d62c;border:1px solid #44d62c;border-radius:3px;padding:1px 5px;")
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        n = QLabel(hs.name(pid).upper())
        n.setAlignment(Qt.AlignmentFlag.AlignCenter)
        n.setWordWrap(True)
        v.addWidget(n, 1)
        u = QPushButton("DÉSYNCHRONISER")
        u.clicked.connect(lambda _c=False, p=pid: self.unpair(p))
        v.addWidget(u)
        return f

    def _search_card(self, busy):
        f = QFrame()
        f.setFixedSize(230, 150)
        f.setStyleSheet("QFrame{border:1px dashed #666;border-radius:6px;}")
        v = QVBoxLayout(f)
        l = QLabel("Allumez l'appareil et rapprochez-le du dongle.")
        l.setWordWrap(True)
        l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.setStyleSheet("border:none;")
        v.addWidget(l, 1)
        self.btn = QPushButton("RECHERCHE EN COURS…" if busy else "RECHERCHER DES APPAREILS")
        self.btn.setEnabled(not busy)
        self.btn.clicked.connect(self.search)
        v.addWidget(self.btn)
        return f

    def _draw(self, busy=False):
        while self.cards.count():
            w = self.cards.takeAt(0).widget()
            if w:
                w.deleteLater()
        for idx, pid in self._paired:
            self.cards.addWidget(self._card(pid, idx))
        self.cards.addWidget(self._search_card(busy))
        self.cards.addStretch(1)

    # --- travail en arrière-plan ----------------------------------------
    def _run(self, fn):
        self._res = {}

        def work():
            try:
                self._res["v"] = fn()
            except Exception as e:                      # noqa: BLE001 - affiché à l'utilisateur
                self._res["err"] = str(e)
        self._job = threading.Thread(target=work, daemon=True)
        self._job.start()
        self.timer.start(200)

    def _poll(self):
        if self._job is None or self._job.is_alive():
            return
        self.timer.stop()
        self._job = None
        if "err" in self._res:
            self.msg.setText("Échec : " + self._res["err"])
            self._draw()
            return
        getattr(self, "_after", lambda v: None)(self._res.get("v"))

    def refresh(self):
        path = hf.find_hidraw()
        if not path:
            self.msg.setText("Tapis introuvable (interface hidraw).")
            self._draw()
            return
        try:
            self._paired = hs.paired(path)
        except Exception as e:                          # noqa: BLE001
            self._paired = []
            self.msg.setText("Lecture des appareils impossible : %s" % e)
        self._draw()

    def search(self):
        path = hf.find_hidraw()
        if not path:
            return
        self._draw(True)
        self.msg.setText("Recherche en cours (environ 10 s)… Les appareils déjà jumelés se déconnectent un instant.")

        def job():
            known = {p for _i, p in hs.paired(path)}
            _log("recherche ; déjà jumelés :", sorted("%04x" % p for p in known))
            res = hs.scan_all(path, log=_log)
            found = [p for p, _t in res]
            _log("trouvés :", ["%04x/tid%02x" % x for x in res])
            new = [p for p in found if p not in known]
            tids = dict(res)
            ok = [p for p in new if hs.pair(path, p, log=_log, tid=tids[p])]
            _log("jumelés :", ["%04x" % p for p in ok])
            return found, ok, new
        self._after = self._searched
        self._run(job)

    def unpair(self, pid):
        path = hf.find_hidraw()
        if not path:
            return
        self.msg.setText("Désynchronisation de %s…" % hs.name(pid))
        self._after = lambda ok: (self.msg.setText(("%s désynchronisé." if ok else "%s est toujours jumelé.") % hs.name(pid)),
                                  self.refresh())
        self._run(lambda: hs.unpair(path, pid, log=lambda *_: None))

    def _searched(self, v):
        found, ok, new = v
        if not found:
            self.msg.setText("Aucun appareil trouvé. Vérifie les conditions ci-dessus et réessaie "
                             "(clavier : mode 2,4 G, puis maintiens une touche enfoncée pendant la recherche).")
        elif new and not ok:
            self.msg.setText("Trouvé mais jumelage sans réponse : " + ", ".join(hs.name(p) for p in new) + ". Réessaie.")
        elif ok:
            self.msg.setText("Jumelé : " + ", ".join(hs.name(p) for p in ok))
        else:
            self.msg.setText("Appareil déjà synchronisé : " + ", ".join(hs.name(p) for p in found))
        self.refresh()
