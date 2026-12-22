"""Steamy Legion: honest fan and power control for the original Legion Go (83E1).

This file is the glue between Decky, the panel and py_modules/steamy. The fan
loop and the power loop are separate tasks, so slow TDP writes never delay the fan.

Derived in part from Legion of Fans, Copyright (c) 2026 marcodifatta, BSD-3-Clause.
"""

import asyncio
import os
import subprocess
import time
from collections import deque

import decky
from steamy import hw, settings as cfg, system
from steamy.fan import AUTO, CUSTOM, GUARD_C, PRESETS, STEP_TEMPS, AutoCurve, FanController, interp, sanitize_steps
from steamy.power import GPU_MODES, PARTS, HeatCap, Power

SETTINGS = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
SETTINGS_ROOT = os.path.dirname(decky.DECKY_PLUGIN_SETTINGS_DIR)
RUNTIME = decky.DECKY_PLUGIN_RUNTIME_DIR
CHECK_EVERY_S = 5
TUG_LIMIT = 6         # corrections within a minute before we stop insisting
MAX_LOOP_ERRORS = 5


def boottime():
    """Unlike monotonic time, this keeps counting during sleep."""
    clk = getattr(time, "CLOCK_BOOTTIME", None)
    return time.monotonic() if clk is None else time.clock_gettime(clk)


