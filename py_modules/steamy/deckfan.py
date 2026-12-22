"""The fan of the Steam Deck: faster than Valve's program would have it, never slower.

Valve's program stays in charge. Its service starts our deck_program.py instead, which is
the same program with a lower limit, and that limit is a file with a time in it. So SteamOS
can go on stopping and starting its service, for example while games download, and nothing
has to clean up behind this app: without fresh wishes Valve's speeds count again, and after
a restart of the Deck all of it is gone.
"""

import json
import os
import time
from collections import deque

from . import deck_program, system
from .fan import MAX_ATTEMPTS, Fan

SERVICE = "jupiter-fan-control.service"
# These keep the first name of the app, so that every version finds what an older one left behind.
FOLDER = "/run/steamy-legion"
PROGRAM = f"{FOLDER}/deck_program.py"
DROP_IN = f"/run/systemd/system/{SERVICE}.d/steamy-legion.conf"
UNIT = f"""# Written by Steamy Power while it makes the fan faster. Gone after a restart.
[Service]
ExecStart=
ExecStart=/usr/bin/python3 -I -u {PROGRAM}
"""
MOST = deck_program.MOST
LEAST = {"Jupiter": 1500, "Galileo": 2000}     # RPM. Below this Valve's program turns the fan off
OLDEST_BIOS = {"F7A": 106, "F7G": 7, "F7F": 0}     # before these the fan is steered in another way
SLACK = 700             # Valve's program goes down later than up, and stays this much above a lower wish
TAKES_S = 15            # it looks every one to five seconds
FOLLOWS_S = 20
LOOK_S = 10
SETTLES_S = 3           # systemd starts a program that crashed again after one second
MANY, MANY_S = 3, 12    # restarts. After five in ten seconds systemd refuses the next


