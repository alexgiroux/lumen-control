#!/usr/bin/env python3
"""Démon de remappage / macros / profils par application pour Lumen Control.

Intercepte (grab) les claviers et souris Razer via evdev, applique le profil
correspondant à la fenêtre active et réémet les touches via uinput.

    python3 lumen_remap.py            # lance le démon
    python3 lumen_remap.py --list     # liste les périphériques interceptables
    python3 lumen_remap.py --window   # affiche la fenêtre active détectée

Sécurité : maintenir Ctrl gauche + Ctrl droit + Échap arrête le démon
(les périphériques sont alors rendus au système).
"""
import asyncio
import glob
import json
import os
import signal
import struct
import subprocess
import sys
import time

from evdev import InputDevice, UInput, ecodes, list_devices

import rc_common as rc

DEBUG = "--debug" in sys.argv
EVENT = struct.Struct("llHHi")      # struct input_event (horodatage mis par le noyau)
PANIC = {ecodes.KEY_LEFTCTRL, ecodes.KEY_RIGHTCTRL, ecodes.KEY_ESC}


class Engine:
    """Logique pure (sans accès matériel) : résolution des profils, touches, macros."""

    def __init__(self, emit):
        self.emit = emit                  # emit(code, valeur) -> touche virtuelle
        self.cfg = rc.default_config()
        self.window = ("", "")
        # source : "kb" (clavier, souris) ou "pad" (pavé) ; tables séparées car les touches se ressemblent
        self.bindings = {"kb": {}, "pad": {}}
        self.hs_bindings = {"kb": {}, "pad": {}}   # couche Hypershift
        self.hs_code = {"kb": None, "pad": None}   # touche qui active la couche (None = inactive)
        self.hs_active = {"kb": False, "pad": False}
        self.ptr_needed = False           # une assignation utilise-t-elle un bouton de souris ?
        self.active = []
        self.held = {}                  # touche source -> (type, donnée) tant qu'elle est enfoncée
        self.toggles = {}                 # touche source -> tâche de macro « basculer »
        self.once = {}                    # nom de macro -> tâche en cours (mode « une fois »)

    # -- profils
    def set_config(self, cfg):
        self.cfg = cfg
        self.resolve()

    def set_window(self, window):
        self.window = window
        self.resolve()

    def resolve(self):
        cls, title = self.window
        profs = self.cfg.get("profiles", {})
        order = [n for n, p in profs.items() if p.get("match") is None] + \
                [n for n, p in profs.items() if p.get("match") is not None]
        bindings, hs, active = {"kb": {}, "pad": {}}, {"kb": {}, "pad": {}}, []
        if self.cfg.get("gaming_mode"):        # mode jeu : touche Windows désactivée (un profil peut la redéfinir)
            off = []
            if self.cfg.get("gaming_win", True):
                off += ["KEY_LEFTMETA", "KEY_RIGHTMETA"]
            if self.cfg.get("gaming_menu", True):
                off += ["KEY_COMPOSE", "KEY_MENU"]
            for k in off:
                bindings["kb"][k] = {"type": "disabled"}
        for n in order:
            p = profs[n]
            if not p.get("enabled", True):
                continue
            m = p.get("match")
            if m is not None and not rc.window_matches(m, cls, title):
                continue
            active.append(n)
            pad = p.get("pad") or {}
            for src, tb, th in (("kb", p.get("bindings", {}), p.get("hypershift", {})),
                                ("pad", pad.get("bindings", {}), pad.get("hypershift", {}))):
                for k, v in tb.items():
                    k = rc.canon(k) or k                  # BTN_MOUSE -> BTN_LEFT, etc.
                    if k not in rc.LOCKED:                # le clic gauche n'est jamais remappé
                        bindings[src][k] = v
                for k, v in th.items():
                    k = rc.canon(k) or k
                    if k not in rc.LOCKED:
                        hs[src][k] = v
        self.bindings, self.hs_bindings, self.active = bindings, hs, active
        # sans bouton de souris assigné, inutile d'intercepter les souris (évite toute latence)
        need = False
        for p in profs.values():
            if isinstance(p, dict):
                for tbl in (p.get("bindings", {}), p.get("hypershift", {})):
                    if any((rc.canon(k) or k).startswith("BTN_") and (rc.canon(k) or k) not in rc.LOCKED
                           for k in tbl):
                        need = True
        if (rc.canon(self.cfg.get("hypershift_key") or "") or "").startswith("BTN_") and hs["kb"]:
            need = True
        self.ptr_needed = need
        # la touche Hypershift n'est interceptée que si la couche contient quelque chose
        for src, key in (("kb", "hypershift_key"), ("pad", "keypad_hypershift_key")):
            self.hs_code[src] = rc.code_of(self.cfg.get(key) or "") if hs[src] else None
            if self.hs_code[src] is None:
                self.hs_active[src] = False

    def needs_window(self):
        """Faut-il interroger le bureau pour connaître la fenêtre active ? (seulement si un profil
        par application est actif : évite des appels permanents à GNOME/xprop)."""
        return any(isinstance(p, dict) and p.get("enabled", True) and p.get("match") is not None
                   for p in self.cfg.get("profiles", {}).values())

    # -- événements
    def handle(self, code, value, src="kb"):
        """True si l'événement est consommé ; False s'il doit passer tel quel."""
        if code == self.hs_code[src]:
            if value == 1:
                self.hs_active[src] = True
            elif value == 0:
                self.hs_active[src] = False
            return True
        key = (src, code)
        kind = self.held.get(key)
        if kind is not None:
            self._follow(key, value, kind)
            return True
        if value != 1:
            return False
        table = self.hs_bindings[src] if self.hs_active[src] else self.bindings[src]
        b = table.get(rc.name_of(code))
        if not b:
            return False
        t = b.get("type")
        if t == "key":
            target = rc.code_of(b.get("key", ""))
            if target is None:
                return False
            self.emit(target, 1)
            self.held[key] = ("key", target)
        elif t == "combo":
            codes = [c for c in (rc.code_of(k) for k in b.get("keys", [])) if c is not None]
            for c in codes:
                self.emit(c, 1)
            self.held[key] = ("combo", codes)
        elif t == "macro":
            self._start_macro(key, b.get("macro"))
        elif t == "disabled":
            self.held[key] = ("none", None)
        else:
            return False
        return True

    def handle_rel(self, code, value, src="pad"):
        """Molette du pavé : un cran = une action. True si l'événement est consommé."""
        if code not in (ecodes.REL_WHEEL, ecodes.REL_WHEEL_HI_RES) or not value:
            return False
        name = "REL_WHEEL_UP" if value > 0 else "REL_WHEEL_DOWN"
        table = self.hs_bindings[src] if self.hs_active[src] else self.bindings[src]
        b = table.get(name)
        if not b:
            return False
        if code == ecodes.REL_WHEEL_HI_RES:     # le cran est déjà compté par REL_WHEEL
            return True
        t = b.get("type")
        if t == "key":
            c = rc.code_of(b.get("key", ""))
            if c is not None:
                self.emit(c, 1)
                self.emit(c, 0)
        elif t == "combo":
            codes = [c for c in (rc.code_of(k) for k in b.get("keys", [])) if c is not None]
            for c in codes:
                self.emit(c, 1)
            for c in reversed(codes):
                self.emit(c, 0)
        elif t == "macro":
            m = self.cfg.get("macros", {}).get(b.get("macro"))
            if m and m.get("steps"):
                running = self.once.get(b.get("macro"))
                if not running or running.done():
                    self.once[b.get("macro")] = asyncio.ensure_future(self._run(m["steps"], False))
        return True

    def _follow(self, key, value, kind):
        what, data = kind
        if value == 2:
            if what == "key":
                self.emit(data, 2)
            return
        if value != 0:
            return
        del self.held[key]
        if what == "key":
            self.emit(data, 0)
        elif what == "combo":
            for c in reversed(data):
                self.emit(c, 0)
        elif what == "task":
            data.cancel()

    # -- macros
    def _start_macro(self, key, name):
        m = self.cfg.get("macros", {}).get(name)
        if not m or not m.get("steps"):
            self.held[key] = ("none", None)
            return
        mode = m.get("mode", "once")
        if mode == "toggle":
            task = self.toggles.pop(key, None)
            if task and not task.done():
                task.cancel()
            else:
                self.toggles[key] = asyncio.ensure_future(self._run(m["steps"], True))
            self.held[key] = ("none", None)
        elif mode == "hold":
            self.held[key] = ("task", asyncio.ensure_future(self._run(m["steps"], True)))
        else:
            self.held[key] = ("none", None)
            running = self.once.get(name)
            if not running or running.done():
                self.once[name] = asyncio.ensure_future(self._run(m["steps"], False))

    async def _run(self, steps, loop_forever):
        down = set()
        loop = asyncio.get_running_loop()
        try:
            while True:
                t0 = loop.time()
                for s in steps:
                    await self._step(s, down)
                if not loop_forever:
                    break
                if loop.time() - t0 < 0.01:   # évite de saturer le CPU
                    await asyncio.sleep(0.01)
        finally:
            for c in list(down):
                self.emit(c, 0)

    async def _step(self, s, down):
        op = s.get("op")
        if op == "delay":
            await asyncio.sleep(max(0, int(s.get("ms", 0))) / 1000)
            return
        c = rc.code_of(s.get("key", ""))
        if c is None:
            return
        if op == "down":
            self.emit(c, 1)
            down.add(c)
        elif op == "up":
            self.emit(c, 0)
            down.discard(c)
        elif op == "tap":
            self.emit(c, 1)
            down.add(c)
            await asyncio.sleep(0.015)
            self.emit(c, 0)
            down.discard(c)

    def shutdown(self):
        """Annule les macros et relâche tout ; renvoie les tâches à attendre."""
        tasks = list(self.toggles.values()) + list(self.once.values())
        for what, data in list(self.held.values()):
            if what == "task":
                tasks.append(data)
            elif what == "key":
                self.emit(data, 0)
            elif what == "combo":
                for c in reversed(data):
                    self.emit(c, 0)
        for t in tasks:
            t.cancel()
        self.held.clear()
        return tasks


