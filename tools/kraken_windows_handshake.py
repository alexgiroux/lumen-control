#!/usr/bin/env python3
"""Envoie au Kraken V4 Pro la poignée de main que Windows lui envoie au branchement (relevée sur une capture Windows) :
lecture du rapport 0x31, puis pour i = 0..8 : écriture 0x32 [i] + lecture 0x33, puis écriture 0x36 [01] et 0x35, puis 0x36 [00] et 0x35 (…90 fe d5).
Ce sont des « feature reports » de l'interface 4 (la même que celle des commandes de l'écran)."""
import fcntl
import os
import sys

import rc_kraken as kr


def sfeature(fd, data):
    buf = bytearray(data)
    return fcntl.ioctl(fd, 0xC0004806 | (len(buf) << 16), buf)


def gfeature(fd, rid, n):
    buf = bytearray([rid]) + bytearray(n - 1)
    fcntl.ioctl(fd, 0xC0004807 | (n << 16), buf)
    return bytes(buf)


def main():
    path = kr.find_hidraw()
    if not path:
        print("interface du casque introuvable")
        return 1
    fd = os.open(path, os.O_RDWR)
    try:
        print("31 ->", gfeature(fd, 0x31, 23).hex())
        for i in range(9):
            sfeature(fd, bytes([0x32, i, 0]))
            print("33 ->", gfeature(fd, 0x33, 29).hex())
        sfeature(fd, bytes([0x36, 0x01]))
        sfeature(fd, bytes([0x35, 0x01, 0, 0, 0x08, 0, 0, 0, 0, 0]))
        # fin de la poignée de main relevée sur Windows (capture du 2 déc.) : 36 00 puis 35 avec 90 fe d5
        sfeature(fd, bytes([0x36, 0x00]))
        sfeature(fd, bytes([0x35, 0x01, 0, 0, 0x08, 0, 0, 0x90, 0xFE, 0xD5]))
        print("Poignée de main envoyée sur", path)
    except OSError as e:
        print("Erreur :", e)
        return 1
    finally:
        os.close(fd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
