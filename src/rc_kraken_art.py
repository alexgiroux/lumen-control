"""Aperçus « d'inspiration » pour les modèles d'image et d'animation de l'écran d'accueil du Kraken V4 Pro.
Dessins originaux, en noir et blanc comme l'écran du casque (ce ne sont pas les images de Razer). Chaque modèle
a un style proche de celui de Synapse : mur de texte, mot espacé, tourbillons, cadre d'arcade, motifs rigolos,
circuit imprimé, rayons, chevrons, vagues, alvéoles ; animations : espace, glitch, bruit, motif sombre."""
import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainterPath, QPen, QPolygonF

WHITE, LIGHT, MID, DARK = QColor("#f2f2f2"), QColor("#c8c8c8"), QColor("#808080"), QColor("#303030")


def _pen(p, color=WHITE, width=1.5):
    p.setPen(QPen(color, width))
    p.setBrush(Qt.BrushStyle.NoBrush)


def _fill(p, color=WHITE):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)


def _font(p, px, bold=True):
    f = QFont(p.font())
    f.setPixelSize(px)
    f.setBold(bold)
    p.setFont(f)


def _word(p, w, h, text, px, color=WHITE, dy=0):
    _font(p, px)
    p.setPen(color)
    p.drawText(QRectF(0, dy, w, h), Qt.AlignmentFlag.AlignCenter, text)


def emblem(p, cx, cy, r, color=WHITE):
    """Petit emblème maison : hexagone et triangle (pas le logo de Razer)."""
    _pen(p, color, max(1.0, r / 7))
    pts = [QPointF(cx + r * math.cos(math.radians(60 * k + 30)), cy + r * math.sin(math.radians(60 * k + 30)))
           for k in range(6)]
    p.drawPolygon(QPolygonF(pts))
    tri = [QPointF(cx, cy - r * 0.55), QPointF(cx + r * 0.5, cy + r * 0.38), QPointF(cx - r * 0.5, cy + r * 0.38)]
    p.drawPolygon(QPolygonF(tri))


def _wave(p, w, y, amp, phase, step=4):
    path = QPainterPath(QPointF(0, y))
    x = 0
    while x <= w:
        path.lineTo(x, y + amp * math.sin(x / 18.0 + phase))
        x += step
    p.drawPath(path)


def draw_image(p, i, w, h):
    rnd = random.Random(100 + i)
    if i == 0:                                   # mur de texte
        _font(p, int(h * 0.5))
        p.setPen(WHITE)
        for r in range(3):
            p.drawText(QPointF(-30 + 46 * r, h * (0.38 + 0.33 * r)), "FOR PLAYERS BY PLAYERS FOR PLAYERS ")
    elif i == 1:                                 # mot espacé, cadre fin
        _pen(p, DARK, 1)
        p.drawRect(QRectF(3, 3, w - 6, h - 6))
        _word(p, w, h, "G  A  M  E  R", int(h * 0.42))
    elif i == 2:                                 # tourbillons
        _pen(p, LIGHT, 1.6)
        for _ in range(14):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h)
            s = rnd.uniform(14, 30)
            path = QPainterPath(QPointF(x, y))
            path.cubicTo(x + s, y - s, x + s * 1.5, y + s * 0.6, x + s * 0.2, y + s)
            path.cubicTo(x - s * 0.6, y + s * 1.3, x - s, y + s * 0.2, x, y)
            p.drawPath(path)
    elif i == 3:                                 # cadre d'arcade
        _pen(p, WHITE, 1.5)
        p.drawRoundedRect(QRectF(6, 6, w * 0.13, h - 12), 3, 3)
        p.drawRoundedRect(QRectF(w - 6 - w * 0.13, 6, w * 0.13, h - 12), 3, 3)
        p.drawRect(QRectF(w * 0.24, h * 0.2, w * 0.52, h * 0.6))
        _word(p, w, h, "P L A Y", int(h * 0.4))
        _fill(p, MID)
        for x in range(int(w * 0.2), int(w * 0.8), 9):
            p.drawEllipse(QPointF(x, 5), 1.2, 1.2)
            p.drawEllipse(QPointF(x, h - 5), 1.2, 1.2)
    elif i == 4:                                 # bestioles en gribouillis
        _pen(p, LIGHT, 1.3)
        for row in range(3):
            for col in range(7):
                cx = col * w / 6.0 + (10 if row % 2 else 0) - 4
                cy = row * h / 2.4 + 6
                r = rnd.uniform(6, 9)
                p.drawEllipse(QPointF(cx, cy), r, r * 0.85)
                _fill(p, WHITE)
                p.drawEllipse(QPointF(cx - r * 0.3, cy - r * 0.15), 1.2, 1.2)
                p.drawEllipse(QPointF(cx + r * 0.3, cy - r * 0.15), 1.2, 1.2)
                _pen(p, LIGHT, 1.3)
                p.drawArc(QRectF(cx - r * 0.4, cy, r * 0.8, r * 0.5), 200 * 16, 140 * 16)
    elif i == 5:                                 # circuit imprimé
        _pen(p, LIGHT, 1.2)
        for k in range(5):
            y = h * (0.15 + 0.17 * k)
            p.drawLine(QPointF(0, y), QPointF(w * 0.3, y))
            p.drawLine(QPointF(w * 0.3, y), QPointF(w * 0.38, y + (h * 0.07 if k % 2 else -h * 0.07)))
            p.drawLine(QPointF(w * 0.62, y), QPointF(w, y))
        p.fillRect(QRectF(w * 0.36, 3, w * 0.28, h - 6), QColor("#bdbdbd"))
        p.fillRect(QRectF(w * 0.40, 8, w * 0.20, h - 16), QColor("#202020"))
        emblem(p, w / 2, h / 2, h * 0.28)
        _fill(p, WHITE)
        for k in range(4):
            p.drawRect(QRectF(w * 0.78 + k * 9, h * 0.25, 6, 5))
            p.drawRect(QRectF(w * 0.78 + k * 9, h * 0.6, 6, 5))
    elif i == 6:                                 # rayons
        _pen(p, LIGHT, 1.0)
        for k in range(46):
            a = k * 2 * math.pi / 46
            r1, r2 = rnd.uniform(h * 0.4, h * 0.7), rnd.uniform(w * 0.3, w * 0.6)
            p.drawLine(QPointF(w / 2 + r1 * math.cos(a) * 1.4, h / 2 + r1 * math.sin(a)),
                       QPointF(w / 2 + r2 * math.cos(a), h / 2 + r2 * math.sin(a) * 0.9))
        _fill(p, QColor("#000000"))
        p.drawEllipse(QPointF(w / 2, h / 2), h * 0.36, h * 0.36)
        emblem(p, w / 2, h / 2, h * 0.3)
    elif i == 7:                                 # chevrons
        _pen(p, WHITE, 2.4)
        for k in range(3):
            x = 10 + k * 14
            p.drawPolyline(QPolygonF([QPointF(x, 4), QPointF(x + 14, h / 2), QPointF(x, h - 4)]))
            x2 = w - 10 - k * 14
            p.drawPolyline(QPolygonF([QPointF(x2, 4), QPointF(x2 - 14, h / 2), QPointF(x2, h - 4)]))
        emblem(p, w / 2, h / 2, h * 0.3)
    elif i == 8:                                 # vagues
        _pen(p, LIGHT, 1.0)
        for k in range(9):
            _wave(p, w, h * (0.1 + 0.1 * k), h * 0.12, k * 0.35)
        emblem(p, w / 2, h / 2, h * 0.3)
    else:                                        # alvéoles
        _pen(p, LIGHT, 1.2)
        r = 8.0
        for row in range(-1, int(h / (r * 1.5)) + 2):
            for col in range(-1, int(w / (r * 1.8)) + 2):
                cx = col * r * 1.8 + (r * 0.9 if row % 2 else 0)
                cy = row * r * 1.5
                p.drawPolygon(QPolygonF([QPointF(cx + r * math.cos(math.radians(60 * k + 30)),
                                                 cy + r * math.sin(math.radians(60 * k + 30))) for k in range(6)]))


