#!/usr/bin/env bash
# Builds the zips that Decky installs, one for each name of the app, with the same content.
# Copies installed as Steamy Legion only accept a zip that still has that name: see rename.py.
set -euo pipefail
cd "$(dirname "$0")/.."
pnpm run build
rm -rf out && mkdir -p download
for NAME in "Steamy Power" "Steamy Legion"; do
  DIR="out/$NAME"
  mkdir -p "$DIR/dist" "$DIR/py_modules/steamy"
  cp main.py package.json LICENSE README.md "$DIR/"
  sed "s/\"name\": \"Steamy Power\"/\"name\": \"$NAME\"/" plugin.json > "$DIR/plugin.json"
  cp dist/index.js "$DIR/dist/"
  cp py_modules/steamy/*.py "$DIR/py_modules/steamy/"
  (cd out && python3 -m zipfile -c "${NAME// /}.zip" "$NAME")
  cp "out/${NAME// /}.zip" download/
  echo "download/${NAME// /}.zip"
done
