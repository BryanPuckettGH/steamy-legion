"""Hardware access.

Everything that touches the device goes through `Sys` (files under /sys, /proc)
and `EC` (the fan chip of the original Legion Go, 83E1, and of nothing else). The
tests replace both.

Parts derived from Legion of Fans, Copyright (c) 2026 marcodifatta, BSD-3-Clause.
"""

import glob
import mmap
import os
import re

SUPPORTED_PRODUCT = "83E1"

# Fan controller window in physical memory.
EC_BASE = 0xFE0B0000
EC_SIZE = 0x1000
SWITCH = 0x30E   # 1 = follow our table, 0 = firmware curve
RPM = 0x38B      # 16 bit, low byte first
TABLE = 0x930    # 10 bytes, one fan level per step
STEPS = 10
# Lenovo's own firmware tables (DSDT) name these in the same window, at the same
# place in every published BIOS from N3CN26WW to N3CN39WW. FFSS is the bit behind
# Legion Space's Full Fan Speed: the firmware call 0x04020000 only reads or sets it.
FULL_SPEED = 0x38A  # bit 0
# The chip's temperature bytes, by Lenovo's name. CPTS is the "board" sensor.
CHIP_TEMPS = {"CDTS": 0x310, "GDTS": 0x311, "CRTS": 0x312, "CHTS": 0x313, "CPTS": 0x314,
              "STTS": 0x317, "CTTS": 0x319, "AMTS": 0x31B, "UTTS": 0x31D}
# Raw state worth having in a report: the chip's own idea of the power mode
# (GZ44: 0 Quiet, 1 Balanced, 2 Performance, 3 Custom) and the fan bytes nearby.
CHIP_STATE = {"LSSM": 0x309, "GZ44": 0x30A, "SCUM": 0x30B, "CTDP": 0x30C, "SFNT": 0x30E, "STFS": 0x316,
              "CTFS": 0x318, "ATFS": 0x31A, "UTFS": 0x31C, "SFCO": 0x380, "EILS": 0x381, "FFSS": 0x38A,
              "CPUT": 0x3E8, "CFTP": 0x3E9, "CSTP": 0x3EA, "THPY": 0x3EB}
# Lenovo's sleep code sets bit 1 (ECMS) here when the device goes to sleep. On waking
# it clears that and sets bit 0 (ECRD). So the chip is told whether a system is awake.
SYSTEM_STATE = 0x353
# What a snapshot covers: the named state above and the fan tables. Battery data
# (it has a serial number), the SMBus and the USB-C mailbox are left out on purpose.
SNAPSHOT = [*range(0x300, 0x320), *range(0x350, 0x360), *range(0x380, 0x3A0), *range(0x3E0, 0x3F0),
            *range(0x900, 0xA00)]
# These change all the time, so a difference in them means nothing.
RESTLESS = {RPM, RPM + 1, *CHIP_TEMPS.values(), *(CHIP_STATE[k] for k in ("STFS", "CTFS", "ATFS", "UTFS"))}


def too_old(bios):
    """Before N3CN29WW the table was somewhere else, or its switch took another number. Read in
    Lenovo's own firmware tables. Any other name of a BIOS says nothing."""
    m = re.match(r"N3CN(\d+)WW", bios or "")
    return bool(m) and int(m[1]) < 29


class Sys:
    """Small, never-raising file helpers with a swappable root."""

    def __init__(self, root="", log=None):
        self.root = root
        self.log = log or (lambda msg: None)

    def read(self, path):
        try:
            with open(self.root + path) as f:
                return f.read().strip()
        except (OSError, UnicodeDecodeError):
            return None

    def int(self, path):
        try:
            return int(self.read(path))
        except (TypeError, ValueError):
            return None

    def num(self, path, scale=1, digits=1):
        v = self.int(path)
        return None if v is None else round(v / scale, digits)

    def write(self, path, value):
        """One try only. A driver may take nothing and not call that an error, and
        Python's own write() would then try again for ever."""
        data = str(value).encode()
        try:
            fd = os.open(self.root + path, os.O_WRONLY | os.O_TRUNC)
            try:
                if data and not os.write(fd, data):
                    raise OSError("nothing was taken")
            finally:
                os.close(fd)
            return True
        except OSError as e:
            self.log(f"write {path}={value} failed: {e}")
            return False

    def exists(self, path):
        return os.path.exists(self.root + path)

    def glob(self, pattern):
        return sorted(p[len(self.root):] for p in glob.glob(self.root + pattern))

    def hwmon(self, name):
        for h in self.glob("/sys/class/hwmon/hwmon*"):
            if self.read(f"{h}/name") == name:
                return h
        return None


