"""Steers the fan of a Legion Go 2 or Legion Go S, as a program of its own.

The chip in there keeps the last speed it was told, whatever happens, until somebody says
"Lenovo again". So this must not depend on the app or on Decky, which can be stopped,
updated or killed. systemd runs it, watches it, and starts "undo" when it is gone, however
that happened. The app only leaves a wish, which counts for a few seconds.

    fan_keeper.py look    is this chip one we know? Only reads, and says it as JSON
    fan_keeper.py run     steer, until the wishes stop
    fan_keeper.py undo    give the fan back, if one of us still has it

It trusts nobody: which device this is, how hot it is and how slow the fan may be, all of
that it looks up and decides itself. No imports from the app: the files are copied to /run
(see portfan.py), where they stay when the app is updated.
"""

import fcntl
import json
import os
import signal
import socket
import sys
import time
from collections import deque

if __package__:
    from . import fan_ports, fan_sleep, lenovo_map
else:                     # started by systemd
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fan_ports
    import fan_sleep
    import lenovo_map

DMI = "/sys/class/dmi/id/"
DSDT = "/sys/firmware/acpi/tables/DSDT"
# What the maker of Companion lets in, each with its own version line. On one 83N0 and one
# 83N6 it was measured. The last two only count when everything else agrees, see look().
MODELS = {"83N0": "Legion Go 8ASP2", "83N1": "Legion Go 8AHP2", "83N6": "Legion Go S 8APU1", "83L3": "Legion Go S 8ARP1",
          "83Q2": None, "83Q3": None}
MOST_WARMER = 15          # within the four seconds of look(). A game that starts heats the chip up this fast
TIMER = "steamy-legion-fan-check.timer"
LEASE_S = 7
STEP_S = 0.5
GUARD_C = 90              # from here on, or without a temperature: as fast as it can
FLOOR = ((0, fan_ports.LEAST), (60, 2400), (70, 3000), (78, 3700), (85, 4400))     # the least, from each temperature on
TEMPS = (40, 50, 60, 70, 80, 90)
DOWN_C, DOWN_S = 2, 5     # so much cooler for so long before it slows down, or the fan would breathe
STARTS_S = 8              # until a fan must turn as asked
DEAF_S = 6
DEAF = 0.6
TRIES = 3


