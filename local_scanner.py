"""Scans the local Steam installation for installed games.

The Steam directory is treated as strictly read-only: this module only ever
opens files there for reading (and reads the registry with read access).
Everything it collects goes into DATA_DIR, and every write is checked by
_writable_path() to make sure it lands inside DATA_DIR.
"""

import logging
import os
import re
import shutil
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

import steam_api

log = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
IMAGE_DIR = DATA_DIR / "images"
DB_PATH = DATA_DIR / "steamerizer.db"

# The horizontal header capsule (460x215), not the vertical library_600x900 poster.
HEADER_NAMES = ("library_header.jpg", "header.jpg")

# How long to wait before asking the Store API again for a game it had no image for.
STORE_RETRY_SECONDS = 24 * 60 * 60
# Pause between Store API calls, to stay well under its rate limit.
STORE_DELAY_SECONDS = 0.5

# Installed "apps" that are not games.
EXCLUDED_APPIDS = {228980}  # Steamworks Common Redistributables
EXCLUDED_NAME_PREFIXES = ("Proton", "Steam Linux Runtime", "Steamworks Common")

STATE_FULLY_INSTALLED = 4  # bit in an app manifest's StateFlags

_scan_lock = threading.Lock()


class SteamNotFoundError(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Reading Steam (read-only)
# --------------------------------------------------------------------------- #

def find_steam_path() -> Path:
    """Locate the Steam directory: STEAM_PATH env var, then the registry, then defaults."""
    env = os.environ.get("STEAM_PATH")
    if env and Path(env).is_dir():
        return Path(env)

    try:
        import winreg
    except ImportError:
        winreg = None
    if winreg:
        keys = (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        )
        for hive, subkey, value in keys:
            try:
                with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
                    path = Path(winreg.QueryValueEx(key, value)[0])
            except OSError:
                continue
            if path.is_dir():
                return path

    for path in (
        Path(r"C:\Program Files (x86)\Steam"),
        Path.home() / ".steam" / "steam",
        Path.home() / ".local" / "share" / "Steam",
    ):
        if path.is_dir():
            return path
    raise SteamNotFoundError("Could not find the Steam directory. Set STEAM_PATH to point at it.")


_VDF_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])|//[^\n]*|\s+')


def parse_vdf(text: str) -> dict:
    """Parse Valve's KeyValues text format. Keys are lower-cased."""
    root: dict = {}
    stack = [root]
    key = None
    for match in _VDF_TOKEN.finditer(text):
        string, brace = match.group(1), match.group(2)
        if brace == "{":
            child: dict = {}
            if key is not None:
                stack[-1][key] = child
            stack.append(child)
            key = None
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
            key = None
        elif string is not None:
            string = re.sub(r'\\(["\\])', r"\1", string)
            if key is None:
                key = string.lower()
            else:
                stack[-1][key] = string
                key = None
    return root


def _read_vdf(path: Path) -> dict:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return parse_vdf(f.read())


