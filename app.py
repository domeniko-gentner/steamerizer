import logging
import threading

from flask import Flask, abort, redirect, render_template, request, send_file, send_from_directory, url_for

import achievements
import local_scanner
from local_format import local_datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)

app = Flask(__name__)
app.add_template_filter(local_datetime, "local_datetime")


def _run_scan() -> None:
    try:
        local_scanner.scan()
    except Exception:
        log.exception("Scan failed")


def start_scan() -> None:
    """Run a scan in the background unless one is already running."""
    if not local_scanner.is_scanning():
        threading.Thread(target=_run_scan, daemon=True).start()


_startup_scan_lock = threading.Lock()
_startup_scan_started = False


def startup_scan() -> None:
    """Scan once per process. Called by serve.py at launch and before the first request,
    so it also happens under `flask run`, which never runs this module's __main__ block."""
    global _startup_scan_started
    with _startup_scan_lock:
        if _startup_scan_started:
            return
        _startup_scan_started = True
    start_scan()


@app.before_request
def _scan_on_first_request() -> None:
    startup_scan()


@app.route("/")
def index():
    show_hidden = request.args.get("hidden") == "1"
    try:
        local_scanner.refresh_last_played()  # cheap; keeps the sort order current between scans
    except Exception:
        log.exception("Could not refresh last played times")
    try:
        recent = achievements.recent_achievements()
    except Exception:
        log.exception("Could not read recent achievements")
        recent = []
    return render_template(
        "index.html",
        games=local_scanner.installed_games(hidden=show_hidden),
        achievements=recent,
        show_hidden=show_hidden,
        hidden_count=local_scanner.hidden_count(),
        last_scan=local_scanner.get_meta("last_scan"),
        error=local_scanner.get_meta("last_error"),
        scanning=local_scanner.is_scanning(),
    )


@app.post("/scan")
def rescan():
    start_scan()
    return redirect(url_for("index"))


def _set_hidden(appid: int, hidden: bool):
    local_scanner.set_hidden(appid, hidden)
    if request.headers.get("X-Requested-With") == "fetch":
        return "", 204  # the page updates itself
    return redirect(url_for("index", hidden=None if hidden else 1))


@app.post("/games/<int:appid>/hide")
def hide_game(appid):
    return _set_hidden(appid, True)


@app.post("/games/<int:appid>/unhide")
def unhide_game(appid):
    return _set_hidden(appid, False)


@app.route("/favicon.ico")
def favicon():
    icon = local_scanner.steam_icon_path()
    if icon is None:
        abort(404)
    return send_file(icon, mimetype="image/x-icon", max_age=86400)


@app.route("/achievement-icons/<int:appid>/<icon>")
def achievement_icon(appid, icon):
    path = achievements.icon_path(appid, icon)
    if path is None:
        abort(404)
    # Steam's cached files have no extension, so take the type from the requested name.
    mimetype = "image/png" if icon.endswith(".png") else "image/jpeg"
    return send_file(path, mimetype=mimetype, max_age=86400)


@app.route("/images/<path:filename>")
def image(filename):
    return send_from_directory(local_scanner.IMAGE_DIR, filename, max_age=3600)


if __name__ == "__main__":
    app.run(debug=True)  # scans on the first request
