"""Fans that follow a list of speeds by themselves: ROG Ally and MSI Claw.

The kernel driver takes one speed per temperature and the device does the rest, so
the fan stays safe when this app stops. The price: nobody can tell from the outside
which speed is asked for at this moment, only which one should be. So a fan counts
as proven only after it was measured both slow and fast at the right times.

The same rules as in fan.py: 100 % at GUARD_C or without a temperature, never slower
when it gets hotter, at HOT_C never slower than the maker would turn it, and hand the
fan back when something is wrong.
"""

import json
import math
import os
from collections import deque

from .fan import GUARD_C, GUARD_CLEAR_C, MAX_ATTEMPTS, STEP_TEMPS, SUSPEND_PAUSE_S, interp

SLOWEST = 5             # percent. Nobody has tried whether these fans may stop completely
HOT_C = 80              # from here on the maker's own speed is the least
LIKELY, USUAL = range(50, 91), 65      # percent. ASUS and MSI turn at 67 to 74 % at HOT_C
SETTLE_S = 15           # the asked speed must hold this long before the measured one counts
CONTESTED_PER_MIN = 6   # each time costs twenty writes, so give up sooner than in fan.py
WRITE_TRIES = 3
FAR_APART = 40          # percent between two requests that cannot sound the same
APART = 25
STANDING_S = 20
OTHER_S = 5             # between two looks at whether another tool drives the fans
ROAR_RPM, ROAR_BELOW_C = 5500, 65       # no handheld needs that much while it is this cool
ROAR_FROM_S, ROAR_TO_S = 5, 120         # after waking. The first seconds belong to SteamOS, which has a cure too
ROAR_S = 3
CALM_S, CALM_TRIES = 10, 2              # so long it must be calm until the maker gets the fan back
CALM_WAIT_S, CALM_MOST_S = 20, 60       # still loud after the first, or not over after the second: that try failed
ROUNDED = 3             # the Claw's driver keeps whole percents, rounded down when written and when read