class EC:
    """Byte access to the fan controller through /dev/mem. Maps per access, so a
    mapping is never held open. Never raises.

    On any other model these addresses are something else, so the model is checked
    here too, where nobody can forget it."""

    def __init__(self, log=None):
        self.log = log or (lambda msg: None)
        self.error = None
        self.right_model = Sys().read("/sys/class/dmi/id/product_name") == SUPPORTED_PRODUCT

    def _access(self, fn, write=False):
        if not self.right_model:
            raise OSError(f"only for {SUPPORTED_PRODUCT}")
        fd = os.open("/dev/mem", (os.O_RDWR if write else os.O_RDONLY) | os.O_SYNC)
        try:
            prot = mmap.PROT_READ | (mmap.PROT_WRITE if write else 0)
            with mmap.mmap(fd, EC_SIZE, mmap.MAP_SHARED, prot, offset=EC_BASE) as win:
                return fn(win)
        finally:
            os.close(fd)

    def read(self, off):
        try:
            return self._access(lambda w: w[off])
        except (OSError, ValueError, IndexError) as e:
            self.error = f"{type(e).__name__}: {e}"
            return None

    def write(self, off, val):
        def poke(w):
            w[off] = val & 0xFF
        try:
            self._access(poke, write=True)
            return True
        except (OSError, ValueError, IndexError) as e:
            self.error = f"{type(e).__name__}: {e}"
            self.log(f"EC write {off:#x}={val} failed: {e}")
            return False

    def available(self):
        return self.read(SWITCH) is not None

    def switch(self):
        return self.read(SWITCH)

    def set_switch(self, on):
        return self.write(SWITCH, 1 if on else 0)

    def rpm(self):
        lo, hi = self.read(RPM), self.read(RPM + 1)
        if lo is None or hi is None:
            return None
        rpm = (hi << 8) | lo
        return rpm if rpm < 12000 else None  # anything above is a bad read

    def table(self):
        return [self.read(TABLE + i) for i in range(STEPS)]

    def full_speed(self):
        """True while the override that ignores every curve is on."""
        v = self.read(FULL_SPEED)
        return None if v is None else bool(v & 1)

    def set_full_speed(self, on):
        v = self.read(FULL_SPEED)
        if v is None:
            return False
        self.write(FULL_SPEED, (v & ~1) | bool(on))   # the other bits are not ours
        return self.full_speed() == bool(on)

    def chip_temps(self):
        return {k: self.read(off) for k, off in CHIP_TEMPS.items()}

    def chip_state(self):
        return {k: self.read(off) for k, off in CHIP_STATE.items()}

    def system_state(self):
        """"awake", "sleep" or "off": what the chip was last told about the system."""
        v = self.read(SYSTEM_STATE)
        return None if v is None else "sleep" if v & 2 else "awake" if v & 1 else "off"

    def snapshot(self):
        """{offset: byte}. Reads only."""
        try:
            return self._access(lambda w: {off: w[off] for off in SNAPSHOT})
        except (OSError, ValueError, IndexError) as e:
            self.error = f"{type(e).__name__}: {e}"
            return {}

    def set_table(self, levels):
        return all([self.write(TABLE + i, v) for i, v in enumerate(levels)])


def controller_os_mode(s):
    """"linux" or "windows". It decides which Legion button starts the controller's
    built-in shortcuts, such as + Y for the next power mode: right on Linux, left on
    Windows. Read only."""
    for f in s.glob("/sys/bus/hid/devices/*:17EF:61EB.*/os_mode"):
        if s.read(f) in ("linux", "windows"):
            return s.read(f)
    return None


def snapshot_diff(a, b):
    """The bytes that differ between two snapshots, as readable text."""
    names = {off: k for k, off in {**CHIP_STATE, **CHIP_TEMPS}.items()}
    names.update({SYSTEM_STATE: "sleep and awake flags", **{TABLE + i: f"table step {i + 1}" for i in range(STEPS)}})
    return [f"{off:#x} {names.get(off, '?')}: {a[off]} -> {b[off]}"
            for off in sorted(a.keys() & b.keys()) if off not in RESTLESS and a[off] != b[off]]


