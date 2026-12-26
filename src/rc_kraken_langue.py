#!/usr/bin/env python3
"""Langue de l'écran OLED du Razer Kraken V4 Pro.

Le casque ne contient pas les textes de son écran sous forme de texte : Synapse lui envoie, à chaque changement
de langue, une grande image (256 px de large, 4 bits par pixel, 1 736 704 octets) où tous les libellés sont déjà
dessinés. Ce module renvoie cette image, avec le même protocole que Synapse (relevé par capture USB) :

  1. « 02 00 60 00 00 00 00 17 85 »                      début d'envoi de langue (accusé identique)
  2. « 0a 02 00 01 72 fc 00 1a 80 … »                    en-tête : nombre de paquets (0x72fc) et taille (en blocs de 256)
  3. paquets « 0a 03 LL SSSS données » (59 octets par paquet), attendre l'accusé « 0a 83 02 SSSS » à chaque fois
  4. « 02 00 60 00 00 00 01 17 05 NN »                    applique la langue (NN = 1 : pack non anglais, 0 : anglais)

Un envoi dure environ 5 minutes. Si on l'interrompt, l'écran garde une image partielle : il suffit de relancer
l'envoi (ou de revenir à l'anglais d'origine : « python3 rc_kraken_langue.py anglais »).

  python3 rc_kraken_langue.py francais     envoie la traduction française
  python3 rc_kraken_langue.py anglais      remet l'anglais d'origine (image relevée sur le casque)
  python3 rc_kraken_langue.py envoyer FICHIER.bin [INDEX]
"""
import os
import sys
import time
from pathlib import Path

import rc_extras
import rc_kraken as kr

CHUNK = 59                      # octets d'image par paquet
ATLAS_SIZE = 1736704            # 6784 blocs de 256 octets
HEADER_PREFIX = bytes([0x0A, 0x02, 0x00, 0x01])
DATA_DIR = rc_extras.DIR / "langue"
FILES = {"francais": "atlas_fr.bin", "anglais": "atlas_en.bin", "chinois": "atlas_zh.bin", "zh": "atlas_zh.bin"}
INDEX = {"francais": 1, "anglais": 0, "chinois": 1, "zh": 1}


def packet_count(size):
    return (size + CHUNK - 1) // CHUNK


def cmd_start():
    """« 00 17 85 » derrière l'en-tête habituel (classe 0x17, sans somme de contrôle)."""
    return kr._frame(bytes([0x00, 0x17, 0x85]), False)


def cmd_apply(index):
    return kr._frame(bytes([0x01, 0x17, 0x05, index & 0xFF]), False)


def report_header(size):
    n = packet_count(size)
    blocks = size // 256
    out = bytearray(HEADER_PREFIX) + bytes([(n >> 8) & 0xFF, n & 0xFF,
                                            (blocks >> 16) & 0xFF, (blocks >> 8) & 0xFF, blocks & 0xFF])
    return bytes(out) + bytes(64 - len(out))


def report_data(seq, chunk):
    out = bytearray([0x0A, 0x03, len(chunk), (seq >> 8) & 0xFF, seq & 0xFF]) + bytearray(chunk)
    return bytes(out) + bytes(64 - len(out))


def check_atlas(data):
    if len(data) != ATLAS_SIZE:
        raise kr.KrakenError("image de langue de %d octets (%d attendus)" % (len(data), ATLAS_SIZE))
    return data


class _Link:
    """Écriture/lecture sur le hidraw du casque, avec attente d'accusés précis."""

    def __init__(self, path, opener=None, select=None, clock=None):
        self.path = path or kr.find_hidraw()
        if not self.path:
            raise kr.KrakenError("interface du casque introuvable (/dev/hidraw) : casque éteint, ou pris par la machine virtuelle ?")
        opener = opener or (lambda p: os.open(p, os.O_RDWR | os.O_NONBLOCK))
        try:
            self.fd = opener(self.path)
        except PermissionError:
            raise kr.KrakenError("accès refusé à %s (règle udev du casque manquante : relance l'installateur)" % self.path)
        except OSError as e:
            raise kr.KrakenError("impossible d'ouvrir %s : %s" % (self.path, e))
        if select is None:
            import select as _s
            select = _s.select
        self.select = select
        self.clock = clock or time.monotonic
        self.drain()

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass

    def drain(self):
        while True:
            r, _, _ = self.select([self.fd], [], [], 0)
            if not r:
                return
            try:
                if not os.read(self.fd, 64):
                    return
            except OSError:
                return

    def write(self, report):
        try:
            os.write(self.fd, report)
        except OSError as e:
            raise kr.KrakenError("écriture refusée : %s" % e)

    def wait(self, match, timeout):
        """Lit jusqu'à un rapport dont les premiers octets valent `match` ; None au bout du délai."""
        end = self.clock() + timeout
        while True:
            left = end - self.clock()
            if left <= 0:
                return None
            r, _, _ = self.select([self.fd], [], [], left)
            if not r:
                return None
            try:
                data = os.read(self.fd, 64)
            except OSError:
                continue
            if data[:len(match)] == match:
                return data

    def exchange(self, report, match, timeout, tries=3):
        for _ in range(tries):
            self.write(report)
            if self.wait(match, timeout) is not None:
                return True
        return False


