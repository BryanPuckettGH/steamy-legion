"""Steamy Legion: honest fan and power control for the original Legion Go (83E1).

This file is the glue between Decky, the panel and py_modules/steamy. The fan
loop and the power loop are separate tasks, so slow TDP writes never delay the fan.

Derived in part from Legion of Fans, Copyright (c) 2026 marcodifatta, BSD-3-Clause.
"""

import asyncio
import copy
import functools
import os
import subprocess
import time
from collections import deque

import decky
from steamy import hw, settings as cfg, system, update
from steamy.backups import Backups
from steamy.choices import EMPTY, SAVING, SOURCES, SWITCHES, Choices, situation
from steamy.diagnose import LOUD_RPM, START_C, Diagnosis, dump, static_findings
from steamy.fan import CUSTOM, GUARD_C, PRESETS, STEP_TEMPS, FanController, interp
from steamy.kidmode import KidMode
from steamy.power import CPU_MODES, GPU_MODES, PARTS, POWER, HeatCap, Power
from steamy.saver import EXTRAS, Saver

SETTINGS = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
SETTINGS_ROOT = os.path.dirname(decky.DECKY_PLUGIN_SETTINGS_DIR)
RUNTIME = decky.DECKY_PLUGIN_RUNTIME_DIR
CHECK_EVERY_S = 5
UPDATING_S = 300      # Decky uninstalls the old version while it installs a new one
LOCKED_CHECK_S = 60   # in Kid Mode it never gives up for good, only slows down
TUG_LIMIT = 6         # corrections within a minute before we stop insisting
MAX_LOOP_ERRORS = 5
QUIET_RPM = 4500
WAKE_LOG_S = 180      # how long the fan is followed closely after waking up
UPDATE_EVERY_S = 6 * 3600
SETTLED_S = 60        # after a start or a wake-up SteamOS still sets modes by itself
GAME_SETTLED_S = 15   # the same after a game starts or stops, or the charger changes
SWITCH_S = 3          # a plug that wiggles does not switch back and forth
OVERRIDE_RETRY_S = 10    # pause between two attempts to switch the override off
OVERRIDE_TRIES = 6       # within ten minutes, then something else wants it on
STOPPED_HOT_C = 80    # a standing fan is fine on a cool device, never at this temperature


def override_mark():
    return os.path.join(RUNTIME, "override-test")


def boottime():
    """Unlike monotonic time, this keeps counting during sleep."""
    clk = getattr(time, "CLOCK_BOOTTIME", None)
    return time.monotonic() if clk is None else time.clock_gettime(clk)


def setting(call):
    """For everything the panel can change: refused while Kid Mode is locked. The
    check is here and not on the screen, where it could be walked around."""
    @functools.wraps(call)
    async def guarded(self, *args, **kw):
        if self.kid.locked():
            return False
        self.kid.touch()
        return await call(self, *args, **kw)
    return guarded


