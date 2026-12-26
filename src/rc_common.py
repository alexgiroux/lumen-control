"""Éléments partagés entre l'interface (lumen_control.py, rc_remap_ui.py)
et le démon de remappage (lumen_remap.py)."""
import ast
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "lumen-control"
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "lumen-control"


def _adopt_old_dir(new):
    """Première exécution sous le nom Lumen Control : reprend une copie des réglages de l'ancien nom (razer-control)."""
    old = new.with_name("razer-control")
    if new.exists() or not old.is_dir():
        return
    tmp = new.with_name(new.name + ".%d" % os.getpid())
    try:
        shutil.copytree(old, tmp, ignore=shutil.ignore_patterns("*.log"))
        tmp.rename(new)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)


_adopt_old_dir(CONFIG_DIR)
_adopt_old_dir(DATA_DIR)

REMAP_FILE = CONFIG_DIR / "remap.json"
STATUS_FILE = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "lumen-control-status.json"

MODES = [
    ("once", "Une fois"),
    ("hold", "Répéter tant que la touche est tenue"),
    ("toggle", "Basculer marche / arrêt"),
]


# ------------------------------------------------------------ configuration
# Disposition d'usine du pavé Tartarus V2 (position -> touche évdev) : évite l'apprentissage touche par touche.
# « Réapprendre » (dans la page du pavé) corrige une position si le pavé a été reprogrammé (Synapse sous Windows).
FACTORY_KEYPAD = {
    "01": "KEY_1", "02": "KEY_2", "03": "KEY_3", "04": "KEY_4", "05": "KEY_5",
    "06": "KEY_TAB", "07": "KEY_Q", "08": "KEY_W", "09": "KEY_E", "10": "KEY_R",
    "11": "KEY_CAPSLOCK", "12": "KEY_A", "13": "KEY_S", "14": "KEY_D", "15": "KEY_F",
    "16": "KEY_LEFTSHIFT", "17": "KEY_Z", "18": "KEY_X", "19": "KEY_C",
    "20": "KEY_SPACE",
    "HAUT": "KEY_UP", "BAS": "KEY_DOWN", "GAUCHE": "KEY_LEFT", "DROITE": "KEY_RIGHT",
}


def default_config():
    return {
        "devices": ["razer"],  # sous-chaînes du nom des périphériques à intercepter
        "hypershift_key": "KEY_CAPSLOCK",
        "gaming_mode": False,  # désactive la touche Windows
        "keypad_devices": ["tartarus"],   # appareils traités comme pavé (tables séparées du clavier)
        "keypad_hypershift_key": "",       # touche (évdev) du pavé qui sert d'Hypershift
        "mouse_buttons": {},               # boutons latéraux de la souris : "S1".."S3" -> bouton évdev détecté
        "clutch_dpi": 400,                 # DPI de l'embrayage de sensibilité de la souris (pour détecter son bouton)
        "keypad_map": dict(FACTORY_KEYPAD),  # position du pavé ("01".."20") -> touche évdev apprise
        "profiles": {"Global": {"enabled": True, "match": None, "bindings": {}, "hypershift": {},
                                "pad": {"bindings": {}, "hypershift": {}}}},
        "macros": {},
    }


def load_config():
    cfg = default_config()
    try:
        data = json.loads(REMAP_FILE.read_text())
    except (OSError, ValueError):
        return cfg
    if isinstance(data, dict):
        for k in cfg:
            if isinstance(data.get(k), type(cfg[k])):
                cfg[k] = data[k]
    if not cfg["keypad_map"]:                       # jamais appris (ou effacé) : disposition d'usine
        cfg["keypad_map"] = dict(FACTORY_KEYPAD)
    if "Global" not in cfg["profiles"]:
        cfg["profiles"] = {"Global": default_config()["profiles"]["Global"], **cfg["profiles"]}
    for p in cfg["profiles"].values():
        if isinstance(p, dict):
            p.setdefault("bindings", {})
            p.setdefault("hypershift", {})
            pad = p.setdefault("pad", {})
            if not isinstance(pad, dict):
                pad = p["pad"] = {}
            pad.setdefault("bindings", {})
            pad.setdefault("hypershift", {})
    return cfg


def save_config(cfg):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = REMAP_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False))
    os.replace(tmp, REMAP_FILE)


# ------------------------------------------------------------ noms de touches
def name_of(code):
    from evdev import ecodes
    n = ecodes.bytype[ecodes.EV_KEY].get(code)
    if isinstance(n, (list, tuple)):
        n = n[0]
    return n


def code_of(name):
    from evdev import ecodes
    return ecodes.ecodes.get(name)


