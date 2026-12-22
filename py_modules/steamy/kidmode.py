"""Kid Mode: a PIN in front of every setting.

This file stands on its own, so that several plugins can carry a copy of it. They
share one PIN through the file in Decky's settings folder, and being open or shut
through a file in /run, which is gone after a restart. The plugin that set the PIN
calls `forget` when it is uninstalled: that is the way out for a forgotten PIN.
"""

import hashlib
import hmac
import json
import os
import secrets
import time

NAME = "legion-kid-mode"
RUN = "/run"
PIN_DIGITS = 4
OPEN_S = 300                   # shuts by itself, counted from the last change
FREE_TRIES, WAIT_S, WAIT_MAX_S = 3, 30, 900


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def _hash(secret, salt):
    return hashlib.scrypt(secret.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()


def _read(path):
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, data):
    tmp = path + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


class KidMode:
    def __init__(self, settings_root, clock=boottime):
        self.path = os.path.join(settings_root, f"{NAME}.json")
        self.run = os.path.join(RUN, f"{NAME}.json")
        self.clock = clock

    # ------------------------------------------------------------ reading
    def _saved(self):
        d = _read(self.path)
        return d if all(isinstance(d.get(k), str) for k in ("salt", "pin")) else {}

    def on(self):
        return bool(self._saved())

    def _left(self, name, most):
        """Seconds until the moment kept under this name, at most `most`."""
        try:
            return max(0, min(most, round(_read(self.run).get(name, 0) - self.clock())))
        except TypeError:
            return 0

    def locked(self):
        return self.on() and not self._left("open_until", OPEN_S)

    def view(self):
        on = self.on()
        left = self._left("open_until", OPEN_S) if on else 0
        return {"on": on, "locked": on and not left, "open_s": left, "wait_s": self._left("wait_until", WAIT_MAX_S),
                "forgot": int(self._saved().get("wrong") or 0) >= FREE_TRIES}   # time to explain the way out

    # ------------------------------------------------------------ changing
    def _moment(self, **kw):
        _write(self.run, {**_read(self.run), **kw})

    def setup(self, pin):
        """Also changes the PIN."""
        if self.locked() or not (isinstance(pin, str) and pin.isascii() and pin.isdigit() and len(pin) == PIN_DIGITS):
            return False
        salt = secrets.token_hex(16)
        _write(self.path, {"salt": salt, "pin": _hash(pin, salt), "wrong": 0})
        self._moment(open_until=self.clock() + OPEN_S, wait_until=0)
        return True

    def unlock(self, secret):
        """"open", "wrong", or "wait" after too many wrong ones."""
        saved = self._saved()
        if not saved:
            return "open"
        if self._left("wait_until", WAIT_MAX_S):
            return "wait"
        if hmac.compare_digest(_hash(str(secret), saved["salt"]), saved["pin"]):
            if saved.get("wrong"):
                _write(self.path, {**saved, "wrong": 0})
            self._moment(open_until=self.clock() + OPEN_S)
            return "open"
        # Counted on disk, so a restart does not give new free tries.
        wrong = int(saved.get("wrong") or 0) + 1
        _write(self.path, {**saved, "wrong": wrong})
        if wrong >= FREE_TRIES:
            wait = min(WAIT_MAX_S, WAIT_S * 2 ** min(10, wrong - FREE_TRIES))
            self._moment(wait_until=self.clock() + wait)
        return "wrong"

    def touch(self):
        """A change was made: stay open a little longer."""
        if self.on() and not self.locked():
            self._moment(open_until=self.clock() + OPEN_S)

    def lock(self):
        self._moment(open_until=0)

    def off(self):
        return not self.locked() and self.forget()

    def forget(self):
        for f in (self.path, self.run):
            try:
                os.remove(f)
            except OSError:
                pass
        return True
