"""On battery and plugged in: two sets of choices."""

import asyncio
import json

import pytest
from fakes import put
from test_plugin import MODE, World, real_sleep

AC = "/sys/class/power_supply/ACAD/online"


@pytest.fixture
def world(tmp_path, monkeypatch):
    return lambda **kw: World(tmp_path, monkeypatch, **kw)


def plug(w, on):
    put(w.root, AC, "1" if on else "0")


async def settle(w, seconds=8):
    await w.run(seconds)
    await real_sleep(0.05)
    await w.run(3)


def test_each_source_keeps_and_applies_its_own_choices(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(3)
        await p.set_game_mode("indie")
        st = await p.get_state()
        assert st["source"] == {"in_use": "battery", "shown": "battery", "follows": False, "split": False, "live": True}

        st = await p.get_state("charger")
        assert st["source"]["follows"] and st["source"]["live"] and st["game_mode"] == "indie"
        await p.set_game_mode("aaa", "charger")          # not in use: only written down
        st = await p.get_state("charger")
        assert st["source"]["split"] and not st["source"]["live"] and st["game_mode"] == "aaa"
        await settle(w)
        assert p.power.mode() == "low-power" and p.now.power() == "indie"

        plug(w, True)
        await settle(w)
        assert p.power.mode() == "performance" and p.now.fan() == "loud"
        assert (await p.get_state())["source"]["shown"] == "charger"
        plug(w, False)
        await settle(w)
        assert p.power.mode() == "low-power"
        assert (await p.get_state())["source"]["shown"] == "battery"     # the panel follows

        await p._unload()
        again = await w.start()
        assert [again._choices(again._data(s)).power() for s in ("battery", "charger")] == ["indie", "aaa"]
        await again._unload()
    asyncio.run(go())


def test_a_source_that_is_off_gets_everything_back(world):
    async def go():
        w = world(mode="balanced")
        p = await w.start()
        await w.run(3)
        await p.set_game_mode("full", "charger")
        await p.set_control("off", "battery")
        plug(w, True)
        await settle(w)
        assert p.power.mode() == "custom" and p.fan.driving
        plug(w, False)
        await settle(w)
        assert p.power.mode() == "balanced" and not p.fan.driving and not w.ec.switch()
        await p._unload()
    asyncio.run(go())


def test_until_changed_a_source_follows_and_can_follow_again(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(3)
        assert not await p.follow_other()     # nothing to forget yet
        await p.set_game_mode("middle")
        plug(w, True)
        await settle(w)
        assert p.now.power() == "middle" and (await p.get_state())["source"]["follows"]
        await p.set_game_mode("full")
        assert p._data("battery")["power"] == "middle"
        await settle(w)
        assert await p.follow_other()
        await settle(w)
        assert p.power.mode() == "balanced" and p.settings["sets"]["charger"] is None
        await p._unload()
    asyncio.run(go())


def test_a_loose_plug_does_not_switch(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(3)
        for on in (True, False) * 5:
            plug(w, on)
            await w.run(2)
        assert p.source == "battery"
        await p._unload()
    asyncio.run(go())


def test_the_legion_button_changes_the_source_in_use(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(3)
        await p.set_game_mode("indie")
        plug(w, True)
        await settle(w, 70)
        put(w.root, MODE, "balanced")
        await settle(w)
        assert p._data("charger")["power"] == "middle" and p._data("battery")["power"] == "indie"
        await p._unload()
    asyncio.run(go())


def test_own_values_and_game_choices_are_kept_apart(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(3)
        await p.set_power("own")
        await p.set_profile_value("tdp", 9)
        await p.set_running_game(7, "Seven")
        await p.set_profile_value("tdp", 25, "charger")
        sets = p.settings["sets"]
        assert "7" not in sets["battery"]["profiles"] and sets["charger"]["profiles"]["7"]["tdp"] == 25
        assert sets["battery"]["profiles"]["default"]["tdp"] == sets["charger"]["profiles"]["default"]["tdp"] == 9
        await p._unload()
    asyncio.run(go())


def test_settings_of_1_9_are_carried_over(world, tmp_path):
    async def go():
        w = world()
        (tmp_path / "s").mkdir()
        (tmp_path / "s/settings.json").write_text(json.dumps({
            "fan_enabled": True, "power_owner": "app", "power": "indie", "sync_fan": True, "preset": "quiet",
            "steps": [0, 0, 30, 50, 80, 100], "ac_profiles": False, "profiles": {}, "alert_temp": 80}))
        p = await w.start()
        await settle(w)
        st = await p.get_state()
        assert (st["control"], st["game_mode"], st["settings"]["alert_temp"]) == ("together", "indie", 80)
        assert p.power.mode() == "low-power" and st["source"]["shown"] == "battery"
        # Right after the update the page of 1.9 is still open and reads these.
        assert st["import_sources"] == [] and st["settings"]["ac_profiles"] is False
        assert "sets" not in st["settings"] and "profiles" not in st["settings"]
        await p._unload()
    asyncio.run(go())


def test_picking_the_same_again_tries_again(world):
    async def go():
        w = world()
        p = await w.start()
        await w.run(3)
        await p.set_game_mode("indie")
        await settle(w)
        p.insist, p.power_status, p.fan.gave_up = False, "contested", "mismatch"
        await p.set_game_mode("indie")
        assert p.fan.gave_up is None
        await settle(w)
        assert p.insist and p.power_status == "ok"
        await p._unload()
    asyncio.run(go())
