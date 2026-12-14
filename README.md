# Steamerizer

A small local web app that shows every Steam game installed on your PC as a grid of banners, in Steam's colours, with a play button on each one.

## What it does

- **Finds your installed games.** It locates Steam through the Windows registry, reads every library folder listed in `steamapps/libraryfolders.vdf`, and counts a game as installed when its `appmanifest_<appid>.acf` says it is fully installed.
- **Collects the banner art.** For each game it takes the horizontal header banner (460×215) from Steam's local image cache. When there isn't one, it asks the Steam Store API.
- **Notices uninstalled games.** On each scan, games whose manifest has disappeared are marked as uninstalled and leave the grid. Games in a library that can't be reached right now, such as one on an unplugged drive, are left untouched.
- **Shows them in your browser.** Hovering over a banner shows a play button that launches the game through `steam://run/<appid>`. While Steam starts the game, the tile shows a spinner and a notice appears at the bottom of the page. Clicking play again during that time does nothing, so a game isn't started twice.
- **Most recently played first.** The grid is sorted by the `LastPlayed` time Steam keeps in each game's manifest. Games you've never played come last, alphabetically. Reading the manifests takes only a few dozen milliseconds, so this is refreshed on every page load, without waiting for a scan.
- **Search.** The search box in the top bar filters the grid as you type. Upper and lower case, accents and ™/® don't matter, and the words can be in any order. Press <kbd>/</kbd> or <kbd>Ctrl</kbd>+<kbd>F</kbd> to jump to it and <kbd>Esc</kbd> to clear it.
- **Per-game menu.** The ⋮ menu on each tile has:
  - **Achievements**: opens your achievements for the game on the Steam Community website in a new tab. You need to be logged in to steamcommunity.com in that browser.
  - **Hide**: removes the game from the grid. Hidden games are listed under **Hidden** in the top bar, where you can unhide them.
- **Sits in the system tray.** The Steam icon in the tray opens the page, starts a rescan or quits the app.

### Your Steam folder is never changed

Steamerizer only ever *reads* from the Steam folder. All writes go through a single check that refuses any path outside the project's own `data/` folder. Everything it collects is stored there:

| Path | Contents |
|---|---|
| `data/steamerizer.db` | SQLite database of games, including uninstalled and hidden flags |
| `data/images/` | Copies of the banner images |
| `data/steamerizer.log` | Log file of the tray app |

To start over from scratch, quit Steamerizer and delete `data/`.

## Requirements

- Windows with Steam installed
- [uv](https://docs.astral.sh/uv/) (it installs Python 3.15 itself if needed)

## Setup

```powershell
git clone <this repository>
cd steamerizer
uv sync
```

`uv sync` creates `.venv` and installs Flask, waitress, pystray and Pillow.

## Running it

### Every day: in the tray

```powershell
.venv\Scripts\pythonw.exe serve.py
```

This starts a [waitress](https://docs.pylonsproject.org/projects/waitress/) server in the background with no console window, scans your library and puts the Steam icon in the system tray. Click the icon, or choose **Open Steamerizer**, to open <http://127.0.0.1:5001>.

The tray menu has:

- **Open Steamerizer**: opens the page in your browser
- **Rescan**: scans the Steam library again
- **Quit**: stops the server

The server only listens on `127.0.0.1`, so other devices on your network can't reach it. That's no loss, because the play buttons only work in a browser on the PC where Steam runs. If Steamerizer is already running, starting it again just opens the page.

Use `python` instead of `pythonw` to see the log in a console as well.

### Start it when you log in

1. Press <kbd>Win</kbd>+<kbd>R</kbd>, type `shell:startup` and press Enter.
2. In the folder that opens, create a new shortcut (right-click → **New → Shortcut**) with this target, using your project path:
   ```
   "E:\path\to\steamerizer\.venv\Scripts\pythonw.exe" "E:\path\to\steamerizer\serve.py"
   ```
3. Open the shortcut's **Properties** and set **Start in** to the project folder.

To stop it starting automatically, delete the shortcut again.

### While developing

```powershell
.venv\Scripts\python.exe app.py
```

This runs Flask's development server with debug mode and auto-reload on <http://127.0.0.1:5000>. Don't use it for everyday use. The tray app uses port 5001, so the two can run at the same time.

## Configuration

These are environment variables, all optional:

| Variable | Default | Purpose |
|---|---|---|
| `STEAM_PATH` | read from the registry | Steam install folder, if it can't be found automatically |
| `STEAMERIZER_PORT` | `5001` | Port for the tray app's server |

Some settings live as constants at the top of `local_scanner.py`:

- `EXCLUDED_APPIDS` and `EXCLUDED_NAME_PREFIXES`: apps that are never listed, such as Steamworks redistributables and Proton. Hiding a game from its ⋮ menu is usually easier.
- `HEADER_NAMES`: which cached image files count as the banner.
- `STORE_RETRY_SECONDS`: how long to wait before asking the Store API again for a game it had no image for. The default is one day.

In `templates/index.html`, `LAUNCH_MS` sets how long the launch feedback stays visible after clicking play (6 seconds by default). Steam doesn't tell the browser when a game has actually started, so the feedback ends after this time.

## Project layout

| File | Purpose |
|---|---|
| `serve.py` | Tray app: runs waitress and the tray icon |
| `app.py` | Flask app: the page, hide/unhide, rescan, images and favicon |
| `local_scanner.py` | Reads the Steam folder (read-only) and stores the results in `data/` |
| `steam_api.py` | Steam Store API calls, used for missing banner images |
| `templates/index.html` | The page: grid, search, play overlay with launch feedback, and ⋮ menu |

## Troubleshooting

- **No games, or an error about the Steam directory:** set `STEAM_PATH` to your Steam install folder.
- **A game has no image, only its name:** the game isn't in Steam's local image cache and the Store has no page for it (common for tools and drivers). The Store is asked again after a day.
- **Changes don't show up after updating:** an old server may still be running. Quit the tray app (port 5001) or stop the dev server (port 5000) and start it again.
- **Achievements asks you to log in, or shows the wrong account:** the link goes to whichever Steam account is logged in to steamcommunity.com in your browser.
- **Something else went wrong:** check `data/steamerizer.log`.

Steamerizer is not affiliated with Valve. Steam and the Steam logo are trademarks of Valve Corporation; the logo is read from your own Steam installation and isn't included in this repository.
