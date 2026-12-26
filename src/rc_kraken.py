"""Razer Kraken V4 Pro : réglages enregistrés dans le casque (protocole décodé des captures USB de Synapse).

Le casque reçoit des rapports HID « sortie » de 64 octets (identifiant 2) sur son interface 4 :
    02 00 60 00 00 00 | corps (jusqu'à l'octet 61) | octet 62 | 00
Deux familles de commandes :
  * « 00 00 80 ID »  (batterie d'options, égaliseur, éclairage…) : l'octet 62 est le XOR des octets 0 à 61 ;
  * « 17 … » (OLED) : pas de somme de contrôle ;
  * « 25 16 5f 80 … » (haptique) : l'octet 45 vaut l'opposé (modulo 256) de la somme des octets 10 à 44.
Le casque répond sur le canal d'interruption par un accusé de 64 octets (02 02 60 …).

Réglages pris en charge (tous observés sur Synapse) : égaliseur 10 bandes, intensité/profil haptique,
luminosité de l'écran OLED, délais de l'écran, économie d'énergie sans fil, extinction de l'éclairage."""
import os
from pathlib import Path
import rc_common as rc

VID = "1532"
PID = "0568"
NAME = "Razer Kraken V4 Pro"
INTERFACE = 4

HEADER = bytes([0x02, 0x00, 0x60, 0x00, 0x00, 0x00])
EQ_BANDS = ("31 Hz", "63 Hz", "125 Hz", "250 Hz", "500 Hz", "1 kHz", "2 kHz", "4 kHz", "8 kHz", "16 kHz")
EQ_MIN, EQ_MAX = -12, 12
PRESET_CUSTOM = 0xFF                                    # 0 par défaut, 7 jeu, 8 musique, 9 film, 255 personnalisé
POWER_SAVE_CHOICES = (0, 15, 20, 25, 30, 45, 60)       # minutes, 0 = désactivé
HOME_DELAY_CHOICES = (5, 10, 15, 20)                    # secondes
DIM_DELAY_CHOICES = (1, 2, 3, 4)                        # minutes
OLED_MIN, OLED_MAX = 30, 100
HAPTIC_MAX = 6
HAPTIC_PROFILES = {"controlled": 1, "balanced": 2, "dynamic": 3, "custom": 4}


class KrakenError(Exception):
    pass


class KrakenDevice:
    """Pseudo-appareil : assez d'attributs pour figurer dans les listes de l'interface."""
    name = NAME
    serial = "kraken-v4-pro"
    type = "headset"

    _cache = (0.0, None)

    def has(self, cap):
        return cap == "battery"

    @property
    def battery_level(self):
        """Pourcentage de batterie (mis en cache 20 s pour ne pas interroger le casque en continu)."""
        import time
        t, v = KrakenDevice._cache
        if time.time() - t > 20:
            v = battery()
            KrakenDevice._cache = (time.time(), v)
        if v is None:
            raise KrakenError("batterie indisponible")
        return v

    is_charging = False


def _cfg_path():
    return rc.CONFIG_DIR / "kraken.json"


def load_saved():
    """Dernières valeurs envoyées (le casque ne permet pas de relire ses réglages)."""
    import json
    try:
        return json.loads(_cfg_path().read_text())
    except (OSError, ValueError):
        return {}


def save_value(key, value):
    import json
    d = load_saved()
    d[key] = value
    p = _cfg_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, default=str))
    except OSError:
        pass


def _frame(body, crc):
    """crc : True = XOR des octets 0 à 61 (octet 62) ; 'sum25' = famille « 25 16 5f 80 » ; False = aucune."""
    if len(body) > 56:
        raise KrakenError("rapport trop long")
    out = bytearray(HEADER) + bytearray(body)
    out += bytes(64 - len(out))
    if crc == "sum25":
        out[45] = (-sum(out[10:45])) & 0xFF
    elif crc:
        x = 0
        for b in out[:62]:
            x ^= b
        out[62] = x
    return bytes(out)


def _s8(v):
    return v & 0xFF


