"""Kraken V4 Pro reports. The expected bytes come from USB captures of the Windows software; those marked RGBLizard are
from the captures published at https://github.com/RGBLizard/razer-kraken-v4-pro-linux (another unit)."""
import pytest
import rc_chroma_model as cm
import rc_kraken as kr


def full(head, **at):
    """Report starting with `head`, zeros elsewhere, with a few bytes set by index (b62=0x24)."""
    b = bytearray(bytes.fromhex(head).ljust(64, b"\0"))
    for k, v in at.items():
        b[int(k[1:])] = v
    return bytes(b)


P = "020060000000"
CAPTURED = [                                                                     # RGBLizard
    (kr.cmd_eq_preset(7), full(P + "05000080930001" + "07", b62=0x72)),
    (kr.cmd_eq_preset(kr.PRESET_CUSTOM), full(P + "05000080930001" + "ff", b62=0x8A)),
    (kr.cmd_eq_gains((5, 5, 0, -2, -2, 1, 4, 5, 4, 2)), full(P + "0e00008095000a050500fefe0104050402", b62=0x75)),
    (kr.cmd_power_save(15), full(P + "05000080ac00010f", b62=0x45)),
    (kr.cmd_oled_brightness(30), full(P + "0117031e")),
    (kr.cmd_dim_delay(1), full(P + "01170601")),
    (kr.cmd_saver(3), full(P + "0217160102")),
    (kr.cmd_chat_balance(50), full(P + "05000080dc00010a", b62=0x30)),
    (kr.cmd_haptic(True, 1)[0], full(P + "25165f808a010101", b45=0x73)),
    (kr.cmd_haptic_profile(2)[0], full(P + "25165f808c2402", b45=0x4E)),
    (kr.cmd_haptic_profile(2)[1], full(P + "25165f808c090100d80043", b45=0x4F)),
    (kr.cmd_light_brightness(100)[0], full(P + "05000080c3000101", b62=0x24)),
    (kr.cmd_light_brightness(100)[1], full(P + "05000080c10001ff", b62=0xD8)),
    (kr.cmd_light_brightness(0)[0], full(P + "05000080c3000100", b62=0x25)),
    (kr.cmd_light_brightness(0)[1], full(P + "05000080c1000101", b62=0x26)),
    (kr.lights_start()[0], full(P + "020f108001", b62=0xFE)),
    (kr.lights_start()[1], full(P + "0200040003", b62=0x67)),
    (kr.lights_start()[2], full(P + "05000080c0000108", b62=0x2E)),
    (kr.lights_stop()[0], full(P + "05000080c000010c", b62=0x2A)),
    (kr.lights_stop()[1], full(P + "0200040000", b62=0x64)),
]


@pytest.mark.parametrize("built,captured", CAPTURED)
def test_matches_capture(built, captured):
    assert built == captured


def test_led_frame():
    colors = "ff6503e8ff0072ff0007ccff1664ff1858ff1858ff8739ffe8ff00"
    rgb = [tuple(bytes.fromhex(colors)[i:i + 3]) for i in range(0, 27, 3)]
    assert cm.kraken_report(rgb) == full(P + "210f03800000000008" + colors, b62=0x2B)


def test_profile_never_turns_the_leds_off_by_itself():
    """Regression: older versions sent « C3 00 » (LEDs off) with every profile."""
    reports = kr.settings_reports({"eq": [0] * 10, "lights_off": False, "lt_on": True, "lt_level": 23})
    states = [r[13] for r in reports if r[10] == 0xC3]
    assert states == [1]


@pytest.fixture
def hub(monkeypatch):
    """Fake hub: records what is sent, and answers the state we choose."""
    import rc_chroma
    h = type("Hub", (), {"sent": [], "state": kr.LIGHTS_OURS, "now": 100.0})()
    monkeypatch.setattr(kr, "send", lambda reports, path=None, **kw: h.sent.append(reports))
    monkeypatch.setattr(kr, "lights_state", lambda path=None, **kw: h.state)
    monkeypatch.setattr(rc_chroma.time, "monotonic", lambda: h.now)
    h.player = rc_chroma.StudioPlayer(cm.Studio())

    def run(seconds):
        for _ in range(seconds):
            h.now += 1
            h.player._kraken_start("/dev/hidraw9")
    h.run = run
    return h


def test_player_takes_the_leds_once_and_gives_them_back(hub):
    """Regression: taking control again every 15 s restarted the headset's own animation."""
    hub.run(120)
    hub.player._kraken_stop()
    hub.player._kraken_stop()
    assert hub.sent == [kr.lights_start(), kr.lights_stop()]


def test_player_takes_the_leds_again_when_they_are_lost(hub):
    hub.run(10)
    hub.state = (0, 12)                 # headset switched off and on again
    hub.now += 6
    before = len(hub.sent)
    hub.run(1)
    assert len(hub.sent) == before + 1


def test_player_does_not_insist_with_an_unexpected_state(hub):
    hub.state = (3, 0)
    hub.run(120)
    assert len(hub.sent) == 1


def test_lights_state_over_a_device():
    import socket
    import threading
    a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)

    def answer():
        for value in (3, 8):
            r = bytearray(b.recv(64))
            r[1] = 2
            if r[8] == 0x84:
                r[10] = value
            else:
                r[6], r[11], r[12], r[13] = 5, 1, 1, value
            b.send(bytes(r))
    threading.Thread(target=answer, daemon=True).start()
    import os
    assert kr.lights_state("x", opener=lambda _p: os.dup(a.fileno())) == (3, 8)
