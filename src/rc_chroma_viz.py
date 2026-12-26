"""Chroma Visualizer : l'éclairage de tous les appareils suit le son de l'ordinateur (comme dans Synapse).

Partie sans Qt : réglages, état lissé du son, couleur d'une LED (effet + arrière-plan) et « scène » branchée sur
le lecteur du Studio (StudioPlayer) pour envoyer les images aux appareils."""
import json
import math
import time

import rc_chroma_effects as fx
import rc_common as rc

EFFECTS = [("spectrum", "Cycle de spectre"), ("static", "Statique"), ("wave", "Vague"), ("circular", "Circulaire"),
           ("custom", "Personnalisé")]
BACKGROUNDS = [("off", "Désactivé")] + EFFECTS
# « Motifs » de l'effet Personnalisé : dégradés [(position 0..1, (r, v, b))]
PATTERNS = [
    [(0.0, (255, 0, 0)), (0.2, (255, 255, 0)), (0.4, (0, 255, 0)), (0.6, (0, 255, 255)), (0.8, (0, 0, 255)), (1.0, (255, 0, 255))],
    [(0.0, (255, 255, 0)), (0.5, (0, 255, 0)), (1.0, (255, 255, 0))],
    [(0.0, (0, 255, 0)), (1.0, (0, 60, 0))],
    [(0.0, (255, 0, 0)), (1.0, (255, 255, 0))],
    [(0.0, (0, 255, 0)), (1.0, (0, 255, 0))],
    [(0.0, (255, 0, 0)), (0.25, (255, 255, 0)), (0.5, (0, 255, 255)), (0.75, (0, 0, 255)), (1.0, (255, 0, 0))],
]
DEFAULTS = {"effect": "spectrum", "color": [68, 214, 44], "pattern": 0, "bright": 100, "bg": "off", "bg_reactive": False,
            "bg_bright": 30, "bg_color": [0, 0, 255], "decay": 5, "scale": 5, "device": "", "preview": True}
FILE = rc.CONFIG_DIR / "visualizer.json"


def load(path=None):
    p = dict(DEFAULTS)
    try:
        data = json.loads((path or FILE).read_text())
        for k, v in data.items():
            if k in p and type(v) is type(p[k]):
                p[k] = v
    except (OSError, ValueError):
        pass
    return p


def save(p, path=None):
    try:
        (path or FILE).parent.mkdir(parents=True, exist_ok=True)
        (path or FILE).write_text(json.dumps(p, indent=1))
    except OSError:
        pass


class VizState:
    """Barres de fréquences et niveau lissés : montée immédiate, retombée réglée par « Affaiblissement »."""

    def __init__(self, params):
        self.p, self.level, self.spec, self._t = params, 0.0, [0.0] * 32, None

    def update(self, now=None):
        now = time.monotonic() if now is None else now
        dt = 0.1 if self._t is None else max(0.0, min(0.5, now - self._t))
        self._t = now
        gain = self.p["scale"] / 5.0
        fall = 0.4 * self.p["decay"] * dt
        raw = min(1.0, fx.AUDIO.get("raw", 0.0) * gain)
        self.level = raw if raw > self.level else max(raw, self.level - fall)
        src = fx.AUDIO.get("spec") or []
        if len(src) != len(self.spec):
            self.spec = [0.0] * len(src or [0] * 32)
        for i in range(len(self.spec)):
            v = min(1.0, (src[i] if i < len(src) else 0.0) * gain)
            self.spec[i] = v if v > self.spec[i] else max(v, self.spec[i] - fall)

    def height(self, nx):
        """Hauteur (0..1) de la barre à la position horizontale nx, interpolée entre les barres."""
        n = len(self.spec)
        if n < 2:
            return 0.0
        f = max(0.0, min(1.0, nx)) * (n - 1)
        i = min(n - 2, int(f))
        return self.spec[i] * (1 - (f - i)) + self.spec[i + 1] * (f - i)


def gradient(stops, x):
    x = max(0.0, min(1.0, x))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if x <= p1:
            return fx._mix(c0, c1, (x - p0) / max(1e-9, p1 - p0))
    return stops[-1][1]


def paint(p, kind, color, t, nx, ny):
    if kind == "static":
        return tuple(color)
    if kind == "wave":
        return fx._hsv(t * 0.15 - nx * 0.8, 1, 1)
    if kind == "circular":
        return fx._hsv(math.atan2(ny - 0.5, nx - 0.5) / (2 * math.pi) + t * 0.2, 1, 1)
    if kind == "custom":
        return gradient(PATTERNS[p["pattern"] % len(PATTERNS)], nx)
    return fx._hsv(t * 0.08, 1, 1)                                   # cycle de spectre


def shade(p, st, t, nx, ny):
    """Couleur (r, v, b) d'une LED à la position (nx, ny) de la scène (0..1) : barre de fréquence + arrière-plan."""
    nx, ny = max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny))
    fg = (0, 0, 0)
    h = st.height(nx)
    if h > 0.02 and (1 - ny) <= h:
        k = p["bright"] / 100.0
        fg = tuple(int(c * k) for c in paint(p, p["effect"], p["color"], t, nx, ny))
    bg = (0, 0, 0)
    if p["bg"] != "off":
        kb = p["bg_bright"] / 100.0 * (st.level if p["bg_reactive"] else 1.0)
        bg = tuple(int(c * kb) for c in paint(p, p["bg"], p["bg_color"], t, nx, ny))
    return tuple(max(a, b) for a, b in zip(fg, bg))


class VizScene:
    """Même interface que Studio pour StudioPlayer : une image par appareil, calculée d'après le son."""

    def __init__(self, studio, params, state):
        self.s, self.p, self.st = studio, params, state

    @property
    def devices(self):
        return self.s.devices

    def razer_frame(self, dev):
        now = time.monotonic()
        self.st.update(now)
        x0, y0, x1, y1 = self.s.scene_bounds()
        w, h = max(1.0, x1 - x0), max(1.0, y1 - y0)
        out = []
        for r in range(dev.rows):
            row = []
            for c in range(dev.cols):
                if dev.shapes and (r, c) not in dev.shapes:
                    row.append((0, 0, 0))
                    continue
                x, y, lw, lh = dev.led_rect(r, c)
                row.append(shade(self.p, self.st, now, (x + lw / 2 - x0) / w, (y + lh / 2 - y0) / h))
            out.append(row)
        return out

    def mat_frame(self, dev, brightness=1.0):
        return [[(0, 0, 0)] * 22 for _ in range(6)]


def sinks():
    """[(nom du flux de capture, libellé)] : sorties audio de l'ordinateur (PulseAudio / PipeWire)."""
    import shutil
    import subprocess
    out = [("", "Périphérique de lecture par défaut")]
    if shutil.which("pactl"):
        try:
            txt = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True, timeout=2).stdout
            for line in txt.splitlines():
                parts = line.split("\t")
                if len(parts) > 1:
                    out.append((parts[1] + ".monitor", parts[1].replace("alsa_output.", "").replace("_", " ")))
        except (OSError, subprocess.SubprocessError):
            pass
    return out
