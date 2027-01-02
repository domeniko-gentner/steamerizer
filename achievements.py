"""The most recently unlocked achievements, read from Steam's local stats files.

Steam keeps two binary files per game in appcache/stats:
  UserGameStats_<account>_<appid>.bin   when each achievement was unlocked
  UserGameStatsSchema_<appid>.bin       achievement names, descriptions and icons

Like local_scanner, this only ever reads from the Steam folder.
"""

import logging
import re
import struct
from functools import lru_cache
from pathlib import Path

import local_scanner
import steam_api

log = logging.getLogger(__name__)

ICON_NAME = re.compile(r"([0-9a-f]{40})\.(?:jpg|png)")
ICON_URL = "https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/{appid}/{icon}"

_USER_STATS_NAME = re.compile(r"UserGameStats_(\d+)_(\d+)\.bin")
_BAD_FILE = (OSError, ValueError, struct.error, IndexError)  # unreadable, or not in the format we know

# Value types in Valve's binary KeyValues format
_MAP, _STRING, _INT32, _FLOAT, _POINTER, _COLOR, _UINT64, _END, _INT64 = 0, 1, 2, 3, 4, 6, 7, 8, 10
_NUMBERS = {
    _INT32: struct.Struct("<i"), _FLOAT: struct.Struct("<f"), _POINTER: struct.Struct("<i"),
    _COLOR: struct.Struct("<i"), _UINT64: struct.Struct("<Q"), _INT64: struct.Struct("<q"),
}


def parse_binary_vdf(data: bytes) -> dict:
    """Parse Valve's binary KeyValues format. Keys are lower-cased."""
    pos = 0

    def read_string() -> str:
        nonlocal pos
        end = data.index(0, pos)
        string = data[pos:end].decode("utf-8", errors="replace")
        pos = end + 1
        return string

    root: dict = {}
    stack = [root]
    while pos < len(data):
        kind = data[pos]
        pos += 1
        if kind == _END:
            if len(stack) == 1:
                break
            stack.pop()
            continue
        key = read_string().lower()
        if kind == _MAP:
            child: dict = {}
            stack[-1][key] = child
            stack.append(child)
        elif kind == _STRING:
            stack[-1][key] = read_string()
        elif kind in _NUMBERS:
            stack[-1][key] = _NUMBERS[kind].unpack_from(data, pos)[0]
            pos += _NUMBERS[kind].size
        else:
            raise ValueError(f"Unknown value type {kind} at byte {pos - 1}")
    return root


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _unlocks(stats_dir: Path) -> list[tuple[int, int, str, str]]:
    """(time, appid, stat id, bit) of every unlocked achievement, newest first."""
    files = []
    for path in stats_dir.glob("UserGameStats_*.bin"):
        match = _USER_STATS_NAME.fullmatch(path.name)
        if match:
            files.append((path.stat().st_mtime, match[1], int(match[2]), path))
    if not files:
        return []
    account = max(files)[1]  # with several accounts on this PC: the one that played last

    unlocks = []
    for _, owner, appid, path in files:
        if owner != account:
            continue
        try:
            cache = _dict(parse_binary_vdf(path.read_bytes()).get("cache"))
        except _BAD_FILE as e:
            log.warning("Could not read %s: %s", path, e)
            continue
        for stat_id, stat in cache.items():
            for bit, unlocked in _dict(_dict(stat).get("achievementtimes")).items():
                if isinstance(unlocked, int) and unlocked > 0:
                    unlocks.append((unlocked, appid, stat_id, bit))
    return sorted(unlocks, reverse=True)


@lru_cache(maxsize=64)
def _parse_schema(path: Path, mtime: float) -> dict:
    """A parsed schema file. They are large, so keep them until they change (mtime)."""
    return parse_binary_vdf(path.read_bytes())


def _schema(stats_dir: Path, appid: int) -> dict:
    path = stats_dir / f"UserGameStatsSchema_{appid}.bin"
    try:
        return _dict(_parse_schema(path, path.stat().st_mtime).get(str(appid)))
    except _BAD_FILE as e:
        log.warning("Could not read %s: %s", path, e)
        return {}


def _text(value) -> str:
    """A name or description: plain text, or one text per language."""
    if isinstance(value, dict):
        value = value.get("english") or next((v for k, v in value.items() if k != "token"), "")
    return value.strip() if isinstance(value, str) else ""


def recent_achievements(limit: int = 10) -> list[dict]:
    """The last achievements unlocked, newest first, without those of hidden games."""
    try:
        stats_dir = local_scanner.find_steam_path() / "appcache" / "stats"
    except local_scanner.SteamNotFoundError:
        return []
    with local_scanner.connect() as db:
        games = {r["appid"]: r for r in db.execute("SELECT appid, name, hidden FROM games")}

    recent = []
    for _, appid, stat_id, bit in _unlocks(stats_dir):
        if len(recent) == limit:
            break
        game = games.get(appid)
        if game and game["hidden"]:
            continue
        schema = _schema(stats_dir, appid)
        stat = _dict(_dict(schema.get("stats")).get(stat_id))
        display = _dict(_dict(_dict(stat.get("bits")).get(bit)).get("display"))
        name = _text(display.get("name"))
        if not name:
            continue
        icon = display.get("icon")
        recent.append({
            "appid": appid,
            "game": game["name"] if game else _text(schema.get("gamename")) or f"App {appid}",
            "name": name,
            "description": _text(display.get("desc")),
            "icon": icon if isinstance(icon, str) and ICON_NAME.fullmatch(icon) else None,
        })
    return recent


def icon_path(appid: int, icon: str) -> Path | None:
    """An achievement's icon: from Steam's cache, our own copy, or else downloaded."""
    match = ICON_NAME.fullmatch(icon)
    if not match:
        return None
    try:
        cached = local_scanner.find_steam_path() / "appcache" / "achievementscache" / str(appid) / match[1]
        if cached.is_file():
            return cached
    except local_scanner.SteamNotFoundError:
        pass

    own = local_scanner.IMAGE_DIR / f"{appid}_{icon}"
    if not own.is_file():
        try:
            data = steam_api.download(ICON_URL.format(appid=appid, icon=icon))
            local_scanner._write_image(appid, f"_{icon}", lambda tmp: tmp.write_bytes(data))
        except OSError as e:
            log.warning("Could not download achievement icon %s for %s: %s", icon, appid, e)
            return None
    return own
