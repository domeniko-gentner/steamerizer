#!/bin/sh
# Install or update Steamerizer in /opt/steamerizer and run it as a systemd user service.
# Needs no root, as long as /opt/steamerizer exists and belongs to you.
set -eu

target=/opt/steamerizer
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
cd "$(dirname "$0")"

if [ "$(id -u)" -eq 0 ]; then
    echo "Run this as your normal user, not as root." >&2
    exit 1
fi
if [ ! -d "$target" ] || [ ! -w "$target" ]; then
    echo "$target must exist and be writable by $(id -un)." >&2
    exit 1
fi

mkdir -p "$target/templates" "$units"
install -m 644 achievements.py app.py local_format.py local_scanner.py serve.py steam_api.py \
    pyproject.toml uv.lock README.md LICENSE "$target/"
install -m 644 templates/index.html "$target/templates/"
uv sync --project "$target" --frozen --no-dev --compile-bytecode

install -m 644 steamerizer.service "$units/"
systemctl --user daemon-reload
systemctl --user enable steamerizer.service
systemctl --user restart steamerizer.service
echo "Steamerizer is running at http://steamerizer.localhost:1337/"
