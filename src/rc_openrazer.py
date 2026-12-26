"""OpenRazer : version installée, installation / mise à jour (apt + PPA officiel) et crédits."""
import shutil
import subprocess
import threading

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTabWidget,
                             QVBoxLayout, QWidget)

PACKAGES = ("openrazer-meta", "openrazer-daemon", "openrazer-driver-dkms", "python3-openrazer")
SITE = "https://openrazer.github.io"
CONTRIB = "https://github.com/openrazer/openrazer/graphs/contributors"
CREDITS = ("OpenRazer est un projet communautaire, libre (GPLv2), qui n'est pas affilié à Razer Inc.\n\n"
           "• Luca Weiss (z3ntu) — responsable du projet\n"
           "• Terry Cain — créateur du démon et des pilotes d'origine\n"
           "• L'équipe OpenRazer et tous les contributeurs et testeurs.\n\n"
           "La liste complète des contributeurs se trouve sur GitHub.")


def _run(cmd, timeout=20, both=False):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, ((r.stdout or "") + ("\n" + r.stderr if both else "")).strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def installed_version():
    """Version du démon openrazer installée, ou None."""
    if shutil.which("dpkg-query"):
        rc, out = _run(["dpkg-query", "-W", "-f=${Status}|${Version}", "openrazer-daemon"])
        if rc == 0 and out.startswith("install ok installed|"):
            return out.split("|", 1)[1]
    try:
        from openrazer.client import DeviceManager
        v = DeviceManager().get_daemon_version()
        return str(v)
    except Exception:                                   # noqa: BLE001
        return None


def candidate_version():
    """Version disponible dans les dépôts (selon le dernier « apt update »), ou None."""
    if not shutil.which("apt-cache"):
        return None
    rc, out = _run(["apt-cache", "policy", "openrazer-daemon"])
    for line in out.splitlines():
        if line.strip().startswith("Candidate:"):
            v = line.split(":", 1)[1].strip()
            return None if v == "(none)" else v
    return None


HELPER = "/usr/lib/lumen-control/lumen-update-openrazer"      # installé par le paquet .deb, demande le mot de passe (polkit)


def terminal_command():
    """Commande qui ouvre un terminal où sudo demande le mot de passe (ne dépend pas de polkit), ou None."""
    inner = ("sudo apt-get update && sudo apt-get install -y " + " ".join(PACKAGES) +
             "; echo; echo 'Terminé. Appuie sur Entrée pour fermer.'; read _")
    for exe, args in (("gnome-terminal", ["--wait", "--", "bash", "-c"]), ("kgx", ["-e", "bash", "-c"]),
                      ("konsole", ["-e", "bash", "-c"]), ("xfce4-terminal", ["-x", "bash", "-c"]),
                      ("x-terminal-emulator", ["-e", "bash", "-c"]), ("xterm", ["-e", "bash", "-c"])):
        if shutil.which(exe):
            return [exe] + args + [inner]
    return None


def update_command():
    """Commande (via pkexec) qui installe ou met à jour OpenRazer."""
    # dépôts de la distribution (le PPA n'existe pas pour toutes les versions d'Ubuntu et peut bloquer la mise à jour)
    script = ("export DEBIAN_FRONTEND=noninteractive; set -e; "
              "apt-get update; apt-get install -y " + " ".join(PACKAGES))
    return ["pkexec", "sh", "-c", script]


