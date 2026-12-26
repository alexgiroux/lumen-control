# Changelog

## 2026.12.26.1

- Kraken V4 Pro: the application reads the headset's state and only takes control of the LEDs again when it was lost. Doing it every 15 seconds made the LEDs blink.

## 2026.12.26 — first public version

### Fixed
- Speaker lighting was lost when settings were saved while the speakers were not detected.
- Devices plugged in after start-up, or whose serial number could not be read, now get their lighting back.
- Kraken V4 Pro: the LEDs now light up. Profiles no longer send the "LEDs off" command, and the application takes control of the LEDs before sending colors.
- Kraken V4 Pro: the custom equalizer uses preset 255 instead of 9 ("movie").

### Added
- Complete English interface.
- Kraken V4 Pro: LED brightness, game/chat balance and haptic profile are sent to the headset.
- Original emotes for the Kraken V4 Pro screen.
- Automated tests.

### Changed
- One name everywhere: Lumen Control. Settings are copied from `~/.config/razer-control`.
- Device access goes through udev `uaccess` rules; users are no longer added to the `input` group.
- Installing OpenRazer from the application now asks for a password.

### Removed
- Controls that did nothing (spatial sound selector, Razer Chroma button).
- Content taken from Razer software. See `CONTRIBUTING.md`.
