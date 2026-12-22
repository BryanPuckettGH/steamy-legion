"""Fan control that only believes the measured RPM.

Writing the table and reading it back proves nothing: on some units the write
sticks and the fan keeps roaring. So every request is compared with the real
fan speed, a mismatch gets a few recovery attempts, and after that the fan goes
back to the firmware with an honest explanation.

Rules that are never relaxed:
  * at GUARD_C or above, or with no temperature, the request is 100 %
  * hot steps never go below the firmware's own minimums
  * the table is written before the switch, so a half-written table never runs
"""

import json
import os
from collections import deque

RPM_PER_LEVEL = 75
GUARD_C = 90
GUARD_CLEAR_C = 85
HOT_FLOOR = (None, None, None, None, None, 79, 87, 87, 100, 100)

SETTLE_S = 20          # time the fan gets to reach a new speed
RECHECK_S = 15         # same, after a recovery attempt
CONFIRM_S = 3          # a mismatch must last this long to count
RELEASE_S = 3          # how long the firmware holds the fan between attempts
MAX_ATTEMPTS = 3
FORGIVE_S = 300        # this much good behaviour resets the attempt counter
SUSPEND_PAUSE_S = 10
CONTESTED_PER_MIN = 20  # losing control this often means something is fighting us
WARM_C = 65            # above this (recently) a hot step is normal, not a fault
WARM_MEMORY_S = 180

# --- curve ------------------------------------------------------------------
STEP_TEMPS = [40, 50, 60, 70, 80, 90]
PRESETS = {
    "quiet": [0, 0, 30, 50, 80, 100],       # off up to 50 °C
    "balanced": [20, 30, 50, 80, 100, 100],
    "loud": [20, 35, 60, 100, 100, 100],
}
CUSTOM = "custom"


def interp(steps, temp):
    pts = list(zip(STEP_TEMPS, steps))
    if temp <= pts[0][0]:
        return pts[0][1]
    for (t0, d0), (t1, d1) in zip(pts, pts[1:]):
        if temp <= t1:
            return round(d0 + (d1 - d0) * (temp - t0) / (t1 - t0))
    return pts[-1][1]


def sanitize_steps(steps):
    """0-100 in fives, never decreasing, last step locked at 100."""
    out = []
    for v in list(steps)[:len(STEP_TEMPS)]:
        v = max(0, min(100, int(round(float(v) / 5) * 5)))
        out.append(max(v, out[-1]) if out else v)
    out += [100] * (len(STEP_TEMPS) - len(out))
    out[-1] = 100
    return out


def table_for(level):
    return [level if f is None else max(level, f) for f in HOT_FLOOR]


def upper_bound(level):
    """Fastest RPM that still counts as following a request."""
    return max(2500, level * RPM_PER_LEVEL + 900)


def lower_bound(level):
    # Small requests may legitimately stop the fan.
    return 0 if level < 40 else level * RPM_PER_LEVEL * 0.7


def nearest_step(rpm, table, tolerance):
    best = min(range(len(table)), key=lambda i: abs(table[i] * RPM_PER_LEVEL - rpm))
    return best if abs(table[best] * RPM_PER_LEVEL - rpm) <= tolerance else None


