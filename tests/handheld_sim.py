"""Pretend handhelds: a /sys tree in a temp folder that answers like SteamOS 3.9's kernel.

    k = Kernel(tmp_path, "RC72LA")              # any code from CODES
    s = k.attach(hw.Sys(str(tmp_path)))         # the app's own Sys, with kernel behaviour on write
    ...run the app against s...
    k.plug(True); k.wake()                      # things that happen to a device
    k.log                                        # every write: (path, value, "ok" or the error name)

What it copies from the kernel source, because plain files hide these mistakes:
- a file that does not exist cannot be created, a read-only one cannot be written
- Lenovo, Zotac, Claw EX: watts are refused (EBUSY) unless the profile is "custom"
- Lenovo keeps separate watts for each mode, and the files show those of the mode in use
  (the driver also knows BIOS versions with one set for all modes: Kernel(..., one_memory=True))
- watts outside min and max are refused (EINVAL), and on the ROG Ally the limits move with the charger
- Legion Go 2 (seen on a real 83N0): `custom` takes each watts value once after it was selected. Another number
  later is dropped without an error, so the app has to read back, select another mode and `custom` again
- Lenovo: after the charger changes, the chip runs Lenovo's own watts while the files still show ours
- a controller has a battery of its own (scope Device), and a USB port says online = 1 without a charger
- ROG Ally: the watts files show what was last asked for, one memory for battery and one for charger, not
  what the chip does. `k.chip` is what the chip does. A profile change, the charger and a wake-up set it back
  to the profile's own watts (the last two: Handheld Daemon writes everything again then, so we assume it)
- ROG Ally: changing the profile switches both fan curves off; so does writing one curve point
  (for that fan), and so does "2" or "3" on either fan
- ROG Ally: above the last temperature of an own fan curve the fan runs at full speed (measured on an Ally X)
- ROG Ally: k.feature() is the controller's own command for lights, which has no blue trap. After sleep the driver
  shows its stored color again
- ROG Ally lights take four packed numbers, and current kernels cut each one at 255 (= only blue)
- ROG Ally: Kernel(..., older=True) is Linux 7.2.7 or older, where vibration_intensity takes 64 at most (newer: 100)
- Zotac Zone: colors are packed and cut like the ROG Ally's, and each color or brightness goes into permanent memory
- Claw and OneXPlayer lights wait 50 ms after a write and start again at the next one, so fast writing shows nothing
- OneXPlayer: a color is only shown while `effect` is monocolor (the OneXPlayer 3 switches to it by itself)
- Legion lights take nothing useful before `profile` was written. After the controllers restart (k.pads_restart())
  that is so again: `profile` cannot be read, writes are accepted and read back right, and nothing shows
- Legion Go S: writing "dynamic" into the lights' `mode` takes nothing and answers 0 (a driver fault in Linux 7.2 and
  7.3), and Python's f.write() then tries for ever. "dynamic" is the Windows sync, so a device can start with it
- Legion Go family: the color it starts with (36 34 153) is above the limit newer kernels set (100)
- Legion Go 2: k.charge_conflict() makes charge_types unreadable, while writing it still works
- Xbox Ally (RC73YA): it has watts files that take values and do nothing. SteamOS uses power1_cap there
- Xbox Ally X20 (RC74XA): Kernel(..., watts="ignored") is the one where a careful owner measured that no written watts
  count, only the profile does (another owner says that they do count, so both are played). watts="unreadable" is
  SteamOS 3.9.5: the watts files are there and every read fails with ENODEV. Works for any model with such files, and
  watts="missing" leaves them out, as older kernels do
- Xbox Ally X20: the driver's own way to show a still color leaves the right ring dark, k.feature() lights both
- ROG Ally: `0` as the charge limit is about 80 %, only 100 is no limit (SteamOS writes 0 for "no limit")
- Claw A8 (MS-1T8K): starts with watts files at 0 and a mode the driver has no name for. In SteamOS 3.9.10's source
  reading `profile` then fails (EINVAL) until a mode is chosen; an owner saw "custom", not in its choices (older=True)
- Claw A8 and 8 EX AI+: the watts files repeat what was asked and the chip keeps its own (owners' reports)
- Go S and Go 2: k.battery(15) makes Lenovo hold 15 watts at most, what others write is dropped (owners' reports)
- Go S: k.slow_reads counts reads in the app's main loop of files that can take seconds there
- After a sleep with processor boost off, switching it on is not enough, see k.slow_cores (measured on two ROG models)
- Claw: fan speeds are kept in whole percent, so a file reads back up to 3 less than what was written (128 reads 127)
- Claw: one switch for both fan curves, and "2" puts the factory points back
- Steam Deck: Valve's fan program writes over the fan target while it runs
- Steam Deck: after 44 seconds or more of sleep on the charger with a full enough battery the fan stays dead
  (k.full_enough(); k.wake(60)), whatever is written, until a short sleep (k.wake(10))
NOT copied: anything about noise, heat or real watts. Limits marked assumed in devices.json are guesses.
"""

import errno
import glob
import inspect
import os
import shutil
import threading
import time

ASUS = "ASUSTeK COMPUTER INC."
MSI = "Micro-Star International Co., Ltd."
CODES = ("Jupiter", "Galileo", "83E1", "83N0", "83N1", "83L3", "83N6", "83Q2", "83Q3", "RC71L", "RC72LA", "RC73XA",
         "RC74XA", "RC73YA", "MS-1T41", "MS-1T42", "MS-1T52", "MS-1T8K", "MS-1T91", "G0A1W", "G1618-04",
         "OXP-APEX", "OXP-3", "UNKNOWN")
FW = "/sys/class/firmware-attributes"
PP = "/sys/class/platform-profile/platform-profile-0"
RAILS = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")
SLOW = ("charge_types", "current_value", "min_value", "max_value")      # took owners of a Go S up to 12 seconds
_ALLY = {"ac": ((7, 30), (15, 43), (15, 53)), "dc": ((7, 25), (15, 30), (15, 35))}
ASUS_LIMITS = {"RC71L": _ALLY, "RC72LA": _ALLY,
               "RC73XA": {"ac": ((7, 35), (14, 45), (19, 55)), "dc": ((7, 35), (13, 45), (19, 55))},
               "RC74XA": {"ac": ((7, 35), (13, 45), (19, 55)), "dc": ((7, 35), (13, 45), (19, 55))}}
