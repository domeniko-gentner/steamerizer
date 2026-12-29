"""Run Steamerizer with waitress.

A plain foreground server, meant to run as a systemd user service (see
steamerizer.service). It logs to stderr, which systemd puts in the journal.

The server only listens on 127.0.0.1, so nothing else on the network can reach it.
"""

import logging
import os
import signal
import sys

from waitress.server import create_server

from app import app, startup_scan  # also sets up logging

HOST = "127.0.0.1"
PORT = int(os.environ.get("STEAMERIZER_PORT", "1337"))  # 5000 is left to the Flask dev server

log = logging.getLogger("steamerizer")


def main() -> None:
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))
    server = create_server(app, host=HOST, port=PORT, threads=4)
    # Browsers and systemd resolve every *.localhost name to this machine.
    log.info("Serving on http://steamerizer.localhost:%s/", PORT)
    startup_scan()  # right away, not only when the page is first opened
    server.run()  # returns on SystemExit (SIGTERM) and KeyboardInterrupt
    log.info("Shutting down")


if __name__ == "__main__":
    main()
