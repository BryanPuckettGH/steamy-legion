"""The fan of a Legion Go 2, or of a Legion Go S whose own table does not work.

This side only leaves wishes and reads what became of them. fan_keeper.py, which systemd runs
apart from Decky, does the steering and gives the fan back when the wishes stop.
"""

import json
import os
import time

from . import fan_ports, system
from .fan import GUARD_C, MAX_ATTEMPTS, Fan, interp, left_on

FOLDER = "/run/steamy-legion/keeper"      # the first name of the app, see deckfan.py
FILES = ("fan_keeper.py", "fan_ports.py", "fan_sleep.py", "lenovo_map.py")
RUN = f"/usr/bin/python3 -I -B -u {FOLDER}/fan_keeper.py"
UNITS = "/run/systemd/system"
KEEPER, CHECK, TIMER = "steamy-legion-fan.service", "steamy-legion-fan-check.service", "steamy-legion-fan-check.timer"
TEXTS = {
    KEEPER: f"""[Unit]
Description=Steamy Power: steers the fan, and gives it back
StartLimitIntervalSec=0

[Service]
Type=notify
ExecStart={RUN} run
ExecStopPost={RUN} undo
WatchdogSec=12
WatchdogSignal=SIGKILL
TimeoutStartSec=20
TimeoutStopSec=60
Restart=no
OOMScoreAdjust=-900
""",
    CHECK: f"""[Unit]
Description=Steamy Power: gives the fan back if nobody steers it any more
StartLimitIntervalSec=0

[Service]
Type=oneshot
ExecStart={RUN} undo
""",
    TIMER: """[Unit]
Description=Steamy Power: looks whether somebody still steers the fan

[Timer]
OnActiveSec=15
OnUnitActiveSec=15
AccuracySec=1
""",
}
FRESH_S = 4             # the keeper writes down what it does twice a second
STARTS_S = 15
AFTER_SLEEP_S = 10
AGAIN_S = 5
FORGET_S = 600          # failures longer ago than this do not count