class Daemon:
    def __init__(self):
        self.stop = asyncio.Event()
        try:
            self.vkbd = UInput({ecodes.EV_KEY: list(range(1, 249))}, name="lumen-control-vkbd")
        except PermissionError:
            sys.exit("Accès à /dev/uinput refusé : voir la section « Remappage » du README "
                     "(règle udev + groupe input).")
        self.engine = Engine(self._emit)
        self.backend = rc.detect_backend()
        self.pressed = set()
        self.devs = {}      # chemin -> (InputDevice, UInput)
        self.tasks = {}     # chemin -> tâche de lecture
        self.mtime = None
        self.warned = False
        self.ptr = set()    # chemins des souris interceptées (relâchées si plus nécessaires)
        self.ptr_state = None
        self.failed = {}    # chemin -> heure du dernier échec d'interception
        self.stat_wakes = self.stat_events = 0
        self.hid = {}       # chemin hidraw -> descripteur (embrayage de sensibilité de la souris)
        self.clutch_down = False
        self.seen = set()   # chemins déjà examinés et rejetés (évite de rouvrir 40 appareils toutes les 3 s)

    def _emit(self, code, value):
        self.vkbd.write(ecodes.EV_KEY, code, value)
        self.vkbd.syn()

    # -- périphériques
    def source_of(self, dev):
        pats = [p.lower() for p in self.engine.cfg.get("keypad_devices", [])]
        return "pad" if any(p and p in dev.name.lower() for p in pats) else "kb"

    def wanted(self, dev):
        if dev.name.startswith("lumen-control"):
            return False
        pats = [p.lower() for p in self.engine.cfg.get("devices", ["razer"]) +
                self.engine.cfg.get("keypad_devices", []) if p]
        if not any(p in dev.name.lower() for p in pats):
            return False
        caps = dev.capabilities()
        keys = caps.get(ecodes.EV_KEY, [])
        if not (ecodes.KEY_A in keys or ecodes.BTN_LEFT in keys):
            return False
        if self.is_pointer(dev) and not self.engine.ptr_needed:
            return False
        return True

    def is_pointer(self, dev):
        """Souris pure (mouvement, pas de touches de clavier), hors pavé."""
        caps = dev.capabilities()
        return (ecodes.REL_X in caps.get(ecodes.EV_REL, []) and ecodes.KEY_A not in caps.get(ecodes.EV_KEY, [])
                and self.source_of(dev) == "kb")

    def sync_pointers(self):
        need = self.engine.ptr_needed
        if need == self.ptr_state:
            return
        self.ptr_state = need
        if not need:                      # plus aucun bouton assigné : on rend les souris au système
            for path in list(self.ptr):
                t = self.tasks.get(path)
                if t:
                    t.cancel()
                self.drop(path)
        else:
            self.failed.clear()
        self.seen.clear()                 # les souris doivent être réexaminées
        self.scan()

    def scan(self):
        paths = list_devices()
        self.seen &= set(paths)           # un appareil débranché puis rebranché est réexaminé
        for path in paths:
            if path in self.devs or path in self.seen or time.time() - self.failed.get(path, 0) < 30:
                continue
            try:
                dev = InputDevice(path)
            except PermissionError:
                if not self.warned:
                    print("Accès à /dev/input refusé : ajoute-toi au groupe 'input' (voir README).",
                          file=sys.stderr)
                    self.warned = True
                continue
            except OSError:
                continue
            if not self.wanted(dev):
                self.seen.add(path)
                dev.close()
                continue
            try:
                ui = UInput.from_device(dev, name=f"lumen-control {dev.name}"[:80],
                                        filtered_types=(ecodes.EV_SYN, ecodes.EV_FF, ecodes.EV_REP))
            except OSError as exc:
                print(f"uinput impossible pour {dev.name}: {exc}", file=sys.stderr)
                dev.close()
                continue
            try:
                dev.grab()
            except OSError as exc:
                if path not in self.failed:      # un seul message par appareil, nouvel essai toutes les 30 s
                    print(f"Impossible d'intercepter {dev.name} ({path}): {exc} "
                          f"(normal si un autre logiciel, comme ton application Tartarus, le garde). "
                          f"Un autre programme l'utilise peut-être : « sudo fuser -v {path} »",
                          file=sys.stderr)
                self.failed[path] = time.time()
                ui.close()
                dev.close()
                continue
            self.devs[path] = (dev, ui)
            if self.is_pointer(dev):
                self.ptr.add(path)
            self.tasks[path] = asyncio.create_task(self.pump(path, dev, ui, self.source_of(dev)))
            self.seen.add(path)
            print(f"Intercepté : {dev.name} ({path})")

    # -- embrayage de sensibilité : la souris ne l'envoie pas comme un bouton, mais en changeant son DPI
    # (rapport hidraw « 05 02 xx xx yy yy »). Quand le DPI devient celui de l'embrayage, on simule BTN_TASK.
    def clutch_wanted(self):
        e = self.engine
        return "BTN_TASK" in e.bindings["kb"] or "BTN_TASK" in e.hs_bindings["kb"]

    def sync_clutch(self):
        loop = asyncio.get_running_loop()
        if not self.clutch_wanted():
            for path in list(self.hid):
                self.close_hid(path, loop)
            return
        for uev in glob.glob("/sys/class/hidraw/hidraw*/device/uevent"):
            node = "/dev/" + uev.split("/")[4]
            if node in self.hid:
                continue
            try:
                info = open(uev).read().upper()
            except OSError:
                continue
            if "HID_ID=0003:00001532:" not in info or "HYPERFLUX" not in info:
                continue
            try:
                fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            self.hid[node] = fd
            loop.add_reader(fd, self.on_hid, node, fd)
            print(f"Embrayage de sensibilité : écoute de {node}")

    def close_hid(self, path, loop=None):
        fd = self.hid.pop(path, None)
        if fd is None:
            return
        try:
            (loop or asyncio.get_running_loop()).remove_reader(fd)
            os.close(fd)
        except (OSError, ValueError, RuntimeError):
            pass
        if self.clutch_down:
            self.clutch_down = False
            self.engine.handle(ecodes.BTN_TASK, 0, "kb")

    def on_hid(self, path, fd):
        try:
            data = os.read(fd, 64)
        except BlockingIOError:
            return
        except OSError:
            self.close_hid(path)
            return
        if len(data) >= 6 and data[0] == 5 and data[1] == 2:
            dpi = (data[2] << 8) | data[3]
            down = dpi == int(self.engine.cfg.get("clutch_dpi", 400) or 400)
            if down != self.clutch_down:
                self.clutch_down = down
                eaten = self.engine.handle(ecodes.BTN_TASK, 1 if down else 0, "kb")
                if DEBUG:
                    print(f"[embrayage] {'appui' if down else 'relâché'} (DPI {dpi}) -> "
                          f"{'ASSIGNÉ' if eaten else 'sans assignation'}")

    def drop(self, path):
        self.ptr.discard(path)
        pair = self.devs.pop(path, None)
        self.tasks.pop(path, None)
        if not pair:
            return
        dev, ui = pair
        try:
            asyncio.get_running_loop().remove_reader(dev.fd)
        except (ValueError, OSError, RuntimeError):
            pass
        for fn in (dev.ungrab, ui.close, dev.close):
            try:
                fn()
            except OSError:
                pass

    async def pump(self, path, dev, ui, src="kb"):
        """Lecture dans le callback de la boucle (pas de coroutine par événement) ; chaque lot
        d'événements est réécrit en une seule écriture : indispensable pour les souris rapides."""
        loop = asyncio.get_running_loop()
        loop.add_reader(dev.fd, self.on_readable, path, dev, ui, src)
        try:
            await asyncio.Event().wait()       # jusqu'à annulation
        finally:
            self.drop(path)

    def on_readable(self, path, dev, ui, src):
        try:
            events = list(dev.read())
        except BlockingIOError:
            return
        except OSError:                         # périphérique débranché : repris par scan()
            task = self.tasks.get(path)
            self.drop(path)
            if task:
                task.cancel()
            return
        out = bytearray()
        engine = self.engine
        dx = dy = 0                  # mouvement fusionné : une souris à 4000-8000 Hz n'écrit plus 8 000 fois/s
        other = False                # la trame en cours contient autre chose que du mouvement
        if DEBUG:
            self.stat_wakes += 1
            self.stat_events += len(events)

        def motion():
            nonlocal dx, dy
            if dx:
                out.extend(EVENT.pack(0, 0, ecodes.EV_REL, ecodes.REL_X, dx))
            if dy:
                out.extend(EVENT.pack(0, 0, ecodes.EV_REL, ecodes.REL_Y, dy))
            if dx or dy:
                out.extend(EVENT.pack(0, 0, ecodes.EV_SYN, 0, 0))
            dx = dy = 0

        for ev in events:
            t = ev.type
            if t == ecodes.EV_REL and ev.code in (ecodes.REL_X, ecodes.REL_Y):
                if ev.code == ecodes.REL_X:
                    dx += ev.value
                else:
                    dy += ev.value
                continue
            if t == ecodes.EV_SYN:
                if other:                # trame mixte : on la referme ; une trame de simple mouvement est fusionnée
                    out.extend(EVENT.pack(0, 0, t, ev.code, ev.value))
                    other = False
                continue
            if t == ecodes.EV_KEY:
                if ev.value == 1:
                    self.pressed.add(ev.code)
                elif ev.value == 0:
                    self.pressed.discard(ev.code)
                if PANIC <= self.pressed:
                    print("Combinaison d'urgence : arrêt du démon.")
                    self.stop.set()
                    return
                eaten = engine.handle(ev.code, ev.value, src)
                if DEBUG and ev.value in (0, 1):
                    print(f"[{src}] {rc.name_of(ev.code)} {'appui' if ev.value else 'relâché'} "
                          f"({dev.name}) -> {'ASSIGNÉE' if eaten else 'passe tel quel'}"
                          f"  profils={engine.active}")
                if eaten:
                    continue
            elif t == ecodes.EV_REL and src == "pad" and engine.handle_rel(ev.code, ev.value, src):
                continue
            elif t == ecodes.EV_MSC:
                continue
            if dx or dy:                 # le mouvement précède toujours un clic / une molette
                motion()
            out.extend(EVENT.pack(0, 0, t, ev.code, ev.value))
            other = True
        motion()
        if out:
            try:
                os.write(ui.fd, bytes(out))
            except OSError:
                pass
        if path in self.ptr:             # souris : au plus ~1000 réveils par seconde, quel que soit le taux de la souris
            loop = asyncio.get_running_loop()
            loop.remove_reader(dev.fd)
            loop.call_later(0.001, self.rearm, path, dev, ui, src)

    def rearm(self, path, dev, ui, src):
        pair = self.devs.get(path)
        if pair and pair[0] is dev:
            try:
                asyncio.get_running_loop().add_reader(dev.fd, self.on_readable, path, dev, ui, src)
            except (ValueError, OSError):
                pass

    # -- configuration / fenêtre / statut
    def reload_config(self, force=False):
        try:
            mtime = rc.REMAP_FILE.stat().st_mtime
        except OSError:
            mtime = None
        if force or mtime != self.mtime:
            self.mtime = mtime
            self.engine.set_config(rc.load_config())
            print("Configuration chargée.")

    def sync_headset(self, loop):
        """Applique au casque Kraken les réglages du profil actif (profils « par application »)."""
        profs = self.engine.cfg.get("profiles", {})
        want = {}
        for n in self.engine.active:
            k = profs.get(n, {}).get("kraken") if isinstance(profs.get(n), dict) else None
            if k:
                want.update(k)
        # On n'applique qu'au changement de profil actif : quand tu règles le casque dans l'application, elle l'envoie
        # elle-même ; le démon le renvoyer ferait redessiner l'écran du casque une seconde fois.
        key = tuple(n for n in self.engine.active
                    if isinstance(profs.get(n), dict) and profs[n].get("kraken")) or None
        state = self.__dict__.setdefault("_kraken_applied", None)
        if key == state:
            return
        self._kraken_applied = key
        settings = want if want else None
        try:
            import rc_kraken as kr
            if settings is None:                  # on quitte l'application : retour aux derniers réglages manuels
                settings = kr.load_saved()
                settings = {k: v for k, v in settings.items()
                            if k in ("eq", "haptic_on", "haptic_level", "oled", "home_delay", "dim_delay",
                                     "power_save", "lt_on", "lt_level", "chat_balance", "hap_profile")}
                settings["eq_preset"] = kr.PRESET_CUSTOM
            if not kr.usb_present():
                return
            loop.run_in_executor(None, lambda: self._kraken_send(kr, settings))
        except Exception as e:                    # le casque ne doit jamais gêner le remappage
            print("Casque : ", e)

    @staticmethod
    def _kraken_send(kr, settings):
        try:
            kr.apply_settings(settings)
            print("Casque Kraken : réglages du profil appliqués.")
        except Exception as e:
            print("Casque Kraken :", e)

    def write_status(self):
        data = {"pid": os.getpid(), "ts": time.time(), "backend": self.backend,
                "window": list(self.engine.window), "profiles": self.engine.active,
                "devices": [d.name for d, _ in self.devs.values()]}
        tmp = rc.STATUS_FILE.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data))
            os.replace(tmp, rc.STATUS_FILE)
        except OSError:
            pass

    async def watch(self):
        loop = asyncio.get_running_loop()
        last, last_status, last_scan, last_stat = None, 0.0, 0.0, time.time()
        while not self.stop.is_set():
            if self.engine.needs_window():
                window = await loop.run_in_executor(None, rc.active_window, self.backend)
            else:
                window = ("", "")
            changed = window != last
            if changed:
                last = window
                self.engine.set_window(window)
                if DEBUG:
                    print(f"[fenêtre] classe={window[0]!r} titre={window[1]!r} -> profils actifs : "
                          f"{self.engine.active}")
            self.reload_config()
            self.sync_headset(loop)
            self.sync_pointers()
            self.sync_clutch()
            now = time.time()
            if now - last_scan > 3:
                last_scan = now
                self.scan()
            if DEBUG and self.ptr and now - last_stat > 5:
                print(f"[stats souris] {self.stat_events / 5:.0f} événements/s, {self.stat_wakes / 5:.0f} réveils/s")
                self.stat_wakes = self.stat_events = 0
                last_stat = now
            if changed or now - last_status > 4:
                last_status = now
                self.write_status()
            await asyncio.sleep(0.4)


