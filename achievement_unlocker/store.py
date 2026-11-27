"""Looking up game names in the Steam store."""

import json
import urllib.request


def fetch_game_name(appid):
    try:
        url = f"https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.load(r)
        info = data.get(str(appid), {})
        if info.get("success"):
            return info["data"]["name"]
    except Exception:
        pass
    return None
