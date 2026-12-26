# Lumen Control: introduction for the OpenRazer team

## In short

Lumen Control is a free graphical application for Razer devices on Linux. It uses the OpenRazer daemon and Python library for lighting, and adds per-LED painting, effects that span several devices, key remapping, macros and per-application profiles.

We would like to:

1. **be listed in the "Applications" section** of the OpenRazer website;
2. **share what we learned** about the Kraken V4 Pro and the HyperFlux V2, in [a separate document](KRAKEN_AND_HYPERFLUX.md).

![The lighting studio](../images/studio.png)

## How it uses OpenRazer

| Need | What we call |
| --- | --- |
| Find devices | `DeviceManager().devices`, and `getDevices` over D-Bus to notice when one is plugged in |
| Per-LED lighting | `fx.advanced.matrix` and `draw()`, about 10 frames per second |
| Whole-device effects | `fx.static`, `fx.spectrum`, `fx.wave` and similar |
| Brightness, DPI, polling rate, battery | The matching device properties |

The application does not modify OpenRazer. Two devices that OpenRazer does not support yet are driven directly through `hidraw`: the HyperFlux V2 mat (`1532:00cf`) and the Kraken V4 Pro (`1532:0568`). If OpenRazer gains support for them, we will switch to it.

## What is tested

- **Through OpenRazer 3.12.4:** Nommo Chroma, Base Station Chroma, Tartarus V2.
- **Directly:** Basilisk V3 Pro and DeathStalker V2 Pro through the HyperFlux V2, and the Kraken V4 Pro in part.
- **System:** Ubuntu 26.10, GNOME on Wayland. Other systems have not been tested.
- **Automated tests** cover the reports sent to the Kraken, saving and restoring the lighting, and the translations.

## What a listing would contain

```yaml
        - name: Lumen Control
          url: https://github.com/alexgiroux/lumen-control
          logo: /img/apps/lumen-control.svg
          technologies:
            - Python, Qt 6
            - Tray Applet
```

The logo is our own drawing: [`docs/images/lumen-control.svg`](../images/lumen-control.svg).

## Good to know

- **License:** GPL-2.0-or-later, like OpenRazer.
- **Independence:** the application says it is not affiliated with Razer, and contains no image, font or text from Razer software.
- **Security:** only the logged-in user gets access to the devices. Nothing is sent over the network.
- **How it was made:** by one person, with the help of an AI assistant (Claude). The hardware results come from real devices.
- **Age:** this is the first public version, so expect some rough edges.

## Pull request text

**Title:** Apps: Add Lumen Control

> Hi! Lumen Control is a GPL-2.0-or-later application for Razer devices on Linux, written in Python and Qt 6. It uses OpenRazer for per-LED lighting and adds effect layers across devices, key remapping, macros and per-application profiles.
>
> I tested it on Ubuntu 26.10 with a Nommo Chroma, a Base Station Chroma and a Tartarus V2 through OpenRazer 3.12.4. It is not affiliated with Razer Inc. The logo is original.
>
> Would you be open to listing it on the website? I'm happy to change anything. Thank you for OpenRazer!
