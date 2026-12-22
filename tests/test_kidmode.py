"""Kid Mode: nothing can be changed without the PIN, and safety never depends on it."""

import asyncio
import types

import pytest
from fakes import put
from test_plugin import MODE, World

import main
from steamy import kidmode
from steamy.kidmode import FREE_TRIES, KidMode, OPEN_S


@pytest.fixture
def world(tmp_path, monkeypatch):
    return lambda **kw: World(tmp_path, monkeypatch, **kw)


@pytest.fixture
def kid(tmp_path, monkeypatch):
    (tmp_path / "run").mkdir()
    monkeypatch.setattr(kidmode, "RUN", str(tmp_path / "run"))
    clock = types.SimpleNamespace(now=1000.0)
    k = KidMode(str(tmp_path), lambda: clock.now)
    k.t = clock
    return k


def test_pin(kid):
    assert not kid.on() and not kid.locked()
    for bad in ("", "123", "12345", "12a4", "١٢٣٤", 1234, None):
        assert not kid.setup(bad)
    assert kid.setup("1234") and "1234" not in open(kid.path).read().split('"pin"')[0]
    kid.lock()
    assert kid.locked() and not kid.setup("9999") and not kid.off()
    assert kid.unlock("0000") == "wrong" and kid.locked()
    assert kid.unlock("1234") == "open" and not kid.locked()
    kid.t.now += OPEN_S - 10
    kid.touch()
    kid.t.now += OPEN_S - 10
    assert not kid.locked()
    kid.t.now += 11
    assert kid.locked() and kid.unlock("1234") == "open"
    assert kid.setup("5678")
    kid.lock()
    assert kid.unlock("1234") == "wrong" and kid.unlock("5678") == "open" and kid.off() and not kid.on()


def test_guessing_takes_longer_and_longer(kid):
    kid.setup("1234")
    kid.lock()
    for _ in range(FREE_TRIES):
        assert kid.unlock("0000") == "wrong"
    assert kid.unlock("1234") == "wait" and kid.view()["wait_s"] == 30 and kid.view()["forgot"]
    kid.t.now += 31
    assert kid.unlock("0000") == "wrong" and kid.view()["wait_s"] == 60
    # A restart clears /run and the clock, but not the count.
    open(kid.run, "w").close()
    kid.t.now = 5
    assert kid.locked() and kid.unlock("0000") == "wrong" and kid.view()["wait_s"] == 120
    kid.t.now += 121
    assert kid.unlock("1234") == "open"
    kid.lock()
    assert kid.unlock("0000") == "wrong" and kid.view()["wait_s"] == 0 and not kid.view()["forgot"]


def test_a_locked_panel_changes_nothing(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(3)
        await p.set_game_mode("indie")
        assert await p.kid_setup("1234")
        await p.kid_lock()
        before = dict(p.settings), dict(p.now.data)
        for call in (p.set_game_mode("full"), p.set_control("off"), p.set_power("aaa"), p.set_fan_preset("loud"),
                     p.set_engine("gpu", "MAX"), p.set_steps([0] * 6), p.set_switch("same"), p.follow_other(),
                     p.set_setting("save_game", True), p.set_setting("charge_limit", True), p.stop_saving(),
                     p.set_profile_value("tdp", 30), p.reset_game_profile(), p.set_full_speed(True), p.kid_off(),
                     p.kid_setup("9999"), p.restore_backup("device", "x"), p.delete_backup("device", "x")):
            assert await call is False
        assert await p.start_diagnosis() == "locked"
        assert (dict(p.settings), dict(p.now.data)) == before
        w.ec.set_full_speed(True)
        await w.run(3)
        assert await p.set_full_speed(False)            # a roaring fan may always be calmed
        st = await p.get_state()
        assert st["kid"]["locked"]
        assert (await p.kid_unlock("1111"))["how"] == "wrong"
        assert (await p.kid_unlock("1234"))["how"] == "open"
        assert await p.set_game_mode("full") and p.now.power() == "full"
        await p._unload()
        await p.kid_lock()
        p = await w.start()
        assert p.kid.locked()                           # also after a restart or an update
        await p._unload()
    asyncio.run(go())


def test_locked_the_legion_button_is_undone(world):
    async def go():
        w = world()
        p = await w.start()
        await p.set_game_mode("indie")
        await p.kid_setup("1234")
        await p.kid_lock()
        await w.run(70)
        for _ in range(12):               # and it never gives up for good
            put(w.root, MODE, "performance")
            await w.run(6)
        await w.run(130)
        assert p.now.power() == "indie" and p.power.mode() == "low-power"
        await p._unload()
    asyncio.run(go())


def test_locked_the_fan_is_as_safe_as_ever(world):
    async def go():
        w = world()
        p = await w.start()
        await p.set_game_mode("indie")
        await p.kid_setup("1234")
        await p.kid_lock()
        await w.run(5)
        put(w.root, "/sys/class/hwmon/hwmon0/temp1_input", "93000")
        await w.run(5)
        assert p.fan.requested == 100
        await p._unload()
    asyncio.run(go())


def test_reinstalling_clears_the_pin_and_updating_does_not(world, monkeypatch):
    async def go():
        w = world()
        p = await w.start()
        await p.kid_setup("1234")
        await p.kid_lock()
        monkeypatch.setattr(main.update, "download", lambda *a: {"version": "9", "path": "x", "hash": "y"})
        await p.download_update()
        await p._uninstall()              # Decky does this while it installs an update
        p = await w.start()
        assert p.kid.locked()
        await p._uninstall()              # and this when somebody removes the app
        p = await w.start()
        assert not p.kid.on()
        await p._unload()
    asyncio.run(go())
