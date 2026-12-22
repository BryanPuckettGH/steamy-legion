"""The fan test: finds out whether this app can steer the fan of a handheld, and in which way.

For handhelds nobody has tried this on. The owner starts it. One way after the other is
tried, those of closely related models too, and each has to pass the same: two different
speeds are asked for, both are measured, and after that everything is back as it was. A
write that succeeded proves nothing here, only a fan that turned.

A way is only tried where it recognizes the device by reading. What it changes, it can put
back and check. If that check ever fails, the whole test ends, and the owner is told to
turn the device off: the fan chip can keep what it was told over a restart. The ways
themselves are in deckfan.py, tablefan.py and portfan.py.
"""

import asyncio
import time
from collections import deque

from .deckfan import SLACK, DeckFan
from .portfan import PortFan
from .tablefan import TableFan

# By what the device calls itself, never by what somebody picked. In this order.
WAYS = {
    "Jupiter": ("deck",), "Galileo": ("deck",),
    "83N0": ("ports", "table"), "83N1": ("ports", "table"),
    "83N6": ("table", "ports"), "83L3": ("table", "ports"), "83Q2": ("table", "ports"), "83Q3": ("table", "ports"),
}
# Where the maker of another app has measured the same way on a real one.
SEEN = {("83N0", "ports"), ("83N6", "ports"), ("Jupiter", "deck")}

QUIET_S, QUIET_MOST_S = 10, 40      # so long the fan must hold its speed before anything is asked of it
QUIET_SPREAD = 0.1
SPEED_S = 20                        # the longest that one speed is waited for
STEADY_S, STEADY_RPM = 4, 150
UNDO_S, BACK_S = 20, 60
CLOSE = 0.15                        # so near to the asked speed counts as reached
TABLE_FIRST, TABLE_SECOND = 400, 300        # RPM faster than before. How fast exactly, nobody knows for a table
FIRST_TABLE = [70, 70, 70, 70, 71, 79, 87, 87, 100, 100]
SECOND_TABLE = [85, 85, 85, 85, 85, 85, 87, 90, 100, 100]
HOT_C, WARMER_C = 80, 12
COLD_C, WARM_C = 10, 65             # to begin with
STANDS_S, STANDS_FROM_S, STANDS = 4, 6, 0.6
SLOWER = 0.8                        # than before the test: it got worse
AWAKE_S = 60
BATTERY = 20
RISING_C, RISING_S = 3, 10
STOPS_IN_A_DAY = 2
SLOW_LOOK_S = 3                     # the most between two looks at the temperature
# These end the whole test. Any other reason only ends the way that is being tried.
ENDS = ("owner", "too_warm", "sensor", "sleep", "changed", "game", "broken", "undo_failed", "stays_fast")


class Stop(Exception):
    """str(): the reason in one word."""


class Way:
    """What the test asks of a fan. `fan` is the same object that steers later."""
    judge = "target"            # or "faster": no number to compare with

    def __init__(self, fan):
        self.fan = fan
        self.facts = {}

    def missing(self):
        return self.fan.missing()

    def speeds(self, rpm):
        """The two things to ask for, given how fast it turns now. None: not from here."""
        raise NotImplementedError

    def ask(self, speed):
        """Returns False when it could not even be asked."""
        raise NotImplementedError

    def keep(self, speed):
        """Every second while a speed is wanted. A reason when it has ended by itself."""

    def target(self, speed):
        """RPM the fan should reach, or None."""
        return speed

    def undo(self):
        self.fan.release()

    def undone(self):
        raise NotImplementedError


class DeckWay(Way):
    id = "deck"
    most = None
    stopped = 0

    def speeds(self, rpm):
        first = max(4000, min(5500, rpm + 1500))
        # Valve's program goes down late, so it stops SLACK above the second.
        return first, first - 1000 - SLACK

    def ask(self, speed):
        self.most = self.fan.wish - 500 if self.fan.wish else None
        self.fan.ask(speed)
        return self.fan.driving or self.fan.take()

    def keep(self, speed):
        self.fan.ask(speed)
        state = self.fan.service()
        self.stopped = self.stopped + 1 if state in ("inactive", "failed") else 0      # a restart goes through it too
        return None if self.stopped < 2 else "crashed" if state == "failed" else "switched_off"

    def target(self, speed):
        """What Valve's program made of it, which may be more. Until it has heard us: our number."""
        now = self.fan.valves()
        return now if now is not None and speed - 50 <= now <= (self.most or now) else speed

    def undone(self):
        """SteamOS may have stopped its service in the meantime. Then nothing of ours runs either."""
        state = self.fan.service()
        return not self.fan.driving and (state == "inactive" or state == "active" and not self.fan.ours())


