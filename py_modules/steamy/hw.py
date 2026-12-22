"""Hardware access for the original Lenovo Legion Go (83E1).

Everything that touches the device goes through `Sys` (files under /sys, /proc)
and `EC` (the fan controller). The tests replace both.

Parts derived from Legion of Fans, Copyright (c) 2026 marcodifatta, BSD-3-Clause.
"""

import glob
import mmap
import os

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
        try:
            with open(self.root + path, "w") as f:
                f.write(str(value))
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
    mapping is never held open. Never raises."""

    def __init__(self, log=None):
        self.log = log or (lambda msg: None)
        self.error = None

    def _access(self, fn, write=False):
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

    def set_table(self, levels):
        return all([self.write(TABLE + i, v) for i, v in enumerate(levels)])


def read_sensors(s):
    cpu, gpu, nvme, acpi, bath = (s.hwmon(n) for n in ("k10temp", "amdgpu", "nvme", "acpitz", "BATT"))
    bat = "/sys/class/power_supply/BATT"
    busy = s.glob("/sys/class/drm/card*/device/gpu_busy_percent")
    freqs = [s.int(f) for f in s.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")]
    freqs = [f for f in freqs if f]
    status = s.read(f"{bat}/status")
    bat_w = s.num(f"{bath}/power1_input", 1_000_000) if bath else None
    if bat_w is not None and status == "Discharging":
        bat_w = -bat_w
    out = {
        "cpu_c": s.num(f"{cpu}/temp1_input", 1000) if cpu else None,
        "gpu_c": s.num(f"{gpu}/temp1_input", 1000) if gpu else None,
        "nvme_c": s.num(f"{nvme}/temp1_input", 1000) if nvme else None,
        "board_c": s.num(f"{acpi}/temp1_input", 1000) if acpi else None,
        "apu_w": s.num(f"{gpu}/power1_input", 1_000_000) if gpu else None,
        "gpu_busy": s.int(busy[0]) if busy else None,
        "cpu_mhz": round(sum(freqs) / len(freqs) / 1000) if freqs else None,
        "battery_pct": s.int(f"{bat}/capacity"),
        "battery_status": status,
        "battery_w": bat_w,
        "ac_online": s.read("/sys/class/power_supply/ACAD/online") == "1",
    }
    # Never trust a sensor that returns nonsense: that counts as "cannot be read".
    temps = [t for t in (out["cpu_c"], out["gpu_c"]) if t is not None and 0 < t < 130]
    out["control_temp"] = max(temps) if temps else None
    return out
