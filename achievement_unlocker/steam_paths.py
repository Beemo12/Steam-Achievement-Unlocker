"""Finding Steam and the Steamworks library (steam_api64.dll and friends) on this PC."""

import ctypes
import os
import platform

from .config import app_dir


def default_lib_name():
    system = platform.system()
    if system == "Windows":
        return "steam_api64.dll" if ctypes.sizeof(ctypes.c_void_p) == 8 else "steam_api.dll"
    if system == "Darwin":
        return "libsteam_api.dylib"
    return "libsteam_api.so"


def steam_roots():
    roots = []
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                roots.append(winreg.QueryValueEx(k, "SteamPath")[0])
        except Exception:
            pass
        roots += [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
    else:
        home = os.path.expanduser("~")
        roots += [
            os.path.join(home, ".steam", "steam"),
            os.path.join(home, ".local", "share", "Steam"),
            os.path.join(home, "Library", "Application Support", "Steam"),
        ]
    return [r for r in roots if r and os.path.isdir(r)]


def find_default_dll():
    """Look next to this script first, then inside installed Steam games."""
    name = default_lib_name()
    local = os.path.join(app_dir(), name)
    if os.path.isfile(local):
        return local
    for root in steam_roots():
        common = os.path.join(root, "steamapps", "common")
        if not os.path.isdir(common):
            continue
        base_depth = common.rstrip(os.sep).count(os.sep)
        for dirpath, dirnames, filenames in os.walk(common):
            if name in filenames:
                return os.path.join(dirpath, name)
            if dirpath.count(os.sep) - base_depth >= 3:
                dirnames[:] = []  # don't go too deep
    return ""