# What each profile means in watts, noted by Handheld Daemon from real devices: (low-power, balanced, performance)
# With the charger the driver has no default of its own and shows the maximum. Without: from its source.
ASUS_DEFAULT = {"RC71L": (15, 20, 25), "RC72LA": (17, 24, 30), "RC73XA": (17, 21, 26), "RC74XA": (17, 21, 26)}
ALLY_STOCK = {"dc": ((10, 14, 17), (15, 20, 25), (25, 30, 35)), "ac": ((10, 14, 17), (15, 20, 25), (30, 43, 53))}
MSI_LIMITS = {"MS-1T41": ((8, 43), (9, 45)), "MS-1T42": ((8, 30), (9, 37)), "MS-1T52": ((8, 30), (9, 37)),
              "MS-1T8K": ((7, 35), (9, 40), (10, 48)), "MS-1T91": ((8, 35), (9, 45))}
LENOVO_MAX = {"83E1": (30, 35, 41), "83N": (35, 37, 45), "go_s": (40, 43, 53)}      # 83N0: measured, go_s: assumed
# Watts of Lenovo's modes, plugged in. On battery the middle number is the same as the first one.
# 83N0 measured by the maker of Legion Go 2 Companion, 83E1 and Go S read from the BIOS by the same person.
LENOVO_STOCK = {"83E1": ((8, 15, 20), (15, 25, 30), (20, 32, 35)), "83N": ((8, 15, 20), (16, 25, 30), (20, 32, 35)),
                "go_s": ((10, 15, 20), (15, 25, 30), (30, 35, 40))}


