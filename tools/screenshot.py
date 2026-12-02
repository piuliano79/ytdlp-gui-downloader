#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regenerate docs/screenshot.png with demo data (needs Pillow). On a headless machine:
    xvfb-run -a -s "-screen 0 1280x900x24" python3 tools/screenshot.py
"""
import os
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import ImageGrab  # noqa: E402

from ytdlp_gui import core  # noqa: E402
from ytdlp_gui.gui import YtDlpGui  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "screenshot.png")
QUEUE = [
    ("Lecture 1 - Introduction", "03:12", "41.2 MB", core.STATUS_DONE),
    ("Lecture 2 - Getting started", "12:48", "118.6 MB", core.STATUS_DONE),
    ("Lecture 3 - Working with files", "18:05", "160.3 MB", core.STATUS_DOWNLOADING),
    ("Lecture 4 - Tips and tricks", "09:31", "88.0 MB", core.STATUS_PENDING),
    ("Podcast episode 42", "01:02:17", "57.1 MB", core.STATUS_PENDING),
    ("https://example.com/video/broken", "N/A", "N/A", core.STATUS_ERROR),
]
LOG = [
    "--- Downloading [VIDEO] (2 left after this): https://example.com/watch?v=lecture03 ---",
    "[example] Extracting URL: https://example.com/watch?v=lecture03",
    "[info] lecture03: Downloading 1 format(s): 137+140",
    "[download] Destination: /home/user/Videos/Lecture 3 - Working with files [lecture03].f137.mp4",
    "[download]  37.5% of  148.21MiB at    6.12MiB/s ETA 00:15",
]

with tempfile.TemporaryDirectory() as tmp:
    cfg = os.path.join(tmp, "config.json")
    core.save_config({"exe_path": "/usr/local/bin/yt-dlp", "output_path": "/home/user/Videos",
                      "download_mode": "video", "geometry": "1000x700+0+0",
                      "queue": [{"title": t, "url": t if t.startswith("http") else
                                 f"https://example.com/watch?v=lecture{i:02d}",
                                 "duration": d, "size": s, "status": st}
                                for i, (t, d, s, st) in enumerate(QUEUE, 1)]}, cfg)
    root = tk.Tk()
    app = YtDlpGui(root, config_file=cfg)
    for iid in app.tree.get_children():
        if app.items[iid]["title"].startswith("Lecture 3"):
            app.update_item(iid, status=core.STATUS_DOWNLOADING)
    app.running = True
    app._set_controls()
    for line in LOG:
        app._append_log(line)

    def shoot():
        root.update()
        x, y = root.winfo_rootx(), root.winfo_rooty()
        w, h = root.winfo_width(), root.winfo_height()
        ImageGrab.grab(bbox=(x, y, x + w, y + h), xdisplay=os.environ.get("DISPLAY")).save(OUT, optimize=True)
        print("saved", OUT)
        app.shutdown()

    root.after(800, shoot)
    root.mainloop()
