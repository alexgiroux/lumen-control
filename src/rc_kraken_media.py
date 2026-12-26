"""Titre du morceau en cours sur l'écran du Kraken V4 Pro (« informations multimédia » du compteur audio).

Protocole relevé sur Synapse (capture USB, rapports de sortie d'identifiant 0x0A, 64 octets) : le titre n'est pas
envoyé en texte, mais dessiné par l'ordinateur sous forme d'une image 4 bits (20 lignes, largeur W, 16 niveaux de gris,
pixel de gauche dans le quartet bas, fond = 1, texte = jusqu'à 15) :

  0A 0E 00 | 00 00 | W(2) H(2)                 début du transfert
  0A 0F 3B | 00 00 | W(2) H(2) + identifiant   bloc 0 : dimensions + 20 caractères hexadécimaux (identifiant de l'image)
  0A 0F 3B | n(2)  | 59 octets                 blocs 1… : flux « 00 00 | somme(3) | pixels », somme = total des octets
                                               de pixels ; le dernier bloc est plus court (longueur dans l'octet 2)
Le casque accuse chaque rapport sur son canal d'interruption. Synapse encadre l'envoi de deux commandes
« 17 02 05 … » + « 17 0D 05 » (voir rc_kraken_home)."""
import hashlib
import json
import os
import shutil
import subprocess
import time

import rc_kraken as kr

REPORT_ID = 0x0A
HEIGHT = 20
MIN_WIDTH = 232
CHUNK = 59
BACKGROUND = 1


def pack_pixels(rows, width):
    """rows : HEIGHT listes de `width` niveaux 0-15 -> octets (pixel gauche = quartet bas)."""
    if width % 2 or len(rows) != HEIGHT:
        raise kr.KrakenError("image de titre invalide")
    out = bytearray()
    for row in rows:
        if len(row) != width:
            raise kr.KrakenError("image de titre invalide")
        for i in range(0, width, 2):
            out.append((row[i] & 15) | ((row[i + 1] & 15) << 4))
    return bytes(out)


def image_id(pixels):
    return hashlib.sha1(pixels).hexdigest()[:20]


def build_reports(width, pixels, ident=None, height=HEIGHT, cmds=(0x0E, 0x0F), index=0):
    """Rapports de 64 octets à envoyer pour transférer une image 4 bits (titre : commandes 0E/0F, 20 lignes ;
    diapositive d'informations système : 10/11, 64 lignes, `index` = numéro de la diapositive)."""
    if len(pixels) != width * height // 2:
        raise kr.KrakenError("taille d'image inattendue")
    ident = (ident or image_id(pixels)).encode("ascii")[:20].ljust(20, b"0")
    dims = width.to_bytes(2, "big") + height.to_bytes(2, "big")

    def rep(cmd, length, seq, data):
        r = bytes([REPORT_ID, cmd, length]) + seq.to_bytes(2, "big") + data
        return r + bytes(64 - len(r))

    out = [bytes([REPORT_ID, cmds[0], 0x00, index, 0]) + dims + bytes(55)]
    out.append(rep(cmds[1], CHUNK, 0, dims + ident))
    stream = b"\x00\x00" + sum(pixels).to_bytes(3, "big") + pixels
    for n, i in enumerate(range(0, len(stream), CHUNK), 1):
        part = stream[i:i + CHUNK]
        out.append(rep(cmds[1], len(part), n, part))
    return out


def text_width_for(text_px):
    w = max(MIN_WIDTH, int(text_px) + 16)
    return w + (w % 2)


