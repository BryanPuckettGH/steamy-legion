"""Saved settings: what applies always, and one set of choices per power source."""

import copy
import json
import os

from .choices import EMPTY, FAN_CHOICES, POWER_OWNERS, SOURCES, SWITCHES
from .fan import CUSTOM, sanitize_steps
from .power import POWER, fan_for

DEFAULTS = {
    "keep_override_off": False,
    "fan_needs_custom": False,  # found out by the plugin: see _use_custom_instead
    "charge_limit": False,
    "per_game": True,
    "smt_before_sleep": True,   # only acts while the processor is controlled
    "heat_cap_enabled": False,
    "heat_cap_temp": 88,
    "heat_cap_minutes": 5,
    "alert_enabled": True,
    "alert_temp": 88,
    "switch_by": "charger",     # one of SWITCHES
    "switch_level": 50,
    "save_game": False,         # the lowest of everything when the battery is almost empty
    "save_game_level": 10,
    "save_dim": False,
    "save_wifi": False,
    "save_bluetooth": False,
    # Choices per situation. None: nothing was ever changed there, so "battery" and
    # "charger" follow each other.
    "sets": {source: None for source in SOURCES + ("always",)},
}
BOOLS = {k for k, v in DEFAULTS.items() if isinstance(v, bool)}
RANGES = {"heat_cap_temp": (75, 90), "heat_cap_minutes": (3, 15), "alert_temp": (70, 95),
          "switch_level": (20, 80), "save_game_level": (5, 20)}
SET_NAMES = tuple(k for k in EMPTY if k not in ("preset", "steps", "power", "profiles"))
PROFILE_KEYS = ("tdp", "gpuMode", "minGpuFrequency", "maxGpuFrequency", "cpuMode",
                "smt", "cpuBoost", "powerGovernor", "epp")

# Versions before 1.7.0 had more fan names and tied power to them.
OLD_FANS = {"silent": "quiet", "cool": "loud", "max": "loud", "auto": "balanced"}
OLD_LINK = {"silent": "indie", "quiet": "indie", "cool": "aaa", "max": "aaa"}


def _upgrade(raw):
    """Settings from before 1.7.0, in the words used since."""
    raw = copy.deepcopy(raw)
    old_owner, old_fan = raw.get("power_owner"), raw.get("preset")
    if old_owner == "linked":
        raw.update(power_owner="app", power=OLD_LINK.get(old_fan, "middle"), sync_fan=old_fan != CUSTOM)
    elif old_owner == "plugin":
        raw.update(power_owner="app", power="own", sync_fan=False)
    raw["preset"] = OLD_FANS.get(old_fan, old_fan)
    profiles = raw.get("profiles")
    for p in profiles.values() if isinstance(profiles, dict) else []:
        if not isinstance(p, dict):
            continue
        fan = p.get("fan")
        if old_owner == "linked" and fan:
            p["power"] = OLD_LINK.get(fan, "middle")
        p["fan"] = OLD_FANS.get(fan, fan)
        p.setdefault("power", None)
        p.setdefault("cpuMode", "manual" if raw.get("cpu_enabled") else "auto")
        if p.get("gpuMode") == "FIXED":
            v = p.get("fixedGpuFrequency", 1750)
            p.update(gpuMode="RANGE", minGpuFrequency=v, maxGpuFrequency=v)
        p.pop("fixedGpuFrequency", None)
    return raw


def _clean_set(raw):
    s = copy.deepcopy(EMPTY)
    for k, v in EMPTY.items():
        if isinstance(v, bool) and isinstance(raw.get(k), bool):
            s[k] = raw[k]
    for k, allowed in (("power_owner", POWER_OWNERS), ("power", POWER), ("preset", FAN_CHOICES)):
        if raw.get(k) in allowed:
            s[k] = raw[k]
    try:
        s["steps"] = sanitize_steps(raw.get("steps", s["steps"]))
    except (TypeError, ValueError):
        pass
    profiles = raw.get("profiles")
    if isinstance(profiles, dict):
        s["profiles"] = {str(k): v for k, v in profiles.items()
                         if isinstance(v, dict) and isinstance(v.get("tdp"), int)}
    if s["power"] == "own" and s["sync_fan"]:   # possible in 1.7: own watts are now a separate choice
        s.update(sync_fan=False, preset=fan_for("own", s["profiles"].get("default", {}).get("tdp", 15)))
    return s


def _split(raw):
    """Before 2.0 there was one set of choices, with other values for a charger at most."""
    one = _clean_set(_upgrade(raw))
    plugged = one["profiles"].pop("default-ac-power", None)
    if one == EMPTY:
        return {}
    sets = {"battery": one}
    if raw.get("ac_profiles") is True and plugged:
        sets["charger"] = copy.deepcopy(one)
        sets["charger"]["profiles"]["default"] = plugged
    return sets


def clean(raw):
    """Defaults filled in, anything malformed dropped."""
    s = copy.deepcopy(DEFAULTS)
    if not isinstance(raw, dict):
        return s
    for k in BOOLS:
        if isinstance(raw.get(k), bool):
            s[k] = raw[k]
    for k, (lo, hi) in RANGES.items():
        if isinstance(raw.get(k), (int, float)):
            s[k] = max(lo, min(hi, int(raw[k])))
    if raw.get("switch_by") in SWITCHES:
        s["switch_by"] = raw["switch_by"]
    sets = raw.get("sets")
    if isinstance(sets, dict):
        sets = {k: _clean_set(sets[k]) for k in s["sets"] if isinstance(sets.get(k), dict)}
    else:
        sets = _split(raw)
    s["sets"].update(sets)
    return s


def load(path):
    try:
        with open(path) as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return clean(None)


def save(path, s):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(s, f, indent=2)
    os.replace(path + ".tmp", path)