class Plugin:
    # ------------------------------------------------------------ start / stop
    async def _main(self):
        self.stopping = False
        self.events = deque(maxlen=200)
        self.sys = hw.Sys(log=decky.logger.error)
        self.settings = cfg.load(SETTINGS)
        self.info = system.device_info(self.sys)
        self.supported = self.info["model"] == hw.SUPPORTED_PRODUCT
        # On any other model the memory window means something else: never touch it.
        self.ec = hw.EC(log=decky.logger.error) if self.supported else None
        self.ec_ok = bool(self.ec and self.ec.available())
        self.fan = FanController(self.ec, os.path.join(RUNTIME, "fan-in-use.json"), self._event)
        self.auto = AutoCurve()
        self.power = Power(self.sys, os.path.join(RUNTIME, "originals.json"), decky.logger.error)
        self.heat = HeatCap(self._event)
        self.sensors, self.history = {}, deque(maxlen=300)
        self.rpm = None
        self.game = {"appid": None, "name": None}
        self.stats = self._new_stats()
        self.conflicts = []
        self.full_speed = None
        self.report_path = None
        self.power_status = "ok"      # ok, contested, failed
        self.corrections = deque()
        self.insist = True            # False once we stopped re-applying power values
        self.applied_tdp = None
        self._applied = None
        self._force = True
        self._mode = None
        self._ac = None
        self._hot_since, self._last_alert = None, -1e9
        self._event("started", version=getattr(decky, "DECKY_PLUGIN_VERSION", "?"), **self.info)
        if self.ec_ok:
            self.fan.startup()
        loop = asyncio.get_running_loop()
        self.tasks = [loop.create_task(self._fan_loop()), loop.create_task(self._power_loop())]

    async def _unload(self):
        """Decky allows five seconds. The fan goes first."""
        self.stopping = True
        for t in getattr(self, "tasks", []):
            t.cancel()
        if not hasattr(self, "power"):
            return
        if self.ec_ok:
            self.fan.release()
        self.power.closed = True   # aborts a TDP write that is still in progress
        for part in PARTS:
            self.power.restore(part)
        # At shutdown the charge limit must stay on, or the battery would charge
        # to 100 % while the device is off.
        if not self._shutting_down():
            self.power.restore("charge")
        decky.logger.info("Stopped; fan and power handed back")

    async def _uninstall(self):
        await self._unload()
        self.power.restore("charge")

    @staticmethod
    def _shutting_down():
        try:
            r = subprocess.run(["systemctl", "is-system-running"], capture_output=True, text=True,
                               timeout=1, env={"PATH": "/usr/bin:/bin"})
            return r.stdout.strip() == "stopping"
        except (OSError, subprocess.TimeoutExpired):
            return False

    def _event(self, code, **kw):
        self.events.append((time.time(), code, kw))
        decky.logger.info(f"{code} {kw}")

    def _save(self):
        cfg.save(SETTINGS, self.settings)

    # ------------------------------------------------------------ profiles
    def _default_key(self):
        return "default-ac-power" if self.settings["ac_profiles"] and self.sensors.get("ac_online") else "default"

    def _game_key(self):
        return str(self.game["appid"]) if self.settings["per_game"] and self.game["appid"] else None

    def _profile(self):
        """(key, profile) in use now. Before anything was saved it simply
        describes the device as it is."""
        profiles, game = self.settings["profiles"], self._game_key()
        if game in profiles:
            return game, profiles[game]
        key = self._default_key()
        return key, profiles.get(key) or profiles.get("default") or self.power.current_profile()

    def _fan_choice(self):
        game = self._game_key()
        chosen = (self.settings["profiles"].get(game) or {}).get("fan") if game else None
        return chosen if chosen in cfg.FAN_CHOICES else self.settings["preset"]

    def _enabled(self, part):
        if not self.supported or self.stopping:
            return False
        if part == "tdp":
            return self.settings["power_owner"] == "plugin"
        return self.settings[f"{part}_enabled"]

    # ------------------------------------------------------------ fan loop
    def _want(self, now, temp, watts):
        if not (self.ec_ok and self.settings["fan_enabled"]):
            return None
        if temp is None:
            return 100
        choice = self._fan_choice()
        if choice == AUTO:
            return self.auto.level(now, temp, watts)
        self.auto.last = None
        return interp(self.settings["steps"] if choice == CUSTOM else PRESETS[choice], temp)

    async def _fan_loop(self):
        errors, last_scan = 0, -1e9
        while True:
            try:
                now = time.monotonic()
                self.sensors = s = hw.read_sensors(self.sys)
                self.rpm = self.ec.rpm() if self.ec_ok else None
                full = self.ec.full_speed() if self.ec_ok else None
                if full != self.full_speed:
                    self.full_speed = full
                    self._event("full_speed_override", on=full)
                temp = s["control_temp"]
                self._watch_power_events(now, s)
                if self.ec_ok:
                    gave_up = self.fan.gave_up
                    self.fan.tick(now, self._want(now, temp, s["apu_w"]), temp, self.rpm)
                    if self.fan.gave_up and not gave_up:
                        await decky.emit("fan_gave_up", self.fan.gave_up)
                self.history.append((now, temp, self.rpm, self.fan.requested, s["apu_w"]))
                self._update_stats(temp, s["apu_w"])
                await self._alert(now, temp)
                if now - last_scan >= 30:
                    last_scan = now
                    self.conflicts = system.conflicts(self.sys, decky.DECKY_HOME)
                errors = 0
            except asyncio.CancelledError:
                raise
            except Exception as e:   # whatever happened, the firmware gets the fan back
                errors += 1
                decky.logger.exception("fan loop error")
                self._event("error", where="fan", error=f"{type(e).__name__}: {e}")
                if self.ec_ok:
                    self.fan.release()
                    if errors >= MAX_LOOP_ERRORS and not self.fan.gave_up:
                        self.fan.give_up("error")
            await asyncio.sleep(1)

    def _watch_power_events(self, now, s):
        """Things that can make the fan chip drop our table."""
        mode, ac = self.power.mode(), s["ac_online"]
        if mode != self._mode:
            if self._mode is not None:
                self._event("mode_changed", was=self._mode, now=mode)
            self._mode = mode
        if ac != self._ac:
            if self._ac is not None:
                self._event("charger", connected=ac)
            self._ac = ac

    async def _alert(self, now, temp):
        if not self.settings["alert_enabled"] or temp is None or temp < self.settings["alert_temp"]:
            self._hot_since = None
            return
        self._hot_since = self._hot_since or now
        if now - self._hot_since >= 10 and now - self._last_alert >= 120:
            self._last_alert = now
            await decky.emit("temp_alert", temp)

    def _new_stats(self):
        return {"seconds": 0, "temp_max": None, "temp_sum": 0, "samples": 0, "above_85_s": 0,
                "rpm_max": None, "watts_max": None}

    def _update_stats(self, temp, watts):
        st = self.stats
        st["seconds"] += 1
        if temp is not None:
            st["temp_sum"] += temp
            st["samples"] += 1
            st["above_85_s"] += temp >= 85
        for k, v in (("temp_max", temp), ("rpm_max", self.rpm), ("watts_max", watts)):
            if v is not None:
                st[k] = v if st[k] is None else max(st[k], v)

    # ------------------------------------------------------------ power loop
    async def _power_loop(self):
        clock = (time.monotonic(), boottime())
        last_check = last_charge = -1e9
        while True:
            try:
                await asyncio.sleep(1)
                now, boot = time.monotonic(), boottime()
                slept = (boot - clock[1]) - (now - clock[0])
                clock = (now, boot)
                if slept > 3:
                    self._woke_up(now)
                if not self.supported:
                    continue
                if self.settings["charge_limit"] and now - last_charge >= 60:
                    last_charge = now
                    self.power.limit_charge()
                if not any(self._enabled(p) for p in PARTS):
                    self._applied = self.applied_tdp = None
                    continue
                key, prof = self._profile()
                prof = dict(prof)
                if self._enabled("tdp") and self.settings["heat_cap_enabled"]:
                    cap = self.heat.tick(now, self.sensors.get("control_temp"), self.settings["heat_cap_temp"],
                                         self.settings["heat_cap_minutes"] * 60, prof["tdp"])
                    prof["tdp"] = prof["tdp"] if cap is None else min(prof["tdp"], cap)
                else:
                    self.heat.clear()
                if self._enabled("tdp") and not self.power.ready():
                    self.power_status = "failed"
                    if not (self._enabled("gpu") or self._enabled("cpu")):
                        continue
                if self._force or self._applied != (key, prof):
                    self._force = False
                    self._applied = (key, dict(prof))
                    last_check = now
                    self.corrections.clear()
                    self.insist = True
                    await self._apply(prof)
                elif now - last_check >= CHECK_EVERY_S and self.insist:
                    last_check = now
                    if not await asyncio.to_thread(self.power.matches, prof, self._enabled):
                        while self.corrections and now - self.corrections[0] > 60:
                            self.corrections.popleft()
                        self.corrections.append(now)
                        self._event("power_changed_elsewhere", mode=self.power.mode())
                        if len(self.corrections) >= TUG_LIMIT:
                            self.insist = False   # stop, do not fight
                            if self.power_status == "ok":
                                self.power_status = "contested"
                            self._event("power_stopped", status=self.power_status)
                        else:
                            await self._apply(prof)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                decky.logger.exception("power loop error")
                self._event("error", where="power", error=f"{type(e).__name__}: {e}")

    async def _apply(self, prof):
        ok = await asyncio.to_thread(self.power.apply, prof, self._enabled)
        self.power_status = "ok" if ok else "failed"
        self.applied_tdp = prof["tdp"] if self._enabled("tdp") else None
        self._event("power_applied", ok=ok, tdp=self.applied_tdp)

    def _woke_up(self, now):
        self._event("woke_up")
        if self.ec_ok:
            self.fan.reset(now)
        self._force = True

    # ------------------------------------------------------------ called by the panel
    async def get_state(self):
        key, prof = self._profile()
        game = self._game_key()
        st = dict(self.stats)
        st["temp_avg"] = round(st.pop("temp_sum") / st["samples"], 1) if st["samples"] else None
        return {
            "version": getattr(decky, "DECKY_PLUGIN_VERSION", "?"),
            "supported": self.supported, "info": self.info,
            "ec_ok": self.ec_ok, "ec_error": self.ec.error if self.ec else None,
            "settings": {k: v for k, v in self.settings.items() if k != "profiles"},
            "sensors": self.sensors, "rpm": self.rpm, "mode": self._mode,
            "fan": {**self.fan.view(), "choice": self._fan_choice(), "guard_temp": GUARD_C,
                    "step_temps": STEP_TEMPS, "presets": PRESETS},
            "power": {
                "status": self.power_status, "ready": self.power.ready(),
                "key": key, "profile": prof, "has_game_profile": game in self.settings["profiles"],
                "rails": self.power.rails(), "tdp_range": self.power.tdp_range(),
                "gpu_range": self.power.gpu_range(), "gpu_modes": GPU_MODES,
                "cpu": self.power.cpu_options(), "cap": self.heat.cap,
                "charge_supported": self.power.charge_type() is not None,
                "charge_type": self.power.charge_type(),
            },
            "game": self.game, "stats": st, "conflicts": self.conflicts,
            "chip_temps": self.ec.chip_temps() if self.ec_ok else None,
            "full_speed": self.full_speed, "report_path": self.report_path,
            "import_sources": cfg.import_sources(SETTINGS_ROOT),
        }

    async def get_history(self):
        now = time.monotonic()
        return [[round(now - t), temp, rpm, req] for t, temp, rpm, req, _ in list(self.history)[::2]]

    async def set_setting(self, name: str, value):
        """Every on/off switch and plain number in the panel."""
        s = self.settings
        if name in cfg.BOOLS:
            value = bool(value)
        elif name in cfg.RANGES:
            lo, hi = cfg.RANGES[name]
            value = max(lo, min(hi, int(value)))
        elif name != "power_owner" or value not in ("steamos", "plugin"):
            return False
        if not self.supported and name in ("fan_enabled", "gpu_enabled", "cpu_enabled", "charge_limit", "power_owner"):
            return False
        if name in ("gpu_enabled", "cpu_enabled", "power_owner") and value not in (False, "steamos"):
            # Start from the values in force, so switching on changes nothing by itself.
            s["profiles"].setdefault("default", self.power.current_profile())
        s[name] = value
        self._save()
        self._event("setting", name=name, value=value)
        self._force = True
        if name == "fan_enabled" and self.ec_ok:
            self.fan.reset(time.monotonic())
            if not value:
                self.fan.cancel_probe("stopped")
                self.fan.release()
        part = {"power_owner": "tdp", "gpu_enabled": "gpu", "cpu_enabled": "cpu", "charge_limit": "charge"}.get(name)
        if part and value in (False, "steamos"):
            await asyncio.to_thread(self.power.restore, part)
        elif part == "charge":
            self.power.limit_charge()
        return True

    async def set_fan_preset(self, name: str, this_game: bool = False):
        """`this_game` stores the choice for the running game only; "" clears it."""
        game = self._game_key()
        if this_game:
            if not game or (name and name not in cfg.FAN_CHOICES):
                return False
            self._own_profile()["fan"] = name or None
        elif name in cfg.FAN_CHOICES:
            if name == CUSTOM and self.settings["preset"] in PRESETS:
                self.settings["steps"] = list(PRESETS[self.settings["preset"]])
            self.settings["preset"] = name
        else:
            return False
        self._save()
        self.fan.reset(time.monotonic())
        return True

    async def set_steps(self, steps: list):
        self.settings["steps"] = sanitize_steps(steps)
        self.settings["preset"] = CUSTOM
        self._save()
        return True

    async def retry_fan(self):
        self.fan.reset(time.monotonic())
        self._event("retry")
        return True

    async def start_fan_check(self):
        if not self.ec_ok:
            return "unavailable"
        return self.fan.start_probe(time.monotonic(), self.sensors.get("control_temp"), self.rpm, self._mode)

    async def stop_fan_check(self):
        self.fan.cancel_probe("stopped")
        return True

    async def set_full_speed(self, on: bool):
        if not self.supported or self.full_speed is None:
            return False
        ok = self.ec.set_full_speed(bool(on))
        self.full_speed = self.ec.full_speed()
        self._event("full_speed", asked=bool(on), now=self.full_speed)
        self.fan.reset(time.monotonic())
        return ok

    def _own_profile(self):
        """The profile that edits go to: the running game's (created on its first
        change) or the default."""
        profiles = self.settings["profiles"]
        key = self._game_key() or self._default_key()
        if key not in profiles:
            profiles[key] = dict(self._profile()[1], fan=None)
        return profiles[key]

    async def set_profile_value(self, field: str, value):
        if field not in cfg.PROFILE_KEYS or field == "fan" or not self.supported:
            return False
        if field == "tdp":
            lo, hi = self.power.tdp_range()
            value = max(lo, min(hi, int(value)))
        elif field.endswith("GpuFrequency"):
            lo, hi = self.power.gpu_range()
            value = max(lo, min(hi, int(value)))
        elif field in ("smt", "cpuBoost"):
            value = bool(value)
        elif value not in {"gpuMode": GPU_MODES, "powerGovernor": self.power.cpu_options()["governors"],
                           "epp": self.power.cpu_options()["epps"]}[field]:
            return False
        p = self._own_profile()
        p[field] = value
        if field == "minGpuFrequency":
            p["maxGpuFrequency"] = max(p["maxGpuFrequency"], value)
        elif field == "maxGpuFrequency":
            p["minGpuFrequency"] = min(p["minGpuFrequency"], value)
        self._save()
        self._force = True
        return True

    async def reset_game_profile(self):
        if self.settings["profiles"].pop(self._game_key(), None):
            self._save()
            self._force = True
        return True

    async def set_running_game(self, appid=None, name=None):
        appid = int(appid) if appid else None
        if appid != self.game["appid"]:
            self.game = {"appid": appid, "name": name}
            if appid:
                self.stats = self._new_stats()
            self._force = True
            self._event("game", appid=appid)
        return True

    async def reset_stats(self):
        self.stats = self._new_stats()
        return True

    async def import_settings(self, source: str):
        if source not in cfg.import_sources(SETTINGS_ROOT):
            return None
        n = cfg.import_old(self.settings, SETTINGS_ROOT, source, self.power.current_profile())
        self._save()
        self._force = True
        self._event("imported", source=source, profiles=n)
        return n

    async def on_suspend(self):
        self._event("suspend")
        if self.ec_ok:
            self.fan.suspend(time.monotonic())
        if self._enabled("cpu") and self.settings["smt_before_sleep"]:
            self.power.set_smt(True)   # waking up with SMT off can misbehave
        return True

    async def on_resume(self):
        self._woke_up(time.monotonic())
        return True

    async def save_report(self):
        now = time.monotonic()
        data = {
            "device": self.info,
            "now": {**self.sensors, "fan_rpm": self.rpm, "power_mode": self.power.mode()},
            "fan": {**self.fan.view(), "choice": self._fan_choice(),
                    "switch": self.ec.switch() if self.ec_ok else None,
                    "table": self.ec.table() if self.ec_ok else None,
                    "full_speed_override": self.ec.full_speed() if self.ec_ok else None,
                    "chip_temps": self.ec.chip_temps() if self.ec_ok else None},
            "power": {"status": self.power_status, "rails": self.power.rails(), "gpu": self.power.gpu_level(),
                      "charge": self.power.charge_type(), **self.power.cpu_state()},
            "settings": {k: v for k, v in self.settings.items() if k != "profiles"},
            "other tools": ", ".join(c["name"] for c in self.conflicts) or "none found",
        }
        rows = [(round(now - t), *rest) for t, *rest in self.history]
        home = decky.DECKY_USER_HOME
        folder = os.path.join(home, "Desktop")
        folder = folder if os.path.isdir(folder) else home
        path = os.path.join(folder, time.strftime("steamy-legion-report-%Y%m%d-%H%M%S.txt"))
        with open(path, "x") as f:
            f.write(system.report(data, list(self.events), rows))
        owner = os.stat(home)
        os.chown(path, owner.st_uid, owner.st_gid)
        self.report_path = path
        return path
