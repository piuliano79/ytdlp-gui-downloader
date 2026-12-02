#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Paolo Iuliano
# Install yt-dlp Batch Downloader for the current user: app menu entry, icon and a
# "ytdlp-gui" command. No root needed.  Usage:
#   ./install.sh              install (or update after changes)
#   ./install.sh --uninstall  remove everything it installed
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN="$HOME/.local/bin"
APPDIR="$DATA/ytdlp-gui-downloader"
LAUNCHER="$BIN/ytdlp-gui"
DESKTOP="$DATA/applications/ytdlp-gui-downloader.desktop"
ICON="$DATA/icons/hicolor/256x256/apps/ytdlp-gui-downloader.png"

refresh_caches() {
    command -v update-desktop-database >/dev/null && update-desktop-database -q "$DATA/applications" 2>/dev/null || true
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t "$DATA/icons/hicolor" 2>/dev/null || true
}

if [ "${1:-}" = "--uninstall" ]; then
    rm -rf "$APPDIR" "$LAUNCHER" "$DESKTOP" "$ICON"
    refresh_caches
    echo "yt-dlp Batch Downloader removed. (Your settings are kept in ~/.config/ytdlp-gui-downloader)"
    exit 0
fi

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || {
    echo "Error: Python 3.10 or newer is needed"; exit 1; }
python3 -c "import tkinter" 2>/dev/null || {
    echo "Error: Tkinter is not installed (sudo apt install python3-tk)"; exit 1; }
command -v yt-dlp >/dev/null || echo "Note: yt-dlp is not in PATH. Install it, or choose its executable in the app."
command -v ffmpeg >/dev/null || echo "Note: ffmpeg is not installed: it is needed for MP3 (sudo apt install ffmpeg)."

# 1. copy the program
rm -rf "$APPDIR"
mkdir -p "$APPDIR" "$BIN" "$DATA/applications" "$(dirname "$ICON")"
cp -r "$SRC/ytdlp_gui" "$APPDIR/"
cp "$SRC/LICENSE" "$APPDIR/"
find "$APPDIR" -name __pycache__ -prune -exec rm -rf {} +

# 2. the command
cat > "$LAUNCHER" <<LAUNCH
#!/bin/sh
export PYTHONPATH="$APPDIR\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m ytdlp_gui "\$@"
LAUNCH
chmod +x "$LAUNCHER"

# 3. icon and app menu entry
cp "$SRC/ytdlp_gui/data/icon.png" "$ICON"
cat > "$DESKTOP" <<ENTRY
[Desktop Entry]
Type=Application
Name=yt-dlp Batch Downloader
GenericName=Video downloader
Comment=Download videos and playlists with yt-dlp
Comment[it]=Scarica video e playlist con yt-dlp
Exec=$LAUNCHER
Icon=ytdlp-gui-downloader
Terminal=false
Categories=AudioVideo;Network;
Keywords=youtube;yt-dlp;video;download;mp3;playlist;
StartupWMClass=ytdlp-gui
StartupNotify=true
ENTRY
chmod +x "$DESKTOP"
refresh_caches

echo "yt-dlp Batch Downloader installed."
echo "  Application menu: search for \"yt-dlp\""
echo "  From a terminal:  $LAUNCHER"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "  (add $BIN to your PATH to run it just as \"ytdlp-gui\")";; esac
