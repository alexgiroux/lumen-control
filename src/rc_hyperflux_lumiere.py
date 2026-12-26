"""Essai : éclairage du tapis HyperFlux V2 comme Synapse (relevé sur capture « tes.pcapng »).

Synapse n'envoie pas d'effet au tapis : il lui envoie en continu des images de 6 lignes x 22 diodes
(rapport « 0F 03 00 00 LIGNE 00 15 » + 22 couleurs RVB, 90 octets, une requête SET_REPORT par ligne, environ 20 images
par seconde). Cet essai envoie une couleur unie pendant quelques secondes.

  python3 rc_hyperflux_lumiere.py ROUGE VERT BLEU [SECONDES]     ex. : python3 rc_hyperflux_lumiere.py 255 0 0 10
"""
import sys
import time

import rc_hyperflux as hf

ROWS, COLS = 6, 22
CLS_LIGHT, CMD_FRAME = 0x0F, 0x03


def row_report(row, colors, tid=0x1F):
    """Rapport d'une ligne : `colors` = 22 triplets (r, v, b)."""
    args = bytes([0, 0, row, 0, COLS - 1]) + b"".join(bytes(c) for c in colors[:COLS])
    return hf.build_report(CLS_LIGHT, CMD_FRAME, args, tid)


def frame_reports(colors_by_row, tid=0x1F):
    return [row_report(r, colors_by_row[r], tid) for r in range(ROWS)]


def solid(rgb):
    return [[tuple(rgb)] * COLS for _ in range(ROWS)]


def main(argv):
    if len(argv) < 4:
        print(__doc__)
        return 1
    rgb = tuple(max(0, min(255, int(v))) for v in argv[1:4])
    secs = float(argv[4]) if len(argv) > 4 else 8.0
    path = hf.find_hidraw()
    print("hidraw :", path or "introuvable")
    if not path:
        return 1
    end = time.monotonic() + secs
    n = 0
    while time.monotonic() < end:
        for rep in frame_reports(solid(rgb)):
            r = hf.exchange(path, rep)
            if n == 0:
                print("première réponse :", r[:12].hex(" "))
            n += 1
    print("rapports envoyés :", n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
