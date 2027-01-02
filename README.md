# Steamerizer

All your installed Steam games in one grid, with a play button on each. It runs as a small local web page, which you can use in your browser or as a KDE Plasma widget.

- **Most recently played first**, with a search box (<kbd>/</kbd> or <kbd>Ctrl</kbd>+<kbd>F</kbd>)
- **Recent achievements** in a bar at the bottom; hover over one for details
- **⋮ menu** on each game to open its achievements or hide it
- **Keeps itself up to date**: it scans your library at startup and when you click Rescan

Steamerizer only reads your Steam folder and never changes anything in it.

## Installation

You need Linux with systemd, Steam and [uv](https://docs.astral.sh/uv/). The widget also needs KDE Plasma 6 and Qt WebEngine (`qt6-webengine` on Arch and Manjaro).

### 1. The service

The service does the actual work, so install it even if you only want the widget.

```sh
sudo install -d -o "$USER" /opt/steamerizer    # only needed once
git clone https://github.com/domeniko-gentner/steamerizer.git
cd steamerizer
./install.sh
```

Your games are now at <http://steamerizer.localhost:1337>. The service starts by itself whenever you log in.

### 2. The Plasma widget

```sh
cd de.netzgoblin.steamerizer    # the script only works from inside this folder
bash install.sh
```

This restarts the Plasma shell, so your panel disappears for a moment. Then right-click the desktop or a panel, choose **Add Widgets** and search for "steamerizer".

### Updating

Run `git pull`, then `./install.sh` again. For the widget, run `bash update.sh` in its folder.

### Uninstalling

```sh
# Service, including its data
systemctl --user disable --now steamerizer
rm ~/.config/systemd/user/steamerizer.service
rm -r /opt/steamerizer/* /opt/steamerizer/.venv ~/.local/state/steamerizer

# Widget
kpackagetool6 -t Plasma/Applet -r de.netzgoblin.steamerizer
```

## Settings

All optional. Set them with `systemctl --user edit steamerizer`, for example:

```ini
[Service]
Environment=STEAM_PATH=/path/to/Steam
```

Then run `systemctl --user restart steamerizer`.

| Variable | Default | Purpose |
|---|---|---|
| `STEAM_PATH` | found automatically | Your Steam folder |
| `STEAMERIZER_PORT` | `1337` | Port of the web page. The widget always uses 1337, so change `targetUrl` in its `main.qml` too. |
| `STEAMERIZER_DATA` | `~/.local/state/steamerizer` | Where the database and images are kept. The service can't write anywhere else without further changes to its unit. |

## Something not working?

Check the service and its log first. Don't forget `--user`:

```sh
systemctl --user status steamerizer
journalctl --user -u steamerizer -f
```

- **No games:** set `STEAM_PATH` to your Steam folder.
- **The widget is empty:** the service probably isn't running.
- **A game has no picture:** neither Steam's cache nor the Store has one. Steamerizer asks the Store again on a scan after a day.
- **Achievements asks you to log in:** the link opens in your default browser, so log in to steamcommunity.com there.

## Development

```sh
uv sync
.venv/bin/python app.py
```

This starts a development server on <http://127.0.0.1:5000> that reloads when you change the code. It can run alongside the service. See [CLAUDE.md](CLAUDE.md) for how the code fits together.

---

Steamerizer is not affiliated with Valve. Steam and the Steam logo are trademarks of Valve Corporation.
