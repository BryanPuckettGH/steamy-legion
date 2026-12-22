"""Pretend fans for the ways of the fan test: systemd with Valve's program, Lenovo's table in
the chip's memory, and the chip behind ports 0x4E and 0x4F."""

import json
import os

DECK, KEEPER = "jupiter-fan-control.service", "steamy-legion-fan.service"

# The shape of Valve's program, as far as deck_program.py looks at it.
VALVES = '''
class Fan:
    def __init__(self):
        self.asked = []

    def set_speed(self, speed):
        self.asked.append(speed)


class Controller:
    def __init__(self):
        self.fan = Fan()

    def run(self):
        for speed in (0, 2000, 5000):
            self.fan.set_speed(speed)
        print(self.fan.asked)


if __name__ == "__main__":
    controller = Controller()
    controller.run()
'''


def towards(rpm, target):
    """A fan needs some seconds."""
    return target if abs(target - rpm) < 40 else round(rpm + (target - rpm) * 0.5)


class Systemd:
    """Answers system.run() like systemctl. `starts`: what each start of the service runs."""

    def __init__(self, root):
        self.root, self.asked, self.starts = root, [], 0
        self.state, self.refuses, self.pid = ["active"], (), 100        # the last one stays
        self.program()

    def program(self):
        drop_in = self.root / f"run/systemd/system/{DECK}.d/steamy-legion.conf"
        self.ours = drop_in.exists()
        folder = self.root / f"proc/{self.pid}"
        folder.mkdir(parents=True, exist_ok=True)
        text = drop_in.read_text().rsplit("ExecStart=", 1)[1].split() if self.ours else ["/usr/share/jupiter-fan-control/fancontrol.py", "--run"]
        (folder / "cmdline").write_text("\0".join(text))

    @property
    def active(self):
        return self.state[0] == "active"

    def run(self, *command, timeout=20):
        self.asked.append(command)
        if command[0] != "systemctl":
            return None
        if any(word in command for word in self.refuses):
            return None
        if "show" in command:
            state = self.state.pop(0) if len(self.state) > 1 else self.state[0]
            return f"ActiveState={state}\nMainPID={self.pid if state == 'active' else 0}\n"
        if "try-restart" in command and self.active or "start" in command:
            self.state, self.pid, self.starts = ["active"], self.pid + 1, self.starts + 1
            self.program()
        return ""


class Deck:
    """The fan of a Steam Deck under Valve's program, or under ours."""

    def __init__(self, world, systemd):
        self.w, self.s, self.rpm, self.deaf, self.valve = world, systemd, 1500, False, 1500

    def step(self):
        wish = 0
        path = self.w.root / "run/steamy-legion/deck-fan.json"
        if self.s.active and self.s.ours and path.exists():
            wish = json.loads(path.read_text())["rpm"]
        folder = self.w.kernel.fan
        now = int(self.w.kernel.get(f"{folder}/fan1_target") or 0)
        want = max(self.valve, wish)
        target = min(now, want + 700) if now > want else want       # Valve's goes down late
        self.w.kernel.put(f"{folder}/fan1_target", target)
        self.rpm = towards(self.rpm, self.valve if self.deaf else target)
        self.w.kernel.put(f"{folder}/fan1_input", self.rpm, ro=True)


# ---------------------------------------------------------------- Lenovo's own description
BASE, ERAM, SMA2 = 0xFE0B0000, 0xFE0B0300, 0xFE0B0A00
POINTS, COMMIT, BIT, FULL, MODE = SMA2 + 6, ERAM + 0x16, 6, SMA2 + 0x14, SMA2 + 0x13


def _length(n):
    return bytes([n]) if n < 0x40 else bytes([0x40 | n & 0x0F, n >> 4])


def _region(name, base, size):
    return b"\x5b\x80" + name + b"\x00\x0c" + base.to_bytes(4, "little") + b"\x0b" + size.to_bytes(2, "little")


def _fields(name, places):
    """places: (field, bit, width), in order."""
    out, at = b"", 0
    for field, bit, width in places:
        if bit > at:
            out += b"\x00" + _length(bit - at)
        out += field + _length(width)
        at = bit + width
    body = name + b"\x01" + out
    n = len(body) + 1
    return b"\x5b\x81" + (_length(n) if n < 0x40 else _length(n + 1)) + body