def upload(atlas, index, path=None, progress=None, opener=None, select=None, clock=None):
    """Envoie une image de langue au casque. progress(fait, total, texte) est appelé régulièrement."""
    check_atlas(atlas)
    link = _Link(path, opener, select, clock)
    total = packet_count(len(atlas))
    say = progress or (lambda *a: None)
    try:
        say(0, total, "Préparation de l'écran…")
        if not link.exchange(cmd_start(), bytes([0x02, 0x02, 0x60, 0, 0, 0, 0x00, 0x17, 0x85]), 2.0):
            raise kr.KrakenError("le casque n'a pas accepté le début de l'envoi")
        hdr = report_header(len(atlas))
        say(0, total, "Effacement de la langue précédente (environ 10 secondes)…")
        if not link.exchange(hdr, bytes([0x0A, 0x82, 0x02]) + hdr[3:9], 30.0, tries=1):
            raise kr.KrakenError("le casque n'a pas répondu à l'en-tête de la langue")
        for seq in range(total):
            chunk = atlas[seq * CHUNK:(seq + 1) * CHUNK]
            match = bytes([0x0A, 0x83, 0x02, (seq >> 8) & 0xFF, seq & 0xFF])
            if not link.exchange(report_data(seq, chunk), match, 1.5):
                raise kr.KrakenError("le casque a cessé de répondre au paquet %d sur %d" % (seq, total))
            if seq % 200 == 0 or seq == total - 1:
                say(seq + 1, total, "Envoi de la langue : %d %%" % ((seq + 1) * 100 // total))
        say(total, total, "Application de la langue…")
        link.exchange(cmd_apply(index), bytes([0x02, 0x02, 0x60, 0, 0, 0]) + bytes([0x00, 0x17, 0x05]), 3.0, tries=2)
    finally:
        link.close()
    return total


NO_ATLAS = {"my"}               # birman : aucune police capable de le dessiner correctement -> pas proposé


def available_codes():
    """Codes de langue (catalogue de l'appli) pour lesquels une image existe."""
    out = []
    for f in sorted((DATA_DIR / "atlases").glob("*.bin.xz")):
        c = f.name[:-7]
        if c not in NO_ATLAS:
            out.append(c)
    return out


def index_for(name):
    return 0 if name in ("en", "anglais") else INDEX.get(name, 1)


def load_named(name):
    if name not in FILES:                                   # code de langue : image générée (lzma)
        code = {"fr": "francais", "en": "anglais"}.get(name, name)
        if code in FILES:
            name = code
        else:
            import lzma
            q = DATA_DIR / "atlases" / (name + ".bin.xz")
            if name in NO_ATLAS or not q.is_file():
                raise kr.KrakenError("image de langue introuvable : %s" % q)
            return check_atlas(lzma.decompress(q.read_bytes()))
    p = DATA_DIR / FILES[name]
    if not p.is_file():                                     # image brute absente (non distribuée) : image générée
        import lzma
        code = {"francais": "fr", "anglais": "en", "chinois": "zh"}.get(name, name)
        q = DATA_DIR / "atlases" / (code + ".bin.xz")
        if q.is_file():
            return check_atlas(lzma.decompress(q.read_bytes()))
        raise kr.KrakenError("fichier de langue introuvable : %s" % p)
    return p.read_bytes()


def _main(argv):
    if len(argv) < 2 or (argv[1] != "envoyer" and argv[1] not in FILES and argv[1] not in available_codes()):
        print(__doc__)
        return 2
    try:
        if argv[1] == "envoyer":
            if len(argv) < 3:
                print(__doc__)
                return 2
            data = Path(argv[2]).read_bytes()
            index = int(argv[3]) if len(argv) > 3 else 1
        else:
            data = load_named(argv[1])
            index = index_for(argv[1])

        def show(done, total, text):
            sys.stdout.write("\r%-60s" % text)
            sys.stdout.flush()
        print("Ne touche pas au casque pendant l'envoi (environ 5 minutes).")
        upload(data, index, progress=show)
        print("\nTerminé.")
        return 0
    except (kr.KrakenError, OSError, ValueError) as e:
        print("\nErreur :", e)
        return 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