def clock():
    """Goes on while the device sleeps."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


class Keeper:
    def __init__(self, folder, root="", ports=fan_ports.Ports, sleep=fan_sleep.SleepSafety, wait=time.sleep, now=clock):
        self.folder, self.root = folder, root
        self.ports, self.make_sleep, self.wait, self.now = ports, sleep, wait, now
        self.chip = None
        self.end = None           # why it has to stop, set by a signal
        self.last = {}

    # ------------------------------------------------------------ small files
    def _read(self, path):
        try:
            with open(self.root + path) as f:
                return f.read().strip()
        except (OSError, UnicodeDecodeError):
            return None

    def _path(self, name):
        return os.path.join(self.folder, name)

    def _save(self, name, data):
        path = self._path(name)
        fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(path + ".new", path)

    def say(self, state, reason=None, **more):
        """For the app. A full disk or the like must not keep anybody from giving the fan back."""
        self.last = {**self.last, **more, "state": state, "reason": reason, "at": round(self.now(), 1)}
        try:
            self._save("state.json", self.last)
        except OSError:
            pass

    def wish(self):
        """(speeds at TEMPS or None, one fixed speed or None), or None when nobody asks any more."""
        try:
            fd = os.open(self._path("wish.json"), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                asked = json.loads(os.read(fd, 400))
            finally:
                os.close(fd)
            if not 0 <= self.now() - asked["at"] <= LEASE_S:
                return None
            rpm = asked.get("rpm")
            if rpm is not None:
                return None, min(fan_ports.MOST, max(fan_ports.LEAST, int(rpm)))
            speeds = [int(v) for v in asked["speeds"]]
            return (speeds, None) if len(speeds) == len(TEMPS) else None
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            return None

    def temps(self):
        """Processor and graphics in °C. None for one that cannot be read or makes no sense."""
        out = []
        for name in ("k10temp", "amdgpu"):
            value = self._hwmon(name, "temp1_input")
            out.append(value / 1000 if value is not None and 5000 <= value <= 115000 else None)
        return out

    def _hwmon(self, name, file):
        root = "/sys/class/hwmon"
        for folder in sorted(os.listdir(self.root + root)) if os.path.isdir(self.root + root) else []:
            if self._read(f"{root}/{folder}/name") == name:
                text = self._read(f"{root}/{folder}/{file}") or ""
                return int(text) if text.isdigit() else None
        return None

    def lock(self):
        """One keeper at a time. The file stays open for as long as this program runs."""
        fd = os.open(self._path("lock"), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError:
            os.close(fd)
            return None

    def others(self):
        """The name of a program that has the ports open too. Two of them mix up each other's
        addresses, and then a write lands in the wrong place."""
        for pid in os.listdir(self.root + "/proc"):
            if not pid.isdigit() or int(pid) == os.getpid():
                continue
            try:
                held = [os.readlink(f"{self.root}/proc/{pid}/fd/{fd}") for fd in os.listdir(f"{self.root}/proc/{pid}/fd")]
            except OSError:
                continue
            if "/dev/port" in held:
                return self._read(f"/proc/{pid}/comm") or pid
        for line in (self._read("/proc/ioports") or "").splitlines():
            span, _, name = line.strip().partition(" : ")
            low, _, high = span.partition("-")
            try:
                if int(low, 16) <= 0x4F and int(high, 16) >= 0x4E and not name.startswith("PCI Bus "):
                    return name
            except ValueError:
                continue
        return None

    # ------------------------------------------------------------ is it the chip we know?
    def look(self, times=5, every=1):
        """(reason or None, facts). The same places mean something else on another chip, so what is
        found there has to agree with what Linux and Lenovo's own firmware say about it."""
        product, version = self._read(DMI + "product_name"), self._read(DMI + "product_version")
        if self._read(DMI + "sys_vendor") != "LENOVO" or product not in MODELS or MODELS[product] not in (None, version):
            return "not_recognized", {}
        other = self.others()
        if other:
            return "other_app", {"other": other}
        seen = []
        try:
            for n in range(times):
                if n:
                    self.wait(every)
                with self.open().visit() as chip:
                    seen.append({**chip.look(), "linux": self._hwmon("lenovo_wmi_other", "fan1_input")})
        except (OSError, RuntimeError) as e:
            return "unreadable", {"error": f"{type(e).__name__}: {e}"}
        facts = seen[-1]
        marks = [self._read(DMI + "ec_firmware_release") == facts["chip"], self.compare_speeds(seen),
                 (lenovo_map.find(self.root + DSDT) or {}).get("speed_word") == fan_ports.SPEED & 0xFFF]
        facts["marks"] = marks
        if any(s["wanted"] for s in seen):
            return "in_use", facts
        steady = (len({s["chip"] for s in seen}) == 1 and max(s["temp"] for s in seen) - min(s["temp"] for s in seen) <= MOST_WARMER
                  and all(10 <= s["temp"] <= 100 and (s["aim"] == 0 or 1000 <= s["aim"] <= 6000) and s["rpm"] <= 7000 for s in seen))
        enough = all(marks) if MODELS[product] is None else (marks[0] or marks[1]) and marks[1] is not False
        return (None if steady and enough else "not_recognized"), facts

    @staticmethod
    def compare_speeds(seen):
        """Does Linux read the same fan speed? None when it cannot say."""
        pairs = [(s["rpm"], s["linux"]) for s in seen if s["linux"] is not None]
        return None if not pairs else sum(abs(a - b) <= 200 for a, b in pairs) > len(pairs) / 2

    def open(self):
        if self.chip is None:
            self.chip = fan_ports.Chip(self.ports())
        return self.chip

    # ------------------------------------------------------------ giving back
    def undo(self, tries=TRIES, every=1):
        """True once the chip says three times that Lenovo steers. If it does not listen: as fast as
        it can, which is loud and safe, and the app says that the device has to be turned off."""
        for n in range(tries):
            try:
                with self.open().visit() as chip:
                    chip.release()
                for _ in range(3):
                    self.wait(0.1)
                    with self.open().visit() as chip:
                        if chip.word(fan_ports.WANTED):
                            raise RuntimeError("it came back")
                self._forget("armed")
                return True
            except (OSError, RuntimeError):
                self.wait(every)
        try:
            with self.open().visit() as chip:
                chip._put(fan_ports.WANTED + 1, fan_ports.MOST >> 8)
                chip._put(fan_ports.WANTED, fan_ports.MOST & 255)
        except (OSError, RuntimeError):
            pass
        return False

    def _forget(self, name):
        try:
            os.remove(self._path(name))
        except OSError:
            pass

    def clean_up(self):
        """After a keeper that ended in any way, and every few seconds while one should run. Without
        the file "armed" none of us has touched the chip since the device started. True when
        nothing of ours is left, None while a keeper is at work."""
        lock = self.lock()
        if lock is None:
            return None           # one is at work
        try:
            if not os.path.exists(self._path("armed")):
                return True
            armed = self._load("armed")
            if armed.get("look"):
                # After a restart of the device it could be another one, or have another BIOS. One
                # odd look is not enough to say so, and other reasons pass.
                why = self.look(times=1)[0]
                if why not in (None, "in_use"):
                    odd = armed.get("odd", 0) + 1 if why == "not_recognized" else 0
                    if odd < TRIES:
                        self._save("armed", {"look": True, "odd": odd})
                        return False
                    self._forget("armed")
                    return True
            ok = self.undo(tries=10, every=2)
            self.say("released" if ok else "stuck", self._load("state.json").get("reason") or "ended")
            return ok
        finally:
            os.close(lock)

    def _load(self, name):
        try:
            with open(self._path(name)) as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    # ------------------------------------------------------------ steering
    def least(self, temp):
        return max(rpm for t, rpm in FLOOR if temp >= t)

    def target(self, wish, temps):
        """What the fan should do at this moment, with nothing of the last one in it."""
        known = [t for t in temps if t is not None]
        if len(known) < len(temps) or max(known) >= GUARD_C:
            return fan_ports.MOST
        temp, (speeds, fixed) = max(known), wish
        if fixed is not None:
            return max(fixed, self.least(temp))
        speed = speeds[0]
        for (t0, v0), (t1, v1) in zip(zip(TEMPS, speeds), zip(TEMPS[1:], speeds[1:])):
            if temp >= t0:
                speed = v0 + (v1 - v0) * min(1, (temp - t0) / (t1 - t0))
        return min(fan_ports.MOST, max(self.least(temp), round(speed)))

    def run(self):
        """Why it ended, after the fan was given back."""
        lock = self.lock()
        if lock is None:
            return "busy"
        reason = "error"
        try:
            for s in (signal.SIGTERM, signal.SIGINT):
                signal.signal(s, lambda *_: setattr(self, "end", "stopped"))
            if os.path.exists(self._path("armed")) and not self.undo():
                reason = "stuck"
                return reason
            self.say("starting")
            why, facts = self.look(times=3, every=0.3)
            if why:
                reason = why
                self.say("refused", why, **facts)
                return reason
            sleep = self.make_sleep()
            try:
                notify("READY=1")
                reason = self._steer(sleep)
                return reason
            except fan_sleep.Pause:
                reason = "sleep"
                return reason
            finally:
                ok = self.undo() if os.path.exists(self._path("armed")) else True
                self.say("released" if ok else "stuck", reason)
                sleep.close()     # only now may the device go to sleep
        except (OSError, RuntimeError) as e:
            self.say("released" if not os.path.exists(self._path("armed")) else "stuck", "error", error=f"{type(e).__name__}: {e}")
            return "error"
        finally:
            os.close(lock)

    def _steer(self, sleep):
        now = self.now()
        gap = now - time.monotonic()
        asked, slower, deaf, sensors, peak = 0, None, None, 0, -1
        recent = deque([(now, 0)])        # what was asked in the last seconds
        while True:
            notify("WATCHDOG=1")
            now = self.now()
            sleep.check()
            if self.end:
                return self.end
            if abs(now - time.monotonic() - gap) > 0.5:
                return "sleep"
            wish = self.wish()
            if wish is None:
                return "no_wish"
            temps = self.temps()
            sensors = sensors + 1 if None in temps else 0
            if sensors != 1:                  # one bad reading alone changes nothing
                want, hottest = self.target(wish, temps), max((t for t in temps if t is not None), default=GUARD_C)
                fixed = wish[1] is not None
                if want > asked or fixed and want != asked:
                    peak, slower, next_ = hottest, None, want
                elif want < asked and hottest <= peak - DOWN_C or want < asked and slower:
                    slower = slower or now
                    next_ = max(want, asked - 300) if now - slower >= DOWN_S else asked
                    if next_ != asked:
                        slower, peak = now - DOWN_S + 2, hottest
                else:
                    next_, slower = asked, None
                for n in range(TRIES):
                    try:
                        with self.open().visit() as chip:
                            facts = chip.look()
                            if facts["wanted"] != asked:
                                return "taken_away" if facts["wanted"] == 0 else "other_app"
                            if next_ != asked:
                                if not asked:
                                    self._save("armed", {})
                                chip.steer(next_)
                                asked = next_
                        break
                    except fan_ports.Disturbed:
                        if n == TRIES - 1:
                            raise
                        self.wait(0.05)
                recent.append((now, asked))
                while len(recent) > 1 and now - recent[1][0] >= STARTS_S:
                    recent.popleft()
                turning = facts["rpm"] >= min(rpm for _, rpm in recent) * DEAF
                deaf = None if turning else deaf or now
                self.say("steering", None, target=asked, temps=temps, **facts)
                if deaf is not None and now - deaf >= DEAF_S:
                    return "does_not_follow"
            self.wait(STEP_S)


def notify(text):
    """What systemd waits for: that it has begun, and every few seconds that it is still alive."""
    address = os.environ.get("NOTIFY_SOCKET")
    if address:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_CLOEXEC) as s:
            try:
                s.sendto(text.encode(), "\0" + address[1:] if address[0] == "@" else address)
            except OSError:
                pass


def main(what, folder):
    keeper = Keeper(folder)
    if what == "look":
        why, facts = keeper.look()
        print(json.dumps({**facts, "why": why}))
    elif what == "run":
        print(keeper.run(), flush=True)
    elif what == "undo":
        clean = keeper.clean_up()
        if clean:                 # then nobody has to look any more either
            os.spawnve(os.P_WAIT, "/usr/bin/systemctl", ["systemctl", "--no-block", "stop", TIMER], {"PATH": "/usr/bin:/bin"})
        return clean is False
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], os.path.dirname(os.path.abspath(__file__))))