def render_text(text):
    """Dessine « text » (blanc sur fond noir, centré) avec Qt ; renvoie (largeur, octets de pixels)."""
    from PyQt6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter
    from PyQt6.QtCore import Qt
    font = QFont()
    font.setPixelSize(15)
    font.setBold(True)
    tw = QFontMetrics(font).horizontalAdvance(text)
    width = text_width_for(tw)
    img = QImage(width, HEIGHT, QImage.Format.Format_Grayscale8)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    p.setFont(font)
    p.setPen(QColor("#ffffff"))
    p.drawText(0, 0, width, HEIGHT, int(Qt.AlignmentFlag.AlignCenter), text)
    p.end()
    bits = img.constBits()
    bits.setsize(img.sizeInBytes())
    data, bpl = bytes(bits), img.bytesPerLine()
    rows = [[BACKGROUND + (v * (15 - BACKGROUND) + 127) // 255 for v in data[y * bpl:y * bpl + width]]
            for y in range(HEIGHT)]
    return width, pack_pixels(rows, width)


def _busctl(*args, timeout=2):
    try:
        r = subprocess.run(["busctl", "--user", *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def current_track():
    """(titre, artiste) du lecteur MPRIS en lecture, ou None. Passe par busctl (systemd), sans dépendance."""
    if not shutil.which("busctl"):
        return None
    names = [ln.split()[0] for ln in _busctl("list", "--no-legend").splitlines()
             if ln.startswith("org.mpris.MediaPlayer2.")]
    best = None
    for name in names:
        status = _busctl("get-property", name, "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player",
                         "PlaybackStatus")
        meta = _busctl("--json=short", "get-property", name, "/org/mpris/MediaPlayer2",
                       "org.mpris.MediaPlayer2.Player", "Metadata")
        try:
            data = json.loads(meta)["data"]
            title = data.get("xesam:title", {}).get("data", "")
            artist = data.get("xesam:artist", {}).get("data", [])
        except (ValueError, KeyError, AttributeError, TypeError):
            continue
        if isinstance(artist, str):
            artist = [artist]
        if not title:
            continue
        found = (str(title), ", ".join(str(a) for a in artist))
        if "Playing" in status:
            return found
        best = best or found
    return best


def track_text(track):
    if not track:
        return ""
    title, artist = track
    return f"{title} - {artist}" if artist else title


def _wait_ack(fd, cmd, timeout, select, clock):
    """Attend l'accusé « 0A cmd … » du casque (les autres rapports, comme les sondes « 02 02 60 », sont ignorés)."""
    end = clock() + timeout
    while True:
        left = end - clock()
        if left <= 0:
            return None
        ready, _, _ = select([fd], [], [], left)
        if not ready:
            return None
        try:
            data = os.read(fd, 64)
        except OSError:
            return None
        if len(data) >= 3 and data[0] == REPORT_ID and data[1] == cmd:
            return data


def transfer(reports, path=None, opener=None, select=None, clock=time.monotonic, log=None, first=3.0, second=1.0, cancel=None):
    """Écrit les rapports un par un en attendant l'accusé de chacun (le casque met environ 0,8 s à répondre au premier)."""
    path = path or kr.find_hidraw()
    if not path:
        raise kr.KrakenError("interface du casque introuvable (/dev/hidraw)")
    opener = opener or (lambda p: os.open(p, os.O_RDWR | os.O_NONBLOCK))
    if select is None:
        import select as _s
        select = _s.select
    try:
        fd = opener(path)
    except OSError as e:
        raise kr.KrakenError("impossible d'ouvrir %s : %s" % (path, e))
    acks = 0
    try:
        for n, r in enumerate(reports):
            if cancel and cancel():
                raise kr.KrakenError("transfert annulé")
            try:
                os.write(fd, r)
            except OSError as e:
                raise kr.KrakenError("écriture refusée : %s" % e)
            ack = _wait_ack(fd, r[1], first if n == 0 else (second if n == 1 else 1.0), select, clock)
            if log:
                log(n, r, ack)
            if ack:
                acks += 1
            elif n == 0:
                raise kr.KrakenError("le casque n'a pas répondu au début du transfert de l'image")
    finally:
        os.close(fd)
    if acks < len(reports):
        raise kr.KrakenError("image incomplète : %d accusés sur %d" % (acks, len(reports)))
    return acks


def send_text(text, path=None, opener=None, select=None, clock=time.monotonic, log=None, image=None):
    """Envoie le titre (image) au casque. Renvoie le nombre d'accusés reçus."""
    if image:
        width, pixels, ident = image
    else:
        width, pixels = render_text(text) if text else render_text(" ")
        ident = None
    return transfer(build_reports(width, pixels, ident), path, opener, select, clock, log)


def query_slot(path, slot, index=0, timeout=1.0, select=None):
    """Identifiant de l'image rangée par le casque (« 17 8F slot index » -> « slot index <20 caractères> »)."""
    import rc_kraken_home as kh
    if select is None:
        import select as _s
        select = _s.select
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    try:
        os.write(fd, kh._cmd(0x8F, [slot, index]))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            ready, _, _ = select([fd], [], [], max(0.0, end - time.monotonic()))
            if not ready:
                break
            try:
                d = os.read(fd, 64)
            except OSError:
                break
            if len(d) >= 12 and d[7] == 0x17 and d[8] == 0x8F and d[9] == slot and d[10] == index:
                return d[11:31].rstrip(b"\0").decode("ascii", "replace")
    finally:
        os.close(fd)
    return None