def _norm(path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def library_folders(steam: Path) -> list[Path]:
    """All Steam library folders, including the main Steam directory."""
    libraries = [steam]
    try:
        data = _read_vdf(steam / "steamapps" / "libraryfolders.vdf")
    except OSError:
        data = {}
    for key, entry in data.get("libraryfolders", {}).items():
        if not key.isdigit():
            continue
        path = entry.get("path") if isinstance(entry, dict) else entry  # old format: "1" "D:\\Lib"
        if path:
            libraries.append(Path(path))

    unique, seen = [], set()
    for lib in libraries:
        if _norm(lib) not in seen:
            seen.add(_norm(lib))
            unique.append(lib)
    return unique


def _int(value, default=0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def read_manifests(library: Path) -> list[dict]:
    """Fully installed apps in one library, from its appmanifest_*.acf files."""
    games = []
    for acf in (library / "steamapps").glob("appmanifest_*.acf"):
        try:
            state = _read_vdf(acf).get("appstate", {})
        except OSError as e:
            log.warning("Could not read %s: %s", acf, e)
            continue
        appid = _int(state.get("appid"), None)
        if appid is None:
            continue
        if not _int(state.get("stateflags")) & STATE_FULLY_INSTALLED:
            continue
        games.append({
            "appid": appid,
            "name": state.get("name") or f"App {appid}",
            "installdir": state.get("installdir"),
            "last_played": _int(state.get("lastplayed")) or None,
            "library": str(library),
        })
    return games


def _is_game(game: dict) -> bool:
    return game["appid"] not in EXCLUDED_APPIDS and not game["name"].startswith(EXCLUDED_NAME_PREFIXES)


def find_local_header(steam: Path, appid: int) -> Path | None:
    """The newest horizontal header image for an app in Steam's library cache."""
    cache = steam / "appcache" / "librarycache"
    candidates = []
    folder = cache / str(appid)  # current layout: <appid>/[<hash>/]library_header.jpg
    if folder.is_dir():
        for name in HEADER_NAMES:
            candidates.extend(p for p in folder.rglob(name) if p.is_file())
    for name in HEADER_NAMES:  # older layout: <appid>_header.jpg
        legacy = cache / f"{appid}_{name}"
        if legacy.is_file():
            candidates.append(legacy)
    return max(candidates, key=lambda p: p.stat().st_mtime) if candidates else None


# --------------------------------------------------------------------------- #
# Writing our own data (DATA_DIR only)
# --------------------------------------------------------------------------- #

def _writable_path(path: Path) -> Path:
    """Refuse any write outside DATA_DIR. Every write in this module goes through here."""
    resolved = path.resolve()
    if not resolved.is_relative_to(DATA_DIR.resolve()):
        raise PermissionError(f"Refusing to write outside {DATA_DIR}: {resolved}")
    return resolved


def _write_image(appid: int, suffix: str, write) -> str:
    """Write an image for appid atomically via write(tmp_path); returns its file name."""
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    dst = _writable_path(IMAGE_DIR / f"{appid}{suffix}")
    tmp = _writable_path(IMAGE_DIR / f"{appid}{suffix}.tmp")
    write(tmp)
    os.replace(tmp, dst)
    return dst.name


def _copy_local_image(src: Path, appid: int) -> str:
    suffix = src.suffix.lower()
    dst = IMAGE_DIR / f"{appid}{suffix}"
    if dst.is_file():
        s, d = src.stat(), dst.stat()
        if s.st_size == d.st_size and s.st_mtime <= d.st_mtime:
            return dst.name  # already up to date
    return _write_image(appid, suffix, lambda tmp: shutil.copyfile(src, tmp))  # reads src only


def _save_store_image(appid: int, url: str) -> str:
    data = steam_api.download(url)
    suffix = Path(url.split("?", 1)[0]).suffix.lower() or ".jpg"
    return _write_image(appid, suffix, lambda tmp: tmp.write_bytes(data))


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(_writable_path(DB_PATH), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS games (
            appid            INTEGER PRIMARY KEY,
            name             TEXT NOT NULL,
            library          TEXT,
            installdir       TEXT,
            last_played      INTEGER,
            installed        INTEGER NOT NULL DEFAULT 1,
            image            TEXT,
            image_source     TEXT,
            image_checked_at REAL,
            first_seen       TEXT,
            last_seen        TEXT,
            uninstalled_at   TEXT
        );
        CREATE TABLE IF NOT EXISTS meta (
            key   TEXT PRIMARY KEY,
            value TEXT
        );
    """)
    columns = {r["name"] for r in db.execute("PRAGMA table_info(games)")}
    if "hidden" not in columns:  # added after the first version of the schema
        db.execute("ALTER TABLE games ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
    return db


def _set_meta(db, key: str, value) -> None:
    db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))


def _update_image(db, steam: Path, appid: int) -> None:
    row = db.execute(
        "SELECT image, image_source, image_checked_at FROM games WHERE appid = ?", (appid,)
    ).fetchone()

    local = find_local_header(steam, appid)
    if local:
        try:
            name = _copy_local_image(local, appid)
        except OSError as e:
            log.warning("Could not copy image for %s: %s", appid, e)
        else:
            db.execute("UPDATE games SET image = ?, image_source = 'local' WHERE appid = ?", (name, appid))
            return

    if row["image"] and (IMAGE_DIR / row["image"]).is_file():
        return  # keep the image we already have
    if row["image_checked_at"] and time.time() - row["image_checked_at"] < STORE_RETRY_SECONDS:
        return  # asked the Store recently without success

    name = None
    try:
        url = steam_api.get_header_image_url(appid)
        if url:
            name = _save_store_image(appid, url)
    except (OSError, ValueError) as e:
        log.warning("Store API image lookup failed for %s: %s", appid, e)
    time.sleep(STORE_DELAY_SECONDS)
    db.execute(
        "UPDATE games SET image = ?, image_source = ?, image_checked_at = ? WHERE appid = ?",
        (name, "store" if name else None, time.time(), appid),
    )


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #

def is_scanning() -> bool:
    return _scan_lock.locked()


def scan() -> dict:
    """Scan Steam, update the database and images, and mark uninstalled games."""
    with _scan_lock:
        now = datetime.now().isoformat(timespec="seconds")
        with connect() as db:
            try:
                steam = find_steam_path()
            except SteamNotFoundError as e:
                _set_meta(db, "last_error", str(e))
                raise

            libraries = library_folders(steam)
            reachable = [lib for lib in libraries if (lib / "steamapps").is_dir()]
            unreachable = [str(lib) for lib in libraries if lib not in reachable]

            found: dict[int, dict] = {}
            for lib in reachable:
                for game in read_manifests(lib):
                    if _is_game(game):
                        found.setdefault(game["appid"], game)

            known = {r["appid"] for r in db.execute("SELECT appid FROM games")}
            for g in found.values():
                db.execute("""
                    INSERT INTO games (appid, name, library, installdir, last_played,
                                       installed, first_seen, last_seen)
                    VALUES (:appid, :name, :library, :installdir, :last_played, 1, :now, :now)
                    ON CONFLICT (appid) DO UPDATE SET
                        name = excluded.name, library = excluded.library,
                        installdir = excluded.installdir, last_played = excluded.last_played,
                        installed = 1, last_seen = excluded.last_seen, uninstalled_at = NULL
                """, {**g, "now": now})

            # A game is uninstalled if its library was scanned and its manifest is gone.
            # Games in a library we could not reach (e.g. an unplugged drive) are left alone.
            reachable_norm = {_norm(lib) for lib in reachable}
            uninstalled = []
            for r in db.execute("SELECT appid, library FROM games WHERE installed = 1").fetchall():
                if r["appid"] not in found and (not r["library"] or _norm(r["library"]) in reachable_norm):
                    uninstalled.append(r["appid"])
            db.executemany(
                "UPDATE games SET installed = 0, uninstalled_at = ? WHERE appid = ?",
                [(now, appid) for appid in uninstalled],
            )
            db.commit()

            for appid in found:
                _update_image(db, steam, appid)
                db.commit()

            _set_meta(db, "last_scan", now)
            _set_meta(db, "last_error", None)

        summary = {
            "steam_path": str(steam),
            "installed": len(found),
            "new": len(found.keys() - known),
            "uninstalled": len(uninstalled),
            "unreachable_libraries": unreachable,
        }
        log.info("Scan finished: %s", summary)
        return summary


def refresh_last_played() -> None:
    """Re-read LastPlayed from the app manifests without a full scan.

    Steam updates LastPlayed in each appmanifest_<appid>.acf when a game is played.
    Reading all of them takes a few dozen milliseconds, so this runs on every page load.
    Like the scan, it only reads from the Steam folder.
    """
    try:
        steam = find_steam_path()
    except SteamNotFoundError:
        return
    rows = [
        (game["last_played"], game["appid"])
        for lib in library_folders(steam)
        if (lib / "steamapps").is_dir()
        for game in read_manifests(lib)
    ]
    with connect() as db:
        db.executemany("UPDATE games SET last_played = ? WHERE appid = ? AND last_played IS NOT ?",
                       [(played, appid, played) for played, appid in rows])


def installed_games(hidden: bool = False) -> list[dict]:
    """Installed games, either the visible ones or the ones the user has hidden.

    Most recently played first; games never played come last, alphabetically.
    """
    with connect() as db:
        rows = db.execute(
            "SELECT appid, name, image, last_played FROM games WHERE installed = 1 AND hidden = ? "
            "ORDER BY last_played IS NULL, last_played DESC, name COLLATE NOCASE",
            (int(hidden),),
        ).fetchall()
    return [dict(r) for r in rows]


def hidden_count() -> int:
    with connect() as db:
        return db.execute("SELECT COUNT(*) FROM games WHERE installed = 1 AND hidden = 1").fetchone()[0]


def set_hidden(appid: int, hidden: bool) -> None:
    with connect() as db:
        db.execute("UPDATE games SET hidden = ? WHERE appid = ?", (int(hidden), appid))


def steam_icon_path() -> Path | None:
    """Steam's own logo from its install folder (only ever read, never copied)."""
    try:
        icon = find_steam_path() / "public" / "steam_tray.ico"
    except SteamNotFoundError:
        return None
    return icon if icon.is_file() else None


def get_meta(key: str) -> str | None:
    with connect() as db:
        row = db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None
