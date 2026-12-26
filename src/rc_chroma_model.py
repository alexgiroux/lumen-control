"""Modèle du Studio Chroma (sans Qt, donc testable) : appareils placés librement sur une zone de travail,
une couleur par LED, sélection, remplissage, annulation / rétablissement, enregistrement JSON et
conversion en images pour OpenRazer (matrice de LED) et pour le tapis HyperFlux V2 (6 lignes x 22 diodes).
"""
import re
import json
import time
from collections import deque
from pathlib import Path

import rc_chroma_effects as fx
import rc_common as rc

FILE = rc.CONFIG_DIR / "chroma_studio.json"
UNKNOWN_SERIAL = "UNKNOWN_"             # numéro de série inventé par OpenRazer (l'appareil n'a pas répondu)
MAT_ROWS, MAT_COLS = 6, 22
PAD = 14                                   # marge entre le bord de l'appareil et les LED
CELLS = {"keyboard": 26, "mouse": 30, "mat": 20, "headset": 30, "other": 30}
UNDO_MAX = 60
OFF = (0, 0, 0)
# Cases réellement utilisées par le clavier (relevé sur la capture Synapse TEST_5 : cases qui reçoivent une couleur)
KB_MASK = ["X.XXXXXXXXXXXXXXX.....",
           "XXXXXXXXXXXXXXXXXXXXX.",
           "XXXXXXXXXXXXXXXXXXXXX.",
           "XXXXXXXXXXXX.X...XXX..",
           "X.XXXXXXXXXX.X.X.XXXX.",
           "XXX...X...XXXXXXX.XX.."]
KB_CELLS = {(r, c) for r, row in enumerate(KB_MASK) for c, ch in enumerate(row) if ch == "X"}
KB_UNIT = 36


def _kb_led_map():
    """Touche (nom de rc_layout) -> case (ligne, colonne) de la matrice 6 x 22, relevée sur la capture."""
    m = {"KEY_ESC": (0, 0), "KEY_SYSRQ": (0, 14), "KEY_SCROLLLOCK": (0, 15), "KEY_PAUSE": (0, 16)}
    for i in range(12):
        m["KEY_F%d" % (i + 1)] = (0, 2 + i)
    rows = [
        (1, ["GRAVE", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "MINUS", "EQUAL", "BACKSPACE",
             "INSERT", "HOME", "PAGEUP", "NUMLOCK", "KPSLASH", "KPASTERISK", "KPMINUS"]),
        (2, ["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "LEFTBRACE", "RIGHTBRACE", "BACKSLASH",
             "DELETE", "END", "PAGEDOWN", "KP7", "KP8", "KP9", "KPPLUS"]),
    ]
    for r, names in rows:
        for c, n in enumerate(names):
            m["KEY_" + n] = (r, c)
    for c, n in enumerate(["CAPSLOCK", "A", "S", "D", "F", "G", "H", "J", "K", "L", "SEMICOLON", "APOSTROPHE"]):
        m["KEY_" + n] = (3, c)
    m["KEY_ENTER"] = (3, 13)
    for c, n in zip((17, 18, 19), ("KP4", "KP5", "KP6")):
        m["KEY_" + n] = (3, c)
    m["KEY_LEFTSHIFT"] = (4, 0)
    for c, n in enumerate(["Z", "X", "C", "V", "B", "N", "M", "COMMA", "DOT", "SLASH"]):
        m["KEY_" + n] = (4, 2 + c)
    m["KEY_RIGHTSHIFT"], m["KEY_UP"] = (4, 13), (4, 15)
    for c, n in zip((17, 18, 19, 20), ("KP1", "KP2", "KP3", "KPENTER")):
        m["KEY_" + n] = (4, c)
    for n, c in (("LEFTCTRL", 0), ("LEFTMETA", 1), ("LEFTALT", 2), ("SPACE", 6), ("RIGHTALT", 10), ("COMPOSE", 12),
                 ("RIGHTCTRL", 13), ("LEFT", 14), ("DOWN", 15), ("RIGHT", 16), ("KP0", 18), ("KPDOT", 19)):
        m["KEY_" + n] = (5, c)
    return m


def kb_shapes():
    """{(ligne, colonne): (texte, x, y, largeur, hauteur)} en unités de touche, comme la page du clavier."""
    import rc_layout as L
    m, out = _kb_led_map(), {}
    for name, label, x, y, w, h in L.KEYS:
        cell = (5, 11) if name is None and label == "fn" else m.get(name)
        if cell is not None:
            out[cell] = (label, x, y, w, h)
    return out, L.KB_W, L.KB_H


