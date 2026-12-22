"""TDP, GPU, CPU and charge limit for the original Legion Go (83E1).

Each part is off until the user turns it on, remembers what was there before its
first write, and puts it back when it is turned off.

TDP, GPU and CPU writes derived from Legion of Fans, Copyright (c) 2026
marcodifatta, which mirrors SimpleDeckyTDP, Copyright (c) 2023 Aarron Lee. Both
BSD-3-Clause.
"""

import json
import os
import threading
import time

WMI = "/sys/class/firmware-attributes/lenovo-wmi-other-0/attributes"
RAILS = ("ppt_pl3_fppt", "ppt_pl2_sppt", "ppt_pl1_spl")  # written in this order
GPU_MODES = ("BATTERY", "BALANCE", "MAX", "RANGE")
GPU_LEVEL = {"BATTERY": "low", "BALANCE": "auto", "MAX": "high", "RANGE": "manual"}
CPU_MODES = ("battery", "auto", "max", "manual")
CPU_VALUES = {
    "battery": {"smt": True, "cpuBoost": False, "powerGovernor": "powersave", "epp": "power"},
    "max": {"smt": True, "cpuBoost": True, "powerGovernor": "performance", "epp": "performance"},
}
CPU = "/sys/devices/system/cpu"
SMT = f"{CPU}/smt/control"
BOOST = f"{CPU}/cpufreq/boost"
CHARGE = "/sys/class/power_supply/BATT/charge_types"
TDP_MIN_W = 5
PARTS = ("tdp", "gpu", "cpu")
# The choices on the main screen: Lenovo's mode, its watts, and the fan speed that goes
# with it. The order is also the order in which the Legion button + Y steps through.
# "full" and "own" have no mode of their own: they are Custom with other watts.
POWER = {
    "indie": ("low-power", 8, "quiet"),
    "middle": ("balanced", 15, "balanced"),
    "aaa": ("performance", 20, "loud"),
    "full": (None, None, "loud"),
    "own": (None, None, None),
}


def nearest(watts):
    """The ready-made choice closest to someone's own watts."""
    return "indie" if watts <= 11 else "middle" if watts <= 17 else "aaa" if watts <= 25 else "full"


def fan_for(choice, own_watts):
    """The fan speed that matches a power choice."""
    return POWER[nearest(own_watts) if choice == "own" else choice][2]


