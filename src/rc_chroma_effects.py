"""Effets du Studio Chroma calculés pour chaque LED à partir de sa position sur la zone de travail et du temps
(donc un même effet s'étend sur tous les appareils, comme dans Synapse). Sans Qt."""
import colorsys
import math

# clé, nom affiché, symbole, disponible
EFFECTS = [
    ("environment", "Influence De\nl'environnement", "◇", False),
    ("audio", "Compteur\nAudio", "∿", True),
    ("breathing", "Respiration", "◠", True),
    ("generate", "Chroma\nGenerate", "▣", False),
    ("fire", "Feu", "♨", True),
    ("reactive", "Réactif", "◎", False),
    ("ripple", "Ondulation", "≋", True),
    ("spectrum", "Cycle De\nSpectre", "◉", True),
    ("starlight", "Starlight", "✦", True),
    ("static", "Statique", "◇", True),
    ("tide", "Marée", "∽", True),
    ("wave", "Vague", "≈", True),
    ("circular", "Circulaire", "◌", True),
]
NAMES = {k: n.replace("\n", " ") for k, n, _g, _a in EFFECTS}
DEFAULT_LAYER = {"effect": "static"}
AUDIO = {"level": 0.0, "amp": 1.0, "decay": 1.0, "auto": False}          # rempli par le moniteur audio (rc_chroma)
IMPLEMENTED = ("static", "breathing", "fire", "ripple", "spectrum", "starlight", "tide", "wave", "circular", "audio")

# Réglages de chaque effet (comme les panneaux de Synapse) :
#   colors  : [(clé, étiquette)]        random : case « Aléatoire »      rainbow : barre arc-en-ciel (non modifiable)
#   sliders : [(clé, nom, min, max, défaut, diviseur, texte bas, texte haut)]   direction : 2 boutons   play : « Lecture »
SPEC = {
    "breathing": dict(colors=[("c1", ""), ("c2", "")], random=True, play=True,
                      sliders=[("duration", "Durée", 1, 10, 5, 1, "Lent", "Rapide")]),
    "fire": dict(colors=[("hot", "Chaud"), ("cold", "Froid")]),
    "ripple": dict(rainbow=True, play=True,
                   sliders=[("speed", "Vitesse", 1, 50, 10, 1, "1", "50"), ("width", "Largeur (%)", 100, 400, 300, 1, "100", "400")]),
    "spectrum": dict(rainbow=True, sliders=[("duration", "Durée", 1, 10, 5, 1, "Lent", "Rapide")]),
    "starlight": dict(colors=[("c1", "")], random=True,
                      sliders=[("density", "Densité", 1, 10, 1, 1, "1", "10"), ("duration", "Durée", 1, 10, 5, 1, "Lent", "Rapide")]),
    "tide": dict(colors=[("c1", ""), ("c2", "")], random=True, direction=True, play=True,
                 sliders=[("speed", "Vitesse", 0, 50, 10, 1, "0", "50")]),
    "wave": dict(rainbow=True, direction=True, sliders=[("duration", "Durée", 1, 10, 5, 1, "Lent", "Rapide")]),
    "circular": dict(rainbow=True, direction=True, sliders=[("duration", "Durée", 1, 10, 5, 1, "Lent", "Rapide")]),
    "audio": dict(gradient=True, auto=True,
                  sliders=[("amp", "Amplification", 25, 400, 100, 100, "0.25", "4"), ("decay", "Affaiblissement", 10, 200, 100, 100, "0.1", "2")]),
}
COLOR_DEFAULTS = {"c1": [255, 0, 80], "c2": [40, 20, 220], "hot": [255, 50, 0], "cold": [200, 130, 30]}


def new_layer(effect):
    L = {"effect": effect}
    sp = SPEC.get(effect, {})
    for k, _l in sp.get("colors", []):
        L[k] = list(COLOR_DEFAULTS[k])
    for k, _n, _lo, _hi, d, _dv, _a, _b in sp.get("sliders", []):
        L[k] = d
    if sp.get("random"):
        L["random"] = effect == "starlight"
    if sp.get("direction"):
        L["dir"] = 1 if effect == "tide" else 0
    if sp.get("auto"):
        L["auto"] = False
    return L


