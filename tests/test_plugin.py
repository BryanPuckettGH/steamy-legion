"""The whole backend against the pretend device, on a fast clock."""

import asyncio
import time
import types

import pytest
from fakes import FakeEC, legion_go, put

import main

real_sleep = asyncio.sleep


class World:
    def __init__(self, tmp_path, monkeypatch, product="83E1", mode="balanced", **ec):
        self.root, self.now, self.ec = tmp_path / "root", 1000.0, FakeEC(**ec)
        self.sys = legion_go(self.root, product=product, mode=mode)
        for name, value in {"SETTINGS": tmp_path / "s/settings.json", "SETTINGS_ROOT": tmp_path, "RUNTIME": tmp_path / "run"}.items():
            monkeypatch.setattr(main, name, str(value))
        monkeypatch.setattr(main.hw, "Sys", lambda log=None: self.sys)
        monkeypatch.setattr(main.hw, "EC", lambda log=None: self.ec)
        # A stand-in module: patching the real one would stop asyncio's own clock.
        clock = types.SimpleNamespace(monotonic=lambda: self.now, time=time.time, strftime=time.strftime)
        monkeypatch.setattr(main, "time", clock)
        monkeypatch.setattr(main, "boottime", lambda: self.now)
        (tmp_path / "run").mkdir(exist_ok=True)
        monkeypatch.setitem(main.KidMode.__init__.__globals__, "RUN", str(tmp_path / "run"))
        monkeypatch.setattr(main.decky, "DECKY_USER_HOME", str(tmp_path))
        monkeypatch.setattr(main.system, "journal", lambda: ["a line"])
        monkeypatch.setattr(main.Plugin, "_shutting_down", staticmethod(lambda: False))
        self.waiting = []

        async def sleep(_):
            fut = asyncio.get_running_loop().create_future()
            self.waiting.append(fut)
            await fut
        fake = type("A", (), {k: getattr(asyncio, k) for k in ("CancelledError", "get_running_loop", "to_thread", "gather")})
        fake.sleep = staticmethod(sleep)
        monkeypatch.setattr(main, "asyncio", fake)

    def loops(self):
        return 3 if self.plugin._diagnosing() else 2

    async def start(self):
        p = self.plugin = main.Plugin()
        await p._main()
        p.power.delay = 0
        return p

    async def run(self, seconds):
        for _ in range(seconds):
            for _ in range(500):
                if len(self.waiting) >= self.loops():
                    break
                await real_sleep(0.001)
            self.now += 1
            self.ec.step()
            waiting, self.waiting = self.waiting, []
            for f in waiting:
                if not f.done():
                    f.set_result(None)
            await real_sleep(0)
        for _ in range(500):
            if len(self.waiting) >= self.loops():
                return
            await real_sleep(0.001)


@pytest.fixture
def world(tmp_path, monkeypatch):
    return lambda **kw: World(tmp_path, monkeypatch, **kw)


