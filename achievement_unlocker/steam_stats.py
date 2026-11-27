"""
Talking to Steam through the Steamworks C library with ctypes.

The Steam API can only be initialised for one App ID per process, so this
class is only used inside a worker process (see worker.py).
"""

import ctypes
import time


class SteamStats:
    def __init__(self, lib_path):
        try:
            self.lib = ctypes.CDLL(lib_path)
        except OSError as e:
            raise RuntimeError(
                f"Could not load {lib_path}: {e}. The library must match your Python "
                f"(64-bit Python needs steam_api64.dll)."
            )
        self._init_api()
        self.stats = self._get_interface()
        self._bind()

    def _fn(self, name, restype, argtypes):
        f = getattr(self.lib, name)
        f.restype = restype
        f.argtypes = argtypes
        return f

    def _has(self, name):
        return hasattr(self.lib, name)

    def _init_api(self):
        if self._has("SteamAPI_InitFlat"):  # SDK 1.58+
            init = self._fn("SteamAPI_InitFlat", ctypes.c_int, [ctypes.c_char_p])
            err = ctypes.create_string_buffer(1024)
            code = init(err)
            if code != 0:
                msg = err.value.decode("utf-8", "replace") or f"code {code}"
                raise RuntimeError(f"Steam API init failed: {msg}. Is Steam running, and do you own this game?")
            return
        for name in ("SteamAPI_InitSafe", "SteamAPI_Init"):
            if self._has(name):
                if not self._fn(name, ctypes.c_bool, [])():
                    raise RuntimeError("Steam API init failed. Is Steam running and logged in, and do you own this game?")
                return
        raise RuntimeError("This steam_api library has no init function I recognise.")

    def _get_interface(self):
        for v in ("v013", "v012", "v011", "v010"):
            name = f"SteamAPI_SteamUserStats_{v}"
            if self._has(name):
                ptr = self._fn(name, ctypes.c_void_p, [])()
                if ptr:
                    return ptr
        raise RuntimeError("Could not open ISteamUserStats. Try a newer steam_api library (from a recent game).")

    def _bind(self):
        P, S, B = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_bool
        pre = "SteamAPI_ISteamUserStats_"
        self._run_callbacks = self._fn("SteamAPI_RunCallbacks", None, [])
        self._shutdown = self._fn("SteamAPI_Shutdown", None, [])
        self._request = (self._fn(pre + "RequestCurrentStats", B, [P])
                         if self._has(pre + "RequestCurrentStats") else None)  # removed in newer SDKs
        self._num = self._fn(pre + "GetNumAchievements", ctypes.c_uint32, [P])
        self._name = self._fn(pre + "GetAchievementName", S, [P, ctypes.c_uint32])
        self._get = self._fn(pre + "GetAchievement", B, [P, S, ctypes.POINTER(B)])
        self._attr = self._fn(pre + "GetAchievementDisplayAttribute", S, [P, S, S])
        self._set = self._fn(pre + "SetAchievement", B, [P, S])
        self._clear = self._fn(pre + "ClearAchievement", B, [P, S])
        self._store = self._fn(pre + "StoreStats", B, [P])

    def wait_for_stats(self, timeout=15.0):
        if self._request:
            self._request(self.stats)
        end = time.time() + timeout
        while time.time() < end:
            self._run_callbacks()
            n = self._num(self.stats)
            if n:
                first = self._name(self.stats, 0)
                flag = ctypes.c_bool()
                if first and self._get(self.stats, first, ctypes.byref(flag)):
                    return n  # user stats are loaded
            time.sleep(0.1)
        return 0

    def list(self):
        n = self.wait_for_stats()
        out = []
        for i in range(n):
            api = self._name(self.stats, i)
            if not api:
                continue
            flag = ctypes.c_bool()
            self._get(self.stats, api, ctypes.byref(flag))

            def attr(key):
                v = self._attr(self.stats, api, key)
                return v.decode("utf-8", "replace") if v else ""

            out.append({
                "api": api.decode("utf-8", "replace"),
                "name": attr(b"name"),
                "desc": attr(b"desc"),
                "hidden": attr(b"hidden") == "1",
                "achieved": bool(flag.value),
            })
        return out

    def apply(self, names, unlock=True):
        self.wait_for_stats()
        fn = self._set if unlock else self._clear
        done, failed = [], []
        for name in names:
            (done if fn(self.stats, name.encode("utf-8")) else failed).append(name)
        stored = bool(self._store(self.stats))
        end = time.time() + 3  # let Steam send the update before we exit
        while time.time() < end:
            self._run_callbacks()
            time.sleep(0.1)
        return done, failed, stored

    def shutdown(self):
        try:
            self._shutdown()
        except Exception:
            pass
