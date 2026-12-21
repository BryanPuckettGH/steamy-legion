#!/usr/bin/env bash
# Installs or updates Steamy Legion on the Legion Go (Desktop Mode, Konsole).
#   bash install.sh                 downloads the latest release (repo must be public)
#   bash install.sh SteamyLegion.zip   uses a zip you already have
set -euo pipefail
URL="https://github.com/BryanPuckettGH/steamy-legion/releases/latest/download/SteamyLegion.zip"
PLUGINS="$HOME/homebrew/plugins"
[ "$EUID" -ne 0 ] || { echo "Run this without sudo. It asks for your password itself."; exit 1; }
[ -d "$PLUGINS" ] || { echo "Decky Loader is not installed: $PLUGINS is missing."; exit 1; }
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if [ $# -gt 0 ]; then cp "$1" "$TMP/p.zip"; else curl -fL "$URL" -o "$TMP/p.zip"; fi
python3 -m zipfile -e "$TMP/p.zip" "$TMP/x"
[ -f "$TMP/x/Steamy Legion/main.py" ] || { echo "That zip is not Steamy Legion."; exit 1; }
sudo -v
# Stop first, so a running copy hands the fan and power back before it is replaced.
sudo systemctl stop plugin_loader.service
trap 'sudo systemctl start plugin_loader.service; rm -rf "$TMP"' EXIT
sudo rm -rf "$PLUGINS/Steamy Legion"
sudo cp -r "$TMP/x/Steamy Legion" "$PLUGINS/"
sudo chown -R root:root "$PLUGINS/Steamy Legion"
echo "Installed. Go back to Game Mode, press the ... button and open Decky."
