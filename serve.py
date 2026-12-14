"""Run Steamerizer with waitress, controlled from a system tray icon.

    pythonw serve.py     no console window (for everyday use / autostart)
    python serve.py      same, but also logs to the console

The server only listens on 127.0.0.1, so nothing else on the network can reach it.
Logs go to data/steamerizer.log.
"""

import logging
import os
import socket
import sys
import threading
import webbrowser
from logging.handlers import RotatingFileHandler

import pystray
from PIL import Image, ImageDraw
from waitress.server import create_server

import local_scanner

HOST = "127.0.0.1"
PORT = int(os.environ.get("STEAMERIZER_PORT", "5001"))  # 5000 is left to the Flask dev server
URL = f"http://{HOST}:{PORT}/"


def setup_logging() -> None:
    local_scanner.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handlers = [RotatingFileHandler(local_scanner.DATA_DIR / "steamerizer.log",
                                    maxBytes=1_000_000, backupCount=2, encoding="utf-8")]
    if sys.stderr:  # pythonw has no console
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def port_in_use() -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=1):
            return True
    except OSError:
        return False


def load_icon() -> Image.Image:
    """Steam's tray icon, or a plain Steam-blue circle if it can't be found."""
    path = local_scanner.steam_icon_path()
    if path:
        try:
            with Image.open(path) as icon:
                return icon.convert("RGBA")
        except OSError:
            logging.getLogger(__name__).warning("Could not load %s", path)
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((4, 4, 60, 60), fill=(102, 192, 244, 255))
    return image


def main() -> None:
    setup_logging()
    log = logging.getLogger("steamerizer")

    from app import app, start_scan, startup_scan  # after logging is set up

    # On Windows a second server can bind a port that is already in use, so check first.
    # If something answers, it is most likely Steamerizer already running: just open it.
    if port_in_use():
        log.info("Port %s is in use; opening the running instance", PORT)
        webbrowser.open(URL)
        return
    server = create_server(app, host=HOST, port=PORT, threads=4)

    threading.Thread(target=server.run, name="waitress", daemon=True).start()
    log.info("Serving on %s", URL)
    startup_scan()  # right away, not only when the page is first opened

    def open_page(icon, item):
        webbrowser.open(URL)

    def rescan(icon, item):
        start_scan()

    def quit_app(icon, item):
        log.info("Shutting down")
        icon.stop()
        server.close()

    icon = pystray.Icon(
        "steamerizer",
        load_icon(),
        f"Steamerizer – {URL}",
        menu=pystray.Menu(
            pystray.MenuItem("Open Steamerizer", open_page, default=True),
            pystray.MenuItem("Rescan", rescan),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", quit_app),
        ),
    )
    icon.run()


if __name__ == "__main__":
    main()
