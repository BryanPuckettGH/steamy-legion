#!/usr/bin/env bash
# Builds download/SteamyLegion.zip, the file Decky installs.
set -euo pipefail
cd "$(dirname "$0")/.."
pnpm run build
rm -rf out && mkdir -p "out/Steamy Legion/dist"
cp main.py plugin.json package.json LICENSE README.md "out/Steamy Legion/"
cp dist/index.js "out/Steamy Legion/dist/"
mkdir -p "out/Steamy Legion/py_modules/steamy"
cp py_modules/steamy/*.py "out/Steamy Legion/py_modules/steamy/"
(cd out && python3 -m zipfile -c SteamyLegion.zip "Steamy Legion")
mkdir -p download && cp out/SteamyLegion.zip download/
echo "download/SteamyLegion.zip"
