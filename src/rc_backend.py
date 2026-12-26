"""Accès OpenRazer : état sauvegardé, effets, application des réglages."""
import json
import sys
import rc_common as rc

try:
    from openrazer.client import DeviceManager, constants as C
except ImportError:
    DeviceManager = None
    C = None

CONFIG = rc.CONFIG_DIR / "state.json"

# (id, libellé, a_besoin_couleur, a_besoin_direction)
EFFECTS = [
    ("static", "Statique", True, False),
    ("spectrum", "Spectre (arc-en-ciel)", False, False),
    ("wave", "Vague", False, True),
    ("breathing", "Respiration", True, False),
    ("breathing_random", "Respiration aléatoire", False, False),
    ("reactive", "Réactif", True, False),
    ("starlight", "Étoiles", True, False),
    ("none", "Éteint", False, False),
]
# nom de l'effet -> nom de la capacité OpenRazer
FX_CAP = {"breathing": "breathing_single", "starlight": "starlight_single"}
POLL_RATES = [125, 250, 500, 1000, 2000, 4000, 8000]


# ---------------------------------------------------------------- état ----
def load_state():
    try:
        return json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(state, indent=2))


def default_dev_state():
    return {"effect": "static", "color": [0, 255, 0], "wave_dir": 0,
            "brightness": 100, "dpi": None, "poll": None}


# ------------------------------------------------------ application HW ----
def apply_effect(dev, st):
    fx = dev.fx
    e = st["effect"]
    r, g, b = st["color"]
    cap = FX_CAP.get(e, e)
    try:
        if not fx.has(cap):
            return False
        if e == "static":
            fx.static(r, g, b)
        elif e == "spectrum":
            fx.spectrum()
        elif e == "wave":
            fx.wave(C.WAVE_RIGHT if st["wave_dir"] == 0 else C.WAVE_LEFT)
        elif e == "breathing":
            fx.breathing_single(r, g, b)
        elif e == "breathing_random":
            fx.breathing_random()
        elif e == "reactive":
            fx.reactive(r, g, b, C.REACTIVE_500MS)
        elif e == "starlight":
            fx.starlight_single(r, g, b, C.STARLIGHT_NORMAL)
        elif e == "none":
            fx.none()
        return True
    except Exception as exc:  # appareil déconnecté, effet non géré, etc.
        print(f"[{dev.name}] effet '{e}' refusé: {exc}", file=sys.stderr)
        return False


def apply_state(dev, st):
    apply_effect(dev, st)
    try:
        if dev.has("brightness"):
            dev.brightness = float(st["brightness"])
        if dev.has("dpi") and st.get("dpi"):
            dev.dpi = (int(st["dpi"]), int(st["dpi"]))
        if dev.has("poll_rate") and st.get("poll"):
            dev.poll_rate = int(st["poll"])
    except Exception as exc:
        print(f"[{dev.name}] réglage refusé: {exc}", file=sys.stderr)


def get_manager():
    """(gestionnaire, None) ou (None, message d'erreur)."""
    if DeviceManager is None:
        return None, ("Module 'openrazer' introuvable : installe OpenRazer "
                      "(openrazer.github.io) pour l'éclairage, le DPI et la batterie.")
    try:
        mgr = DeviceManager()
        mgr.sync_effects = False  # chaque appareil reçoit son propre effet
        return mgr, None
    except Exception as exc:
        return None, (f"OpenRazer est inaccessible ({exc}). "
                      "Le démon openrazer-daemon est-il lancé ?")


def cli_apply():
    mgr, err = get_manager()
    if mgr is None:
        sys.exit(err)
    state = load_state()
    for dev in mgr.devices:
        st = state.get(dev.serial)
        if st:
            apply_state(dev, st)
            print(f"Appliqué: {dev.name}")
