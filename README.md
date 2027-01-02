# Steamerizer

A small local web app that shows every Steam game installed on your PC as a grid of banners, in Steam's colours, with a play button on each one.

## What it does

- **Finds your installed games.** It locates Steam in its usual folders (including Flatpak), reads every library folder listed in `steamapps/libraryfolders.vdf`, and counts a game as installed when its `appmanifest_<appid>.acf` says it is fully installed.
- **Collects the banner art.** For each game it takes the horizontal header banner (460×215) from Steam's local image cache. When there isn't one, it asks the Steam Store API.
- **Notices uninstalled games.** On each scan, games whose manifest has disappeared are marked as uninstalled and leave the grid. Games in a library that can't be reached right now, such as one on an unplugged drive, are left untouched.
- **Shows them in your browser.** Hovering over a banner shows a play button that launches the game through `steam://run/<appid>`. While Steam starts the game, the tile shows a spinner and a notice appears at the bottom of the page. Clicking play again during that time does nothing, so a game isn't started twice.
- **Most recently played first.** The grid is sorted by the `LastPlayed` time Steam keeps in each game's manifest. Games you've never played come last, alphabetically. Reading the manifests takes only a few dozen milliseconds, so this is refreshed on every page load, without waiting for a scan.
- **Search.** The search box in the top bar filters the grid as you type. Upper and lower case, accents and ™/® don't matter, and the words can be in any order. Press <kbd>/</kbd> or <kbd>Ctrl</kbd>+<kbd>F</kbd> to jump to it and <kbd>Esc</kbd> to clear it.
- **Per-game menu.** The ⋮ menu on each tile has:
  - **Achievements**: opens your achievements for the game on the Steam Community website in a new tab. You need to be logged in to steamcommunity.com in that browser.
  - **Hide**: removes the game from the grid. Hidden games are listed under **Hidden** in the top bar, where you can unhide them.
- **Recent achievements.** A bar at the bottom of the page shows the icons of the last 10 achievements you unlocked (5 in a narrow window), newest first. Hover over one for the game, the achievement and its description; click it to open that game's achievements on the Steam Community website. They come from Steam's local stats files and are refreshed on every page load, every minute while the page is visible, and when it becomes visible again, such as when the widget's popup opens. Uninstalled games are included, hidden games are not. If several Steam accounts are used on the PC, the one that played last is shown.
- **Runs in the background.** As a systemd user service that starts when you log in.

### Your Steam folder is never changed

Steamerizer only ever *reads* from the Steam folder. All writes go through a single check that refuses any path outside its own data folder. That is `data/` in the project, or `~/.local/state/steamerizer` for the installed service:

| Path | Contents |
|---|---|
| `steamerizer.db` | SQLite database of games, including uninstalled and hidden flags |
| `images/` | Copies of the banner images, and achievement icons missing from Steam's cache |

To start over from scratch, stop Steamerizer and delete that folder.

## Requirements

- Linux with systemd and Steam installed
- [uv](https://docs.astral.sh/uv/) (it installs Python 3.15 itself if needed)

## Installing it

`/opt/steamerizer` has to exist and belong to you. Everything after that runs as your normal user, without root:

```sh
git clone <this repository>
cd steamerizer
./install.sh
```

This copies the app to `/opt/steamerizer`, creates its virtual environment there, and installs, enables and starts `~/.config/systemd/user/steamerizer.service`. The page is then at <http://steamerizer.localhost:1337>, and the service starts whenever you log in. Run `./install.sh` again to update.

```sh
systemctl --user status steamerizer      # is it running?
systemctl --user restart steamerizer
journalctl --user -u steamerizer -f      # log
systemctl --user edit steamerizer        # set environment variables, see Configuration
```

The data is kept in `~/.local/state/steamerizer`. systemd makes everything else read-only for the service, including your Steam folder.

To uninstall:

```sh
systemctl --user disable --now steamerizer
rm ~/.config/systemd/user/steamerizer.service
rm -r /opt/steamerizer/* /opt/steamerizer/.venv ~/.local/state/steamerizer
```

## Network access

The server only listens on `127.0.0.1`, so other devices on your network can't reach it. That's no loss, because the play buttons only work in a browser on the PC where Steam runs. Browsers resolve `steamerizer.localhost` to your own machine by themselves, so it needs no DNS or hosts entry.

### While developing

```sh
uv sync
.venv/bin/python app.py
```

This runs Flask's development server with debug mode and auto-reload on <http://127.0.0.1:5000>. Don't use it for everyday use. The installed app uses port 1337, so the two can run at the same time.

## Configuration

These are environment variables, all optional:

| Variable | Default | Purpose |
|---|---|---|
| `STEAM_PATH` | found automatically | Steam install folder, if it can't be found automatically |
| `STEAMERIZER_PORT` | `1337` | Port of the server |
| `STEAMERIZER_DATA` | `data/` in the project | Where the database and images are stored. The installed service sets it. |

Some settings live as constants at the top of `local_scanner.py`:

- `EXCLUDED_APPIDS` and `EXCLUDED_NAME_PREFIXES`: apps that are never listed, such as Steamworks redistributables and Proton. Hiding a game from its ⋮ menu is usually easier.
- `HEADER_NAMES`: which cached image files count as the banner.
- `STORE_RETRY_SECONDS`: how long to wait before asking the Store API again for a game it had no image for. The default is one day.

In `templates/index.html`, `LAUNCH_MS` sets how long the launch feedback stays visible after clicking play (6 seconds by default). Steam doesn't tell the browser when a game has actually started, so the feedback ends after this time.

## Project layout

| File | Purpose |
|---|---|
| `serve.py` | Runs the app with waitress; this is what the service starts |
| `install.sh`, `steamerizer.service` | Installs to `/opt/steamerizer` and runs it as a systemd user service |
| `app.py` | Flask app: the page, hide/unhide, rescan, images and favicon |
| `local_scanner.py` | Reads the Steam folder (read-only) and stores the results in `data/` |
| `achievements.py` | Reads recent achievements from Steam's binary stats files (read-only) |
| `local_format.py` | Dates in your own region's format |
| `steam_api.py` | Steam Store API calls, used for missing banner images |
| `templates/index.html` | The page: grid, search, play overlay with launch feedback, ⋮ menu, and achievements bar |

## Troubleshooting

- **No games, or an error about the Steam directory:** set `STEAM_PATH` to your Steam install folder.
- **A game has no image, only its name:** the game isn't in Steam's local image cache and the Store has no page for it (common for tools and drivers). The Store is asked again after a day.
- **Changes don't show up after updating:** an old server may still be running. Run `./install.sh` to copy your changes to `/opt/steamerizer` and restart the service (port 1337), or restart the dev server (port 5000).
- **Achievements asks you to log in, or shows the wrong account:** the link goes to whichever Steam account is logged in to steamcommunity.com in your browser.
- **Something else went wrong:** check `journalctl --user -u steamerizer`.

Steamerizer is not affiliated with Valve. Steam and the Steam logo are trademarks of Valve Corporation; the logo is read from your own Steam installation and isn't included in this repository.
