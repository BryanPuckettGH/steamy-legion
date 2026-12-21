"""Conflict detection and the plain-text report."""

import json
import os
import platform
import time

# name -> what it also tries to control
RIVALS = {
    "SimpleDeckyTDP": "power",
    "Legion Center": "fan and power",
    "Legion of Fans": "fan and power",
    "LeGo Decky Toolbox": "fan and power",
    "Panel de Control": "fan and power",
    "Legate": "fan and power",
}


def _norm(name):
    return "".join(c for c in name.lower() if c.isalnum())


def conflicts(s, decky_home):
    """Installed and not disabled in Decky, plus Handheld Daemon if it is running."""
    try:
        with open(os.path.join(decky_home, "settings", "loader.json")) as f:
            disabled = {_norm(n) for n in json.load(f).get("disabled_plugins", [])}
    except (OSError, ValueError, AttributeError, TypeError):
        disabled = set()
    known = {_norm(k): (k, v) for k, v in RIVALS.items()}
    out = []
    plugins = os.path.join(decky_home, "plugins")
    for folder in sorted(os.listdir(plugins)) if os.path.isdir(plugins) else []:
        try:
            with open(os.path.join(plugins, folder, "plugin.json"), encoding="utf-8") as f:
                name = json.load(f)["name"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if _norm(name) in known and _norm(name) not in disabled:
            label, what = known[_norm(name)]
            out.append({"name": label, "controls": what})
    for p in s.glob("/proc/[0-9]*/comm"):
        if s.read(p) == "hhd":
            out.append({"name": "Handheld Daemon", "controls": "fan and power"})
            break
    return out


def device_info(s):
    os_release = dict(line.split("=", 1) for line in (s.read("/etc/os-release") or "").splitlines() if "=" in line)

    def rel(k):
        return os_release.get(k, "").strip('"')
    return {
        "model": s.read("/sys/class/dmi/id/product_name"),
        "bios": s.read("/sys/class/dmi/id/bios_version"),
        "os": " ".join(x for x in (rel("NAME"), rel("VERSION_ID"), rel("BUILD_ID")) if x) or None,
        "kernel": platform.release(),
        # Lenovo's kernel driver may grow real fan support one day; worth knowing.
        "kernel_fan": bool(s.glob("/sys/class/hwmon/*/pwm1_enable")),
    }


def report(data, events, history):
    out = ["Steamy Legion report", time.strftime("%Y-%m-%d %H:%M:%S"), ""]
    for title, section in data.items():
        out.append(f"== {title}")
        if isinstance(section, dict):
            out += [f"{k}: {v}" for k, v in section.items()]
        else:
            out.append(str(section))
        out.append("")
    out.append("== events (oldest first)")
    out += [f"{time.strftime('%H:%M:%S', time.localtime(t))} {code} "
            + " ".join(f"{k}={v}" for k, v in kw.items()) for t, code, kw in events]
    out += ["", "== last 5 minutes: seconds ago, temperature, fan RPM, requested %, watts"]
    out += [", ".join("-" if v is None else str(v) for v in row) for row in history[::10]]
    return "\n".join(out) + "\n"
