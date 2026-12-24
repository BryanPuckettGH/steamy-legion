#!/usr/bin/env bash
# Installs or updates Steamy Power on a handheld with SteamOS (Desktop Mode, Konsole).
#   bash install.sh                   downloads the latest zip
#   bash install.sh SteamyPower.zip   uses a zip you already have
set -euo pipefail
# The file of the latest release, because GitHub counts those downloads. The same zip is on main, in case that one is not there.
URL="https://github.com/BryanPuckettGH/steamy-power/releases/latest/download/SteamyPower.zip"
SPARE="https://github.com/BryanPuckettGH/steamy-power/raw/main/download/SteamyPower.zip"
PLUGINS="$HOME/homebrew/plugins"
[ "$EUID" -ne 0 ] || { echo "Run this without sudo. It asks for your password itself."; exit 1; }
[ -d "$PLUGINS" ] || { echo "Decky Loader is not installed: $PLUGINS is missing."; exit 1; }
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if [ $# -gt 0 ]; then cp "$1" "$TMP/p.zip"; else curl -fL "$URL" -o "$TMP/p.zip" || curl -fL "$SPARE" -o "$TMP/p.zip"; fi
python3 -m zipfile -e "$TMP/p.zip" "$TMP/x"
[ -f "$TMP/x/Steamy Power/main.py" ] || { echo "That zip is not Steamy Power."; exit 1; }
sudo -v
# Stop first, so a running copy hands the fan and power back before it is replaced.
sudo systemctl stop plugin_loader.service
trap 'sudo systemctl start plugin_loader.service; rm -rf "$TMP"' EXIT
# It was called Steamy Legion before. Its settings are not in here, and the app takes them over.
sudo rm -rf "$PLUGINS/Steamy Power" "$PLUGINS/Steamy Legion"
sudo cp -r "$TMP/x/Steamy Power" "$PLUGINS/"
sudo chown -R root:root "$PLUGINS/Steamy Power"
echo "Installed. Go back to Game Mode, press the ... button and open Decky."
