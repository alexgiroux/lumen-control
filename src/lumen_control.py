#!/usr/bin/env python3
"""Lumen Control — éclairage, touches, macros et profils des appareils Razer sous Linux.

    python3 lumen_control.py          # ouvre l'interface
    python3 lumen_control.py --apply  # réapplique le dernier éclairage / DPI (sans fenêtre, pour l'autostart)
"""
import sys


def main():
    if "--apply" in sys.argv:
        import rc_backend
        rc_backend.cli_apply()
        return
    try:
        import PyQt6  # noqa: F401
    except ImportError:
        sys.exit("PyQt6 manquant : sudo apt install python3-pyqt6   (ou : pip install PyQt6)")
    from rc_app import run
    run()


if __name__ == "__main__":
    main()
