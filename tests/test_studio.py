"""Lighting must survive restarts, unplugged devices and unreadable serial numbers."""
import types

import pytest
import rc_chroma_model as cm

CYAN = (0, 255, 255)


class Nommo:
    name, type = "Razer Nommo Chroma", "speakers"

    def __init__(self, serial):
        self.serial = serial
        self.fx = types.SimpleNamespace(advanced=types.SimpleNamespace(rows=2, cols=24))

    def has(self, _cap):
        return True


def studio(*handles):
    s = cm.Studio()
    s.profile = "Global"
    s.set_devices(cm.detect(handles, kraken=True))
    return s


def lit(s):
    return sum(len(d.leds) for d in s.devices if d.kind == "speaker")


@pytest.fixture
def saved(tmp_path):
    f = tmp_path / "studio.json"
    s = studio(Nommo("S1"))
    s.fill_all(CYAN)
    s.save(f)
    return f


@pytest.mark.parametrize("serial", ["S1", "UNKNOWN_15320517_0000"])
def test_restart(saved, serial):
    s = studio(Nommo(serial))
    s.load(saved)
    assert lit(s) == 48


def test_saving_while_unplugged_keeps_the_colors(saved):
    s = studio()
    s.load(saved)
    s.save(saved)
    again = studio(Nommo("S1"))
    again.load(saved)
    assert lit(again) == 48


def test_plugged_in_later(saved):
    s = studio()
    s.load(saved)
    s.set_devices(cm.detect([Nommo("S1")], kraken=True))
    assert lit(s) == 48


def test_empty_entry_of_an_unknown_serial_does_not_win(saved):
    s = studio(Nommo("S1"))
    s.load(saved)
    for side in "GD":
        s.profiles["Global"]["devices"]["razer:UNKNOWN_15320517_0000:" + side] = {"x": 1, "y": 1, "leds": []}
    s.set_devices(cm.detect([Nommo("UNKNOWN_15320517_0000")], kraken=True))
    assert lit(s) == 48
