"""Saved settings, and the one-tap import from Legion of Fans / SimpleDeckyTDP."""

import copy
import json
import os

from .fan import CUSTOM, PRESETS, sanitize_steps
from .power import CPU_MODES, GPU_MODES, POWER, TDP_MIN_W, fan_for

# A fresh install changes nothing: every control starts off.
DEFAULTS = {
    "fan_enabled": False,
    "keep_override_off": False,
    "fan_needs_custom": False,  # found out by the plugin: see _use_custom_instead
    "preset": "quiet",
    "steps": PRESETS["quiet"],
    "power_owner": "steamos",   # or "app"
    "power": "middle",          # one of POWER, used while power_owner is "app"
    "sync_fan": True,           # the fan speed follows the power choice
    "gpu_enabled": False,
    "cpu_enabled": False,
    "charge_limit": False,
    "per_game": True,
    "ac_profiles": False,
    "smt_before_sleep": True,   # only acts while cpu_enabled
    "heat_cap_enabled": False,
    "heat_cap_temp": 88,
    "heat_cap_minutes": 5,
    "alert_enabled": True,
    "alert_temp": 88,
    "profiles": {},
}
BOOLS = {k for k, v in DEFAULTS.items() if isinstance(v, bool)}
RANGES = {"heat_cap_temp": (75, 90), "heat_cap_minutes": (3, 15), "alert_temp": (70, 95)}
POWER_OWNERS = ("steamos", "app")
PROFILE_KEYS = ("tdp", "gpuMode", "minGpuFrequency", "maxGpuFrequency", "cpuMode",
                "smt", "cpuBoost", "powerGovernor", "epp", "fan", "power")
FAN_CHOICES = tuple(PRESETS) + (CUSTOM,)

LOF_PRESETS = {"silenziosa": "quiet", "bilanciata": "balanced", "ottimale": "loud",
               "massima": "loud", "automatica": "balanced", "personalizzata": CUSTOM}
# Versions before 1.7.0 had more fan names and tied power to them.
OLD_FANS = {"silent": "quiet", "cool": "loud", "max": "loud", "auto": "balanced"}
OLD_LINK = {"silent": "indie", "quiet": "indie", "cool": "aaa", "max": "aaa"}


def _upgrade(raw):
    """Settings from before 1.7.0, in today's words."""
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


def clean(raw):
    """Defaults filled in, anything malformed dropped."""
    s = copy.deepcopy(DEFAULTS)
    if not isinstance(raw, dict):
        return s
    raw = _upgrade(raw)
    for k in BOOLS:
        if isinstance(raw.get(k), bool):
            s[k] = raw[k]
    for k, (lo, hi) in RANGES.items():
        if isinstance(raw.get(k), (int, float)):
            s[k] = max(lo, min(hi, int(raw[k])))
    if raw.get("power_owner") in POWER_OWNERS:
        s["power_owner"] = raw["power_owner"]
    if raw.get("power") in POWER:
        s["power"] = raw["power"]
    if raw.get("preset") in FAN_CHOICES:
        s["preset"] = raw["preset"]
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


def _read_json(path):
    try:
        with open(path) as f:
            d = json.load(f)
            return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def import_sources(settings_root):
    return [n for n in ("Legion of Fans", "SimpleDeckyTDP")
            if os.path.exists(os.path.join(settings_root, n, "settings.json"))]


def _profile(old, governor, epp, base):
    p = dict(base)
    if old.get("gpuMode") == "FIXED":
        v = old.get("fixedGpuFrequency", 1750)
        old = dict(old, gpuMode="RANGE", minGpuFrequency=v, maxGpuFrequency=v)
    for k in PROFILE_KEYS:
        if k in old and k not in ("powerGovernor", "epp", "fan", "power", "cpuMode"):
            p[k] = old[k]
    try:
        p["tdp"] = max(TDP_MIN_W, min(41, int(p["tdp"])))
        for k in ("minGpuFrequency", "maxGpuFrequency"):
            p[k] = int(p[k])
    except (TypeError, ValueError):
        return None
    p["cpuMode"] = "manual"
    if p["gpuMode"] not in GPU_MODES:
        p["gpuMode"] = "BALANCE"
    p["smt"], p["cpuBoost"] = bool(p["smt"]), bool(p["cpuBoost"])
    # Both plugins default to the performance governor, which is wrong for a quiet
    # device, so that value is treated as "never chosen".
    if governor and governor != "performance":
        p["powerGovernor"], p["epp"] = governor, epp or p["epp"]
    return p


def import_old(s, settings_root, source, base):
    """Copies curves and profiles. Never turns a control on. Returns the number of
    profiles, or None if there was nothing to read."""
    d = _read_json(os.path.join(settings_root, source, "settings.json"))
    if d is None:
        return None
    found = {}
    if source == "Legion of Fans":
        s["preset"] = LOF_PRESETS.get(d.get("preset"), s["preset"])
        try:
            s["steps"] = sanitize_steps(d.get("steps", s["steps"]))
        except (TypeError, ValueError):
            pass
        for key, old in (d.get("tdp_profiles") or {}).items():
            if isinstance(old, dict):
                found[key] = _profile(old, old.get("powerGovernor"), old.get("epp"), base)
        s["per_game"], s["ac_profiles"] = bool(d.get("per_game", True)), bool(d.get("ac_profiles", False))
    else:
        for key, old in (d.get("tdpProfiles") or {}).items():
            if isinstance(old, dict):
                pc = (old.get("powerControls") or {}).get("amd-pstate-epp") or {}
                found[key] = _profile(old, pc.get("powerGovernor"), pc.get("epp"), base)
        s["per_game"] = bool(d.get("enableTdpProfiles", True))
        s["ac_profiles"] = bool((d.get("advanced") or {}).get("acPowerProfiles", False))
    found = {str(k): v for k, v in found.items() if v}
    s["profiles"].update(found)
    return len(found)
