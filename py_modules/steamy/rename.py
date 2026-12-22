"""One app that got a new name, without anybody losing anything.

Decky knows an app by the "name" in its plugin.json and keeps its settings by the folder
it lies in. A copy installed under the old name only accepts updates that still have it,
so there is one zip for each name, with the same content:

- An installed copy gets the new version under its old name. It takes the settings to a
  place under the new name, and says the new name everywhere itself.
- When Decky stops, it writes the new name into its plugin.json, so Decky's own list has
  it from the next start on. While Decky runs that would do harm: Decky looks its apps up
  by the name on disk, and could neither remove nor update a copy that has changed it.
- If somebody installs the app under its new name next to the old one, only one of them
  works. The page then asks Decky to remove the old one (src/rename.ts).

Used unchanged by Steamy Power, Glowy Lights and Remappy Buttons, which only ever had one
name (`old` is None there). It stands on its own and does not import Decky.
"""

import asyncio
import json
import os
import shutil
import subprocess


# ---------------------------------------------------------------- settings and data
def _filled(folder):
    return os.path.isdir(folder) and bool(os.listdir(folder))


def _owner(path, like):
    info = os.lstat(like)
    os.chown(path, info.st_uid, info.st_gid, follow_symlinks=False)


def _copy(before, here):
    """All or nothing, also when the battery runs out in the middle."""
    half = here + ".half"
    shutil.rmtree(half, ignore_errors=True)
    try:
        shutil.copytree(before, half, symlinks=True)
        for where, folders, files in os.walk(half):
            for name in (*folders, *files, ""):
                path = os.path.join(where, name)
                _owner(path, os.path.normpath(os.path.join(before, os.path.relpath(path, half))))
                if name in files and not os.path.islink(path):
                    with open(path, "rb") as f:
                        os.fsync(f.fileno())
        os.rename(half, here)     # an empty folder may be there already
    finally:
        shutil.rmtree(half, ignore_errors=True)


def folder(given, new, old, move=False):
    """Where this app keeps its settings or data: always under the new name, whatever
    folder Decky has it in. `given` is Decky's own answer.

    What is under the old name comes along once, or what is in the folder that Decky gave,
    if somebody put the app in one with another name. Settings are copied, so that an older
    version would still find its own. Data can be large, so it is moved."""
    root = os.path.dirname(given)
    here = os.path.join(root, new)
    if _filled(here):
        return here
    before = next((f for f in (os.path.join(root, old or new), given) if _filled(f)), None)
    try:
        if before:
            if not move:
                _copy(before, here)
            else:
                if os.path.isdir(here):
                    os.rmdir(here)
                os.rename(before, here)
        elif not os.path.isdir(here):
            os.makedirs(here)
            _owner(here, root)
        return here
    except OSError:        # no space, for example. Then everything stays where it is
        return before or given


# ---------------------------------------------------------------- which copies are there
def installed(decky_home):
    """{name: whether it is on} for every plugin in Decky."""
    try:
        with open(os.path.join(decky_home, "settings", "loader.json"), encoding="utf-8") as f:
            off = set(json.load(f).get("disabled_plugins", []))
    except (OSError, ValueError, AttributeError, TypeError):
        off = set()
    out, root = {}, os.path.join(decky_home, "plugins")
    for name in os.listdir(root) if os.path.isdir(root) else ():
        try:
            with open(os.path.join(root, name, "plugin.json"), encoding="utf-8") as f:
                name = str(json.load(f)["name"])
            out[name] = name not in off
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def two(decky_home, me, new, old):
    """Is this app on under its other name as well?"""
    return old is not None and me in (new, old) and installed(decky_home).get(new if me == old else old, False)


def _remember(path):
    try:
        info = os.stat(path)
        with open(path, "rb") as f:
            return f.read(), info
    except OSError:
        return None


async def alone(decky_home, me, new, old, keep=(), every=1):
    """Returns once no other copy of this app is on, so that two never set the same thing.
    A copy under the old name gives way as long as there is one under the new name.

    `keep`: files that all our apps share. An app that is removed forgets the PIN, because
    that is the way out for somebody who forgot it. Here nobody meant that."""
    kept = {}
    while two(decky_home, me, new, old):
        for path in keep:
            kept[path] = _remember(path) or kept.get(path)
        await asyncio.sleep(every)
    for path, found in kept.items():
        if found and not os.path.exists(path):
            data, info = found
            with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, info.st_mode & 0o777), "wb") as f:
                f.write(data)
            os.chown(path, info.st_uid, info.st_gid)
    return bool(kept)


# ---------------------------------------------------------------- the new name in Decky's list
def decky_stops():
    """Is Decky itself being stopped, and not only this app?"""
    try:
        with open("/proc/self/cgroup") as f:
            unit = next((p for p in reversed(f.read().strip().split("/")) if p.endswith(".service")), None)
        if unit is None:
            return False
        r = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True, timeout=1,
                           env={"PATH": "/usr/bin:/bin"})
        return r.stdout.strip() == "deactivating"
    except (OSError, subprocess.TimeoutExpired):
        return False


def settle(plugin_dir, decky_home, new, old, stops=decky_stops):
    """For the end of _unload. True if the new name was written."""
    path = os.path.join(plugin_dir, "plugin.json")
    try:
        with open(path, encoding="utf-8") as f:
            data, info = json.load(f), os.fstat(f.fileno())
        if old is None or data["name"] != old or new in installed(decky_home) or not stops():
            return False
        data["name"] = new
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            os.fchmod(f.fileno(), info.st_mode & 0o777)
            os.fchown(f.fileno(), info.st_uid, info.st_gid)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".new", path)
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False