class FanController:
    """For the fan chip of the original Legion Go, which holds one speed until told otherwise."""
    whole_curve = False

    def __init__(self, ec, marker_path, event=None):
        self.ec = ec
        self.marker = marker_path   # exists only while the fan is ours
        self.event = event or (lambda code, **kw: None)
        self.driving = False
        self.requested = None
        self.status = "off"
        self.step = None             # step the RPM points at, 1-10
        self.gave_up = None          # None, "mismatch", "contested", "write_failed", "error"
        self.attempts = 0
        self.reasserts = 0
        self.foreign_table = False
        self._release_failed = False
        self._original = None
        self._window = deque()
        self._rpms = deque()
        self._temps = deque()
        self._lost = deque()
        self._settle_until = 0
        self._retake_at = None
        self._bad_since = None
        self._good_since = None
        self._write_fails = 0
        self._guard_hold = False
        self._paused_until = None

    # ------------------------------------------------------------ taking / releasing
    def startup(self):
        """Release a fan table that an earlier, crashed session left on."""
        if self.ec.switch() != 1:
            self._drop_marker()
            return
        if not os.path.exists(self.marker):
            self.foreign_table = True   # another tool's: say so, do not touch it
            self.event("foreign_table")
            return
        try:
            with open(self.marker) as f:
                self._original = json.load(f).get("table")
        except (OSError, ValueError, AttributeError):
            self._original = None
        self.driving = True
        ok = self.release()
        self.event("crash_cleanup", ok=ok)

    def _drop_marker(self):
        try:
            os.remove(self.marker)
        except OSError:
            pass

    def _take(self):
        """Remember what was there, on disk too, before the first write."""
        if self._original is None and self.ec.switch() == 0:
            table = self.ec.table()
            if None not in table and any(table):
                self._original = table
        os.makedirs(os.path.dirname(self.marker), exist_ok=True)
        with open(self.marker, "w") as f:
            json.dump({"table": self._original}, f)
            f.flush()
            os.fsync(f.fileno())
        self.driving = True
        self.foreign_table = False

    def release(self):
        """Hand the fan back to the firmware. Safe to call at any time."""
        if not self.driving:
            return True
        self.requested = None
        self._window.clear()
        for _ in range(3):
            if self.ec.set_switch(False) and self.ec.switch() == 0:
                if self._original:
                    self.ec.set_table(self._original)
                self.driving = self._release_failed = False
                self._drop_marker()
                return True
        if not self._release_failed:
            self._release_failed = True
            self.event("release_failed")
        return False

    def end_other(self):
        """Somebody picked "Automatic" here, so another tool's table has to go."""
        if self.foreign_table and not self.driving:
            self.ec.set_switch(False)
            self.foreign_table = self.ec.switch() == 1
            self.event("other_speeds_ended", ok=not self.foreign_table)

    def write_table(self, table, now):
        """True once the controller holds `table` and is told to follow it."""
        on, current = self.ec.switch(), self.ec.table()
        if self.driving and on == 1 and current == table:
            return True
        if not self.driving:
            self._take()
        elif on != 1:
            self.reasserts += 1
            self._lost.append(now)
            self._settle_until = max(self._settle_until, now + SETTLE_S)
            if self.reasserts <= 5 or self.reasserts % 50 == 0:
                self.event("control_lost", count=self.reasserts)
        self.ec.set_table(table)
        self.ec.set_switch(True)
        return self.ec.switch() == 1 and self.ec.table() == table

    # ------------------------------------------------------------ outside events
    def reset(self, now=None):
        """Fresh start: user pressed something, or the device woke up."""
        self.gave_up = None
        self.attempts = 0
        self._bad_since = self._good_since = self._retake_at = None
        self._paused_until = None
        self._write_fails = 0
        self._lost.clear()
        self._window.clear()
        self._rpms.clear()
        self._settle_until = (now or 0) + SETTLE_S

    def suspend(self, now):
        self._paused_until = now + SUSPEND_PAUSE_S
        self.release()

    def give_up(self, reason, **kw):
        self.gave_up = reason
        self._bad_since = self._retake_at = None
        self.event("gave_up", reason=reason, **kw)
        self.release()

    # ------------------------------------------------------------ main step
    def tick(self, now, want, temp, rpm):
        """`want` is the level from the curve, or None when fan control is off."""
        self._rpms.append((now, rpm))
        while now - self._rpms[0][0] > 6:
            self._rpms.popleft()
        self._temps.append((now, temp))
        while now - self._temps[0][0] > WARM_MEMORY_S:
            self._temps.popleft()

        if want is None:
            self.release()
            self.status, self.step = "off", None
            if self.foreign_table and self.ec.switch() == 0:
                self.foreign_table = False
            return
        if self._paused_until is not None:
            if now < self._paused_until:
                self.status = "paused"
                return
            self.reset(now)

        if temp is None or temp >= GUARD_C:
            if not self._guard_hold:
                self.event("guard", temp=temp)
                self._settle_until = max(self._settle_until, now + SETTLE_S)
            self._guard_hold = True
        elif temp <= GUARD_CLEAR_C:
            self._guard_hold = False
        guard = temp is None or temp >= GUARD_C or (self._guard_hold and self.gave_up)
        if guard:
            want = 100
            self._retake_at = None

        if self.gave_up and not guard:
            self.release()
            self.status = "gave_up"
            return
        if self._retake_at is not None:
            if now < self._retake_at:
                self.status = "recovering"
                return
            self._retake_at = None
            self._settle_until = now + RECHECK_S

        if not self.driving and self.attempts == 0 and not self.gave_up:
            self._settle_until = now + SETTLE_S
            self._window.clear()
        if not self.write_table(table_for(want), now):
            self._write_fails += 1
            self.status = "settling" if self._write_fails < 3 else "write_failed"
            if self._write_fails == 3 and not guard:
                self.give_up("write_failed")
                self.status = "gave_up"
            return
        self._write_fails = 0
        self.requested = want
        self._window.append((now, want))
        while now - self._window[0][0] > SETTLE_S:
            self._window.popleft()

        while self._lost and now - self._lost[0] > 60:
            self._lost.popleft()
        if len(self._lost) >= CONTESTED_PER_MIN and not guard:
            self.give_up("contested")
            self.status = "gave_up"
            return
        self._judge(now, temp, rpm, guard)

    def _judge(self, now, temp, rpm, guard):
        if guard:
            slow = rpm is not None and rpm < lower_bound(100) and now >= self._settle_until
            self.status = "guard_slow" if slow else "guard"
            self.step = None
            return
        if rpm is None:
            self.status = "unverified"
            return
        if now < self._settle_until:
            self.status = "recovering" if self.attempts else "settling"
            return
        levels = [lv for _, lv in self._window]
        too_fast = rpm > upper_bound(max(levels))
        too_slow = rpm < lower_bound(min(levels))
        old = self._rpms[0][1]
        moving = old is not None and ((too_fast and rpm < old - 150) or (too_slow and rpm > old + 150))
        if not (too_fast or too_slow) or moving:
            self._bad_since = None
            self.step = None
            if moving:
                self.status = "settling"
                return
            self.status = "ok"
            self._good_since = self._good_since or now
            if self.attempts and now - self._good_since >= FORGIVE_S:
                self.attempts = 0
            return

        self._good_since = None
        table = table_for(self.requested)
        hot = nearest_step(rpm, table, 450) if too_fast else None
        self.step = hot + 1 if hot is not None and hot >= 5 else None
        warm = any(t is not None and t >= WARM_C for _, t in self._temps)
        if self.step and warm:
            self._bad_since = None
            self.status = "firmware_minimum"   # normal: the board is still warm
            return
        self._bad_since = self._bad_since or now
        if now - self._bad_since < CONFIRM_S:
            self.status = "recovering" if self.attempts else "settling"
            return
        self._recover(now, rpm)

    def _recover(self, now, rpm):
        self._bad_since = None
        if self.attempts >= MAX_ATTEMPTS:
            self.give_up("mismatch", asked=self.requested, rpm=rpm, step=self.step)
            self.status = "gave_up"
            return
        self.attempts += 1
        self.event("mismatch", asked=self.requested, rpm=rpm, step=self.step, attempt=self.attempts)
        self.status = "recovering"
        if self.attempts == 1:
            self.ec.set_table(table_for(self.requested))
            self.ec.set_switch(True)
            self._settle_until = now + RECHECK_S
        else:
            self.release()
            self._retake_at = now + RELEASE_S

    def view(self):
        return {
            "status": self.status, "driving": self.driving, "requested": self.requested,
            "requested_rpm": None if self.requested is None else self.requested * RPM_PER_LEVEL,
            "step": self.step, "gave_up": self.gave_up, "attempts": self.attempts,
            "max_attempts": MAX_ATTEMPTS, "reasserts": self.reasserts,
            "foreign_table": self.foreign_table,
        }