class Kernel:
    def __init__(self, root, code, plugged=False, lights_cut=True, boot="boot-1", one_memory=False, watts="work", without=(), older=False, bazzite=False):
        self.root, self.code, self.lights_cut = str(root), code, lights_cut
        self.one_memory = one_memory      # Lenovo: some BIOS versions have one set of watts for all modes
        self.watts = watts                # "work", "ignored", "unreadable" or "missing"
        self.older = older                # ROG Ally: Linux 7.2.7 or older (SteamOS before about 3.9.8). Claw A8: names an unknown mode "custom"
        self.bazzite = bazzite            # the names and rules of Bazzite's kernel (7.3.9-ogc2, read Dec 22, 2026) where they differ
        if bazzite:
            self.lights_cut = False
        self.log, self.readonly, self.unreadable = [], set(), set()
        self.lights_deaf = self.low = False
        self.one_at_a_time = threading.RLock()
        self.rings = {"by": "files", "level": 3, "next": None, "color": (0, 0, 0), "mode": 0}      # ROG Ally: what the controller shows
        self.slow_cores = set()
        self.slept = 0                    # seconds asleep so far: the clock that counts sleep is ahead by this much
        self.slow_reads = {}              # files that can take seconds, read in the app's main loop
        self.services = {}
        self.watts_of = {}
        self.kind = ""
        self.chip = None
        self.led_at = self.led_since = 0.0
        self.saved = 0
        self.patient = False
        self.vibration = None             # ROG Ally: sent straight to the controller, the file does not show it
        self.felt = [100, 100]            # ROG Ally: how strong it really vibrates. After a sleep 100 again, and the file does not notice
        self.stuck = False                # ROG Ally: slow after a sleep, see wake()
        self.roars = False                # ROG Xbox Ally X: the fan wakes up at full speed, see wake()
        self.led_notes = []
        self.maker = ("valve" if code in ("Jupiter", "Galileo") else "lenovo" if code.startswith("83") else
                      "asus" if code.startswith("RC") else "msi" if code.startswith("MS-") else
                      "zotac" if code == "G0A1W" else "gpd" if code == "G1618-04" else
                      "oxp" if code.startswith("OXP") else "other")
        self.plugged = plugged
        self._common(boot)
        getattr(self, "_" + self.maker)()
        for part in without:
            for f in self._part(part):
                (shutil.rmtree if os.path.isdir(f) and not os.path.islink(f) else os.remove)(f)
        if watts == "missing" and hasattr(self, "attrs"):
            shutil.rmtree(self.root + os.path.dirname(self.attrs))
        elif watts == "unreadable" and hasattr(self, "attrs"):
            self.unreadable |= {f"{self.attrs}/{r}/{k}_value" for r in RAILS for k in ("current", "default", "min", "max")}

    # ------------------------------------------------------------ building
    def put(self, path, value, ro=False):
        full = self.root + path
        os.makedirs(os.path.dirname(full), exist_ok=True)
        half = f"{self.root}/half-written-{threading.get_ident()}"     # a real driver never shows an empty moment
        with open(half, "w") as f:
            f.write(str(value))
        os.replace(half, os.path.realpath(full))
        if ro:
            self.readonly.add(path)

    def get(self, path):
        try:
            with open(self.root + path) as f:
                return f.read().strip()
        except OSError:
            return None

    def _hwmon(self, name, **files):
        n = len(glob.glob(self.root + "/sys/class/hwmon/hwmon*"))
        base = f"/sys/class/hwmon/hwmon{n}"
        self.put(f"{base}/name", name, ro=True)
        for k, v in files.items():
            self.put(f"{base}/{k}", v, ro=k.endswith("_input") or k.endswith(("_min", "_max", "_label", "_fault")))
        return base

    def _common(self, boot):
        x20 = self.code == "RC74XA"
        vendor = {"valve": "Valve", "lenovo": "LENOVO", "asus": ASUS, "msi": MSI, "zotac": "ZOTAC", "gpd": "GPD",
                  "oxp": "ONE-NETBOOK", "other": "Example Maker"}[self.maker]
        product = {"valve": self.code, "lenovo": self.code, "asus": f"ROG {self.code}_{self.code}", "msi": "Claw",
                   "zotac": "ZOTAC GAMING ZONE", "gpd": "G1618-04", "other": "Example Handheld",
                   "oxp": "ONEXPLAYER 3" if self.code == "OXP-3" else "ONEXPLAYER APEX"}[self.maker]
        board = "LNVNB161216" if self.maker == "lenovo" else product if self.maker == "oxp" else self.code
        if x20:
            vendor, product = "ASUS", "ROG XBOX Ally X RC74XA"
        for k, v in (("sys_vendor", vendor), ("product_name", product), ("board_name", board), ("bios_version", "TEST"),
                     ("product_serial", "SECRET-SERIAL"), ("board_serial", "SECRET-BOARD"), ("product_uuid", "SECRET-UUID")):
            self.put(f"/sys/class/dmi/id/{k}", v, ro=True)
        self.put("/etc/os-release", 'NAME="Bazzite"\nID=bazzite\nVERSION_ID=45\n' if self.bazzite else 'NAME="SteamOS"\nVERSION_ID="3.9.10"\n')
        self.put("/proc/sys/kernel/random/boot_id", boot, ro=True)
        self.bat = "/sys/class/power_supply/" + ("BATT" if self.code == "83E1" else "BAT1" if self.maker == "valve" else "BAT0")
        for k, v in (("type", "Battery"), ("capacity", 60), ("status", "Discharging"), ("serial_number", "SECRET-BATTERY")):
            self.put(f"{self.bat}/{k}", v, ro=True)
        full = 74 if x20 or self.code in ("83N0", "83N1", "RC72LA", "RC73XA") else 50        # watt-hours, rough
        self.full_wh = full
        flow = (("voltage_now", 7_700_000), ("current_now", 1_560_000), ("charge_now", int(full * 0.6 / 7.7 * 1e6))) if self.maker == "valve" else \
            (("voltage_now", 15_400_000), ("power_now", 12_000_000), ("energy_now", int(full * 0.6 * 1e6)))      # the Deck counts in amperes
        for k, v in flow:
            self.put(f"{self.bat}/{k}", v, ro=True)
        self.ac = "/sys/class/power_supply/" + {"asus": "AC0", "lenovo": "ACAD"}.get(self.maker, "ACAD")
        self.put(f"{self.ac}/type", "Mains", ro=True)
        self.put(f"{self.ac}/online", int(self.plugged), ro=True)
        for supply, facts in (("hid-SECRET-PAD-battery", (("type", "Battery"), ("scope", "Device"), ("capacity", 7), ("status", "Discharging"))),
                              ("ucsi-source-psy-USBC000:001", (("type", "USB"), ("scope", "Device"), ("online", 1)))):
            for k, v in facts:
                self.put(f"/sys/class/power_supply/{supply}/{k}", v, ro=True)
        self._hwmon("hid_SECRET_PAD_battery", temp1_input=30000)
        intel = self.maker == "msi" and self.code != "MS-1T8K"
        self._hwmon("coretemp" if intel else "k10temp", temp1_input=52000)
        gpu = {} if intel else {"temp1_input": 50000, "power1_average": 9000000}
        if self.maker == "valve" or self.code == "RC73YA":
            top = 15 if self.maker == "valve" else 20
            gpu.update(power1_cap=top * 10**6, power1_cap_min=0, power1_cap_max=top * 10**6, power1_label="slowPPT")
            if self.maker == "valve":
                gpu.update(power2_cap=top * 10**6, power2_cap_min=0, power2_cap_max=top * 10**6, power2_label="fastPPT")
        self.gpu = self._hwmon("xe" if intel else "amdgpu", **gpu)
        if not intel:
            card = "/sys/class/drm/card0/device"
            low, high = (200, 1600) if self.maker == "valve" else (800, 2700)
            self.put(f"{card}/power_dpm_force_performance_level", "auto")
            self.put(f"{card}/pp_od_clk_voltage", f"OD_SCLK:\n0:        {low}Mhz\n1:       {high}Mhz\nOD_RANGE:\n"
                                                  f"SCLK:     {low}Mhz       {high}Mhz")
        cpu = "/sys/devices/system/cpu"
        self.put(f"{cpu}/smt/control", "on")
        if not intel:
            self.put(f"{cpu}/cpufreq/boost", "1")
        for n in (0, 1):
            f = f"{cpu}/cpufreq/policy{n}"
            os.makedirs(self.root + f"{cpu}/cpu{n}")
            os.symlink(self.root + f, self.root + f"{cpu}/cpu{n}/cpufreq")
            if not intel:
                self.put(f"{f}/boost", "1")
            cooler = f"/sys/class/thermal/cooling_device{n}"
            self.put(f"{cooler}/type", "Processor", ro=True)
            self.put(f"{cooler}/cur_state", "0")
            self.put(f"{cooler}/max_state", "10", ro=True)
        self.put("/sys/class/thermal/cooling_device2/type", "Fan", ro=True)
        self.put("/sys/class/thermal/cooling_device2/cur_state", "0")
        for n in (0, 1):
            f = f"{cpu}/cpufreq/policy{n}"
            self.put(f"{f}/scaling_governor", "powersave")
            self.put(f"{f}/scaling_available_governors", "performance powersave", ro=True)
            self.put(f"{f}/energy_performance_preference", "balance_performance")
            self.put(f"{f}/energy_performance_available_preferences",
                     "performance balance_performance balance_power power", ro=True)

    def _part(self, part):
        """The files of one part of the device. Older kernels and other systems lack some of them."""
        found = {"fan": [getattr(self, "fan", "/none")], "light": [getattr(self, "led", "/none").rsplit("_", 1)[0] + "*"], "profile": [os.path.dirname(PP)],
                 "gpu": ["/sys/class/drm"], "boost": ["/sys/devices/system/cpu/cpufreq/boost", "/sys/devices/system/cpu/cpufreq/policy*/boost"],
                 "charge": [f"{self.bat}/charge_*", f"{getattr(self, 'fan', '/none')}/max_battery*"], "battery": [self.bat],
                 "charger": [self.ac], "coolers": ["/sys/class/thermal"], "sensors": ["/sys/class/hwmon/*/temp*", "/sys/class/hwmon/*/power1_a*"],
                 "governor": ["/sys/devices/system/cpu/cpufreq/policy*/scaling_*", "/sys/devices/system/cpu/cpufreq/policy*/energy*"]}
        return [f for pattern in found[part] for f in glob.glob(self.root + pattern)]

    def _profile(self, name, choices, now="balanced"):
        self.put(f"{PP}/name", name, ro=True)
        self.put(f"{PP}/choices", choices, ro=True)
        self.put(f"{PP}/profile", now)

    def _rails(self, folder, limits, extra=()):
        self.attrs = f"{FW}/{folder}/attributes"
        for rail, (lo, hi) in zip(RAILS, limits):
            for k, v, ro in (("current_value", min(hi, max(lo, 15)), False), ("min_value", lo, True), ("max_value", hi, True),
                             ("type", "integer", True), *extra):
                self.put(f"{self.attrs}/{rail}/{k}", v, ro=ro)

    def _led(self, name, index, value, top, **more):
        self.led = f"/sys/class/leds/{name}"
        self.put(f"{self.led}/multi_index", index, ro=True)
        self.put(f"{self.led}/multi_intensity", value)
        self.put(f"{self.led}/multi_max_intensity", " ".join([str(top)] * len(index.split())), ro=True)
        self.put(f"{self.led}/max_brightness", top, ro=True)
        self.put(f"{self.led}/brightness", top // 2)
        for k, v in more.items():
            self.put(f"{self.led}/{k.replace('__', '/')}", v, ro=k.endswith(("_index", "_range")))

    def _usb(self, vendor, product, **attrs):
        """The controller's USB and HID entries. `attrs`: file name, with __ for a folder."""
        hid = f"/sys/bus/hid/devices/0003:{vendor.upper()}:{product.upper()}.0003"
        for k, v in attrs.items():
            self.put(f"{hid}/{k.replace('__', '/')}", v, ro=k.endswith(("_index", "_range", "_options", "_version")))
        self.put(f"{hid}/uevent", f"HID_ID=0003:0000{vendor.upper()}:0000{product.upper()}\nHID_UNIQ=SECRET-UNIQ", ro=True)
        for k, v in (("idVendor", vendor), ("idProduct", product), ("busnum", 1), ("devnum", 5), ("serial", "SECRET-USB")):
            self.put(f"/sys/bus/usb/devices/1-3/{k}", v, ro=True)
        return hid

    def _valve(self):
        self.fan = self._hwmon("steamdeck_hwmon", fan1_input=2400, fan1_target=0, fan1_fault=0,
                               max_battery_charge_level=100)
        self.services["jupiter-fan-control.service"] = True
        self.put("/sys/class/leds/status:white/brightness", 50)
        self.put("/sys/class/leds/status:white/max_brightness", 100, ro=True)

    def _lenovo(self):
        self._profile("lenovo-wmi-gamezone", "low-power balanced performance custom")
        go_s = self.code in ("83L3", "83N6", "83Q2", "83Q3")
        tops = LENOVO_MAX["go_s" if go_s else "83E1" if self.code == "83E1" else "83N"]
        self._rails("lenovo-wmi-other-0", [(5, t) for t in tops])
        for rail, v in zip(RAILS, (25, 30, 35)):      # the driver has this file; what it says on a real one is not known
            self.put(f"{self.attrs}/{rail}/default_value", v, ro=True)
        self.kind = "go_s" if go_s else self.code if self.code == "83E1" else "83N"
        self.taken = set()
        self._other_watts("balanced")
        # Go S: also fast charging. On one of them the owner has it on, and it must be on again when an app lets go.
        self.put(f"{self.bat}/charge_types", "[Fast] Standard Long_Life" if self.code == "83Q2" else
                 "Fast [Standard] Long_Life" if go_s else "[Standard] Long_Life")
        self._led("go_s:rgb:joystick_rings" if go_s else "go:rgb:joystick_rings", "red green blue", "36 34 153", 100,
                  enabled="true", mode="dynamic", profile="1", effect="rainbow", speed="50",
                  effect_index="monocolor breathe chroma rainbow", speed_range="0-100")
        if go_s:
            self._usb("1a86", "e310", touchpad__enabled="true", os_mode="linux", gamepad__poll_rate="500")
        else:
            self._usb("17ef", "61eb", rumble_intensity="medium", left_handle__rumble_mode="standard",
                      right_handle__rumble_mode="standard", touchpad__enabled="true", touchpad__vibration_enabled="true",
                      left_handle__auto_sleep_time="10", right_handle__auto_sleep_time="10")

    def _asus(self):
        self._profile("asus-wmi", "quiet balanced performance" if self.bazzite else "low-power balanced performance")
        self.put(f"{self.bat}/charge_control_end_threshold", 100)
        if self.code in ASUS_LIMITS:
            self._rails("asus-armoury", ASUS_LIMITS[self.code]["ac" if self.plugged else "dc"])
            self.asked = {"dc": [str(v) for v in ASUS_DEFAULT[self.code]], "ac": [str(hi) for _, hi in ASUS_LIMITS[self.code]["ac"]]}
            self._asus_files("ac" if self.plugged else "dc")
            self._stock()
        else:
            self._rails("asus-armoury", ((7, 20), (13, 25), (15, 30)))
            self.put(f"{FW}/asus-armoury/attributes/mcu_powersave/current_value", 0)
        self._hwmon("asus", fan1_input=2600, fan2_input=2500, pwm1_enable=2)
        points = {}
        for fan in (1, 2):
            points[f"pwm{fan}_enable"] = 2
            for p, (t, v) in enumerate(zip((40, 45, 55, 63, 68, 74, 74, 74), (10, 20, 66, 86, 132, 188, 188, 188)), 1):
                points[f"pwm{fan}_auto_point{p}_temp"], points[f"pwm{fan}_auto_point{p}_pwm"] = t, v
        self.fan = self._hwmon("asus_custom_fan_curve", **points)
        self.factory = dict(points)
        self._led("ally:rgb:joystick_rings", "rgb rgb rgb rgb", "0 0 0 0", 255, sleep_animation="0", sleep_animation_index="0 1")
        self._usb("0b05", "1abe" if self.code == "RC71L" else "1b4c", btn_m1__remap="KB_M1", btn_m2__remap="KB_M2",
                  vibration_intensity="100 100", gamepad_mode="1", mcu_version="0")
        self._raw_node()

    def _asus_files(self, which):
        for n, (rail, (lo, hi)) in enumerate(zip(RAILS, ASUS_LIMITS[self.code][which])):
            for k, v in (("min", lo), ("max", hi), ("default", hi if which == "ac" else ASUS_DEFAULT[self.code][n])):
                self.put(f"{self.attrs}/{rail}/{k}_value", v, ro=True)
            self.put(f"{self.attrs}/{rail}/current_value", self.asked[which][n])

    def _raw_node(self):
        """The ROG Ally's controller also takes commands directly, see feature()."""
        hid = os.path.dirname(glob.glob(self.root + "/sys/bus/hid/devices/*/vibration_intensity")[0])
        self.raw = "/dev/hidraw3"
        self.put(self.raw, "")
        for d in (hid + "/hidraw/hidraw3", self.root + "/sys/class/hidraw", self.root + "/sys/module/hid_asus_ally/drivers/hid:asus_rog_ally"):
            os.makedirs(d, exist_ok=True)
        with open(hid + "/hidraw/hidraw3/dev", "w") as f:
            f.write("240:3")
        with open(hid + "/report_descriptor", "wb") as f:
            f.write(bytes([0x06, 0x31, 0xFF, 0x09, 0x80, 0xA1, 0x01, 0x85, 0x5A, 0x09, 0x01, 0x95, 0x3F, 0xB1, 0x00, 0xC0]))
        os.makedirs(self.root + "/sys/class/hidraw/hidraw3")
        os.symlink(hid, self.root + "/sys/class/hidraw/hidraw3/device")
        os.symlink(hid, self.root + "/sys/module/hid_asus_ally/drivers/hid:asus_rog_ally/" + os.path.basename(hid))

    def feature(self, data):
        """A feature report to the ROG Ally's controller, as measured by the maker of Decky Ally Companion."""
        d, r = bytes(data), self.rings
        if len(d) != 64 or d[0] != 0x5A:
            self.led_notes.append(f"light: a report of {len(d)} bytes starting with {d[:1].hex()}, the controller takes 64 starting with 5a")
        elif d[1:4] == bytes([0xBA, 0xC5, 0xC4]):
            r["level"] = d[4]
        elif d[1:4] == bytes([0xD1, 0x06, 0x02]):       # vibration, 0 to 100 on every version (Armoury Tweaks)
            if max(d[4:6]) > 100:
                self.led_notes.append(f"vibration: {d[4]} {d[5]} sent directly, 100 is the most")
            self.vibration = tuple(d[4:6])
            self.felt = list(d[4:6])
        elif d[1] == 0xB3:
            r["next"] = (d[3], tuple(d[4:7]))
        elif d[1] in (0xB4, 0xB5) and r["next"]:
            (r["mode"], r["color"]), r["by"] = r["next"], "command"
        elif d[1:4] == bytes([0xD1, 0x08, 0x0C]):
            r["mode"], r["color"], r["by"] = 0, tuple(d[4:7]), "command"
            self._x20_half(any(r["color"]))

    def _x20_half(self, lit):
        if self.code == "RC74XA" and lit:
            self.led_notes.append("light: a still color sent the driver's way, the right ring of the X20 stays dark")

    def _msi(self):
        self._profile("msi-wmi-platform", "low-power balanced balanced-performance performance" +
                      (" custom" if self.code == "MS-1T91" else ""))
        self._rails("msi-wmi-platform", MSI_LIMITS[self.code])
        if self.code == "MS-1T8K":
            self.put(f"{PP}/profile", "custom")
            if not self.older:
                self.unreadable.add(f"{PP}/profile")
            for r in RAILS:
                self.put(f"{self.attrs}/{r}/current_value", 0)
        self.chip = {"MS-1T8K": [20, 20, 20], "MS-1T91": [17, 17]}.get(self.code)      # whatever is asked
        self.put(f"{self.bat}/charge_control_end_threshold", 100)
        points = {"fan1_input": 2500, "fan2_input": 2500}
        for fan in (1, 2):
            points[f"pwm{fan}_enable"] = 2
            for p, (t, v) in enumerate(zip((0, 50, 60, 70, 80, 88), (0, 102, 124, 147, 170, 191)), 1):
                points[f"pwm{fan}_auto_point{p}_temp"], points[f"pwm{fan}_auto_point{p}_pwm"] = t, v
        self.fan = self._hwmon("msi_wmi_platform", **points)
        self.factory = dict(points)
        self._led("go:rgb:joystick_rings" if self.bazzite else "msi_claw:rgb:joystick_rings", "red green blue", "0 0 0", 100, enabled="true", effect="monocolor",
                  speed="10", effect_index="monocolor breathe chroma rainbow frostfire", speed_range="0-20")
        self._usb("0db0", "1901", button_m1="BTN_MODE", button_m2="BTN_MODE", button_mapping_options="BTN_MODE",
                  rumble_intensity_left="100", rumble_intensity_right="100", mkeys_function="macro",
                  **({"commit": ""} if self.bazzite else {}))      # there nothing is kept for good until 1 is written here

    def _zotac(self):
        self._profile("zotac_zone_platform", "low-power balanced performance custom")
        self._rails("zotac_zone_platform", ((8, 28),) * 3)
        self.fan = self._hwmon("zotac_platform", fan1_input=3000, pwm1=100, pwm1_enable=2)
        for zone in (0, 1):     # ten lights each, packed like the ROG Ally's and cut the same way
            self._led(f"zotac:rgb:spectra_zone_{zone}", " ".join(["rgb"] * 10), " ".join(["0"] * 10), 255,
                      rgb__effect="0", rgb__speed="1", rgb__brightness="2")

    def _gpd(self):
        self.fan = self._hwmon("gpdfan", fan1_input=3000, pwm1=100, pwm1_enable=2)

    def _oxp(self):
        if self.code == "OXP-APEX" or self.bazzite:      # the fan and battery driver (oxpec) of SteamOS 3.9.10 does not know the OneXPlayer 3
            self.fan = self._hwmon("oxp_ec", fan1_input=3000, pwm1=100, pwm1_enable=2)
            self.put(f"{self.bat}/charge_control_end_threshold", 100)
            self.put(f"{self.bat}/charge_behaviour", "[auto] inhibit-charge inhibit-charge-awake")
        if self.code == "OXP-3" and not self.bazzite:
            for extra in ("guide_button", "rear_logo"):
                self._led(f"oxp:rgb:{extra}", "red green blue", "255 255 255", 100, effect="monocolor", effect_index="monocolor breathing")
        self._led("go:rgb:joystick_rings" if self.bazzite else "oxp:rgb:joystick_rings", "red green blue", "36 34 153", 100, enabled="true", effect="aurora", speed="5",
                  effect_index="aurora birthday_cake flowing_light chroma_popping neon monocolor", speed_range="0-9",
                  enabled_index="false true")
        self.put(f"{self.led}/multi_max_intensity", "255 255 255", ro=True)
        self._usb("1a86", "fe00", gamepad_mode="xinput", rumble_intensity="5", rumble_intensity_range="0-5")

    def _other(self):
        pass

    # ------------------------------------------------------------ the kernel's side of a write
    def write(self, path, value):
        value = str(value).strip()
        with self.one_at_a_time:
            try:
                value = self._check(path, value)
            except OSError as e:
                self.log.append((path, value, errno.errorcode[e.errno]))
                raise
            self.log.append((path, value, "ok"))
            if value is not None:
                self.put(path, value)

    def _check(self, path, value):
        def no(code):
            raise OSError(code, os.strerror(code), path)

        folder, name = path.rsplit("/", 1)
        if self.get(path) is None:
            no(errno.ENOENT)
        if path in self.readonly:
            no(errno.EIO)
        if folder == getattr(self, "led", None) and name == "profile" and self.maker == "lenovo":
            self.lights_deaf = False
            self.unreadable.discard(path)
        if folder == getattr(self, "led", None) or folder.startswith("/sys/class/leds/zotac:") and not folder.endswith("/rgb"):
            self.rings["by"] = "files"
            self._led_timing(name)
        if path == f"{PP}/profile":
            if value not in (self.get(f"{PP}/choices") or "").split():
                no(errno.EINVAL)
            self.unreadable.discard(path)
            if self.maker == "lenovo":
                self._other_watts(value)
            if self.maker == "asus":
                self._curves_off()
                self.stuck = self.stuck and value == self.get(path)
                self._stock(value)
        elif name == "current_value" and any(r in folder for r in RAILS):
            if "custom" in (self.get(f"{PP}/choices") or "").split() and self.get(f"{PP}/profile") != "custom":
                no(errno.EBUSY)
            lo, hi = int(self.get(f"{folder}/min_value")), int(self.get(f"{folder}/max_value"))
            if not value.isdecimal() or not lo <= int(value) <= hi:
                no(errno.EINVAL)
            if self.low:
                return self.get(path)           # Lenovo keeps its own watts, and nobody says so
            if self.maker == "lenovo" and self.kind == "83N":
                if name in self.taken and folder in self.taken and value != self.get(path):
                    return self.get(path)       # dropped, and nobody says so
                self.taken |= {name, folder}
            if self.watts == "unreadable":
                no(errno.ENODEV)
            if self.stuck and value != self.get(path):
                self.stuck = False              # another number wakes it up, the same one does not
            if self.stuck:
                return value
            if self.chip and self.maker != "msi" and self.watts != "ignored":
                self.chip[RAILS.index(folder.rsplit("/", 1)[1])] = int(value)
        elif name in ("power1_cap", "power2_cap"):
            if not value.isdecimal() or not int(self.get(path + "_min")) <= int(value) <= int(self.get(path + "_max")):
                no(errno.EINVAL)
        elif path.endswith("/cpufreq/boost"):
            for policy in glob.glob(self.root + folder + "/policy*/boost"):
                self.put(policy[len(self.root):], value)
        elif name == "cur_state":
            if self.get(f"{folder}/type") == "Processor" and self.get("/sys/devices/system/cpu/cpufreq/boost") == "1":
                self.slow_cores.discard(folder)
        elif name == "charge_types":
            types = self.get(f"{folder}/{name}").replace("[", "").replace("]", "").split()
            if value not in types:
                no(errno.EINVAL)
            return " ".join(f"[{t}]" if t == value else t for t in types)
        elif name in ("charge_control_end_threshold", "max_battery_charge_level"):
            if not value.isdecimal() or int(value) > 100:
                no(errno.EINVAL)
        elif name == "fan1_target" and self.maker == "valve":
            if not value.isdecimal():
                no(errno.EINVAL)
            return min(7300, int(value))
        elif self.maker in ("asus", "msi") and folder == getattr(self, "fan", None) and name.startswith("pwm"):
            return self._curve(folder, name, value, no)
        elif name == "multi_intensity":
            parts = value.split()
            if len(parts) != len(self.get(f"{folder}/multi_index").split()) or not all(p.isdecimal() for p in parts):
                no(errno.EINVAL)
            tops = self.get(f"{folder}/multi_max_intensity").split()
            if self.code == "OXP-3" and folder == self.led:
                self.put(f"{folder}/effect", "monocolor")
            if self.maker == "asus" and not self.lights_cut:
                tops = [0xFFFFFF] * 4
            self._x20_half(any(int(p) for p in parts))
            return " ".join(str(min(int(v), int(t))) for v, t in zip(parts, tops))
        elif name == "vibration_intensity":
            parts = value.split()
            if len(parts) != 2 or not all(p.isdecimal() and int(p) <= (64 if self.older else 100) for p in parts):
                no(errno.EINVAL)
            self.felt = [int(p) for p in parts]
        elif name == "rumble_intensity" and self.maker == "oxp":
            if value not in "012345" or not value:
                no(errno.EINVAL)
        elif self.maker == "zotac" and folder.endswith("/rgb"):
            if value not in {"effect": ("0", "1", "2", "3", "4", "240"), "speed": ("0", "1", "2"), "brightness": tuple("01234")}[name]:
                no(errno.EINVAL)
            self._zotac_saves(name == "brightness")
        elif name == "brightness" and self.get(f"{folder}/max_brightness"):
            if not value.isdecimal():
                no(errno.EINVAL)
            return min(int(value), int(self.get(f"{folder}/max_brightness")))
        elif name == "effect" and value not in self.get(f"{folder}/effect_index").split():
            no(errno.EINVAL)
        elif name == "mode" and self.kind == "go_s" and folder == self.led and value == "dynamic":
            # A fault in the driver (Linux 7.2 to 7.3): it takes nothing and answers 0, so Python's f.write() tries
            # again for ever. Only os.write() comes back.
            if not self.patient:
                self.led_notes.append("light: mode \"dynamic\" was written on a Legion Go S, on the real one that write never ends")
            return self.get(path)
        elif name == "mode" and folder == getattr(self, "led", None) and value not in ("dynamic", "custom"):
            no(errno.EINVAL)
        elif name == "speed":
            lo, hi = self.get(f"{folder}/speed_range").split("-")
            if not value.isdecimal() or not int(lo) <= int(value) <= int(hi):
                no(errno.EINVAL)
        elif name == "pp_od_clk_voltage":
            if self.get(f"{folder}/power_dpm_force_performance_level") != "manual":
                no(errno.EINVAL)
            return None      # reading it back gives the table, not the command
        return value

    def _zotac_saves(self, saves):
        """Its driver has the controller keep each new color or brightness in permanent memory. Counts them."""
        self.saved += saves
        if self.saved == 100:
            self.led_notes.append("light: a hundred colors or more were written into the controller's permanent memory")

    def _led_timing(self, name):
        """Notes mistakes that a file does not show."""
        t = time.monotonic()
        if self.maker == "zotac":
            self._zotac_saves(True)
        if self.maker in ("msi", "oxp"):
            if t - self.led_at > 0.07:
                self.led_since = t
            self.led_at = t
            if t - self.led_since > 0.5:
                self.led_notes.append("light: written faster than every 70 ms for half a second, this device would show nothing")
        if self.maker == "lenovo":
            if name == "profile":
                self.led_since = t
            elif not self.led_since and name in ("multi_intensity", "brightness", "effect", "speed"):
                self.led_notes.append(f"light: {name} written before profile")

    def _other_watts(self, mode):
        """Lenovo has watts for each mode, and the files show those of the mode in use. `custom` keeps what was
        written, except on the Legion Go 2, where it starts from Lenovo's numbers each time."""
        self.taken = set()
        self.chip = self._lenovo_stock(mode)
        if self.one_memory:
            return
        was = self.get(f"{PP}/profile")
        if was == "custom" and self.kind != "83N":
            self.watts_of[was] = self.chip_or_files()
        if mode == "custom" and not self.low:
            self.chip = [int(v) for v in self.watts_of.get(mode, self.chip)]
        self._show_chip()

    def _show_chip(self):
        if self.watts != "missing":
            for r, v in zip(RAILS, self.chip):
                self.put(f"{self.attrs}/{r}/current_value", v)

    def chip_or_files(self):
        return [self.get(f"{self.attrs}/{r}/current_value") for r in RAILS]

    def _lenovo_stock(self, mode):
        a, b, c = LENOVO_STOCK[self.kind][{"low-power": 0, "performance": 2}.get(mode, 1)]
        if not self.plugged:
            a, b = (25, 25) if (self.kind, mode) == ("go_s", "performance") else (a, a)
        if self.low:
            a, b, c = min(a, 15), min(b, 15), min(c, 20)
        return [a, b, c]

    def _stock(self, mode=None):
        """The ROG Ally's chip goes by the profile, and the watts files do not notice."""
        if self.code in ASUS_LIMITS:
            mode = mode or self.get(f"{PP}/profile") or "balanced"
            self.chip = [5, 5, 5] if self.stuck else list(ALLY_STOCK["ac" if self.plugged else "dc"][{"balanced": 1, "performance": 2}.get(mode, 0)])

    def _turn(self, rpm):
        for f in glob.glob(self.root + "/sys/class/hwmon/hwmon*/fan[12]_input"):
            self.put(f[len(self.root):], rpm, ro=True)

    def _curves_off(self):
        for fan in (1, 2) if self.get(f"{self.fan}/name") else ():
            self.put(f"{self.fan}/pwm{fan}_enable", 2)

    def _curve(self, folder, name, value, no):
        if not value.isdecimal() or int(value) > 255:
            no(errno.EINVAL)
        fan = name[3]
        if name.endswith("_enable"):
            if value not in (("1", "2", "3") if self.maker == "asus" else ("1", "2")):
                no(errno.EINVAL)
            if value == "1" and self.bazzite and self.maker == "asus":
                points = [(int(self.get(f"{folder}/pwm{fan}_auto_point{p}_temp")), int(self.get(f"{folder}/pwm{fan}_auto_point{p}_pwm"))) for p in range(1, 9)]
                if any(b[0] < a[0] or b[1] < a[1] for a, b in zip(points, points[1:])):
                    no(errno.EINVAL)            # "fan curve: temperature decreases"
            if value == "1" and self.roars:
                self.roars = False
                self._turn(2300)
            if value != "1":
                if self.maker == "asus":
                    self._curves_off()
                for k, v in self.factory.items():
                    if value == "3" and k.startswith(f"pwm{fan}_auto") or self.maker == "msi" and "_auto" in k:
                        self.put(f"{folder}/{k}", v)
                value = "2"
            if self.maker == "msi":
                for i in (1, 2):
                    self.put(f"{folder}/pwm{i}_enable", value)
        elif self.maker == "asus":
            self.put(f"{folder}/pwm{fan}_enable", 2)
        elif name.endswith("_pwm"):
            return 255 * (100 * int(value) // 255) // 100       # kept in whole percent, both ways rounded down
        return value

    # ------------------------------------------------------------ things that happen
    def attach(self, app_sys):
        """Gives the app's own Sys object the kernel's behaviour on writes."""
        self.patient = "os.write" in inspect.getsource(getattr(app_sys, "write", self.write))      # a write that takes nothing does not hold it up
        def write(path, value):
            try:
                self.write(path, value)
                return True
            except OSError as e:
                app_sys.log(f"write {path}={value} failed: {e}")
                return False
        real = app_sys.read
        def read(path):
            if self.kind == "go_s" and path.endswith(SLOW) and threading.current_thread() is threading.main_thread():
                self.slow_reads[path] = self.slow_reads.get(path, 0) + 1
            return None if path in self.unreadable else real(path)
        app_sys.write, app_sys.read = write, read
        return app_sys

    def pads_restart(self):
        """The controllers were taken off and put back, or woke up: they forgot which light setting is in use."""
        self.lights_deaf = True
        self.unreadable.add(f"{self.led}/profile")

    def battery(self, percent):
        """At 20% or less Lenovo's BIOS holds 15 watts at most and drops what others write. Seen by owners on the
        Go S and the Go 2."""
        if self.get(f"{self.bat}/type"):
            self.put(f"{self.bat}/capacity", percent, ro=True)
        low = self.maker == "lenovo" and self.kind != "83E1" and percent <= 20 and not self.plugged
        if low != self.low:
            self.low = low
            self._other_watts(self.get(f"{PP}/profile"))

    def lights_gone(self, gone):
        """Ally X: some seconds after the start the controller drops out, and its files go away and come back."""
        here, there = self.root + self.led, self.root + "/gone-lights"
        with self.one_at_a_time:
            os.rename(*((here, there) if gone else (there, here)))

    def charge_conflict(self):
        self.unreadable.add(f"{self.bat}/charge_types")

    def plug(self, on):
        if self.code in ASUS_LIMITS:
            self.asked["ac" if self.plugged else "dc"] = self.chip_or_files()
        self.plugged = on
        self.put(f"{self.ac}/online", int(on), ro=True)
        self.put(f"{self.bat}/status", "Charging" if on else "Discharging", ro=True)
        if self.maker == "lenovo":
            self.chip = self._lenovo_stock(self.get(f"{PP}/profile"))
            if self.get(f"{PP}/profile") != "custom" and not self.one_memory:
                self._show_chip()
        if self.code in ASUS_LIMITS:
            which = "ac" if on else "dc"
            if self.watts != "missing":
                self._asus_files(which)
            self._stock()

    def wake(self, slept=60, stuck=False, roars=False):
        """After sleep: owners report that the Ally's chip forgets watts and curves while the files still show them.
        A Steam Deck that is plugged in with a full enough battery can wake up with a dead fan, see its sheet.
        Lenovo's firmware puts its own watts back (owners of the Go 2; assumed for the others).
        `stuck`: a ROG Ally whose charger came or went while it slept can stay at about 5 W. Writing the same choice again
        did not free it for one owner, SimpleDeckyTDP's way (the most, then the chosen number) did. The cure is a guess.
        `roars`: a ROG Xbox Ally X on Automatic wakes up with its fan at full speed until it is asked for a curve."""
        self.slept += slept
        self.felt = [100, 100]
        self.stuck = stuck and self.maker == "asus"
        self.roars = roars and self.maker == "asus" and self.get(f"{self.fan}/pwm1_enable") != "1"
        if self.roars:
            self._turn(6800)
        if self.get("/sys/devices/system/cpu/cpufreq/boost") == "0" and self.get("/sys/class/thermal/cooling_device0/type"):
            self.slow_cores = {f"/sys/class/thermal/cooling_device{n}" for n in (0, 1)}
        self.rings["by"] = "files"            # the driver sends its own stored color
        self._stock()
        if self.maker == "lenovo":
            self.chip = self._lenovo_stock(self.get(f"{PP}/profile"))
        if self.maker == "valve":
            if slept >= 44 and self.get(f"{self.bat}/status") == "Not charging":
                self._deck_fan(False)
            elif slept < 20:
                self._deck_fan(True)

    def play(self):
        """A demanding game: the processor uses all the watts that it may."""
        if self.chip and self.get(f"{self.gpu}/power1_average"):
            self.put(f"{self.gpu}/power1_average", self.chip[0] * 10**6)

    def heat(self, temp, floor=0, stuck=None, hotter=0):
        """The processor gets this warm, and the fans of a ROG Ally or a Claw follow their curve, own or factory.
        `floor`: with an own curve never slower than this percent (measured on an Xbox Ally X: 50).
        `stuck`: this many turns a minute, whatever is asked. `hotter`: the fan's own sensor shows this much more."""
        for chip in glob.glob(self.root + "/sys/class/hwmon/hwmon*/name"):
            folder = os.path.dirname(chip)[len(self.root):]
            if self.get(f"{folder}/name") in ("k10temp", "coretemp", "amdgpu") and self.get(f"{folder}/temp1_input"):
                self.put(f"{folder}/temp1_input", temp * 1000, ro=True)
        if not hasattr(self, "factory"):
            return
        percent = 0
        for fan in (1, 2):
            own = self.get(f"{self.fan}/pwm{fan}_enable") == "1"
            curve = [(int(self.get(f"{self.fan}/pwm{fan}_auto_point{p}_temp")), int(self.get(f"{self.fan}/pwm{fan}_auto_point{p}_pwm")))
                     if own else (self.factory[f"pwm{fan}_auto_point{p}_temp"], self.factory[f"pwm{fan}_auto_point{p}_pwm"])
                     for p in range(1, (8 if self.maker == "asus" else 6) + 1)]
            speed = 255 if own and self.maker == "asus" else curve[-1][1]       # above its last point: full speed
            for (t0, v0), (t1, v1) in zip([(0, curve[0][1]), *curve], curve):
                if temp + hotter <= t1:
                    speed = v0 + (v1 - v0) * (temp + hotter - t0) / max(1, t1 - t0)
                    break
            percent = max(percent, speed / 2.55, floor if own else 0)
        for f in glob.glob(self.root + "/sys/class/hwmon/hwmon*/fan[12]_input"):
            self.put(f[len(self.root):], round(percent * 80) if stuck is None else stuck, ro=True)
        return percent

    def full_enough(self):
        """On the charger, but the battery is at its limit."""
        self.plug(True)
        self.put(f"{self.bat}/status", "Not charging", ro=True)

    def _deck_fan(self, works):
        self.put(f"{self.fan}/fan1_input", 2400 if works else 0, ro=True)
        self.put(f"{self.fan}/fan1_fault", int(not works), ro=True)
        self.put(f"{self.gpu}/temp1_input", 50000 if works else 97000, ro=True)

    def tick(self):
        """Valve's own fan program, if nobody stopped it."""
        if self.services.get("jupiter-fan-control.service"):
            self.put(f"{self.fan}/fan1_target", 2222)

    def refused(self):
        return [w for w in self.log if w[2] != "ok"]

    # ------------------------------------------------------------ what must be true whatever the app does
    def problems(self):
        out = []
        for path, value, result in self.log:
            if self.older and self.vibration and path.endswith("/vibration_intensity"):
                continue        # tried first, refused, and then told to the controller itself
            if result != "ok":
                out.append(f"refused with {result}: {path} = {value}")
        out += self.led_notes
        if self.slow_cores and self.get("/sys/devices/system/cpu/cpufreq/boost") == "1":
            out.append("boost is on again after a sleep without it, and the processor stays at its base speed (write each Processor cooling_device's cur_state again)")
        if self.maker in ("asus", "msi") and hasattr(self, "fan"):
            count = 8 if self.maker == "asus" else 6
            for fan in (1, 2):
                if self.get(f"{self.fan}/pwm{fan}_enable") == "1":
                    temps = [int(self.get(f"{self.fan}/pwm{fan}_auto_point{p}_temp")) for p in range(1, count + 1)]
                    speeds = [int(self.get(f"{self.fan}/pwm{fan}_auto_point{p}_pwm")) for p in range(1, count + 1)]
                    if temps != sorted(temps) or speeds != sorted(speeds):
                        out.append(f"fan {fan}: curve goes down as it gets hotter")
                    if speeds[-1] < 100:
                        out.append(f"fan {fan}: only {speeds[-1]}/255 at the hottest point")
        return out
