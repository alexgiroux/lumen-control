"""Disposition d'un clavier complet (ANSI) pour la vue clavier : données pures.
Chaque touche : (nom evdev, légende, x, y, largeur, hauteur) en unités de touche."""

KB_W = 22.5
KB_H = 6.5


def _row(items, x, y):
    out = []
    for it in items:
        name, label = it[0], it[1]
        w = it[2] if len(it) > 2 else 1.0
        out.append((name, label, x, y, w, 1.0))
        x += w
    return out


def build():
    keys = [("KEY_ESC", "esc", 0.0, 0.0, 1.0, 1.0)]
    x = 2.0
    for first in (1, 5, 9):
        for i in range(first, first + 4):
            keys.append((f"KEY_F{i}", f"F{i}", x, 0.0, 1.0, 1.0))
            x += 1.0
        x += 0.5
    keys += _row([("KEY_SYSRQ", "prt"), ("KEY_SCROLLLOCK", "scr"), ("KEY_PAUSE", "pau")], 15.25, 0.0)

    letters = lambda s: [(f"KEY_{c}", c.lower()) for c in s]  # noqa: E731
    keys += _row([("KEY_GRAVE", "`")] + letters("1234567890") +
                 [("KEY_MINUS", "-"), ("KEY_EQUAL", "="), ("KEY_BACKSPACE", "⌫", 2.0)], 0.0, 1.5)
    keys += _row([("KEY_TAB", "tab", 1.5)] + letters("QWERTYUIOP") +
                 [("KEY_LEFTBRACE", "["), ("KEY_RIGHTBRACE", "]"), ("KEY_BACKSLASH", "\\", 1.5)], 0.0, 2.5)
    keys += _row([("KEY_CAPSLOCK", "caps", 1.75)] + letters("ASDFGHJKL") +
                 [("KEY_SEMICOLON", ";"), ("KEY_APOSTROPHE", "'"), ("KEY_ENTER", "enter", 2.25)], 0.0, 3.5)
    keys += _row([("KEY_LEFTSHIFT", "shift", 2.25)] + letters("ZXCVBNM") +
                 [("KEY_COMMA", ","), ("KEY_DOT", "."), ("KEY_SLASH", "/"),
                  ("KEY_RIGHTSHIFT", "shift", 2.75)], 0.0, 4.5)
    keys += _row([("KEY_LEFTCTRL", "ctrl", 1.25), ("KEY_LEFTMETA", "⊞", 1.25), ("KEY_LEFTALT", "alt", 1.25),
                  ("KEY_SPACE", "", 6.25), ("KEY_RIGHTALT", "alt", 1.25), (None, "fn", 1.25),
                  ("KEY_COMPOSE", "▤", 1.25), ("KEY_RIGHTCTRL", "ctrl", 1.25)], 0.0, 5.5)

    # bloc de navigation
    keys += _row([("KEY_INSERT", "ins"), ("KEY_HOME", "home"), ("KEY_PAGEUP", "pg↑")], 15.25, 1.5)
    keys += _row([("KEY_DELETE", "del"), ("KEY_END", "end"), ("KEY_PAGEDOWN", "pg↓")], 15.25, 2.5)
    keys += _row([("KEY_UP", "↑")], 16.25, 4.5)
    keys += _row([("KEY_LEFT", "←"), ("KEY_DOWN", "↓"), ("KEY_RIGHT", "→")], 15.25, 5.5)

    # pavé numérique
    keys += _row([("KEY_NUMLOCK", "num"), ("KEY_KPSLASH", "/"), ("KEY_KPASTERISK", "*"),
                  ("KEY_KPMINUS", "-")], 18.5, 1.5)
    keys += _row([("KEY_KP7", "7"), ("KEY_KP8", "8"), ("KEY_KP9", "9")], 18.5, 2.5)
    keys.append(("KEY_KPPLUS", "+", 21.5, 2.5, 1.0, 2.0))
    keys += _row([("KEY_KP4", "4"), ("KEY_KP5", "5"), ("KEY_KP6", "6")], 18.5, 3.5)
    keys += _row([("KEY_KP1", "1"), ("KEY_KP2", "2"), ("KEY_KP3", "3")], 18.5, 4.5)
    keys.append(("KEY_KPENTER", "enter", 21.5, 4.5, 1.0, 2.0))
    keys += _row([("KEY_KP0", "0", 2.0), ("KEY_KPDOT", ".")], 18.5, 5.5)
    return keys


KEYS = build()