def left_on(marker, way):
    """What an earlier session wrote down before it took the fan in this way, or None."""
    try:
        with open(marker) as f:
            left = json.load(f)
        return left if left.get("way") == way else None
    except (OSError, ValueError, AttributeError):
        return None


class Fan:
    """The base of the fans that somebody unlocks with the fan test (fantest.py). Everything
    main.py asks of any fan has an answer here."""
    whole_curve = True      # tick() wants all speeds, not just the one for this moment
    presets = PRESETS
    least = [0] * len(STEP_TEMPS)       # percent, for speeds that somebody draws
    never_slower = False    # the maker's own speed counts whenever it is faster
    calms, calmed = False, None

    def __init__(self, event=None):
        self.event = event or (lambda code, **kw: None)
        self.driving = False
        self.requested = None       # percent
        self.target = None          # RPM, where it is known
        self.status = "off"
        self.gave_up = None         # None, "mismatch", "contested", "write_failed", "error", "stuck"
        self.attempts = self.reasserts = 0
        self.foreign_table = False

    def missing(self):
        """Why this way does not fit here, or None. Reads only."""
        raise NotImplementedError

    def available(self):
        """The same for this moment, and quick: it can come back."""
        return self.missing() is None

    def startup(self):
        """Ends what an earlier session left on."""

    def release(self):
        """Hand the fan back. True once it is certain. Safe to call at any time."""
        raise NotImplementedError

    def reset(self, now=None):
        """Fresh start: somebody pressed something, or the device woke up."""
        self.gave_up = None
        self.attempts = 0

    def mode_written(self):
        """This app changed the power mode."""

    def woke(self, now):
        """The device was asleep."""

    def suspend(self, now):
        """It goes to sleep. Steam rarely says so."""

    def end_other(self):
        """Somebody picked "Automatic" here."""

    def give_up(self, reason, **kw):
        self.gave_up, self.status = reason, "gave_up"
        self.event("gave_up", reason=reason, **kw)
        self.release()

    def view(self):
        return {
            "status": self.status, "driving": self.driving, "requested": self.requested, "requested_rpm": self.target,
            "step": None, "gave_up": self.gave_up, "attempts": self.attempts, "max_attempts": MAX_ATTEMPTS,
            "reasserts": self.reasserts, "foreign_table": self.foreign_table, "least": self.least, "never_slower": self.never_slower,
        }