class Plugin:
    # ------------------------------------------------------------ start / stop
    async def _main(self):
        self.stopping = False
        self.log = system.History(os.path.join(RUNTIME, "history.jsonl"))
        self.diag = None
        self.diag_task = None
        self.loud = None              # is the fan roaring on a cool device?
        self._loud_since = None
        self.woke_at = None
        self.wakes = deque(maxlen=3)  # (clock time, rows) for the last wake-ups
        self.before_sleep = {}
        self.mode_change = None       # what last changed the power mode, for the panel
        self._stopped_since = None
        self.update = {"latest": None, "at": None}   # newest version on GitHub
        self.states = system.ChipStates(os.path.join(RUNTIME, "chip-states.json"))
        self.sys = hw.Sys(log=decky.logger.error)
        self.settings = cfg.load(SETTINGS)
        self.info = system.device_info(self.sys)
        self.steamos_mode = system.steamos_default_mode(self.sys)
        self.supported = self.info["model"] == hw.SUPPORTED_PRODUCT
        # On any other model the memory window means something else: never touch it.
        self.ec = hw.EC(log=decky.logger.error) if self.supported else None
        self.ec_ok = bool(self.ec and self.ec.available())
        self.fan = FanController(self.ec, os.path.join(RUNTIME, "fan-in-use.json"), self._event)
        self.power = Power(self.sys, os.path.join(RUNTIME, "originals.json"), decky.logger.error)
        self.heat = HeatCap(self._event)
        self.kid = KidMode(SETTINGS_ROOT, boottime)
        self.updating_at = None
        self.backups = Backups("Steamy Legion", self.info["model"], decky.DECKY_USER_HOME)
        self.saver = Saver(self.sys, os.path.join(RUNTIME, "battery-saver.json"), decky.logger.error)
        self.sensors, self.history = {}, deque(maxlen=300)
        self.rpm = None
        self.game = {"appid": None, "name": None}
        self.source = None            # which choices are in use: "battery", "charger" or "always"
        self.saving = False           # the battery is almost empty: SAVING is in use instead
        self.saving_stopped = False   # the person asked for the own choices back
        self.quiet_until = time.monotonic() + SETTLED_S   # mode changes before this are not the user's
        self.os_mode = None
        self.stats = self._new_stats()
        self.conflicts = []
        self.full_speed = None
        self.override_cleared = deque()  # when we switched it off by ourselves
        self.report_path = None
        self.power_status = "ok"      # ok, contested, failed
        self.corrections = deque()
        self.insist = True            # False once we stopped re-applying power values
        self.applied_tdp = None
        self._applied = None
        self._force = True
        self._mode = None
        self._ac = None
        self._switch_since = None
        self._hot_since, self._last_alert = None, -1e9
        self._event("started", version=getattr(decky, "DECKY_PLUGIN_VERSION", "?"), uptime=round(boottime()),
                    mode=self.power.mode(), awake=self.ec.system_state() if self.ec_ok else None, **self.info)
        if self.ec_ok:
            self.fan.startup()
            Diagnosis.cleanup(self.ec, override_mark(), self._event)
        loop = asyncio.get_running_loop()
        self.tasks = [loop.create_task(self._fan_loop()), loop.create_task(self._power_loop())]

    async def _unload(self):
        """Decky allows five seconds. The fan goes first."""
        self.stopping = True
        for t in getattr(self, "tasks", []):
            t.cancel()
        if not hasattr(self, "power"):
            return
        await self._stop_diagnosis()
        if self.ec_ok:
            self.fan.release()
        self.power.closed = True   # aborts a TDP write that is still in progress
        for part in PARTS:
            self.power.restore(part)
        self.saver.sync(())
        # At shutdown the charge limit must stay on, or the battery would charge
        # to 100 % while the device is off.
        if not self._shutting_down():
            self.power.restore("charge")
        decky.logger.info("Stopped; fan and power handed back")

    async def _uninstall(self):
        # Installing the app again is the way out for a forgotten PIN. An update must
        # not be one, but Decky calls this for an update too.
        updating = getattr(self, "updating_at", None)
        if hasattr(self, "kid") and (updating is None or time.monotonic() - updating > UPDATING_S):
            self.kid.forget()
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
        self.log.add(time.time(), code, kw)
        decky.logger.info(f"{code} {kw}")

    def _save(self):
        cfg.save(SETTINGS, self.settings)

    # ------------------------------------------------------------ choices
    def _game_key(self):
        return str(self.game["appid"]) if self.settings["per_game"] and self.game["appid"] else None

    def _data(self, source):
        """One that was never changed follows the other one."""
        sets = self.settings["sets"]
        if source == "always":
            return sets[source] or EMPTY
        return sets[source] or sets[SOURCES[source == SOURCES[0]]] or EMPTY

    def _choices(self, data):
        return Choices(data, self._game_key(), self.power.current_profile)

    @property
    def now(self):
        """The choices in use."""
        if self.saving:
            return Choices(SAVING, None, self.power.current_profile)
        return self._choices(self._data(self._which(None)))

    def _which(self, source):
        """The panel names the choices it shows. Without a name: those in use."""
        if self.settings["switch_by"] == "same":
            return "always"
        return source if source in SOURCES else self.source or "battery"

    async def _edit(self, source, what, change):
        """Changes the choices for one situation. If those are in use, the device follows."""
        if not self.supported:
            return False
        await self._stop_diagnosis()
        before, source = self.now, self._which(source)
        data = copy.deepcopy(self._data(source))
        if change(self._choices(data)) is False:
            return False
        self.settings["sets"][source] = data
        if "tdp" in self.now.parts() - before.parts():
            self.settings["fan_needs_custom"] = False   # try the matching light again
        self._save()
        self._event("picked", source=source, **what)
        if self._in_use(source):
            await self._hand_over(before)
        return True

    def _in_use(self, source):
        return not self.saving and self._data(source) is self._data(self._which(None))

    async def _hand_over(self, before):
        """After other choices came into use. `before` are the ones until now. Parts we
        no longer control go back to the device."""
        after = self.now
        self._force = True
        gone = before.parts() - after.parts()
        if self.ec_ok:
            if after.data == before.data or before.fan_part() != after.fan_part():   # picked again, or changed
                self.fan.reset(time.monotonic())
            if "fan" in gone:
                self.fan.release()
        for part in gone - {"fan"}:
            await asyncio.to_thread(self.power.restore, part)

    def _power_target(self, prof):
        """Adds what the power choice stands for: a Lenovo mode, or watts in Custom."""
        choice = self.now.power()
        mode, watts, _ = POWER[choice]
        if choice == "full":
            prof["tdp"] = self.power.tdp_range()[1]
        elif mode and self.settings["fan_needs_custom"]:
            prof["tdp"] = watts
        elif mode:
            prof["mode"] = mode

    def _enabled(self, part):
        return self.supported and not self.stopping and part in self.now.parts()

    # ------------------------------------------------------------ fan loop
    def _want(self, now, temp, watts):
        choices = self.now
        if not (self.ec_ok and choices["fan_enabled"]):
            return None
        if temp is None:
            return 100
        choice = choices.fan()
        return interp(choices["steps"] if choice == CUSTOM else PRESETS[choice], temp)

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
                self._keep_override_off(now, temp)
                self._note_mode(now)
                await self._watch_battery(now, s["ac_online"], s["battery_pct"])
                self._watch_noise(now, temp, s)
                self._watch_wake(now, temp)
                await self._watch_stopped(now, temp)
                if self.ec_ok and not self._diagnosing():
                    gave_up = self.fan.gave_up
                    self.fan.tick(now, self._want(now, temp, s["apu_w"]), temp, self.rpm)
                    if self.fan.gave_up == "mismatch" and not gave_up and self._use_custom_instead(now):
                        pass
                    elif self.fan.gave_up and not gave_up:
                        await decky.emit("fan_gave_up", self.fan.gave_up)
                self.history.append((now, temp, self.rpm, self.fan.requested, s["apu_w"]))
                self._update_stats(temp, s["apu_w"])
                await self._alert(now, temp)
                if now - last_scan >= 30:
                    last_scan = now
                    self.conflicts = system.conflicts(self.sys, decky.DECKY_HOME)
                    if self.os_mode is None:
                        self.os_mode = await asyncio.to_thread(hw.controller_os_mode, self.sys)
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

    def _use_custom_instead(self, now):
        """Some units are said to follow a fan table only in Custom mode. If this is
        one, keep the quiet fan and Lenovo's watts for the chosen mode, and give up
        only the color of the light."""
        s = self.settings
        if self.now["power_owner"] != "app" or s["fan_needs_custom"] or self.full_speed or self._mode == "custom":
            return False
        s["fan_needs_custom"] = True
        self._save()
        self._event("fan_needs_custom", mode=self._mode, rpm=self.rpm)
        self.fan.reset(now)
        self._force = True
        return True

    def _keep_override_off(self, now, temp):
        """Only when asked to. On a hot device the override may be there for a reason."""
        if not (self.full_speed and self.settings["keep_override_off"]) or self._diagnosing():
            return
        done = self.override_cleared
        while done and now - done[0] > 600:
            done.popleft()
        if temp is None or temp >= STOPPED_HOT_C or len(done) >= OVERRIDE_TRIES or (
                done and now - done[-1] < OVERRIDE_RETRY_S):
            return
        done.append(now)
        self.ec.set_full_speed(False)
        self.full_speed = self.ec.full_speed()
        self._event("override_came_back", temp=temp, now=self.full_speed, attempt=len(done), mode=self._mode,
                    since_wake=None if self.woke_at is None else round(now - self.woke_at), uptime=round(boottime()))
        if not self.full_speed:
            self.fan.reset(now)   # the fan needs time to slow down

    def _note_mode(self, now):
        mode = self.power.mode()
        if not mode:
            return      # read in the middle of a change: the next look sees the result
        if mode != self._mode:
            if self._mode is not None:
                ours = mode == self.power.mode_we_set
                self.power.mode_we_set = None
                self.mode_change = {"was": self._mode, "at": now, "by_plugin": ours}
                self._event("mode_changed", was=self._mode, now=mode, by="this plugin" if ours else "something else",
                            rpm=self.rpm)
                if not ours:
                    self._follow_button(now, self._mode, mode)
            self._mode = mode

    def _follow_button(self, now, was, mode):
        """The Legion button + Y, and Steam's performance menu, step through Lenovo's
        modes. While power is ours, take that as picking the matching choice."""
        if not self._enabled("tdp") or self._diagnosing() or now < self.quiet_until:
            return
        choice = next((c for c, (m, _, _) in POWER.items() if m == mode), None)
        if mode == "custom" and was == "performance":
            choice = "full"      # the firmware's fourth step
        if self.settings["fan_needs_custom"] and was == "custom" and mode == "low-power":
            steps = ("indie", "middle", "aaa", "full")   # we are always in Custom, so count along
            now_at = self.now.power()
            choice = steps[(steps.index(now_at) + 1) % 4] if now_at in steps else "indie"
        if choice is None or choice == self.now.power():
            return
        if self.kid.locked():
            self._force = True        # the button changes a setting too: undo it
            self._event("button_locked", mode=mode)
            return
        if self.saving:
            self._stop_saving()       # pressing the button is asking for more power
        source = self._which(None)
        data = copy.deepcopy(self._data(source))
        self._choices(data).choose_power(choice)
        self.settings["sets"][source] = data
        self._save()
        self.fan.reset(now)
        self._force = True
        self._event("followed_button", choice=choice)
        asyncio.get_running_loop().create_task(decky.emit("mode_followed", choice))

    async def _watch_battery(self, now, plugged, percent):
        """Switches to other choices with the charger and the battery level."""
        if self.source is not None and plugged != self._ac:
            self._event("charger", connected=plugged, battery=percent)
            self.quiet_until = max(self.quiet_until, now + GAME_SETTLED_S)   # SteamOS may react too
        self._ac = plugged
        if self._diagnosing():
            return
        source, saving = situation((self.source, self.saving or self.saving_stopped), self.settings, plugged, percent)
        if not saving:
            self.saving_stopped = False
        saving = saving and not self.saving_stopped
        if (source, saving) == (self.source, self.saving):
            self._switch_since = None
            return
        self._switch_since = self._switch_since or now
        if self.source is not None and now - self._switch_since < SWITCH_S:
            return
        self._switch_since = None
        self._switch(source, saving, percent)

    def _switch(self, source, saving, percent=None, before=None):
        before, first = before or self.now, self.source is None
        started = saving and not self.saving
        self._event("choices", now="save my game" if saving else source, battery=percent)
        self.source, self.saving = source, saving
        self._force = True
        # Not awaited: handing back the power is slow, and this can be the fan loop.
        jobs = [] if first else [self._hand_over(before)]
        if started:
            jobs.append(decky.emit("saving_started", percent))
        loop = asyncio.get_running_loop()
        self.tasks[2:] = [t for t in self.tasks[2:] if not t.done()] + [loop.create_task(j) for j in jobs]

    def _stop_saving(self):
        self.saving_stopped = True
        self._switch(self.source, False)

    def _extras(self):
        """What is switched off or dimmed while the battery is almost empty."""
        return [e for e in EXTRAS if self.saving and self.settings[f"save_{e}"]]

    def _watch_noise(self, now, temp, s):
        """Writes down every switch between roaring and quiet, with what was going on."""
        if self.rpm is None or temp is None or self._diagnosing():
            return
        loud = True if self.rpm >= LOUD_RPM and temp < 55 else False if self.rpm <= QUIET_RPM else None
        if loud is None or loud == self.loud:
            self._loud_since = None
            return
        self._loud_since = self._loud_since or now
        if now - self._loud_since < 10:
            return
        self.loud, self._loud_since = loud, None
        self._event("fan_loud" if loud else "fan_quiet", rpm=self.rpm, temp=temp, mode=self._mode,
                    override=self.full_speed, table_on=self.ec.switch(), plugged_in=s["ac_online"],
                    battery=s["battery_pct"], uptime=round(boottime()),
                    since_wake=None if self.woke_at is None else round(now - self.woke_at),
                    awake=self.ec.system_state(), chip=self.ec.chip_temps())
        self.states.keep("loud" if loud else "quiet", self.ec.snapshot(), rpm=self.rpm, temp=temp, mode=self._mode,
                         driving=self.fan.driving)

    def _watch_wake(self, now, temp):
        """Once, the roaring fan stopped after a wake-up and came back later. This
        records second by second what the chip was told and what it did."""
        if not self.ec_ok or self.woke_at is None or not self.wakes or now - self.woke_at > WAKE_LOG_S:
            return
        self.wakes[-1][1].append((round(now - self.woke_at), self.rpm, temp, self.ec.switch(), self.full_speed,
                                  self.ec.system_state(), self._mode, *self.ec.chip_temps().values()))

    async def _watch_stopped(self, now, temp):
        if self.rpm != 0 or temp is None or temp < STOPPED_HOT_C:
            self._stopped_since = None
            return
        if self._stopped_since is None:
            self._stopped_since = now
        elif now - self._stopped_since >= 10:
            self._event("fan_stopped_hot", temp=temp, driving=self.fan.driving)
            self._stopped_since = now + 120   # warn again in two minutes if it lasts
            await decky.emit("fan_stopped_hot", temp)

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
                if not self.supported or self._diagnosing():
                    continue
                if self.source is None:
                    continue      # the first look at the charger comes first
                for extra, ok in (await asyncio.to_thread(self.saver.sync, self._extras())).items():
                    self._event("battery_saver", extra=extra, on=extra in self.saver.changed, ok=ok)
                if self.settings["charge_limit"] and now - last_charge >= 60:
                    last_charge = now
                    self.power.limit_charge()
                if not any(self._enabled(p) for p in PARTS):
                    self._applied = self.applied_tdp = None
                    continue
                key, prof = self.now.profile()
                prof = dict(prof)
                if self._enabled("tdp"):
                    self._note_mode(now)     # so a press of the Legion button is not undone
                    key, prof = self.now.profile()
                    prof = dict(prof)
                    self._power_target(prof)
                if self._enabled("tdp") and "mode" not in prof and self.settings["heat_cap_enabled"]:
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
                elif now - last_check >= (CHECK_EVERY_S if self.insist else LOCKED_CHECK_S) and (
                        self.insist or self.kid.locked()):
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
        mode = prof.get("mode")
        self.applied_tdp = prof["tdp"] if self._enabled("tdp") and not mode else None
        self._event("power_applied", ok=ok, tdp=self.applied_tdp, mode=mode)

    def _woke_up(self, now):
        if self.woke_at is not None and now - self.woke_at < 5:
            return   # Steam and our own clock both noticed the same wake-up
        self.woke_at = now
        self.quiet_until = now + SETTLED_S
        self.os_mode = None
        self._event("woke_up", rpm=self.rpm, was_loud=self.loud)
        self.wakes.append((time.strftime("%m-%d %H:%M:%S"), []))
        if self.ec_ok and self.before_sleep:
            self.wakes[-1][1].append("changed in the chip: " + (
                "; ".join(hw.snapshot_diff(self.before_sleep, self.ec.snapshot())) or "nothing"))
        if self.ec_ok and not self._diagnosing():
            self.fan.reset(now)
        self._force = True

    # ------------------------------------------------------------ called by the panel
    async def get_state(self, source=None):
        source = self._which(source)
        shown = self._choices(self._data(source))
        key, prof = shown.profile()
        sets = self.settings["sets"]
        st = dict(self.stats)
        st["temp_avg"] = round(st.pop("temp_sum") / st["samples"], 1) if st["samples"] else None
        return {
            "version": getattr(decky, "DECKY_PLUGIN_VERSION", "?"),
            "supported": self.supported, "info": self.info,
            "ec_ok": self.ec_ok, "ec_error": self.ec.error if self.ec else None,
            "settings": {**{k: v for k, v in self.settings.items() if k != "sets"},
                         **{k: v for k, v in shown.data.items() if k != "profiles"},
                         "ac_profiles": False},   # only for the page of 1.9
            "source": {"in_use": self._which(None), "shown": source, "live": self._in_use(source),
                       "by": self.settings["switch_by"],
                       "follows": source in SOURCES and sets[source] is None and any(sets[k] for k in SOURCES),
                       "split": source in SOURCES and all(sets[k] for k in SOURCES)},
            "kid": self.kid.view(),
            # The sister app: None when it is not installed, else whether it is on.
            "sister": system.plugins(decky.DECKY_HOME).get(update.SISTER),
            "saving": {"on": self.saving, "stopped": self.saving_stopped,
                       "waiting": self.saver.waiting(self._extras())},
            "sensors": self.sensors, "rpm": self.rpm, "mode": self._mode,
            "mode_change": None if self.mode_change is None else {
                "was": self.mode_change["was"], "by_plugin": self.mode_change["by_plugin"],
                "ago": round(time.monotonic() - self.mode_change["at"])},
            "chip_states": {k: v["when"] for k, v in self.states.data.items()},
            "fan": {**self.fan.view(), "choice": shown.fan(), "guard_temp": GUARD_C,
                    "step_temps": STEP_TEMPS, "presets": PRESETS,
                    "modes": {}},   # only for the page of version 1.6.0, see gpu_modes
            "power": {
                "status": self.power_status, "ready": self.power.ready(),
                "key": key, "profile": prof, "has_game_profile": self._game_key() in shown["profiles"],
                "rails": self.power.rails(), "tdp_range": self.power.tdp_range(),
                "full": self.power.rail_targets(self.power.tdp_range()[1]),
                "gpu_range": self.power.gpu_range(),
                "gpu_modes": GPU_MODES,   # right after an update the page of 1.6.0 may still be open, and needs it
                "cpu": self.power.cpu_options(), "cap": self.heat.cap,
                "charge_supported": self.power.charge_type() is not None,
                "charge_type": self.power.charge_type(),
            },
            "game": self.game, "stats": st, "conflicts": self.conflicts,
            "chip_temps": self.ec.chip_temps() if self.ec_ok else None,
            "full_speed": self.full_speed,
            "override_contested": bool(self.full_speed) and len(self.override_cleared) >= OVERRIDE_TRIES,
            "report_path": self.report_path,
            "diag": {"running": self._diagnosing(), "stage": self.diag.stage if self.diag else None,
                     "done": self.diag.done if self.diag else 0, "result": self.diag.result if self.diag else None},
            "steamos_mode": self.steamos_mode, "game_mode": shown.game_mode(),
            "control": shown.control(),
            "legion_button": {"linux": "right", "windows": "left"}.get(self.os_mode),
            "import_sources": [],   # only for the page of 1.9
        }

    async def get_history(self):
        now = time.monotonic()
        return [[round(now - t), temp, rpm, req] for t, temp, rpm, req, _ in list(self.history)[::2]]

    @setting
    async def set_setting(self, name: str, value, source=None):
        """Every on/off switch and plain number in the panel."""
        s = self.settings
        if name in cfg.SET_NAMES:
            return await self._edit(source, {name: value}, lambda c: c.set(name, value))
        if name in cfg.BOOLS:
            value = bool(value)
        elif name in cfg.RANGES:
            lo, hi = cfg.RANGES[name]
            value = max(lo, min(hi, int(value)))
        else:
            return False
        if not self.supported and name in ("keep_override_off", "charge_limit"):
            return False
        before = self.now
        s[name] = value
        self._save()
        self._event("setting", name=name, value=value)
        if name == "save_game":
            self.saving_stopped = False
        if name in ("switch_level", "save_game", "save_game_level"):
            self._look_again(before)
        self._force = True
        if name == "charge_limit":
            if value:
                self.power.limit_charge()
            else:
                await asyncio.to_thread(self.power.restore, "charge")
        return True

    @setting
    async def follow_other(self, source=None):
        """Forget the choices for this source, and use those of the other one again."""
        sets, source = self.settings["sets"], self._which(source)
        if source not in SOURCES or not all(sets[k] for k in SOURCES):
            return False
        await self._stop_diagnosis()
        before = self.now
        sets[source] = None
        self._save()
        self._event("follows_other", source=source)
        if self.now.data is not before.data:
            await self._hand_over(before)
        return True

    @setting
    async def set_switch(self, by: str):
        """What decides which choices are used: always the same, the charger, or the
        battery level."""
        if by not in SWITCHES or not self.supported:
            return False
        await self._stop_diagnosis()
        if by == self.settings["switch_by"]:
            return True
        before, sets = self.now, self.settings["sets"]
        used = self._data(self._which(None))
        if used is not EMPTY and by == "same":              # start from what is used now
            sets["always"] = copy.deepcopy(used)
        elif used is not EMPTY and not any(sets[k] for k in SOURCES):
            sets["battery"] = copy.deepcopy(used)
        self.settings["switch_by"] = by
        self._save()
        self._event("setting", name="switch_by", value=by)
        self._look_again(before)
        return True

    def _look_again(self, before):
        """After a setting changed that decides which choices are used."""
        if self.source is None or self._diagnosing():
            return
        percent = self.sensors.get("battery_pct")
        source, saving = situation((None, False), self.settings, bool(self._ac), percent)
        saving = saving and not self.saving_stopped
        if (source, saving) != (self.source, self.saving):
            self._switch(source, saving, percent, before)

    @setting
    async def stop_saving(self):
        """Back to the own choices, although the battery is almost empty."""
        if self.saving:
            self._event("saving_stopped")
            self._stop_saving()
        return True

    @setting
    async def set_control(self, how: str, source=None):
        """Fan and power "together", "separate", or "off": everything back as it was."""
        return await self._edit(source, {"control": how}, lambda c: c.set_control(how))

    @setting
    async def set_game_mode(self, name: str, source=None):
        return await self._edit(source, {"choice": name}, lambda c: c.set_game_mode(name))

    @setting
    async def set_power(self, name: str, source=None):
        return await self._edit(source, {"power": name}, lambda c: c.set_power(name))

    @setting
    async def set_fan_preset(self, name: str, source=None):
        return await self._edit(source, {"fan": name}, lambda c: c.set_fan(name))

    @setting
    async def set_engine(self, part: str, value: str, source=None):
        return await self._edit(source, {part: value}, lambda c: c.set_engine(part, value))

    @setting
    async def set_steps(self, steps: list, source=None):
        return await self._edit(source, {"steps": steps}, lambda c: c.set_steps(steps))

    async def retry_fan(self):
        self.fan.reset(time.monotonic())
        self._event("retry")
        return True

    # ------------------------------------------------------------ full diagnosis
    def _diagnosing(self):
        return self.diag_task is not None and not self.diag_task.done()

    async def start_diagnosis(self):
        temp = self.sensors.get("control_temp")
        if self.kid.locked():
            return "locked"
        if not self.ec_ok:
            return "unavailable"
        if self._diagnosing():
            return "running"
        if self.game["appid"]:
            return "game"
        if temp is None or temp >= START_C:
            return "too_warm"
        self.diag = Diagnosis(self.ec, self.fan, self.power,
                              lambda: (time.monotonic(), self.sensors.get("control_temp"), self.rpm),
                              asyncio.sleep, override_mark(), self._event)
        self.diag_task = asyncio.get_running_loop().create_task(self._diagnose())
        return "started"

    async def _diagnose(self):
        self.fan.status = "checking"
        try:
            found = static_findings(self.info, self.sensors, self.ec.chip_temps())
            r = await self.diag.run()
            r["findings"] += found + [{"code": "other_tool", "name": c["name"]} for c in self.conflicts]
            self.fan.reset(time.monotonic())
            if r["conclusion"] not in ("works_now", "table_fixes_it", "override_was_stuck", "stopped"):
                self.fan.gave_up = "mismatch"   # do not start another round on a fan known not to listen
            await self.save_report()
            await decky.emit("diagnosis_done", r["conclusion"])
        except asyncio.CancelledError:
            self.fan.reset(time.monotonic())
            raise
        except Exception as e:
            decky.logger.exception("diagnosis error")
            self._event("error", where="diagnosis", error=f"{type(e).__name__}: {e}")
            self.fan.reset(time.monotonic())
        finally:
            self._force = True

    async def _stop_diagnosis(self):
        if self._diagnosing():
            self.diag_task.cancel()
            await asyncio.gather(self.diag_task, return_exceptions=True)
            self._event("diagnosis_cancelled")

    async def stop_diagnosis(self):
        await self._stop_diagnosis()
        return True

    async def set_full_speed(self, on: bool):
        if not self.supported or self.full_speed is None or (on and self.kid.locked()):
            return False      # switching a roaring fan off is always allowed
        await self._stop_diagnosis()
        if on and self.settings["keep_override_off"]:
            self.settings["keep_override_off"] = False   # asking for it wins
            self._save()
        ok = self.ec.set_full_speed(bool(on))
        self.full_speed = self.ec.full_speed()
        self._event("full_speed", asked=bool(on), now=self.full_speed)
        self.fan.reset(time.monotonic())
        return ok

    @setting
    async def set_profile_value(self, field: str, value, source=None):
        if field not in cfg.PROFILE_KEYS or not self.supported:
            return False
        if field == "tdp":
            lo, hi = self.power.tdp_range()
            value = max(lo, min(hi, int(value)))
        elif field.endswith("GpuFrequency"):
            lo, hi = self.power.gpu_range()
            value = max(lo, min(hi, int(value)))
        elif field in ("smt", "cpuBoost"):
            value = bool(value)
        elif value not in {"gpuMode": GPU_MODES, "cpuMode": CPU_MODES, "powerGovernor": self.power.cpu_options()["governors"],
                           "epp": self.power.cpu_options()["epps"]}[field]:
            return False
        return await self._edit(source, {field: value}, lambda c: c.set_value(field, value))

    @setting
    async def reset_game_profile(self, source=None):
        return await self._edit(source, {"game": "forgotten"}, lambda c: c["profiles"].pop(c.game, None) is not None)

    async def set_running_game(self, appid=None, name=None):
        appid = int(appid) if appid else None
        if appid != self.game["appid"]:
            self.game = {"appid": appid, "name": name}
            self.quiet_until = max(self.quiet_until, time.monotonic() + GAME_SETTLED_S)
            if appid:
                self.stats = self._new_stats()
            self._force = True
            self._event("game", appid=appid)
        return True

    async def reset_stats(self):
        self.stats = self._new_stats()
        return True

    async def on_suspend(self):
        self._event("suspend", rpm=self.rpm, mode=self._mode)
        self.before_sleep = self.ec.snapshot() if self.ec_ok else {}
        await self._stop_diagnosis()
        if self.ec_ok:
            self.fan.suspend(time.monotonic())
        if self._enabled("cpu") and self.settings["smt_before_sleep"]:
            self.power.set_smt(True)   # waking up with SMT off can misbehave
        return True

    async def on_resume(self):
        self._woke_up(time.monotonic())
        return True

    # ------------------------------------------------------------ Kid Mode
    async def kid_setup(self, pin: str):
        """A first or a new PIN."""
        new = not self.kid.on()
        ok = await asyncio.to_thread(self.kid.setup, pin)
        self._event("kid_mode", did="failed" if not ok else "on" if new else "new PIN")
        return ok

    async def kid_unlock(self, secret: str):
        how = await asyncio.to_thread(self.kid.unlock, secret)
        if how != "wait":
            self._event("kid_mode", did=how)
        return {"how": how, **self.kid.view()}

    async def kid_lock(self):
        self.kid.lock()
        return True

    async def kid_off(self):
        ok = self.kid.off()
        if ok:
            self._event("kid_mode", did="off")
        return ok

    # ------------------------------------------------------------ backups
    async def get_backups(self):
        def look():
            return {"places": [{"id": p["id"], "name": p["name"]} for p in self.backups.places()],
                    "backups": self.backups.list()}
        return await asyncio.to_thread(look)

    async def save_backup(self, place: str, name: str):
        """All settings and choices. The PIN is not one of them."""
        done = await asyncio.to_thread(self.backups.save, place, name, copy.deepcopy(self.settings),
                                       getattr(decky, "DECKY_PLUGIN_VERSION", "?"))
        self._event("backup", saved=done is not None)
        return done

    @setting
    async def restore_backup(self, place: str, name: str):
        found = await asyncio.to_thread(self.backups.load, place, name)
        if found is None:
            return False
        await self._stop_diagnosis()
        before, charge = self.now, self.settings["charge_limit"]
        # Whether the fan needs Custom mode was found out on the other device, if it was another one.
        self.settings = {**cfg.clean(found), "fan_needs_custom": False}
        self.saving_stopped = False
        self._save()
        self._event("backup", restored=True)
        if self.source is not None:
            percent = self.sensors.get("battery_pct")
            self._switch(*situation((None, False), self.settings, bool(self._ac), percent), percent, before)
        if charge and not self.settings["charge_limit"]:
            await asyncio.to_thread(self.power.restore, "charge")
        elif self.settings["charge_limit"] and self.supported:
            self.power.limit_charge()
        return True

    @setting
    async def delete_backup(self, place: str, name: str):
        return await asyncio.to_thread(self.backups.delete, place, name)

    # ------------------------------------------------------------ updates
    async def check_update(self, now: bool = False):
        """The panel asks this when it opens. GitHub itself is asked every six hours,
        or at once with `now`."""
        t = time.monotonic()
        version, error = getattr(decky, "DECKY_PLUGIN_VERSION", "?"), None
        if now or self.update["at"] is None or t - self.update["at"] >= UPDATE_EVERY_S:
            self.update["at"] = t
            try:
                self.update["latest"] = await asyncio.to_thread(update.latest)
            except update.UpdateError as e:
                error = str(e)
        latest = self.update["latest"]
        available = update.newer(latest, version)
        changes = await asyncio.to_thread(update.changes, version, latest) if now and available else []
        return {"latest": latest, "available": available, "error": error, "changes": changes}

    async def download_update(self):
        """Downloads and checks the new version. Decky does the installing."""
        try:
            r = await asyncio.to_thread(update.download, RUNTIME, getattr(decky, "DECKY_PLUGIN_VERSION", "?"))
        except update.UpdateError as e:
            self._event("update_failed", why=str(e))
            return {"error": str(e)}
        self._event("update_downloaded", version=r["version"])
        self.updating_at = time.monotonic()
        return r

    async def download_sister(self):
        """The same for Glowy Legion, for the first time."""
        if self.kid.locked():
            return {"error": "locked"}
        try:
            r = await asyncio.to_thread(update.download, RUNTIME, None, None, update.SISTER)
        except update.UpdateError as e:
            self._event("sister_failed", why=str(e))
            return {"error": str(e)}
        self._event("sister_downloaded", version=r["version"])
        return r

    async def save_report(self):
        now = time.monotonic()
        data = {
            "device": self.info,
            "now": {**self.sensors, "fan_rpm": self.rpm, "power_mode": self.power.mode()},
            "fan": {**self.fan.view(), "choice": self.now.fan(),
                    "switch": self.ec.switch() if self.ec_ok else None,
                    "table": self.ec.table() if self.ec_ok else None,
                    "full_speed_override": self.ec.full_speed() if self.ec_ok else None,
                    "chip_temps": self.ec.chip_temps() if self.ec_ok else None,
                    "chip_state": self.ec.chip_state() if self.ec_ok else None,
                    "chip_thinks_system_is": self.ec.system_state() if self.ec_ok else None},
            "kernel fan files": system.kernel_fans(self.sys) or "none found",
            "power": {"status": self.power_status, "rails": self.power.rails(), "gpu": self.power.gpu_level(),
                      "charge": self.power.charge_type(), **self.power.cpu_state()},
            "settings": {k: v for k, v in self.settings.items() if k != "sets"},
            "choices in use": "save my game" if self.saving else self.source,
            "changed by the battery saver": self.saver.changed or "nothing",
            **{f"choices, {k}": {n: v for n, v in s.items() if n != "profiles"} if s else "follows the other"
               for k, s in self.settings["sets"].items()},
            "temperatures": system.all_temps(self.sys),
            "background programs": ", ".join(system.helpers(self.sys)) or "none found",
            "controller shortcuts": self.os_mode or "not found",
            "mode SteamOS prefers": self.steamos_mode or "not found in its files",
            "other tools": ", ".join(c["name"] for c in self.conflicts) or "none found",
        }
        rows = [(round(now - t), *rest) for t, *rest in self.history]
        extra = []
        if self.diag:
            extra.append(("diagnosis", dump(self.diag.result).splitlines()))
            names = "second, stage, rpm, temp, table on, override, system, mode, " + ", ".join(hw.CHIP_TEMPS)
            extra.append(("diagnosis log", [names] + [", ".join(map(str, row)) for row in self.diag.log]))
            first = self.diag.snaps.get("firmware", {})
            extra.append(("diagnosis: chip bytes that changed, compared with firmware in control", [
                f"{stage}: " + ("; ".join(hw.snapshot_diff(first, snap)) or "nothing")
                for stage, snap in self.diag.snaps.items() if stage != "firmware"]))
        for when, rows_ in self.wakes:
            extra.append((f"woke up {when}: second, rpm, temp, table on, override, system, mode, "
                          + ", ".join(hw.CHIP_TEMPS),
                          [r if isinstance(r, str) else ", ".join(map(str, r)) for r in rows_]))
        if self.ec_ok:
            extra.append(("chip memory, loud against quiet", self.states.lines(hw.snapshot_diff)))
            snap = self.ec.snapshot()
            extra.append(("chip memory now", [f"{off:#x}: " + " ".join(f"{snap[off + i]:3}" for i in range(16))
                                              for off in snap if off % 16 == 0]))
        extra.append(("system log", await asyncio.to_thread(system.journal)))
        home = decky.DECKY_USER_HOME
        folder = os.path.join(home, "Desktop")
        folder = folder if os.path.isdir(folder) else home
        path = os.path.join(folder, time.strftime("steamy-legion-report-%Y%m%d-%H%M%S.txt"))
        with open(path, "x") as f:
            f.write(system.report(data, self.log.read(), rows, extra))
        owner = os.stat(home)
        os.chown(path, owner.st_uid, owner.st_gid)
        self.report_path = path
        return path
