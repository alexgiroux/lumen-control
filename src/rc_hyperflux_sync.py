"""Synchronisation multi-appareils du tapis HyperFlux V2 (dongle HyperPolling), d'après la capture Synapse test_3.

Classe 0 : 0x46 = chercher (arg 01) ; 0x41 = jumeler (01 PIDhi PIDlo) ; 0x42 = désynchroniser (PIDhi PIDlo) ; 0xBF (80 o) = liste des appareils jumelés.
Événements (interruption, 16 o) : x7 01 = recherche en cours ; x7 02 NN [PID..] = fin (NN trouvés) ;
x6 01/02 = jumelage début/fin ; 05 09 03/02 idx = appareil connecté/déconnecté.
Usage : python3 rc_hyperflux_sync.py list | scan | pair 00ab
"""
import os
import select
import sys
import time

import rc_hyperflux as hf

NAMES = {0x00AB: "Razer Basilisk V3 Pro", 0x0290: "Razer DeathStalker V2 Pro"}


def name(pid):
    return NAMES.get(pid, "appareil %04x" % pid)


def parse_list(args):
    """args du rapport 0xBF -> [(index, pid)]."""
    n = args[0]
    out = [(args[1 + 3 * i], (args[2 + 3 * i] << 8) | args[3 + 3 * i]) for i in range(min(n, 8))]
    return [(i, p) for i, p in out if p not in (0, 0xFFFF)]       # 0xFFFF = emplacement vidé (capture test_4)


def parse_event(e):
    """16 octets -> (kind, dict) ; kind: scanning, scan_done, pair_start, pair_done, up, down, other."""
    t, k = e[0], e[1]
    if k == 0x37 and e[2] == 1:
        return "scanning", {}
    if k == 0x37 and e[2] == 2:
        found, off = [], 4
        for _ in range(e[3]):
            found.append((e[off] << 8) | e[off + 1])
            off += 4                                  # PID (2 o) + 2 octets d'infos (ex. 0180)
        return "scan_done", {"found": found}
    if k == 0x36:
        return ("pair_start" if e[2] == 1 else "pair_done"), {}
    if k == 0x09 and t == 0x05 and e[2] in (2, 3):
        return ("up" if e[2] == 3 else "down"), {"index": e[3]}
    return "other", {}


def _cmd(path, cmd, args=b"", tid=0):
    return hf.exchange(path, hf.build_report(0, cmd, args, tid))


def paired(path):
    r = _cmd(path, 0xBF, bytes(0x50))
    return parse_list(r[8:8 + 0x50])


def events_node(default=None):
    """Chemin hidraw de l'interface 1 du dongle, qui porte les événements (recherche, jumelage…)."""
    for n, i in all_hidraw():
        if i == 1:
            return n
    return default


def events(fd, wait):
    """Lit les événements disponibles pendant `wait` secondes."""
    end, out = time.time() + wait, []
    while time.time() < end:
        if select.select([fd], [], [], 0.2)[0]:
            try:
                d = os.read(fd, 64)
            except BlockingIOError:
                continue
            if len(d) >= 16:
                out.append(d[1:17] if len(d) == 17 else d[:16])
    return out


def scan(path, log=print, timeout=13.0, tid=0x80):
    """Lance la recherche, renvoie la liste des PID trouvés."""
    fd = os.open(events_node(path), os.O_RDONLY | os.O_NONBLOCK)
    try:
        _cmd(path, 0x46, b"\x01", tid)
        end = time.time() + timeout
        while time.time() < end:
            for e in events(fd, 0.5):
                kind, info = parse_event(e)
                log("événement %s %s" % (e.hex(), kind))
                if kind == "scan_done":
                    return info["found"]
        return []
    finally:
        os.close(fd)


def pair(path, pid, log=print, timeout=8.0, tid=0):
    fd = os.open(events_node(path), os.O_RDONLY | os.O_NONBLOCK)
    try:
        _cmd(path, 0x41, bytes([1, pid >> 8, pid & 255]), tid)
        end = time.time() + timeout
        while time.time() < end:
            for e in events(fd, 0.5):
                kind, _ = parse_event(e)
                log("événement %s %s" % (e.hex(), kind))
                if kind == "pair_done":
                    return True
        return False
    finally:
        os.close(fd)


def scan_all(path, log=print):
    """Comme Synapse : une recherche sur chaque canal (tid 0x80 puis 0x00). Renvoie [(pid, tid)]."""
    out = []
    for tid in (0x80, 0x00):
        log("recherche canal tid=%02x" % tid)
        for pid in scan(path, log=log, tid=tid):
            if pid not in [p for p, _t in out]:
                out.append((pid, tid))
    return out


def unpair(path, pid, log=print, timeout=4.0):
    """Désynchronise un appareil : classe 0, commande 0x42, argument = PID (capture test_4)."""
    fd = os.open(events_node(path), os.O_RDONLY | os.O_NONBLOCK)
    try:
        _cmd(path, 0x42, bytes([pid >> 8, pid & 255]))
        for e in events(fd, timeout):
            log("événement %s" % e.hex())
    finally:
        os.close(fd)
    return pid not in [p for _i, p in paired(path)]


def all_hidraw():
    """Tous les /dev/hidrawN du dongle du tapis (toutes interfaces) : [(chemin, interface)]."""
    from pathlib import Path
    out = []
    for h in sorted(Path("/sys/class/hidraw").iterdir(), key=lambda x: x.name):
        try:
            p = (h / "device").resolve()
            iface = None
            for anc in [p, *p.parents]:
                if iface is None and (anc / "bInterfaceNumber").exists():
                    iface = int((anc / "bInterfaceNumber").read_text().strip(), 16)
                if (anc / "idVendor").exists():
                    if (anc / "idVendor").read_text().strip() == hf.VID and (anc / "idProduct").read_text().strip() == hf.PID:
                        out.append(("/dev/" + h.name, iface))
                    break
        except (OSError, ValueError):
            continue
    return out


def debug(path, seconds=16):
    """Lance une recherche et affiche tout ce qui arrive sur chaque interface du dongle."""
    nodes = all_hidraw()
    print("interfaces :", nodes)
    fds = {}
    for n, i in nodes:
        try:
            fds[os.open(n, os.O_RDONLY | os.O_NONBLOCK)] = (n, i)
        except OSError as e:
            print("ouverture impossible", n, e)
    r = _cmd(path, 0x46, b"\x01", 0x80)
    print("réponse à la commande de recherche :", r[:16].hex())
    end = time.time() + seconds
    while time.time() < end:
        for fd in select.select(list(fds), [], [], 0.3)[0]:
            try:
                d = os.read(fd, 128)
            except BlockingIOError:
                continue
            print("%6.1f s  %s (interface %s)  %d o : %s" % (seconds - (end - time.time()), fds[fd][0], fds[fd][1], len(d), d[:24].hex()))
    print("liste jumelée :", [(i, "%04x" % p) for i, p in paired(path)])


def main(argv):
    path = hf.find_hidraw()
    if not path:
        print("tapis introuvable (hidraw)")
        return 1
    cmd = argv[1] if len(argv) > 1 else "list"
    if cmd == "list":
        for i, p in paired(path):
            print("jumelé", i, "%04x" % p, name(p))
    elif cmd == "scan":
        for p, _t in scan_all(path):
            print("trouvé %04x %s" % (p, name(p)))
    elif cmd == "debug":
        debug(path)
    elif cmd == "unpair":
        print("OK" if unpair(path, int(argv[2], 16)) else "toujours jumelé")
    elif cmd == "pair":
        print("OK" if pair(path, int(argv[2], 16)) else "pas de confirmation")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
