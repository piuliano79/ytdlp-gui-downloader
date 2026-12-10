# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Paolo Iuliano
"""Logic that does not need Tk: URL checks, yt-dlp command lines, config, formatting."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
from urllib.parse import parse_qs, urlparse

from . import APP_ID

# Queue item states. They are saved in the config file, so keep the strings stable.
STATUS_PENDING = "Pending"
STATUS_DOWNLOADING = "Downloading..."
STATUS_PAUSED = "Paused"
STATUS_STOPPED = "Stopped"
STATUS_DONE = "Completed OK"
STATUS_ERROR = "Error"

MODE_VIDEO = "video"
MODE_MP3 = "mp3"

OUTPUT_TEMPLATE = "%(title)s [%(id)s].%(ext)s"


# --- URLs -------------------------------------------------------------------

def is_valid_url(text):
    """True only for http(s) URLs with a host.

    Everything that reaches yt-dlp's command line goes through this check, so a
    line such as ``--exec=...`` pasted from the clipboard can never become an option.
    """
    if not isinstance(text, str) or not text or text != text.strip():
        return False
    if any(c.isspace() for c in text):
        return False
    try:
        parsed = urlparse(text)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def split_clipboard(text):
    """Split clipboard text into (valid URLs, rejected lines), keeping order and dropping duplicates."""
    urls, rejected, seen = [], [], set()
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if is_valid_url(line):
            if line not in seen:
                seen.add(line)
                urls.append(line)
        else:
            rejected.append(line)
    return urls, rejected


def is_playlist_url(url):
    """True for links that point to a playlist rather than to one video.

    ``watch?v=ID&list=...`` is a single video played inside a playlist: only that video
    is added (and downloaded, thanks to ``--no-playlist``).
    """
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    path = parsed.path.rstrip("/").lower()
    if path.endswith("/playlist"):
        return True
    return "list" in query and "v" not in query and not path.startswith("/shorts/")


def entry_url(entry):
    """URL of one entry of ``yt-dlp --flat-playlist -J`` output, or None."""
    for key in ("url", "webpage_url"):
        value = entry.get(key)
        if is_valid_url(value):
            return value
    vid = entry.get("id")
    if vid and (entry.get("ie_key") in (None, "Youtube")) and re.fullmatch(r"[\w-]{6,20}", str(vid)):
        return f"https://www.youtube.com/watch?v={vid}"
    return None


# --- yt-dlp command lines -------------------------------------------------------
# Every command ends with "--" followed by the URL, so the URL is never read as an option.

def build_playlist_cmd(exe, url):
    return [exe, "--flat-playlist", "--yes-playlist", "-J", "--", url]


def build_metadata_cmd(exe, url):
    return [exe, "--no-playlist", "-J", "--", url]


def build_download_cmd(exe, url, out_dir, mode, ffmpeg_dir=None):
    cmd = [exe, "--no-playlist", "--newline", "-o", os.path.join(out_dir, OUTPUT_TEMPLATE)]
    if ffmpeg_dir:
        cmd += ["--ffmpeg-location", ffmpeg_dir]
    if mode == MODE_MP3:
        cmd += ["-x", "--audio-format", "mp3"]
    return cmd + ["--", url]


def default_exe_name():
    return "yt-dlp.exe" if os.name == "nt" else "yt-dlp"


def app_dir():
    """Folder of the Windows executable built with PyInstaller, where yt-dlp.exe and ffmpeg.exe can sit.
    None when running from Python."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return None


def _runnable(path):
    return os.path.isfile(path) and os.access(path, os.X_OK)


def resolve_executable(path):
    """Full path of the yt-dlp executable, or None if it cannot be run.

    Accepts a full path, or a bare command name looked up next to the program's executable (see app_dir())
    and then in PATH.
    """
    path = (path or "").strip()
    if not path:
        return None
    path = os.path.expanduser(path)
    if _runnable(path):
        return os.path.abspath(path)
    if os.sep not in path and (os.altsep is None or os.altsep not in path):
        folder = app_dir()
        if folder and _runnable(os.path.join(folder, path)):
            return os.path.join(folder, path)
        return shutil.which(path)
    return None


def _ffmpeg_in(folder):
    return bool(folder) and any(os.path.isfile(os.path.join(folder, n)) for n in ("ffmpeg", "ffmpeg.exe"))


