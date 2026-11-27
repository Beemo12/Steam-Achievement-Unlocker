#!/usr/bin/env python3
"""
Steam Achievement Unlocker

No Steam username/password is ever entered here. The tool talks to the Steam
client that is already running and logged in on this PC, through the official
Steamworks library (steam_api64.dll / libsteam_api.so / libsteam_api.dylib).

Run:  python main.py
The same script is started again with --worker for each Steam job.
"""

import sys

if __name__ == "__main__":
    if "--worker" in sys.argv:
        from achievement_unlocker.worker import worker_main
        worker_main()
    else:
        from achievement_unlocker.gui import main
        main()
