"""The fan chip of the Legion Go 2 and the Legion Go S, through ports 0x4E and 0x4F.

From Legion Go 2 Companion, Copyright (c) 2026 Rayek, BSD-3-Clause, whose maker measured it
on a Legion Go 2 (83N0), and an owner on a Legion Go S (83N6). Shortened, but every access
goes the same way: one address after the other under a lock, each write read back, and the
chip's own address selection put back at the end.

Only fan_keeper.py uses this. A wanted speed from 1 to 1499 would stop the fan and keep
Lenovo out at the same time, also when it is there for a moment only, because half of a
number was written. So nothing here ever goes through that range on the way up or between
two speeds.
"""

import contextlib
import fcntl
import os
import time

LEAST, MOST = 1536, 4800            # RPM. 1500 to 4800 is what was measured, 1536 is a whole high byte
VERSION, TEMPERATURE, MODE = 0xC300, 0xC307, 0xC683
SPEED, AIM, WANTED = 0xC6C0, 0xC6C2, 0xC6C8     # two bytes each, low one first. WANTED 0: Lenovo steers
KNOWN = frozenset((VERSION, VERSION + 1, TEMPERATURE, MODE, SPEED, SPEED + 1, AIM, AIM + 1, WANTED, WANTED + 1))


class Disturbed(RuntimeError):
    """Something else used the ports at the same moment. Trying again is fine."""


def steps(now, wanted):
    """[(address, byte)] from one speed to another, so that what the chip may read between two
    writes is always a speed too. From 0 (Lenovo's) the high byte goes first."""
    if not LEAST <= wanted <= MOST or now and not LEAST <= now <= MOST:
        raise RuntimeError("not a speed of ours")
    high, low = wanted >> 8, wanted & 255
    plans = [((WANTED + 1, high), (WANTED, low)), ((WANTED, low), (WANTED + 1, high))]
    plans += [((WANTED + 1, between), (WANTED, low), (WANTED + 1, high))
              for between in range((LEAST >> 8) + 1, MOST >> 8)]
    for plan in plans:
        value, out = now, []
        for address, byte in plan:
            after = byte << 8 | value & 255 if address == WANTED + 1 else value & 0xFF00 | byte
            if after != value:
                out.append((address, byte))
            value = after
            if not LEAST <= value <= MOST:
                break
        else:
            return out
    raise RuntimeError("no safe way to that speed")


class Ports:
    def __init__(self, path="/dev/port"):
        self.fd = os.open(path, os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW)

    def read(self, port):
        b = os.pread(self.fd, 1, port)
        if len(b) != 1:
            raise Disturbed("nothing read")
        return b[0]

    def write(self, port, value):
        if os.pwrite(self.fd, bytes([value]), port) != 1:
            raise Disturbed("nothing written")

    def close(self):
        os.close(self.fd)


class Chip:
    def __init__(self, ports):
        self.p = ports
        self.before = None        # the address selection we found

    # ------------------------------------------------------------ one byte
    def _first(self, value):
        self.p.write(0x4E, value)
        if self.p.read(0x4E) != value:
            raise Disturbed("first selector")

    def _second(self, value):
        self._first(0x2E)
        self.p.write(0x4F, value)
        if self.p.read(0x4F) != value:
            raise Disturbed("second selector")

    def _get(self, register):
        self._second(register)
        self._first(0x2F)
        return self.p.read(0x4F)

    def _set(self, register, value):
        self._second(register)
        self._first(0x2F)
        self.p.write(0x4F, value)
        if self.p.read(0x4F) != value:
            raise Disturbed("address")

    def _at(self, address):
        if address not in KNOWN:
            raise ValueError("not one of the fan's addresses")
        self._set(0x11, address >> 8)
        self._set(0x10, address & 255)
        self._second(0x12)
        self._first(0x2F)

    def byte(self, address):
        self._at(address)
        return self.p.read(0x4F)

    def word(self, address):
        for _ in range(3):
            high, low = self.byte(address + 1), self.byte(address)
            if high == self.byte(address + 1):
                return high << 8 | low
        raise Disturbed("the number kept changing")

    def _put(self, address, value):
        if address not in (WANTED, WANTED + 1) or not 0 <= value <= 255:
            raise ValueError("only the wanted speed is ever written")
        self._at(address)
        self.p.write(0x4F, value)
        if self.byte(address) != value:
            raise RuntimeError("a write did not stick")

    # ------------------------------------------------------------ one visit
    def _remember(self):
        first = self.p.read(0x4E)
        self._first(0x2E)
        second = self.p.read(0x4F)
        if second not in (0x10, 0x11, 0x12):      # after a full power loss. Nothing else sets it again
            second = 0x12
        self.before = (first, second, self._get(0x11), self._get(0x10))
        self._put_back()

    def _put_back(self):
        if self.before is None:
            return
        first, second, high, low = self.before
        self._set(0x11, high)
        self._set(0x10, low)
        self._second(second)
        self._first(first)

    @contextlib.contextmanager
    def visit(self, wait=0.3):
        until = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(self.p.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= until:
                    raise Disturbed("somebody holds the ports") from None
                time.sleep(0.002)
        try:
            if self.before is None:
                self._remember()
            yield self
        finally:
            try:
                self._put_back()
            finally:
                fcntl.flock(self.p.fd, fcntl.LOCK_UN)

    # ------------------------------------------------------------ inside a visit
    def look(self):
        return {"chip": f"{self.byte(VERSION)}.{self.byte(VERSION + 1)}", "rpm": self.word(SPEED), "aim": self.word(AIM),
                "wanted": self.word(WANTED), "temp": self.byte(TEMPERATURE), "mode": self.byte(MODE)}

    def steer(self, rpm):
        for n in range(3):
            try:
                for address, byte in steps(self.word(WANTED), rpm):     # from half of the way too
                    self._put(address, byte)
                break
            except Disturbed:
                if n == 2:
                    raise
                time.sleep(0.005)
        if self.word(WANTED) != rpm:
            raise RuntimeError("a write did not stick")

    def release(self):
        """Back to Lenovo. The low byte goes first, so the fan keeps turning until the last moment.
        Below 1536 (half of a number, or another program's) it stands still anyway."""
        if self.word(WANTED):
            order = (WANTED, WANTED + 1) if self.byte(WANTED + 1) >= LEAST >> 8 else (WANTED + 1, WANTED)
            for address in order:
                self._put(address, 0)
        if self.word(WANTED):
            raise RuntimeError("a write did not stick")
