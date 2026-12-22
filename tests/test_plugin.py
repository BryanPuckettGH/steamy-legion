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
        monkeypatch.setattr(main.decky, "DECKY_USER_HOME", str(tmp_path))
        monkeypatch.setattr(main.Plugin, "_shutting_down", staticmethod(lambda: False))
        self.waiting = []

        async def sleep(_):
            fut = asyncio.get_running_loop().create_future()
            self.waiting.append(fut)
            await fut
        fake = type("A", (), {k: getattr(asyncio, k) for k in ("CancelledError", "get_running_loop", "to_thread")})
        fake.sleep = staticmethod(sleep)
        monkeypatch.setattr(main, "asyncio", fake)

    async def start(self):
        p = main.Plugin()
        await p._main()
        p.power.delay = 0
        return p

    async def run(self, seconds):
        for _ in range(seconds):
            for _ in range(500):
                if len(self.waiting) >= 2:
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
            if len(self.waiting) >= 2:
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
        for name, v in (("fan_enabled", True), ("power_owner", "plugin"), ("charge_limit", True)):
            assert not await p.set_setting(name, v)
        assert await p.start_fan_check() == "unavailable"
        await p.set_fan_preset("max")
        await w.run(20)
        assert p.ec is None and w.sys.writes == [] and w.ec.ops == []
    asyncio.run(go())


def test_everything_on_then_uninstall(world):
    async def go():
        w = world()
        p = await w.start()
        for name, v in (("fan_enabled", True), ("power_owner", "plugin"), ("gpu_enabled", True),
                        ("cpu_enabled", True), ("charge_limit", True)):
            assert await p.set_setting(name, v)
        await p.set_profile_value("tdp", 12)
        await p.set_profile_value("gpuMode", "BATTERY")
        await p.set_profile_value("cpuBoost", False)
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
        await p.set_setting("power_owner", "plugin")
        await w.run(5)
        path = "/sys/class/platform-profile/platform-profile-0/profile"
        put(w.root, path, "balanced")
        await w.run(8)
        assert p.power.mode() == "custom"
        for _ in range(60):
            put(w.root, path, "balanced")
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
        await p.set_setting("fan_enabled", True)
        await p.set_setting("power_owner", "plugin")
        await p.set_profile_value("tdp", 10)
        await p.set_running_game(730, "Game")
        await p.set_profile_value("tdp", 25)
        await p.set_fan_preset("max", True)
        await w.run(5)
        assert p.fan.requested == 40 and p.power.rails()["ppt_pl1_spl"] == 25
        await p.set_running_game(None, None)
        await w.run(5)
        assert p.fan.requested == 15 and p.power.rails()["ppt_pl1_spl"] == 10
        again = main.cfg.load(main.SETTINGS)
        assert again["profiles"]["730"]["fan"] == "max"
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