def boost_priority():
    """Passe le démon en priorité temps réel (sinon, quand un jeu sature le processeur, les événements de
    souris attendent leur tour et la souris « lague »). Essaie le système, puis RealtimeKit (présent
    sur Ubuntu/Fedora avec PipeWire), qui l'autorise sans droits root."""
    import threading
    try:
        os.sched_setscheduler(0, os.SCHED_RR, os.sched_param(10))
        return "temps réel (SCHED_RR)"
    except (OSError, AttributeError):
        pass
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_RTTIME, (200000, 200000))   # exigé par RealtimeKit
    except (ImportError, ValueError, OSError, AttributeError):
        pass
    tid = threading.get_native_id()
    for method, prio, label in (("MakeThreadRealtime", "uint32 20", "temps réel (RealtimeKit)"),
                                ("MakeThreadHighPriority", "int32 -15", "haute priorité (RealtimeKit)")):
        try:
            r = subprocess.run(["gdbus", "call", "--system", "--dest", "org.freedesktop.RealtimeKit1",
                                "--object-path", "/org/freedesktop/RealtimeKit1",
                                "--method", f"org.freedesktop.RealtimeKit1.{method}", f"uint64 {tid}", prio],
                               capture_output=True, text=True, timeout=3)
            if r.returncode == 0:
                return label
        except (OSError, subprocess.SubprocessError):
            pass
    return None


