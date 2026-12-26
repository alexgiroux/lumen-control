"""Remappage : magasin de configuration partagé, dialogues, pages « Macro » et
« Jeux associés ». Édite remap.json, relu en direct par le démon lumen_remap.py."""
import json
import os
import time

from evdev import ecodes  # noqa: F401  (ImportError -> le remappage est signalé comme indisponible)
from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
    QMessageBox, QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

import rc_common as rc

MOUSE_MAP = {
    Qt.MouseButton.LeftButton: "BTN_LEFT",
    Qt.MouseButton.RightButton: "BTN_RIGHT",
    Qt.MouseButton.MiddleButton: "BTN_MIDDLE",
    Qt.MouseButton.BackButton: "BTN_SIDE",
    Qt.MouseButton.ForwardButton: "BTN_EXTRA",
}
OPS = [("tap", "Appui + relâchement"), ("down", "Appui (maintenir)"), ("up", "Relâchement")]
OP_ICON = {"tap": "↕", "down": "↓", "up": "↑", "delay": "⏱"}


def btn(text, slot=None):
    b = QPushButton(text)
    if slot:
        b.clicked.connect(slot)
    return b


def describe(b):
    t = b.get("type")
    if t == "key":
        return "Touche", b.get("key", "?")
    if t == "combo":
        return "Combinaison", " + ".join(b.get("keys", []))
    if t == "macro":
        return "Macro", b.get("macro", "?")
    return "Désactivée", "—"


def short(b):
    """Libellé court d'une assignation (affiché à côté des boutons de la souris)."""
    t = b.get("type")
    if t == "key":
        return b.get("key", "?").replace("KEY_", "")
    if t == "combo":
        return "+".join(k.replace("KEY_", "") for k in b.get("keys", []))
    if t == "macro":
        return "Macro : " + str(b.get("macro", "?"))
    return "Désactivée"


def step_text(s):
    if s.get("op") == "delay":
        return f"⏱  pause {s.get('ms', 0)} ms"
    return f"{OP_ICON.get(s.get('op'), '?')}  {s.get('key', '?')}"


# ----------------------------------------------------- configuration partagée ----
class Store(QObject):
    """Configuration de remappage partagée par toutes les pages."""

    changed = pyqtSignal(object)   # source du changement (pour ne pas se recharger soi-même)
    switched = pyqtSignal()        # profil courant changé

    def __init__(self):
        super().__init__()
        self.cfg = rc.load_config()
        self.current = "Global"

    def save(self, source=None):
        rc.save_config(self.cfg)
        self.changed.emit(source)

    def set_current(self, name):
        if name in self.cfg["profiles"] and name != self.current:
            self.current = name
            self.switched.emit()

    # -- liaison profil d'appareil <-> profil d'éclairage (Chroma Studio)
    lighting = None            # ChromaPage, renseigné par la fenêtre principale

    def lighting_names(self):
        try:
            return list(self.lighting.studio.profile_names()) if self.lighting is not None else []
        except Exception:                                    # noqa: BLE001
            return []

    def lighting_for(self, profile):
        """Profil d'éclairage lié : le choix explicite, sinon celui qui porte le même nom, sinon None."""
        names = self.lighting_names()
        link = self.cfg["profiles"].get(profile, {}).get("lighting")
        if link is None:                       # pas de choix : le profil d'éclairage du même nom, s'il existe
            return profile if profile in names else None
        return link if link in names else None      # "" = aucun

    def link_lighting(self, profile, light):
        prof = self.cfg["profiles"].get(profile)
        if prof is None:
            return
        if light:
            prof["lighting"] = light
        else:
            prof["lighting"] = ""             # chaîne vide = aucun (pas même le profil du même nom)
        self.save()

    def auto_link(self, profile, copy_of=None):
        """Nouveau profil d'appareil : crée le profil d'éclairage du même nom (copie de l'éclairage actuel)."""
        if self.lighting is None:
            return
        try:
            self.lighting.ensure_lighting(profile)
            self.cfg["profiles"][profile]["lighting"] = profile
            self.save()
        except Exception:                                    # noqa: BLE001
            pass

    def current_bindings(self):
        return self.cfg["profiles"].get(self.current, {}).get("bindings", {})


