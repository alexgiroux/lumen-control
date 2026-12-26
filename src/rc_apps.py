"""Applications installées (fichiers .desktop), création de profils liés à un programme, page « Jeux associés »
et sélecteur d'application utilisé depuis la page de chaque appareil."""
import os
import re
import shlex
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

import rc_common as rc
import rc_gnome_ext

WRAPPERS = {"env", "gamemoderun", "mangohud", "gamescope", "prime-run", "nice", "sh", "bash", "taskset",
            "optirun", "pasystray", "xdg-open", "sudo", "pkexec"}


# ---------------------------------------------------------------- .desktop ----
def app_dirs():
    env = os.environ
    home = Path(env.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    dirs = [home / "applications"]
    for d in (env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"):
        if d:
            dirs.append(Path(d) / "applications")
    dirs += [Path.home() / ".local/share/flatpak/exports/share/applications",
             Path("/var/lib/flatpak/exports/share/applications"),
             Path("/var/lib/snapd/desktop/applications")]
    out, seen = [], set()
    for d in dirs:
        if str(d) not in seen:
            seen.add(str(d))
            out.append(d)
    return out


def _lang():
    loc = (os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "").split(".")[0]
    return [loc, loc.split("_")[0]] if loc else []


def parse_desktop(path, langs=None):
    """Lit un .desktop ; None si ce n'est pas une application affichable."""
    langs = _lang() if langs is None else langs
    entry, inside = {}, False
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        line = line.strip()
        if line.startswith("["):
            inside = line == "[Desktop Entry]"
            continue
        if inside and "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            entry.setdefault(k.strip(), v.strip())
    if entry.get("Type", "Application") != "Application":
        return None
    if entry.get("NoDisplay", "").lower() == "true" or entry.get("Hidden", "").lower() == "true":
        return None
    name = next((entry[f"Name[{l}]"] for l in langs if f"Name[{l}]" in entry), entry.get("Name", ""))
    if not name or not entry.get("Exec"):
        return None
    app = {"name": name, "exec": entry["Exec"], "icon": entry.get("Icon", ""),
           "id": Path(path).stem, "wmclass": entry.get("StartupWMClass", "").strip()}
    app["match"] = guess_class(app)
    return app


def exec_command(exec_line):
    """Premier programme réel d'une ligne Exec (sans codes %u, variables d'environnement, enveloppes)."""
    try:
        toks = shlex.split(exec_line)
    except ValueError:
        toks = exec_line.split()
    toks = [t for t in toks if not re.fullmatch(r"%[a-zA-Z]", t)]
    while toks:
        t = toks[0]
        base = os.path.basename(t)
        if "=" in t and not t.startswith("/") and not t.startswith("-"):
            toks.pop(0)
        elif base in WRAPPERS:
            toks.pop(0)
            while toks and toks[0].startswith("-"):
                toks.pop(0)
        else:
            break
    return toks


def guess_class(app):
    """Texte à chercher dans la classe / l'app_id de la fenêtre pour reconnaître l'application."""
    if app.get("wmclass"):
        return app["wmclass"].lower()
    m = re.search(r"steam://rungameid/(\d+)", app.get("exec", ""))
    if m:
        return f"steam_app_{m.group(1)}"
    toks = exec_command(app.get("exec", ""))
    ident = app.get("id", "")
    if toks and os.path.basename(toks[0]) == "flatpak":          # flatpak run [options] ID [args]
        rest = [t for t in toks[1:] if t != "run" and not t.startswith("-")]
        if rest:
            ident = rest[0]
    if "." in ident and "/" not in ident:                        # org.mozilla.firefox -> firefox
        return ident.rsplit(".", 1)[-1].lower()
    if ident:
        return ident.lower()
    return os.path.basename(toks[0]).lower() if toks else ""


def list_apps():
    """Toutes les applications installées, triées par nom (le dossier utilisateur prime)."""
    found = {}
    for d in app_dirs():
        try:
            files = sorted(d.glob("*.desktop"))
        except OSError:
            continue
        for f in files:
            if f.stem in found:
                continue
            app = parse_desktop(f)
            if app:
                found[f.stem] = app
    return sorted(found.values(), key=lambda a: a["name"].casefold())


# ----------------------------------------------------------------- profils ----
def _new_profile_dict(app):
    return {"enabled": True, "match": {"class": app["match"], "title": ""}, "bindings": {}, "hypershift": {},
            "pad": {"bindings": {}, "hypershift": {}},
            "app": {"name": app["name"], "id": app.get("id", ""), "icon": app.get("icon", "")}}


def find_app_profile(cfg, app):
    cls = (app.get("match") or "").strip().lower()
    if not cls:
        return None
    for name, p in cfg["profiles"].items():
        m = p.get("match")
        if m and (m.get("class") or "").strip().lower() == cls and not (m.get("title") or "").strip():
            return name
    return None


def ensure_app_profile(cfg, app):
    """Profil lié à l'application : créé s'il n'existe pas. Renvoie (nom, créé ?)."""
    name = find_app_profile(cfg, app)
    if name:
        return name, False
    base, name, n = app["name"], app["name"], 2
    while name in cfg["profiles"]:
        name = f"{base} ({n})"
        n += 1
    cfg["profiles"][name] = _new_profile_dict(app)
    return name, True


def app_from_window(cls):
    """Application « inconnue » décrite par la classe d'une fenêtre ouverte."""
    last = (cls or "").split()[-1] if cls else ""
    return {"name": last.capitalize() or "Programme", "exec": "", "icon": "", "id": "", "match": last.lower(),
            "wmclass": last}


# --------------------------------------------------------------- interface ----
def _icon(app):
    ic = app.get("icon", "")
    if not ic:
        return QIcon()
    if ic.startswith("/"):
        return QIcon(ic) if os.path.exists(ic) else QIcon()
    return QIcon.fromTheme(ic)


class AppList(QWidget):
    """Recherche + liste des applications installées."""

    chosen = pyqtSignal(object)      # double-clic / Entrée : dictionnaire de l'application

    def __init__(self, apps=None):
        super().__init__()
        self.apps = list_apps() if apps is None else apps
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher une application…")
        self.search.textChanged.connect(self._filter)
        v.addWidget(self.search)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda *_: self._emit())
        v.addWidget(self.list, 1)
        self.count = QLabel()
        self.count.setObjectName("muted")
        v.addWidget(self.count)
        self.mark = set()
        self.fill()

    def fill(self, marked=()):
        """Remplit la liste ; `marked` : classes déjà associées à un profil (affichées avec ●)."""
        self.mark = {m.lower() for m in marked if m}
        self.list.clear()
        for i, app in enumerate(self.apps):
            dot = "● " if app["match"] in self.mark else ""
            item = QListWidgetItem(_icon(app), f"{dot}{app['name']}")
            item.setToolTip(f"{app['exec']}\nClasse / app_id : {app['match']}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            self.list.addItem(item)
        self._filter(self.search.text())

    def _filter(self, text):
        t = (text or "").strip().lower()
        shown = 0
        for r in range(self.list.count()):
            item = self.list.item(r)
            app = self.apps[item.data(Qt.ItemDataRole.UserRole)]
            hide = bool(t) and t not in app["name"].lower() and t not in app["match"] and t not in app["id"].lower()
            item.setHidden(hide)
            shown += 0 if hide else 1
        self.count.setText(f"{shown} application(s)")

    def current_app(self):
        item = self.list.currentItem()
        return self.apps[item.data(Qt.ItemDataRole.UserRole)] if item is not None else None

    def _emit(self):
        app = self.current_app()
        if app:
            self.chosen.emit(app)


def detect_window_app(parent, button=None, done=None):
    """Après 3 s, lit la fenêtre au premier plan et appelle done(app) (ou prévient si rien n'est détecté)."""
    if button is not None:
        button.setEnabled(False)
        button.setText("Clique dans la fenêtre voulue…")

    def grab():
        cls, title = rc.active_window()
        if button is not None:
            button.setEnabled(True)
            button.setText("Autre programme ouvert (3 s)…")
        if not cls:
            return QMessageBox.information(
                parent, "Détection", "Aucune fenêtre détectée (voir les outils requis dans le README : "
                "sous GNOME Wayland, l'extension « Window Calls » est nécessaire).")
        if done:
            done(app_from_window(cls))
    QTimer.singleShot(3000, grab)


class AppPickerDialog(QDialog):
    """Choisir un programme (liste des applications installées ou fenêtre ouverte) pour un profil."""

    def __init__(self, parent, marked=()):
        super().__init__(parent)
        self.setWindowTitle("Associer à un programme")
        self.setMinimumSize(520, 560)
        self.app = None
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Choisis le programme : le profil s'activera tout seul quand il sera au premier plan."))
        self.apps = AppList()
        self.apps.fill(marked)
        self.apps.chosen.connect(self._pick)
        v.addWidget(self.apps, 1)
        self.other = QPushButton("Autre programme ouvert (3 s)…")
        self.other.clicked.connect(lambda *_: detect_window_app(self, self.other, self._pick))
        v.addWidget(self.other)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _pick(self, app):
        self.app = app
        self.accept()

    def _ok(self):
        app = self.apps.current_app()
        if not app:
            return QMessageBox.information(self, "Programme", "Sélectionne un programme dans la liste.")
        self._pick(app)


def pick_app_profile(parent, store):
    """Bouton « Associer à un programme » d'un appareil : crée / retrouve le profil du programme choisi
    et le sélectionne. Renvoie le nom du profil, ou None."""
    marked = [(p.get("match") or {}).get("class", "") for p in store.cfg["profiles"].values()]
    d = AppPickerDialog(parent, marked)
    if not d.exec() or not d.app:
        return None
    name, created = ensure_app_profile(store.cfg, d.app)
    store.current = name
    store.save(parent)
    store.switched.emit()
    if created and not d.app.get("match"):
        QMessageBox.information(parent, "Profil", "Ce programme n'a pas de classe de fenêtre connue : renseigne-la "
                                "dans l'onglet « Jeux associés » pour que le profil s'active.")
    return name


class GamesPage(QWidget):
    """Onglet « Jeux associés » : applications installées à gauche, profils par application à droite."""

    def __init__(self, store, on_select=None):
        super().__init__()
        self.store, self.on_select = store, on_select
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        head = QLabel("JEUX ASSOCIÉS — PROFILS PAR APPLICATION")
        head.setObjectName("cardTitle")
        outer.addWidget(head)

        det = QHBoxLayout()
        self.backend = QLabel()
        self.backend.setObjectName("muted")
        self.test_btn = QPushButton("Tester la détection (3 s)")
        self.test_btn.clicked.connect(lambda *_: self.test_detection())
        det.addWidget(self.backend, 1)
        self.ext_btn = QPushButton("Installer l'extension de détection GNOME")
        self.ext_btn.clicked.connect(lambda *_: self.install_extension())
        self.ext_btn.setVisible(rc.detect_backend() == "gnome")
        det.addWidget(self.ext_btn)
        det.addWidget(self.test_btn)
        outer.addLayout(det)
        self._backend_text()

        h = QHBoxLayout()
        h.setSpacing(18)
        outer.addLayout(h, 1)

        left = QVBoxLayout()
        title = QLabel("Applications installées")
        title.setObjectName("cardTitle")
        left.addWidget(title)
        self.apps = AppList()
        self.apps.chosen.connect(self.create_for)
        left.addWidget(self.apps, 1)
        b1 = QPushButton("Créer un profil pour cette application")
        b1.setObjectName("primary")
        b1.clicked.connect(lambda *_: self.create_for(self.apps.current_app()))
        self.other = QPushButton("Autre programme ouvert (3 s)…")
        self.other.clicked.connect(lambda *_: detect_window_app(self, self.other, self.create_for))
        left.addWidget(b1)
        left.addWidget(self.other)
        h.addLayout(left, 1)

        right = QVBoxLayout()
        title2 = QLabel("Profils par application")
        title2.setObjectName("cardTitle")
        right.addWidget(title2)
        self.plist = QListWidget()
        self.plist.currentRowChanged.connect(self.on_profile_selected)
        right.addWidget(self.plist, 1)
        self.enabled = QCheckBox("Profil activé")
        self.enabled.toggled.connect(self.on_edited)
        right.addWidget(self.enabled)
        form = QFormLayout()
        self.m_class = QLineEdit()
        self.m_class.setPlaceholderText("ex. firefox, steam_app_1234")
        self.m_title = QLineEdit()
        self.m_title.setPlaceholderText("(optionnel) ex. YouTube")
        for e in (self.m_class, self.m_title):
            e.editingFinished.connect(self.on_edited)
        form.addRow("Classe / app_id contient", self.m_class)
        form.addRow("Titre de fenêtre contient", self.m_title)
        right.addLayout(form)
        row = QHBoxLayout()
        self.edit_btn = QPushButton("Utiliser ce profil")
        self.edit_btn.clicked.connect(lambda *_: self.select_current())
        self.del_btn = QPushButton("Supprimer")
        self.del_btn.clicked.connect(lambda *_: self.delete_current())
        row.addWidget(self.edit_btn)
        row.addWidget(self.del_btn)
        row.addStretch(1)
        right.addLayout(row)
        self.hint = QLabel("Les assignations de chaque appareil se règlent dans son onglet, avec ce profil "
                           "sélectionné : il s'active tout seul quand le programme est au premier plan.")
        self.hint.setWordWrap(True)
        self.hint.setObjectName("muted")
        right.addWidget(self.hint)
        h.addLayout(right, 1)

        store.changed.connect(self._on_store)
        self.reload_profiles()

    # -- détection de fenêtre
    def _backend_text(self):
        b = rc.detect_backend()
        extra = {"none": " — aucune méthode disponible : seul le profil Global s'applique.",
                 "gnome": " (nécessite l'extension de détection : « Window Calls » ou celle de Lumen Control)"
                 }.get(b, "")
        self.backend.setText(f"Détection de la fenêtre active : {b}{extra}")

    def install_extension(self):
        ok, msg = rc_gnome_ext.install()
        (QMessageBox.information if ok else QMessageBox.warning)(self, "Extension GNOME", msg)

    def test_detection(self):
        self.test_btn.setEnabled(False)
        self.test_btn.setText("Passe sur une autre fenêtre…")

        def grab():
            cls, title = rc.active_window()
            self.test_btn.setEnabled(True)
            self.test_btn.setText("Tester la détection (3 s)")
            QMessageBox.information(
                self, "Détection", f"Fenêtre détectée : {cls}\nTitre : {title}" if cls else
                "Aucune fenêtre détectée. Sous GNOME Wayland, installe l'extension « Window Calls » ; "
                "sous X11, le paquet x11-utils (xprop).")
        QTimer.singleShot(3000, grab)

    # -- profils
    def _app_profiles(self):
        return [n for n, p in self.store.cfg["profiles"].items() if p.get("match") is not None]

    def cur_profile(self):
        item = self.plist.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def reload_profiles(self, select=None):
        names = self._app_profiles()
        self.plist.blockSignals(True)
        self.plist.clear()
        for n in names:
            p = self.store.cfg["profiles"][n]
            m = p.get("match") or {}
            item = QListWidgetItem(_icon(p.get("app") or {}), f"{n}   ({m.get('class') or '?'})")
            item.setData(Qt.ItemDataRole.UserRole, n)
            self.plist.addItem(item)
        self.plist.blockSignals(False)
        self.plist.setCurrentRow(names.index(select) if select in names else 0)
        self.apps.fill([(self.store.cfg["profiles"][n].get("match") or {}).get("class", "") for n in names])
        self.on_profile_selected()

    def _on_store(self, source):
        if source is not self:
            self.reload_profiles(self.cur_profile())

    def on_profile_selected(self, *_):
        name = self.cur_profile()
        has = bool(name)
        for w in (self.enabled, self.m_class, self.m_title, self.edit_btn, self.del_btn):
            w.setEnabled(has)
        if not has:
            return
        p = self.store.cfg["profiles"][name]
        m = p.get("match") or {}
        self._loading = True
        self.enabled.setChecked(p.get("enabled", True))
        self.m_class.setText(m.get("class", ""))
        self.m_title.setText(m.get("title", ""))
        self._loading = False

    def on_edited(self, *_):
        name = self.cur_profile()
        if self._loading or not name:
            return
        p = self.store.cfg["profiles"][name]
        p["enabled"] = self.enabled.isChecked()
        p["match"] = {"class": self.m_class.text().strip(), "title": self.m_title.text().strip()}
        self.store.save(self)

    def create_for(self, app):
        if not app:
            return QMessageBox.information(self, "Programme", "Sélectionne un programme dans la liste.")
        name, created = ensure_app_profile(self.store.cfg, app)
        if created:
            self.store.save(self)
        self.reload_profiles(name)
        self.store.current = name
        self.store.switched.emit()
        if self.on_select:
            self.on_select(name)

    def select_current(self):
        name = self.cur_profile()
        if name:
            self.store.current = name
            self.store.switched.emit()
            if self.on_select:
                self.on_select(name)

    def delete_current(self):
        name = self.cur_profile()
        if not name or self.store.cfg["profiles"][name].get("match") is None:
            return
        if QMessageBox.question(self, "Supprimer", f"Supprimer le profil « {name} » ?") \
                != QMessageBox.StandardButton.Yes:
            return
        del self.store.cfg["profiles"][name]
        if self.store.current == name:
            self.store.current = "Global"
        self.store.save(self)
        self.reload_profiles()
        self.store.switched.emit()