def draw_animation(p, i, w, h):
    rnd = random.Random(200 + i)
    if i == 0:                                   # espace : planète, vaisseau, étoiles
        _fill(p, MID)
        for _ in range(24):
            p.drawEllipse(QPointF(rnd.uniform(0, w), rnd.uniform(0, h)), 1.0, 1.0)
        _fill(p, WHITE)
        p.drawEllipse(QPointF(w * 0.28, h * 0.4), h * 0.22, h * 0.22)
        p.drawPolygon(QPolygonF([QPointF(w * 0.62, h * 0.55), QPointF(w * 0.8, h * 0.5), QPointF(w * 0.62, h * 0.7)]))
        p.drawRect(QRectF(w * 0.78, h * 0.4, 18, 3))
        p.drawRect(QRectF(0, h - 4, w, 4))
    elif i == 1:                                 # animation personnelle de Synapse
        _word(p, w, h, "Personnelle\n(de Synapse)", 11, MID)
    elif i == 2:                                 # mot qui « glitche »
        _word(p, w, h, "G A M I N G", int(h * 0.42))
        _fill(p, QColor("#000000"))
        for _ in range(5):
            p.drawRect(QRectF(0, rnd.uniform(0, h), w, rnd.uniform(1, 3)))
        _pen(p, MID, 1)
        p.drawLine(QPointF(0, h * 0.5), QPointF(w * 0.2, h * 0.5))
    elif i == 3:                                 # bruit + emblème
        _fill(p, MID)
        for _ in range(60):
            p.drawRect(QRectF(rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(3, 14), 1.5))
        emblem(p, w / 2, h / 2, h * 0.32)
    elif i == 4:                                 # motif sombre + emblème
        _fill(p, DARK)
        for x in range(4, int(w), 12):
            for y in range(4, int(h), 12):
                p.drawEllipse(QPointF(x, y), 2.5, 2.5)
        emblem(p, w / 2, h / 2, h * 0.34, LIGHT)
    else:                                        # mot espacé + traits
        _word(p, w, h, "P  L  A  Y", int(h * 0.5))
        _fill(p, MID)
        for k in range(3):
            p.drawRect(QRectF(0, h * (0.2 + 0.3 * k), w * 0.12, 2))
            p.drawRect(QRectF(w * 0.88, h * (0.2 + 0.3 * k), w * 0.12, 2))
