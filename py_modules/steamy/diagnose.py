"""The full fan diagnosis: changes one thing at a time and watches the real RPM.

It answers, in one run: does the chip obey its table, does it obey the full speed
override, does any power mode make a difference, and does something switch the mode
back. Everything it touches is put back, also when it is stopped half way.
"""

import json
import os

from .fan import HOT_FLOOR, RPM_PER_LEVEL, nearest_step

# A different level on every step, so the RPM reveals which step the chip is on. The
# second table moves only the hot steps: if the RPM moves too, the chip follows the
# table and thinks it is hot; if it does not, the table is being ignored.
TABLE_1 = [40, 46, 52, 58, 64, 79, 87, 93, 100, 110]
TABLE_2 = [40, 46, 52, 58, 64, 89, 97, 103, 110, 115]
STOP_C = 70
START_C = 65
LOUD_RPM = 5500
MOVED = 250          # smaller RPM changes are noise
HOLD_S = 20
MAX_HOLD_S = 45
MODES = ("low-power", "balanced", "performance")


class Stop(Exception):
    pass


class Diagnosis:
    def __init__(self, ec, fan, power, sample, sleep, marker, event):
        self.ec, self.fan, self.power = ec, fan, power
        self.sample = sample      # () -> (monotonic seconds, control temperature, rpm)
        self.sleep = sleep
        self.marker = marker      # exists only while we may have the override on
        self.event = event
        self.stage = None
        self.done = 0
        self.log = []
        self.snaps = {}           # stage -> chip snapshot at its end
        self.result = None

    @staticmethod
    def cleanup(ec, marker, event):
        """After a crash in the middle of the override test."""
        if os.path.exists(marker):
            ok = ec.set_full_speed(False)
            os.remove(marker)
            event("override_cleanup", ok=ok)

    async def _watch(self, stage, seconds=HOLD_S, longest=MAX_HOLD_S, each=None, stop=None):
        """Waits until the RPM settles. Returns the average of the last five seconds."""
        self.stage, self.done = stage, self.done + 1
        rpms, n = [], 0
        while True:
            await self.sleep(1)
            now, temp, rpm = self.sample()
            n += 1
            self.log.append((round(now), stage, rpm, temp, self.ec.switch(), self.ec.full_speed(),
                             self.ec.system_state(), self.power.mode(), *self.ec.chip_temps().values()))
            if temp is None or temp >= STOP_C:
                raise Stop("temperature")
            if rpm is None:
                raise Stop("no_rpm")
            if each:
                each(now)
            if stop and stop(n):
                break
            rpms = (rpms + [rpm])[-5:]
            if n >= seconds and (max(rpms) - min(rpms) <= 200 or n >= longest):
                break
        self.snaps[stage] = self.ec.snapshot()
        return round(sum(rpms) / len(rpms)) if rpms else None

    async def run(self):
        r = {"findings": []}
        mode, rails = self.power.mode(), self.power.rails()
        self.event("diagnosis_started", mode=mode)
        try:
            await self._run(r, mode)
            r["conclusion"] = conclude(r)
        except Stop as e:
            r["conclusion"] = "stopped"
            r["why"] = str(e)
        finally:
            self._put_back(mode, rails, r)
            self.stage = None
        self.result = r
        self.event("diagnosis_result", **{k: v for k, v in r.items() if k != "findings"})
        return r

    def _put_back(self, mode, rails, r):
        self.fan.release()
        if os.path.exists(self.marker):
            self.ec.set_full_speed(False)
            os.remove(self.marker)
        if mode and (self.power.mode() != mode or (mode == "custom" and self.power.rails() != rails)):
            r["mode_restored"] = self.power.put_mode(mode, rails)

    async def _run(self, r, mode):
        ec, fan = self.ec, self.fan
        r["override"] = ec.full_speed()
        fan.release()
        r["firmware_rpm"] = await self._watch("firmware")

        # --- the override
        if r["override"]:
            ec.set_full_speed(False)     # stuck on: this is the repair, so it stays off
            r["override_cleared_rpm"] = await self._watch("override_off")
            r["override_came_back"] = bool(ec.full_speed())
        elif r["override"] is False:
            os.makedirs(os.path.dirname(self.marker), exist_ok=True)
            with open(self.marker, "w") as f:
                f.write("on")
            ec.set_full_speed(True)
            r["override_on_rpm"] = await self._watch("override_on")
            ec.set_full_speed(False)
            os.remove(self.marker)
            r["after_override_rpm"] = await self._watch("override_off")

        # --- the table
        def hold(table):
            misses = [0]

            def each(now):
                misses[0] = 0 if fan.write_table(table, now) else misses[0] + 1
                if misses[0] >= 3:
                    raise Stop("write_failed")
            return each
        first = r["table_1_rpm"] = await self._watch("table_1", each=hold(TABLE_1))
        step = nearest_step(first, TABLE_1, 300)
        if step is not None and step <= 4:
            r["table"], r["step"] = "cool", step + 1
        elif first < TABLE_1[5] * RPM_PER_LEVEL - 300:
            r["table"] = "ignored"
        else:
            second = r["table_2_rpm"] = await self._watch("table_2", each=hold(TABLE_2))
            if second - first >= 200:
                hot = nearest_step(first, TABLE_1, 450)
                r["table"], r["step"] = "hot", None if hot is None else hot + 1
            else:
                r["table"] = "ignored"
        fan.release()

        # --- the power modes, and whether something switches them back
        r["modes"] = {}
        for m in MODES:
            if m not in self.power.modes():
                continue
            if not self.power.put_mode(m) or self.power.mode() != m:
                r["modes"][m] = {"refused": True}
                continue
            changed = []

            def reverted(n, m=m, changed=changed):
                if self.power.mode() != m:
                    changed.append((n, self.power.mode()))
                return bool(changed)
            rpm = await self._watch(f"mode_{m}", stop=reverted)
            r["modes"][m] = {"rpm": rpm}
            if changed:
                r["modes"][m].update(reverted_after=changed[0][0], reverted_to=changed[0][1])