async def amain():
    d = Daemon()
    sys.setswitchinterval(0.0005)        # le thread de détection de fenêtre ne retient pas la boucle
    prio = boost_priority()
    print(f"Priorité du démon : {prio or 'normale (RealtimeKit indisponible)'}")
    loop = asyncio.get_running_loop()
    for s in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(s, d.stop.set)
    print(f"Détection de fenêtre : {d.backend}")
    if d.backend == "none":
        print("Aucune méthode de détection de fenêtre : seul le profil Global sera actif.")
    d.reload_config(force=True)
    d.scan()
    try:                                   # barre de volume de l'écran du Kraken : copie le volume entre ses deux sorties
        import threading
        import rc_kraken_volume
        vol_stop = threading.Event()
        rc_kraken_volume.start(vol_stop)
        d.stop_volume = vol_stop
    except Exception as e:  # noqa: BLE001 — fonction facultative
        print(f"Volume du casque : indisponible ({e})")
    watcher = asyncio.create_task(d.watch())
    await d.stop.wait()
    watcher.cancel()
    if getattr(d, 'stop_volume', None):
        d.stop_volume.set()
    macro_tasks = d.engine.shutdown()
    for t in d.tasks.values():
        t.cancel()
    await asyncio.gather(watcher, *d.tasks.values(), *macro_tasks, return_exceptions=True)
    for path in list(d.devs):
        d.drop(path)
    for path in list(d.hid):
        d.close_hid(path, loop)
    d.vkbd.close()
    try:
        rc.STATUS_FILE.unlink()
    except OSError:
        pass


