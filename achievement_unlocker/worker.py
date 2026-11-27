"""
Worker processes.

The GUI starts one short-lived worker per Steam job. The worker reads a JSON
request on stdin, does the job for that one App ID, and prints the result as
one JSON line that starts with RESULT_MARK.
"""

import json
import os
import subprocess
import sys

from .config import app_dir
from .steam_stats import SteamStats

RESULT_MARK = "@@RESULT@@"


def _emit(result):
    sys.stdout.write(RESULT_MARK + json.dumps(result) + "\n")
    sys.stdout.flush()


def worker_main():
    try:
        req = json.loads(sys.stdin.read() or "{}")
        appid = str(int(req["appid"]))
    except Exception as e:
        _emit({"ok": False, "error": f"Bad request: {e}"})
        return

    os.environ["SteamAppId"] = appid
    os.environ["SteamGameId"] = appid
    steam = None
    try:
        steam = SteamStats(req["dll"])
        action = req.get("action", "list")
        achs = steam.list()
        if action == "list":
            res = {"ok": True, "achievements": achs}
        elif action in ("unlock", "lock"):
            unlock = action == "unlock"
            if req.get("all"):
                # unlock -> every locked one; lock -> every unlocked one
                names = [a["api"] for a in achs if a["achieved"] != unlock]
            else:
                names = list(req.get("names") or [])
            if names:
                done, failed, stored = steam.apply(names, unlock)
                achs = steam.list()
            else:
                done, failed, stored = [], [], True
            res = {"ok": True, "done": done, "failed": failed,
                   "stored": stored, "achievements": achs}
        else:
            res = {"ok": False, "error": f"Unknown action: {action}"}
    except Exception as e:
        res = {"ok": False, "error": str(e)}
    finally:
        if steam:
            steam.shutdown()
    _emit(res)


def run_worker(req, timeout=90):
    """Run one Steam job in a separate process and return its JSON result."""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--worker"]
    else:
        cmd = [sys.executable, os.path.join(app_dir(), "main.py"), "--worker"]
    appid = str(req["appid"])
    env = dict(os.environ, SteamAppId=appid, SteamGameId=appid)
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    try:
        p = subprocess.run(cmd, input=json.dumps(req), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           env=env, cwd=app_dir(), creationflags=flags)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Timed out talking to Steam."}
    for line in reversed(p.stdout.splitlines()):
        if line.startswith(RESULT_MARK):
            return json.loads(line[len(RESULT_MARK):])
    tail = (p.stderr or "").strip()[-400:]
    return {"ok": False, "error": f"Worker exited with code {p.returncode}. {tail}"}