def daemon_status():
    """Contenu du fichier d'état du démon s'il tourne, sinon None."""
    try:
        st = json.loads(rc.STATUS_FILE.read_text())
        try:
            os.kill(st["pid"], 0)
        except PermissionError:                  # démon lancé par un autre utilisateur (root) : il tourne bel et bien
            pass
        if time.time() - st["ts"] > 8:
            return None
        return st
    except (OSError, ValueError, KeyError, TypeError):
        return None


def status_text():
    """(démon actif ?, texte à afficher)."""
    st = daemon_status()
    if not st:
        return False, ("○ Démon de remappage arrêté — lance « lumen-remap » dans un terminal "
                       "(ou active-le au démarrage). Les réglages sont quand même enregistrés.")
    cls = st["window"][0] or "inconnue"
    return True, (f"● Démon actif — fenêtre : {cls} — profils actifs : "
                  f"{', '.join(st['profiles']) or 'aucun'} — {len(st['devices'])} périphérique(s) intercepté(s)")


# ---------------------------------------------------------------- capture ----
class CaptureDialog(QDialog):
    """Attend une touche (ou un bouton de souris) et renvoie son nom evdev."""

    def __init__(self, parent, mouse=False):
        super().__init__(parent)
        self.setWindowTitle("Capture")
        self.mouse, self.name = mouse, None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Appuie sur la touche" + (" ou le bouton de souris" if mouse else "") + "…"))
        cancel = btn("Annuler", self.reject)
        cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lay.addWidget(cancel)

    def keyPressEvent(self, e):
        if e.isAutoRepeat():
            return
        name = rc.name_of(e.nativeScanCode() - 8)  # code xkb = code evdev + 8
        if name:
            self.name = name
            self.accept()

    def mousePressEvent(self, e):
        name = MOUSE_MAP.get(e.button())
        if self.mouse and name:
            self.name = name
            self.accept()


class KeyPicker(QWidget):
    def __init__(self, parent=None, targets_only=False, mouse=False):
        super().__init__(parent)
        self.mouse = mouse
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.addItems(rc.all_key_names(targets_only))
        self.combo.setCurrentIndex(-1)
        h.addWidget(self.combo, 1)
        b = btn("Capturer", self._capture)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        h.addWidget(b)

    def _capture(self):
        d = CaptureDialog(self, self.mouse)
        if d.exec() and d.name:
            self.combo.setCurrentText(d.name)

    def value(self):
        return rc.canon(self.combo.currentText().strip())

    def set_value(self, name):
        self.combo.setCurrentText(name or "")


# --------------------------------------------------------------- dialogues ----
class BindingDialog(QDialog):
    def __init__(self, parent, macros, src=None, binding=None):
        super().__init__(parent)
        self.setWindowTitle("Assignation de touche")
        self.result_binding = None
        self.removed = False
        self.orig_src = src
        form = QFormLayout(self)

        self.src = KeyPicker(self, mouse=True)
        self.src.set_value(src)
        form.addRow("Touche / bouton d'origine", self.src)

        self.kind = QComboBox()
        for k, label in (("key", "Remapper vers une touche"), ("combo", "Combinaison de touches"),
                         ("macro", "Lancer une macro"), ("disabled", "Désactiver la touche")):
            self.kind.addItem(label, k)
        form.addRow("Action", self.kind)

        self.stack = QStackedWidget()
        self.target = KeyPicker(self, targets_only=True)
        self.stack.addWidget(self.target)

        combo_page = QWidget()
        ch = QVBoxLayout(combo_page)
        ch.setContentsMargins(0, 0, 0, 0)
        self.combo_text = QLineEdit()
        self.combo_text.setPlaceholderText("ex. KEY_LEFTCTRL+KEY_C")
        self.combo_pick = KeyPicker(self, targets_only=True)
        row = QHBoxLayout()
        row.addWidget(self.combo_pick, 1)
        row.addWidget(btn("Ajouter", self._combo_add))
        row.addWidget(btn("Effacer", self.combo_text.clear))
        ch.addWidget(self.combo_text)
        ch.addLayout(row)
        self.stack.addWidget(combo_page)

        self.macro = QComboBox()
        self.macro.addItems(list(macros))
        self.stack.addWidget(self.macro)
        self.stack.addWidget(QLabel("La touche ne fera plus rien."))
        form.addRow("Détail", self.stack)
        self.kind.currentIndexChanged.connect(self.stack.setCurrentIndex)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        if binding:
            rm = QPushButton("Retirer l'assignation")
            rm.clicked.connect(self._remove)
            bb.addButton(rm, QDialogButtonBox.ButtonRole.ActionRole)
        form.addRow(bb)

        if binding:
            t = binding.get("type", "key")
            self.kind.setCurrentIndex(max(self.kind.findData(t), 0))
            self.target.set_value(binding.get("key"))
            self.combo_text.setText("+".join(binding.get("keys", [])))
            self.macro.setCurrentText(binding.get("macro", ""))

    def _combo_add(self):
        v = self.combo_pick.value()
        if v:
            cur = self.combo_text.text().strip()
            self.combo_text.setText(f"{cur}+{v}" if cur else v)

    def _remove(self):
        self.removed = True
        self.accept()

    def _ok(self):
        src = self.src.value()
        if not src:
            return QMessageBox.warning(self, "Touche", "Touche d'origine invalide.")
        if src in rc.LOCKED:
            return QMessageBox.warning(self, "Clic gauche", "Le clic gauche ne peut pas être modifié, pour "
                                       "éviter de perdre le clic par erreur.")
        kind = self.kind.currentData()
        if kind == "key":
            k = self.target.value()
            if not k:
                return QMessageBox.warning(self, "Touche", "Touche de destination invalide.")
            b = {"type": "key", "key": k}
        elif kind == "combo":
            keys = [rc.canon(x.strip()) for x in self.combo_text.text().split("+") if x.strip()]
            if not keys or None in keys:
                return QMessageBox.warning(self, "Combinaison", "Combinaison invalide.")
            b = {"type": "combo", "keys": keys}
        elif kind == "macro":
            if not self.macro.currentText():
                return QMessageBox.warning(self, "Macro", "Crée d'abord une macro (onglet Macro).")
            b = {"type": "macro", "macro": self.macro.currentText()}
        else:
            b = {"type": "disabled"}
        self.result_binding = (src, b)
        self.accept()


class StepDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Ajouter une touche")
        self.step = None
        form = QFormLayout(self)
        self.op = QComboBox()
        for k, label in OPS:
            self.op.addItem(label, k)
        self.key = KeyPicker(self, targets_only=True)
        form.addRow("Type", self.op)
        form.addRow("Touche", self.key)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _ok(self):
        k = self.key.value()
        if not k:
            return QMessageBox.warning(self, "Touche", "Touche invalide.")
        self.step = {"op": self.op.currentData(), "key": k}
        self.accept()


class RecordDialog(QDialog):
    """Enregistre appuis/relâchements avec leurs délais."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Enregistrement de macro")
        self.events, self.steps = [], []
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Enregistrement en cours : tape ta séquence dans cette fenêtre,\n"
                             "puis clique sur « Terminer »."))
        self.count = QLabel("0 événement")
        lay.addWidget(self.count)
        row = QHBoxLayout()
        for b in (btn("Terminer", self._finish), btn("Annuler", self.reject)):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # sinon Espace/Entrée activeraient le bouton
            row.addWidget(b)
        lay.addLayout(row)

    def _add(self, e, op):
        if e.isAutoRepeat():
            return
        name = rc.name_of(e.nativeScanCode() - 8)
        if name:
            self.events.append((time.monotonic(), op, name))
            self.count.setText(f"{len(self.events)} événement(s)")

    def keyPressEvent(self, e):
        self._add(e, "down")

    def keyReleaseEvent(self, e):
        self._add(e, "up")

    def _finish(self):
        prev = None
        for t, op, name in self.events:
            if prev is not None:
                gap = round((t - prev) * 1000)
                if gap >= 10:
                    self.steps.append({"op": "delay", "ms": gap})
            self.steps.append({"op": op, "key": name})
            prev = t
        self.accept()


# ------------------------------------------------------- page « Jeux associés » ----
class ProfilesPage(QWidget):
    """Profils par application et liste de leurs assignations."""

    def __init__(self, store):
        super().__init__()
        self.store = store
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        head = QLabel("JEUX ASSOCIÉS — PROFILS PAR APPLICATION")
        head.setObjectName("cardTitle")
        outer.addWidget(head)
        h = QHBoxLayout()
        h.setSpacing(18)
        outer.addLayout(h, 1)

        left = QVBoxLayout()
        self.plist = QListWidget()
        self.plist.setFixedWidth(210)
        self.plist.currentRowChanged.connect(self.on_profile_selected)
        left.addWidget(self.plist)
        left.addWidget(btn("Nouveau profil", self.new_profile))
        left.addWidget(btn("Dupliquer", self.dup_profile))
        self.del_profile_btn = btn("Supprimer", self.del_profile)
        left.addWidget(self.del_profile_btn)
        h.addLayout(left)

        right = QVBoxLayout()
        self.enabled = QCheckBox("Profil activé")
        self.enabled.toggled.connect(self.on_profile_edited)
        right.addWidget(self.enabled)
        form = QFormLayout()
        self.m_class = QLineEdit()
        self.m_class.setPlaceholderText("ex. firefox, code, steam_app_1234")
        self.m_title = QLineEdit()
        self.m_title.setPlaceholderText("(optionnel) ex. YouTube")
        for e in (self.m_class, self.m_title):
            e.editingFinished.connect(self.on_profile_edited)
        self.detect_btn = btn("Détecter la fenêtre (3 s)", self.detect_window)
        form.addRow("Application (classe / app_id contient)", self.m_class)
        form.addRow("Titre de fenêtre contient", self.m_title)
        form.addRow("", self.detect_btn)
        right.addLayout(form)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setObjectName("muted")
        right.addWidget(self.hint)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Touche d'origine", "Action", "Détail"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.edit_binding)
        right.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addWidget(btn("Ajouter", self.add_binding))
        row.addWidget(btn("Modifier", self.edit_binding))
        row.addWidget(btn("Supprimer", self.del_binding))
        row.addStretch()
        right.addLayout(row)
        h.addLayout(right, 1)

        store.changed.connect(self._on_store)
        self.reload_profiles()

    @property
    def cfg(self):
        return self.store.cfg

    def save(self):
        self.store.save(self)

    def _on_store(self, source):
        if source is not self:
            self.reload_table()

    def cur_profile(self):
        item = self.plist.currentItem()
        return item.text() if item else None

    def reload_profiles(self, select=None):
        names = list(self.cfg["profiles"])
        self.plist.blockSignals(True)
        self.plist.clear()
        self.plist.addItems(names)
        self.plist.blockSignals(False)
        self.plist.setCurrentRow(names.index(select) if select in names else 0)
        self.on_profile_selected()

    def on_profile_selected(self, *_):
        name = self.cur_profile()
        if not name:
            return
        p = self.cfg["profiles"][name]
        is_global = p.get("match") is None
        self._loading = True
        self.enabled.setChecked(p.get("enabled", True))
        m = p.get("match") or {}
        self.m_class.setText(m.get("class", ""))
        self.m_title.setText(m.get("title", ""))
        self._loading = False
        for w in (self.m_class, self.m_title, self.detect_btn, self.del_profile_btn):
            w.setEnabled(not is_global)
        self.hint.setText(
            "Profil Global : toujours actif ; les profils d'application s'ajoutent par-dessus "
            "et gagnent en cas de conflit." if is_global else
            "Ce profil s'active quand la fenêtre au premier plan correspond. "
            "Un profil sans application ni titre ne s'active jamais.")
        self.reload_table()

    def on_profile_edited(self, *_):
        name = self.cur_profile()
        if self._loading or not name:
            return
        p = self.cfg["profiles"][name]
        p["enabled"] = self.enabled.isChecked()
        if p.get("match") is not None:
            p["match"] = {"class": self.m_class.text().strip(), "title": self.m_title.text().strip()}
        self.save()

    def new_profile(self):
        name, ok = QInputDialog.getText(self, "Nouveau profil", "Nom du profil :")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.cfg["profiles"]:
            return QMessageBox.warning(self, "Profil", "Ce nom existe déjà.")
        self.cfg["profiles"][name] = {"enabled": True, "match": {"class": "", "title": ""}, "bindings": {}}
        self.save()
        self.reload_profiles(name)

    def dup_profile(self):
        src = self.cur_profile()
        if not src:
            return
        name, ok = QInputDialog.getText(self, "Dupliquer", "Nom de la copie :", text=f"{src} (copie)")
        name = name.strip()
        if not ok or not name or name in self.cfg["profiles"]:
            return
        cp = json.loads(json.dumps(self.cfg["profiles"][src]))
        if cp.get("match") is None:
            cp["match"] = {"class": "", "title": ""}
        self.cfg["profiles"][name] = cp
        self.save()
        self.reload_profiles(name)

    def del_profile(self):
        name = self.cur_profile()
        if not name or self.cfg["profiles"][name].get("match") is None:
            return
        if QMessageBox.question(self, "Supprimer", f"Supprimer le profil « {name} » ?") \
                == QMessageBox.StandardButton.Yes:
            del self.cfg["profiles"][name]
            if self.store.current == name:
                self.store.current = "Global"
            self.save()
            self.reload_profiles()

    def detect_window(self):
        self.detect_btn.setText("Clique dans la fenêtre voulue…")
        self.detect_btn.setEnabled(False)

        def grab():
            cls, title = rc.active_window()
            self.detect_btn.setText("Détecter la fenêtre (3 s)")
            self.detect_btn.setEnabled(True)
            if not cls and not title:
                return QMessageBox.information(
                    self, "Détection", "Aucune fenêtre détectée (voir les outils requis dans le README).")
            self.m_class.setText(cls.split()[-1] if cls else "")
            self.on_profile_edited()
        QTimer.singleShot(3000, grab)

    def reload_table(self):
        name = self.cur_profile()
        b = self.cfg["profiles"][name].get("bindings", {}) if name else {}
        self.table.setRowCount(len(b))
        for i, (src, bind) in enumerate(b.items()):
            kind, detail = describe(bind)
            for j, txt in enumerate((src, kind, detail)):
                self.table.setItem(i, j, QTableWidgetItem(txt))

    def _selected_src(self):
        r = self.table.currentRow()
        it = self.table.item(r, 0) if r >= 0 else None
        return it.text() if it else None

    def _edit(self, src, binding):
        name = self.cur_profile()
        d = BindingDialog(self, self.cfg["macros"], src, binding)
        if not d.exec():
            return
        binds = self.cfg["profiles"][name].setdefault("bindings", {})
        if d.removed:
            binds.pop(src, None)
        elif d.result_binding:
            new_src, b = d.result_binding
            if src and src != new_src:
                binds.pop(src, None)
            binds[new_src] = b
        else:
            return
        self.save()
        self.reload_table()

    def add_binding(self):
        if self.cur_profile():
            self._edit(None, None)

    def edit_binding(self, *_):
        src = self._selected_src()
        if src:
            self._edit(src, self.cfg["profiles"][self.cur_profile()]["bindings"].get(src))

    def del_binding(self):
        src = self._selected_src()
        if src:
            self.cfg["profiles"][self.cur_profile()]["bindings"].pop(src, None)
            self.save()
            self.reload_table()


# ------------------------------------------------------------ page « Macro » ----
class MacrosPage(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        head = QLabel("MACROS")
        head.setObjectName("cardTitle")
        outer.addWidget(head)
        h = QHBoxLayout()
        h.setSpacing(18)
        outer.addLayout(h, 1)

        left = QVBoxLayout()
        self.mlist = QListWidget()
        self.mlist.setFixedWidth(210)
        self.mlist.currentRowChanged.connect(self.on_macro_selected)
        left.addWidget(self.mlist)
        left.addWidget(btn("Nouvelle macro", self.new_macro))
        left.addWidget(btn("Renommer", self.rename_macro))
        left.addWidget(btn("Supprimer", self.del_macro))
        h.addLayout(left)

        right = QVBoxLayout()
        form = QFormLayout()
        self.mode = QComboBox()
        for k, label in rc.MODES:
            self.mode.addItem(label, k)
        self.mode.currentIndexChanged.connect(self.on_mode_changed)
        form.addRow("Mode de lancement", self.mode)
        right.addLayout(form)
        self.steps = QListWidget()
        right.addWidget(self.steps, 1)
        row = QHBoxLayout()
        for b in (btn("● Enregistrer", self.record), btn("+ Touche", self.add_key_step),
                  btn("+ Pause", self.add_delay_step), btn("Supprimer", self.del_step),
                  btn("↑", lambda: self.move_step(-1)), btn("↓", lambda: self.move_step(1)),
                  btn("Vider", self.clear_steps)):
            row.addWidget(b)
        right.addLayout(row)
        note = QLabel("Une macro se lie à une touche ou à un bouton de souris depuis la page d'un appareil "
                      "(clique sur la touche → « Lancer une macro »). L'enregistrement capte les touches "
                      "tapées dans la fenêtre d'enregistrement.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        right.addWidget(note)
        h.addLayout(right, 1)
        self.reload_macros()

    @property
    def cfg(self):
        return self.store.cfg

    def save(self):
        self.store.save(self)

    def cur_macro(self):
        item = self.mlist.currentItem()
        return item.text() if item else None

    def reload_macros(self, select=None):
        names = list(self.cfg["macros"])
        self.mlist.blockSignals(True)
        self.mlist.clear()
        self.mlist.addItems(names)
        self.mlist.blockSignals(False)
        self.mlist.setCurrentRow(names.index(select) if select in names else (0 if names else -1))
        self.on_macro_selected()

    def on_macro_selected(self, *_):
        name = self.cur_macro()
        self._loading = True
        self.steps.clear()
        self.mode.setEnabled(bool(name))
        if name:
            m = self.cfg["macros"][name]
            self.mode.setCurrentIndex(max(self.mode.findData(m.get("mode", "once")), 0))
            for s in m.get("steps", []):
                self.steps.addItem(step_text(s))
        self._loading = False

    def on_mode_changed(self, *_):
        name = self.cur_macro()
        if name and not self._loading:
            self.cfg["macros"][name]["mode"] = self.mode.currentData()
            self.save()

    def _steps(self):
        return self.cfg["macros"][self.cur_macro()].setdefault("steps", [])

    def _refresh_steps(self, select=None):
        self.steps.clear()
        for s in self._steps():
            self.steps.addItem(step_text(s))
        if select is not None and 0 <= select < self.steps.count():
            self.steps.setCurrentRow(select)
        self.save()

    def _ask_name(self, title, text=""):
        name, ok = QInputDialog.getText(self, title, "Nom de la macro :", text=text)
        name = name.strip()
        if not ok or not name:
            return None
        if name in self.cfg["macros"] and name != text:
            QMessageBox.warning(self, "Macro", "Ce nom existe déjà.")
            return None
        return name

    def new_macro(self):
        name = self._ask_name("Nouvelle macro")
        if name:
            self.cfg["macros"][name] = {"mode": "once", "steps": []}
            self.save()
            self.reload_macros(name)

    def rename_macro(self):
        old = self.cur_macro()
        if not old:
            return
        new = self._ask_name("Renommer", old)
        if not new or new == old:
            return
        self.cfg["macros"] = {(new if k == old else k): v for k, v in self.cfg["macros"].items()}
        for p in self.cfg["profiles"].values():
            for b in p.get("bindings", {}).values():
                if b.get("type") == "macro" and b.get("macro") == old:
                    b["macro"] = new
        self.save()
        self.reload_macros(new)

    def del_macro(self):
        name = self.cur_macro()
        if not name:
            return
        used = [(pn, k) for pn, p in self.cfg["profiles"].items()
                for k, b in p.get("bindings", {}).items()
                if b.get("type") == "macro" and b.get("macro") == name]
        extra = f"\n{len(used)} assignation(s) de touche utilisant cette macro seront supprimées." if used else ""
        if QMessageBox.question(self, "Supprimer", f"Supprimer la macro « {name} » ?{extra}") \
                != QMessageBox.StandardButton.Yes:
            return
        for pn, k in used:
            self.cfg["profiles"][pn]["bindings"].pop(k, None)
        del self.cfg["macros"][name]
        self.save()
        self.reload_macros()

    def record(self):
        if not self.cur_macro():
            return QMessageBox.information(self, "Macro", "Crée ou sélectionne d'abord une macro.")
        d = RecordDialog(self)
        if d.exec() and d.steps:
            self._steps().extend(d.steps)
            self._refresh_steps()

    def add_key_step(self):
        if not self.cur_macro():
            return
        d = StepDialog(self)
        if d.exec() and d.step:
            self._insert(d.step)

    def add_delay_step(self):
        if not self.cur_macro():
            return
        ms, ok = QInputDialog.getInt(self, "Pause", "Durée (ms) :", 50, 1, 60000)
        if ok:
            self._insert({"op": "delay", "ms": ms})

    def _insert(self, step):
        steps = self._steps()
        r = self.steps.currentRow()
        pos = r + 1 if r >= 0 else len(steps)
        steps.insert(pos, step)
        self._refresh_steps(pos)

    def del_step(self):
        r = self.steps.currentRow()
        if self.cur_macro() and r >= 0:
            del self._steps()[r]
            self._refresh_steps(min(r, self.steps.count() - 2))

    def move_step(self, d):
        r = self.steps.currentRow()
        if not self.cur_macro() or r < 0:
            return
        steps = self._steps()
        n = r + d
        if 0 <= n < len(steps):
            steps[r], steps[n] = steps[n], steps[r]
            self._refresh_steps(n)

    def clear_steps(self):
        if self.cur_macro():
            self._steps().clear()
            self._refresh_steps()
