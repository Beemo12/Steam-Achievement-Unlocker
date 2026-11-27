"""The Tkinter window."""

import ctypes
import os
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from .config import APP_TITLE, load_config, save_config
from .steam_paths import default_lib_name, find_default_dll
from .store import fetch_game_name
from .worker import run_worker


def _enable_dpi_awareness():
    """Sharp text on high-DPI Windows screens."""
    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


# Colors
INK = "#1d2733"
MUTED = "#6b7785"
PANEL = "#f3f5f8"
ACCENT = "#2a6fdb"
GOOD = "#1f8a4c"


class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("1150x720")
        root.minsize(920, 560)
        root.configure(bg=PANEL)

        self.cfg = load_config()
        self.q = queue.Queue()
        self.busy = False
        self.cur_appid = None
        self.achs = []
        self.ach_by_api = {}
        self.checked = set()

        self._style()
        self._build()

        names = self.cfg.get("names", {})
        for appid in self.cfg.get("appids", []):
            self._insert_game(appid, names.get(appid))

        root.after(100, self._pump)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        if not self.dll_var.get():
            self.log("No steam_api library found automatically. Click Browse… and pick "
                     f"{default_lib_name()} from any installed Steam game's folder.")
        else:
            self.log(f"Using Steam library: {self.dll_var.get()}")
        self.log("Make sure Steam is running and you're logged in.")

    # ---------- look ----------
    def _style(self):
        st = ttk.Style()
        if "clam" in st.theme_names():
            st.theme_use("clam")
        st.configure(".", background=PANEL, foreground=INK)
        st.configure("TLabelframe", background=PANEL)
        st.configure("TLabelframe.Label", background=PANEL, foreground=INK,
                     font=("TkDefaultFont", 10, "bold"))
        st.configure("Muted.TLabel", foreground=MUTED)
        st.configure("Title.TLabel", font=("TkDefaultFont", 12, "bold"))
        st.configure("Treeview", rowheight=26, background="white", fieldbackground="white")
        st.configure("Treeview.Heading", font=("TkDefaultFont", 9, "bold"))
        st.configure("Accent.TButton", foreground="white", background=ACCENT, padding=(10, 5))
        st.map("Accent.TButton",
               background=[("disabled", "#a9bfe3"), ("active", "#1f5cbd")])
        st.configure("TButton", padding=(8, 4))

    # ---------- layout ----------
    def _build(self):
        top = ttk.Frame(self.root, padding=(12, 12, 12, 0))
        top.pack(fill="x")
        ttk.Label(top, text="Steam library file:").pack(side="left")
        self.dll_var = tk.StringVar(value=self.cfg.get("dll") or find_default_dll())
        ttk.Entry(top, textvariable=self.dll_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(top, text="Find automatically", command=self._autofind).pack(side="left", padx=(0, 6))
        ttk.Button(top, text="Browse…", command=self._browse).pack(side="left")

        pw = ttk.PanedWindow(self.root, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=12, pady=10)

        # --- left: games ---
        left = ttk.LabelFrame(pw, text="Games", padding=10)
        pw.add(left, weight=1)

        row = ttk.Frame(left)
        row.pack(fill="x")
        self.ids_var = tk.StringVar()
        ent = ttk.Entry(row, textvariable=self.ids_var)
        ent.pack(side="left", fill="x", expand=True)
        ent.bind("<Return>", lambda e: self._add_ids())
        ttk.Button(row, text="Add", command=self._add_ids).pack(side="left", padx=(6, 0))
        ttk.Label(left, text="Type one or more App IDs, e.g. 620, 413150 1145360",
                  style="Muted.TLabel").pack(anchor="w", pady=(3, 8))

        gf = ttk.Frame(left)
        gf.pack(fill="both", expand=True)
        self.games_tv = ttk.Treeview(gf, columns=("appid", "name"), show="headings",
                                     selectmode="extended")
        self.games_tv.heading("appid", text="App ID")
        self.games_tv.heading("name", text="Game")
        self.games_tv.column("appid", width=80, stretch=False)
        self.games_tv.column("name", width=200)
        gsb = ttk.Scrollbar(gf, orient="vertical", command=self.games_tv.yview)
        self.games_tv.configure(yscrollcommand=gsb.set)
        self.games_tv.pack(side="left", fill="both", expand=True)
        gsb.pack(side="right", fill="y")
        self.games_tv.bind("<<TreeviewSelect>>", self._on_game_select)
        self.games_tv.bind("<Delete>", lambda e: self._remove_games())

        gb = ttk.Frame(left)
        gb.pack(fill="x", pady=(8, 0))
        ttk.Button(gb, text="Remove", command=self._remove_games).pack(side="left")
        ttk.Button(gb, text="Unlock all in selected games",
                   command=lambda: self._unlock_all(selected_only=True)).pack(side="right")
        ttk.Button(left, text="Unlock all achievements in every game listed",
                   style="Accent.TButton",
                   command=lambda: self._unlock_all(selected_only=False)).pack(fill="x", pady=(8, 0))

        # --- right: achievements ---
        right = ttk.LabelFrame(pw, text="Achievements", padding=10)
        pw.add(right, weight=3)

        head = ttk.Frame(right)
        head.pack(fill="x")
        self.game_lbl = ttk.Label(head, text="Pick a game on the left to see its achievements",
                                  style="Title.TLabel")
        self.game_lbl.pack(side="left")
        ttk.Button(head, text="Reload", command=self._load_current).pack(side="right")

        fl = ttk.Frame(right)
        fl.pack(fill="x", pady=8)
        ttk.Label(fl, text="Search:").pack(side="left")
        self.filter_var = tk.StringVar()
        self.filter_var.trace_add("write", lambda *a: self._render_achs())
        ttk.Entry(fl, textvariable=self.filter_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Label(fl, text="Show:").pack(side="left")
        self.show_var = tk.StringVar(value="All")
        cb = ttk.Combobox(fl, textvariable=self.show_var, values=["All", "Locked", "Unlocked"],
                          state="readonly", width=10)
        cb.pack(side="left", padx=(6, 0))
        cb.bind("<<ComboboxSelected>>", lambda e: self._render_achs())

        tf = ttk.Frame(right)
        tf.pack(fill="both", expand=True)
        self.ach_tv = ttk.Treeview(tf, columns=("chk", "state", "name", "desc"),
                                   show="headings", selectmode="none")
        for col, txt, w, st in (("chk", "", 36, False), ("state", "Status", 95, False),
                                ("name", "Achievement", 230, True), ("desc", "Description", 420, True)):
            self.ach_tv.heading(col, text=txt)
            self.ach_tv.column(col, width=w, stretch=st, anchor="center" if col == "chk" else "w")
        self.ach_tv.tag_configure("unlocked", foreground=GOOD)
        self.ach_tv.tag_configure("locked", foreground=INK)
        asb = ttk.Scrollbar(tf, orient="vertical", command=self.ach_tv.yview)
        self.ach_tv.configure(yscrollcommand=asb.set)
        self.ach_tv.pack(side="left", fill="both", expand=True)
        asb.pack(side="right", fill="y")
        self.ach_tv.bind("<Button-1>", self._on_ach_click)
        self.ach_tv.bind("<space>", self._on_ach_click)

        ab = ttk.Frame(right)
        ab.pack(fill="x", pady=(8, 0))
        ttk.Button(ab, text="Tick all shown", command=self._check_visible).pack(side="left")
        ttk.Button(ab, text="Tick locked", command=self._check_locked).pack(side="left", padx=6)
        ttk.Button(ab, text="Clear ticks", command=self._uncheck_all).pack(side="left")
        ttk.Button(ab, text="Unlock ticked", style="Accent.TButton",
                   command=lambda: self._apply_checked(True)).pack(side="right")
        ttk.Button(ab, text="Re-lock ticked",
                   command=lambda: self._apply_checked(False)).pack(side="right", padx=6)
        self.count_lbl = ttk.Label(right, text="", style="Muted.TLabel")
        self.count_lbl.pack(anchor="w", pady=(6, 0))

        # --- bottom: log ---
        bottom = ttk.LabelFrame(self.root, text="Activity", padding=8)
        bottom.pack(fill="x", padx=12, pady=(0, 12))
        self.progress = ttk.Progressbar(bottom, mode="indeterminate")
        self.progress.pack(fill="x", pady=(0, 6))
        self.log_txt = ScrolledText(bottom, height=7, state="disabled", relief="flat",
                                    font=("Consolas" if os.name == "nt" else "TkFixedFont", 9))
        self.log_txt.pack(fill="both", expand=True)

    # ---------- plumbing ----------
    def _pump(self):
        try:
            while True:
                self.q.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(100, self._pump)

    def log(self, msg):
        self.log_txt.configure(state="normal")
        self.log_txt.insert("end", time.strftime("%H:%M:%S  ") + msg + "\n")
        self.log_txt.see("end")
        self.log_txt.configure(state="disabled")

    def tlog(self, msg):  # safe from worker threads
        self.q.put(lambda: self.log(msg))

    def _run_task(self, label, work, done=None):
        if self.busy:
            self.log("Still working on the last task — try again in a moment.")
            return
        dll = self.dll_var.get().strip()
        if not os.path.isfile(dll):
            messagebox.showerror(APP_TITLE,
                                 f"Steam library not found.\n\nPick {default_lib_name()} from "
                                 "any installed Steam game's folder using Browse….")
            return
        self.busy = True
        self.progress.start(12)
        self.log(label)

        def runner():
            try:
                res = work(dll)
            except Exception as e:
                res = e
            self.q.put(lambda: self._task_done(res, done))

        threading.Thread(target=runner, daemon=True).start()

    def _task_done(self, res, done):
        self.busy = False
        self.progress.stop()
        if isinstance(res, Exception):
            self.log(f"Error: {res}")
        elif done:
            done(res)

    def _save(self):
        self.cfg["dll"] = self.dll_var.get().strip()
        self.cfg["appids"] = [self.games_tv.set(i, "appid") for i in self.games_tv.get_children()]
        save_config(self.cfg)

    def _on_close(self):
        self._save()
        self.root.destroy()

    # ---------- library path ----------
    def _browse(self):
        path = filedialog.askopenfilename(
            title=f"Select {default_lib_name()}",
            filetypes=[("Steam API library", default_lib_name()), ("All files", "*.*")])
        if path:
            self.dll_var.set(path)
            self._save()

    def _autofind(self):
        path = find_default_dll()
        if path:
            self.dll_var.set(path)
            self.log(f"Found Steam library: {path}")
            self._save()
        else:
            self.log(f"Couldn't find {default_lib_name()} in your Steam games. Use Browse….")

    # ---------- games ----------
    def _insert_game(self, appid, name=None):
        if self.games_tv.exists(appid):
            return False
        self.games_tv.insert("", "end", iid=appid, values=(appid, name or "Looking up name…"))
        return True

    def _add_ids(self):
        ids = re.findall(r"\d+", self.ids_var.get())
        new = [i for i in dict.fromkeys(ids) if self._insert_game(i)]
        self.ids_var.set("")
        if not new:
            return
        self._save()
        self.log(f"Added {len(new)} game(s): {', '.join(new)}")

        def lookup():
            for appid in new:
                name = fetch_game_name(appid) or f"App {appid}"
                self.q.put(lambda a=appid, n=name: self._set_game_name(a, n))

        threading.Thread(target=lookup, daemon=True).start()

    def _set_game_name(self, appid, name):
        if self.games_tv.exists(appid):
            self.games_tv.set(appid, "name", name)
            self.cfg.setdefault("names", {})[appid] = name
            self._save()
            if appid == self.cur_appid:
                self.game_lbl.configure(text=f"{name}  ({appid})")

    def _game_name(self, appid):
        return self.games_tv.set(appid, "name") if self.games_tv.exists(appid) else f"App {appid}"

    def _remove_games(self):
        for iid in self.games_tv.selection():
            self.games_tv.delete(iid)
            if iid == self.cur_appid:
                self.cur_appid = None
                self.achs = []
                self._render_achs()
                self.game_lbl.configure(text="Pick a game on the left to see its achievements")
        self._save()

    def _on_game_select(self, _e=None):
        sel = self.games_tv.selection()
        if len(sel) != 1 or sel[0] == self.cur_appid:
            return
        self.cur_appid = sel[0]
        self.game_lbl.configure(text=f"{self._game_name(self.cur_appid)}  ({self.cur_appid})")
        self.achs, self.ach_by_api, self.checked = [], {}, set()
        self._render_achs()
        self._load_current()

    # ---------- achievements ----------
    def _load_current(self):
        appid = self.cur_appid
        if not appid:
            return

        def work(dll):
            return run_worker({"appid": appid, "dll": dll, "action": "list"})

        def done(res):
            if appid != self.cur_appid:
                return
            if not res.get("ok"):
                self.log(f"[{appid}] {res.get('error')}")
                self._set_achs([])
                return
            self._set_achs(res["achievements"])
            n = len(self.achs)
            if n == 0:
                self.log(f"[{appid}] No achievements found. The game may have none, "
                         "or Steam couldn't load your stats for it.")
            else:
                u = sum(a["achieved"] for a in self.achs)
                self.log(f"[{appid}] Loaded {n} achievements ({u} already unlocked).")

        self._run_task(f"[{appid}] Loading achievements…", work, done)

    def _set_achs(self, achs):
        self.achs = achs
        self.ach_by_api = {a["api"]: a for a in achs}
        self.checked &= set(self.ach_by_api)
        self._render_achs()

    def _row_values(self, a):
        desc = a["desc"] or ("Hidden achievement" if a.get("hidden") else "")
        return ("☑" if a["api"] in self.checked else "☐",
                "✔ Unlocked" if a["achieved"] else "Locked",
                a["name"] or a["api"], desc)

    def _render_achs(self):
        tv = self.ach_tv
        tv.delete(*tv.get_children())
        needle = self.filter_var.get().lower().strip()
        mode = self.show_var.get()
        for a in self.achs:
            if mode == "Locked" and a["achieved"]:
                continue
            if mode == "Unlocked" and not a["achieved"]:
                continue
            if needle and needle not in f'{a["name"]} {a["desc"]} {a["api"]}'.lower():
                continue
            tv.insert("", "end", iid=a["api"], values=self._row_values(a),
                      tags=("unlocked" if a["achieved"] else "locked",))
        self._update_count()

    def _update_count(self):
        if not self.achs:
            self.count_lbl.configure(text="")
            return
        u = sum(a["achieved"] for a in self.achs)
        self.count_lbl.configure(
            text=f"{u} of {len(self.achs)} unlocked  ·  {len(self.checked)} ticked")

    def _refresh_row(self, api):
        if self.ach_tv.exists(api):
            self.ach_tv.item(api, values=self._row_values(self.ach_by_api[api]))
        self._update_count()

    def _on_ach_click(self, e):
        if e.type == tk.EventType.KeyPress:
            iid = self.ach_tv.focus()
        else:
            if self.ach_tv.identify_region(e.x, e.y) != "cell":
                return
            iid = self.ach_tv.identify_row(e.y)
            self.ach_tv.focus(iid)
        if not iid:
            return
        self.checked.symmetric_difference_update({iid})
        self._refresh_row(iid)

    def _check_visible(self):
        self.checked |= set(self.ach_tv.get_children())
        self._render_achs()

    def _check_locked(self):
        self.checked |= {a["api"] for a in self.achs if not a["achieved"]}
        self._render_achs()

    def _uncheck_all(self):
        self.checked.clear()
        self._render_achs()

    def _apply_checked(self, unlock):
        appid = self.cur_appid
        if not appid:
            self.log("Pick a game first.")
            return
        names = [n for n in self.checked
                 if n in self.ach_by_api and self.ach_by_api[n]["achieved"] != unlock]
        verb = "Unlock" if unlock else "Re-lock"
        if not names:
            self.log(f"Nothing to {verb.lower()}: tick some "
                     f"{'locked' if unlock else 'unlocked'} achievements first.")
            return
        if not messagebox.askyesno(APP_TITLE, f"{verb} {len(names)} achievement(s) in "
                                              f"{self._game_name(appid)}?"):
            return

        def work(dll):
            return run_worker({"appid": appid, "dll": dll,
                               "action": "unlock" if unlock else "lock", "names": names})

        def done(res):
            self._report(appid, res, unlock)
            if res.get("ok") and appid == self.cur_appid:
                self.checked -= set(res.get("done", []))
                self._set_achs(res["achievements"])

        self._run_task(f"[{appid}] {verb}ing {len(names)} achievement(s)…", work, done)

    def _report(self, appid, res, unlock=True):
        if not res.get("ok"):
            self.log(f"[{appid}] Error: {res.get('error')}")
            return
        verb = "Unlocked" if unlock else "Re-locked"
        d, f = res.get("done", []), res.get("failed", [])
        if not d and not f:
            self.log(f"[{appid}] Nothing to change.")
            return
        msg = f"[{appid}] {verb} {len(d)}"
        if f:
            msg += f", {len(f)} refused by Steam (often server-protected): {', '.join(f[:5])}"
            if len(f) > 5:
                msg += "…"
        self.log(msg)
        if not res.get("stored", True):
            self.log(f"[{appid}] Warning: Steam didn't confirm saving the changes.")

    def _unlock_all(self, selected_only):
        ids = list(self.games_tv.selection()) if selected_only else list(self.games_tv.get_children())
        if not ids:
            self.log("Select at least one game first." if selected_only else "Add some games first.")
            return
        if not messagebox.askyesno(APP_TITLE,
                                   f"Unlock every achievement in {len(ids)} game(s)?\n\n"
                                   "Each game will briefly show as 'In-game' on your profile."):
            return
        current = self.cur_appid

        def work(dll):
            results = {}
            for i, appid in enumerate(ids, 1):
                self.tlog(f"[{appid}] ({i}/{len(ids)}) Unlocking everything…")
                res = run_worker({"appid": appid, "dll": dll, "action": "unlock", "all": True})
                results[appid] = res
                self.q.put(lambda a=appid, r=res: self._report(a, r, True))
                if i < len(ids):
                    time.sleep(1.5)  # give Steam a moment between games
            return results

        def done(results):
            self.log(f"Finished {len(results)} game(s).")
            res = results.get(current)
            if res and res.get("ok") and current == self.cur_appid:
                self._set_achs(res["achievements"])

        self._run_task(f"Unlocking all achievements in {len(ids)} game(s)…", work, done)


def main():
    _enable_dpi_awareness()
    root = tk.Tk()
    App(root)
    root.mainloop()
