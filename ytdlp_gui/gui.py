# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Paolo Iuliano
"""Tkinter window.

Threading rule: Tk may only be touched from the main thread. Worker threads never read
or change widgets; they send work to the main thread with ``call_ui`` (fire and forget)
or ``run_on_ui`` (waits for the result).
"""

import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, DONATE_URL, HOMEPAGE_URL, __version__
from . import core
from .core import (MODE_MP3, MODE_VIDEO, STATUS_DONE, STATUS_DOWNLOADING, STATUS_ERROR,
                   STATUS_PAUSED, STATUS_PENDING, STATUS_STOPPED)

COLUMNS = ("title", "url", "duration", "size", "status")
MAX_LOG_LINES = 5000
ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "icon.png")


class YtDlpGui:
    def __init__(self, root, config_file=None):
        self.root = root
        self.root.title(APP_NAME)
        self.config_file = config_file
        self.config = core.load_config(config_file)

        # queue data: tree item id -> {"title", "url", "duration", "size", "status"}.
        # The tree only shows it; the dict is the source of truth (Tk would turn a title like "1984" into an int).
        self.items = {}

        # download state, shared with the worker thread
        self.running = False
        self.paused = False
        self.stop_requested = False
        self.closing = False
        self.current_proc = None
        self.current_item = None
        self.proc_lock = threading.Lock()

        self._ui_queue = queue.Queue()
        self._save_job = None
        self._poll_job = None

        self.root.geometry(self.config.get("geometry", "1000x750"))
        self.root.minsize(700, 500)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._set_icon()
        self._build_menu()
        self._build_widgets()

        for item in self.config.get("queue", []):
            self.add_item(item, save=False)

        self._poll_ui_queue()

    # --- building the window ----------------------------------------------------

    def _set_icon(self):
        try:
            self._icon = tk.PhotoImage(file=ICON_PATH)
            self.root.iconphoto(True, self._icon)
        except tk.TclError:
            pass

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        m_file = tk.Menu(menubar, tearoff=0)
        m_file.add_command(label="Paste links", accelerator="Ctrl+V", command=self.paste_links_from_clipboard)
        m_file.add_command(label="Open download folder", command=self.open_output_dir)
        m_file.add_separator()
        m_file.add_command(label="Exit", command=self.on_close)
        menubar.add_cascade(label="File", menu=m_file)

        m_help = tk.Menu(menubar, tearoff=0)
        m_help.add_command(label="Project page", command=lambda: webbrowser.open(HOMEPAGE_URL))
        m_help.add_command(label="☕ Buy me a coffee", command=lambda: webbrowser.open(DONATE_URL))
        m_help.add_separator()
        m_help.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=m_help)
        self.root.config(menu=menubar)

    def _build_widgets(self):
        root = self.root

        # yt-dlp executable
        frame_exe = ttk.Frame(root, padding=10)
        frame_exe.pack(fill=tk.X)
        ttk.Label(frame_exe, text="yt-dlp executable (full path, or a command in PATH):").pack(anchor=tk.W)
        row = ttk.Frame(frame_exe)
        row.pack(fill=tk.X, pady=2)
        self.exe_path_var = tk.StringVar(value=self.config.get("exe_path") or core.default_exe_name())
        ttk.Entry(row, textvariable=self.exe_path_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(row, text="Browse...", command=self.browse_exe).pack(side=tk.RIGHT)

        # destination folder
        frame_out = ttk.Frame(root, padding=(10, 0, 10, 10))
        frame_out.pack(fill=tk.X)
        ttk.Label(frame_out, text="Download destination folder:").pack(anchor=tk.W)
        row = ttk.Frame(frame_out)
        row.pack(fill=tk.X, pady=2)
        self.output_path_var = tk.StringVar(value=self.config.get("output_path") or core.default_output_dir())
        ttk.Entry(row, textvariable=self.output_path_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        ttk.Button(row, text="Browse...", command=self.browse_output_dir).pack(side=tk.RIGHT)

        # format
        frame_format = ttk.Frame(root, padding=(10, 0, 10, 10))
        frame_format.pack(fill=tk.X)
        ttk.Label(frame_format, text="Download format:").pack(anchor=tk.W, pady=(0, 2))
        self.download_mode_var = tk.StringVar(value=self.config.get("download_mode", MODE_VIDEO))
        radios = ttk.Frame(frame_format)
        radios.pack(anchor=tk.W)
        ttk.Radiobutton(radios, text="Video (best quality)", value=MODE_VIDEO,
                        variable=self.download_mode_var, command=self.save_config_soon).pack(side=tk.LEFT, padx=(0, 15))
        ttk.Radiobutton(radios, text="Audio MP3 (needs ffmpeg)", value=MODE_MP3,
                        variable=self.download_mode_var, command=self.save_config_soon).pack(side=tk.LEFT)

        # queue (resizable against the log with a sash)
        paned = ttk.PanedWindow(root, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=10)

        frame_links = ttk.Frame(paned)
        ttk.Label(frame_links, text="Video queue (right-click or Ctrl+V to paste links):").pack(anchor=tk.W)
        tree_box = ttk.Frame(frame_links)
        tree_box.pack(fill=tk.BOTH, expand=True, pady=2)

        self.tree = ttk.Treeview(tree_box, columns=COLUMNS, show="headings", height=8)
        for col, text, width, anchor in (("title", "Title", 280, tk.W), ("url", "Link", 280, tk.W),
                                         ("duration", "Duration", 80, tk.CENTER), ("size", "Size", 90, tk.CENTER),
                                         ("status", "Status", 110, tk.CENTER)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor=anchor, stretch=col in ("title", "url"))
        self.tree.tag_configure("done", foreground="#2e7d32")
        self.tree.tag_configure("error", foreground="#c62828")
        self.tree.tag_configure("active", foreground="#1565c0")

        sb = ttk.Scrollbar(tree_box, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 5))

        side = ttk.Frame(tree_box)
        side.pack(side=tk.RIGHT, fill=tk.Y)
        ttk.Button(side, text="▲ Move up", command=self.move_up).pack(fill=tk.X, pady=(0, 5))
        ttk.Button(side, text="▼ Move down", command=self.move_down).pack(fill=tk.X)
        paned.add(frame_links, weight=3)

        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label="Paste links/playlists from clipboard", command=self.paste_links_from_clipboard)
        self.context_menu.add_command(label="Copy selected links", command=self.copy_selected_link)
        self.context_menu.add_command(label="Refresh video metadata", command=self.refresh_selected_metadata)
        self.context_menu.add_command(label="Mark as pending (download again)", command=self.reset_selected)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Move up", command=self.move_up)
        self.context_menu.add_command(label="Move down", command=self.move_down)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Remove selected", command=self.remove_selected_link)
        self.context_menu.add_command(label="Remove completed", command=self.remove_completed)
        self.context_menu.add_command(label="Clear queue", command=self.clear_links)

        # right click: Button-3 on Windows/Linux, Button-2 on macOS
        self.tree.bind("<Button-3>", self.show_context_menu)
        self.tree.bind("<Button-2>", self.show_context_menu)
        self.tree.bind("<Delete>", lambda e: self.remove_selected_link())
        self.tree.bind("<Control-a>", lambda e: self.tree.selection_set(self.tree.get_children()))
        self.root.bind("<Control-v>", self._on_paste_key)
        self.root.bind("<Control-V>", self._on_paste_key)
        self.root.bind("<Alt-Up>", lambda e: self.move_up())
        self.root.bind("<Alt-Down>", lambda e: self.move_down())

        # log
        frame_log = ttk.Frame(paned)
        ttk.Label(frame_log, text="Log:").pack(anchor=tk.W, pady=(8, 0))
        log_box = ttk.Frame(frame_log)
        log_box.pack(fill=tk.BOTH, expand=True, pady=2)
        self.txt_log = tk.Text(log_box, height=6, state=tk.DISABLED, bg="#1e1e1e", fg="#00ff00",
                               insertbackground="#00ff00", font="TkFixedFont", wrap=tk.NONE)
        sb_log = ttk.Scrollbar(log_box, orient=tk.VERTICAL, command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=sb_log.set)
        self.txt_log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb_log.pack(side=tk.RIGHT, fill=tk.Y)
        paned.add(frame_log, weight=2)

        # controls
        frame_controls = ttk.Frame(root, padding=10)
        frame_controls.pack(fill=tk.X)
        self.status_var = tk.StringVar(value="")
        ttk.Label(frame_controls, textvariable=self.status_var).pack(side=tk.LEFT)
        ttk.Button(frame_controls, text="Exit", command=self.on_close).pack(side=tk.RIGHT, padx=(5, 0))
        self.btn_stop = ttk.Button(frame_controls, text="Stop", command=self.stop_download, state=tk.DISABLED)
        self.btn_stop.pack(side=tk.RIGHT, padx=(5, 0))
        self.btn_action = ttk.Button(frame_controls, text="Start download", command=self.handle_action_button)
        self.btn_action.pack(side=tk.RIGHT)

    # --- main-thread dispatch -----------------------------------------------------

    def call_ui(self, fn, *args, **kwargs):
        """Run fn(*args, **kwargs) on the Tk thread (safe from any thread)."""
        self._ui_queue.put((fn, args, kwargs, None))

    def run_on_ui(self, fn, *args):
        """Run fn(*args) on the Tk thread and return its result (worker threads only)."""
        box = {}
        done = threading.Event()
        self._ui_queue.put((fn, args, {}, (box, done)))
        while not done.wait(0.2):
            if self.closing:
                return None
        return box.get("result")

    def _poll_ui_queue(self):
        try:
            while True:
                fn, args, kwargs, reply = self._ui_queue.get_nowait()
                try:
                    result = fn(*args, **kwargs)
                except Exception as e:  # keep the loop alive whatever happens
                    result = None
                    self._append_log(f"[ERROR] {e}")
                if reply:
                    reply[0]["result"] = result
                    reply[1].set()
        except queue.Empty:
            pass
        if not self.closing:
            self._poll_job = self.root.after(50, self._poll_ui_queue)

    # --- config ------------------------------------------------------------------

    def config_data(self):
        return {
            "exe_path": self.exe_path_var.get(),
            "output_path": self.output_path_var.get(),
            "download_mode": self.download_mode_var.get(),
            "geometry": self.root.geometry(),
            "queue": [dict(self.items[iid]) for iid in self.tree.get_children()],
        }

    def save_config(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
            self._save_job = None
        try:
            core.save_config(self.config_data(), self.config_file)
        except OSError as e:
            self._append_log(f"[ERROR] Could not save the configuration: {e}")

    def save_config_soon(self):
        """Save shortly, once: many status changes in a row cause a single write."""
        if self._save_job is None:
            self._save_job = self.root.after(500, self.save_config)

    # --- queue items -----------------------------------------------------------------

    def add_item(self, item, save=True):
        data = {"title": item.get("title") or item["url"], "url": item["url"],
                "duration": item.get("duration", "N/A"), "size": item.get("size", "N/A"),
                "status": item.get("status", STATUS_PENDING)}
        iid = self.tree.insert("", tk.END, values=[data[c] for c in COLUMNS])
        self.items[iid] = data
        self._refresh_row(iid)
        if save:
            self.save_config_soon()
        return iid

    def update_item(self, iid, **changes):
        if iid not in self.items:  # removed from the queue meanwhile
            return
        self.items[iid].update(changes)
        self._refresh_row(iid)
        self.save_config_soon()

    def _refresh_row(self, iid):
        data = self.items[iid]
        status = data["status"]
        tag = {STATUS_DONE: "done", STATUS_ERROR: "error", STATUS_DOWNLOADING: "active"}.get(status, "")
        self.tree.item(iid, values=[data[c] for c in COLUMNS], tags=(tag,) if tag else ())

    def selected_items(self):
        return [iid for iid in self.tree.selection() if iid in self.items]

    # --- file dialogs ------------------------------------------------------------------

    def browse_exe(self):
        filename = filedialog.askopenfilename(title="Select the yt-dlp executable")
        if filename:
            self.exe_path_var.set(filename)
            self.save_config()

    def browse_output_dir(self):
        directory = filedialog.askdirectory(title="Select the destination folder",
                                            initialdir=self.output_path_var.get() or None)
        if directory:
            self.output_path_var.set(directory)
            self.save_config()

    def open_output_dir(self):
        path = self.output_path_var.get()
        if not os.path.isdir(path):
            messagebox.showerror("Error", f"The folder does not exist:\n{path}")
            return
        try:
            if os.name == "nt":
                os.startfile(path)  # Windows only
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except OSError as e:
            messagebox.showerror("Error", str(e))

    def show_context_menu(self, event):
        row = self.tree.identify_row(event.y)
        if row and row not in self.tree.selection():
            self.tree.selection_set(row)
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()

    # --- reordering ------------------------------------------------------------------

    def move_up(self):
        for iid in self.tree.selection():
            idx = self.tree.index(iid)
            if idx > 0:
                self.tree.move(iid, "", idx - 1)
        self.save_config_soon()

    def move_down(self):
        last = len(self.tree.get_children()) - 1
        for iid in reversed(self.tree.selection()):
            idx = self.tree.index(iid)
            if idx < last:
                self.tree.move(iid, "", idx + 1)
        self.save_config_soon()

    # --- clipboard and metadata ---------------------------------------------------------

    def _on_paste_key(self, event):
        # Ctrl+V inside a text field pastes there, as usual
        if isinstance(event.widget, (tk.Entry, ttk.Entry)):
            return None
        self.paste_links_from_clipboard()
        return "break"

    def paste_links_from_clipboard(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            messagebox.showwarning("Warning", "No text found in the clipboard.")
            return
        urls, rejected = core.split_clipboard(text)
        for line in rejected:
            self.log(f"[WARN] Ignored, not a http(s) link: {line[:200]}")
        if not urls:
            if rejected:
                messagebox.showwarning("Warning", "The clipboard does not contain any http:// or https:// link.")
            return
        exe = self.exe_path_var.get()
        threading.Thread(target=self.process_incoming_links, args=(urls, exe), daemon=True).start()

    def process_incoming_links(self, urls, exe):
        """Worker thread: expand playlists, then add everything to the queue."""
        for url in urls:
            if core.is_playlist_url(url):
                entries = self._expand_playlist(url, exe)
                if entries:
                    for item in entries:
                        self.call_ui(self.add_item, item)
                    continue
            self.call_ui(self.add_item, {"title": url, "url": url})

    def _expand_playlist(self, url, exe):
        self.log(f"[INFO] Reading playlist: {url}")
        data = self._run_json(core.build_playlist_cmd(exe, url))
        if data is None:
            self.log("[WARN] The playlist could not be read: the link is added as it is.")
            return []
        items = []
        for entry in data.get("entries") or []:
            if not isinstance(entry, dict):
                continue
            link = core.entry_url(entry)
            if link:
                items.append({"title": entry.get("title") or link, "url": link,
                              "duration": core.format_duration(entry.get("duration")),
                              "size": core.format_size(entry.get("filesize") or entry.get("filesize_approx"))})
        self.log(f"[INFO] Found {len(items)} videos in the playlist.")
        return items

    def _run_json(self, cmd):
        """Run a yt-dlp command that prints JSON. Logs yt-dlp's errors and returns None on failure."""
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300,
                                  **core.popen_kwargs())
        except FileNotFoundError:
            self.log(f"[ERROR] yt-dlp not found: {cmd[0]}")
            return None
        except (OSError, subprocess.TimeoutExpired) as e:
            self.log(f"[ERROR] {e}")
            return None
        if proc.returncode != 0:
            for line in (proc.stderr or "").strip().splitlines()[-5:]:
                self.log(line)
            return None
        try:
            data = json.loads(proc.stdout)
        except ValueError:
            self.log("[ERROR] yt-dlp did not return valid data.")
            return None
        return data if isinstance(data, dict) else None

    def refresh_selected_metadata(self):
        targets = [(iid, self.items[iid]["url"]) for iid in self.selected_items()]
        if targets:
            exe = self.exe_path_var.get()
            threading.Thread(target=self._fetch_metadata, args=(targets, exe), daemon=True).start()

    def _fetch_metadata(self, targets, exe):
        for iid, url in targets:
            self.log(f"[INFO] Fetching metadata: {url}")
            data = self._run_json(core.build_metadata_cmd(exe, url))
            if data is None:
                self.log(f"[ERROR] No metadata for: {url}")
                continue
            title = data.get("title") or url
            self.call_ui(self.update_item, iid, title=title,
                         duration=core.format_duration(data.get("duration")),
                         size=core.format_size(data.get("filesize") or data.get("filesize_approx")))
            self.log(f"[INFO] Metadata updated: {title}")

    def copy_selected_link(self):
        urls = [self.items[iid]["url"] for iid in self.selected_items()]
        if urls:
            self.root.clipboard_clear()
            self.root.clipboard_append("\n".join(urls))

    def reset_selected(self):
        for iid in self.selected_items():
            if iid != self.current_item:
                self.update_item(iid, status=STATUS_PENDING)

    def _remove(self, iids):
        skipped = False
        for iid in iids:
            if iid == self.current_item:
                skipped = True
                continue
            self.tree.delete(iid)
            self.items.pop(iid, None)
        if skipped:
            self.log("[INFO] The video being downloaded stays in the queue: stop it first.")
        self.save_config_soon()

    def remove_selected_link(self):
        self._remove(self.selected_items())

    def remove_completed(self):
        self._remove([iid for iid, d in self.items.items() if d["status"] == STATUS_DONE])

    def clear_links(self):
        if not self.items:
            return
        if messagebox.askyesno("Clear queue", f"Remove all {len(self.items)} links from the queue?",
                               default=messagebox.NO):
            self._remove(list(self.tree.get_children()))

    # --- log -------------------------------------------------------------------------

    def log(self, text):
        """Append a line to the log (safe from any thread)."""
        self.call_ui(self._append_log, text)

    def _append_log(self, text):
        self.txt_log.config(state=tk.NORMAL)
        self.txt_log.insert(tk.END, text + "\n")
        lines = int(self.txt_log.index("end-1c").split(".")[0])
        if lines > MAX_LOG_LINES:
            self.txt_log.delete("1.0", f"{lines - MAX_LOG_LINES}.0")
        self.txt_log.see(tk.END)
        self.txt_log.config(state=tk.DISABLED)

    # --- start / pause / resume / stop ---------------------------------------------------

    def handle_action_button(self):
        if not self.running:
            self.start_download()
        elif not self.paused:
            self.pause_download()
        else:
            self.resume_download()

    def start_download(self):
        if not self.items:
            messagebox.showwarning("Warning", "Add at least one link to the queue (right-click → Paste).")
            return
        exe = core.resolve_executable(self.exe_path_var.get())
        if not exe:
            messagebox.showerror("Error", "yt-dlp was not found or cannot be run:\n"
                                 f"{self.exe_path_var.get()}\n\nInstall it, or choose the executable with Browse.")
            return
        out_dir = os.path.expanduser(self.output_path_var.get().strip())
        if not os.path.isdir(out_dir):
            messagebox.showerror("Error", f"The destination folder does not exist:\n{out_dir}")
            return
        mode = self.download_mode_var.get()
        if mode == MODE_MP3 and not core.ffmpeg_available(exe):
            if not messagebox.askyesno("ffmpeg not found",
                                       "MP3 conversion needs ffmpeg, which was not found in PATH,\n"
                                       "next to yt-dlp or next to this program.\n\n"
                                       "Start anyway?", default=messagebox.NO):
                return

        # failed and interrupted items are tried again; completed ones are skipped
        for iid, data in self.items.items():
            if data["status"] in (STATUS_ERROR, STATUS_STOPPED, STATUS_PAUSED):
                self.update_item(iid, status=STATUS_PENDING)
        if not any(d["status"] == STATUS_PENDING for d in self.items.values()):
            messagebox.showinfo("Nothing to do", "Every video in the queue is already downloaded.\n"
                                "Right-click → Mark as pending to download one again.")
            return

        self.save_config()
        self.running, self.paused, self.stop_requested = True, False, False
        self._set_controls()
        threading.Thread(target=self.process_queue, args=(exe, out_dir, mode), daemon=True).start()

    def pause_download(self):
        """Stop the current yt-dlp; Resume starts it again and it continues from its .part file."""
        self.paused = True
        self._set_controls()
        self.log("[INFO] Paused. Resume continues from where it stopped.")
        self._kill_current()

    def resume_download(self):
        self.paused = False
        self._set_controls()
        self.log("[INFO] Resumed.")

    def stop_download(self):
        if not self.running:
            return
        self.stop_requested = True
        self.paused = False
        self.log("[INFO] Stopping...")
        self._kill_current()

    def _kill_current(self):
        with self.proc_lock:
            proc = self.current_proc
        if proc is not None:
            threading.Thread(target=core.kill_process_tree, args=(proc,), daemon=True).start()

    def _set_controls(self):
        if not self.running:
            self.btn_action.config(text="Start download")
            self.btn_stop.config(state=tk.DISABLED)
            self.status_var.set("")
        else:
            self.btn_action.config(text="Resume" if self.paused else "Pause")
            self.btn_stop.config(state=tk.NORMAL)
            self.status_var.set("Paused" if self.paused else "Downloading...")

    def _take_next(self):
        """Main thread: first pending item in queue order, marked as downloading."""
        for iid in self.tree.get_children():
            if self.items[iid]["status"] == STATUS_PENDING:
                self.current_item = iid
                self.update_item(iid, status=STATUS_DOWNLOADING)
                remaining = sum(1 for d in self.items.values() if d["status"] == STATUS_PENDING)
                return iid, dict(self.items[iid]), remaining
        return None

    def process_queue(self, exe, out_dir, mode):
        """Worker thread: download pending items one at a time, in queue order (which can change meanwhile)."""
        done_count = 0
        while not self.stop_requested and not self.closing:
            while self.paused and not self.stop_requested and not self.closing:
                threading.Event().wait(0.2)
            if self.stop_requested or self.closing:
                break
            nxt = self.run_on_ui(self._take_next)
            if not nxt:
                break
            iid, data, remaining = nxt
            url = data["url"]
            self.log(f"\n--- Downloading [{mode.upper()}] ({remaining} left after this): {url} ---")

            result = self._download_one(iid, data, exe, out_dir, mode)
            self.call_ui(setattr, self, "current_item", None)
            if result == 0:
                done_count += 1
                self.call_ui(self.update_item, iid, status=STATUS_DONE)
                self.log(f"--- Completed: {url} ---")
            elif self.stop_requested or self.closing:
                self.call_ui(self.update_item, iid, status=STATUS_STOPPED)
            elif self.paused:
                self.call_ui(self.update_item, iid, status=STATUS_PAUSED)
                # wait here, then take the same item again (it is now first among the pending ones)
                while self.paused and not self.stop_requested and not self.closing:
                    threading.Event().wait(0.2)
                if self.stop_requested or self.closing:
                    self.call_ui(self.update_item, iid, status=STATUS_STOPPED)
                    break
                self.call_ui(self.update_item, iid, status=STATUS_PENDING)
            else:
                self.call_ui(self.update_item, iid, status=STATUS_ERROR)
                self.log(f"--- Error (code {result}) for: {url} ---")

        if self.stop_requested:
            self.log(f"\n=== Stopped. {done_count} downloaded. ===")
        else:
            self.log(f"\n=== Queue finished. {done_count} downloaded. ===")
        self.call_ui(self._on_queue_finished)

    def _download_one(self, iid, data, exe, out_dir, mode):
        cmd = core.build_download_cmd(exe, data["url"], out_dir, mode, core.ffmpeg_location(exe))
        title_known = data["title"] != data["url"]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=1,
                                    **core.popen_kwargs())
        except OSError as e:
            self.log(f"[ERROR] Could not start yt-dlp: {e}")
            return -1
        with self.proc_lock:
            self.current_proc = proc
        if self.paused or self.stop_requested or self.closing:  # clicked while it was starting
            core.kill_process_tree(proc)
        try:
            for line in proc.stdout:
                line = line.rstrip()
                if not line:
                    continue
                self.log(line)
                if not title_known:
                    title = core.title_from_destination(line)
                    if title:
                        title_known = True
                        self.call_ui(self.update_item, iid, title=title)
            proc.stdout.close()
            return proc.wait()
        finally:
            with self.proc_lock:
                self.current_proc = None

    def _on_queue_finished(self):
        self.running = False
        self.paused = False
        self.stop_requested = False
        self.current_item = None
        self._set_controls()
        self.save_config()

    # --- about / exit -----------------------------------------------------------------

    def show_about(self):
        win = tk.Toplevel(self.root)
        win.title(f"About {APP_NAME}")
        win.transient(self.root)
        win.resizable(False, False)
        frame = ttk.Frame(win, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)
        if getattr(self, "_icon", None):
            self._about_icon = self._icon.subsample(max(1, self._icon.width() // 96))
            ttk.Label(frame, image=self._about_icon).pack(pady=(0, 10))
        ttk.Label(frame, text=f"{APP_NAME} {__version__}", font="TkHeadingFont").pack()
        ttk.Label(frame, text="A desktop GUI for yt-dlp: batch queue, playlists, MP3.", justify=tk.CENTER).pack(pady=(4, 10))
        ttk.Label(frame, text="Copyright © 2026 Paolo Iuliano\n"
                              "License: GNU GPL v3 or later. This program comes with ABSOLUTELY NO WARRANTY.\n"
                              "yt-dlp and ffmpeg are separate programs with their own licenses.",
                  justify=tk.CENTER).pack()
        link = ttk.Label(frame, text=HOMEPAGE_URL, foreground="#1565c0", cursor="hand2")
        link.pack(pady=(10, 0))
        link.bind("<Button-1>", lambda e: webbrowser.open(HOMEPAGE_URL))
        buttons = ttk.Frame(frame)
        buttons.pack(pady=(15, 0))
        ttk.Button(buttons, text="☕ Buy me a coffee", command=lambda: webbrowser.open(DONATE_URL)).pack(side=tk.LEFT, padx=5)
        close = ttk.Button(buttons, text="Close", command=win.destroy)
        close.pack(side=tk.LEFT, padx=5)
        close.focus_set()
        win.bind("<Escape>", lambda e: win.destroy())
        return win

    def on_close(self):
        if self.running:
            if not messagebox.askyesno("Download in progress",
                                       "A download is in progress. Stop it and exit?\n"
                                       "(It can be resumed at the next start.)", default=messagebox.NO):
                return
            self.stop_requested = True
            with self.proc_lock:
                proc = self.current_proc
            core.kill_process_tree(proc)
            if self.current_item in self.items:
                self.items[self.current_item]["status"] = STATUS_STOPPED
        self.save_config()
        self.shutdown()

    def shutdown(self):
        """Close the window without saving: stop timers first, so none fires on a destroyed window."""
        self.closing = True
        for job in (self._poll_job, self._save_job):
            if job:
                self.root.after_cancel(job)
        self._poll_job = self._save_job = None
        self.root.destroy()


def main():
    root = tk.Tk(className="ytdlp-gui")
    YtDlpGui(root)
    root.mainloop()
