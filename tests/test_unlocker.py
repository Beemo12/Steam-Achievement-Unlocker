"""
Tests for the parts that don't need Steam running.
Run with:  python -m unittest
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from achievement_unlocker import config, steam_paths, worker

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ConfigTests(unittest.TestCase):
    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with mock.patch.object(config, "CONFIG_PATH", path):
                config.save_config({"dll": "C:/games/steam_api64.dll", "games": [620]})
                self.assertEqual(config.load_config(), {"dll": "C:/games/steam_api64.dll", "games": [620]})

    def test_missing_config_gives_empty_dict(self):
        with mock.patch.object(config, "CONFIG_PATH", "/does/not/exist.json"):
            self.assertEqual(config.load_config(), {})

    def test_app_dir_is_project_folder(self):
        self.assertEqual(os.path.abspath(config.app_dir()), PROJECT_DIR)


class SteamPathTests(unittest.TestCase):
    def test_library_name_matches_platform(self):
        self.assertIn(steam_paths.default_lib_name(),
                      {"steam_api64.dll", "steam_api.dll", "libsteam_api.dylib", "libsteam_api.so"})

    def test_finds_library_inside_a_game_folder(self):
        name = steam_paths.default_lib_name()
        with tempfile.TemporaryDirectory() as steam, tempfile.TemporaryDirectory() as app:
            game = os.path.join(steam, "steamapps", "common", "Portal 2", "bin")
            os.makedirs(game)
            open(os.path.join(game, name), "w").close()
            with mock.patch.object(steam_paths, "steam_roots", return_value=[steam]), \
                 mock.patch.object(steam_paths, "app_dir", return_value=app):
                self.assertEqual(steam_paths.find_default_dll(), os.path.join(game, name))

    def test_returns_empty_string_when_not_found(self):
        with tempfile.TemporaryDirectory() as app:
            with mock.patch.object(steam_paths, "steam_roots", return_value=[]), \
                 mock.patch.object(steam_paths, "app_dir", return_value=app):
                self.assertEqual(steam_paths.find_default_dll(), "")


class WorkerTests(unittest.TestCase):
    def run_main(self, request_text):
        p = subprocess.run([sys.executable, os.path.join(PROJECT_DIR, "main.py"), "--worker"],
                           input=request_text, capture_output=True, text=True, timeout=30)
        line = [l for l in p.stdout.splitlines() if l.startswith(worker.RESULT_MARK)][-1]
        return json.loads(line[len(worker.RESULT_MARK):])

    def test_bad_request_is_reported(self):
        result = self.run_main("{}")
        self.assertFalse(result["ok"])
        self.assertIn("Bad request", result["error"])

    def test_missing_library_is_reported(self):
        result = self.run_main(json.dumps({"appid": 620, "dll": "/no/such/steam_api64.dll"}))
        self.assertFalse(result["ok"])
        self.assertIn("Could not load", result["error"])

    def test_run_worker_returns_the_result(self):
        result = worker.run_worker({"appid": 620, "dll": "/no/such/steam_api64.dll", "action": "list"})
        self.assertFalse(result["ok"])
        self.assertIn("Could not load", result["error"])


if __name__ == "__main__":
    unittest.main()