def dsdt(points=6, words=(0x6C0, 0x6C1), extra=b""):
    """As short as it can be, and made up: only the names and the way they are written are Lenovo's."""
    d = _region(b"ERAM", ERAM, 0xFF) + _region(b"SMA2", SMA2, 0xFF)
    d += _fields(b"ERAM", [(b"CMFT", 0x16 * 8 + BIT, 1)])
    d += _fields(b"SMA2", [*((b"F9F%d" % i, (points + i) * 8, 8) for i in range(10)), (b"THMM", 0x13 * 8, 8), (b"FFSD", 0x14 * 8, 8)])
    d += b"".join(b"RDER\x0b" + w.to_bytes(2, "little") for w in words) + extra
    d = bytearray(b"DSDT" + (len(d) + 36).to_bytes(4, "little") + bytes(28) + d)
    d[9] = -sum(d) & 0xFF
    return bytes(d)


class Table:
    """The fan of a Legion Go S: Lenovo's speeds, or those in the table when the switch is on."""
    LENOVO = [44, 48, 55, 60, 71, 79, 87, 87, 100, 100]

    def __init__(self, folder, chip="1.27", mode=lambda: None):
        self.path, self.rpm, self.deaf, self.only_custom, self.mode = str(folder / "mem"), 1600, False, False, mode
        with open(self.path, "wb") as f:
            f.truncate(BASE + 0x1000)
        for i, v in enumerate(int(v) for v in chip.split(".")):
            self.set(ERAM + i, v)
        for i, v in enumerate(range(1, 11)):        # nobody has filled it in yet
            self.set(POINTS + i, v)
        self.set(COMMIT, 0b00100001)

    def set(self, address, value):
        with open(self.path, "r+b") as f:
            f.seek(address)
            f.write(bytes([value]))

    def get(self, address, n=1):
        with open(self.path, "rb") as f:
            f.seek(address)
            return list(f.read(n))

    def on(self):
        return bool(self.get(COMMIT)[0] >> BIT & 1)

    def table(self):
        return self.get(POINTS, 10)

    def step(self):
        heard = self.on() and not self.deaf and (not self.only_custom or self.mode() == "custom")
        self.rpm = towards(self.rpm, self.table()[4] * 48 if heard else 1600)


class Chip:
    """The ports of the fan chip, and the fan behind them. `trail`: every value that the wanted
    speed ever had, also between two writes."""

    def __init__(self, version=(1, 16), rpm=1800):
        self.memory = {0xC300: version[0], 0xC301: version[1], 0xC307: 45, 0xC683: 1, 0xC6C8: 0, 0xC6C9: 0}
        self.first, self.second, self.at = 0x2E, 0x12, {0x10: 0, 0x11: 0}
        self.rpm, self.lenovo, self.deaf, self.swallows, self.dead = rpm, rpm, False, False, False
        self.trail, self.closed = [], False
        self.fd = os.open(os.devnull, os.O_RDWR)
        self.turn()

    def word(self, address):
        return self.memory[address + 1] << 8 | self.memory[address]

    @property
    def wanted(self):
        return self.word(0xC6C8)

    def turn(self):
        self.rpm = towards(self.rpm, self.wanted if self.wanted and not self.deaf else self.lenovo)
        for address, value in ((0xC6C0, self.rpm), (0xC6C2, self.wanted or self.lenovo)):
            self.memory[address], self.memory[address + 1] = value & 255, value >> 8

    def read(self, port):
        if self.dead:
            raise OSError("no ports")
        if port == 0x4E:
            return self.first
        if self.first == 0x2E:
            return self.second
        return self.at[self.second] if self.second in self.at else self.memory[self.at[0x11] << 8 | self.at[0x10]]

    def write(self, port, value):
        if self.dead:
            raise OSError("no ports")
        if port == 0x4E:
            self.first = value
        elif self.first == 0x2E:
            self.second = value
        elif self.second in self.at:
            self.at[self.second] = value
        else:
            address = self.at[0x11] << 8 | self.at[0x10]
            assert address in (0xC6C8, 0xC6C9), hex(address)
            if not (self.swallows and value == 0):
                self.memory[address] = value
                self.trail.append(self.wanted)

    def close(self):
        self.closed = True