class PortWay(Way):
    id = "ports"

    def missing(self):
        why, self.facts = self.fan.look()
        return why

    def speeds(self, rpm):
        first = max(3000, round(rpm + 800, -2))
        return (first, first - 500) if first <= 4500 else None

    def ask(self, speed):
        self.fan.ask(rpm=speed)
        return self.fan.driving or self.fan.start()

    def keep(self, speed):
        self.fan.ask(rpm=speed)
        state = self.fan.read()
        return state.get("reason") if state.get("state") in ("released", "refused", "stuck") else None

    def undone(self):
        return self.fan.release()


class TableWay(Way):
    id = "table"
    judge = "faster"

    def missing(self):
        why = self.fan.missing()
        self.facts = {k: hex(v) if isinstance(v, int) else v for k, v in (self.fan.where or {}).items()}
        return why

    def speeds(self, rpm):
        return FIRST_TABLE, SECOND_TABLE

    def ask(self, speed):
        return self.fan.put(speed)

    def keep(self, speed):
        w = self.fan.window()
        return None if w.on() and w.table() == speed else "taken_away"

    def target(self, speed):
        return None

    def undone(self):
        return not self.fan.driving


def make(way, sys_, marker, event, product, proof=None, mode=lambda: None):
    """The fan for a way that has passed (`proof`), or is about to be tried."""
    if way == "deck":
        return DeckFan(sys_, product, event)
    if way == "ports":
        return PortFan(sys_, marker, event)
    first = (proof or {}).get("speeds", [None])[0]
    return TableFan(sys_, marker, event, bool(proof and proof.get("custom")), mode, first and first / FIRST_TABLE[0])


def tester(way, fan):
    return {"deck": DeckWay, "ports": PortWay, "table": TableWay}[way](fan)


# ---------------------------------------------------------------- what is remembered
def identity(read):
    """What the proof is about. With another BIOS or fan chip version it has to be made again."""
    dmi = "/sys/class/dmi/id/"
    return {name: read(dmi + file) for name, file in
            (("product", "product_name"), ("bios", "bios_version"), ("chip", "ec_firmware_release"))}


def ways(read):
    product = identity(read)["product"]
    maker = "LENOVO" if (product or "").startswith("83") else "Valve"
    return WAYS.get(product, ()) if read("/sys/class/dmi/id/sys_vendor") == maker else ()


def clean_proof(raw):
    """From the settings file. None unless it is whole."""
    try:
        speeds = [int(v) for v in raw["speeds"]]
        if raw["way"] not in {w for all_ in WAYS.values() for w in all_} or len(speeds) != 2 or min(speeds) <= 0:
            return None
        return {"way": raw["way"], "speeds": speeds, "custom": raw.get("custom") is True, "at": str(raw["at"])[:20],
                "version": str(raw["version"])[:20], "stops": [float(t) for t in raw.get("stops", [])][-STOPS_IN_A_DAY:],
                **{k: raw[k] if isinstance(raw.get(k), str) else None for k in ("product", "bios", "chip")}}
    except (KeyError, TypeError, ValueError):
        return None


def valid(proof, read, now=None):
    """None when it counts, else why the test is needed (again): "never", "new_bios" or "stopped"."""
    if not proof or proof["way"] not in ways(read) or proof["product"] != identity(read)["product"]:
        return "never"
    if {k: proof[k] for k in ("product", "bios", "chip")} != identity(read):
        return "new_bios"
    day = (now or time.time()) - 24 * 3600
    return "stopped" if len([t for t in proof["stops"] if t > day]) >= STOPS_IN_A_DAY else None


