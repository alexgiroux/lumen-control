"""Tapis de recharge Razer HyperFlux V2 (USB 1532:00cf).

OpenRazer ne gère pas ce tapis : on le détecte directement sur le bus USB, et, si le paquet
« hyperflux-next-v2-linux » est installé, on lit avec `hyperfluxctl` l'état des appareils
appairés à son récepteur (souris posée dessus : présence, batterie)."""
import re
import shutil
import subprocess
from pathlib import Path
import threading

_LOCK = threading.RLock()      # un seul échange à la fois avec le tapis (interface graphique, présence, Chroma)

VID, PID = "1532", "00cf"
NAME = "Razer HyperFlux V2"
SERIAL = "hyperflux-v2"


class PadDevice:
    """Pseudo-appareil : assez d'attributs pour figurer dans les listes de l'interface."""
    name = NAME
    serial = SERIAL
    type = "mousemat"

    def has(self, _cap):
        return False


def usb_present(root="/sys/bus/usb/devices"):
    try:
        for d in Path(root).iterdir():
            try:
                if (d / "idVendor").read_text().strip().lower() == VID and \
                        (d / "idProduct").read_text().strip().lower() == PID:
                    return True
            except OSError:
                continue
    except OSError:
        pass
    return False


def parse_devices(text):
    """Sortie de `hyperfluxctl devices` -> [{"name", "presence", "battery", "slot", ...}]."""
    out, cur = [], None
    for line in text.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            cur = {"name": line.strip()}
            out.append(cur)
        elif cur is not None and ":" in line:
            k, v = line.strip().split(":", 1)
            cur[k.strip()] = v.strip()
    for d in out:
        m = re.match(r"(\d+)\s*%(.*)", d.get("battery", ""))
        d["percent"] = int(m.group(1)) if m else None
        d["battery_note"] = m.group(2).strip(", ") if m else d.get("battery", "")
    return out


def ctl_devices(timeout=3):
    """Liste des appareils vus par hyperfluxctl, ou None si l'outil est absent / ne répond pas."""
    exe = shutil.which("hyperfluxctl")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "devices"], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return parse_devices(r.stdout)


_UNITS = {"second": ("seconde", "secondes"), "minute": ("minute", "minutes"),
          "hour": ("heure", "heures"), "day": ("jour", "jours"), "week": ("semaine", "semaines")}
_WORDS = [("asleep", "en veille"), ("awake", "éveillé"), ("active", "actif"), ("connected", "connecté"),
          ("disconnected", "déconnecté"), ("last seen", "vue"), ("not reported", "non indiqué"),
          ("through the receiver", "via le récepteur"), ("just now", "à l'instant"),
          ("unknown", "inconnu")]


def fr(text):
    """Traduit en français les durées et états simples de la sortie de hyperfluxctl."""
    def age(m):
        n = int(m.group(1))
        one, many = _UNITS[m.group(2)]
        return f"il y a {n} {one if n == 1 else many}"
    t = re.sub(r"(\d+)\s+(second|minute|hour|day|week)s?\s+ago", age, text)
    for en, fr_ in _WORDS:
        t = re.sub(re.escape(en), fr_, t, flags=re.I)
    return t


def battery_text(d):
    """(texte français de la batterie, ancienne ?)"""
    if d.get("percent") is None:
        return "inconnue", True
    note = d.get("battery_note") or ""
    stale = "stale" in note.lower()
    note = re.sub(r"\(?\s*stale\s*\)?", "", note, flags=re.I).strip(" ,()")
    note = fr(note).replace("read", "lue").replace("lue il y a", "lue il y a")
    txt = f"{d['percent']} %"
    extra = ", ".join(x for x in (note, "donnée ancienne" if stale else "") if x)
    return (f"{txt} ({extra})" if extra else txt), stale


# ------------------------------------------------- limite de charge (« Optimiseur d'état de la batterie »)
# Protocole relevé dans une capture de Synapse : rapport de fonctionnalité de 90 octets (identifiant 0) :
#   [0] état  [1] n° de transaction  [2:4] paquets restants  [4] protocole  [5] taille des arguments
#   [6] classe  [7] commande  [8…] arguments  [88] somme XOR des octets 2 à 87
# Classe 0x07 : commande 0x12 = écrire la limite, 0x92 = la lire.
# Argument : bit 7 = optimiseur activé, bits 0-6 = pourcentage (ex. 0xD0 = activé à 80 %, 0x50 = coupé à 80 %).
CLS_BATTERY, CMD_SET_LIMIT, CMD_GET_LIMIT = 0x07, 0x12, 0x92
LIMIT_MIN, LIMIT_MAX, LIMIT_STEP = 50, 100, 5       # plage observée avec Synapse


