"""Envoi d'une émoticône au casque (écran d'accueil « Émoticône » du Kraken V4 Pro), même protocole que Synapse
(relevé sur capture, test_8) :

  « 17 02 04 » + « 17 0d 04 »   choix du mode émoticône (sans numéro : l'émoticône n'est pas dans le casque)
  « 0A 04 00 01 NF CC CC »      début : NF = nombre d'images (1), CC CC = nombre de rapports qui suivent
                                (le casque met environ 6 s à répondre : il efface l'ancienne émoticône)
  « 0A 05 3B 00 00 NF 00 00 21 » + identifiant de 20 caractères : rapport 0
  « 0A 05 LL SS SS données »    flux : 450 octets à zéro, somme des pixels (3 octets), puis l'image 232 x 64
                                en 4 bits par pixel (quartet bas = pixel de gauche, fond = niveau 1)
  « 17 02 04 » + « 17 0d 04 »   à nouveau le mode, pour afficher

L'émoticône est un dessin de 8 x 8 cases agrandi sept fois (56 x 56 pixels) en x 100, y 4 de l'image.
Sans Qt : python3 rc_kraken_emojisend.py NUMERO"""
import base64
import hashlib
import sys
import zlib

import rc_kraken as kr
import rc_kraken_emotes as data
import rc_kraken_home as kh
import rc_kraken_media as km

WIDTH, HEIGHT = 232, 64
X0, Y0, SCALE = 100, 4, 7
PREFIX = 450
CHUNK = 59
BACKGROUND = 1


def count():
    return len(data.EMOJIS)


def art(index):
    """Les 64 niveaux (1 à 15) de l'émoticône, ligne par ligne."""
    return [int(c, 16) for c in data.EMOJIS[index][1]]


def _image(window):
    """Image 232 x 64 (4 bits) à partir d'une fenêtre de 56 x 56 niveaux, rangée ligne par ligne."""
    rows = []
    for y in range(HEIGHT):
        row = [BACKGROUND] * WIDTH
        if 0 <= y - Y0 < 56:
            row[X0:X0 + 56] = window[(y - Y0) * 56:(y - Y0 + 1) * 56]
        rows.append(row)
    out = bytearray()
    for row in rows:
        for k in range(0, WIDTH, 2):
            out.append((row[k] & 15) | ((row[k + 1] & 15) << 4))
    return bytes(out)


def _static_window(index):
    cells = art(index)
    return [cells[(y // SCALE) * 8 + x // SCALE] for y in range(56) for x in range(56)]


def pixels(index):
    """Les 7424 octets de l'image 232 x 64 de l'émoticône fixe (quartet bas = pixel de gauche)."""
    return _image(_static_window(index))


def animation(index):
    """(paramètre, [image 232 x 64, ...]) si l'émoticône a une animation connue, sinon None."""
    entry = data.ANIMATIONS.get(data.EMOJIS[index][0])
    if not entry:
        return None
    param, n, blob = entry
    raw = zlib.decompress(base64.b64decode(blob))
    frames = [raw[f * 7424:(f + 1) * 7424] for f in range(n)]
    return param, frames


def image_id(index):
    return hashlib.sha1(("emoji%d" % index).encode()).hexdigest()[:20]


def build_reports(index, ident=None, animate=True):
    anim_ = animation(index) if animate else None
    if anim_:
        param, frames = anim_
    else:
        param, frames = 0x21, [pixels(index)]
    px = b"".join(frames)
    stream = bytes(PREFIX) + sum(px).to_bytes(3, "big") + px
    parts = [stream[i:i + CHUNK] for i in range(0, len(stream), CHUNK)]
    ident = (ident or image_id(index)).encode("ascii")[:20].ljust(20, b"0")
    total = len(parts) + 1

    def rep(cmd, length, seq, body):
        r = bytes([km.REPORT_ID, cmd, length]) + seq.to_bytes(2, "big") + body
        return r + bytes(64 - len(r))

    nf = len(frames)
    out = [bytes([km.REPORT_ID, 0x04, 0x00, 0x01, nf, total >> 8, total & 255]) + bytes(57),
           rep(0x05, CHUNK, 0, bytes([nf, 0, 0, param]) + ident)]
    for n, part in enumerate(parts, 1):
        out.append(rep(0x05, len(part), n, part))
    return out


def send(index, path=None, log=None, progress=None, cancel=None):
    """Choisit le mode, envoie l'image de l'émoticône, puis affiche. Renvoie le nombre d'accusés de l'image."""
    if not 0 <= index < count():
        raise kr.KrakenError("émoticône inconnue")
    path = path or kr.find_hidraw()
    if not path:
        raise kr.KrakenError("interface du casque introuvable (/dev/hidraw)")
    kh.set_home(kh.EMOJI, 0, path)
    reports = build_reports(index)
    total = len(reports)

    def _log(n, r, ack):
        if log:
            log(n, r, ack)
        if progress:
            progress(n + 1, total)

    n = km.transfer(reports, path, log=_log, first=40.0, second=15.0, cancel=cancel)
    kh.set_home(kh.EMOJI, 0, path)
    return n


if __name__ == "__main__":
    i = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    print("émoticône %d : %s" % (i, data.EMOJIS[i][0]))
    print("accusés :", send(i, log=lambda n, r, ack: print("  rapport %d %s" % (n, "ok" if ack else "SANS ACCUSÉ"))
                        if (n < 3 or not ack) else None))