class Power:
    def __init__(self, sys_, state_path, log=None, delay=0.3):
        self.s = sys_
        self.log = log or (lambda msg: None)
        self.delay = delay
        self.closed = False
        self.lock = threading.RLock()
        self.path = state_path   # originals, kept on disk so a crash cannot lose them
        self.originals = self._load()
        self.mode_we_set = None      # last mode this plugin wrote, to tell who changed it

    # ------------------------------------------------------------ originals

    def _load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            return {}
        if data.get("boot") != self._boot():
            # GPU and CPU settings reset on reboot, so old values mean nothing.
            data.pop("gpu", None)
            data.pop("cpu", None)
        return {k: v for k, v in data.items() if k in PARTS + ("charge",) and v}

    def _boot(self):
        return self.s.read("/proc/sys/kernel/random/boot_id")

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".tmp", "w") as f:
                json.dump({"boot": self._boot(), **self.originals}, f)
            os.replace(self.path + ".tmp", self.path)
        except OSError as e:
            self.log(f"could not save original values: {e}")

    def _remember(self, part, value):
        if part not in self.originals:
            self.originals[part] = value
            self._save()

    # ------------------------------------------------------------ apply / check / restore
    def apply(self, profile, enabled):
        """`enabled(part)` is asked under the lock, right before each write, so a
        switch the user just turned off always wins. A profile with a "mode" uses
        that Lenovo mode and its watts, any other one uses Custom with its own TDP."""
        ok = True
        with self.lock:
            for part, fn in (("tdp", lambda: self.set_mode(profile["mode"]) if profile.get("mode")
                              else self.set_tdp(profile["tdp"])),
                             ("gpu", lambda: self.set_gpu(profile)),
                             ("cpu", lambda: self.set_cpu(profile))):
                if not self.closed and enabled(part):
                    ok = fn() and ok
        return ok

    def matches(self, profile, enabled):
        with self.lock:
            return ((not enabled("tdp") or (self.mode() == profile["mode"] if profile.get("mode")
                                            else self.tdp_matches(profile["tdp"])))
                    and (not enabled("gpu") or self.gpu_matches(profile))
                    and (not enabled("cpu") or self.cpu_matches(profile)))

    def restore(self, part):
        with self.lock:
            o = self.originals.get(part)
            if o is None:
                return True
            if part == "tdp":
                ok = True
                if o["mode"] == "custom":
                    ok = self._mode_write("custom")
                    for rail, w in o["rails"].items():
                        if w is not None:
                            ok = self.s.write(f"{WMI}/{rail}/current_value", w) and ok
                elif o["mode"]:
                    ok = self._mode_write(o["mode"])   # the firmware reloads its own TDP
            elif part == "gpu":
                ok = self._gpu_write(o["level"], o.get("clocks"))
            elif part == "cpu":
                ok = self.set_cpu(o, remember=False)
            else:
                ok = self.s.write(CHARGE, o)
            if ok:
                self.originals.pop(part, None)
                self._save()
            else:
                self.log(f"could not fully restore {part}: {o}")
            return ok

    # ------------------------------------------------------------ TDP
    def mode_path(self):
        for p in self.s.glob("/sys/class/platform-profile/*"):
            if self.s.read(f"{p}/name") == "lenovo-wmi-gamezone":
                return f"{p}/profile"
        return None

    def mode(self):
        p = self.mode_path()
        return self.s.read(p) if p else None

    def _mode_write(self, mode):
        p = self.mode_path()
        if not p or self.s.read(p) == mode:
            return bool(p)
        self.mode_we_set = mode
        return self.s.write(p, mode)

    def modes(self):
        p = self.mode_path()
        return (self.s.read(os.path.dirname(p) + "/choices") or "").split() if p else []

    def put_mode(self, mode, rails=None):
        """For the diagnosis: sets a mode, and its watts when it is the Custom one."""
        with self.lock:
            ok = self._mode_write(mode)
            if ok and mode == "custom" and rails:
                time.sleep(self.delay)
                for rail, w in rails.items():
                    if w is not None:
                        ok = self.s.write(f"{WMI}/{rail}/current_value", w) and ok
            return ok

    def ready(self):
        return self.mode_path() is not None and None not in self.rails().values()

    def rails(self):
        return {r: self.s.int(f"{WMI}/{r}/current_value") for r in RAILS}

    def rail_targets(self, tdp):
        """The same watts on every rail, each kept inside its firmware range."""
        out = {}
        for r in RAILS:
            lo, hi = (self.s.int(f"{WMI}/{r}/{k}_value") for k in ("min", "max"))
            v = int(tdp)
            v = v if hi is None else min(hi, v)
            out[r] = v if lo is None else max(lo, v)
        return out

    def tdp_range(self):
        lo = self.s.int(f"{WMI}/ppt_pl1_spl/min_value")
        hi = self.s.int(f"{WMI}/ppt_pl3_fppt/max_value")
        return [max(TDP_MIN_W, lo or 0), hi or 30]

    def tdp_matches(self, tdp):
        return self.mode() == "custom" and self.rails() == self.rail_targets(tdp)

    def set_mode(self, mode):
        if mode not in self.modes():
            return False
        self._remember("tdp", {"mode": self.mode(), "rails": self.rails()})
        self._mode_write(mode)      # the firmware loads the watts that belong to it
        time.sleep(self.delay)
        return self.mode() == mode

    def set_tdp(self, tdp, retries=3):
        if not self.ready():
            return False
        self._remember("tdp", {"mode": self.mode(), "rails": self.rails()})
        targets = self.rail_targets(tdp)
        for attempt in range(retries):
            if self.mode() != "custom":
                self._mode_write("custom")
                time.sleep(self.delay)
            for rail in RAILS:
                if self.closed:
                    return False
                if self.s.int(f"{WMI}/{rail}/current_value") != targets[rail]:
                    self.s.write(f"{WMI}/{rail}/current_value", targets[rail])
                    time.sleep(self.delay)
            if self.tdp_matches(tdp):
                return True
            time.sleep(self.delay * (attempt + 1))
        self.log(f"TDP {tdp} W not confirmed: mode={self.mode()} rails={self.rails()}")
        return False

    # ------------------------------------------------------------ GPU
    def _gpu(self):
        d = self.s.glob("/sys/class/drm/card*/device/power_dpm_force_performance_level")
        return os.path.dirname(d[0]) if d else None

    def gpu_level(self):
        d = self._gpu()
        return self.s.read(f"{d}/power_dpm_force_performance_level") if d else None

    def _clock_lines(self):
        d = self._gpu()
        return (self.s.read(f"{d}/pp_od_clk_voltage") or "").splitlines() if d else []

    @staticmethod
    def _mhz(text):
        return [int(x.lower().replace("mhz", "")) for x in text.split() if x.lower().endswith("mhz")]

    def gpu_range(self):
        for line in self._clock_lines():
            if line.strip().startswith("SCLK:") and len(self._mhz(line)) == 2:
                return self._mhz(line)
        return [800, 2700]

    def gpu_clocks(self):
        """The [min, max] in force, or None when the driver does not list it."""
        lines = [x.strip() for x in self._clock_lines()]
        if "OD_SCLK:" not in lines:
            return None
        i = lines.index("OD_SCLK:")
        found = [self._mhz(x) for x in lines[i + 1:i + 3]]
        return [f[0] for f in found] if len(found) == 2 and all(found) else None

    def _gpu_clocks_for(self, p):
        if p.get("gpuMode") != "RANGE":
            return None
        lo, hi = self.gpu_range()

        def clamp(v):
            return max(lo, min(hi, int(v)))
        low = clamp(p.get("minGpuFrequency", lo))
        return [low, max(low, clamp(p.get("maxGpuFrequency", hi)))]

    def gpu_matches(self, p):
        if p.get("gpuMode") == "BALANCE":
            return True    # automatic means hands off, Steam's own GPU slider included
        if self.gpu_level() != GPU_LEVEL.get(p.get("gpuMode"), "auto"):
            return False
        want, have = self._gpu_clocks_for(p), self.gpu_clocks()
        return want is None or have is None or want == have

    def _gpu_write(self, level, clocks):
        d = self._gpu()
        if not d or not level:
            return False
        od, lv = f"{d}/pp_od_clk_voltage", f"{d}/power_dpm_force_performance_level"
        ok = True
        if self.gpu_level() == "manual" and level != "manual":
            self.s.write(od, "r")   # drop our clock limits before leaving manual
            self.s.write(od, "c")
        ok = self.s.write(lv, level)
        if level == "manual" and clocks:
            for cmd in (f"s 0 {clocks[0]}", f"s 1 {clocks[1]}", "c"):
                ok = self.s.write(od, cmd) and ok
        return ok

    def set_gpu(self, p):
        level = self.gpu_level()
        if level is None:
            return False
        self._remember("gpu", {"level": level, "clocks": self.gpu_clocks() if level == "manual" else None})
        return self._gpu_write(GPU_LEVEL.get(p.get("gpuMode"), "auto"), self._gpu_clocks_for(p))

    # ------------------------------------------------------------ CPU
    def cpu_options(self):
        f = f"{CPU}/cpu0/cpufreq"
        return {
            "governors": (self.s.read(f"{f}/scaling_available_governors") or "").split(),
            "epps": (self.s.read(f"{f}/energy_performance_available_preferences") or "").split(),
            "smt_supported": self.s.read(SMT) in ("on", "off"),
            "boost_supported": self.s.exists(BOOST),
        }

    def cpu_state(self):
        f = f"{CPU}/cpu0/cpufreq"
        return {"smt": self.s.read(SMT) == "on", "cpuBoost": self.s.read(BOOST) == "1",
                "powerGovernor": self.s.read(f"{f}/scaling_governor"),
                "epp": self.s.read(f"{f}/energy_performance_preference")}

    def _cpu_for(self, p):
        mode = p.get("cpuMode", "manual")
        if mode == "auto":     # as it was before this plugin changed anything
            return self.originals.get("cpu") or self.cpu_state()
        return CPU_VALUES.get(mode, p)

    def cpu_matches(self, p):
        if p.get("cpuMode") == "auto":
            return True
        p = self._cpu_for(p)
        st, opt = self.cpu_state(), self.cpu_options()
        if opt["smt_supported"] and st["smt"] != bool(p.get("smt", True)):
            return False
        if opt["boost_supported"] and st["cpuBoost"] != bool(p.get("cpuBoost", True)):
            return False
        if p.get("powerGovernor") in opt["governors"] and st["powerGovernor"] != p["powerGovernor"]:
            return False
        # With the performance governor the driver pins EPP to performance.
        return (st["powerGovernor"] == "performance" or p.get("epp") not in opt["epps"]
                or st["epp"] == p["epp"])

    def set_smt(self, on):
        want = "on" if on else "off"
        return self.s.read(SMT) == want or self.s.write(SMT, want)

    def set_cpu(self, p, remember=True):
        if remember:
            self._remember("cpu", self.cpu_state())
        p = self._cpu_for(p)
        opt = self.cpu_options()
        ok = True
        if opt["smt_supported"]:
            ok = self.set_smt(p.get("smt", True))
        if opt["boost_supported"]:
            want = "1" if p.get("cpuBoost", True) else "0"
            ok = (self.s.read(BOOST) == want or self.s.write(BOOST, want)) and ok
        gov, epp = p.get("powerGovernor"), p.get("epp")
        todo = [("scaling_governor", gov, gov in opt["governors"]),
                ("energy_performance_preference", epp, epp in opt["epps"] and gov != "performance")]
        for name, value, wanted in todo:
            for f in self.s.glob(f"{CPU}/cpu[0-9]*/cpufreq/{name}") if wanted else []:
                ok = (self.s.read(f) == value or self.s.write(f, value)) and ok
        return ok

    # ------------------------------------------------------------ charge limit
    def charge_type(self):
        """The selected charge type; the kernel marks it with brackets."""
        v = self.s.read(CHARGE)
        return v.split("[")[1].split("]")[0] if v and "[" in v else v

    def limit_charge(self):
        cur = self.charge_type()
        if cur is None:
            return False
        if cur == "Long_Life":
            return True
        self._remember("charge", cur)
        return self.s.write(CHARGE, "Long_Life")

    # ------------------------------------------------------------ profiles
    def current_profile(self):
        """A profile that describes the device as it is now, so that turning a
        control on changes nothing until a value is moved."""
        lo, hi = self.gpu_range()
        level = self.gpu_level()
        clocks = self.gpu_clocks() or [lo, hi]
        tmin, tmax = self.tdp_range()
        return {
            "tdp": max(tmin, min(tmax, self.rails()["ppt_pl1_spl"] or 15)),
            "gpuMode": {"low": "BATTERY", "manual": "RANGE", "high": "MAX"}.get(level, "BALANCE"),
            "minGpuFrequency": clocks[0], "maxGpuFrequency": clocks[1],
            "fan": None, "power": None, "cpuMode": "auto",
            **self.cpu_state(),
        }