def _clamp(v, lo, hi):
    return max(lo, min(hi, int(v)))


# --- constructeurs de rapports (fonctions pures, testées sans matériel) -------------------------
def cmd_set(ident, value):
    """Réglage simple « 05 00 00 80 ID 00 01 valeur » (avec somme de contrôle)."""
    return _frame(bytes([0x05, 0x00, 0x00, 0x80, ident, 0x00, 0x01, value & 0xFF]), True)


def cmd_eq_preset(preset):
    return cmd_set(0x93, preset)


def cmd_eq_gains(gains):
    if len(gains) != 10:
        raise KrakenError("l'égaliseur a 10 bandes")
    g = [_s8(_clamp(x, EQ_MIN, EQ_MAX)) for x in gains]
    return _frame(bytes([0x0E, 0x00, 0x00, 0x80, 0x95, 0x00, 0x0A, *g]), True)


def cmd_power_save(minutes):
    if minutes not in POWER_SAVE_CHOICES:
        raise KrakenError("durée d'économie d'énergie non reconnue")
    return cmd_set(0xAC, minutes)


def cmd_light_brightness(percent, on=True):
    """Luminosité des LED : « C3 » allume (1) ou éteint (0) l'éclairage, « C1 » règle le niveau (0 à 255)."""
    percent = _clamp(percent, 0, 100)
    lit = bool(on) and percent > 0
    return [cmd_set(0xC3, 1 if lit else 0), cmd_set(0xC1, round(percent * 255 / 100) if lit else 1)]


def _class_frame(cls, ident, data):
    """Commande « classe + numéro » (octet 6 = taille ; premier octet : 0 = boîtier, 0x80 = casque), avec somme de contrôle."""
    return _frame(bytes([len(data), cls, ident]) + bytes(data), True)


MODE_NORMAL, MODE_DRIVER = 0, 3


def cmd_device_mode(mode):
    """Mode du boîtier : 0 = normal, 3 = piloté par l'ordinateur (nécessaire pour les images de LED)."""
    return _class_frame(0x00, 0x04, [0x00, mode])


def lights_start():
    """Prise en main des LED, dans l'ordre de Synapse : contrôle de l'éclairage, mode piloté, effet 8 = images envoyées."""
    return [_class_frame(0x0F, 0x10, [0x80, 0x01]), cmd_device_mode(MODE_DRIVER), cmd_set(0xC0, 0x08)]


def lights_stop():
    """Rend les LED au boîtier, comme Synapse quand on le ferme : effet 0x0C puis mode normal."""
    return [cmd_set(0xC0, 0x0C), cmd_device_mode(MODE_NORMAL)]


LIGHTS_OURS = (MODE_DRIVER, 0x08)                       # (mode du boîtier, effet) quand nos images sont affichées


def lights_state(path=None, timeout=0.3, **kw):
    """(mode du boîtier, effet des LED), ou None si le casque ne répond pas."""
    try:
        mode = query_report(_class_frame(0x00, 0x84, [0x00]), lambda d: d[7:9] == b"\x00\x84", path, timeout, **kw)
        effect = query(0x40, path, timeout, **kw)
    except KrakenError:
        return None
    return (mode[10], effect[2]) if mode and effect else None


def cmd_chat_balance(percent):
    """Équilibre discussion / jeu : 0 = discussion, 100 = jeu (0 à 20 pour le casque)."""
    return cmd_set(0xDC, round(_clamp(percent, 0, 100) / 5))


def cmd_oled_brightness(percent):
    return _frame(bytes([0x01, 0x17, 0x03, _clamp(percent, OLED_MIN, OLED_MAX)]), False)


def cmd_home_delay(seconds):
    if seconds not in HOME_DELAY_CHOICES:
        raise KrakenError("délai d'accueil non reconnu")
    return _frame(bytes([0x01, 0x17, 0x04, HOME_DELAY_CHOICES.index(seconds) + 1]), False)


