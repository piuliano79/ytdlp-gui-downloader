# Contributing to yt-dlp Batch Downloader

Thanks for helping! Bug reports and pull requests are welcome.

## Reporting a bug

Open an issue with:

- what you did, what you expected and what happened instead;
- the relevant lines of the log (you can select and copy them);
- your operating system, `python3 --version`, `yt-dlp --version` and the app version (*Help → About*).

Many download errors come from yt-dlp itself or from an outdated yt-dlp: update it (`yt-dlp -U`) and try the same link
from a terminal before opening an issue here. Problems with a specific site belong to the
[yt-dlp issue tracker](https://github.com/yt-dlp/yt-dlp/issues).

**Security problems** should not go in a public issue: use GitHub's
[private vulnerability reporting](https://github.com/piuliano79/ytdlp-gui-downloader/security/advisories/new) instead.

## Getting started

```bash
git clone https://github.com/piuliano79/ytdlp-gui-downloader.git
cd ytdlp-gui-downloader
python3 -m ytdlp_gui
```

Requirements: Python ≥ 3.10 with Tkinter, yt-dlp, ffmpeg.

## Code layout

- `ytdlp_gui/core.py` — everything that does not need Tk: URL checks, yt-dlp command lines, config, formatting.
  Keep logic here, where it is easy to test.
- `ytdlp_gui/gui.py` — the window. Tk may only be used from the main thread: background threads talk to it through
  `call_ui()` / `run_on_ui()`, never by touching widgets directly.
- `tests/` — `test_core.py` (plain unit tests) and `test_gui.py` (the real window driven with `tests/fake_ytdlp.py`).
- `tools/screenshot.py` — regenerates `docs/screenshot.png`.

## Running the tests

```bash
xvfb-run -a python3 -m unittest discover -s tests -t . -v
```

Without `xvfb-run` (and without a display) the window tests are skipped.

## Pull requests

- One topic per pull request; add or update tests for what you change.
- Every command passed to yt-dlp must end with `"--", url`, and every URL must pass `core.is_valid_url()`.
- Add a line under *Unreleased* in `CHANGELOG.md`.
- By contributing you agree that your code is released under the GPL-3.0-or-later license of the project.