def test_fresh_install_writes_nothing(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(150)
        await p.get_state()
        await p._unload()
        assert w.sys.writes == [] and w.ec.ops == []
    asyncio.run(go())


def test_other_models_are_read_only(world):
    async def go():
        w = world(product="83N0")
        p = await w.start()
        for name, v in (("fan_enabled", True), ("power_owner", "app"), ("charge_limit", True)):
            assert not await p.set_setting(name, v)
        assert await p.start_diagnosis() == "unavailable"
        await p.set_fan_preset("loud")
        assert not await p.set_game_mode("aaa")
        await w.run(20)
        assert p.ec is None and w.sys.writes == [] and w.ec.ops == []
    asyncio.run(go())


def test_everything_on_then_uninstall(world):
    async def go():
        w = world()
        p = await w.start()
        for name, v in (("fan_enabled", True), ("charge_limit", True)):
            assert await p.set_setting(name, v)
        assert await p.set_game_mode("own")
        assert await p.set_engine("gpu", "BATTERY") and await p.set_engine("cpu", "battery")
        await p.set_profile_value("tdp", 12)
        await w.run(70)
        st = await p.get_state()
        assert st["fan"]["status"] == "ok" and st["power"]["status"] == "ok"
        assert st["mode"] == "custom" and set(st["power"]["rails"].values()) == {12}
        assert p.power.charge_type() == "Long_Life" and p.power.gpu_level() == "low"
        await p._unload()
        await p._uninstall()
        assert w.ec.switch() == 0 and p.power.mode() == "balanced"
        assert p.power.gpu_level() == "auto" and p.power.cpu_state()["cpuBoost"]
        assert p.power.charge_type() == "Standard"
    asyncio.run(go())


def test_steamos_owner_never_touches_mode_or_tdp(world):
    async def go():
        w = world()
        p = await w.start()
        await p.set_setting("fan_enabled", True)
        await w.run(30)
        for mode in ("low-power", "performance", "custom", "balanced"):
            put(w.root, "/sys/class/platform-profile/platform-profile-0/profile", mode)
            w.ec._switch = 0
            await w.run(40)
            assert p.fan.status == "ok" and p.power.mode() == mode
        assert w.sys.writes == []
    asyncio.run(go())


def test_mode_change_is_corrected_then_left_alone(world):
    async def go():
        w = world()
        p = await w.start()
        await p.set_game_mode("indie")
        await w.run(5)
        put(w.root, MODE, "custom")
        await w.run(8)
        assert p.power.mode() == "low-power"
        for _ in range(60):
            put(w.root, MODE, "custom")
            await w.run(1)
        assert p.power_status == "contested"
        n = len(w.sys.writes)
        await w.run(60)
        assert len(w.sys.writes) == n
    asyncio.run(go())


def test_per_game_fan_and_tdp(world):
    async def go():
        w = world()
        p = await w.start()
        await p.set_game_mode("own")
        await p.set_profile_value("tdp", 10)
        await p.set_setting("sync_fan", False)
        await p.set_running_game(730, "Game")
        await p.set_profile_value("tdp", 25)
        await p.set_fan_preset("loud")
        await w.run(5)
        assert p.fan.requested == 20 and p.power.rails()["ppt_pl1_spl"] == 25
        await p.set_running_game(None, None)
        await w.run(5)
        assert p.fan.requested == 0 and p.power.rails()["ppt_pl1_spl"] == 10
        again = main.cfg.load(main.SETTINGS)
        assert again["sets"]["battery"]["profiles"]["730"]["fan"] == "loud"
    asyncio.run(go())


def test_loop_error_hands_the_fan_back(world, monkeypatch):
    async def go():
        w = world()
        p = await w.start()
        await p.set_setting("fan_enabled", True)
        await w.run(5)
        monkeypatch.setattr(main.hw, "read_sensors", lambda s: 1 / 0)
        await w.run(10)
        assert w.ec.switch() == 0 and p.fan.gave_up == "error"
    asyncio.run(go())


def test_report(world):
    async def go():
        w = world(ignores=7260, rpm=7260)
        p = await w.start()
        await p.set_setting("fan_enabled", True)
        await w.run(150)
        text = open(await p.save_report()).read()
        assert "gave_up reason=mismatch" in text and "bios: TEST" in text and "7260" in text
    asyncio.run(go())


def test_stuck_override_is_shown_and_cleared_only_on_request(world):
    async def go():
        w = world(rpm=7300)
        w.ec.override = True
        p = await w.start()
        await p.set_setting("fan_enabled", True)
        await w.run(120)
        assert (await p.get_state())["full_speed"] is True
        assert p.fan.gave_up and ("full_speed", False) not in w.ec.ops
        assert await p.set_full_speed(False)
        await w.run(60)
        assert p.fan.status == "ok"
    asyncio.run(go())


MODE = "/sys/class/platform-profile/platform-profile-0/profile"
GPU = "/sys/class/drm/card0/device/power_dpm_force_performance_level"


async def diagnose(w, p, seconds=420):
    assert await p.start_diagnosis() == "started"
    for _ in range(seconds):
        await w.run(1)
        if not p._diagnosing():
            break
    assert not p._diagnosing()
    return p.diag.result


def loud_only_in_custom(w):
    return lambda: w.sys.read(MODE) == "custom"


@pytest.mark.parametrize("ec,conclusion", [
    (dict(rpm=375), "works_now"),
    (dict(chip_step=8, rpm=7284), "chip_thinks_hot"),
    (dict(stuck=True, rpm=7284), "nothing_moves_it"),
    (dict(ignores=7284, rpm=7284), "table_ignored"),
    (dict(override=True, rpm=8200), "override_was_stuck"),
    (dict(override=True, override_returns=True, rpm=8200), "override_returns"),
    (dict(firmware_loud=lambda: True, rpm=7284), "table_fixes_it"),
])
def test_diagnosis_tells_the_causes_apart(world, ec, conclusion):
    async def go():
        extra = {k: ec[k] for k in ("stuck", "override", "override_returns", "firmware_loud") if k in ec}
        w = world(mode="custom", **{k: v for k, v in ec.items() if k not in extra})
        for k, v in extra.items():
            setattr(w.ec, k, v)
        p = await w.start()
        await w.run(3)
        before = p.power.rails()
        r = await diagnose(w, p)
        assert r["conclusion"] == conclusion
        assert w.ec.switch() == 0 and p.power.mode() == "custom" and p.power.rails() == before
        assert w.ec.full_speed() is (conclusion == "override_returns")
        text = open(p.report_path).read()
        assert "== diagnosis log" in text and "mode_balanced" in text and "a line" in text
    asyncio.run(go())


def test_diagnosis_spots_a_mode_that_matters_and_one_that_is_switched_back(world):
    async def go():
        w = world(mode="custom", ignores=None, rpm=7284)
        loud = loud_only_in_custom(w)
        w.ec.firmware_loud = loud
        original = w.ec.step

        def step(seconds=1):       # a firmware that ignores the table in Custom
            w.ec.ignores = 7284 if loud() else 2000
            original(seconds)
        w.ec.step = step
        p = await w.start()
        await w.run(3)
        await p.start_diagnosis()
        reverted = False
        while p._diagnosing():
            await w.run(1)
            if p.diag.stage == "mode_performance" and not reverted and len(p.diag.log) and p.diag.log[-1][1] == "mode_performance":
                reverted = True
                put(w.root, MODE, "custom")
        r = p.diag.result
        assert r["conclusion"] == "mode_matters" and "balanced" in r["quiet_modes"]
        assert r["modes"]["performance"]["reverted_to"] == "custom"
    asyncio.run(go())


@pytest.mark.parametrize("stage", ["override_on", "table_1", "mode_balanced"])
def test_diagnosis_puts_everything_back_when_stopped(world, stage):
    async def go():
        for how in ("stop", "hot", "suspend", "unload"):
            w = world(mode="custom", rpm=3000)
            p = await w.start()
            await w.run(2)
            assert await p.start_diagnosis() == "started"
            while p.diag.stage != stage:
                await w.run(1)
            if how == "hot":
                put(w.root, "/sys/class/hwmon/hwmon0/temp1_input", 75000)
                await w.run(4)
                assert p.diag.result["why"] == "temperature"
            else:
                await {"stop": p.stop_diagnosis, "suspend": p.on_suspend, "unload": p._unload}[how]()
            assert not p._diagnosing() and w.ec.switch() == 0 and not w.ec.override
            assert p.power.mode() == "custom"
            await p._unload()
    asyncio.run(go())


def test_crash_during_the_override_test_is_cleaned_up(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(2)
        await p.start_diagnosis()
        while p.diag.stage != "override_on":
            await w.run(1)
        assert w.ec.override
        p2 = main.Plugin()          # killed: nothing was put back
        await p2._main()
        assert not w.ec.override
    asyncio.run(go())


def test_diagnosis_needs_a_cool_idle_device(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(2)
        await p.set_running_game(5, "Game")
        assert await p.start_diagnosis() == "game"
        await p.set_running_game(None, None)
        put(w.root, "/sys/class/hwmon/hwmon0/temp1_input", 66000)
        await w.run(2)
        assert await p.start_diagnosis() == "too_warm"
    asyncio.run(go())


def test_after_a_bad_diagnosis_no_new_attempts_start(world):
    async def go():
        w = world(rpm=7284, ignores=7284)
        p = await w.start()
        await p.set_setting("fan_enabled", True)
        await w.run(3)
        await diagnose(w, p)
        n = len(w.ec.ops)
        await w.run(60)
        assert p.fan.status == "gave_up" and len(w.ec.ops) == n
    asyncio.run(go())


def test_noise_is_written_down_and_survives_a_restart(world):
    async def go():
        w = world(rpm=7284, ignores=7284)
        p = await w.start()
        await w.run(15)
        w.ec.ignores = 0
        await w.run(40)
        codes = [c for _, c, _ in main.system.History(p.log.path).read()]
        assert codes.index("fan_loud") < codes.index("fan_quiet") and codes.count("fan_loud") == 1
    asyncio.run(go())


def test_steamos_default_mode_and_static_findings(tmp_path):
    from steamy.diagnose import static_findings
    s = legion_go(tmp_path)
    assert main.system.steamos_default_mode(s) is None
    put(tmp_path, "/usr/share/steamos-manager/devices/legion.toml",
        'dmi.product_name = "83E1"\n[performance_profile]\nsuggested_default = "custom"\n')
    assert main.system.steamos_default_mode(s) == "custom"
    found = static_findings({"bios_release": "1.40", "ec_release": "1.35"}, {"control_temp": 38}, {"A": 85, "B": 39, "C": 255})
    assert [f["code"] for f in found] == ["ec_version", "sensor_hot"]


def test_loud_and_quiet_chip_states_are_compared(world):
    async def go():
        w = world(rpm=7284, ignores=7284, mode="custom")
        p = await w.start()
        await w.run(15)
        w.ec.ignores, w.ec.system = 0, "sleep"
        await w.run(40)
        assert set((await p.get_state())["chip_states"]) == {"loud", "quiet"}
        await p._unload()
        p = await w.start()      # both survive a restart
        text = open(await p.save_report()).read()
        assert "0x353 sleep and awake flags: 1 -> 2" in text and "chip memory now" in text
    asyncio.run(go())


def test_a_wake_up_is_recorded_once(world):
    async def go():
        w = world(rpm=7284, ignores=7284)
        p = await w.start()
        await w.run(5)
        await p.on_suspend()
        w.ec.system = "sleep"
        await p.on_resume()
        await p.on_resume()
        w.ec.ignores = 0
        await w.run(200)
        assert len(p.wakes) == 1
        rows = p.wakes[0][1]
        assert "sleep and awake flags" in rows[0] and rows[-1][1] == 0 and 175 <= len(rows) <= 183
        assert "== woke up" in open(await p.save_report()).read()
    asyncio.run(go())


def test_a_standing_fan_is_only_a_problem_when_hot(world, monkeypatch):
    async def go():
        sent = []

        async def emit(*a):
            sent.append(a[0])
        monkeypatch.setattr(main.decky, "emit", emit)
        w = world(rpm=0, ignores=0)
        p = await w.start()
        await w.run(60)
        assert "fan_stopped_hot" not in sent
        put(w.root, "/sys/class/hwmon/hwmon0/temp1_input", 82000)
        await w.run(60)
        assert sent.count("fan_stopped_hot") == 1
    asyncio.run(go())


def test_mode_changes_name_who_did_it(world):
    async def go():
        w = world(mode="balanced")
        p = await w.start()
        await w.run(3)
        put(w.root, MODE, "custom")
        await w.run(3)
        change = (await p.get_state())["mode_change"]
        assert change["was"] == "balanced" and not change["by_plugin"]
        put(w.root, MODE, "balanced")
        await w.run(3)
        await p.set_game_mode("own")
        await w.run(3)
        assert p.power.mode() == "custom" and (await p.get_state())["mode_change"]["by_plugin"]
        await p.set_setting("power_owner", "steamos")      # puts Balanced back
        await w.run(3)
        change = (await p.get_state())["mode_change"]
        assert change["was"] == "custom" and change["by_plugin"]
        put(w.root, MODE, "custom")
        await w.run(3)
        assert not (await p.get_state())["mode_change"]["by_plugin"]
    asyncio.run(go())


def test_snapshot_leaves_out_the_battery_serial_number():
    assert not set(range(0x360, 0x380)) & set(main.hw.SNAPSHOT)


def test_the_override_is_kept_off_only_when_asked(world):
    async def go():
        w = world(rpm=8200)
        w.ec.override = True
        p = await w.start()
        await w.run(5)
        assert w.ec.override and w.ec.ops == []
        await p.set_setting("keep_override_off", True)
        await w.run(30)
        assert not w.ec.override and w.ec.rpm() < 1000
        put(w.root, "/sys/class/hwmon/hwmon0/temp1_input", 85000)
        w.ec.override = True
        await w.run(5)
        assert w.ec.override            # hot: leave it alone
        put(w.root, "/sys/class/hwmon/hwmon0/temp1_input", 45000)
        await w.run(5)
        assert not w.ec.override
        await p.set_full_speed(True)    # asking for it wins
        await w.run(15)
        assert w.ec.override and not p.settings["keep_override_off"]
    asyncio.run(go())


def test_an_override_that_keeps_returning_is_not_fought_forever(world):
    async def go():
        w = world(rpm=8200)
        w.ec.override = w.ec.override_returns = True
        p = await w.start()
        await p.set_setting("keep_override_off", True)
        await w.run(300)
        assert w.ec.ops.count(("full_speed", False)) == main.OVERRIDE_TRIES
        assert (await p.get_state())["override_contested"]
    asyncio.run(go())


def test_quiet_stops_the_fan_when_cool_and_not_when_warm(world):
    async def go():
        w = world(rpm=2000)
        p = await w.start()
        await p.set_fan_preset("quiet")
        await p.set_setting("fan_enabled", True)
        await w.run(60)
        assert w.ec.rpm() == 0 and p.fan.status == "ok"
        put(w.root, "/sys/class/hwmon/hwmon0/temp1_input", 65000)
        await w.run(60)
        assert w.ec.rpm() == 3000 and p.fan.status == "ok"
    asyncio.run(go())


def test_power_and_fan_can_be_set_apart(world):
    async def go():
        w = world(mode="custom", rpm=3200)
        p = await w.start()
        await p.set_game_mode("middle")
        await w.run(40)
        assert p.power.mode() == "balanced" and p.fan.requested == 20
        await p.set_setting("sync_fan", False)
        assert p.now.fan() == "balanced"            # nothing jumps
        await p.set_fan_preset("quiet")
        await w.run(40)
        assert p.power.mode() == "balanced" and p.fan.requested == 0
        await p.set_game_mode("full")
        await w.run(10)
        assert p.now.fan() == "quiet"
        assert p.power.rails() == {"ppt_pl3_fppt": 41, "ppt_pl2_sppt": 35, "ppt_pl1_spl": 30}
        await p.set_setting("sync_fan", True)
        assert p.now.fan() == "loud"
        await p.set_game_mode("own")                    # own watts and own fan speed go together
        assert p.now.control() == "separate" and p.now.fan() == "loud"
    asyncio.run(go())


@pytest.mark.parametrize("only_custom", [False, True])
def test_the_legion_button_steps_through_the_choices(world, only_custom):
    async def go():
        w = world(mode="balanced", rpm=1000)
        p = await w.start()
        await p.set_game_mode("indie")
        p.settings["fan_needs_custom"] = only_custom
        await w.run(5)
        put(w.root, MODE, "performance")
        await w.run(8)
        assert p.now.power() == "indie"             # just started: that is SteamOS, not a person
        await w.run(60)
        order = ["low-power", "balanced", "performance", "custom"]
        for want in ("middle", "aaa", "full", "indie", "middle"):
            put(w.root, MODE, order[(order.index(p.power.mode()) + 1) % 4])   # what the firmware does
            await w.run(8)
            assert p.now.power() == want and p.power_status == "ok"
    asyncio.run(go())


def test_power_does_not_fight_steam_forever(world):
    async def go():
        w = world(mode="custom")
        p = await w.start()
        await p.set_game_mode("indie")
        for _ in range(60):
            await w.run(1)
            put(w.root, MODE, "custom")
        assert p.power_status == "contested"
        n = len(w.sys.writes)
        await w.run(30)
        assert len(w.sys.writes) == n
    asyncio.run(go())


def test_three_game_modes(world):
    async def go():
        w = world(mode="custom", rpm=3200)
        p = await w.start()
        await w.run(2)
        rails = p.power.rails()
        assert (await p.get_state())["game_mode"] == "off"
        for name, mode in (("indie", "low-power"), ("middle", "balanced"), ("aaa", "performance")):
            assert await p.set_game_mode(name)
            w.ec._switch = 0          # the real firmware drops the table on every mode change
            await w.run(45)
            assert p.power.mode() == mode and w.ec.switch() == 1 and p.fan.status == "ok"
            assert (await p.get_state())["game_mode"] == name
        await p.set_running_game(7, "Small Game")
        await p.set_game_mode("indie")
        await w.run(5)
        assert p.power.mode() == "low-power"
        await p.set_running_game(None, None)
        await w.run(5)
        assert p.power.mode() == "performance"      # the usual choice is back
        await p.set_game_mode("off")
        assert w.ec.switch() == 0 and p.power.mode() == "custom" and p.power.rails() == rails
        assert (await p.get_state())["game_mode"] == "off" and not await p.set_game_mode("x")
    asyncio.run(go())


def test_a_fan_that_only_listens_in_custom_still_gets_quiet(world):
    async def go():
        w = world(mode="balanced", rpm=3200)
        put(w.root, "/sys/class/hwmon/hwmon0/temp1_input", 55000)
        original = w.ec.step

        def step(seconds=1):
            w.ec.ignores = None if w.sys.read(MODE) == "custom" else 3700
            original(seconds)
        w.ec.step = step
        p = await w.start()
        await p.set_game_mode("indie")
        await w.run(240)
        assert p.settings["fan_needs_custom"] and p.power.mode() == "custom"
        assert set(p.power.rails().values()) == {8} and p.fan.status == "ok" and w.ec.rpm() < 1500
        await p.set_game_mode("aaa")
        await w.run(45)
        assert set(p.power.rails().values()) == {20} and p.fan.status == "ok"
    asyncio.run(go())


def test_controller_shortcut_side(world):
    async def go():
        w = world()
        put(w.root, "/sys/bus/hid/devices/0003:17EF:61EB.0002/os_mode", "linux")
        p = await w.start()
        await w.run(3)
        assert (await p.get_state())["legion_button"] == "right"
    asyncio.run(go())


def test_the_page_of_the_version_before_does_not_crash(world):
    """Right after an update Decky can still show the old page, on the new backend."""
    async def go():
        p = await world().start()
        state = await p.get_state()
        assert "BATTERY" in state["power"]["gpu_modes"] and state["fan"]["modes"] == {}
    asyncio.run(go())


def test_one_question_decides_what_is_controlled(world):
    async def go():
        w = world(mode="custom", rpm=3200)
        p = await w.start()
        rails = p.power.rails()

        async def shown():
            await w.run(6)
            s = await p.get_state()
            return s["control"], s["game_mode"]
        assert await shown() == ("off", "off")
        assert await p.set_control("together") and await shown() == ("together", "middle")
        assert p.power.mode() == "balanced" and w.ec.switch() == 1
        await p.set_game_mode("aaa")
        assert await shown() == ("together", "aaa")
        await p.set_control("separate")                 # starts from what was in force
        assert await shown() == ("separate", "aaa") and p.now.fan() == "loud"
        await p.set_fan_preset("quiet")
        assert await shown() == ("separate", "aaa") and p.fan.requested == 0
        await p.set_power("own")
        await p.set_profile_value("tdp", 9)
        await w.run(6)
        assert p.power.rails()["ppt_pl1_spl"] == 9 and p.now.fan() == "quiet"
        await p.set_control("together")                 # own watts turn into the closest choice
        assert await shown() == ("together", "indie") and p.power.mode() == "low-power"
        await p.set_control("separate")
        await p.set_fan_preset("device")
        assert await shown() == ("separate", "own") and w.ec.switch() == 0
        await p.set_fan_preset("loud")
        await p.set_power("steamos")
        assert await shown() == ("separate", None) and w.ec.switch() == 1
        assert p.power.mode() == "custom" and p.power.rails() == rails
        await p.set_engine("gpu", "MAX")
        await p.set_control("off")
        assert await shown() == ("off", "off")
        assert w.ec.switch() == 0 and not p.now["gpu_enabled"] and w.sys.read(GPU) == "auto"
        assert not await p.set_control("x") and not await p.set_power("x")
    asyncio.run(go())


def test_leaving_both_to_the_device_is_off(world):
    async def go():
        p = await world().start()
        await p.set_control("separate")
        await p.set_fan_preset("device")
        await p.set_power("steamos")
        assert p.now.control() == "off"
        await p.set_control("separate")                 # and picking it again starts both
        assert p.now["fan_enabled"] and p.now["power_owner"] == "app" and p.now.control() == "separate"
    asyncio.run(go())


def test_together_keeps_graphics_and_processor_automatic(world):
    async def go():
        w = world(mode="custom")
        p = await w.start()
        await p.set_control("separate")
        before = p.power.cpu_state()
        await p.set_engine("gpu", "MAX")
        await p.set_engine("cpu", "battery")
        await w.run(6)
        assert w.sys.read(GPU) == "high" and p.power.cpu_state() != before
        await p.set_control("together")
        await w.run(20)
        assert w.sys.read(GPU) == "auto" and p.power.cpu_state() == before and p.power_status == "ok"
        assert not await p.set_engine("gpu", "BATTERY")
        await p.set_control("separate")                 # and the earlier picks are still there
        await w.run(6)
        assert w.sys.read(GPU) == "high" and p.power.cpu_state() != before
    asyncio.run(go())


def test_an_own_curve_is_kept_and_used(world):
    async def go():
        w = world(rpm=3200)
        p = await w.start()
        await p.set_control("separate")
        mine = [10, 30, 35, 55, 90, 100]
        assert await p.set_steps(mine) and p.now.fan() == "balanced"      # drawing alone changes nothing
        assert await p.set_fan_preset("custom")
        await w.run(30)
        assert p.fan.requested == 10 and p.fan.status == "ok"
        await p.set_fan_preset("quiet")
        await p.set_fan_preset("custom")
        assert p.now["steps"] == mine
        await p.set_steps([0, 0, 0, 0, 0, 0])
        assert p.now["steps"][-1] == 100                                 # the safety limit stays
    asyncio.run(go())