# Économiseur d'écran (relevé sur capture test_14) : « 17 16 00 00 » aucun ; « 17 16 01 01 » RAZER ; « 17 16 01 02 » orbe ;
# le logo serpent (« 17 16 01 00 ») n'a pas été cliqué dans la capture : valeur supposée.
SAVER_CODES = ((0, 0), (1, 0), (1, 1), (1, 2))


def cmd_saver(index):
    if not 0 <= index < len(SAVER_CODES):
        raise KrakenError("économiseur d'écran inconnu")
    return _frame(bytes([0x02, 0x17, 0x16]) + bytes(SAVER_CODES[index]), False)


def set_saver(index, path=None, **kw):
    return send(cmd_saver(index), path, **kw)


def cmd_dim_delay(minutes):
    if minutes not in DIM_DELAY_CHOICES:
        raise KrakenError("délai de réduction non reconnu")
    return _frame(bytes([0x01, 0x17, 0x06, DIM_DELAY_CHOICES.index(minutes) + 1]), False)


def cmd_haptic(enabled, level):
    """Intensité haptique : deux rapports (réglage + validation)."""
    level = _clamp(level, 0, HAPTIC_MAX)
    on = 1 if (enabled and level > 0) else 0
    a = _frame(bytes([0x25, 0x16, 0x5F, 0x80, 0x8A, 0x01, on, level if on else 0]), "sum25")
    b = _frame(bytes([0x25, 0x16, 0x5F, 0x80, 0x8C, 0x09, 0x01, 0x00, 0xD8, 0x00, 0x43 if on else 0x00]), "sum25")
    return [a, b]


def cmd_haptic_profile(profile):
    if profile not in HAPTIC_PROFILES.values():
        raise KrakenError("profil haptique inconnu")
    return [_frame(bytes([0x25, 0x16, 0x5F, 0x80, 0x8C, 0x24, profile]), "sum25"),
            _frame(bytes([0x25, 0x16, 0x5F, 0x80, 0x8C, 0x09, 0x01, 0x00, 0xD8, 0x00, 0x43]), "sum25")]


# --- accès au matériel --------------------------------------------------------------------------
def usb_present(root="/sys/bus/usb/devices"):
    base = Path(root)
    if not base.is_dir():
        return False
    for d in base.iterdir():
        try:
            if (d / "idVendor").read_text().strip().lower() == VID and \
                    (d / "idProduct").read_text().strip().lower() == PID:
                return True
        except OSError:
            continue
    return False


def find_hidraw(root="/sys/class/hidraw", dev="/dev", interface=None):
    """Chemin /dev/hidrawN de l'interface 4 du casque, ou None."""
    interface = INTERFACE if interface is None else interface
    base = Path(root)
    if not base.is_dir():
        return None
    for h in sorted(base.iterdir(), key=lambda x: x.name):
        try:
            p = (h / "device").resolve()
        except OSError:
            continue
        iface = None
        for anc in [p, *p.parents]:
            try:
                if iface is None and (anc / "bInterfaceNumber").exists():
                    iface = int((anc / "bInterfaceNumber").read_text().strip(), 16)
                if (anc / "idVendor").exists():
                    ok = (anc / "idVendor").read_text().strip().lower() == VID and \
                        (anc / "idProduct").read_text().strip().lower() == PID
                    if ok and iface == interface:
                        return str(Path(dev) / h.name)
                    break
            except (OSError, ValueError):
                break
    return None


