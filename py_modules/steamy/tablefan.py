"""The fan of a Legion Go S or Legion Go 2, through the speed table of Lenovo's own firmware.

Lenovo's firmware has ten speeds, for 10, 20 ... 100 °C, and a switch that says "use these".
The fan chip then goes on steering by its own temperature, so a fan that was left alone with
such a table still gets faster when it is hot. Where the table is differs per model, and is
read from Lenovo's own description of the device (lenovo_map.py), never guessed.

No table from here is slower than the one Lenovo starts from, so this makes the device
cooler, not quieter.
"""

import json
import mmap
import os
import time
from collections import deque

from . import lenovo_map
from .fan import GUARD_C, GUARD_CLEAR_C, MAX_ATTEMPTS, Fan, interp, left_on

DSDT = "/sys/firmware/acpi/tables/DSDT"
FLOOR = (44, 48, 55, 60, 71, 79, 87, 87, 100, 100)      # what Lenovo itself starts from
TEMPS = tuple(range(10, 101, 10))
MOST = 115              # the fan's top. Any higher number means that this is not the table
PLACEHOLDER = 50        # an empty table reads 1 2 3 ... 7. In use, it would nearly stop the fan
CONTESTED_PER_MIN = 6
SETTLE_S, SLOW_S = 15, 20
SLOWER = 0.6            # than the slowest speed in the table: it does not follow


class Window:
    """The bytes Lenovo names for the fan, in the chip's memory. No others can be reached."""

    def __init__(self, where, path="/dev/mem"):
        self.path, self.page = path, where["window"]
        self.commit, self.bit = where["commit"]
        self.points = range(where["points"], where["points"] + len(FLOOR))
        self.may_read = {*self.points, self.commit, where["full"], where["mode"], where["version"], where["version"] + 1}

    def _access(self, use, write=False):
        fd = os.open(self.path, (os.O_RDWR if write else os.O_RDONLY) | os.O_SYNC | os.O_CLOEXEC)
        try:
            prot = mmap.PROT_READ | (mmap.PROT_WRITE if write else 0)
            with mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, prot, offset=self.page) as window:
                return use(window)
        finally:
            os.close(fd)

    def read(self, address):
        if address not in self.may_read:
            raise ValueError("not one of the fan's addresses")
        return self._access(lambda w: w[address - self.page])

    def table(self):
        return [self.read(a) for a in self.points]

    def on(self):
        return bool(self.read(self.commit) >> self.bit & 1)

    def put(self, table):
        """The hottest first, with the pause that Lenovo's firmware makes. True when it reads back."""
        if len(table) != len(self.points) or not all(0 <= v <= MOST for v in table):
            raise ValueError("not a table")
        for address, value in reversed(list(zip(self.points, table))):
            self._access(lambda w: w.__setitem__(address - self.page, value), write=True)
            time.sleep(0.002)
        return self.table() == list(table)

    def switch(self, on):
        """Only this one bit. The others in the byte belong to the touchpad and the dock."""
        def change(w):
            i = self.commit - self.page
            w[i] = w[i] & ~(1 << self.bit) | bool(on) << self.bit
        self._access(change, write=True)
        return self.on() == bool(on)


