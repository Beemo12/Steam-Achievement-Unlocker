# Steam Achievement Unlocker

A desktop app made with Python and Tkinter for viewing, unlocking and re-locking Steam achievements. It talks to the Steam client that is already running on your PC through the official Steamworks library, so you never enter a username or password.

<img width="1147" height="756" alt="steam achievement unlocker" src="https://github.com/user-attachments/assets/79c0eb95-5ed3-4e16-8968-2ff03b29802d" />

## Features

- Add games by App ID; game names are looked up automatically
- See every achievement for a game, with search and filters
- Unlock or re-lock selected achievements
- Unlock everything in one game, or in every game on your list
- Finds `steam_api64.dll` automatically, or lets you browse for it
- Each game runs in its own short-lived worker process, because the Steam API can only handle one App ID per process
- Works on Windows, macOS and Linux

## Requirements

- Python 3.8 or newer (Tkinter is included with the standard installers)
- Steam running and logged in
- A copy of the Steamworks library. Most Steam games include one, for example `steamapps/common/<SomeGame>/steam_api64.dll`

## Usage

```
python main.py
```

Use it on your own account at your own risk. Changing achievements you didn't earn can go against the rules of some games or communities.

## Project structure

```
├── main.py                    Starts the app (or a worker, with --worker)
├── achievement_unlocker/
│   ├── gui.py                 The Tkinter window
│   ├── worker.py              Runs each Steam job in its own process
│   ├── steam_stats.py         Talks to the Steamworks library with ctypes
│   ├── steam_paths.py         Finds Steam and steam_api64.dll
│   ├── store.py               Looks up game names in the Steam store
│   └── config.py              App name and saved settings
└── tests/
    └── test_unlocker.py       Unit tests
```

## Running the tests

The tests cover the parts that don't need Steam: settings, finding the library and the worker's error handling.

```
python -m unittest -v
```

## Building an exe

With [PyInstaller](https://pyinstaller.org):

```
pip install pyinstaller
pyinstaller --onefile --windowed --name SteamAchievementUnlocker main.py
```

The exe ends up in the `dist` folder. Upload it to GitHub Releases instead of adding it to the repo.

## Built with

- Python, Tkinter (GUI) and ctypes (to call the Steamworks C API)
- subprocess and threading to keep the interface responsive

## What I learned

- Calling a C library from Python with ctypes
- Keeping a GUI responsive with worker threads and processes
- Designing a desktop interface with Tkinter
- Splitting a program into modules and writing unit tests
