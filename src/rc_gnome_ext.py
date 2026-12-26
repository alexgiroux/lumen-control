"""Mini-extension GNOME Shell (45 et plus) qui donne la fenêtre active au démon.

Même interface D-Bus que « Window Calls » (org.gnome.Shell.Extensions.Windows.List) : le démon fonctionne avec
l'une ou l'autre. Utile quand Window Calls est refusée comme « incompatible avec votre version de GNOME »."""
import json
import shutil
import subprocess
from pathlib import Path

UUID = "razer-control-window@local"
TARGET = Path.home() / ".local/share/gnome-shell/extensions" / UUID

METADATA = {
    "uuid": UUID,
    "name": "Lumen Control : fenêtre active",
    "description": "Expose la fenêtre active (classe, titre) en D-Bus pour les profils par application.",
    "shell-version": ["45", "46", "47", "48", "49", "50", "51", "52", "53"],
    "version": 1,
}

EXTENSION_JS = """import Gio from 'gi://Gio';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const IFACE = `
<node>
  <interface name="org.gnome.Shell.Extensions.Windows">
    <method name="List">
      <arg type="s" direction="out" name="windows"/>
    </method>
  </interface>
</node>`;

export default class RazerControlWindow extends Extension {
    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, '/org/gnome/Shell/Extensions/Windows');
    }

    disable() {
        if (this._dbus) {
            this._dbus.unexport();
            this._dbus = null;
        }
    }

    List() {
        const w = global.display.focus_window;
        if (!w)
            return '[]';
        return JSON.stringify([{
            id: w.get_id(),
            pid: w.get_pid(),
            focus: true,
            wm_class: w.get_wm_class() ?? '',
            wm_class_instance: w.get_wm_class_instance() ?? '',
            title: w.get_title() ?? '',
        }]);
    }
}
"""


def _add_to_enabled_list():
    """Ajoute l'extension à la liste org.gnome.shell enabled-extensions (prise en compte à la prochaine session)."""
    import ast
    try:
        cur = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        cur = cur.replace("@as ", "")
        lst = ast.literal_eval(cur) if cur else []
        if UUID not in lst:
            lst.append(UUID)
            r = subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", repr(lst)],
                               capture_output=True, text=True, timeout=10)
            return r.returncode == 0
        return True
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError):
        return False


def install():
    """Copie l'extension chez l'utilisateur. Renvoie (ok, message)."""
    try:
        TARGET.mkdir(parents=True, exist_ok=True)
        (TARGET / "metadata.json").write_text(json.dumps(METADATA, indent=2, ensure_ascii=False))
        (TARGET / "extension.js").write_text(EXTENSION_JS)
    except OSError as exc:
        return False, f"Impossible d'écrire l'extension : {exc}"
    enabled = False
    if shutil.which("gnome-extensions"):
        try:
            r = subprocess.run(["gnome-extensions", "enable", UUID], capture_output=True, text=True, timeout=10)
            enabled = r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            pass
    if not enabled and shutil.which("gsettings"):        # GNOME ne connaît pas encore l'extension : on l'inscrit nous-mêmes
        enabled = _add_to_enabled_list()
    return True, (
        "Extension installée" + (" et activée" if enabled else "") + f" dans {TARGET}.\n\n"
        "Déconnecte-toi puis reconnecte-toi (obligatoire sous Wayland), "
        + ("" if enabled else f"puis lance : gnome-extensions enable {UUID}\n")
        + "Vérifie ensuite avec « Tester la détection » dans l'onglet Jeux associés.")
