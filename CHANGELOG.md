# Changelog

All notable changes to yt-dlp Batch Downloader are listed here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.0.1] - 2026-12-02

First public release.

### Features
- Batch queue saved between sessions; paste links with right-click → *Paste* or Ctrl+V.
- Playlists expanded into their videos; a link to a video inside a playlist (`watch?v=…&list=…`) adds only that video.
- Video (best quality) or audio converted to MP3, with a warning when ffmpeg is missing.
- **Start / Pause / Resume / Stop**: Pause stops yt-dlp at once and Resume continues the same file;
  closing the window during a download asks first and stops yt-dlp and ffmpeg.
- Colored status of each video; *Start* again retries failed videos and skips completed ones.
- Metadata (title, duration, size), multi-selection, *Mark as pending*, *Remove completed*, reordering (Alt+↑/↓), Delete key.
- Live yt-dlp log with its error messages; resizable queue and log.
- *Help → About* with license and a "Buy me a coffee" link; *File → Open download folder*.
- Settings in the user's config folder (`~/.config/ytdlp-gui-downloader/`, `%APPDATA%` on Windows), saved atomically.
- `install.sh` (Linux application menu), `pyproject.toml` (`pip install`, `ytdlp-gui` command), tests and GitHub Actions CI.

### Security
- Only `http(s)://` links are accepted, and they are always passed to yt-dlp after `--`, so text pasted from the clipboard
  (for example `--exec=…`) can never become a yt-dlp option.

### Notes for users of the earlier, unversioned code
- A `config.json` left in the program folder is imported at the first start.
- `python3 app.py` still works; the code is now the `ytdlp_gui` package.

[Unreleased]: https://github.com/piuliano79/ytdlp-gui-downloader/compare/v0.0.1...HEAD
[0.0.1]: https://github.com/piuliano79/ytdlp-gui-downloader/releases/tag/v0.0.1
