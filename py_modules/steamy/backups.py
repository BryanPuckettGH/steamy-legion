"""Settings saved under a name, as files the person can see, copy and keep.

This file stands on its own, so that several plugins can carry a copy of it. It runs
as root inside folders that belong to the user, so it never follows links and only
ever opens files that it listed itself.
"""

import glob
import json
import os
import re
import stat
import time

DEVICE = "device"
MEDIA = ("/run/media/*", "/run/media/*/*")    # where SteamOS mounts SD cards and USB drives
MOST_BYTES = 1_000_000
MOST_SHOWN = 30


def clean_name(name):
    """Letters, digits, spaces, dashes: fine on every file system."""
    name = re.sub(r"[^\w \-]", "", str(name or ""), flags=re.ASCII)
    return re.sub(r"\s+", " ", name).strip(" -")[:40].strip()


class Backups:
    def __init__(self, app, model, home, media=MEDIA, is_mount=os.path.ismount):
        self.app, self.model, self.home = app, model, home
        self.media, self.is_mount = media, is_mount
        self.folder = f"{app} backups"

    # ------------------------------------------------------------ where
    def places(self):
        """[{"id", "name", "path"}]: the desktop first, then every SD card and USB drive."""
        desktop = os.path.join(self.home, "Desktop")
        out = [{"id": DEVICE, "name": "", "path": desktop if os.path.isdir(desktop) else self.home}]
        for pattern in self.media:
            for path in sorted(glob.glob(pattern)):
                if self.is_mount(path) and not os.path.islink(path) and os.access(path, os.W_OK):
                    out.append({"id": path, "name": os.path.basename(path), "path": path})
        return out

    def _dir(self, place):
        folder = next((os.path.join(p["path"], self.folder) for p in self.places() if p["id"] == place), None)
        return None if folder is None or os.path.islink(folder) else folder

    # ------------------------------------------------------------ files
    def _read(self, path):
        try:
            with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
                info = os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > MOST_BYTES:
                    return None
                data = json.loads(f.read(MOST_BYTES))
        except (OSError, ValueError, RecursionError):
            return None
        ok = isinstance(data, dict) and data.get("app") == self.app and isinstance(data.get("settings"), dict)
        return data if ok else None

    def list(self):
        """Newest first: [{"place", "name", "saved_at", "fits"}]."""
        out = []
        for p in self.places():
            folder = self._dir(p["id"])
            for path in glob.glob(os.path.join(glob.escape(folder), "*.json")) if folder else ():
                data = self._read(path)
                if data:
                    at = data.get("saved_at")
                    out.append({"place": p["id"], "name": os.path.basename(path)[:-5],
                                "saved_at": at if isinstance(at, (int, float)) else 0,
                                "fits": data.get("model") == self.model})
        return sorted(out, key=lambda b: -b["saved_at"])[:MOST_SHOWN]

    def _path(self, place, name):
        """Only for a file that is in the list."""
        if any(b["place"] == place and b["name"] == name for b in self.list()):
            return os.path.join(self._dir(place), f"{name}.json")
        return None

    def save(self, place, name, settings, version):
        """Returns the name it got, or None. Never writes over another backup."""
        folder, name = self._dir(place), clean_name(name) or "My settings"
        if folder is None:
            return None
        data = json.dumps({"app": self.app, "model": self.model, "version": version,
                           "saved_at": round(time.time()), "settings": settings}, indent=1)
        try:
            owner = os.stat(self.home)
            if not os.path.isdir(folder):
                os.mkdir(folder)
                self._give(folder, owner)
            final, n = name, 1
            while os.path.lexists(os.path.join(folder, f"{final}.json")):
                n += 1
                final = f"{name} {n}"
            path = os.path.join(folder, f"{final}.json")
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            try:
                with open(fd, "w") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())    # a card may be pulled out right after
            except OSError:
                os.remove(path)
                raise
            self._give(path, owner)
            return final
        except OSError:
            return None

    @staticmethod
    def _give(path, owner):
        try:
            os.chown(path, owner.st_uid, owner.st_gid, follow_symlinks=False)
        except OSError:
            pass      # SD cards and USB drives from Windows have no owners

    def load(self, place, name):
        """The settings in it, or None. The caller must check every value: anyone can
        edit the file."""
        path = self._path(place, name)
        data = self._read(path) if path else None
        return data["settings"] if data and data.get("model") == self.model else None

    def delete(self, place, name):
        path = self._path(place, name)
        try:
            os.remove(path)
            return True
        except (OSError, TypeError):
            return False
