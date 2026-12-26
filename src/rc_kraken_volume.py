"""Barre de volume de l'écran du Razer Kraken V4 Pro sous Linux.

Le casque a deux sorties USB (chat et jeu), chacune avec son volume et son muet (ALSA : « PCM Playback Volume »
/ « PCM Playback Switch », index 0 = chat, index 1 = jeu). Quand on tourne la molette, il envoie « volume + / − /
muet » à l'ordinateur ; Windows répond en écrivant le même niveau dans les DEUX sorties, quelques millisecondes plus
tard, et l'écran du casque dessine alors sa barre. Sous Linux, seule la sortie chat est écrite (celle que PipeWire
utilise), donc la barre reste à 100 %.

Ce module écoute les clics de molette (rapports « 0c 01 / 0c 02 / 0c 04 » de l'interface HID 3) et recopie aussitôt
le niveau et le muet de la sortie chat sur la sortie jeu. À sens unique : PipeWire reste maître de la sortie chat.
Il utilise `amixer` (paquet alsa-utils) ; sans lui, il ne fait rien."""
import math
import os
import re
import select
import shutil
import subprocess
import threading
import time
from pathlib import Path

import rc_kraken as kr
import rc_common as rc

VIDPID = "1532:0568"
KNOB_INTERFACE = 3


def find_card(root="/proc/asound"):
    """Numéro de la carte ALSA du casque, ou None."""
    base = Path(root)
    if not base.is_dir():
        return None
    for p in sorted(base.glob("card*/usbid")):
        try:
            if p.read_text().strip().lower() == VIDPID:
                return int(p.parent.name[4:])
        except (OSError, ValueError):
            continue
    return None


def parse_controls(text):
    """{(nom, index): (numid, [valeurs])} pour les commandes de mixage."""
    out = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"numid=(\d+),iface=MIXER,name='([^']*)'(?:,index=(\d+))?", line)
        if m:
            cur = (m.group(2), int(m.group(3) or 0), int(m.group(1)))
            continue
        if cur and line.strip().startswith(": values="):
            raw = line.split("=", 1)[1].strip()
            try:
                vals = [(1 if v == "on" else 0 if v == "off" else int(v)) for v in raw.split(",")]
            except ValueError:
                vals = []
            out[(cur[0], cur[1])] = (cur[2], vals)
            cur = None
    return out


KINDS = (("PCM Playback Volume", False), ("PCM Playback Switch", True))


def plan(ctl):
    """Écritures à faire pour que la sortie jeu (index 1) reprenne la sortie chat (index 0) : [(numid, texte)]."""
    actions = []
    for name, is_switch in KINDS:
        chat, game = ctl.get((name, 0)), ctl.get((name, 1))
        if not chat or not game or not chat[1] or chat[1] == game[1]:
            continue
        v = chat[1]
        txt = ("on" if v[0] else "off") if is_switch else ",".join(str(x) for x in v)
        actions.append((game[0], txt))
    return actions


def _amixer(card, *args):
    return subprocess.run(["amixer", "-c", str(card), *args], capture_output=True, text=True, timeout=3).stdout


def sync_once(card):
    n = 0
    for numid, txt in plan(parse_controls(_amixer(card, "contents"))):
        _amixer(card, "cset", "numid=%d" % numid, txt)
        n += 1
    return n


# --- Mode « le démon pilote le volume » (reproduit ce que fait Windows) -------------------------------------------
VOL_MAX = 18944            # « PCM Playback Volume » : 0 .. 18944 = −74 dB .. 0 dB, par pas de 1/256 dB
VOL_RANGE_DB = 74.0
STEP_PCT = 2               # un cran de molette = 2 % (relevé sur les écritures de Synapse)


def pct_to_value(pct):
    """Pourcentage d'amplitude (0..100) -> valeur ALSA."""
    if pct <= 0:
        return 0
    v = round((20.0 * math.log10(pct / 100.0) + VOL_RANGE_DB) * 256)
    return max(0, min(VOL_MAX, v))


def value_to_pct(v):
    """Valeur ALSA -> pourcentage d'amplitude (0..100)."""
    if v <= 0:
        return 0.0
    return min(100.0, 100.0 * 10 ** ((v / 256.0 - VOL_RANGE_DB) / 20.0))


def next_volume(value, direction):
    """Valeur ALSA après un cran (direction +1 / −1)."""
    pct = value_to_pct(value)
    if abs(pct - round(pct)) < 0.02:
        pct = round(pct)
    pct = max(0, min(100, pct + STEP_PCT * direction))
    return pct_to_value(pct)


def knob_plan(ctl, key):
    """Écritures [(numid, texte)] pour un appui de molette : key = 'up' | 'down' | 'mute'.
    Comme Windows : d'abord la sortie jeu (index 1), puis la sortie chat (index 0)."""
    acts = []
    if key in ("up", "down"):
        chat, game = ctl.get(("PCM Playback Volume", 0)), ctl.get(("PCM Playback Volume", 1))
        if not chat or not chat[1]:
            return acts
        v = next_volume(max(chat[1]), 1 if key == "up" else -1)
        txt = ",".join([str(v)] * len(chat[1]))
        if game:
            acts.append((game[0], txt))
        acts.append((chat[0], txt))
        # on remonte le son : on lève aussi le muet
        if key == "up":
            for idx in (1, 0):
                sw = ctl.get(("PCM Playback Switch", idx))
                if sw and sw[1] and not all(sw[1]):
                    acts.append((sw[0], "on"))
    elif key == "mute":
        chat = ctl.get(("PCM Playback Switch", 0))
        if not chat or not chat[1]:
            return acts
        txt = "off" if all(chat[1]) else "on"
        for idx in (1, 0):
            sw = ctl.get(("PCM Playback Switch", idx))
            if sw:
                acts.append((sw[0], txt))
    return acts


