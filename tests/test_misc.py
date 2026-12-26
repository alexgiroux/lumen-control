import importlib
import json
from pathlib import Path

import pytest
import rc_common as rc
import rc_extras
import rc_hyperflux as hf
import rc_hyperflux_devices as hd
import rc_i18n
import rc_kraken_emojisend as emotes

SRC = Path(rc.__file__).parent


def test_catalogs_are_aligned():
    n = len((SRC / "i18n/fr.txt").read_text().split("\n"))
    fr = (SRC / "i18n/fr.txt").read_text().split("\n")
    en = (SRC / "i18n/en.txt").read_text().split("\n")
    assert len(en) == n
    assert all(a.count("{}") == b.count("{}") for a, b in zip(fr, en))


def test_english_is_used_for_an_english_system():
    assert rc_i18n.code_for_locale("en_CA.UTF-8") == "en"
    assert rc_i18n.code_for_locale("xx_XX") == "fr"
    rc_i18n.load("en")
    assert rc_i18n.tr("Éclairage") == "Lighting"
    rc_i18n.load("fr")


def test_old_settings_are_adopted(tmp_path):
    old, new = tmp_path / "razer-control", tmp_path / "lumen-control"
    old.mkdir()
    (old / "remap.json").write_text("{}")
    rc._adopt_old_dir(new)
    assert (new / "remap.json").read_text() == "{}" and (old / "remap.json").exists()
    (new / "remap.json").write_text('{"a": 1}')
    rc._adopt_old_dir(new)
    assert json.loads((new / "remap.json").read_text()) == {"a": 1}


def test_mat_reports():
    r = hf.build_report(0x07, 0x12, bytes([hf.encode_limit(True, 80)]))
    assert r[5:9].hex() == "010712d0" and r[88] == 0x01 ^ 0x07 ^ 0x12 ^ 0xD0 and len(r) == 90
    assert hf.decode_limit(0x50) == (False, 80)
    assert hd.decode_dpi(hd.encode_dpi([400, 800, 1600], 2)) == (2, [400, 800, 1600])


def test_builtin_emotes_can_be_sent():
    for i in range(emotes.count()):
        assert len(emotes.pixels(i)) == 232 * 64 // 2
        assert all(len(r) == 64 for r in emotes.build_reports(i))


def test_extras_are_data_not_code(tmp_path, monkeypatch):
    monkeypatch.setattr(rc_extras, "DIR", tmp_path)
    (tmp_path / "a.py").write_text("X = [('a', 1)]\n")
    (tmp_path / "b.py").write_text("X = __import__('os').getcwd()\n")
    assert rc_extras.table("a.py", "X", None) == [("a", 1)]
    assert rc_extras.table("b.py", "X", "default") == "default"


@pytest.mark.parametrize("name", sorted(p.stem for p in SRC.glob("*.py")))
def test_every_module_imports(name):
    if name in ("lumen_remap", "rc_remap_ui", "rc_art"):
        pytest.importorskip("evdev")
    importlib.import_module(name)