def cli_events():
    """Affiche les boutons/touches reçus par chaque appareil (sans les intercepter) : pour savoir quel
    code envoie un bouton, ou s'il n'envoie rien (bouton géré par le micrologiciel de la souris)."""
    import selectors
    cfg = rc.load_config()
    pats = [p.lower() for p in cfg.get("devices", ["razer"]) + cfg.get("keypad_devices", []) if p]
    sel = selectors.DefaultSelector()
    for path in list_devices():
        try:
            dev = InputDevice(path)
        except OSError:
            continue
        if dev.name.startswith("lumen-control") or not any(p in dev.name.lower() for p in pats):
            dev.close()
            continue
        sel.register(dev, selectors.EVENT_READ)
        print(f"Écoute : {dev.name} ({path})")
    print("Appuie sur les boutons (Ctrl+C pour quitter) ; les mouvements ne sont pas affichés.")
    try:
        while True:
            for key, _ in sel.select():
                dev = key.fileobj
                try:
                    for ev in dev.read():
                        if ev.type == ecodes.EV_KEY and ev.value in (0, 1):
                            print(f"{dev.name} [{dev.path}] : {rc.name_of(ev.code) or ev.code} "
                                  f"{'appui' if ev.value else 'relâché'}")
                except (BlockingIOError, OSError):
                    pass
    except KeyboardInterrupt:
        pass


def cli_list():
    print(f"Détection de fenêtre : {rc.detect_backend()}")
    cfg = rc.load_config()
    pats = [p.lower() for p in cfg.get("devices", ["razer"]) + cfg.get("keypad_devices", []) if p]
    for path in list_devices():
        try:
            dev = InputDevice(path)
        except OSError as exc:
            print(f"{path}: {exc}")
            continue
        keys = dev.capabilities().get(ecodes.EV_KEY, [])
        kind = ("clavier " if ecodes.KEY_A in keys else "") + ("souris" if ecodes.BTN_LEFT in keys else "")
        mark = "*" if any(p in dev.name.lower() for p in pats) and kind else " "
        print(f"{mark} {path}  {dev.name}  [{kind.strip() or '-'}]")
    print("(* = sera intercepté)")


if __name__ == "__main__":
    if "--list" in sys.argv:
        cli_list()
    elif "--events" in sys.argv:
        cli_events()
    elif "--install-gnome-extension" in sys.argv:
        import rc_gnome_ext
        print(rc_gnome_ext.install()[1])
    elif "--window" in sys.argv:
        print(rc.active_window())
    else:
        try:
            asyncio.run(amain())
        except KeyboardInterrupt:
            pass