def readings(r):
    """Every RPM measured while something different was being asked of the fan."""
    keys = ("firmware_rpm", "override_cleared_rpm", "override_on_rpm", "after_override_rpm",
            "table_1_rpm", "table_2_rpm")
    return ([r[k] for k in keys if r.get(k) is not None]
            + [m["rpm"] for m in r.get("modes", {}).values() if m.get("rpm") is not None])


def conclude(r):
    """One word for what the whole run points at, most certain first."""
    if r["override"]:
        if r["override_came_back"]:
            return "override_returns"
        if r["override_cleared_rpm"] < r["firmware_rpm"] - 1000:
            return "override_was_stuck"
    if r["table"] == "cool":
        return "works_now" if r["firmware_rpm"] < LOUD_RPM else "table_fixes_it"
    if r["table"] == "hot":
        return "chip_thinks_hot"
    values = readings(r)
    if max(values) - min(values) < MOVED * 2:
        return "nothing_moves_it" if min(values) >= LOUD_RPM else "table_ignored"
    quiet = [m for m, v in r["modes"].items() if v.get("rpm") is not None and v["rpm"] < r["firmware_rpm"] - 1000]
    if quiet and r["firmware_rpm"] >= LOUD_RPM:
        r["quiet_modes"] = quiet
        return "mode_matters"
    return "table_ignored"


def static_findings(info, sensors, chip_temps):
    """Things a single look can tell, without touching anything."""
    out = []
    bios, ec = info.get("bios_release"), info.get("ec_release")
    if bios and ec and bios != ec:
        out.append({"code": "ec_version", "bios": bios, "ec": ec})
    cpu = sensors.get("control_temp")
    for name, t in (chip_temps or {}).items():
        # 0 and 255 mean "not fitted" on this kind of chip.
        if cpu is not None and t not in (None, 0, 255) and t >= max(60, cpu + 20):
            out.append({"code": "sensor_hot", "name": name, "temp": t, "cpu": round(cpu)})
    return out


assert all(v >= f for t in (TABLE_1, TABLE_2) for v, f in zip(t, HOT_FLOOR) if f)


def dump(r):
    return json.dumps(r, indent=1, sort_keys=True)