class CurveFan:
    whole_curve = True      # tick() wants all speeds, not just the one for this moment

    def __init__(self, sys_, hwmon, points, marker_path, event=None):
        self.s, self.name, self.points = sys_, hwmon, points
        self.marker = marker_path     # exists only while the fan is ours
        self.event = event or (lambda code, **kw: None)
        self.driving = False
        self.requested = None         # what the device should be doing at this temperature
        self.status = "off"
        self.gave_up = None           # None, "mismatch", "contested", "write_failed", "error"
        self.attempts = self.reasserts = 0
        self.foreign_table = False
        self.least = 0                # percent at HOT_C, see _makers_least
        self.proven = False
        self._again = True            # tell the device once more, also if it seems to know
        self._write_fails = 0
        self._lost = deque()
        self._guard_hold = False
        self._paused_until = None
        self._other_at = -1e9         # when we last looked for another tool's speeds
        self.calms = False            # may a roar after sleep be ended? See _calm
        self.calming = None           # since when that is going on
        self.calmed = None            # what became of it: (worked, rpm before, rpm now)
        self._woke_at = self._roars_since = self._calm_since = None
        self._calm_tries = self._roar_rpm = 0
        self._forget()

    def _forget(self):
        self._slow = self._fast = None    # (asked, rpm), the most different two seen
        self._since = None                # when the present request began, and what it was
        self._standing = None
        self.proven = False

    # ------------------------------------------------------------ the files
    def _dir(self):
        return self.s.hwmon(self.name)

    def _fans(self):
        d = self._dir()
        return [f"{d}/pwm{n}" for n in (1, 2, 3) if d and self.s.exists(f"{d}/pwm{n}_auto_point1_pwm")
                and self.s.exists(f"{d}/pwm{n}_enable")]

    def available(self):
        return bool(self._fans())

    def _makers_least(self):
        """Percent at HOT_C with the maker's own speeds, which are in the files until ours are
        written. On an ASUS those of another tool may still be there, so not every number counts."""
        least = 0
        for fan in self._fans():
            curve = [(self.s.int(f"{fan}_auto_point{i}_temp"), self.s.int(f"{fan}_auto_point{i}_pwm"))
                     for i in range(1, self.points + 1)]
            if any(None in point for point in curve) or curve != sorted(curve):
                continue      # not something to rely on
            speed = curve[-1][1]
            for (t0, v0), (t1, v1) in zip(curve, curve[1:]):
                if t0 <= HOT_C < t1:
                    speed = v0 + (v1 - v0) * (HOT_C - t0) / (t1 - t0)
            least = max(least, round(speed * 100 / 255))
        return least if least in LIKELY else USUAL

    def _wanted(self, steps):
        """[(temperature, 0-255)] for every point the device has."""
        temps = STEP_TEMPS + [95, 100]
        speeds = list(steps) + [100, 100]
        return [(t, math.ceil(max(SLOWEST, v) * 255 / 100)) for t, v in list(zip(temps, speeds))[:self.points]]

    def _on(self):
        return [self.s.read(f"{fan}_enable") == "1" for fan in self._fans()]

    def _has(self, fan, wanted):
        for i, (temp, speed) in enumerate(wanted, 1):
            has = self.s.int(f"{fan}_auto_point{i}_pwm")
            if self.s.int(f"{fan}_auto_point{i}_temp") != temp or has is None or abs(has - speed) > ROUNDED:
                return False
        return True

    def _write(self, wanted):
        """True once every fan holds these speeds and is told to follow them."""
        fans = self._fans()
        for fan in fans:
            if not self._has(fan, wanted):
                for i, (temp, speed) in enumerate(wanted, 1):
                    self.s.write(f"{fan}_auto_point{i}_temp", temp)
                    self.s.write(f"{fan}_auto_point{i}_pwm", speed)
        for fan in fans:
            self.s.write(f"{fan}_enable", 1)
        return bool(fans) and all(self._on()) and all(self._has(fan, wanted) for fan in fans)

    # ------------------------------------------------------------ taking / releasing
    def startup(self):
        """Hand back what an earlier, crashed session left on."""
        if not any(self._on()):
            self._drop_marker()
        elif os.path.exists(self.marker):
            self.driving = True
            self.event("crash_cleanup", ok=self.release())
        else:
            self._watch_other()
        self.least = self._makers_least()

    def _watch_other(self):
        """Speeds that are on and not ours are another tool's: say so, do not touch them."""
        on = not self.driving and any(self._on())
        if on and not self.foreign_table:
            self.event("foreign_table")
        self.foreign_table = on

    def _drop_marker(self):
        try:
            os.remove(self.marker)
        except OSError:
            pass

    def _take(self):
        """Keeps the points from before our first write, on disk in case this app is killed."""
        os.makedirs(os.path.dirname(self.marker), exist_ok=True)
        with open(self.marker, "w") as f:
            json.dump({"fan": self.name, "points": {
                f"{os.path.basename(fan)}_auto_point{i}_{what}": self.s.int(f"{fan}_auto_point{i}_{what}")
                for fan in self._fans() for i in range(1, self.points + 1) for what in ("temp", "pwm")}}, f)
            f.flush()
            os.fsync(f.fileno())
        self.driving, self.foreign_table = True, False

    def _old_points(self):
        try:
            with open(self.marker) as f:
                return json.load(f).get("points", {})
        except (OSError, ValueError, AttributeError):
            return {}

    def release(self):
        """Hand the fan back to the device. Safe to call at any time."""
        if not self.driving:
            return True
        self.requested = None
        for _ in range(3):
            self._switch_off()
            if not any(self._on()):
                # They do nothing while the device decides, but somebody may switch them on later.
                for name, value in self._old_points().items():
                    if value is not None:
                        self._put_back(f"{self._dir()}/{name}", value)
                self.driving = False
                self._drop_marker()
                return True
        self.event("release_failed")
        return False

    def end_other(self):
        """Somebody picked "Automatic" here, so another tool's speeds have to go. On an Ally the
        next change of the mode ends them. On a Claw nothing else does."""
        if self.driving or not any(self._on()):
            return
        self._switch_off()
        self.foreign_table = any(self._on())
        self.event("other_speeds_ended", ok=not self.foreign_table)

    def _switch_off(self):
        for fan in self._fans():
            if self.s.read(f"{fan}_enable") == "1":     # on the Ally, one of them switches both off
                self.s.write(f"{fan}_enable", 2)

    def _put_back(self, path, value):
        """Until it reads as before: a little more is needed where the driver rounds down."""
        for more in range(ROUNDED + 1):
            if self.s.int(path) == value:
                return
            self.s.write(path, value + more)

    # ------------------------------------------------------------ outside events
    def reset(self, now=None):
        """Fresh start: the user pressed something, or the device woke up."""
        self.gave_up = None
        self.attempts = self._write_fails = 0
        self._again = True
        self._paused_until = None
        self._lost.clear()
        self._forget()

    def mode_written(self):
        """This app changed the power mode, which switches the speeds off. Nobody fights."""
        self._again = True

    def woke(self, now):
        self._woke_at, self._calm_tries, self._roars_since = now, 0, None

    def suspend(self, now):
        """The speeds stay in the device: an Xbox Ally X wakes up with a roar without them."""
        self._paused_until = now + SUSPEND_PAUSE_S

    def give_up(self, reason, **kw):
        self.gave_up, self.status = reason, "gave_up"
        self.event("gave_up", reason=reason, **kw)
        self.release()

    # ------------------------------------------------------------ main step
    def tick(self, now, steps, temp, rpm):
        """`steps` are the speeds at STEP_TEMPS, or None when fan control is off."""
        if steps is None:
            if self._calm(now, temp, rpm):
                return
            self.release()
            self.status = "off"
            if now - self._other_at >= OTHER_S:
                self._other_at = now
                self._watch_other()
            return
        if self.calming is not None:
            self.calming, self._again = None, True      # own speeds end the roar as well
        if self._paused_until is not None:
            if now < self._paused_until:
                self.status = "paused"
                return
            self.reset(now)

        guard = self._guard(now, temp)
        if self.gave_up and not guard:
            self.release()
            self.status = "gave_up"
            return
        steps = [100 if guard else max(v, self.least) if t >= HOT_C else v for t, v in zip(STEP_TEMPS, steps)]
        if not self._hold(now, self._wanted(steps), guard):
            return
        self.requested = 100 if guard else max(SLOWEST, interp(steps, temp))
        self._judge(now, rpm, guard)

    # ------------------------------------------------------------ a roar after sleep
    def _calm(self, now, temp, rpm):
        """The fan of a ROG Xbox Ally X can wake up at full speed and stay there, although it
        is cool. It listens again as soon as it is told speeds. So it is told the maker's own
        ones, and the maker gets it back when it is calm. Found and measured by the maker of
        Ally Fix (MIT). True while this is going on."""
        roars, cool = rpm is not None and rpm > ROAR_RPM, temp is not None and temp < ROAR_BELOW_C
        if self.calming is None:
            awake = None if self._woke_at is None else now - self._woke_at
            if not (self.calms and roars and cool and awake is not None and ROAR_FROM_S <= awake <= ROAR_TO_S
                    and self._calm_tries < CALM_TRIES and not self.foreign_table):
                self._roars_since = None
                return False
            self._roars_since = self._roars_since or now
            if now - self._roars_since < ROAR_S or any(self._on()):     # on: just taken by another tool
                return False
            self._calm_tries += 1
            self._roar_rpm = rpm
            self.calming, self._roars_since, self._calm_since = now, None, None
            self._take()
            ok = self._send_makers()
            self.event("fan_roars", rpm=rpm, temp=temp, attempt=self._calm_tries, ok=ok)
            return ok or self._calm_over(False, rpm)
        if not self.calms or not cool:
            return self._calm_over(None, rpm)           # switched off here, or it has a reason to be loud
        if (self._again or not all(self._on())) and not self._send_makers():     # a new mode ends them
            return self._calm_over(False, rpm)
        self._calm_since = None if roars or rpm is None else self._calm_since or now
        if self._calm_since is not None and now - self._calm_since >= CALM_S:
            return self._calm_over(True, rpm)
        if now - self.calming >= (CALM_WAIT_S if roars else CALM_MOST_S):
            return self._calm_over(False, rpm)
        return True

    def _calm_over(self, worked, rpm):
        """False, so that the fan goes back to the maker now."""
        self.calming = None
        self.event("fan_roar_over", worked=worked, rpm=rpm)
        if worked or worked is False and self._calm_tries >= CALM_TRIES:
            self.calmed = (worked, self._roar_rpm, rpm)
        return False

    def _send_makers(self):
        """The maker's own speeds for the mode that is on now, sent as if they were picked here."""
        self._again, fans = False, self._fans()
        for fan in fans:
            self.s.write(f"{fan}_enable", 3)            # brings them into the files
        for fan in fans:
            curve = [[self.s.int(f"{fan}_auto_point{i}_{what}") for what in ("temp", "pwm")]
                     for i in range(1, self.points + 1)]
            if any(None in point for point in curve) or curve != sorted(curve):
                return False
            for i, (temp, speed) in enumerate(curve, 1):
                self.s.write(f"{fan}_auto_point{i}_temp", temp)
                self.s.write(f"{fan}_auto_point{i}_pwm", speed)
        for fan in fans:
            self.s.write(f"{fan}_enable", 1)
        return bool(fans) and all(self._on())

    def _guard(self, now, temp):
        if temp is None or temp >= GUARD_C:
            if not self._guard_hold:
                self.event("guard", temp=temp)
            self._guard_hold = True
        elif temp <= GUARD_CLEAR_C:
            self._guard_hold = False
        return self._guard_hold

    def _hold(self, now, wanted, guard):
        """Keeps the speeds in the device. Changing the power mode switches them off."""
        on = self._on()
        if self.driving and not self._again and on and all(on) and all(self._has(f, wanted) for f in self._fans()):
            return True
        if not self.driving:
            self._take()
        elif not all(on) and not self._again:
            self.reasserts += 1
            self._lost.append(now)
            while now - self._lost[0] > 60:
                self._lost.popleft()
            if self.reasserts <= 5 or self.reasserts % 50 == 0:
                self.event("control_lost", count=self.reasserts)
            if len(self._lost) >= CONTESTED_PER_MIN and not guard:
                self.give_up("contested")
                return False
        self._since = None
        if self._write(wanted):
            self._again, self._write_fails = False, 0
            return True
        self._write_fails += 1
        self.status = "settling" if self._write_fails < WRITE_TRIES else "write_failed"
        if self._write_fails >= WRITE_TRIES and not guard:
            self.give_up("write_failed")
        return False

    def _judge(self, now, rpm, guard):
        if guard:
            self.status = "guard"
            self._since = None
            return
        if rpm is None:
            self.status = "unverified"
            return
        self.status = "ok" if self.proven else "recovering" if self.attempts else "set"
        if self._since is None or abs(self._since[1] - self.requested) > 5:
            self._since = (now, self.requested)
        steady = now - self._since[0] >= SETTLE_S
        if rpm == 0 and self.requested >= FAR_APART:
            self._standing = self._standing or now
            if now - self._standing >= STANDING_S:
                self._recover(rpm)
            return
        self._standing = None
        if not steady:
            return
        seen = (self.requested, rpm)
        self._slow = seen if self._slow is None or seen[0] <= self._slow[0] else self._slow
        self._fast = seen if self._fast is None or seen[0] >= self._fast[0] else self._fast
        apart, slow, fast = self._fast[0] - self._slow[0], self._slow[1], self._fast[1]
        if apart >= APART and fast > slow * 1.2 + 100:
            self.proven, self.attempts, self.status = True, 0, "ok"
        elif apart >= FAR_APART and fast < slow * 1.05:
            self._recover(rpm)

    def _recover(self, rpm):
        """The fan does not follow. Some stay at an old speed after sleep, until told again."""
        asked = self.requested
        self._forget()
        self._again = True
        if self.attempts >= MAX_ATTEMPTS:
            self.give_up("mismatch", asked=asked, rpm=rpm)
            return
        self.attempts += 1
        self.status = "recovering"
        self.event("mismatch", asked=asked, rpm=rpm, attempt=self.attempts)

    def view(self):
        return {
            "status": self.status, "driving": self.driving, "requested": self.requested, "requested_rpm": None,
            "step": None, "gave_up": self.gave_up, "attempts": self.attempts, "max_attempts": MAX_ATTEMPTS,
            "reasserts": self.reasserts, "foreign_table": self.foreign_table, "least_hot": self.least,
        }
