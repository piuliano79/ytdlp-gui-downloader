#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stand-in for yt-dlp used by the tests. Every call is appended to $FAKE_YTDLP_LOG."""
import json
import os
import sys
import time

args = sys.argv[1:]
if os.environ.get("FAKE_YTDLP_LOG"):
    with open(os.environ["FAKE_YTDLP_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps(args) + "\n")

assert "--" in args, "the URL must come after --"
url = args[args.index("--") + 1]
vid = url.rsplit("=", 1)[-1][-11:]

if "fail" in url:
    print("ERROR: [generic] Unsupported URL: " + url, file=sys.stderr)
    sys.exit(1)

if "-J" in args and "--flat-playlist" in args:
    print(json.dumps({"entries": [
        {"id": "aaaaaaaaaaa", "title": "First", "duration": 61, "url": "https://www.youtube.com/watch?v=aaaaaaaaaaa"},
        {"id": "bbbbbbbbbbb", "title": "1984", "duration": 3700},
        {"id": None, "title": "broken"},
    ]}))
    sys.exit(0)

if "-J" in args:
    print(json.dumps({"title": "Title " + vid, "duration": 125, "filesize_approx": 5 * 1024 * 1024}))
    sys.exit(0)

out = args[args.index("-o") + 1].replace("%(title)s", "Video " + vid).replace("%(id)s", vid).replace("%(ext)s", "mp4")
print(f"[download] Destination: {out}", flush=True)
for i in range(int(os.environ.get("FAKE_YTDLP_STEPS", "1"))):
    print(f"[download] {i}% of 1MiB", flush=True)
    time.sleep(float(os.environ.get("FAKE_YTDLP_SLEEP", "0")))
with open(out, "w") as f:
    f.write("x")
sys.exit(0)
