"""Aperçus des images / animations du casque, découpés dans une capture d'écran de la fenêtre « Personnaliser
l'image » (ou « l'animation ») de Synapse que la personne possède. Aucune image de Razer n'est fournie avec
l'application : chacun fabrique ses aperçus à partir de sa propre capture.

detect_tiles() est écrit en Python pur (entrée : niveaux de gris, octets) pour être testé sans interface."""
STEP = 2


def _runs(flags, min_len, max_gap):
    """Séquences de True (trous de max_gap tolérés) de longueur >= min_len : [(début, fin_exclue)]."""
    out, start, last = [], None, None
    for i, f in enumerate(flags):
        if f:
            if start is None:
                start = i
            last = i
        elif start is not None and i - last > max_gap:
            if last - start + 1 >= min_len:
                out.append((start, last + 1))
            start = None
    if start is not None and last - start + 1 >= min_len:
        out.append((start, last + 1))
    return out


def _grid_rows(bands):
    """Plus longue suite de bandes de même hauteur et de pas régulier (les rangées de la grille)."""
    best = []
    for i, (a0, a1) in enumerate(bands):
        h = a1 - a0
        for j in range(i + 1, len(bands)):
            b0, b1 = bands[j]
            if abs((b1 - b0) - h) > 6 * 1:
                continue
            pitch, chain = b0 - a0, [bands[i], bands[j]]
            if pitch > 3 * h:
                continue
            while True:
                nxt = [x for x in bands if abs(x[0] - (chain[-1][0] + pitch)) <= 4 and abs((x[1] - x[0]) - h) <= 6]
                if not nxt:
                    break
                chain.append(nxt[0])
            if len(chain) > len(best):
                best = chain
    return best


def detect_tiles(w, h, gray):
    """Rectangles (x, y, largeur, hauteur) des vignettes, dans l'ordre de lecture. gray : w*h octets."""
    sw, sh = w // STEP, h // STEP
    rows = [gray[(y * STEP) * w:(y * STEP) * w + sw * STEP:STEP] for y in range(sh)]
    hist = [0] * 256
    for r in rows[::3]:
        for v in r[::3]:
            hist[v] += 1
    bg = max(range(256), key=lambda v: hist[v])
    mask = [[abs(v - bg) > 18 for v in r] for r in rows]
    prof = [sum(r) for r in mask]
    bands = _runs([c >= 0.12 * sw for c in prof], 14, 2)
    cand = _grid_rows(bands)
    if not cand:
        return []
    total = [0] * sw
    for y0, y1 in cand:
        for y in range(y0, y1):
            row = mask[y]
            for x in range(sw):
                if row[x]:
                    total[x] += 1
    best = []
    for gap in (3, 6, 10):
        runs = _runs([c > 0 for c in total], 20, gap)
        if len(runs) >= 2:
            best = runs
            break
    if not best:
        best = _runs([c > 0 for c in total], 20, 3)
    tiles = []
    for y0, y1 in cand:
        for x0, x1 in best:
            tiles.append((x0 * STEP, y0 * STEP, (x1 - x0) * STEP, (y1 - y0) * STEP))
    if not tiles:
        return []
    # on ne garde que les vignettes entières (la dernière rangée est souvent coupée par le défilement)
    ref_h = max(t[3] for t in tiles)
    tiles = [t for t in tiles if t[3] >= 0.9 * ref_h]
    return sorted(tiles, key=lambda t: (round(t[1] / max(ref_h, 1)), t[0]))


def crop_all(image, tiles, kind, first, folder):
    """Enregistre chaque vignette (QImage) en PNG : folder/<kind>-<numéro>.png ; renvoie les numéros écrits."""
    from pathlib import Path
    from PyQt6.QtCore import QRect
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    done = []
    for k, (x, y, w, h) in enumerate(tiles):
        n = first + k
        pad = 3                                  # on retire le liseré de sélection / de survol
        part = image.copy(QRect(x + pad, y + pad, max(1, w - 2 * pad), max(1, h - 2 * pad)))
        if part.save(str(folder / ("%s-%d.png" % (kind, n)))):
            done.append(n)
    return done


def detect_in_image(image):
    """Même détection sur une QImage."""
    from PyQt6.QtGui import QImage
    g = image.convertToFormat(QImage.Format.Format_Grayscale8)
    w, h, bpl = g.width(), g.height(), g.bytesPerLine()
    raw = bytes(g.constBits().asarray(bpl * h))
    gray = raw if bpl == w else b"".join(raw[y * bpl:y * bpl + w] for y in range(h))
    return detect_tiles(w, h, gray)