def build_report(cls, cmd, args=b"", tid=0):
    r = bytearray(90)
    r[1], r[5], r[6], r[7] = tid, len(args), cls, cmd
    r[8:8 + len(args)] = args
    c = 0
    for b in r[2:88]:
        c ^= b
    r[88] = c
    return bytes(r)


def encode_limit(enabled, percent):
    return (0x80 if enabled else 0) | (int(percent) & 0x7F)


def decode_limit(value):
    return bool(value & 0x80), value & 0x7F


class PadError(Exception):
    pass


def find_hidraw(root="/sys/class/hidraw", dev="/dev"):
    """Chemin /dev/hidrawN de l'interface 0 du tapis, ou None."""
    base = Path(root)
    if not base.is_dir():
        return None
    for h in sorted(base.iterdir(), key=lambda x: x.name):
        try:
            p = (h / "device").resolve()
        except OSError:
            continue
        iface = None
        for anc in [p, *p.parents]:
            try:
                if iface is None and (anc / "bInterfaceNumber").exists():
                    iface = int((anc / "bInterfaceNumber").read_text().strip(), 16)
                if (anc / "idVendor").exists():
                    ok = (anc / "idVendor").read_text().strip().lower() == VID and \
                        (anc / "idProduct").read_text().strip().lower() == PID
                    if ok and iface in (0, None):
                        return str(Path(dev) / h.name)
                    break
            except (OSError, ValueError):
                break
    return None


def _ioctl_num(direction_get, length):
    # _IOC(READ|WRITE, 'H', 0x06 (SFEATURE) / 0x07 (GFEATURE), length)
    return (3 << 30) | (length << 16) | (0x48 << 8) | (0x07 if direction_get else 0x06)


def exchange(path, report, ioctl=None, sleep=None, busy=0):
    """Envoie un rapport au tapis et renvoie la réponse (90 octets)."""
    import fcntl
    import os
    import time
    with _LOCK:
        return _exchange(path, report, ioctl, sleep, busy, fcntl, os, time)


def _exchange(path, report, ioctl, sleep, busy, fcntl, os, time):
    ioctl = ioctl or fcntl.ioctl
    sleep = sleep or time.sleep
    try:
        fd = os.open(path, os.O_RDWR)
    except PermissionError:
        raise PadError("permission refusée sur " + path + " : réinstalle avec les permissions système "
                       "(règle udev) puis reconnecte-toi")
    except OSError as e:
        raise PadError(f"impossible d'ouvrir {path} : {e}")
    try:
        buf = bytearray(b"\x00" + report)               # octet 0 = identifiant de rapport (0)
        ioctl(fd, _ioctl_num(False, len(buf)), bytes(buf))
        sleep(0.02)
        out = bytearray(len(buf))
        out[0] = 0
        ioctl(fd, _ioctl_num(True, len(buf)), out, True)
        for _ in range(busy):                           # état 0x01 = occupé : Synapse relit sans renvoyer la commande
            if out[1] != 0x01:
                break
            sleep(0.05)
            ioctl(fd, _ioctl_num(True, len(buf)), out, True)
        return bytes(out[1:])
    except OSError as e:
        raise PadError(f"échange avec le tapis refusé : {e}")
    finally:
        os.close(fd)


def exchange_retry(path, report, tries=30, **kw):
    """Envoie une fois, puis relit la réponse tant que le tapis répond « occupé »."""
    return exchange(path, report, busy=tries, **kw)


def get_charge_limit(path=None, **kw):
    path = path or find_hidraw()
    if not path:
        raise PadError("interface du tapis introuvable (/dev/hidraw)")
    r = exchange_retry(path, build_report(CLS_BATTERY, CMD_GET_LIMIT, b"\x00"), **kw)
    if r[0] != 0x02:
        raise PadError(f"réponse inattendue du tapis (état {r[0]:#04x})")
    return decode_limit(r[8])


def set_charge_limit(enabled, percent, path=None, **kw):
    path = path or find_hidraw()
    if not path:
        raise PadError("interface du tapis introuvable (/dev/hidraw)")
    percent = max(LIMIT_MIN, min(LIMIT_MAX, int(percent)))
    arg = bytes([encode_limit(enabled, percent)])
    r = exchange_retry(path, build_report(CLS_BATTERY, CMD_SET_LIMIT, arg), **kw)
    if r[0] != 0x02 or r[8] != arg[0]:
        raise PadError(f"le tapis n'a pas confirmé (état {r[0]:#04x})")
    return decode_limit(r[8])