class TableFan(Fan):
    presets = {"balanced": [70, 80, 90, 95, 100, 100], "loud": [90, 100, 100, 100, 100, 100]}
    least = [60, 75, 80, 90, 90, 100]       # FLOOR at STEP_TEMPS, in fives

    def __init__(self, sys_, marker_path, event=None, only_custom=False, mode=lambda: None, rpm_per_level=None,
                 memory="/dev/mem"):
        super().__init__(event)
        self.s = sys_
        self.marker = marker_path       # exists only while the table is ours
        self.only_custom, self.mode, self.scale = only_custom, mode, rpm_per_level
        self.memory = memory
        self.where = None
        self.old = None                 # {"table", "on"} from before
        self._window = self._wanted = None
        self._again = True              # write it once more without calling that a fight
        self._lost = deque()
        self._guard_hold = self._stuck = False
        self._since = self._slow_since = None

    # ------------------------------------------------------------ what is there
    def window(self):
        """None unless Lenovo's own description names everything we need."""
        if self._window is None:
            where = lenovo_map.find(self.s.root + DSDT)
            if where and where["kind"] == "table-s":
                self.where, self._window = where, Window(where, self.memory)
        return self._window

    def missing(self):
        w = self.window()
        if w is None:
            return "not_recognized"
        try:
            chip = f"{w.read(self.where['version'])}.{w.read(self.where['version'] + 1)}"
            says = self.s.read("/sys/class/dmi/id/ec_firmware_release")
            if says and says != chip or max(w.table()) > MOST:
                return "not_recognized"
            return "full_speed" if w.read(self.where["full"]) else None
        except (OSError, ValueError):
            return "unreadable"

    def available(self):
        return self.missing() in (None, "full_speed")

    # ------------------------------------------------------------ taking / releasing
    def _drop_marker(self):
        try:
            os.remove(self.marker)
        except OSError:
            pass

    def startup(self):
        left = left_on(self.marker, "table")
        if left is None:
            return
        try:
            old = {"table": [int(v) for v in left["table"]], "on": bool(left["on"])}
        except (ValueError, KeyError, TypeError):
            return self._drop_marker()
        if self.window() is None or left.get("points") != self.where["points"] or self.missing() == "not_recognized":
            return self._drop_marker()      # another BIOS, and that starts with a table of its own
        self.old, self.driving = old, True
        self.event("crash_cleanup", ok=self.release())

    def take(self):
        """Remembers what was there, on disk too, before the first write."""
        w = self.window()
        table = w.table()
        self.old = {"table": table, "on": w.on() and table[-1] >= PLACEHOLDER}
        os.makedirs(os.path.dirname(self.marker), exist_ok=True)
        with open(self.marker, "w") as f:
            json.dump({"way": "table", "points": self.where["points"], **self.old}, f)
            f.flush()
            os.fsync(f.fileno())
        self.driving = True

    def put(self, table):
        """True once the chip holds this table and is told to use it."""
        if not self.driving:
            self.take()
        w = self.window()
        return w.put(table) and w.switch(True)

    def undone(self):
        w = self.window()
        return w.table() == self.old["table"] and w.on() == self.old["on"]

    def release(self):
        self.requested = None
        self._since = self._slow_since = None
        if not self.driving:
            return True
        w = self.window()
        for _ in range(3):
            try:
                if not self.old["on"]:
                    w.switch(False)             # first, so that nothing half-written is ever in use
                w.put(self.old["table"])
                if self.undone() and self.undone():
                    self.driving = self._stuck = False
                    self._drop_marker()
                    return True
            except (OSError, ValueError):
                pass
        if not self._stuck:
            self._stuck = True
            self.event("release_failed")
        return False

    # ------------------------------------------------------------ outside events
    def reset(self, now=None):
        super().reset(now)
        self._again = True
        self._lost.clear()
        self._since = self._slow_since = None

    def mode_written(self):
        self._again = True

    def woke(self, now):
        self._again = True

    # ------------------------------------------------------------ main step
    @staticmethod
    def table_for(steps):
        """All ten speeds from the six that somebody picked."""
        return [max(low, 100 if t >= GUARD_C else interp(steps, t)) for t, low in zip(TEMPS, FLOOR)]

    def tick(self, now, steps, temp, rpm):
        if steps is None or self.only_custom and self.mode() != "custom":
            self.status = "stuck" if not self.release() else "off" if steps is None else "needs_custom"
            return
        if temp is None or temp >= GUARD_C:
            if not self._guard_hold:
                self.event("guard", temp=temp)
            self._guard_hold = True
        elif temp <= GUARD_CLEAR_C:
            self._guard_hold = False
        guard = self._guard_hold
        if self.gave_up and not guard:
            self.status = "gave_up" if self.release() else "stuck"
            return
        try:
            if not self._hold(now, [100] * len(TEMPS) if guard else self.table_for(steps), guard):
                return
        except (OSError, ValueError) as e:
            return self.give_up("write_failed", error=f"{type(e).__name__}: {e}")
        self.requested = 100 if guard else max(self.least[0], interp(steps, temp))
        self._judge(now, rpm, guard)

    def _hold(self, now, table, guard):
        """The table stays in the chip. Choosing another mode, sleep or another tool can change it."""
        w = self.window()
        if self.driving and w.on() and w.table() == table:
            self._again = False
            return True
        if self.driving and not self._again and self._wanted == table:
            self.reasserts += 1
            self._lost.append(now)
            while now - self._lost[0] > 60:
                self._lost.popleft()
            if self.reasserts <= 5 or self.reasserts % 50 == 0:
                self.event("control_lost", count=self.reasserts)
            if len(self._lost) >= CONTESTED_PER_MIN and not guard:
                self.give_up("contested")
                return False
        self._wanted, self._again = table, False
        self._since = self._slow_since = None
        if self.put(table):
            return True
        if not guard:
            self.give_up("write_failed")
        return False

    def _judge(self, now, rpm, guard):
        """The chip has sensors of its own, so nobody can tell from the outside which of the ten
        speeds is in use. But it can never be a slower one than the slowest."""
        self._since = self._since or now
        if guard:
            self.status = "guard"
            return
        if rpm is None:
            self.status = "unverified"
            return
        slow = rpm < (self.scale or 0) * self._wanted[0] * SLOWER or rpm == 0
        self._slow_since = self._slow_since or now if slow else None
        if slow and now - self._since > SETTLE_S and now - self._slow_since > SLOW_S:
            self.attempts += 1
            self.event("mismatch", asked=self.requested, rpm=rpm, attempt=self.attempts)
            if self.attempts >= MAX_ATTEMPTS:
                return self.give_up("mismatch", asked=self.requested, rpm=rpm)
            self.release()
            self._again = True
        self.status = ("recovering" if self.attempts else "settling") if slow else "ok"