# ---------------------------------------------------------------- the test
class FanTest:
    """`look()` gives what is known this second, see main.py: now, asleep, cpu, gpu, rpm, fault,
    mode, plugged, game. `custom` switches the handheld to Custom and back, or is None."""

    def __init__(self, testers, look, event=None, sleep=asyncio.sleep, custom=None):
        self.testers, self.look, self.sleep, self.custom = testers, look, sleep, custom
        self.event = event or (lambda code, **kw: None)
        self.running = False
        self.stop = None            # set from outside: a reason
        self.way = self.step = None
        self.done, self.of = 0, 1
        self.asked = None           # RPM, where there is a number
        self.tried = []             # one per way: {"way", "why", "speeds", ...}
        self.why = None             # what ended all of it early
        self.restart = False        # something could not be put back
        self.rows = []
        self.began = None

    @property
    def passed(self):
        return next((t for t in self.tried if t["why"] is None), None)

    async def run(self):
        """True when a way has passed."""
        self.running, self.began = True, self.look()["now"]
        rounds = [(t, False) for t in self.testers]
        self.of = len(rounds) * 5
        try:
            for n, (tester_, in_custom) in enumerate(rounds):
                self.done = n * 5
                why = await self._one(tester_, in_custom)
                if why in ENDS:
                    self.why = why
                    break
                if why is None:
                    break
                if why == "does_not_follow" and tester_.id == "table" and not in_custom and self._can_custom():
                    # Lenovo's own firmware uses the table in Custom only, so the chip may too.
                    rounds.insert(n + 1, (tester_, True))
                    self.of += 5
        finally:
            self.running = False
            self.way = self.step = self.asked = None
        self.event("fan_test", passed=bool(self.passed), why=self.why, restart=self.restart,
                   tried=[{k: v for k, v in t.items() if k != "facts"} for t in self.tried])
        return bool(self.passed)

    def _can_custom(self):
        return self.custom is not None and self.look()["mode"] not in ("custom", None)

    async def _one(self, way, in_custom):
        result = {"way": way.id, "why": None, "quiet": None, "speeds": [], "custom": in_custom}
        self.tried.append(result)
        self.way = way.id
        self._begin("look")
        switched = False
        try:
            why = await asyncio.to_thread(way.missing)
            result["facts"] = way.facts
            if why:
                raise Stop(why)
            if in_custom:
                switched = True
                if not await self.custom(True):
                    raise Stop("no_custom")
                await self.sleep(3)
            await self._steer(way, result)
        except Stop as e:
            result["why"] = str(e)
        except asyncio.CancelledError:
            way.undo()                      # no time to wait for more. Whatever is left ends by itself
            self.stop = result["why"] = self.why = "cancelled"
            raise
        except Exception as e:              # whatever happened, the fan goes back
            result.update(why="error", error=f"{type(e).__name__}: {e}")
        result["why"] = await self._undo(way, result) or result["why"]
        if switched:
            await self.custom(False)
        return result["why"]

    # ------------------------------------------------------------ one second
    def _begin(self, step):
        self.step = step
        self.done += step != "look"
        self._sensor_fails = 0
        self._last = None

    async def _second(self, target=None, since=None):
        """Waits one, writes a row, and ends the test when something is wrong."""
        await self.sleep(1)
        see = self.look()
        temps = [see["cpu"], see["gpu"]]
        self.rows.append((round(see["now"] - self.began), self.way, self.step, max((t for t in temps if t is not None), default=None),
                          target, see["rpm"]))
        if self.stop:
            raise Stop(self.stop)
        self._sensor_fails = self._sensor_fails + 1 if None in temps or see["rpm"] is None else 0
        late = self._last is not None and see["now"] - self._last > SLOW_LOOK_S
        self._last = see["now"]
        if self._sensor_fails >= 2 or late:
            raise Stop("sensor")
        hottest = max((t for t in temps if t is not None), default=0)
        if hottest >= HOT_C or hottest >= self.start["temp"] + WARMER_C:
            raise Stop("too_warm")
        if see["fault"]:
            raise Stop("broken")
        if abs(see["asleep"] - self.start["asleep"]) > 0.5:
            raise Stop("sleep")
        if see["game"]:
            raise Stop("game")
        if (see["mode"], see["plugged"]) != (self.start["mode"], self.start["plugged"]):
            raise Stop("changed")
        return see

    def _remember_start(self):
        see = self.look()
        temps = [t for t in (see["cpu"], see["gpu"]) if t is not None]
        if len(temps) < 2 or see["rpm"] is None:
            raise Stop("sensor")
        self.start = {**see, "temp": max(temps)}

    # ------------------------------------------------------------ one way
    async def _steer(self, way, result):
        self._remember_start()
        self._begin("quiet")
        quiet = result["quiet"] = await self._quiet()
        wanted = way.speeds(quiet)
        if wanted is None:
            raise Stop("too_fast")
        for step, speed in zip(("first", "second"), wanted):
            self._begin(step)
            self.asked = way.target(speed)
            if not await asyncio.to_thread(way.ask, speed):
                raise Stop("write_failed")
            result["speeds"].append(await self._reach(way, speed, quiet, result["speeds"]))

    async def _quiet(self):
        seen = deque(maxlen=QUIET_S)
        for _ in range(QUIET_MOST_S):
            seen.append((await self._second())["rpm"] or 0)
            if len(seen) == QUIET_S and max(seen) - min(seen) <= max(STEADY_RPM, QUIET_SPREAD * max(seen)):
                return round(sum(seen) / QUIET_S)
        raise Stop("restless")

    async def _reach(self, way, speed, quiet, before):
        """The speed that was measured once it is what was asked for. Two speeds one after the
        other cannot both be chance."""
        seen, standing = deque(maxlen=STEADY_S), 0
        for second in range(SPEED_S):
            why = await asyncio.to_thread(way.keep, speed)
            if why:
                raise Stop(why)
            target = self.asked = way.target(speed)
            rpm = (await self._second(target))["rpm"]
            if rpm is None:
                continue
            slow = rpm < quiet * SLOWER or second >= STANDS_FROM_S and rpm < (target or 0) * STANDS or rpm == 0 and second >= STANDS_FROM_S
            standing = standing + 1 if slow else 0
            if standing >= STANDS_S:
                raise Stop("does_not_follow")
            seen.append(rpm)
            steady = len(seen) == STEADY_S and max(seen) - min(seen) <= STEADY_RPM
            if way.judge == "target":
                good = all(abs(v - target) <= CLOSE * target for v in seen)
                if before:          # and clearly another speed than the first
                    good = good and before[0] - max(seen) >= (self.first - target) / 2
            else:
                good = min(seen) >= (before[0] + TABLE_SECOND if before else quiet + TABLE_FIRST)
            if steady and good:
                self.first = target
                return round(sum(seen) / len(seen))
        raise Stop("does_not_follow")

    async def _undo(self, way, result):
        """A reason when it could not be put back, which matters more than any other."""
        self._begin("undo")
        self.asked = None
        if not way.fan.driving:
            return None
        await asyncio.to_thread(way.undo)
        for _ in range(UNDO_S):
            await self.sleep(1)
            if await asyncio.to_thread(way.undone):
                break
        else:
            self.restart = True
            return "undo_failed"
        if not result["speeds"]:
            return None
        # And the fan itself: at least half of the way back to where it was.
        limit = max(result["quiet"] * 1.25, (result["quiet"] + result["speeds"][-1]) / 2)
        for _ in range(BACK_S):
            await self.sleep(1)
            see = self.look()
            self.rows.append((round(see["now"] - self.began), self.way, self.step, see["cpu"], None, see["rpm"]))
            if see["rpm"] is not None and see["rpm"] <= limit or self.stop:
                return None
        self.restart = True
        return "stays_fast"

    # ------------------------------------------------------------ for the panel and the report
    def view(self):
        return {"running": self.running, "way": len(self.tried), "ways": len(self.testers), "step": self.step,
                "done": self.done, "of": self.of, "asked": self.asked, "passed": bool(self.passed), "why": self.why,
                "restart": self.restart,
                "tried": [{k: t[k] for k in ("way", "why", "quiet", "speeds")} for t in self.tried]}

    def report(self):
        out = [f"passed: {bool(self.passed)}, ended early by: {self.why}, has to be turned off: {self.restart}"]
        for t in self.tried:
            out.append(f"{t['way']}{' in Custom' if t['custom'] else ''}: {t['why'] or 'passed'}, before {t['quiet']} RPM, "
                       f"measured {t['speeds']}{', ' + t['error'] if 'error' in t else ''}")
            out += [f"    {k}: {v}" for k, v in (t.get("facts") or {}).items()]
        out.append("second  way  step  °C  asked  RPM")
        return out + ["  ".join("-" if v is None else str(v) for v in row) for row in self.rows]


def before_test(see, temps, percent, plugged, awake, downloads, rivals):
    """Why the test cannot start at this moment, or None. `temps`: the last RISING_S seconds."""
    if see["game"]:
        return "game"
    if downloads:
        return "downloads"
    if rivals:
        return "other_app"
    if see["rpm"] is None:
        return "no_speed"
    if see["fault"]:
        return "broken"
    if None in (see["cpu"], see["gpu"]):
        return "no_sensor"
    if percent is not None and percent <= BATTERY and not plugged:
        return "battery"
    hottest = max(see["cpu"], see["gpu"])
    if hottest > WARM_C:
        return "too_warm"
    if hottest < COLD_C:
        return "too_cold"
    if awake < AWAKE_S:
        return "just_woke"
    known = [t for t in temps if t is not None]
    return "rising" if known and known[-1] - known[0] > RISING_C else None
