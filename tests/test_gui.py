# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end tests of the window, with tests/fake_ytdlp.py in place of yt-dlp.
Need a display: on a headless machine run them with xvfb-run."""
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

try:
    import tkinter as tk
    _root = tk.Tk()
    _root.destroy()
    HAVE_DISPLAY = True
except Exception:
    HAVE_DISPLAY = False

from ytdlp_gui import core

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_ytdlp.py")


@unittest.skipUnless(HAVE_DISPLAY and os.name != "nt", "needs a display (use xvfb-run) and POSIX")
class TestGui(unittest.TestCase):
    def setUp(self):
        from ytdlp_gui.gui import YtDlpGui
        self.tmp = tempfile.mkdtemp()
        self.out = os.path.join(self.tmp, "out")
        os.mkdir(self.out)
        self.exe = os.path.join(self.tmp, "yt-dlp")
        with open(self.exe, "w") as f:
            f.write(f"#!/bin/sh\nexec '{sys.executable}' '{FAKE}' \"$@\"\n")
        os.chmod(self.exe, os.stat(self.exe).st_mode | stat.S_IXUSR)
        self.calls = os.path.join(self.tmp, "calls.log")
        self.env = mock.patch.dict(os.environ, {"FAKE_YTDLP_LOG": self.calls, "FAKE_YTDLP_SLEEP": "0",
                                                "FAKE_YTDLP_STEPS": "1"})
        self.env.start()
        self.cfg = os.path.join(self.tmp, "cfg", "config.json")
        core.save_config({"exe_path": self.exe, "output_path": self.out, "download_mode": "video", "queue": []}, self.cfg)
        self.boxes = mock.patch.multiple("tkinter.messagebox", showwarning=mock.DEFAULT, showerror=mock.DEFAULT,
                                         showinfo=mock.DEFAULT, askyesno=mock.DEFAULT)
        self.mb = self.boxes.start()
        self.mb["askyesno"].return_value = True
        self.root = tk.Tk()
        self.app = YtDlpGui(self.root, config_file=self.cfg)

    def tearDown(self):
        if not self.app.closing:
            self.app.stop_requested = True
            core.kill_process_tree(self.app.current_proc)
            self.app.shutdown()
        self.boxes.stop()
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def pump(self, cond, timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            self.root.update()
            if cond():
                return
            time.sleep(0.02)
        self.fail("timed out")

    def paste(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.app.paste_links_from_clipboard()

    def statuses(self):
        return [self.app.items[i]["status"] for i in self.app.tree.get_children()]

    def test_paste_rejects_options_and_expands_playlists(self):
        self.paste("--exec=touch /tmp/pwned\nhttps://www.youtube.com/watch?v=ccccccccccc&list=PLx\n"
                   "https://www.youtube.com/playlist?list=PLx")
        self.pump(lambda: len(self.app.items) == 3)
        urls = [self.app.items[i]["url"] for i in self.app.tree.get_children()]
        self.assertEqual(urls, ["https://www.youtube.com/watch?v=ccccccccccc&list=PLx",
                                "https://www.youtube.com/watch?v=aaaaaaaaaaa",
                                "https://www.youtube.com/watch?v=bbbbbbbbbbb"])
        self.assertEqual(self.app.items[self.app.tree.get_children()[2]]["title"], "1984")
        self.assertIn("--exec=touch /tmp/pwned", self.app.txt_log.get("1.0", "end"))
        with open(self.calls) as f:
            calls = [json.loads(line) for line in f]
        self.assertEqual(len(calls), 1)  # only the playlist was read

    def test_download_queue(self):
        self.paste("https://x.com/v?id=ddddddddddd\nhttps://x.com/fail\nhttps://x.com/v?id=eeeeeeeeeee")
        self.pump(lambda: len(self.app.items) == 3)
        self.app.handle_action_button()
        self.pump(lambda: not self.app.running)
        self.assertEqual(self.statuses(), [core.STATUS_DONE, core.STATUS_ERROR, core.STATUS_DONE])
        self.assertEqual(sorted(os.listdir(self.out)),
                         ["Video ddddddddddd [ddddddddddd].mp4", "Video eeeeeeeeeee [eeeeeeeeeee].mp4"])
        first = self.app.items[self.app.tree.get_children()[0]]
        self.assertEqual(first["title"], "Video ddddddddddd")
        with open(self.cfg) as f:
            saved = json.load(f)
        self.assertEqual([q["status"] for q in saved["queue"]], self.statuses())
        # Start again: only the failed one is tried
        open(self.calls, "w").close()
        self.app.handle_action_button()
        self.pump(lambda: not self.app.running)
        with open(self.calls) as f:
            self.assertEqual([json.loads(line)[-1] for line in f], ["https://x.com/fail"])

    def test_pause_resume_and_stop(self):
        os.environ["FAKE_YTDLP_STEPS"] = "200"
        os.environ["FAKE_YTDLP_SLEEP"] = "0.05"
        self.paste("https://x.com/v?id=fffffffffff\nhttps://x.com/v?id=ggggggggggg")
        self.pump(lambda: len(self.app.items) == 2)
        self.app.handle_action_button()
        self.pump(lambda: self.app.current_proc is not None)
        proc = self.app.current_proc
        self.app.handle_action_button()   # pause
        self.pump(lambda: self.statuses()[0] == core.STATUS_PAUSED)
        self.assertIsNotNone(proc.poll())  # yt-dlp really stopped
        self.assertEqual(self.app.btn_action.cget("text"), "Resume")
        self.app.handle_action_button()   # resume: the same video starts again
        self.pump(lambda: self.app.current_proc is not None and self.app.current_proc is not proc)
        self.assertEqual(self.statuses()[0], core.STATUS_DOWNLOADING)
        # the video being downloaded cannot be removed
        self.app.tree.selection_set(self.app.tree.get_children()[0])
        self.app.remove_selected_link()
        self.assertEqual(len(self.app.items), 2)
        self.app.stop_download()
        self.pump(lambda: not self.app.running)
        self.assertEqual(self.statuses(), [core.STATUS_STOPPED, core.STATUS_PENDING])
        self.assertEqual(str(self.app.btn_stop.cget("state")), "disabled")

    def test_close_while_downloading_kills_yt_dlp(self):
        os.environ["FAKE_YTDLP_STEPS"] = "200"
        os.environ["FAKE_YTDLP_SLEEP"] = "0.05"
        self.paste("https://x.com/v?id=hhhhhhhhhhh")
        self.pump(lambda: len(self.app.items) == 1)
        self.app.handle_action_button()
        self.pump(lambda: self.app.current_proc is not None)
        proc = self.app.current_proc
        self.app.on_close()
        self.assertIsNotNone(proc.poll())
        with open(self.cfg) as f:
            self.assertEqual(json.load(f)["queue"][0]["status"], core.STATUS_STOPPED)

    def test_metadata_and_about(self):
        self.paste("https://x.com/v?id=iiiiiiiiiii")
        self.pump(lambda: len(self.app.items) == 1)
        self.app.tree.selection_set(self.app.tree.get_children())
        self.app.refresh_selected_metadata()
        self.pump(lambda: self.statuses() and self.app.items[self.app.tree.get_children()[0]]["duration"] == "02:05")
        item = self.app.items[self.app.tree.get_children()[0]]
        self.assertEqual((item["title"], item["size"]), ("Title iiiiiiiiiii", "5.0 MB"))
        win = self.app.show_about()
        self.root.update()
        win.destroy()

    def test_missing_executable(self):
        self.app.exe_path_var.set(os.path.join(self.tmp, "nope"))
        self.paste("https://x.com/v?id=jjjjjjjjjjj")
        self.pump(lambda: len(self.app.items) == 1)
        self.app.handle_action_button()
        self.assertTrue(self.mb["showerror"].called)
        self.assertFalse(self.app.running)


if __name__ == "__main__":
    unittest.main()