def send(reports, path=None, opener=None, wait_ack=True, timeout=0.5, select=None):
    """Envoie un ou plusieurs rapports ; renvoie le nombre d'accusés de réception reçus."""
    if isinstance(reports, (bytes, bytearray)):
        reports = [bytes(reports)]
    path = path or find_hidraw()
    if not path:
        raise KrakenError("interface du casque introuvable (/dev/hidraw) : casque éteint, ou pris par la machine virtuelle ?")
    opener = opener or (lambda p: os.open(p, os.O_RDWR | os.O_NONBLOCK))
    try:
        fd = opener(path)
    except PermissionError:
        raise KrakenError("accès refusé à %s (règle udev du casque manquante : relance l'installateur)" % path)
    except OSError as e:
        raise KrakenError("impossible d'ouvrir %s : %s" % (path, e))
    if select is None:
        import select as _s
        select = _s.select
    acks = 0
    try:
        for r in reports:
            if len(r) != 64:
                raise KrakenError("rapport de taille %d (64 attendus)" % len(r))
            try:
                os.write(fd, r)
            except OSError as e:
                raise KrakenError("écriture refusée : %s" % e)
            if wait_ack:
                ready, _, _ = select([fd], [], [], timeout)
                if ready:
                    try:
                        data = os.read(fd, 64)
                    except OSError:
                        data = b""
                    if len(data) >= 8 and data[0] == 2 and data[1] == 2:
                        acks += 1
    finally:
        os.close(fd)
    return acks


def cmd_quick_modes(active):
    """Modes d'accès rapide de la molette (relevé sur Synapse) : « 17 01 » + 9 indicateurs (1 = actif), puis « 17 00 00 ».
    Ordre : volume, égaliseur, profil haptique, intensité haptique, source d'entrée, effet local du micro,
    équilibre chat, luminosité des lumières, luminosité de l'écran. Un clic de molette fait défiler les modes actifs."""
    on = {int(n) for n in active}
    if not on or not on <= set(range(1, 10)):
        raise KrakenError("modes d'accès rapide : des numéros de 1 à 9, au moins un")
    flags = bytes(1 if (i + 1) in on else 0 for i in range(9))
    return [_frame(bytes([9, 0x17, 0x01]) + flags, False), _frame(bytes([1, 0x17, 0x00, 0x00]), False)]


def cmd_query(ident):
    """Demande de lecture d'un réglage : « 04 00 00 80 ID 00 » (avec somme de contrôle)."""
    return _frame(bytes([0x04, 0x00, 0x00, 0x80, ident, 0x00]), True)


def query(ident, path=None, timeout=1.0, opener=None, select=None, clock=None):
    """Lit un réglage du casque : renvoie les 3 octets de la réponse (état, état, valeur) ou None."""
    d = query_report(cmd_query(ident), lambda d: d[6] == 0x05 and d[9] == 0x80 and d[10] == ident, path, timeout,
                     opener, select, clock)
    return bytes(d[11:14]) if d else None


def query_report(report, match, path=None, timeout=1.0, opener=None, select=None, clock=None):
    """Envoie une demande et renvoie la première réponse qui lui correspond, ou None."""
    import time
    path = path or find_hidraw()
    if not path:
        raise KrakenError("interface du casque introuvable (/dev/hidraw)")
    opener = opener or (lambda p: os.open(p, os.O_RDWR | os.O_NONBLOCK))
    clock = clock or time.monotonic
    try:
        fd = opener(path)
    except OSError as e:
        raise KrakenError("impossible d'ouvrir %s : %s" % (path, e))
    if select is None:
        import select as _s
        select = _s.select
    try:
        try:
            os.write(fd, report)
        except OSError as e:
            raise KrakenError("écriture refusée : %s" % e)
        end = clock() + timeout
        while clock() < end:
            ready, _, _ = select([fd], [], [], max(0.0, end - clock()))
            if not ready:
                break
            try:
                d = os.read(fd, 64)
            except OSError:
                break
            if len(d) >= 14 and d[0] == 2 and match(d):
                return d
    finally:
        os.close(fd)
    return None


def battery(path=None, **kw):
    """Pourcentage de batterie (0 à 100) ou None."""
    try:
        r = query(0x21, path, **kw)
    except KrakenError:
        return None
    if r and 0 <= r[2] <= 100:
        return r[2]
    return None


