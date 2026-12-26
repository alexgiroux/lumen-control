"""Images de fond des diapositives « informations sur le système » du Kraken V4 Pro.

Le boîtier n'affiche rien tant qu'il n'a pas ces images (232 x 64, 4 bits) : Synapse les dessine et les envoie
(commandes 0A 10 / 0A 11, une par diapositive, numéro 0 à 2). Elles portent les noms des données (« CPU », « MEMORY »…)
en bas de chaque moitié, et la date quand elle fait partie de la diapositive ; les chiffres, eux, sont ajoutés par le
boîtier à partir des valeurs envoyées chaque seconde (voir rc_kraken_sysmon)."""
import hashlib
import time

import rc_kraken as kr
import rc_kraken_media as km

WIDTH, HEIGHT = 232, 64
CMDS = (0x10, 0x11)
SLOT = 8  # « 17 8F 08 n » : identifiant de l'image de la diapositive n (relevé sur Synapse)
LABELS = {1: "CPU", 2: "CPU TEMP", 3: "GPU", 4: "GPU TEMP", 5: "MÉMOIRE", 8: "BATT. PC", 9: "CASQUE"}
DATE_PATTERNS = {"mm/dd/yyyy": "%m/%d/%Y", "dd/mm/yyyy": "%d/%m/%Y", "yyyy/mm/dd": "%Y/%m/%d"}


def slide_cells(cfg, i):
    """[(métrique, x gauche, largeur)] des cases d'une diapositive : deux moitiés de 116 px, ou une seule case centrée."""
    slides = (list(cfg.get("slides", [[1, 2], [3, 4], [6, 7]])) + [[0, 0]] * 3)[:3]
    a, b = (list(slides[i]) + [0, 0])[:2]
    if a and b:
        return [(a, 0, WIDTH // 2), (b, WIDTH // 2, WIDTH // 2)]
    m = a or b
    return [(m, 0, WIDTH)] if m else []


def date_text(cfg, now=None):
    return time.strftime(DATE_PATTERNS.get(cfg.get("date", "mm/dd/yyyy"), "%m/%d/%Y"), now or time.localtime())


def slide_items(cfg, i, now=None):
    """Textes à dessiner : [(texte, x gauche, largeur, 'label' | 'date')]. Le temps (7) est dessiné par le boîtier."""
    items = []
    for m, x, w in slide_cells(cfg, i):
        if m == 6:
            items.append((date_text(cfg, now), x, w, "date"))
        elif m in LABELS:
            items.append((LABELS[m], x, w, "label"))
    return items


def render_pixels(items):
    """Dessine les textes (blanc sur fond noir) avec Qt ; renvoie les 7424 octets de pixels (quartet bas = pixel gauche)."""
    from PyQt6.QtCore import QRect, Qt
    from PyQt6.QtGui import QColor, QFont, QImage, QPainter
    img = QImage(WIDTH, HEIGHT, QImage.Format.Format_Grayscale8)
    img.fill(QColor("#000000"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.setPen(QColor("#ffffff"))
    for text, x, w, kind in items:
        f = QFont()
        f.setPixelSize(13 if kind == "label" else 19)
        f.setWeight(QFont.Weight.Medium)
        p.setFont(f)
        rect = QRect(x, 46, w, 16) if kind == "label" else QRect(x, 22, w, 20)
        p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
    p.end()
    bits = img.constBits()
    bits.setsize(img.sizeInBytes())
    data, bpl = bytes(bits), img.bytesPerLine()
    rows = [[km.BACKGROUND + (v * (15 - km.BACKGROUND) + 127) // 255 for v in data[y * bpl:y * bpl + WIDTH]]
            for y in range(HEIGHT)]
    out = bytearray()
    for row in rows:
        for k in range(0, WIDTH, 2):
            out.append((row[k] & 15) | ((row[k + 1] & 15) << 4))
    return bytes(out)


def build(cfg, i, now=None, render=render_pixels):
    """(identifiant, rapports) pour envoyer la diapositive i."""
    pixels = render(slide_items(cfg, i, now))
    ident = hashlib.sha1(pixels).hexdigest()[:20]
    return ident, km.build_reports(WIDTH, pixels, ident, HEIGHT, CMDS, i)


def sync(cfg, path=None, now=None, render=render_pixels, query=km.query_slot, send=km.transfer):
    """Envoie au casque les diapositives dont l'image rangée diffère (identifiant lu par « 17 8F 08 n »).
    Renvoie le nombre d'images envoyées."""
    path = path or kr.find_hidraw()
    if not path:
        raise kr.KrakenError("interface du casque introuvable (/dev/hidraw)")
    sent = 0
    for i in range(3):
        ident, reports = build(cfg, i, now, render)
        if query(path, SLOT, i) == ident:
            continue
        send(reports, path)
        sent += 1
    return sent
