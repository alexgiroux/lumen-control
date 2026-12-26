"""Souris et clavier synchronisés avec le tapis HyperFlux V2 : commandes envoyées au dongle du tapis.

Décodé d'après la capture Synapse TEST_5. Les rapports de 90 octets sont les mêmes que pour un appareil en USB ;
le canal est choisi par le bit 7 de l'identifiant de transaction : 0x00… = souris, 0x80… = clavier.
Souris : classe 04 cmd 06/86 = étages de DPI ; classe 00 cmd 0E = fréquence (01=1000, 02=500, 08=125 Hz).
Les deux : classe 07 cmd 80 = niveau de batterie (0-255), cmd 84 = en charge ; classe 0F cmd 04 = luminosité (0-255).
"""
import rc_hyperflux as hf

MOUSE, KEYBOARD = 0x00, 0x80
POLL = {1000: 1, 500: 2, 250: 4, 125: 8}
_counter = {MOUSE: 0, KEYBOARD: 0}


def _tid(channel):
    _counter[channel] = (_counter[channel] + 1) & 0x7F
    return channel | _counter[channel]


def call(channel, cls, cmd, args=b"", path=None):
    """Envoie une commande au canal choisi et renvoie les arguments de la réponse."""
    path = path or hf.find_hidraw()
    if not path:
        raise hf.PadError("tapis introuvable")
    r = hf.exchange_retry(path, hf.build_report(cls, cmd, args, _tid(channel)))
    if r[0] != 0x02:
        raise hf.PadError("commande refusée par le tapis (état %02x)" % r[0])
    return r[8:8 + r[5]]


CHARGING, HELD = 1, 6      # état de charge (capture test_6) : 0 = hors du tapis, 1 = en charge, 6 = charge suspendue (limite)


def battery(channel, path=None):
    """(pourcentage, en charge) ; « en charge » seulement si le tapis charge vraiment (pas si la limite la suspend)."""
    return battery_state(channel, path)[:2]


def battery_state(channel, path=None):
    """(pourcentage, en charge, état brut de la commande 0x84)."""
    level = call(channel, 0x07, 0x80, b"\x00\x00", path)[1]
    state = call(channel, 0x07, 0x84, b"\x00\x00", path)[1]
    return round(level * 100 / 255), state == CHARGING, state


def encode_dpi(stages, active):
    """stages : liste de DPI (1-5) ; active : numéro d'étage (1…)."""
    out = bytearray([1, active, len(stages)])
    for i, v in enumerate(stages):
        out += bytes([i, v >> 8, v & 255, v >> 8, v & 255, 0, 0])
    return bytes(out)


def decode_dpi(args):
    """(étage actif, [DPI…]) d'après la réponse de la commande 0x86."""
    active, n = args[1], args[2]
    return active, [(args[4 + 7 * i] << 8) | args[5 + 7 * i] for i in range(n)]


def get_dpi(path=None):
    return decode_dpi(call(MOUSE, 0x04, 0x86, bytes([1]) + bytes(79), path))


def set_dpi(stages, active, path=None):
    call(MOUSE, 0x04, 0x06, encode_dpi(stages, active), path)


def set_polling(hz, path=None):
    call(MOUSE, 0x00, 0x0E, bytes([1, POLL[hz]]), path)


def set_brightness(channel, value, path=None):
    """value 0-255."""
    call(channel, 0x0F, 0x04, bytes([1, 0, max(0, min(255, int(value)))]), path)


class _NoFx:
    @staticmethod
    def has(_cap):
        return False


class ViaDevice:
    """Souris / clavier jumelé au tapis, présenté comme un appareil OpenRazer (mêmes attributs que ceux utilisés
    par les pages de l'application) : batterie, luminosité, DPI et fréquence d'interrogation (souris)."""
    fx = _NoFx()
    max_dpi = 30000

    def __init__(self, pid, name, kind):
        self.name, self.serial, self.type = name, "via%04x" % pid, kind
        self.channel = MOUSE if kind == "mouse" else KEYBOARD
        self._cache, self._at = (0, False, 0), 0.0
        self._bright, self._poll, self._dpi = 100.0, 1000, None

    def has(self, cap):
        return cap in (("battery", "brightness", "dpi", "poll_rate") if self.type == "mouse" else ("battery", "brightness"))

    def _read(self):
        import time
        if time.time() - self._at > 3:
            self._at = time.time()
            try:
                self._cache = battery_state(self.channel)
            except Exception:                           # noqa: BLE001
                pass
        return self._cache

    @property
    def battery_level(self):
        return self._read()[0]

    @property
    def is_charging(self):
        return self._read()[1]

    @property
    def charge_held(self):
        """Vrai si le tapis a suspendu la charge à cause de la limite."""
        return self._read()[2] == HELD

    @property
    def brightness(self):
        return self._bright

    @brightness.setter
    def brightness(self, v):
        set_brightness(self.channel, float(v) * 255 / 100)
        self._bright = float(v)

    @property
    def dpi(self):
        if self._dpi is None:
            try:
                active, st = get_dpi()
                self._dpi = st[min(max(active, 1), len(st)) - 1]
            except Exception:                           # noqa: BLE001
                self._dpi = 800
        return (self._dpi, self._dpi)

    @dpi.setter
    def dpi(self, v):
        v = int(v[0])
        set_dpi([v], 1)                                 # un seul étage, comme Synapse (capture TEST_5)
        self._dpi = v

    @property
    def poll_rate(self):
        return self._poll

    @poll_rate.setter
    def poll_rate(self, hz):
        set_polling(int(hz))
        self._poll = int(hz)


def main(argv):
    c = argv[1] if len(argv) > 1 else "battery"
    if c == "battery":
        for name, k in (("souris", MOUSE), ("clavier", KEYBOARD)):
            try:
                print(name, "%d %%, %s" % (battery(k)[0], "en charge" if battery(k)[1] else "sur batterie"))
            except Exception as e:                      # noqa: BLE001
                print(name, "indisponible :", e)
    elif c == "dpi":
        print(get_dpi())
    elif c == "dpi-set":                                # dpi-set 400,800,1600 2   (étage actif 2)
        set_dpi([int(x) for x in argv[2].split(",")], int(argv[3]))
    elif c == "poll":
        set_polling(int(argv[2]))
    elif c == "bright":                                 # bright mouse|kbd 0-255
        set_brightness(KEYBOARD if argv[2] == "kbd" else MOUSE, int(argv[3]))


if __name__ == "__main__":
    import sys
    main(sys.argv)
