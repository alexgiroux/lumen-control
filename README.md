<p align="center"><img src="docs/images/icon.png" width="96" alt=""></p>
<h1 align="center">Lumen Control</h1>
<p align="center">Lighting, key remapping, macros and per-application profiles for Razer devices on Linux, built on <a href="https://openrazer.github.io">OpenRazer</a>.</p>
<p align="center"><a href="README.fr.md">Français</a></p>

![The lighting studio with seven devices](docs/images/studio.png)

> Lumen Control is an independent project. It is **not affiliated with or endorsed by Razer Inc.** Razer, Chroma, Synapse and the product names are trademarks of Razer Inc., used here only to say which hardware is supported.

## What it does

- **Lighting studio.** Place your devices on a canvas, paint each LED, and stack effect layers that run across all of them.
- **Audio visualizer.** The lighting follows the computer's sound.
- **Key and button remapping**, with a second layer (Hypershift) and macros.
- **Per-application profiles.** A profile, its key assignments and its lighting turn on when a program comes to the front.
- **Runs in the background** from the notification area and restores everything at login.
- **51 interface languages.** French is the source language and English is complete. The other 49 are partial, and corrections are welcome.

## Devices

| Device | Through | State |
| --- | --- | --- |
| Nommo Chroma, Base Station Chroma, Tartarus V2 | OpenRazer | Works on the author's hardware |
| Basilisk V3 Pro and DeathStalker V2 Pro paired to a HyperFlux V2 mat | Lumen Control | Lighting, brightness, battery, DPI, polling rate, pairing, charge limit |
| Kraken V4 Pro | Lumen Control | Lighting, settings and part of the screen work. [Details and open problems](docs/openrazer/KRAKEN_AND_HYPERFLUX.md) |
| Other devices supported by OpenRazer | OpenRazer | Should work, not tested. [Tell us](../../issues) |

![Keypad remapping](docs/images/keypad.png)

## Install

Tested on Ubuntu 26.10 with GNOME on Wayland.

1. Install [OpenRazer](https://openrazer.github.io/#download).
2. Download the `.deb` file from the [releases page](../../releases).
3. Run:

   ```sh
   sudo apt install ./lumen-control_*_all.deb
   ```

4. Log out and back in, then open Lumen Control.

On GNOME with Wayland, the first launch installs a small extension that tells the application which window is in front. Per-application profiles need it, and it starts working at your next login.

### From source

You need Python 3.11 or later, PyQt6, python-evdev, dbus-python and the OpenRazer Python library.

```sh
python3 src/lumen_control.py     # run without installing
make test                        # run the tests (needs pytest)
make deb                         # build the package into dist/
```

`sudo make install` works on other distributions. Reload the udev rules afterwards.

## Permissions

- The udev rules give the **logged-in user** access to Razer input devices, the two Razer devices listed above, and `uinput` for remapping. Nobody is added to the `input` group.
- The remapping daemon only grabs devices whose name contains "razer". It runs as your user.
- Installing or updating OpenRazer from the application asks for an administrator password.
- Nothing is sent over the network.

## If something is wrong

- **No device found:** check that `openrazer-daemon` is running, then log out and back in.
- **Per-application profiles do nothing:** use *Test detection* in the *Linked games* tab.
- **Logs:** `~/.config/lumen-control/startup.log` and `daemon.log`. Remove serial numbers before posting them.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Device reports, translations and code are all welcome.

## Credits

- [OpenRazer](https://github.com/openrazer/openrazer), which makes all of this possible.
- [RGBLizard/razer-kraken-v4-pro-linux](https://github.com/RGBLizard/razer-kraken-v4-pro-linux), whose captures and notes explained how to light the Kraken V4 Pro and serve as references in our tests.
- [HyperFlux Next V2](https://github.com/hyperflux-next/hyperflux-next-v2), the full Linux support for the HyperFlux V2 receiver.

Written with the help of an AI assistant (Claude), and tested on the author's own hardware.

## License

[GPL-2.0-or-later](LICENSE), like OpenRazer.
