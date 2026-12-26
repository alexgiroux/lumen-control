#!/usr/bin/env python3
"""Lights up the Razer Kraken V4 Pro LEDs (red, green, blue, white, then left side only) and prints every reply.

    python3 tools/kraken_light_test.py            # takes control of the lighting first (expected to work)
    python3 tools/kraken_light_test.py --no-mode  # frames only, without driver mode (for comparison)

Quit Lumen Control first, so that only one program talks to the headset."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import rc_chroma_model as cm  # noqa: E402
import rc_kraken as kr  # noqa: E402

STEPS = (("RED", [(255, 0, 0)] * 9), ("GREEN", [(0, 255, 0)] * 9), ("BLUE", [(0, 0, 255)] * 9),
         ("WHITE", [(255, 255, 255)] * 9), ("RED, 4 zones out of 9", [(255, 0, 0)] * 4 + [(0, 0, 0)] * 5))


def main(argv):
    path = kr.find_hidraw()
    print("hidraw (interface 4):", path or "not found")
    if not path:
        return 1
    take_control = "--no-mode" not in argv
    try:
        if take_control:
            reports = kr.lights_start() + kr.cmd_light_brightness(100)
            print("control + brightness: %d of %d reports confirmed" % (kr.send(reports, path), len(reports)))
        for name, colors in STEPS:
            print(">>> %s for 4 seconds: look at the LEDs" % name)
            fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
            try:
                end = time.monotonic() + 4
                while time.monotonic() < end:
                    os.write(fd, cm.kraken_report(colors))
                    time.sleep(0.1)
            finally:
                os.close(fd)
    except (kr.KrakenError, OSError) as e:
        print("Error:", e)
        return 1
    finally:
        if take_control:
            kr.send(kr.lights_stop(), path)
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
