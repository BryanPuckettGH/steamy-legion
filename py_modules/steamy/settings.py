"""Saved settings, and the one-tap import from Legion of Fans / SimpleDeckyTDP."""

import copy
import json
import os

from .fan import AUTO, CUSTOM, PRESETS, sanitize_steps
from .power import GPU_MODES, TDP_MIN_W

# A fresh install changes nothing: every control starts off.
DEFAULTS = {
    "fan_enabled": False,
    "keep_override_off": False,
    "fan_needs_custom": False,  # found out by the plugin: see _use_custom_instead
    "preset": "quiet",
    "steps": PRESETS["quiet"],
    "power_owner": "steamos",   # or "linked" (follows the fan choice) or "plugin" (own TDP)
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
POWER_OWNERS = ("steamos", "linked", "plugin")
PROFILE_KEYS = ("tdp", "gpuMode", "minGpuFrequency", "maxGpuFrequency", "fixedGpuFrequency",
                "smt", "cpuBoost", "powerGovernor", "epp", "fan")
# The three big buttons. Each is a fan choice, and "linked" power follows it.
GAME_MODES = {"indie": "quiet", "middle": "balanced", "aaa": "cool"}
FAN_CHOICES = tuple(PRESETS) + (AUTO, CUSTOM)

LOF_PRESETS = {"silenziosa": "quiet", "bilanciata": "balanced", "ottimale": "cool",
               "massima": "max", "automatica": AUTO, "personalizzata": CUSTOM}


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
    if raw.get("power_owner") in POWER_OWNERS:
        s["power_owner"] = raw["power_owner"]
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
    for k in PROFILE_KEYS:
        if k in old and k not in ("powerGovernor", "epp", "fan"):
            p[k] = old[k]
    try:
        p["tdp"] = max(TDP_MIN_W, min(41, int(p["tdp"])))
        for k in ("minGpuFrequency", "maxGpuFrequency", "fixedGpuFrequency"):
            p[k] = int(p[k])
    except (TypeError, ValueError):
        return None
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