class OpenRazerDialog(QDialog):
    language_changed = False

    def _lang_page(self):
        """Onglet Langue : choix dans une liste (noms dans leur propre langue) ou suivi de la langue du système."""
        import rc_i18n as i18n
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        lay.addWidget(self._title("LANGUE DE L'APPLICATION"))
        s = i18n.settings()
        self.follow = QCheckBox("Suivre la langue du système")
        self.follow.setChecked(s["auto"])
        lay.addWidget(self.follow)
        self.sys_lbl = QLabel("")
        self.sys_lbl.setObjectName("muted")
        self.sys_lbl.setWordWrap(True)
        lay.addWidget(self.sys_lbl)
        self.lang_cb = QComboBox()
        for code, name in i18n.LANGS:
            self.lang_cb.addItem(name, code)
        i = self.lang_cb.findData(s["code"])
        self.lang_cb.setCurrentIndex(max(i, 0))
        lay.addWidget(self.lang_cb)
        hint = QLabel("Si la langue du système n'est pas disponible, le français est utilisé.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch(1)
        self.follow.toggled.connect(self._follow_changed)
        self._follow_changed()
        return w

    def _follow_changed(self, *_):
        import rc_i18n as i18n
        auto = self.follow.isChecked()
        self.lang_cb.setEnabled(not auto)
        code = i18n.code_for_locale(i18n.system_locale())
        self.sys_lbl.setText(i18n.tr("Langue du système :") + " " + i18n.native_name(code))
        self.sys_lbl.setVisible(auto)

    def _save_language(self):
        import rc_i18n as i18n
        auto, code = self.follow.isChecked(), self.lang_cb.currentData() or "fr"
        old = i18n.settings()
        if auto != old["auto"] or code != old["code"]:
            i18n.save_settings(auto, code)
            self.language_changed = True

    def accept(self):
        self._save_language()
        super().accept()

    def __init__(self, devices_text, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Paramètres")
        self.resize(640, 520)
        self._job, self._res = None, {}
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        self.tabs.addTab(self._lang_page(), "Langue")
        page = QWidget()
        self.tabs.addTab(page, "Général")
        v = QVBoxLayout(page)
        v.setSpacing(10)
        v.addWidget(self._title("PÉRIPHÉRIQUES INTERCEPTÉS"))
        t = QLabel("Le démon intercepte les claviers/souris dont le nom contient l'un de ces mots (séparés par des virgules) :")
        t.setWordWrap(True)
        v.addWidget(t)
        self.devices = QLineEdit(devices_text)
        v.addWidget(self.devices)
        v.addSpacing(10)
        v.addWidget(self._title("OPENRAZER"))
        self.version = QLabel("")
        self.version.setWordWrap(True)
        v.addWidget(self.version)
        row = QHBoxLayout()
        self.btn = QPushButton("")
        self.btn.clicked.connect(self.update)
        row.addWidget(self.btn)
        chk = QPushButton("Actualiser")
        chk.clicked.connect(self.refresh)
        row.addWidget(chk)
        row.addStretch(1)
        v.addLayout(row)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        row2 = QHBoxLayout()
        cr = QPushButton("Crédits")
        cr.clicked.connect(self.credits)
        row2.addWidget(cr)
        web = QPushButton("Site d'OpenRazer")
        web.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(SITE)))
        row2.addWidget(web)
        row2.addStretch(1)
        v.addLayout(row2)
        self.credit_box = QLabel(CREDITS)
        self.credit_box.setWordWrap(True)
        self.credit_box.setVisible(False)
        v.addWidget(self.credit_box)
        self.contrib = QPushButton("Voir tous les contributeurs (GitHub)")
        self.contrib.setVisible(False)
        self.contrib.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(CONTRIB)))
        v.addWidget(self.contrib, 0)
        v.addStretch(1)
        ok = QHBoxLayout()
        ok.addStretch(1)
        b1 = QPushButton("Enregistrer")
        b1.clicked.connect(self.accept)
        b2 = QPushButton("Annuler")
        b2.clicked.connect(self.reject)
        ok.addWidget(b2)
        ok.addWidget(b1)
        outer.addLayout(ok)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.refresh()

    @staticmethod
    def _title(text):
        l = QLabel(text)
        l.setStyleSheet("color:#44d62c;font-size:15px;")
        return l

    def text(self):
        return self.devices.text()

    def refresh(self):
        cur, cand = installed_version(), candidate_version()
        if cur is None:
            self.version.setText("OpenRazer n'est pas installé. Sans lui, l'éclairage, le DPI et la batterie sont indisponibles.")
            self.btn.setText("Installer OpenRazer")
        else:
            extra = ""
            if cand and cand != cur:
                extra = "  —  version disponible : <b>%s</b>" % cand
            elif cand:
                extra = "  —  à jour"
            self.version.setText("Version installée : <b>%s</b>%s" % (cur, extra))
            self.btn.setText("Mettre à jour OpenRazer")
        self.btn.setEnabled(shutil.which("pkexec") is not None and shutil.which("apt-get") is not None)
        if not self.btn.isEnabled():
            self.msg.setText("Installation automatique disponible seulement avec apt (Ubuntu/Debian). "
                             "Sinon, suis les instructions sur openrazer.github.io.")

    def update(self):
        self.btn.setEnabled(False)
        self.msg.setText("Mise à jour en cours (mot de passe demandé, quelques minutes)…")
        self._res = {}
        import os
        helper = os.path.exists(HELPER) and shutil.which("pkexec")
        term = None if helper else terminal_command()
        if helper:
            self.msg.setText("Mise à jour d'OpenRazer en cours (quelques minutes)…")
        if term:
            self.msg.setText("Un terminal s'est ouvert : tape ton mot de passe dedans (il ne s'affiche pas pendant la saisie).")

        def work():
            try:
                rc, out = _run(["pkexec", HELPER] if helper else (term or update_command()), timeout=900 if (term or helper) else 300, both=True)
                self._res["rc"], self._res["out"] = rc, out
            except Exception as e:                      # noqa: BLE001
                self._res["rc"], self._res["out"] = 1, str(e)
        self._job = threading.Thread(target=work, daemon=True)
        self._job.start()
        self.timer.start(500)
        if not term and not helper:
            QTimer.singleShot(20000, self._hint_manual)

    def _hint_manual(self):
        """Pas de fenêtre de mot de passe (agent polkit absent ou caché) : on donne la commande à lancer dans un terminal."""
        if self._job and self._job.is_alive():
            self.msg.setText("Pas de fenêtre de mot de passe ? Ferme cette fenêtre et tape dans un terminal :\n"
                             "sudo apt update && sudo apt install -y " + " ".join(PACKAGES))
            self.msg.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    def _poll(self):
        if self._job and self._job.is_alive():
            return
        self.timer.stop()
        ok = self._res.get("rc") == 0
        self.msg.setText("OpenRazer est installé / à jour. Reconnecte-toi ou redémarre si c'est une première installation."
                         if ok else "La mise à jour a échoué ou a été annulée."
                         + ("\n" + "\n".join((self._res.get("out") or "").splitlines()[-3:]) if self._res.get("out") else ""))
        self.refresh()

    def credits(self):
        on = not self.credit_box.isVisible()
        self.credit_box.setVisible(on)
        self.contrib.setVisible(on)