def clean_layers(data):
    """Couches lues dans un fichier : liste de dictionnaires valides, sinon une couche Statique."""
    out = []
    for L in data if isinstance(data, list) else []:
        e = L.get("effect") if isinstance(L, dict) else None
        if e not in IMPLEMENTED:
            continue
        n = new_layer(e)
        try:
            for k, v in n.items():
                if k == "effect" or k not in L:
                    continue
                if isinstance(v, list):
                    n[k] = [max(0, min(255, int(c))) for c in L[k][:3]]
                elif isinstance(v, bool):
                    n[k] = bool(L[k])
                else:
                    n[k] = int(L[k])
            for k, _n, lo, hi, _d, _dv, _a, _b in SPEC.get(e, {}).get("sliders", []):
                n[k] = max(lo, min(hi, n[k]))
        except (TypeError, ValueError):
            n = new_layer(e)
        if isinstance(L.get("name"), str) and L["name"].strip():
            n["name"] = L["name"].strip()[:40]
        if L.get("hidden"):
            n["hidden"] = True
        out.append(n)
    return out or [dict(DEFAULT_LAYER)]


def _hsv(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (int(r * 255), int(g * 255), int(b * 255))


def _rand(ix, iy):
    n = (ix * 73856093) ^ (iy * 19349663)
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _mix(a, b, k):
    k = max(0.0, min(1.0, k))
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def audio_color(v):
    """Dégradé du compteur audio : bleu (bas) -> blanc -> rouge (élevé)."""
    v = max(0.0, min(1.0, v))
    return _mix((0, 0, 255), (255, 255, 255), v * 2) if v < 0.5 else _mix((255, 255, 255), (255, 0, 0), (v - 0.5) * 2)


def shade(layer, t, x, y, bounds):
    """Couleur (r, v, b) de l'effet en (x, y) à l'instant t ; bounds = (x0, y0, x1, y1) de toute la zone."""
    e = layer.get("effect")
    x0, y0, x1, y1 = bounds
    w, h = max(1.0, x1 - x0), max(1.0, y1 - y0)
    nx, ny = (x - x0) / w, (y - y0) / h
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rate = int(layer.get("duration", 5)) / 5.0
    sign = -1 if layer.get("dir", 0) else 1
    if e == "spectrum":
        return _hsv(t * 0.08 * rate, 1, 1)
    if e == "wave":
        return _hsv(t * 0.15 * rate * sign - nx * 0.8, 1, 1)
    if e == "circular":
        return _hsv(math.atan2(y - cy, x - cx) / (2 * math.pi) + t * 0.2 * rate * sign, 1, 1)
    if e == "ripple":
        s = int(layer.get("speed", 10)) / 10.0
        freq = 12 * 300.0 / max(100, int(layer.get("width", 300)))
        d = math.hypot(x - cx, y - cy) / (math.hypot(w, h) / 2)
        return _hsv(d * 0.5 + t * 0.05 * s, 1, 0.5 + 0.5 * math.sin(d * freq - t * 3 * s))
    if e == "breathing":
        period = max(0.5, (11 - int(layer.get("duration", 5))) * 0.8)
        k = 0.5 + 0.5 * math.sin(t / period * 2 * math.pi - math.pi / 2)
        if layer.get("random"):
            cyc = int(t / period)
            a, b = _hsv(_rand(cyc, 1), 1, 1), _hsv(_rand(cyc + 1, 1), 1, 1)
        else:
            a, b = layer.get("c1", COLOR_DEFAULTS["c1"]), layer.get("c2", COLOR_DEFAULTS["c2"])
        return _mix(a, b, k)
    if e == "starlight":
        cell = (int(x // 8), int(y // 8))
        hh = _rand(*cell)
        if hh > 0.08 + 0.05 * int(layer.get("density", 1)):
            return (0, 0, 0)
        k = max(0.0, math.sin(t * 1.2 * rate + hh * 40)) ** 6
        col = _hsv(_rand(cell[0], cell[1] + 7), 1, 1) if layer.get("random") else layer.get("c1", COLOR_DEFAULTS["c1"])
        return tuple(int(c * k) for c in col)
    if e == "fire":
        v = 1.15 - ny * 1.1 + (_rand(int(x // 8), int(t * 8)) - 0.5) * 0.5
        v = max(0.0, min(1.0, v))
        col = _mix(layer.get("cold", COLOR_DEFAULTS["cold"]), layer.get("hot", COLOR_DEFAULTS["hot"]), v)
        return tuple(int(c * min(1.0, v * 1.4)) for c in col)
    if e == "tide":
        s = int(layer.get("speed", 10)) / 10.0
        d = math.hypot(x - cx, y - cy) / (math.hypot(w, h) / 2)
        k = 0.5 + 0.5 * math.sin(d * 6 + (1 if layer.get("dir", 1) else -1) * t * 1.5 * s)
        if layer.get("random"):
            return _mix(_hsv(t * 0.03 + 0.1, 1, 1), _hsv(t * 0.03 + 0.6, 1, 1), k)
        return _mix(layer.get("c1", COLOR_DEFAULTS["c1"]), layer.get("c2", COLOR_DEFAULTS["c2"]), k)
    if e == "audio":
        return audio_color(AUDIO["level"])
    return (0, 0, 0)