class DeckFan(Fan):
    whole_curve = False
    never_slower = True
    restarts = deque(maxlen=MANY)       # of all objects together, it is one service
    presets = {"balanced": [0, 30, 45, 60, 80, 100], "loud": [30, 45, 60, 80, 100, 100]}      # percent of MOST

    def __init__(self, sys_, board, event=None):
        super().__init__(event)
        self.s = sys_
        self.slowest = LEAST.get(board, max(LEAST.values()))
        self.wish = 0               # RPM
        self._looked_at = None
        self._runs = "active"
        self._since = self._low_since = self._slow_since = None

    # ------------------------------------------------------------ what is there
    def missing(self):
        d = self.s.hwmon("steamdeck_hwmon")
        if not d or not all(self.s.exists(f"{d}/{f}") for f in ("fan1_input", "fan1_target")):
            return "not_recognized"
        bios = self.s.read("/sys/class/dmi/id/bios_version") or ""
        if bios[:3] in OLDEST_BIOS and bios[3:7].isdigit() and int(bios[3:7]) < OLDEST_BIOS[bios[:3]]:
            return "old_bios"
        try:
            deck_program.split(self.s.read(deck_program.VALVE) or "")
        except (ValueError, SyntaxError, IndexError):
            return "not_recognized"
        return None if self.service() == "active" else "switched_off"

    def unit(self):
        return system.unit(SERVICE, "ActiveState", "MainPID")

    def service(self):
        """"active", "inactive" (somebody stopped it), "failed" (it crashed, and systemd does not try
        again) or something in between."""
        return self.unit().get("ActiveState")

    def ours(self):
        """Whether the service that runs now is our version of Valve's program."""
        pid = self.unit().get("MainPID", "0")
        return PROGRAM in (self.s.read(f"/proc/{pid}/cmdline") or "") if pid != "0" else False

    def valves(self):
        """The RPM that Valve's program asks the fan for at this moment."""
        d = self.s.hwmon("steamdeck_hwmon")
        return self.s.int(f"{d}/fan1_target") if d else None

    # ------------------------------------------------------------ taking / releasing
    def _file(self, path, text):
        """Whole or not at all, and only for root."""
        path = self.s.root + path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(path + ".new", path)

    def _gone(self, path):
        try:
            os.remove(self.s.root + path)
        except FileNotFoundError:
            pass

    def available(self):
        return self.missing() in (None, "switched_off")

    def startup(self):
        self.driving = self.s.exists(DROP_IN)
        self.release()

    def ask(self, rpm):
        """Counts for LEASE_S seconds."""
        self.wish = rpm
        self._file(deck_program.WISH, json.dumps({"rpm": rpm, "at": round(time.clock_gettime(time.CLOCK_BOOTTIME), 1)}))

    def take(self):
        """False when it could not be put in place. Valve's program keeps running then."""
        with open(deck_program.__file__, encoding="utf-8") as f:
            text = f.read()
        self._file(PROGRAM, text)
        self._file(DROP_IN, UNIT)
        self.driving = True
        if self._restart():
            return True
        self.release()
        return False

    def release(self):
        """True once Valve's program is told to start as it was."""
        self.requested, self.wish = None, 0
        if not self.driving:
            return True
        try:
            self._gone(deck_program.WISH)
            self._gone(DROP_IN)
        except OSError as e:
            self.event("release_failed", error=str(e))
            return False
        self.driving = False
        self._restart()
        return True

    def _restart(self):
        """Only if it should run: SteamOS stops it on purpose at times."""
        self._since = self._low_since = self._slow_since = self._looked_at = None
        self._runs = "active"       # until the next look. A restart takes a moment
        if not system.systemctl("daemon-reload"):
            return False
        # When it has just crashed, systemd is about to start it again. "reset-failed" would make
        # it forget that, and then nobody steers any more. So that comes only once it has settled.
        for _ in range(SETTLES_S * 10):
            state = self.service()
            if state not in ("activating", "deactivating"):
                break
            time.sleep(0.1)
        if state == "inactive":
            return True
        now = time.monotonic()
        if state == "failed" or len(self.restarts) == MANY and now - self.restarts[0] < MANY_S:
            system.systemctl("reset-failed", SERVICE)
        self.restarts.append(now)
        return system.systemctl("--no-block", "start" if state == "failed" else "try-restart", SERVICE)

    # ------------------------------------------------------------ outside events
    def reset(self, now=None):
        super().reset(now)
        self._since = self._low_since = self._slow_since = None

    # ------------------------------------------------------------ main step
    def tick(self, now, want, temp, rpm):
        """`want` is the percentage from the curve, or None when fan control is off."""
        if want is None or self.gave_up:
            self.release()
            self.status = "gave_up" if self.gave_up else "off"
            return
        speed = round(want * MOST / 100)
        try:
            self.ask(speed if speed >= self.slowest else 0)
            if not self.driving and not self.take():
                return self.give_up("write_failed")
        except OSError as e:
            return self.give_up("write_failed", error=str(e))
        self.requested = want
        self._looked_at = self._looked_at or now
        if now - self._looked_at >= LOOK_S:
            self._looked_at, self._runs = now, self.service()
            if self._runs == "failed":
                return self._again("crashed", self.valves(), rpm)
        if self._runs == "inactive":
            self.status, self._since = "switched_off", None
            return
        self._judge(now, rpm)

    def _judge(self, now, rpm):
        """First whether the wish arrives at the fan, then whether the fan turns that fast."""
        self._since = self._since or now
        target = self.valves()
        if target is None or rpm is None:
            self.status = "unverified"
            return
        self._low_since = None if target >= self.wish - 50 else self._low_since or now
        slow = self.wish > 0 and rpm < min(self.wish, target) * 0.8
        self._slow_since = self._slow_since or now if slow else None
        if self._low_since is not None and now - self._low_since > TAKES_S:
            self._again("target", target, rpm)
        elif self._slow_since is not None and now - self._slow_since > FOLLOWS_S:
            self._again("speed", target, rpm)
        elif self._low_since is None and self._slow_since is None:
            self.status = "ok"
        else:
            self.status = "recovering" if self.attempts else "settling"

    def _again(self, what, target, rpm):
        self.attempts += 1
        self.event("mismatch", what=what, asked=self.wish, target=target, rpm=rpm, attempt=self.attempts)
        if self.attempts >= MAX_ATTEMPTS:
            return self.give_up("mismatch", asked=self.wish, rpm=rpm)
        self.status = "recovering"
        self._restart()

    def view(self):
        return {**super().view(), "requested_rpm": self.wish or None}
