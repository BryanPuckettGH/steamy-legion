"""Extra battery savers for an almost empty battery: screen, Wi-Fi and Bluetooth.

Each is done once and can be undone. What was changed is on disk before it is
changed: Linux keeps a switched-off Wi-Fi off over a restart, so a battery that ran
empty must not leave the device without Wi-Fi.
"""

import json
import os
import threading

EXTRAS = ("dim", "wifi", "bluetooth")
RADIOS = {"wifi": "wlan", "bluetooth": "bluetooth"}
DIM_TO = 0.2     # of full brightness: dark, but still readable


class Saver:
    def __init__(self, sys_, path, log=None):
        self.s, self.path = sys_, path
        self.log = log or (lambda msg: None)
        self.lock = threading.Lock()
        self.stuck = set()            # could not be undone yet
        self.changed = self._load()   # {extra: {file: [before, ours]}}

    def _load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
            return {k: dict(v) for k, v in data.items() if k in EXTRAS}
        except (OSError, ValueError, TypeError, AttributeError):
            return {}

    def _save(self):
        """False when it could not be written down: then nothing may be changed."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".tmp", "w") as f:
                json.dump(self.changed, f)
            os.replace(self.path + ".tmp", self.path)
            return True
        except OSError as e:
            self.log(f"could not save what the battery saver changes: {e}")
            return False

    def _plan(self, extra):
        """{file: [value now, value to write]}, None to look again later."""
        s = self.s
        if extra == "dim":
            plan = {}
            for f in s.glob("/sys/class/backlight/*/brightness"):
                now, full = s.int(f), s.int(f.replace("/brightness", "/max_brightness"))
                if now and full and now > full * DIM_TO:
                    plan[f] = [now, max(1, round(full * DIM_TO))]
            return plan
        # A controller or headphones in use are worth more than the little this saves.
        if extra == "bluetooth" and s.glob("/sys/class/bluetooth/hci*:*"):
            return None
        return {f.replace("/type", "/soft"): [0, 1] for f in s.glob("/sys/class/rfkill/rfkill*/type")
                if s.read(f) == RADIOS[extra] and s.int(f.replace("/type", "/soft")) == 0}

    def sync(self, wanted):
        """Call often. Returns {extra: worked} for everything that changed just now.
        What the person changes back in the meantime is left alone."""
        with self.lock:
            did = {}
            for extra in [e for e in self.changed if e not in wanted]:
                ok = self._undo(extra)
                if ok or extra not in self.stuck:    # tried again every time, told once
                    did[extra] = ok
                (self.stuck.discard if ok else self.stuck.add)(extra)
            for extra in [e for e in wanted if e not in self.changed]:
                plan = self._plan(extra)
                if plan is None:
                    continue
                self.changed[extra] = plan
                if not self._save():
                    del self.changed[extra]
                elif plan:
                    did[extra] = all([self.s.write(f, ours) and self.s.int(f) == ours for f, (_, ours) in plan.items()])
            return did

    def _undo(self, extra):
        ok = True
        for f, (before, ours) in self.changed[extra].items():
            if self.s.int(f) == ours:      # otherwise someone already changed it
                ok = self.s.write(f, before) and ok
        if ok:
            del self.changed[extra]
            self._save()
        return ok

    def waiting(self, wanted):
        """Extras that are held back because something is connected."""
        return [e for e in wanted if e not in self.changed]
