# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
import tempfile
import unittest
from unittest import mock

from ytdlp_gui import core


class TestUrls(unittest.TestCase):
    def test_valid(self):
        for u in ("https://www.youtube.com/watch?v=abc", "http://example.com/v/1"):
            self.assertTrue(core.is_valid_url(u), u)

    def test_rejects_options_and_junk(self):
        for u in ("--exec=rm -rf ~", "-o/tmp/x", "--exec", "file:///etc/passwd", "ftp://x/y",
                  "youtube.com/watch?v=x", "https://", " https://a.b", "https://a.b/x y", "", None, 5):
            self.assertFalse(core.is_valid_url(u), u)

    def test_split_clipboard(self):
        urls, rejected = core.split_clipboard(
            "https://a.com/1\n\n  https://a.com/2 \n--exec=touch /tmp/pwned\nhttps://a.com/1\nhello")
        self.assertEqual(urls, ["https://a.com/1", "https://a.com/2"])
        self.assertEqual(rejected, ["--exec=touch /tmp/pwned", "hello"])

    def test_playlist_detection(self):
        self.assertTrue(core.is_playlist_url("https://www.youtube.com/playlist?list=PL123"))
        self.assertTrue(core.is_playlist_url("https://music.youtube.com/playlist?list=PL123"))
        self.assertTrue(core.is_playlist_url("https://www.youtube.com/watch?list=PL123"))
        # a video played inside a playlist is one video
        self.assertFalse(core.is_playlist_url("https://www.youtube.com/watch?v=abc&list=PL123&index=3"))
        self.assertFalse(core.is_playlist_url("https://www.youtube.com/watch?v=abc"))
        self.assertFalse(core.is_playlist_url("https://youtu.be/abc?si=x"))

    def test_entry_url(self):
        self.assertEqual(core.entry_url({"url": "https://x.com/1"}), "https://x.com/1")
        self.assertEqual(core.entry_url({"id": "abcdefghijk"}), "https://www.youtube.com/watch?v=abcdefghijk")
        self.assertIsNone(core.entry_url({"id": "--exec=x"}))
        self.assertIsNone(core.entry_url({"url": "--exec=x"}))
        self.assertIsNone(core.entry_url({}))


class TestCommands(unittest.TestCase):
    def test_url_always_after_double_dash(self):
        for cmd in (core.build_playlist_cmd("y", "https://a/b"), core.build_metadata_cmd("y", "https://a/b"),
                    core.build_download_cmd("y", "https://a/b", "/out", core.MODE_MP3)):
            self.assertEqual(cmd[-2:], ["--", "https://a/b"])

    def test_download_cmd(self):
        video = core.build_download_cmd("y", "https://a/b", "/out", core.MODE_VIDEO)
        mp3 = core.build_download_cmd("y", "https://a/b", "/out", core.MODE_MP3)
        self.assertIn("--no-playlist", video)
        self.assertNotIn("-x", video)
        self.assertIn("-x", mp3)
        self.assertEqual(mp3[mp3.index("--audio-format") + 1], "mp3")
        self.assertEqual(video[video.index("-o") + 1], os.path.join("/out", core.OUTPUT_TEMPLATE))

    def test_resolve_executable(self):
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, "yt-dlp")
            with open(exe, "w") as f:
                f.write("#!/bin/sh\n")
            self.assertIsNone(core.resolve_executable(exe))  # not executable
            os.chmod(exe, 0o755)
            self.assertEqual(core.resolve_executable(exe), exe)
            with mock.patch.dict(os.environ, {"PATH": d}):
                self.assertEqual(core.resolve_executable("yt-dlp"), exe)
            self.assertIsNone(core.resolve_executable(os.path.join(d, "missing")))
            self.assertIsNone(core.resolve_executable(""))

    def test_app_dir(self):
        self.assertIsNone(core.app_dir())  # running from Python
        with mock.patch.object(core.sys, "frozen", True, create=True), \
                mock.patch.object(core.sys, "executable", os.path.join(os.sep, "apps", "ytdlp-gui.exe")):
            self.assertEqual(core.app_dir(), os.path.join(os.sep, "apps"))

    def test_tools_next_to_frozen_executable(self):
        with tempfile.TemporaryDirectory() as app, tempfile.TemporaryDirectory() as empty:
            exe = os.path.join(app, "yt-dlp")
            for name in ("yt-dlp", "ffmpeg"):
                with open(os.path.join(app, name), "w") as f:
                    f.write("#!/bin/sh\n")
                os.chmod(os.path.join(app, name), 0o755)
            with mock.patch.dict(os.environ, {"PATH": empty}):
                self.assertIsNone(core.resolve_executable("yt-dlp"))
                self.assertFalse(core.ffmpeg_available(None))
                with mock.patch.object(core, "app_dir", return_value=app):
                    self.assertEqual(core.resolve_executable("yt-dlp"), exe)
                    self.assertTrue(core.ffmpeg_available(None))
                    # ffmpeg next to yt-dlp: yt-dlp finds it by itself
                    self.assertIsNone(core.ffmpeg_location(exe))
                    # yt-dlp somewhere else: point it to the program's folder
                    self.assertEqual(core.ffmpeg_location(os.path.join(empty, "yt-dlp")), app)

    def test_download_cmd_ffmpeg_location(self):
        cmd = core.build_download_cmd("y", "https://a/b", "/out", core.MODE_MP3, ffmpeg_dir="/apps")
        self.assertEqual(cmd[cmd.index("--ffmpeg-location") + 1], "/apps")
        self.assertEqual(cmd[-2:], ["--", "https://a/b"])
        self.assertNotIn("--ffmpeg-location", core.build_download_cmd("y", "https://a/b", "/out", core.MODE_MP3))