def _amixer_batch(card, acts):
    """Écritures dans l'ordre, une commande amixer chacune (la plus sûre)."""
    for numid, txt in acts:
        _amixer(card, "cset", "numid=%d" % numid, txt)


def show_osd(level, muted):
    """Bulle de volume de GNOME (la molette étant prise, GNOME ne la dessine plus). Sans effet si indisponible."""
    if not shutil.which("gdbus"):
        return
    icon = "audio-volume-muted-symbolic" if muted or level <= 0 else (
        "audio-volume-low-symbolic" if level < 0.34 else "audio-volume-medium-symbolic" if level < 0.67
        else "audio-volume-high-symbolic")
    arg = "{'icon': <'%s'>, 'level': <double %.3f>}" % (icon, 0.0 if muted else level)
    try:
        subprocess.run(["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
                        "--method", "org.gnome.Shell.ShowOSD", arg], capture_output=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        pass


def _after_state(card):
    ctl = parse_controls(_amixer(card, "contents"))
    vol, sw = ctl.get(("PCM Playback Volume", 0)), ctl.get(("PCM Playback Switch", 0))
    if not vol or not vol[1]:
        return None
    return value_to_pct(max(vol[1])) / 100.0, bool(sw and sw[1] and not all(sw[1]))


def disabled():
    return (rc.CONFIG_DIR / "no-volume-grab").exists()


def find_knob_input(list_devices=None, make=None):
    """Périphérique evdev (clavier multimédia) du casque, ou None."""
    try:
        import evdev
        from evdev import ecodes
    except ImportError:
        return None
    try:
        for path in (list_devices or evdev.list_devices)():
            dev = (make or evdev.InputDevice)(path)
            keys = dev.capabilities().get(ecodes.EV_KEY, [])
            if dev.info.vendor == 0x1532 and dev.info.product == 0x0568 and ecodes.KEY_VOLUMEUP in keys:
                return dev
            dev.close()
    except (OSError, PermissionError):
        return None
    return None


def run_driven(dev, card, stop, log=print):
    _l = log
    log = lambda m, **k: _l(m)
    """Boucle : on prend la molette (grab) et on règle nous-mêmes les deux sorties. Retourne False si impossible."""
    from evdev import ecodes
    try:
        dev.grab()
    except OSError as e:
        log("Volume du casque : impossible de prendre la molette (%s), mode copie." % e)
        return False
    names = {ecodes.KEY_VOLUMEUP: "up", ecodes.KEY_VOLUMEDOWN: "down", ecodes.KEY_MUTE: "mute"}
    log("Volume du casque : molette pilotée par Lumen Control.")
    try:
        while not stop.is_set():
            r, _, _ = select.select([dev.fd], [], [], 0.5)
            if not r:
                continue
            for ev in dev.read():
                if ev.type == ecodes.EV_KEY and ev.value in (1, 2) and ev.code in names:
                    key = names[ev.code]
                    if key == "mute" and ev.value == 2:
                        continue
                    ctl = parse_controls(_amixer(card, "contents"))
                    acts = knob_plan(ctl, key)
                    log("Volume du casque : %s -> %s" % (key, acts), flush=True)
                    _amixer_batch(card, acts)
                    st = _after_state(card)
                    if st:
                        show_osd(*st)
    except OSError:
        pass                                        # casque débranché
    finally:
        try:
            dev.ungrab()
        except OSError:
            pass
        dev.close()
    return True


def _open_knob():
    path = kr.find_hidraw(interface=KNOB_INTERFACE)
    if not path:
        return None
    try:
        return os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return None


def run(stop, log=print):
    """Boucle (à lancer dans un fil) ; `stop` est un threading.Event."""
    if not shutil.which("amixer"):
        log("Volume du casque : amixer introuvable (paquet alsa-utils), barre de volume non gérée.")
        return
    fd = None
    card = None
    last_slow = 0.0
    while not stop.is_set():
        try:
            if card is None and fd is None:
                c = find_card()
                dev = find_knob_input() if c is not None and not disabled() else None
                if dev is not None:
                    sync_once(c)
                    if run_driven(dev, c, stop, log):
                        continue
            if card is None:
                card = find_card()
                if card is not None:
                    sync_once(card)
            if fd is None:
                fd = _open_knob()
            wait = 0.5 if fd is not None else 3.0
            if fd is not None:
                r, _, _ = select.select([fd], [], [], wait)
                if r:
                    try:
                        data = os.read(fd, 64)
                    except BlockingIOError:
                        data = b""
                    except OSError:                      # casque débranché
                        os.close(fd)
                        fd, card = None, None
                        continue
                    if len(data) >= 2 and data[0] == 0x0C and data[1] in (1, 2, 4) and card is not None:
                        # PipeWire écrit la sortie chat quelques ms après le clic : on recopie à plusieurs reprises
                        for delay in (0.012, 0.04, 0.09):
                            time.sleep(delay)
                            sync_once(card)
                        continue
            else:
                stop.wait(wait)
            now = time.monotonic()
            if card is not None and now - last_slow > 2.0:        # filet de sécurité : réglage fait ailleurs
                last_slow = now
                sync_once(card)
        except (OSError, subprocess.SubprocessError, ValueError):
            card = None
            stop.wait(2.0)
    if fd is not None:
        os.close(fd)


def start(stop):
    t = threading.Thread(target=run, args=(stop,), daemon=True, name="kraken-volume")
    t.start()
    return t