LOCKED = ("BTN_LEFT",)    # jamais remappable : évite de perdre le clic gauche par erreur
WHEEL_PSEUDO = ("REL_WHEEL_UP", "REL_WHEEL_DOWN")   # crans de molette (pavé), pas de vrais codes de touche


def canon(name):
    """Nom canonique d'une touche (BTN_MOUSE -> BTN_LEFT), ou None si inconnu."""
    if name in WHEEL_PSEUDO:
        return name
    code = code_of(name)
    return name_of(code) if code is not None else None


def all_key_names(targets_only=False):
    """Noms utilisables. targets_only: seulement les touches que le démon peut émettre."""
    from evdev import ecodes
    out = []
    for code, n in sorted(ecodes.bytype[ecodes.EV_KEY].items()):
        if isinstance(n, (list, tuple)):
            n = n[0]
        if targets_only and not (n.startswith("KEY_") and code < 249):
            continue
        out.append(n)
    return out


# ------------------------------------------------------- fenêtre active
def window_matches(match, cls, title):
    """match = {"class": "...", "title": "..."} ; sous-chaîne, insensible à la casse."""
    if not match:
        return False
    c = (match.get("class") or "").strip().lower()
    t = (match.get("title") or "").strip().lower()
    if not c and not t:
        return False
    if c and c not in cls.lower():
        return False
    if t and t not in title.lower():
        return False
    return True


def _run(cmd, timeout=1.5):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def detect_backend():
    env = os.environ
    desktop = env.get("XDG_CURRENT_DESKTOP", "").upper()
    wayland = env.get("XDG_SESSION_TYPE") == "wayland" or bool(env.get("WAYLAND_DISPLAY"))
    if env.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        return "hyprland"
    if env.get("SWAYSOCK") and shutil.which("swaymsg"):
        return "sway"
    if wayland and "KDE" in desktop and shutil.which("kdotool"):
        return "kde"
    if wayland and "GNOME" in desktop and shutil.which("gdbus"):
        return "gnome"
    if env.get("DISPLAY") and shutil.which("xprop"):
        return "x11"  # sous Wayland: ne voit que les fenêtres XWayland
    return "none"


def _x11():
    out = _run(["xprop", "-root", "_NET_ACTIVE_WINDOW"])
    m = re.search(r"0x[0-9a-fA-F]+", out)
    if not m or int(m.group(), 16) == 0:
        return "", ""
    out = _run(["xprop", "-id", m.group(), "WM_CLASS", "_NET_WM_NAME"])
    c = re.search(r'WM_CLASS\(STRING\) = "([^"]*)", "([^"]*)"', out)
    t = re.search(r'_NET_WM_NAME\(\w+\) = "(.*)"', out)
    return (f"{c.group(1)} {c.group(2)}" if c else ""), (t.group(1) if t else "")


def _hyprland():
    try:
        d = json.loads(_run(["hyprctl", "activewindow", "-j"]) or "{}")
    except ValueError:
        return "", ""
    return d.get("class", ""), d.get("title", "")


def _sway_focused(node):
    if node.get("focused"):
        cls = node.get("app_id") or (node.get("window_properties") or {}).get("class") or ""
        return cls, node.get("name") or ""
    for child in node.get("nodes", []) + node.get("floating_nodes", []):
        r = _sway_focused(child)
        if r:
            return r
    return None


def _sway():
    try:
        return _sway_focused(json.loads(_run(["swaymsg", "-t", "get_tree"]) or "{}")) or ("", "")
    except ValueError:
        return "", ""


def _kde():
    wid = _run(["kdotool", "getactivewindow"]).strip()
    if not wid:
        return "", ""
    return (_run(["kdotool", "getwindowclassname", wid]).strip(),
            _run(["kdotool", "getwindowname", wid]).strip())


def _gnome():
    # nécessite l'extension GNOME « Window Calls »
    out = _run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell",
                "--object-path", "/org/gnome/Shell/Extensions/Windows",
                "--method", "org.gnome.Shell.Extensions.Windows.List"])
    try:
        for w in json.loads(ast.literal_eval(out.strip())[0]):
            if w.get("focus"):
                return w.get("wm_class", ""), w.get("title", "")
    except (ValueError, SyntaxError, IndexError, TypeError):
        pass
    return "", ""


_BACKENDS = {"x11": _x11, "hyprland": _hyprland, "sway": _sway, "kde": _kde, "gnome": _gnome}


def active_window(backend=None):
    """(classe, titre) de la fenêtre active ; ("", "") si inconnu."""
    backend = backend or detect_backend()
    fn = _BACKENDS.get(backend)
    return fn() if fn else ("", "")
