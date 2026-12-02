# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Paolo Iuliano
"""Entry point: python3 -m ytdlp_gui"""

import sys


def main():
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("Tkinter is missing. On Debian/Ubuntu: sudo apt install python3-tk")
    from .gui import main as run
    run()


if __name__ == "__main__":
    main()
