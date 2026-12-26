#!/usr/bin/env python3
"""Écran d'accueil du Razer Kraken V4 Pro : choix du mode affiché après une période d'inactivité.

Relevé sur Synapse (capture USB, rapports « 02 00 60 00 00 00 LL 17 CC … », classe 0x17, sans somme de contrôle) :
  17 02 [mode, paramètres…]   règle le mode        (accusé « 17 02 00 »)
  17 0d [mode]                valide le mode       (accusé « 17 0d 00 »)
  17 0d 07                    désactive l'écran d'accueil
Modes : 0 animation, 1 image, 2 bannière, 3 statut du casque, 5 compteur audio, 6 informations sur le système
(4, l'émoticône, n'a pas été essayé). Pour l'image (10 modèles) et l'animation (6 modèles), le paramètre est le
numéro du modèle (0, 1, 2… dans l'ordre de la fenêtre de Synapse ; animation 1 = celle « téléchargée d'un autre PC »),
précédé de « 17 15 » (image, dix « 01 ») ou « 17 14 » (animation, six « 01 »)."""
import rc_kraken as kr

OFF = 7
ANIMATION, IMAGE, BANNER, STATUS, EMOJI, AUDIO, SYSINFO = 0, 1, 2, 3, 4, 5, 6
MODES = (("Statut du casque", STATUS), ("Compteur audio", AUDIO), ("Informations sur le système", SYSINFO),
         ("Bannière", BANNER), ("Image", IMAGE), ("Animation", ANIMATION))
N_IMAGES, N_ANIMATIONS = 10, 6
# paramètres relevés tels quels pour les modes sans choix de modèle
PARAMS = {
    STATUS: b"",
    AUDIO: bytes([0x01, 0x00, 0x01, 0x00]),
    SYSINFO: bytes.fromhex("1234670300002e17a2172e17a2173a178417"),
    BANNER: bytes([0x01, 0x00, 0x00, 0x07]),
}


# Données affichables sur l'écran « informations sur le système » (numéros relevés dans la capture :
# diapositives par défaut « % CPU, temp. CPU | % GPU, temp. GPU | date, temps » = octets 12 34 67 ; 8 et 9 : suite logique)
SYS_METRICS = ((1, "% DU CPU"), (2, "TEMPÉRATURE DU CPU"), (3, "% DU GPU"), (4, "TEMPÉRATURE DU GPU"),
               (5, "MÉMOIRE"), (6, "DATE"), (7, "TEMPS"), (8, "BATTERIE DE L'ORDINATEUR PORTABLE"),
               (9, "BATTERIE DU CASQUE"))
SYS_INTERVALS = (3, 5, 10)
SYS_DEFAULT = {"slides": [[1, 2], [3, 4], [6, 7]], "interval": 3, "unit": "C", "date": "mm/dd/yyyy", "hour": "12H"}


def _slot_pos(metric, other, first):
    """Position (x, y) du texte d'une case, telle que Synapse la calcule (relevé sur capture).
    Seul : centré ; à deux : un à gauche, un à droite (la date est plus large, donc un peu décalée)."""
    if not other:
        return (0x4A, 0x19) if metric == 7 else (0x68, 0x17)
    if first:
        return (0x3A, 0x17) if metric == 6 else (0x2E, 0x17)
    return (0x84, 0x17) if metric == 7 else (0xA2, 0x17)


def sysinfo_params(cfg=None):
    """Paramètres de « 17 02 06 … » (relevé sur Synapse) : 3 octets de diapositives (haut.bas = deux données, 0 = case
    vide), intervalle, 00 00, puis six enregistrements de 2 octets (x, y), un par case, 00 00 pour une case vide.
    L'unité de température et les formats de date/heure ne passent pas par cette commande."""
    cfg = cfg or SYS_DEFAULT
    slides = (list(cfg.get("slides", SYS_DEFAULT["slides"])) + [[0, 0]] * 3)[:3]
    out = bytearray()
    recs = bytearray()
    for sl in slides:
        a, b = (list(sl) + [0, 0])[:2]
        out.append(((a & 15) << 4) | (b & 15))
        for m, o, first in ((a, b, True), (b, a, False)):
            recs += bytes(_slot_pos(m, o, first)) if m else b"\x00\x00"
    out.append(cfg.get("interval", 3) & 0xFF)
    return bytes(out) + b"\x00\x00" + bytes(recs)


def _cmd(cmd, data):
    return kr._frame(bytes([len(data), 0x17, cmd]) + bytes(data), False)


def audio_params(cfg=None):
    """Octets du compteur audio relevés sur Synapse : visualiseur, style (0-2), informations multimédia,
    position (0 haut, 1 bas)."""
    if not cfg:
        return PARAMS[AUDIO]
    return bytes([1 if cfg.get("vis_on", True) else 0, int(cfg.get("style", 0)) % 3,
                  1 if cfg.get("info_on", True) else 0, 1 if cfg.get("info_pos", "haut") == "bas" else 0])


def reports(mode, index=0, cfg=None):
    """Rapports à envoyer pour afficher `mode` (OFF pour éteindre l'écran d'accueil)."""
    if mode == OFF:
        return [_cmd(0x0D, [OFF])]
    out = []
    if mode == IMAGE:
        if not 0 <= index < N_IMAGES:
            raise kr.KrakenError("image d'accueil inconnue")
        out += [_cmd(0x15, [1] * N_IMAGES), _cmd(0x02, [IMAGE, index])]
    elif mode == ANIMATION:
        if not 0 <= index < N_ANIMATIONS:
            raise kr.KrakenError("animation d'accueil inconnue")
        out += [_cmd(0x14, [1] * N_ANIMATIONS), _cmd(0x02, [ANIMATION, index])]
    elif mode == EMOJI:
        out.append(_cmd(0x02, [EMOJI]))  # l'émoticône elle-même est envoyée en image (rc_kraken_emojisend)
    elif mode == SYSINFO:
        out.append(_cmd(0x02, bytes([mode]) + sysinfo_params(cfg)))
    elif mode == AUDIO:
        out.append(_cmd(0x02, bytes([mode]) + audio_params(cfg)))
    elif mode in PARAMS:
        out.append(_cmd(0x02, bytes([mode]) + PARAMS[mode]))
    else:
        raise kr.KrakenError("mode d'écran d'accueil non reconnu")
    out.append(_cmd(0x0D, [mode]))
    return out


def set_home(mode, index=0, path=None, cfg=None, **kw):
    return kr.send(reports(mode, index, cfg), path, **kw)