class TestFormatting(unittest.TestCase):
    def test_duration(self):
        self.assertEqual(core.format_duration(61), "01:01")
        self.assertEqual(core.format_duration(3700.5), "01:01:40")
        for bad in (None, 0, -3, "12", True):
            self.assertEqual(core.format_duration(bad), "N/A")

    def test_size(self):
        self.assertEqual(core.format_size(5 * 1024 * 1024), "5.0 MB")
        self.assertEqual(core.format_size(3 * 1024 ** 3), "3.00 GB")
        self.assertEqual(core.format_size(None), "N/A")

    def test_title_from_destination(self):
        self.assertEqual(core.title_from_destination("[download] Destination: /o/My Song [abc-DEF_123].webm"), "My Song")
        self.assertEqual(core.title_from_destination("[download] Destination: /o/Clip [x1].f137.mp4"), "Clip")
        self.assertIsNone(core.title_from_destination("[download]  10.0% of 3MiB"))


class TestConfig(unittest.TestCase):
    def test_round_trip_and_cleaning(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "config.json")
            core.save_config({"exe_path": "yt-dlp", "download_mode": "mp3", "queue": [
                {"title": 1984, "url": "https://a.com/1", "status": "Completed OK"},
                {"title": "x", "url": "https://a.com/2", "status": "Downloading..."},
                {"title": "evil", "url": "--exec=x", "status": "Pending"},
                "garbage",
            ]}, path)
            cfg = core.load_config(path)
            self.assertEqual(cfg["download_mode"], "mp3")
            self.assertEqual([q["url"] for q in cfg["queue"]], ["https://a.com/1", "https://a.com/2"])
            self.assertEqual(cfg["queue"][0]["title"], "1984")
            self.assertEqual(cfg["queue"][1]["status"], core.STATUS_PENDING)

    def test_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            with open(path, "w") as f:
                f.write("{not json")
            with mock.patch.object(core, "legacy_config_paths", return_value=[]):
                cfg = core.load_config(path)
            self.assertEqual(cfg["queue"], [])
            self.assertEqual(cfg["download_mode"], core.MODE_VIDEO)

    def test_legacy_import(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.path.join(d, "old.json")
            other = os.path.join(d, "other.json")
            with open(old, "w") as f:
                json.dump({"exe_path": "/x/yt-dlp", "queue": []}, f)
            with open(other, "w") as f:
                json.dump({"name": "some other app"}, f)
            new = os.path.join(d, "new", "config.json")
            with mock.patch.object(core, "legacy_config_paths", return_value=[other, old]):
                self.assertEqual(core.load_config(new)["exe_path"], "/x/yt-dlp")

    def test_config_dir_xdg(self):
        if os.name == "nt":
            self.skipTest("Linux/macOS only")
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/tmp/xdg"}), mock.patch("sys.platform", "linux"):
            self.assertEqual(core.config_dir(), "/tmp/xdg/ytdlp-gui-downloader")


if __name__ == "__main__":
    unittest.main()