TARTARUS_UNIT = 40


def tartarus_shapes(cols):
    """Tartarus V2 comme sur Synapse : 3 rangées de 5 touches, une rangée de 4, puis la touche du pouce (20).
    Matrice OpenRazer de 4 lignes x 6 colonnes : touches 1 à 15 en colonnes 0 à 4 des lignes 0 à 2 (confirmé) ; en ligne 3,
    touches 16 à 19 en colonnes 0 à 3, molette en colonne 4 (confirmé sur le matériel), touche 20 en colonne 5 (hypothèse)."""
    first = 0
    hint = {8: "▲", 12: "◀", 13: "▼", 14: "▶"}
    sh = {}
    for n in range(1, 16):                                   # 3 rangées de 5 : colonnes 0 à 4
        r, k = (n - 1) // 5, (n - 1) % 5
        sh[(r, first + k)] = (hint.get(n, "%02d" % n), 0.5 + k * 1.05, 0.4 + r * 1.1, 0.95, 0.95)
    for k in range(4):                                       # touches 16 à 19 : colonnes 0 à 3 (relevé sur le matériel)
        sh[(3, k)] = ("%02d" % (16 + k), 1.0 + k * 1.05, 3.7, 0.95, 0.95)
    if cols >= 6:
        sh[(3, 4)] = ("⇅", 6.1, 1.0, 0.8, 1.7)                   # molette
        sh[(3, 5)] = ("20", 5.4, 4.9, 1.9, 0.85)
    else:
        sh[(3, 4)] = ("20", 5.4, 4.9, 1.9, 0.85)
    return sh, 8.1, 6.2


