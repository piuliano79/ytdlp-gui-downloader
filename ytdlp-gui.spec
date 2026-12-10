# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Paolo Iuliano
# PyInstaller recipe for the single-file executable:
#
#     pip install -r requirements-dev.txt
#     pyinstaller ytdlp-gui.spec
#
# The result is dist/ytdlp-gui.exe (dist/ytdlp-gui on Linux and macOS).
# yt-dlp.exe and ffmpeg.exe are not included: put them in the same folder as the program, or in PATH.

import os
import re

ROOT = os.path.abspath(SPECPATH)

with open(os.path.join(ROOT, "ytdlp_gui", "__init__.py"), encoding="utf-8") as f:
    VERSION = re.search(r'^__version__ = "([^"]+)"', f.read(), re.M).group(1)

version_info = None
if os.name == "nt":
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)

    numbers = tuple((list(map(int, re.findall(r"\d+", VERSION))) + [0, 0, 0, 0])[:4])
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable("040904B0", [
                StringStruct("ProductName", "yt-dlp Batch Downloader"),
                StringStruct("FileDescription", "yt-dlp Batch Downloader"),
                StringStruct("ProductVersion", VERSION),
                StringStruct("FileVersion", VERSION),
                StringStruct("InternalName", "ytdlp-gui"),
                StringStruct("OriginalFilename", "ytdlp-gui.exe"),
                StringStruct("LegalCopyright", "Copyright (C) 2026 Paolo Iuliano. GPL-3.0-or-later."),
            ])]),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ],
    )

a = Analysis(
    [os.path.join(ROOT, "app.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "ytdlp_gui", "data", "icon.png"), os.path.join("ytdlp_gui", "data"))],
    excludes=["PIL", "numpy", "pytest"],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="ytdlp-gui",
    console=False,  # a window application: no console behind it
    icon=os.path.join(ROOT, "ytdlp_gui", "data", "icon.ico"),
    version=version_info,
    upx=False,
)