def settings_reports(s):
    """Rapports à envoyer pour appliquer un dictionnaire de réglages (clés facultatives)."""
    reps = []
    if s.get("eq"):
        reps += [cmd_eq_preset(s.get("eq_preset", PRESET_CUSTOM)), cmd_eq_gains(s["eq"])]
    if "haptic_level" in s or "haptic_on" in s:
        reps += cmd_haptic(s.get("haptic_on", True), s.get("haptic_level", 3))
    if s.get("oled") is not None:
        reps.append(cmd_oled_brightness(s["oled"]))
    if s.get("home_delay") in HOME_DELAY_CHOICES:
        reps.append(cmd_home_delay(s["home_delay"]))
    if s.get("dim_delay") in DIM_DELAY_CHOICES:
        reps.append(cmd_dim_delay(s["dim_delay"]))
    if s.get("power_save") in POWER_SAVE_CHOICES:
        reps.append(cmd_power_save(s["power_save"]))
    if s.get("lt_level") is not None:
        reps += cmd_light_brightness(s["lt_level"], s.get("lt_on", True))
    if s.get("chat_balance") is not None:
        reps.append(cmd_chat_balance(s["chat_balance"]))
    if HAPTIC_PROFILES.get(s.get("hap_profile"), 4) != 4:
        reps += cmd_haptic_profile(HAPTIC_PROFILES[s["hap_profile"]])
    if s.get("quick_modes"):
        reps += cmd_quick_modes(s["quick_modes"])
    return reps


def apply_settings(s, path=None, **kw):
    reps = settings_reports(s)
    return send(reps, path, **kw) if reps else 0


def set_eq(gains, preset=PRESET_CUSTOM, path=None, **kw):
    return send([cmd_eq_preset(preset), cmd_eq_gains(gains)], path, **kw)


def set_quick_modes(active, path=None, **kw):
    return send(cmd_quick_modes(active), path, **kw)


def set_haptic(enabled, level, path=None, **kw):
    return send(cmd_haptic(enabled, level), path, **kw)


def set_oled(brightness=None, home_delay=None, dim_delay=None, path=None, **kw):
    reps = []
    if brightness is not None:
        reps.append(cmd_oled_brightness(brightness))
    if home_delay is not None:
        reps.append(cmd_home_delay(home_delay))
    if dim_delay is not None:
        reps.append(cmd_dim_delay(dim_delay))
    return send(reps, path, **kw) if reps else 0


def set_power_save(minutes, path=None, **kw):
    return send(cmd_power_save(minutes), path, **kw)


def set_light_brightness(percent, on=True, path=None, **kw):
    return send(cmd_light_brightness(percent, on), path, **kw)


# --- petite ligne de commande pour tester le casque sans l'interface ----------------------------
def _main(argv):
    usage = ("Usage : python3 rc_kraken.py etat\n"
             "        python3 rc_kraken.py batterie\n"
             "        python3 rc_kraken.py eq g1 g2 … g10        (gains en dB, -12 à 12)\n"
             "        python3 rc_kraken.py haptique NIVEAU        (0 = éteint, 1 à 6)\n"
             "        python3 rc_kraken.py oled LUMINOSITE        (30 à 100)\n"
             "        python3 rc_kraken.py veille MINUTES         (0, 15, 20, 25, 30, 45, 60)")
    if len(argv) < 2:
        print(usage)
        return 2
    c = argv[1]
    try:
        if c == "etat":
            print("USB :", "casque détecté" if usb_present() else "casque absent")
            print("hidraw (interface 4) :", find_hidraw() or "introuvable")
            return 0
        if c == "batterie":
            b = battery()
            print("Batterie du casque :", "%d %%" % b if b is not None else "illisible")
            return 0
        if c == "eq" and len(argv) == 12:
            n = set_eq([int(x) for x in argv[2:12]])
        elif c == "haptique" and len(argv) == 3:
            lvl = int(argv[2])
            n = set_haptic(lvl > 0, lvl)
        elif c == "oled" and len(argv) == 3:
            n = set_oled(brightness=int(argv[2]))
        elif c == "veille" and len(argv) == 3:
            n = set_power_save(int(argv[2]))
        else:
            print(usage)
            return 2
    except (KrakenError, ValueError) as e:
        print("Erreur :", e)
        return 1
    print("Envoyé (%d accusé(s) de réception du casque)." % n)
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(_main(sys.argv))