class HeatCap:
    """Optional: lowers the TDP step by step while the device stays too hot."""
    STEP_W, FLOOR_W, COOL_DELTA = 3, 15, 8
    EMERGENCY_C, EMERGENCY_EVERY_S, EMERGENCY_HOLD_S = 92, 60, 5

    def __init__(self, event=None):
        self.event = event or (lambda code, **kw: None)
        self.cap = None
        self._hot = self._cool = self._emergency = None
        self._last = -1e9

    def clear(self):
        if self.cap is not None:
            self.event("heat_cap_off")
        self.cap = self._hot = self._cool = self._emergency = None

    def tick(self, now, temp, limit, interval, base):
        if temp is None:
            self._hot = self._cool = self._emergency = None
            return self.cap
        self._hot = (self._hot or now) if temp >= limit else None
        self._cool = (self._cool or now) if temp <= limit - self.COOL_DELTA else None
        self._emergency = (self._emergency or now) if temp >= self.EMERGENCY_C else None
        since = now - self._last
        urgent = (self._emergency is not None and now - self._emergency >= self.EMERGENCY_HOLD_S
                  and since >= self.EMERGENCY_EVERY_S)
        gradual = self._hot is not None and now - self._hot >= interval and since >= interval
        current = base if self.cap is None else min(base, self.cap)
        if urgent or gradual:
            new = max(self.FLOOR_W, current - self.STEP_W)
            if new < current:
                self.cap, self._last = new, now
                self.event("heat_cap", watts=new, temp=temp)
        elif self.cap is not None and self._cool is not None and now - self._cool >= interval and since >= interval:
            self._last = now
            if self.cap + self.STEP_W >= base:
                self.clear()
            else:
                self.cap += self.STEP_W
        return self.cap