class StudioDevice:
    """Un appareil de la zone de travail. `controllable` = on sait envoyer une couleur par LED."""

    def __init__(self, key, name, kind, rows, cols, backend, controllable=True, note="", x=0.0, y=0.0):
        self.key, self.name, self.kind = key, name, kind
        self.rows, self.cols = max(1, rows), max(1, cols)
        self.backend = backend             # "razer" | "mat" | "none"
        self.controllable, self.note = controllable, note
        self.x, self.y = float(x), float(y)
        self.leds = {}                     # (ligne, colonne) -> (r, v, b) ; absent = éteinte
        self.handle = None                 # objet OpenRazer, si backend == "razer"
        self.channel = 0x00                # backend "via" : canal du tapis (0x00 souris, 0x80 clavier)
        self.mask = None                   # ensemble des cases (ligne, colonne) qui existent ; None = toutes
        self.pairs = None                  # {(l, c): (l, c)} : LED qui changent toujours ensemble
        self.shapes = None                 # {(l, c): (texte, x, y, l, h)} en unités : touches de tailles variées
        self.unit, self._ext = 0, (0, 0)
        self.offset = 0                    # backend "razer" : première colonne de la matrice de l'appareil OpenRazer
        self.row_index = 0                 # backend "razer" : première ligne de la matrice (Nommo : une ligne par enceinte)
        self.dims = None                   # backend "razer" : (lignes, colonnes) de toute la matrice de l'appareil
        self.label = ""                    # lettre affichée sur l'appareil (G / D pour les enceintes)

    @property
    def cell(self):
        return CELLS.get(self.kind, 30)

    def use_shapes(self, shapes, ext_w, ext_h, unit):
        self.shapes, self.unit, self._ext = shapes, unit, (ext_w, ext_h)
        self.mask = set(shapes)

    @property
    def width(self):
        return (self._ext[0] * self.unit if self.shapes else self.cols * self.cell) + 2 * PAD

    @property
    def height(self):
        return (self._ext[1] * self.unit if self.shapes else self.rows * self.cell) + 2 * PAD

    def led_rect(self, r, c):
        """(x, y, largeur, hauteur) de la LED (ou de la touche) dans la zone de travail."""
        if self.shapes:
            _t, kx, ky, kw, kh = self.shapes[(r, c)]
            u = self.unit
            return (self.x + PAD + kx * u, self.y + PAD + ky * u, kw * u, kh * u)
        s = self.cell
        return (self.x + PAD + c * s, self.y + PAD + r * s, s, s)

    def led_at(self, px, py):
        """LED sous le point (px, py) de la zone de travail, ou None. Les petites LED ont une zone de clic élargie
        (au moins 0,9 unité) ; sur un anneau d'enceinte, tout le ruban du cercle compte et on choisit par l'angle."""
        if self.shapes:
            if self.kind == "speaker":
                import math
                u = self.unit
                cx, cy, rad = self.x + PAD + 2.5 * u, self.y + PAD + 2.9 * u, 2.3 * u
                dx, dy = px - cx, py - cy
                if abs(math.hypot(dx, dy) - rad) <= 0.95 * u:
                    n = self.cols
                    seg = int((math.degrees(math.atan2(dx, -dy)) % 360) // (360.0 / n)) % n
                    for i in range(n):
                        if speaker_segment(i, n) == seg and (0, i) in self.shapes:
                            return (0, i)
                return None
            best, best_d = None, None
            for (r, c) in self.shapes:
                x, y, w, h = self.led_rect(r, c)
                m = max(0.0, (0.9 * self.unit - min(w, h)) / 2)
                if x - m <= px < x + w + m and y - m <= py < y + h + m:
                    d = (px - (x + w / 2)) ** 2 + (py - (y + h / 2)) ** 2
                    if best is None or d < best_d:
                        best, best_d = (r, c), d
            return best
        c = int((px - self.x - PAD) // self.cell)
        r = int((py - self.y - PAD) // self.cell)
        if self.valid(r, c) and px >= self.x + PAD and py >= self.y + PAD:
            return (r, c)
        return None

    def note_shown(self):
        return bool(self.note) and (not self.controllable or self.rows * self.cols == 1 or self.pairs is not None)

    def box(self, x=None, y=None):
        """Rectangle occupé (nom au-dessus, note en dessous compris) : (x0, y0, x1, y1)."""
        x = self.x if x is None else x
        y = self.y if y is None else y
        ns = self.note_shown()
        return (x - 10, y - 30, x + max(self.width, 240 if ns else 0) + 10, y + self.height + (42 if ns else 10))

    def contains(self, px, py):
        return self.x <= px <= self.x + self.width and self.y <= py <= self.y + self.height

    def valid(self, r, c):
        return 0 <= r < self.rows and 0 <= c < self.cols and (self.mask is None or (r, c) in self.mask)

    def color(self, r, c):
        return self.leds.get((r, c), OFF)


def clamp(rgb):
    return tuple(max(0, min(255, int(v))) for v in rgb)


class Studio:
    def __init__(self):
        self.devices = []
        self.selection = set()             # {(clé appareil, ligne, colonne)}
        self.undo_stack, self.redo_stack = [], []
        self.zoom = 1.0
        self.layers = [dict(fx.DEFAULT_LAYER)]     # couches d'effet (la couche Statique = les couleurs peintes LED par LED)
        self.profiles, self.profile = {}, "Profil 1"

    # ------------------------------------------------------------ effets
    def visible_layers(self):
        return [L for L in self.layers if not L.get("hidden")]

    def has_effects(self):
        return any(L["effect"] != "static" for L in self.visible_layers())

    def snapshot(self):
        """Copie figée (couleurs, couches, positions) : ce qui est envoyé aux appareils après ENREGISTRER."""
        import copy
        s = Studio()
        s.layers = copy.deepcopy(self.layers)
        for d in self.devices:
            c = copy.copy(d)
            c.leds = dict(d.leds)
            s.devices.append(c)
        return s

    def scene_bounds(self):
        if not self.devices:
            return (0.0, 0.0, 1.0, 1.0)
        return (min(d.x for d in self.devices), min(d.y for d in self.devices),
                max(d.x + d.width for d in self.devices), max(d.y + d.height for d in self.devices))

    def live(self, dev, r, c, now=None, bounds=None):
        """Couleur affichée de la LED : les couches sont empilées, la dernière qui allume la LED l'emporte."""
        if not self.has_effects():
            return dev.color(r, c) if any(L["effect"] == "static" for L in self.visible_layers()) else OFF
        if dev.shapes and (r, c) not in dev.shapes:           # case de la matrice sans LED (touche absente)
            return OFF
        now = time.monotonic() if now is None else now
        bounds = bounds or self.scene_bounds()
        x, y, w, h = dev.led_rect(r, c)
        out = OFF
        for L in self.visible_layers():
            col = dev.color(r, c) if L["effect"] == "static" else fx.shade(L, now, x + w / 2, y + h / 2, bounds)
            if col != OFF and any(col):
                out = tuple(col)
        return out

    # ------------------------------------------------------------ appareils
    def device(self, key):
        for d in self.devices:
            if d.key == key:
                return d
        return None

    def set_devices(self, new):
        """Remplace la liste (nouvelle détection) en gardant positions et couleurs des appareils déjà connus."""
        old = {d.key: d for d in self.devices}
        for d in new:
            o = old.get(d.key)
            if o is not None:
                d.x, d.y, d.leds = o.x, o.y, {k: v for k, v in o.leds.items() if k[0] < d.rows and k[1] < d.cols}
        self.devices = list(new)
        saved = (self.profiles.get(self.profile) or {}).get("devices") or {}
        for d in self.devices:                          # (re)branché en cours de route : ses couleurs enregistrées
            if d.key not in old:
                self._apply_saved_to(d, saved)
        self.selection = {s for s in self.selection if self.device(s[0]) is not None}

    def auto_place(self, width=1500, gap=60):
        """Dispose les appareils qui n'ont pas encore de place (x = y = 0), en rangées."""
        x = y = row_h = 0.0
        for d in self.devices:
            if (d.x, d.y) != (0.0, 0.0):
                continue
            if x and x + d.width > width:
                x, y, row_h = 0.0, y + row_h + gap, 0.0
            d.x, d.y = x + gap / 2, y + gap / 2 + 30
            x += d.width + gap
            row_h = max(row_h, d.height + 80)
        self.resolve_overlaps()

    def hit(self, px, py):
        """Appareil sous le point, celui du dessus d'abord."""
        for d in reversed(self.devices):
            if d.contains(px, py):
                return d
        return None

    def collides(self, dev, x, y):
        a = dev.box(x, y)
        for o in self.devices:
            if o is dev:
                continue
            b = o.box()
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                return True
        return False

    def move_to(self, dev, nx, ny):
        """Déplace l'appareil vers (nx, ny) sans jamais chevaucher un autre ; glisse le long d'un obstacle."""
        for x, y in ((nx, ny), (nx, dev.y), (dev.x, ny)):
            if not self.collides(dev, x, y):
                dev.x, dev.y = x, y
                return True
        return False

    def move(self, dev, dx, dy):
        return self.move_to(dev, dev.x + dx, dev.y + dy)

    def place_free(self, dev):
        """Si l'appareil en chevauche un autre, le pose à l'emplacement libre le plus proche."""
        if not self.collides(dev, dev.x, dev.y):
            return False
        step = 30
        cands = sorted(((dx * step) ** 2 + (dy * step) ** 2, dx * step, dy * step)
                       for dx in range(-60, 61) for dy in range(-40, 41))
        for _d, dx, dy in cands:
            if not self.collides(dev, dev.x + dx, dev.y + dy):
                dev.x, dev.y = dev.x + dx, dev.y + dy
                return True
        return False

    def resolve_overlaps(self):
        for d in self.devices:
            self.place_free(d)

    def bounds(self):
        if not self.devices:
            return (0, 0, 800, 500)
        x0 = min(d.x for d in self.devices)
        y0 = min(d.y for d in self.devices)
        x1 = max(d.x + d.width for d in self.devices)
        y1 = max(d.y + d.height for d in self.devices)
        return (x0, y0, x1, y1)

    # ------------------------------------------------------------ annulation
    def _snapshot(self):
        return {d.key: (d.x, d.y, dict(d.leds)) for d in self.devices}

    def _restore(self, snap):
        for d in self.devices:
            if d.key in snap:
                d.x, d.y, d.leds = snap[d.key][0], snap[d.key][1], dict(snap[d.key][2])

    def checkpoint(self):
        """À appeler AVANT une modification : permet de l'annuler."""
        self.undo_stack.append(self._snapshot())
        del self.undo_stack[:-UNDO_MAX]
        self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append(self._snapshot())
        self._restore(self.undo_stack.pop())
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append(self._snapshot())
        self._restore(self.redo_stack.pop())
        return True

    # ------------------------------------------------------------ couleurs
    def paint(self, dev, r, c, rgb):
        """Colore une LED (rgb None ou noir = éteinte). Renvoie True si quelque chose a changé."""
        if not dev.controllable or not dev.valid(r, c):
            return False
        rgb = OFF if rgb is None else clamp(rgb)
        changed = False
        for cell in [(r, c)] + ([dev.pairs[(r, c)]] if dev.pairs and (r, c) in dev.pairs else []):
            if dev.color(*cell) == rgb:
                continue
            if rgb == OFF:
                dev.leds.pop(cell, None)
            else:
                dev.leds[cell] = rgb
            changed = True
        return changed

    def fill_region(self, dev, r, c, rgb):
        """Pot de peinture : remplace la zone contiguë de LED de même couleur que la LED cliquée."""
        if not dev.controllable or not dev.valid(r, c):
            return 0
        target, n = dev.color(r, c), 0
        new = OFF if rgb is None else clamp(rgb)
        if target == new:
            return 0
        seen, todo = {(r, c)}, deque([(r, c)])
        while todo:
            y, x = todo.popleft()
            n += self.paint(dev, y, x, new)
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if (ny, nx) not in seen and dev.valid(ny, nx) and dev.color(ny, nx) == target:
                    seen.add((ny, nx))
                    todo.append((ny, nx))
        return n

    def fill_device(self, dev, rgb):
        if not dev.controllable:
            return 0
        n = 0
        for r in range(dev.rows):
            for c in range(dev.cols):
                n += self.paint(dev, r, c, rgb) if dev.valid(r, c) else 0
        return n

    def fill_all(self, rgb):
        return sum(self.fill_device(d, rgb) for d in self.devices)

    # ------------------------------------------------------------ sélection
    def select_rect(self, x0, y0, x1, y1, add=False):
        """Sélectionne les LED dont le centre est dans le rectangle (coordonnées de la zone de travail)."""
        xa, xb, ya, yb = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        sel = set(self.selection) if add else set()
        for d in self.devices:
            if not d.controllable:
                continue
            for r in range(d.rows):
                for c in range(d.cols):
                    if not d.valid(r, c):
                        continue
                    lx, ly, w, h = d.led_rect(r, c)
                    if xa <= lx + w / 2 <= xb and ya <= ly + h / 2 <= yb:
                        sel.update(self.led_keys(d, r, c))
        self.selection = sel
        return len(sel)

    def led_keys(self, dev, r, c):
        """Clés de sélection de la LED (r, c) et de sa partenaire s'il y en a une."""
        keys = [(dev.key, r, c)]
        if dev.pairs and (r, c) in dev.pairs:
            keys.append((dev.key, *dev.pairs[(r, c)]))
        return keys

    def paint_selection(self, rgb):
        n = 0
        for key, r, c in self.selection:
            d = self.device(key)
            if d is not None:
                n += self.paint(d, r, c, rgb)
        return n

    # ------------------------------------------------------------ sorties
    def razer_frame(self, dev):
        """Lignes de couleurs (rows x cols) pour la matrice de LED d'OpenRazer."""
        now, b = time.monotonic(), self.scene_bounds()
        return [[self.live(dev, r, c, now, b) for c in range(dev.cols)] for r in range(dev.rows)]

    def mat_frame(self, dev, brightness=1.0):
        """6 lignes de 22 couleurs pour le tapis (format de rc_hyperflux_lumiere)."""
        k = max(0.0, min(1.0, brightness))
        return [[tuple(int(v * k) for v in dev.color(r, c)) for c in range(MAT_COLS)] for r in range(MAT_ROWS)]

    # ------------------------------------------------------------ fichier
    def to_json(self):
        out = {d.key: {"name": d.name, "x": d.x, "y": d.y,
                       "leds": [[r, c, *rgb] for (r, c), rgb in sorted(d.leds.items())]} for d in self.devices}
        # appareils absents en ce moment (débranchés, éteints) : on garde ce qui était enregistré pour eux
        names = {d.name for d in self.devices}
        for key, s in ((self.profiles.get(self.profile) or {}).get("devices") or {}).items():
            if key not in out and isinstance(s, dict) and s.get("name") not in names \
                    and not (UNKNOWN_SERIAL in key and not s.get("leds")):
                out[key] = s
        return {"version": 1, "layers": [dict(L) for L in self.layers], "devices": out}

    def _saved_for(self, dev, saved):
        """Réglages enregistrés d'un appareil : par sa clé, sinon par son nom. OpenRazer invente un numéro de série
        quand l'appareil n'a pas répondu au démarrage : la clé change alors d'une fois à l'autre."""
        own = saved.get(dev.key)
        if isinstance(own, dict) and UNKNOWN_SERIAL not in dev.key:
            return own
        present = {d.key for d in self.devices}
        for key, s in saved.items():
            if key not in present and isinstance(s, dict) and s.get("name") == dev.name:
                return s
        return own if isinstance(own, dict) else None

    def _apply_saved_to(self, dev, saved):
        s = self._saved_for(dev, saved)
        if s is None:
            return
        try:
            dev.x, dev.y = float(s.get("x", 0)), float(s.get("y", 0))
            dev.leds = {(int(r), int(c)): clamp((a, b, g)) for r, c, a, b, g in s.get("leds", [])
                        if dev.valid(int(r), int(c))}
        except (TypeError, ValueError):
            dev.leds = {}

    def apply_json(self, data):
        """Applique positions, couleurs et couches enregistrées aux appareils actuellement présents."""
        saved = (data or {}).get("devices", {})
        self.layers = fx.clean_layers((data or {}).get("layers"))
        for d in self.devices:
            self._apply_saved_to(d, saved)

    # ------------------------------------------------------------ profils
    def profile_names(self):
        return sorted(set(self.profiles) | {self.profile}, key=lambda n: (len(n), n))

    def switch_profile(self, name):
        self.profiles[self.profile] = self.to_json()
        if name == self.profile or name not in self.profiles:
            return False
        self.profile = name
        for d in self.devices:
            d.leds = {}
        self.apply_json(self.profiles[name])
        self.selection, self.undo_stack, self.redo_stack = set(), [], []
        return True

    def new_profile(self, name=None, copy=False):
        self.profiles[self.profile] = self.to_json()
        n = 1
        while name is None or name in self.profiles:
            n += 1
            name = "Profil %d" % (len(self.profiles) + n - 1)
        self.profiles[name] = json.loads(json.dumps(self.profiles[self.profile])) if copy else \
            {"devices": {d.key: {"x": d.x, "y": d.y, "leds": []} for d in self.devices}, "layers": [dict(fx.DEFAULT_LAYER)]}
        self.switch_profile(name)
        return name

    def rename_profile(self, name):
        name = (name or "").strip()
        if not name or (name in self.profiles and name != self.profile):
            return False
        self.profiles[name] = self.to_json()
        if name != self.profile:
            self.profiles.pop(self.profile, None)
        self.profile = name
        return True

    def delete_profile(self):
        others = [n for n in self.profile_names() if n != self.profile]
        if not others:
            return False
        self.profiles.pop(self.profile, None)
        return self._pick(others[0])

    def _pick(self, name):
        self.profile = name
        for d in self.devices:
            d.leds = {}
        self.apply_json(self.profiles[name])
        self.selection, self.undo_stack, self.redo_stack = set(), [], []
        return True

    def save(self, path=None):
        path = Path(path or FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.profiles[self.profile] = self.to_json()
        path.write_text(json.dumps({"version": 2, "current": self.profile, "profiles": self.profiles}))
        return path

    def load(self, path=None):
        try:
            data = json.loads(Path(path or FILE).read_text())
        except (OSError, ValueError):
            return False
        if isinstance(data.get("profiles"), dict) and data["profiles"]:
            self.profiles = {str(k): v for k, v in data["profiles"].items() if isinstance(v, dict)}
            cur = data.get("current")
            self.profile = cur if cur in self.profiles else self.profile_names()[0]
            self.apply_json(self.profiles[self.profile])
        else:                                           # ancien fichier : un seul profil
            self.profile = "Profil 1"
            self.apply_json(data)
        return True


def razer_dims(handle):
    """(lignes, colonnes) de la matrice de LED d'un appareil OpenRazer, ou None s'il n'en a pas."""
    try:
        if not handle.has("lighting_led_matrix"):
            return None
        adv = handle.fx.advanced
        return int(adv.rows), int(adv.cols)
    except Exception:                                   # noqa: BLE001
        return None


def kind_of(handle):
    t = (getattr(handle, "type", "") or "").lower()
    name = (getattr(handle, "name", "") or "").lower()
    if "nommo" in name:
        return "speaker"
    if "base station" in name:
        return "stand"
    if "keyboard" in t or "keypad" in t or "clavier" in name or "keyboard" in name or "deathstalker" in name:
        return "keyboard"
    if "mouse" in t or "mat" in t:
        return "mouse" if "mat" not in t else "mat"
    return "other"


MOUSE_UNIT = 40


def mouse_shapes():
    """Souris à 13 LED (flux de la capture) dessinée comme dans Synapse : molette, logo et bande lumineuse autour.
    Ordre (confirmé sur la souris : logo et molette inversés par rapport à la première hypothèse) : 0 logo, 1 molette, 2-4 côté gauche (de haut en bas),
    5-9 bas (de gauche à droite), 10-12 côté droit (de bas en haut). À corriger si une LED ne s'allume pas là."""
    sh = {(0, 0): ("", 1.35, 3.5, 0.9, 0.85), (0, 1): ("", 1.5, 0.9, 0.6, 1.1)}
    pts = [(0.1, 1.5), (0.1, 2.4), (0.1, 3.3),                                  # 2-4 : côté gauche
           (0.45, 4.4), (0.95, 4.95), (1.55, 5.2), (2.15, 4.95), (2.65, 4.4),   # 5-9 : bas
           (3.0, 3.3), (3.0, 2.4), (3.0, 1.5)]                                  # 10-12 : côté droit
    for i, (x, y) in enumerate(pts):
        sh[(0, 2 + i)] = ("", x, y, 0.5, 0.5)
    return sh, 3.6, 5.8


SPEAKER_UNIT = 36
STAND_UNIT = 32


def speaker_segment(i, n):
    """Position (0 = premier segment après le haut, sens horaire) de la LED i autour d'un anneau de Nommo.
    Relevé sur capture + vidéo de Synapse : la LED 0 est en bas à droite (142,5 degrés depuis le haut), puis elles
    avancent dans le sens horaire ; c'est le même ordre sur les deux enceintes."""
    return (i + (9 if n == 24 else 0)) % n


def speaker_shapes(n):
    """Enceinte Nommo : couronne de n LED, ordre de Synapse (voir speaker_segment)."""
    import math
    cx, cy, rad = 2.5, 2.9, 2.3
    size = min(0.9, 2 * math.pi * rad / max(1, n) * 0.95)
    sh = {}
    for i in range(n):
        a = -math.pi / 2 + (speaker_segment(i, n) + 0.5) * 2 * math.pi / n
        sh[(0, i)] = ("", cx + rad * math.cos(a) - size / 2, cy + rad * math.sin(a) - size / 2, size, size)
    return sh, 5.0, 5.7


def stand_shapes(n):
    """Base Station Chroma : LED en U (côté gauche de haut en bas, bas de gauche à droite, côté droit de bas en haut)."""
    side = max(1, n // 3)
    bottom = max(1, n - 2 * side)
    sx, sy, cs = 1.15, 0.95, 0.6
    sh, i = {}, 0
    for k in range(side):
        sh[(0, i)] = ("", 0.0, k * sy, cs, cs)
        i += 1
    for k in range(bottom):
        sh[(0, i)] = ("", k * sx, side * sy, cs, cs)
        i += 1
    xr = (bottom - 1) * sx
    for k in range(side):
        sh[(0, i)] = ("", xr, (side - 1 - k) * sy, cs, cs)
        i += 1
    return sh, xr + cs, side * sy + cs


HEADSET_UNIT = 36
HEADSET_ZONES = 9                       # zones du boîtier (flux de la capture) ; ne pilotent pas les écouteurs


def headset_shapes():
    """Casque comme dans Synapse : 9 LED par écouteur, par paires (la LED n de l'écouteur gauche et la LED n de
    l'écouteur droit, symétrique, reçoivent la même couleur). Ordre relevé sur la vidéo de Synapse, écouteur gauche,
    dans le sens horaire en partant du haut : 0 haut, 1 haut-droite, 2 droite-haut, 3 droite-bas, 4 bas-droite,
    5 bas-gauche, 6 gauche-bas, 7 gauche, 8 haut-gauche. Cases (0, 0..8) = gauche, (0, 9..17) = droite."""
    import math
    sh = {}
    for side, cx in enumerate((1.55, 5.15)):
        for n in range(HEADSET_ZONES):
            a = -math.pi / 2 + n * 2 * math.pi / HEADSET_ZONES
            dx = math.cos(a) * 1.05 * (1 if side == 0 else -1)           # écouteur droit : image miroir
            sh[(0, side * HEADSET_ZONES + n)] = ("", cx + dx - 0.21, 3.2 + math.sin(a) * 1.1 - 0.21, 0.42, 0.42)
    return sh, 6.7, 5.0


def headset_pairs():
    n = HEADSET_ZONES
    return {**{(0, i): (0, i + n) for i in range(n)}, **{(0, i + n): (0, i) for i in range(n)}}


def kraken_report(colors):
    """Rapport de 64 octets pour le boîtier Kraken : 9 couleurs (r, v, b), octet de contrôle = OU exclusif des 62 premiers."""
    cols = list(colors)[:HEADSET_ZONES] + [(0, 0, 0)] * (HEADSET_ZONES - len(colors))
    r = bytearray(64)
    r[0:15] = bytes.fromhex("020060000000210f03800000000008")
    pos = 15
    for c in cols:
        r[pos:pos + 3] = bytes(clamp(c))
        pos += 3
    x = 0
    for b in r[:62]:
        x ^= b
    r[62] = x
    return bytes(r)


def _norm_name(n):
    """« Razer Basilisk V3 Pro (Wireless) » et « Razer Basilisk V3 Pro » = le même appareil."""
    n = re.sub(r"\s*\((wireless|wired|sans fil|filaire)\)\s*", " ", str(n or ""), flags=re.I)
    return " ".join(n.casefold().split())


def detect(razer_handles=(), mat=False, via=(), kraken=False):
    """Liste de StudioDevice pour TOUS les produits Razer présents.

    razer_handles : appareils OpenRazer ; mat : tapis HyperFlux branché ; via : [(clé, nom, type)] souris/clavier
    appairés au tapis ; kraken : casque Kraken V4 Pro. Ceux dont on ne sait pas piloter les LED sont posés
    sur la zone mais verrouillés (controllable = False)."""
    out, names = [], set()
    for h in razer_handles:
        names.add(_norm_name(getattr(h, "name", "")))
        dims = razer_dims(h)
        kind = kind_of(h)
        key = "razer:" + str(getattr(h, "serial", h.name))
        total = dims[0] * dims[1] if dims else 0
        if dims and kind == "speaker" and dims[0] >= 2:                       # une ligne de 24 LED par enceinte
            for label, nm, row in (("G", "gauche", 1), ("D", "droite", 0)):       # relevé : ligne 1 = anneau L de Synapse
                d = StudioDevice(key + ":" + label, "%s — %s" % (h.name, nm), "speaker", 1, dims[1], "razer")
                d.handle, d.row_index, d.label, d.dims = h, row, label, dims
                d.use_shapes(*speaker_shapes(dims[1]), SPEAKER_UNIT)
                out.append(d)
            continue
        if dims and kind == "speaker":                                         # une seule ligne : même couleur sur les deux
            d = StudioDevice(key, h.name, "speaker", 1, dims[1], "razer",
                             note="les deux enceintes reçoivent les mêmes LED")
            d.handle, d.dims = h, dims
            d.use_shapes(*speaker_shapes(dims[1]), SPEAKER_UNIT)
            out.append(d)
            continue
        if dims and kind == "stand" and total >= 3:
            d = StudioDevice(key, h.name, "stand", 1, total, "razer")
            d.handle, d.dims = h, dims
            d.use_shapes(*stand_shapes(total), STAND_UNIT)
            out.append(d)
            continue
        if dims:
            d = StudioDevice(key, h.name, kind, dims[0], dims[1], "razer")
        else:
            d = StudioDevice(key, h.name, kind, 1, 1, "razer",
                             note="une seule couleur pour tout l'appareil")
        d.handle = h
        d.dims = dims
        if kind == "mouse" and (d.rows, d.cols) == (1, 13):      # Basilisk V3 Pro : même dessin que par le tapis
            d.use_shapes(*mouse_shapes(), MOUSE_UNIT)
        elif kind == "keyboard" and (d.rows, d.cols) == (6, 22):
            d.use_shapes(*kb_shapes(), KB_UNIT)
        elif dims and dims[0] >= 4 and "tartarus" in str(getattr(h, "name", "") or "").lower():
            d.use_shapes(*tartarus_shapes(dims[1]), TARTARUS_UNIT)
        out.append(d)
    # le tapis HyperFlux V2 n'a pas de LED : on ne l'affiche pas dans le Studio
    for key, name, kind in via:
        if _norm_name(name) in names:
            continue
        if kind == "mouse":                  # 13 LED (flux « 0F 03 » relevé sur capture, canal souris)
            d = StudioDevice(key, name, "mouse", 1, 13, "via", note="via le tapis")
            d.channel = 0x00
            d.use_shapes(*mouse_shapes(), MOUSE_UNIT)
        else:                                # clavier : matrice 6 x 22 (canal clavier)
            d = StudioDevice(key, name, "keyboard", 6, 22, "via", note="via le tapis")
            d.channel = 0x80
            d.use_shapes(*kb_shapes(), KB_UNIT)
        out.append(d)
    if kraken:                               # 9 zones envoyées au boîtier = 9 paires de LED (gauche + droite)
        d = StudioDevice("kraken", "Razer Kraken V4 Pro", "headset", 1, 2 * HEADSET_ZONES, "kraken",
                         note="LED par paires : la même LED des deux écouteurs change ensemble")
        d.use_shapes(*headset_shapes(), HEADSET_UNIT)
        d.pairs = headset_pairs()
        out.append(d)
    return out
