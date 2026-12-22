"""What a handheld offers, read from its own files. For a report from any model,
also one that nobody here has ever seen.

Used unchanged by Steamy Power, Glowy Lights and Remappy Buttons. It only reads, and only files on
this list, so nothing personal can slip in: no serial numbers, network names,
addresses, user names or game lists. A part that cannot be read never stops the rest.
"""

import re
import time

MOST_TEXT = 300        # letters per value
MOST_BYTES = 200_000
MOST_SECONDS = 5

DMI = ("sys_vendor", "product_name", "product_family", "board_name", "bios_version")
ATTRIBUTE = ("current_value", "default_value", "min_value", "max_value", "scalar_increment", "possible_values")
SENSOR = ("fan*", "pwm*", "temp*_input", "temp*_label", "power*_cap*", "power*_average", "power*_input", "power*_label",
          "max_battery_charge_level")
HID = ("vibration_intensity", "rumble_intensity*", "rumble_mode", "gamepad_mode", "mcu_version*", "fw_version*",
       "firmware_version*", "os_mode", "enabled", "remap")
POWER_SUPPLY = ("type", "scope", "status", "capacity", "online", "charge_control_end_threshold", "charge_types", "charge_behaviour")
GRAPHICS = ("power_dpm_force_performance_level", "pp_od_clk_voltage")
PROGRAMS = ("jupiter-fan-control", "steamos-manager", "inputplumber", "hhd", "powerstation", "tuned",
            "power-profiles-daemon")
# Files of a light that say what it can do. Other files in there belong to the USB device.
LIGHT = ("brightness", "max_brightness", "multi_*", "effect*", "enabled*", "mode*", "profile*", "speed*", "sleep_*",
         "trigger")
# Folders of the kernel's own bookkeeping, and links to other devices.
BORING = ("driver", "subsystem", "power/", "hidraw", "input", "usb", "wakeup", "uevent", "modalias", "report_descriptor")
# Wireless controllers and headphones put their address in names.
ADDRESS = re.compile(r"(?:[0-9a-f]{2}[:_-]?){5}[0-9a-f]{2}", re.IGNORECASE)


def sensor_name(name):
    """Of the device's own chips. A controller or headphones can have a serial number in theirs."""
    ok = name and re.fullmatch(r"[A-Za-z0-9_.-]{2,28}", name) and not re.search(r"hid|batt|controller|\d{4}|[0-9a-f]{6}", name, re.I)
    return name if ok or re.fullmatch(r"BAT\w?|BATT", name or "") else "other"


def masked(text):
    return ADDRESS.sub("(address)", text)


def _name(path):
    return path.rsplit("/", 1)[1]


class _Lines:
    def __init__(self, read, glob):
        self.read, self.glob = read, glob
        self.out, self.size, self.until = [], 0, time.monotonic() + MOST_SECONDS

    def full(self):
        return self.size > MOST_BYTES or time.monotonic() > self.until

    def add(self, text):
        if not self.full():
            self.out.append(text)
            self.size += len(text) + 1

    def value(self, path):
        """The file in one line, "could not read" when there is one that refuses."""
        try:
            v = self.read(path)
        except Exception:       # whatever a driver does, the rest of the report goes on
            v = None
        return "could not read" if v is None else masked(" | ".join(v.split("\n")))[:MOST_TEXT]

    def files(self, folder, patterns):
        found = []
        for pattern in patterns:
            try:
                found += [f for f in self.glob(f"{folder}/{pattern}") if f not in found]
            except Exception:
                continue
        return found

    def group(self, title, folder, patterns):
        """One line per file. Nothing at all when none of them is there."""
        files = self.files(folder, patterns)
        if files:
            self.add(title)
        for f in files:
            self.add(f"  {f[len(folder) + 1:]}: {self.value(f)}")


def collect(read, glob):
    """A list of lines. `read(path)` gives a file's text or None, `glob(pattern)` a list of paths."""
    o = _Lines(read, glob)
    o.group("device", "/sys/class/dmi/id", DMI)
    for d in o.files("/sys/class/platform-profile", ("*",)):
        o.group(f"power modes ({_name(d)})", d, ("name", "choices", "profile"))
    o.group("power mode, the old file", "/sys/firmware/acpi", ("platform_profile", "platform_profile_choices"))
    for d in o.files("/sys/class/firmware-attributes", ("*",)):
        o.add(f"firmware settings ({_name(d)})")
        for a in o.files(f"{d}/attributes", ("*",)):
            values = [f"{_name(f).replace('_value', '')} {o.value(f)}" for f in o.files(a, ATTRIBUTE)]
            if values:
                o.add(f"  {_name(a)}: {', '.join(values)}")
    chips = [(d, sensor_name(o.value(f"{d}/name"))) for d in o.files("/sys/class/hwmon", ("hwmon*",))]
    o.add("sensor chips: " + ", ".join(name for _, name in chips))
    for d, name in chips:
        if name != "other":
            o.group(f"sensors and fans ({name})", d, SENSOR)
    for d in o.files("/sys/class/leds", ("*rgb*", "*status*")):
        o.group(f"light ({_name(d)})", d, LIGHT)
    for d in o.files("/sys/bus/hid/devices", ("*",)):
        # Bus, maker and product are in the name of the folder. Of the files, first only the names.
        names = [n for n in (f[len(d) + 1:] for f in o.files(d, ("*", "*/*"))) if not n.startswith(BORING)]
        o.add(f"controller ({_name(d)}): {', '.join(names)}"[:4 * MOST_TEXT])
        for f in o.files(d, [p for name in HID for p in (name, f"*/{name}")]):
            o.add(f"  {f[len(d) + 1:]}: {o.value(f)}")
    for d in o.files("/sys/class/power_supply", ("*",)):
        if o.value(f"{d}/scope") != "Device":
            o.group(f"battery or charger ({sensor_name(_name(d))})", d, POWER_SUPPLY)
    for d in o.files("/sys/class/drm", ("card[0-9]/device", "card[0-9][0-9]/device")):
        o.group("graphics", d, GRAPHICS)
    running = {o.value(f) for f in o.files("/proc", ("[0-9]*/comm",))}
    o.add("programs running: " + (", ".join(p for p in PROGRAMS if p[:15] in running) or "none of the known ones"))
    if o.full():
        o.out.append("(cut here: too long, or it took too long)")
    return o.out
