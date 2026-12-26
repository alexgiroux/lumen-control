# Contributing

Issues and pull requests are welcome, in English or French.

## Reporting a device

Say which device it is, its USB ID (`lsusb`), your distribution, and what works or does not. **Remove serial numbers** from logs and captures.

## Code

- Run `make test` and `ruff check` before opening a pull request.
- Comments and interface texts are written in French, and `src/i18n/` translates the interface. A new text needs a line at the end of both `fr.txt` and `en.txt`, on the same line number.
- Report builders are pure functions. When you add a command, add a test with the bytes from a capture.

| Files | Role |
| --- | --- |
| `lumen_control.py`, `rc_app.py` | Start-up and main window |
| `lumen_remap.py`, `rc_remap_ui.py`, `rc_common.py` | Remapping daemon, its pages, shared settings |
| `rc_chroma*.py` | Lighting studio, effects, visualizer, output to devices |
| `rc_hyperflux*.py` | HyperFlux V2 mat and the devices paired to it |
| `rc_kraken*.py` | Kraken V4 Pro |

## What must stay out of the repository

Images, fonts, sounds, screen languages, emotes or text taken from Razer software. The application can load a person's own copies from `~/.local/share/lumen-control/extras/`, but this project does not distribute them.
