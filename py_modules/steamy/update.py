"""Updates from GitHub, and installing the sister app the same way: whatever version
is on the main branch is the latest one.

Decky's installer deletes the old version before it checks the new one. So the zip
is downloaded and checked here first, and Decky only ever gets a file that is good.
"""

import functools
import hashlib
import io
import json
import os
import ssl
import urllib.request
import zipfile

APPS = {   # plugin name: (repository, zip)
    "Steamy Legion": ("steamy-legion", "SteamyLegion.zip"),
    "Glowy Legion": ("glowy-legion", "GlowyLegion.zip"),
}
OURS, SISTER = APPS
MAX_BYTES = 20_000_000
# Decky's own Python may not know where the system keeps its certificates.
CERTIFICATES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/ssl/cert.pem")
NEEDED = ("main.py", "plugin.json", "package.json", "dist/index.js")
MODULE = {"Steamy Legion": "py_modules/steamy/fan.py", "Glowy Legion": "py_modules/glowy/engine.py"}


class UpdateError(Exception):
    """Its text is a code the panel turns into a sentence."""


def parse(version):
    """(1, 3, 0), or None for anything that is not a plain release number."""
    parts = str(version).split(".")
    return tuple(int(p) for p in parts) if len(parts) == 3 and all(p.isdecimal() for p in parts) else None


def newer(version, than):
    a, b = parse(version), parse(than)
    return bool(a and b and a > b)


def get(path, app=OURS):
    url = f"https://raw.githubusercontent.com/BryanPuckettGH/{APPS[app][0]}/main/{path}"
    ca = next((c for c in CERTIFICATES if os.path.exists(c)), None)
    try:
        with urllib.request.urlopen(url, timeout=20, context=ssl.create_default_context(cafile=ca)) as r:
            data = r.read(MAX_BYTES + 1)
    except OSError as e:   # every urllib error is one
        raise UpdateError("not_found" if getattr(e, "code", None) == 404 else "offline") from e
    if len(data) > MAX_BYTES:
        raise UpdateError("bad_file")
    return data


def latest(fetch=get):
    try:
        version = json.loads(fetch("package.json"))["version"]
    except (ValueError, KeyError, TypeError) as e:
        raise UpdateError("bad_file") from e
    if not parse(version):
        raise UpdateError("bad_file")
    return version


def changes(current, version, fetch=get):
    """What changed after `current`, up to `version`, newest first. The installed copy cannot
    know this, so it comes from GitHub. An update never fails over it: [] if it is not there."""
    try:
        found = [
            {"version": v["version"], "changes": [str(c)[:400] for c in v["changes"]][:40]}
            for v in json.loads(fetch("changes.json"))
            if newer(v["version"], current) and not newer(v["version"], version)
        ]
    except (UpdateError, ValueError, KeyError, TypeError):
        return []
    return sorted(found, key=lambda v: parse(v["version"]), reverse=True)


def check_zip(data, version, app=OURS):
    """Raises unless this is a complete, undamaged copy of the app in that version."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            if any(not n.startswith(app + "/") or ".." in n.split("/") for n in names):
                raise UpdateError("bad_file")
            if any(f"{app}/{n}" not in names for n in (*NEEDED, MODULE[app])) or z.testzip():
                raise UpdateError("bad_file")
            name = json.loads(z.read(f"{app}/plugin.json"))["name"]
            found = json.loads(z.read(f"{app}/package.json"))["version"]
    except (zipfile.BadZipFile, ValueError, KeyError, TypeError) as e:
        raise UpdateError("bad_file") from e
    if name != app:
        raise UpdateError("bad_file")
    if found != version:   # GitHub can serve an old copy for a few minutes
        raise UpdateError("too_soon")


def download(folder, current, fetch=None, app=OURS):
    """Fetches the newest version. Returns what Decky's installer needs. `current` is
    None for an app that is not installed yet."""
    fetch = fetch or functools.partial(get, app=app)
    version = latest(fetch)
    if current is not None and not newer(version, current):
        raise UpdateError("up_to_date")
    data = fetch(f"download/{APPS[app][1]}")
    check_zip(data, version, app)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "update.zip" if app == OURS else "sister.zip")
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return {"name": app, "path": path, "version": version, "hash": hashlib.sha256(data).hexdigest()}
