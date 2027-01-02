# CLAUDE.md

Steamerizer is a small local web app (Flask + waitress, Python 3.15, uv) that shows the installed Steam games as a grid of banners with play buttons. It is Linux only; Windows support was dropped on purpose. See `README.md` for features, installation and settings.

## Commands

```sh
uv sync                                  # create or update .venv
.venv/bin/python app.py                  # dev server with auto-reload, http://127.0.0.1:5000, data in ./data
./install.sh                             # deploy to /opt/steamerizer and restart the service
systemctl --user status steamerizer
journalctl --user -u steamerizer -f      # log of the installed service
```

There are no tests and no linter. Check changes by running the app and loading the page.

The installed service at <http://steamerizer.localhost:1337> runs a *copy* of the code, so edits here have no effect on it until `./install.sh` is run.

## Rules

- **The Steam folder is read-only.** Never write, move or delete anything in it. All writes go to `DATA_DIR`, and file paths in `local_scanner.py` go through `_writable_path()`.
- **No tray icon.** It was considered and rejected; the app runs as a systemd user service.
- **No root.** Installing and running must work as a normal user. `/opt/steamerizer` belongs to the user, and ports below 1024 are out.
- **Listen on `127.0.0.1` only.** The app has no authentication.

## How it fits together

- `serve.py` is the production entry point and runs waitress in the foreground until SIGTERM. `app.py` holds the routes and is also the dev entry point.
- `local_scanner.scan()` runs in a background thread, at startup and on Rescan. It reads the library folders and app manifests, updates SQLite, then fetches banners: Steam's local cache first, the Store API (`steam_api.py`) only if that has none.
- `refresh_last_played()` rereads the manifests on every page load to keep the sort order current, so it has to stay fast.
- `achievements.py` parses Steam's binary stats files on every page load, so it has to stay fast too; the large schema files are cached until they change. Icons come from Steam's cache first, then Steam's image server.
- Games are marked uninstalled only if their library was reachable during the scan. Games on an unplugged drive must stay listed.
- Schema changes go in `connect()` as an `ALTER TABLE` after a column check, as for `hidden`. Existing databases have to keep working.
- `templates/index.html` is the whole frontend: CSS, icons and plain JavaScript in one file, with no build step.

## Gotchas

- `~/.steam/steam` is a symlink to the real Steam folder. Compare library paths with `_norm()`, which resolves symlinks, or the same library is counted twice.
- `install.sh` lists the files it copies by name. Add new modules, templates or static files there, or the installed service won't have them.
- Under systemd everything outside the state directory (`~/.local/state/steamerizer`, passed in as `STEAMERIZER_DATA`) is read-only, except a private `/tmp`. Code that writes elsewhere works in development and fails once installed.
- The port (1337) appears in `serve.py`, `install.sh` and `README.md`. Change them together.
- `README.md` is a short guide for users. Update it when installation, settings or visible features change, and keep it short.