class PortFan(Fan):
    presets = {"balanced": [40, 50, 65, 80, 100, 100], "loud": [60, 70, 85, 100, 100, 100]}      # percent of fan_ports.MOST
    least = [35, 35, 50, 65, 80, 100]       # what fan_keeper.FLOOR lets through, in fives

    def __init__(self, sys_, marker_path, event=None):
        super().__init__(event)
        self.s = sys_
        self.marker = marker_path     # exists while the chip may hold a speed of ours, also after a restart
        self.state = {}
        self._started = self._not_before = None
        self._failed = []

    def look(self):
        """What the keeper finds when it only reads: (reason or None, facts). Takes some seconds."""
        try:
            self._put_in_place()
            r = system.run("/usr/bin/python3", "-I", "-B", f"{FOLDER}/fan_keeper.py", "look")
            facts = json.loads(r or "")
            return facts.pop("why"), facts
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as e:
            return "unreadable", {"error": f"{type(e).__name__}: {e}"}

    def missing(self):
        return self.look()[0]

    def available(self):
        """The keeper looks closely each time before it begins."""
        return self.s.exists("/dev/port")

    # ------------------------------------------------------------ files and services
    def _write(self, path, text):
        path = self.s.root + path
        fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(path + ".new", path)

    def _put_in_place(self):
        """Everything the keeper needs stands in /run, so an update of this app takes nothing away."""
        os.makedirs(self.s.root + FOLDER, mode=0o700, exist_ok=True)
        os.makedirs(self.s.root + UNITS, exist_ok=True)
        here = os.path.dirname(os.path.abspath(__file__))
        for name in FILES:
            with open(os.path.join(here, name), encoding="utf-8") as f:
                self._write(f"{FOLDER}/{name}", f.read())
        for name, text in TEXTS.items():
            self._write(f"{UNITS}/{name}", text)
        return system.systemctl("daemon-reload")

    def _mark(self):
        os.makedirs(os.path.dirname(self.marker), exist_ok=True)
        with open(self.marker, "w") as f:
            json.dump({"way": "ports"}, f)
            f.flush()
            os.fsync(f.fileno())

    def _drop_marker(self):
        try:
            os.remove(self.marker)
        except OSError:
            pass

    def ask(self, speeds=None, rpm=None):
        """Six speeds for STEP_TEMPS, or one fixed speed. Counts for a few seconds."""
        os.makedirs(self.s.root + FOLDER, mode=0o700, exist_ok=True)
        self._write(f"{FOLDER}/wish.json", json.dumps({"at": round(time.clock_gettime(time.CLOCK_BOOTTIME), 1),
                                                       **({"speeds": speeds} if speeds else {"rpm": rpm})}))

    def _gone(self, name):
        try:
            os.remove(f"{self.s.root}{FOLDER}/{name}")
        except OSError:
            pass

    def read(self):
        """What the keeper wrote down last, or {}."""
        try:
            return json.loads(self.s.read(f"{FOLDER}/state.json") or "{}")
        except ValueError:
            return {}

    def fresh(self, state):
        return state.get("state") == "steering" and time.clock_gettime(time.CLOCK_BOOTTIME) - state.get("at", 0) < FRESH_S

    def start(self):
        """Without waiting for it: whether it steers is in what it writes down."""
        self._mark()
        self.driving = True
        self._gone("state.json")            # so that what is read next is about this one
        return (self._put_in_place() and system.systemctl("reset-failed", KEEPER) is not None
                and system.systemctl("start", "--no-block", KEEPER) and system.systemctl("start", "--no-block", TIMER))

    def given_back(self):
        """Whether no speed of ours is in the chip any more, as far as the keeper could see."""
        return not self.s.exists(f"{FOLDER}/armed")

    def stuck(self):
        """The chip did not take our speed out again. Turning the device off does it."""
        return self.driving and not self.given_back() and self.read().get("state") == "stuck"

    def startup(self):
        """A speed can outlive a restart of the whole device, but /run does not. So the note on
        disk says that somebody has to look."""
        if left_on(self.marker, "ports") is None:
            return
        self.driving = True
        if not self.s.exists(FOLDER):
            self._put_in_place()
            self._write(f"{FOLDER}/armed", '{"look": true}')
        if not self.given_back():
            system.systemctl("start", "--no-block", TIMER)      # in case the first try does not work
        self.event("crash_cleanup", ok=self.release())

    def release(self):
        self.requested = self.target = None
        self._started = None
        if not self.driving:
            return True
        self._gone("wish.json")
        system.systemctl("stop", "--no-block", KEEPER)
        if self.given_back():
            system.systemctl("stop", "--no-block", TIMER)
        elif not self.fresh(self.read()):
            system.systemctl("start", "--no-block", CHECK)
        else:
            return False          # it is still at it, and the timer looks after it
        if not self.given_back():
            return False
        self.driving = False
        self._drop_marker()
        return True

    # ------------------------------------------------------------ outside events
    def reset(self, now=None):
        super().reset(now)
        self._failed.clear()
        self._not_before = None

    def woke(self, now):
        """It gave the fan back before the sleep. The chip gets a moment to wake up first."""
        self._not_before = now + AFTER_SLEEP_S

    # ------------------------------------------------------------ main step
    def tick(self, now, steps, temp, rpm):
        """`steps` are percentages at STEP_TEMPS, or None when fan control is off."""
        if steps is None or self.gave_up:
            done = self.release()
            self.status = ("stuck" if self.stuck() else "gave_up" if self.gave_up else "off" if done else "settling")
            return
        if self._not_before is not None:
            if now < self._not_before:
                self.status = "recovering" if self._failed else "settling"
                return
            self._not_before = None
        self.state = state = self.read()
        try:
            self.ask([round(v * fan_ports.MOST / 100) for v in steps])
        except OSError as e:
            return self.give_up("write_failed", error=str(e))
        self.requested = None if temp is None else max(self.least[0], interp(steps, temp))
        self.target = state.get("target") if self.fresh(state) else None
        if self.fresh(state):
            self._started = now
            there = (state.get("rpm") or 0) >= (self.target or 0) * 0.8
            self.status = "guard" if temp is None or temp >= GUARD_C else "unverified" if rpm is None else "ok" if there else "settling"
        elif self._started is None:
            self._started, self.status = now, "settling"
            if not self.start():
                self._over(now, "no_start")
        elif state.get("state") in ("released", "refused", "stuck"):
            self._over(now, state.get("reason"))
        elif now - self._started > STARTS_S:
            self._over(now, "no_start")

    def _over(self, now, reason):
        """The keeper ended by itself. Some reasons pass, others do not."""
        self._started = None
        if reason in ("sleep", "stopped", "no_wish"):
            self._not_before = now + AFTER_SLEEP_S
            return
        self._failed = [t for t in self._failed if now - t < FORGET_S] + [now]
        self.attempts = len(self._failed)
        self.event("keeper_ended", reason=reason, attempt=self.attempts, other=self.state.get("other"), error=self.state.get("error"))
        if reason == "stuck":
            self.give_up("stuck")
        elif reason == "other_app":
            self.give_up("contested", other=self.state.get("other"))
        elif self.attempts >= MAX_ATTEMPTS or reason in ("not_recognized", "in_use"):
            self.give_up({"does_not_follow": "mismatch", "taken_away": "contested"}.get(reason, "error"), why=reason)
        else:
            self.status, self._not_before = "recovering", now + AGAIN_S

