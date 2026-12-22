"""A pretend Legion Go: a fan chip with physics, and a /sys tree in a temp folder."""

import os

from steamy import hw

WMI = "/sys/class/firmware-attributes/lenovo-wmi-other-0/attributes"
MOST = {"ppt_pl1_spl": 30, "ppt_pl2_sppt": 35, "ppt_pl3_fppt": 41}
FIRMWARE = [5, 5, 5, 10, 30, 55, 70, 85, 100, 115]


class FakeEC:
    """`chip_step` is the step (0-9) the chip's own sensor points at. `ignores` makes
    it accept writes and roar anyway, like the loud unit."""

    def __init__(self, chip_step=1, ignores=None, rpm=3000):
        self.chip_step, self.ignores = chip_step, ignores
        self._rpm = float(rpm)
        self._switch, self._table = 0, list(FIRMWARE)
        self.writable = True
        self.override = False
        self.stuck = False           # no command moves the fan at all
        self.override_returns = False
        self.firmware_loud = lambda: False   # firmware roars, table works
        self.system = "awake"
        self.error = None
        self.ops = []

    def step(self, seconds=1):
        table = self._table if self._switch else FIRMWARE
        target = self.ignores if self.ignores is not None else table[self.chip_step] * 75
        if not self._switch and self.firmware_loud():
            target = 7284
        if self.override:
            target = 8200
        if self.stuck:
            target = 7284
        delta = max(-500 * seconds, min(900 * seconds, target - self._rpm))
        self._rpm += delta

    def available(self):
        return True

    def full_speed(self):
        return self.override

    def set_full_speed(self, on):
        self.ops.append(("full_speed", on))
        self.override = on or self.override_returns
        return True

    def chip_temps(self):
        return {"CPTS": 39}

    def chip_state(self):
        return {"LSSM": 3}

    def system_state(self):
        return self.system

    def snapshot(self):
        return {**dict.fromkeys(hw.SNAPSHOT, 0), hw.SWITCH: self._switch, hw.FULL_SPEED: int(self.override),
                hw.SYSTEM_STATE: 1 if self.system == "awake" else 2, **{hw.TABLE + i: v for i, v in enumerate(self._table)}}

    def switch(self):
        return self._switch

    def set_switch(self, on):
        self.ops.append(("switch", int(on)))
        if self.writable:
            self._switch = int(on)
        return self.writable

    def table(self):
        return list(self._table)

    def set_table(self, t):
        self.ops.append(("table", list(t)))
        if self.writable:
            self._table = list(t)
        return self.writable

    def rpm(self):
        return round(self._rpm)


def put(root, path, value):
    full = str(root) + path
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as f:
        f.write(str(value))


class FakeSys(hw.Sys):
    """Adds the few kernel behaviours that plain files do not have."""

    def __init__(self, root):
        super().__init__(str(root))
        self.writes = []

    def write(self, path, value):
        self.writes.append((path, str(value)))
        if path.endswith("charge_types"):
            value = " ".join(f"[{t}]" if t == value else t for t in ("Standard", "Long_Life"))
        if path.endswith("pp_od_clk_voltage"):
            return True
        return super().write(path, value)


def legion_go(root, mode="balanced", product="83E1"):
    put(root, "/sys/class/dmi/id/product_name", product)
    put(root, "/sys/class/dmi/id/bios_version", "TEST")
    put(root, "/etc/os-release", 'NAME="SteamOS"\nVERSION_ID="3.9.10"\n')
    put(root, "/proc/sys/kernel/random/boot_id", "boot-1")
    put(root, "/sys/class/platform-profile/platform-profile-0/name", "lenovo-wmi-gamezone")
    put(root, "/sys/class/platform-profile/platform-profile-0/profile", mode)
    put(root, "/sys/class/platform-profile/platform-profile-0/choices", "low-power balanced performance custom")
    for rail, hi in MOST.items():
        for k, v in (("current", 20), ("min", 5), ("max", hi)):
            put(root, f"{WMI}/{rail}/{k}_value", v)
    gpu = "/sys/class/drm/card0/device"
    put(root, f"{gpu}/power_dpm_force_performance_level", "auto")
    put(root, f"{gpu}/pp_od_clk_voltage", "OD_SCLK:\n0:        800Mhz\n1:       2700Mhz\nOD_RANGE:\nSCLK:     800Mhz       2700Mhz")
    cpu = "/sys/devices/system/cpu"
    put(root, f"{cpu}/smt/control", "on")
    put(root, f"{cpu}/cpufreq/boost", "1")
    for n in (0, 1):
        f = f"{cpu}/cpu{n}/cpufreq"
        put(root, f"{f}/scaling_governor", "powersave")
        put(root, f"{f}/scaling_available_governors", "performance powersave")
        put(root, f"{f}/energy_performance_preference", "balance_performance")
        put(root, f"{f}/energy_performance_available_preferences", "performance balance_performance balance_power power")
    put(root, "/sys/class/power_supply/BATT/charge_types", "[Standard] Long_Life")
    put(root, "/sys/class/power_supply/ACAD/online", "0")
    for i, (name, temp) in enumerate((("k10temp", 40000), ("amdgpu", 38000), ("acpitz", 35000))):
        put(root, f"/sys/class/hwmon/hwmon{i}/name", name)
        put(root, f"/sys/class/hwmon/hwmon{i}/temp1_input", temp)
    return FakeSys(root)