def ffmpeg_location(exe_path):
    """Folder to pass to yt-dlp with --ffmpeg-location, or None when yt-dlp finds ffmpeg by itself
    (in PATH or next to yt-dlp) or ffmpeg is nowhere."""
    if shutil.which("ffmpeg") or (exe_path and _ffmpeg_in(os.path.dirname(exe_path))):
        return None
    folder = app_dir()
    return folder if _ffmpeg_in(folder) else None


def ffmpeg_available(exe_path):
    """ffmpeg is in PATH, next to yt-dlp, or next to the program's executable (see app_dir())."""
    return bool(shutil.which("ffmpeg") or (exe_path and _ffmpeg_in(os.path.dirname(exe_path)))
                or ffmpeg_location(exe_path))


# --- processes -------------------------------------------------------------------

def popen_kwargs():
    """Arguments for subprocess.Popen: UTF-8 text, no console window on Windows,
    and a process group of its own so it can be stopped together with ffmpeg."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    kwargs = {"text": True, "encoding": "utf-8", "errors": "replace", "env": env}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return kwargs


def kill_process_tree(proc):
    """Stop a process started with popen_kwargs() and everything it started."""
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        pass


# --- formatting ------------------------------------------------------------------

def format_duration(seconds):
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds <= 0:
        return "N/A"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def format_size(bytes_val):
    if isinstance(bytes_val, bool) or not isinstance(bytes_val, (int, float)) or bytes_val <= 0:
        return "N/A"
    mb = bytes_val / (1024 * 1024)
    return f"{mb:.1f} MB" if mb < 1024 else f"{mb / 1024:.2f} GB"


_DEST_RE = re.compile(r"^\[(?:download|ExtractAudio)\] Destination:\s*(.+)$")


def title_from_destination(line):
    """Title from a ``[download] Destination: <file>`` line, without extension and ``[id]``."""
    m = _DEST_RE.match(line.strip())
    if not m:
        return None
    name = os.path.splitext(os.path.basename(m.group(1).strip()))[0]
    name = re.sub(r"\.f\d+$", "", name)           # format suffix of split video/audio files
    name = re.sub(r"\s*\[[\w-]+\]$", "", name)    # the " [id]" added by OUTPUT_TEMPLATE
    return name or None


# --- configuration -------------------------------------------------------------------

def config_dir():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, APP_ID)


def config_path():
    return os.path.join(config_dir(), "config.json")


def legacy_config_paths():
    """Where the earlier, unversioned code kept config.json: the folder the app was started from,
    or the source folder."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = [os.path.join(os.getcwd(), "config.json"), os.path.join(here, "config.json")]
    return list(dict.fromkeys(os.path.abspath(p) for p in paths))


def default_output_dir():
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    return downloads if os.path.isdir(downloads) else os.path.expanduser("~")


def load_config(path=None):
    """Read the config. On first start, import an old config.json if one is found."""
    path = path or config_path()
    candidates = [path] if os.path.exists(path) else legacy_config_paths()
    for candidate in candidates:
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                data = json.load(f)
            # an old file is imported only if it really is ours
            if isinstance(data, dict) and (candidate == path or "exe_path" in data or "queue" in data):
                return clean_config(data)
        except (OSError, ValueError):
            continue
    return clean_config({})


def clean_config(data):
    """Keep only well-formed values, so a hand-edited or old file cannot crash the app."""
    out = {}
    for key in ("exe_path", "output_path", "geometry"):
        if isinstance(data.get(key), str):
            out[key] = data[key]
    out["download_mode"] = data.get("download_mode") if data.get("download_mode") in (MODE_VIDEO, MODE_MP3) else MODE_VIDEO
    queue = []
    for item in data.get("queue") or []:
        if not isinstance(item, dict) or not is_valid_url(item.get("url")):
            continue
        status = item.get("status")
        if status not in (STATUS_DONE, STATUS_ERROR):
            status = STATUS_PENDING   # an interrupted download starts again from its .part file
        queue.append({
            "title": str(item.get("title") or item["url"]),
            "url": item["url"],
            "duration": str(item.get("duration") or "N/A"),
            "size": str(item.get("size") or "N/A"),
            "status": status,
        })
    out["queue"] = queue
    return out


def save_config(data, path=None):
    """Write the config atomically (a crash while saving cannot leave half a file)."""
    path = path or config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    os.replace(tmp, path)
