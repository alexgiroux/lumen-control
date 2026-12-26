"""Bannière de l'écran d'accueil du Kraken V4 Pro (fenêtre « Personnaliser la bannière » de Synapse).

Relevé sur captures (test_11, test_12) : le texte est dessiné par l'ordinateur en image 232 x 44 (4 bits, niveaux 0 à 12),
envoyée par les rapports « 0A 0C » (début) et « 0A 0D » (flux : 00 00 + somme des pixels sur 3 octets + pixels),
puis « 17 02 02 IMG POS SENS NUM » + « 17 0d 02 » :
  IMG  = 1 si l'image du casque est affichée (interrupteur « Image »), POS = 0 image en haut, 1 en bas,
  SENS = sens de défilement 1 à 4 (← → ↑ ↓), NUM = image du casque 0 à 7 (ordre de la grille de Synapse).
Changer l'image, la position ou le sens n'envoie que cette commande ; seul le texte (ou sa mise en forme) renvoie l'image."""
import json

import rc_kraken as kr
import rc_kraken_home as kh
import rc_kraken_media as km
import rc_common as rc

WIDTH, HEIGHT = 232, 44
CONFIG = rc.CONFIG_DIR / "banniere.json"
DEFAULT = {"text": "Lumen Control", "font": "", "size": 16, "bold": False, "italic": False,
           "underline": False, "scroll": 0, "image_on": True, "image": 2, "bottom": False}
MAX_LEVEL = 12


def load_config():
    cfg = dict(DEFAULT)
    try:
        cfg.update(json.loads(CONFIG.read_text()))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(cfg))
    except OSError:
        pass


def params(cfg):
    """Les 4 octets qui suivent le mode dans « 17 02 02 »."""
    return bytes([1 if cfg.get("image_on", True) else 0, 1 if cfg.get("bottom") else 0,
                  1 + (int(cfg.get("scroll", 0)) & 3), int(cfg.get("image", 0)) & 7])


def text_image(cfg):
    """Qt : QImage 8 bits (232 x 44) du texte, blanc sur fond noir, aligné à gauche et centré en hauteur."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QFont, QImage, QPainter
    img = QImage(WIDTH, HEIGHT, QImage.Format.Format_Grayscale8)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    f = QFont(cfg.get("font") or QFont().family())
    f.setPixelSize(max(6, int(cfg.get("size", 16))))
    f.setBold(bool(cfg.get("bold")))
    f.setItalic(bool(cfg.get("italic")))
    f.setUnderline(bool(cfg.get("underline")))
    p.setFont(f)
    p.setPen(QColor("#ffffff"))
    p.drawText(2, 0, WIDTH - 2, HEIGHT, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), cfg.get("text", ""))
    p.end()
    return img


def pixels(cfg):
    """Les 5104 octets de l'image (quartet bas = pixel de gauche)."""
    img = text_image(cfg)
    out = bytearray()
    for y in range(HEIGHT):
        vals = [round(img.pixelColor(x, y).red() / 255 * MAX_LEVEL) for x in range(WIDTH)]
        for k in range(0, WIDTH, 2):
            out.append(vals[k] | (vals[k + 1] << 4))
    return bytes(out)


def reports(px, ident=None):
    return km.build_reports(WIDTH, px, ident, height=HEIGHT, cmds=(0x0C, 0x0D))


def signature(cfg):
    """Ce qui change l'image du texte (le reste ne passe que par la commande de mode)."""
    return tuple(cfg.get(k) for k in ("text", "font", "size", "bold", "italic", "underline"))


def send(cfg, path=None, log=None, progress=None, cancel=None, image=True):
    path = path or kr.find_hidraw()
    if not path:
        raise kr.KrakenError("interface du casque introuvable (/dev/hidraw)")
    reps = reports(pixels(cfg)) if image else []
    total = len(reps)

    def _log(n, r, ack):
        if log:
            log(n, r, ack)
        if progress:
            progress(n + 1, total)

    n = km.transfer(reps, path, log=_log, first=40.0, second=15.0, cancel=cancel) if reps else 0
    kr.send([kh._cmd(0x02, bytes([kh.BANNER]) + params(cfg)), kh._cmd(0x0D, [kh.BANNER])], path)
    return n