def plugged_in(s):
    """The charger. Kernels name it differently, so any mains supply counts. A USB-C
    port does not: those can say that they are on without a charger."""
    return any(s.read(f) == "1" and s.read(f.replace("/online", "/type")) in ("Mains", None)
               for f in s.glob("/sys/class/power_supply/*/online"))


def battery(s):
    """The folder of the device's own battery. Its name differs per maker, and the
    batteries of controllers and mice are listed in the same place."""
    found = [os.path.dirname(f) for f in s.glob("/sys/class/power_supply/*/type") if s.read(f) == "Battery"]
    own = [f for f in found if s.read(f"{f}/scope") != "Device"]
    own.sort(key=lambda f: not os.path.basename(f).startswith("BAT"))
    return own[0] if own else "/sys/class/power_supply/BATT"


def _battery_energy(s, bat):
    """(watts, watt-hours) it gives or takes, and still holds. Batteries count in watts or in amperes."""
    watts, held = s.num(f"{bat}/power_now", 1_000_000, 3), s.num(f"{bat}/energy_now", 1_000_000, 3)
    volts = s.num(f"{bat}/voltage_now", 1_000_000, 3)
    if volts:
        amps, amp_hours = s.num(f"{bat}/current_now", 1_000_000, 3), s.num(f"{bat}/charge_now", 1_000_000, 3)
        watts = amps * volts if watts is None and amps is not None else watts
        held = amp_hours * volts if held is None and amp_hours is not None else held
    return None if watts is None else abs(watts), held


def fan_rpm(s):
    """The fastest fan the kernel knows. Only for devices whose fan chip we do not read ourselves."""
    speeds = [s.int(f) for f in s.glob("/sys/class/hwmon/hwmon*/fan*_input")]
    return max((v for v in speeds if v is not None and 0 <= v < 12000), default=None)


def fan_fault(s):
    """The fan's own driver says that it does not turn. Only some have this file."""
    return any(s.read(f) == "1" for f in s.glob("/sys/class/hwmon/hwmon*/fan*_fault"))


def read_sensors(s):
    bat = battery(s)
    cpu, gpu, nvme, acpi, bath = (s.hwmon(n) for n in ("k10temp", "amdgpu", "nvme", "acpitz", os.path.basename(bat)))
    cpu = cpu or s.hwmon("coretemp")     # Intel
    busy = s.glob("/sys/class/drm/card*/device/gpu_busy_percent")
    freqs = [s.int(f) for f in s.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")]
    freqs = [f for f in freqs if f]
    status = s.read(f"{bat}/status")
    now_w, held = _battery_energy(s, bat)
    bat_w = s.num(f"{bath}/power1_input", 1_000_000) if bath else None
    if bat_w is None and now_w is not None:
        bat_w = round(now_w, 1)
    if bat_w is not None and status == "Discharging":
        bat_w = -bat_w
    apu_w = s.num(f"{gpu}/power1_input", 1_000_000) if gpu else None
    if apu_w is None and gpu:
        apu_w = s.num(f"{gpu}/power1_average", 1_000_000)
    out = {
        "cpu_c": s.num(f"{cpu}/temp1_input", 1000) if cpu else None,
        "gpu_c": s.num(f"{gpu}/temp1_input", 1000) if gpu else None,
        "nvme_c": s.num(f"{nvme}/temp1_input", 1000) if nvme else None,
        "board_c": s.num(f"{acpi}/temp1_input", 1000) if acpi else None,
        "apu_w": apu_w,
        "gpu_busy": s.int(busy[0]) if busy else None,
        "gpu_mhz": s.num(f"{gpu}/freq1_input", 1_000_000, 0) if gpu else None,
        "cpu_mhz": round(sum(freqs) / len(freqs) / 1000) if freqs else None,
        "battery_pct": s.int(f"{bat}/capacity"),
        "battery_status": status,
        "battery_w": bat_w,
        "battery_wh": None if held is None else round(held, 1),
        "ac_online": plugged_in(s) or status == "Charging",
    }
    # Never trust a sensor that returns nonsense: that counts as "cannot be read".
    temps = [t for t in (out["cpu_c"], out["gpu_c"]) if t is not None and 0 < t < 130]
    out["control_temp"] = max(temps) if temps else None
    return out
