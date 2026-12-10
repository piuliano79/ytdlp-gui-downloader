# yt-dlp Batch Downloader

<img src="ytdlp_gui/data/icon.png" width="96" align="right" alt="">

[![tests](https://github.com/piuliano79/ytdlp-gui-downloader/actions/workflows/tests.yml/badge.svg)](https://github.com/piuliano79/ytdlp-gui-downloader/actions/workflows/tests.yml)
[![License: GPL v3+](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)

A small desktop GUI for [yt-dlp](https://github.com/yt-dlp/yt-dlp), written in Python and Tkinter.
Paste links or whole playlists, choose video or MP3, and download them one after the other.
It runs on Linux, Windows and macOS.

![Main window: download queue with status of each video, and yt-dlp's live output](docs/screenshot.png)

## Features

- **Batch queue**: paste one or many links at once (right-click → *Paste*, or **Ctrl+V**).
  The queue is saved and comes back at the next start.
- **Playlists**: a playlist link is expanded into its videos. A link to a video played *inside* a playlist
  (`watch?v=…&list=…`) adds only that video.
- **Video or MP3**: best-quality video, or audio converted to MP3 (needs ffmpeg).
- **Start / Pause / Resume / Stop**: Pause stops yt-dlp right away; Resume continues the same file from where it stopped.
  Stop ends the queue. Closing the window during a download asks first and stops yt-dlp too.
- **Status of each video**: pending, downloading, completed or error, in color. Pressing *Start* again retries the failed ones
  and skips the completed ones (right-click → *Mark as pending* to download one again).
- **Metadata**: right-click → *Refresh video metadata* fills in title, duration and estimated size.
- **Live log** with yt-dlp's own output, including its error messages.
- Reorder the queue with the ▲/▼ buttons or **Alt+↑/↓**; **Delete** removes the selected links.

Only `http://` and `https://` links are accepted: any other line in the clipboard is ignored and listed in the log,
and links are always passed to yt-dlp after `--`, so text in the clipboard can never become a yt-dlp option.

## Requirements

- Python ≥ 3.10 with Tkinter (on Debian/Ubuntu: `sudo apt install python3-tk`)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp#installation): in PATH, or choose its executable in the app
- [ffmpeg](https://ffmpeg.org/download.html): needed for MP3 and to merge the best video and audio streams.
  On Windows it can also sit in the same folder as `yt-dlp.exe` or as `ytdlp-gui.exe`.

Keep yt-dlp up to date (`yt-dlp -U`, or `pip install -U yt-dlp`): sites change often and old versions stop working.

## Installation

### Linux (application menu)

```bash
git clone https://github.com/piuliano79/ytdlp-gui-downloader.git
cd ytdlp-gui-downloader
./install.sh
```

This creates the `~/.local/bin/ytdlp-gui` command, the icon and a *yt-dlp Batch Downloader* entry in the application menu.
Run `./install.sh` again to update, `./install.sh --uninstall` to remove it.

### With pip (any system)

```bash
pip install "ytdlp-gui-downloader[yt-dlp] @ git+https://github.com/piuliano79/ytdlp-gui-downloader.git"
ytdlp-gui
```

The `[yt-dlp]` extra also installs yt-dlp itself in the same environment.

### Running from the source folder

```bash
python3 -m ytdlp_gui      # or: python3 app.py
```

## Where the settings are

The queue, the paths and the window size are saved in:

| System  | File |
|---------|------|
| Linux   | `~/.config/ytdlp-gui-downloader/config.json` |
| Windows | `%APPDATA%\ytdlp-gui-downloader\config.json` |
| macOS   | `~/Library/Application Support/ytdlp-gui-downloader/config.json` |

A `config.json` left in the program folder by the earlier code is imported at the first start.

## Building a Windows executable

On Windows, from the source folder:

```bash
pip install -r requirements-dev.txt
pyinstaller ytdlp-gui.spec
```

The result is a single file, `dist\ytdlp-gui.exe`, with the program icon and its version number.
The recipe is in [`ytdlp-gui.spec`](ytdlp-gui.spec).

`yt-dlp.exe` and `ffmpeg.exe` are not included: put them in the same folder as `ytdlp-gui.exe`, or in PATH.
The program looks for them there first, and passes that folder to yt-dlp so it finds ffmpeg too.

## Tests

```bash
python3 -m unittest discover -s tests -t . -v            # window tests are skipped without a display
xvfb-run -a python3 -m unittest discover -s tests -t . -v # everything, on a headless Linux machine
```

The window tests use a fake yt-dlp (`tests/fake_ytdlp.py`), so they need no network.
The same tests run on GitHub Actions at every push.

## Contributing

Bug reports and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).
What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

## Legal note

This program is only a graphical front end: the downloads are done by yt-dlp.
Download only content you have the right to download, and respect the terms of service of the sites you use.

## Support

If you find it useful you can [buy me a coffee](https://paypal.me/caino79) ☕ — the link is also in *Help → About*.

## License

Copyright © 2026 Paolo Iuliano.

yt-dlp Batch Downloader is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, either version 3 of the License,
or (at your option) any later version. It is distributed WITHOUT ANY WARRANTY. See [LICENSE](LICENSE) for the full text.

yt-dlp and ffmpeg are separate projects with their own licenses.
