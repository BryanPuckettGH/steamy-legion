"""Everything the app offers, on a pretend version of every handheld. `handheld_sim` answers
as the kernels of the real ones do: it refuses, forgets and ignores what they do.

This proves that the app asks for the right things, never that a real device obeys."""

import asyncio
from pathlib import Path

import pytest
from handheld_sim import CODES, PP
from world import real_sleep

import main
from steamy import devices, handhelds
from steamy.power import STEADY

NOT_OURS = ("/status", "/online", "/capacity", "/power1_average", "/fan1_target")
CAP = "power1_cap"


def files(w):
    """Everything that can be read, without what the pretend device changes by itself."""
    root = str(w.root)
    return {str(f)[len(root):]: f.read_bytes() for f in w.root.rglob("*")
            if f.is_file() and not str(f).endswith(NOT_OURS)}


async def everything(w, p):
    """Presses each choice there is."""
    can = (await p.get_state())["can"]
    choices = [c for c in ("indie", "middle", "aaa", "full") if can["power"] and (c != "full" or can["full"])]
    for c in choices:
        assert await p.set_game_mode(c)
        await w.run(8)
        st = await p.get_state()
        assert (st["game_mode"], st["control"], st["power"]["status"]) == (c, "together", "ok")
    if can["own"]:
        assert await p.set_power("own")
        for watts in (st["power"]["tdp_range"][1], 12):
            assert await p.set_profile_value("tdp", watts)
            await w.run(8)
            st = await p.get_state()
            assert (st["game_mode"], st["power"]["status"]) == ("own", "ok")
    elif can["power"]:
        assert not await p.set_power("own")
    if can["fan"]:
        for fan in ("balanced", "loud", "custom"):
            assert await p.set_fan_preset(fan)
            await w.run(5)
            view = (await p.get_state())["fan"]
            assert view["gave_up"] is None and view["driving"], (fan, view)
    if can["gpu"] or can["cpu"]:
        await p.set_control("separate")
        for part, value in (("gpu", "BATTERY"), ("gpu", "RANGE"), ("cpu", "battery"), ("cpu", "manual")):
            await p.set_engine(part, value)      # also one that is not there, as from a backup of another handheld
            await w.run(3)
    return can


async def leave(w, p, before):
    """Off and gone: everything as it was."""
    await p.set_setting("charge_limit", False)
    assert await p.set_control("off")
    await w.run(3)
    assert files(w) == before
    await p._unload()
    assert files(w) == before and w.kernel.problems() == []


@pytest.mark.parametrize("code", CODES)
def test_a_fresh_install_only_looks(world, code):
    async def go():
        w = world(code=code)
        p = await w.start()
        await w.run(100)
        st = await p.get_state()
        assert st["supported"] == (code != "UNKNOWN") and st["handheld"]["tested"] == (code == "83E1")
        text = open(await p.save_report()).read() + open(await p.save_report()).read()
        assert "SECRET" not in text and (st["handheld"]["name"] or "UNKNOWN") in text
        await p._unload()
        await p._uninstall()
        assert w.kernel.log == []
        assert (w.ec.ops == []) and (p.ec is None) == (code != "83E1")
    asyncio.run(go())


@pytest.mark.parametrize("code", CODES[:-1])
def test_everything_there_is(world, code):
    async def go():
        w = world(code=code)
        p, before = await w.start(), files(w)
        if code == "MS-1T8K":      # it starts in a mode that it does not take back
            before[f"{PP}/profile"] = b"balanced"
        await w.run(5)
        await everything(w, p)
        w.kernel.plug(True)
        await w.run(20)
        w.kernel.wake()
        w.asleep += 60
        await w.run(30)
        w.kernel.plug(False)
        await w.run(20)
        assert (await p.get_state())["power"]["status"] == "ok"
        await leave(w, p, before)
    asyncio.run(go())


@pytest.mark.parametrize("code,watts", [(c, w) for c in ("83E1", "83N0", "83N6", "RC71L", "RC74XA") for w in ("missing", "unreadable")])
def test_the_ready_made_choices_need_no_watts_files(world, code, watts):
    async def go():
        w = world(code=code, sim={"watts": watts})
        p, before = await w.start(), files(w)
        can = await everything(w, p)
        assert can["power"] and not can["own"] and not can["full"]
        assert can["watts_missing"] == (code != "RC74XA")      # there nothing is missing: it never had them
        # Somebody's own watts, from a backup: the closest choice is used, and marked.
        p._data("battery")["profiles"].setdefault("default", p.power.current_profile())["tdp"] = 24
        p._data("battery").update(power="own", sync_fan=False)
        await w.run(8)
        st = await p.get_state()
        assert (st["game_mode"], st["power"]["status"], p.power.mode()) == ("aaa", "ok", "performance")
        await leave(w, p, before)
    asyncio.run(go())


def test_watts_that_stop_answering_for_a_moment_change_nothing(world, monkeypatch):
    async def go():
        w = world(code="83E1")
        p = await w.start()
        await p.set_power("own")
        await p.set_profile_value("tdp", 12)
        await w.run(5)
        there = set(w.kernel.unreadable)
        w.kernel.unreadable |= {f"{w.kernel.attrs}/{r}/current_value" for r in ("ppt_pl1_spl", "ppt_pl2_sppt")}
        await asyncio.to_thread(p.power.look)
        await w.run(5)
        assert (await p.get_state())["can"]["own"] and p.power.mode() == "custom"
        p.power.gone_at -= 60
        await w.run(5)
        assert not (await p.get_state())["can"]["own"] and p.power.mode() == "balanced"
        w.kernel.unreadable = there
        await w.run(35)
        assert (await p.get_state())["can"]["own"] and p.power.mode() == "custom" and p.power.steady() == 12
    asyncio.run(go())


@pytest.mark.parametrize("part", ["fan", "profile", "gpu", "boost", "charge", "battery", "charger", "coolers", "sensors", "governor"])
@pytest.mark.parametrize("code", ["83E1", "83N6", "RC72LA", "RC73YA", "MS-1T52", "Galileo"])
def test_a_part_that_has_no_files(world, code, part):
    async def go():
        w = world(code=code, sim={"without": (part,)})
        p, before = await w.start(), files(w)
        can = await everything(w, p)
        if part == "profile" and code != "Galileo":
            assert can["power_missing"] and not can["power"] and not can["own"]
            assert set((await p.get_state())["watts"].values()) == {None}
        assert await p.save_report()
        await leave(w, p, before)
    asyncio.run(go())


def deck(w):
    return f"{w.kernel.gpu}/{CAP}"


@pytest.mark.parametrize("answer", [1, None])
def test_a_deck_that_downloads_with_the_screen_off_is_left_alone(world, monkeypatch, answer):
    async def go():
        w = world(code="Galileo")
        count = [0 if answer else None]
        monkeypatch.setattr(main.system, "downloads", lambda home: count[0])
        p = await w.start()
        await p.set_game_mode("aaa", "charger")
        await p.set_game_mode("middle", "battery")
        await w.run(5)
        assert w.kernel.get(deck(w)) == "10000000"
        count[0] = answer
        for cap in (CAP, "power2_cap"):      # SteamOS begins to download
            w.kernel.put(f"{w.kernel.gpu}/{cap}", 6000000)
        w.kernel.log.clear()
        w.kernel.plug(True)
        await w.run(30)
        w.asleep += 60
        await w.run(60)
        assert w.kernel.log == []
        count[0] = 0 if answer else None
        for cap in (CAP, "power2_cap"):      # and is done
            w.kernel.put(f"{w.kernel.gpu}/{cap}", 10000000)
        await w.run(20)
        assert w.kernel.get(deck(w)) == "15000000"
    asyncio.run(go())


def test_handing_a_deck_back_waits_for_the_downloads_too(world, monkeypatch):
    async def go():
        w = world(code="Jupiter")
        count = [1]
        monkeypatch.setattr(main.system, "downloads", lambda home: count[0])
        p = await w.start()
        await p.set_control("off", "charger")
        await p.set_game_mode("indie", "battery")      # as many watts as SteamOS takes for downloads
        await w.run(5)
        assert w.kernel.get(deck(w)) == "6000000"
        await w.run(10)
        w.kernel.log.clear()
        w.kernel.plug(True)
        await w.run(30)
        await p._unload()
        assert w.kernel.log == [] and w.kernel.get(deck(w)) == "6000000"
        again = await w.start()
        count[0] = 0
        await w.run(20)
        assert w.kernel.get(deck(w)) == "15000000" and again.power.originals == {}
    asyncio.run(go())


def test_somebody_who_looks_at_the_panel_gets_what_they_pick(world, monkeypatch):
    async def go():
        w = world(code="Galileo")
        monkeypatch.setattr(main.system, "downloads", lambda home: None)
        p = await w.start()
        for cap in (CAP, "power2_cap"):
            w.kernel.put(f"{w.kernel.gpu}/{cap}", 6000000)
        await p.get_state()
        await p.set_game_mode("aaa")
        await w.run(3)
        assert w.kernel.get(deck(w)) == "15000000"
    asyncio.run(go())


@pytest.mark.parametrize("code", ["83E1", "83N6", "RC72LA", "MS-1T8K", "Galileo"])
def test_charge_limit(world, code):
    async def go():
        w = world(code=code)
        p, before = await w.start(), files(w)
        assert (await p.get_state())["power"]["charge_supported"]
        assert await p.set_setting("charge_limit", True)
        await w.run(3)
        assert p.power.charge_limited() and files(w) != before
        await leave(w, p, before)
    asyncio.run(go())


def test_an_ally_that_stops_at_80_although_no_limit_is_set(world):
    async def go():
        w = world(code="RC72LA")
        p = await w.start()
        file = p.power.charge_file()
        w.kernel.put(file, 0)      # SteamOS writes this for "no limit"
        await w.run(35)
        st = await p.get_state()
        assert st["can"]["charge_full"] and st["power"]["charge_limited"] and w.kernel.log == []
        assert await p.set_setting("charge_full", True)
        assert w.kernel.get(file) == "100"
        w.kernel.put(file, 0)      # after a restart of the device
        await w.run(65)
        assert w.kernel.get(file) == "100" and (await p.get_state())["can"]["charge_full"]
        assert await p.set_setting("charge_limit", True)      # one or the other
        assert w.kernel.get(file) == "80" and not p.settings["charge_full"]
        w.kernel.put(file, 0)
        await w.run(65)
        assert w.kernel.get(file) == "80"
        assert await p.set_setting("charge_limit", False)
        assert w.kernel.get(file) == "100"
    asyncio.run(go())


def test_a_limit_that_does_nothing_is_not_offered(world):
    async def go():
        w = world(code="RC74XA")
        p = await w.start()
        st = await p.get_state()
        assert not st["power"]["charge_supported"] and not st["can"]["charge_full"]
        await p.set_setting("charge_limit", True)      # from a backup of another handheld
        await w.run(65)
        assert w.kernel.log == []
        w.kernel.put(p.power.charge_file(), 0)
        await w.run(35)
        assert (await p.get_state())["can"]["charge_full"]
    asyncio.run(go())


def test_own_watts_go_with_the_nearest_mode_on_an_ally(world):
    async def go():
        w = world(code="RC72LA")
        p = await w.start()
        await p.set_power("own")
        for watts, mode in ((8, "low-power"), (17, "balanced"), (25, "performance")):
            await p.set_profile_value("tdp", watts)
            await w.run(6)
            assert (w.kernel.get(f"{PP}/profile"), w.kernel.chip[0]) == (mode, watts)
        assert p.power.asked == 25 and STEADY in p.power.rails()
    asyncio.run(go())


@pytest.mark.parametrize("code", ["83E1", "RC72LA", "Galileo"])
def test_stopped_while_it_starts(world, code):
    """Decky stops and starts apps quickly, for example during an update."""
    async def go():
        w = world(code=code)
        p, before = await w.start(), files(w)
        await p.set_game_mode("aaa")
        await w.run(8)
        await p._unload()
        assert files(w) == before
        for ticks in (0, 1, 2, 5, 9):
            w.waiting.clear()
            p = await w.start()
            for _ in range(ticks):
                await real_sleep(0.001)
            if ticks > 4:
                await w.run(1)
            await p._unload()
            assert files(w) == before, ticks
    asyncio.run(go())


def test_says_when_the_maker_s_own_fan_is_quieter(world):
    async def go():
        w = world(code="RC73XA")
        p = await w.start()
        w.kernel.heat(50)
        await w.run(20)
        await p.set_fan_preset("custom")
        await p.set_steps([20, 20, 20, 60, 100, 100])
        for _ in range(9):
            await w.run(10)
            w.kernel.heat(50, floor=50)       # measured: with speeds of one's own never below half
        st = await p.get_state()
        assert st["fan"]["auto_quieter"] and st["rpm"] == 4000
        await p.set_fan_preset("device")
        w.kernel.heat(50)
        await w.run(5)
        assert not (await p.get_state())["fan"]["auto_quieter"]
    asyncio.run(go())


def test_own_fan_speeds_stay_on_while_it_sleeps(world):
    """Without them an Xbox Ally X wakes up with a roar."""
    async def go():
        w = world(code="RC73XA")
        p = await w.start()
        await p.set_fan_preset("loud")
        await w.run(5)
        fan = p.fan._fans()[0]
        assert w.kernel.get(f"{fan}_enable") == "1"
        await p.on_suspend()
        assert w.kernel.get(f"{fan}_enable") == "1" and p.fan.driving
        w.asleep += 600
        w.kernel.wake()
        await p.on_resume()
        await w.run(30)
        assert w.kernel.get(f"{fan}_enable") == "1" and p.fan.status in ("set", "ok")
    asyncio.run(go())


def test_every_handheld_is_in_the_list_for_people():
    """docs/HANDHELDS.md names each model this app sets anything on."""
    text = (Path(__file__).parent.parent / "docs/HANDHELDS.md").read_text()
    models = {code: kind for code, (kind, _) in devices.LENOVO.items()}
    for _, boards in devices.BOARDS.values():
        models.update((code, kind) for code, (kind, _) in boards.items())
    assert set(models.values()) == set(handhelds.KNOWN)
    assert [code for code in models if code not in text] == []


@pytest.mark.parametrize("code, least", [("RC72LA", 74), ("MS-1T52", 67)])
def test_hot_is_never_slower_than_the_maker(world, code, least):
    """An own curve may be as calm as somebody likes, but not where it gets hot."""
    async def go():
        w = world(code=code)
        p = await w.start()
        await p.set_fan_preset("custom")
        await p.set_steps([5, 5, 5, 5, 5, 100])
        w.kernel.heat(80)
        await w.run(5)
        fan = (await p.get_state())["fan"]
        assert fan["least_hot"] == fan["requested"] == least
        for f in p.fan._fans():
            curve = dict((w.sys.int(f"{f}_auto_point{i}_temp"), w.sys.int(f"{f}_auto_point{i}_pwm")) for i in range(1, 7))
            assert curve[80] * 100 / 255 > least - 1.2 and curve[70] < 20
        await p.set_control("off")
        await w.run(3)
        assert p.fan._makers_least() == least      # and theirs came back
    asyncio.run(go())


@pytest.mark.parametrize("code", ["83N0", "83L3", "83E1", "RC72LA", "G0A1W"])
@pytest.mark.parametrize("numbers", [(12, 16, 21), (10, 10, 10)])
def test_somebody_s_own_watts_come_back(world, code, numbers):
    """Steam's own slider sets them in Custom, too. A Go 2 takes new watts only once while
    Custom is on, and drops the next ones without a word."""
    async def go():
        w = world(code=code)
        k = w.kernel
        k.write(f"{PP}/profile", "custom" if "custom" in k.get(f"{PP}/choices") else "performance")
        rails = [f"{k.attrs}/{r}/current_value" for r in ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")]
        for path, watts in zip(rails, numbers):
            lo, hi = (int(k.get(path.replace("current", what))) for what in ("min", "max"))
            k.write(path, min(hi, max(lo, watts)))
        before = [k.get(path) for path in rails]
        p = await w.start()
        for picked in ("aaa", "own", "full", "indie"):
            await p.set_game_mode(picked)
            await w.run(8)
            await p.set_control("off")
            await w.run(8)
            assert [k.get(path) for path in rails] == before, picked
            assert "tdp" not in p.power.originals
    asyncio.run(go())


def test_killed_on_battery_and_started_on_the_charger(world):
    """Nobody put anything back, and the choices for the charger control nothing."""
    async def go():
        w = world(code="83E1")
        p, before = await w.start(), files(w)
        await p.set_switch("charger")
        await p.set_game_mode("full", "battery")
        await p.set_engine("cpu", "battery", "battery")
        await p.set_control("off", "charger")
        await w.run(8)
        for t in p.tasks:
            t.cancel()
        await asyncio.gather(*p.tasks, return_exceptions=True)
        w.waiting.clear()
        w.kernel.plug(True)
        p = await w.start()
        await w.run(12)
        assert p.source == "charger" and p.power.originals == {}
        now, charger = files(w), ("/power_supply/", "/ppt_pl")      # those change with the charger anyway
        assert [f for f in before if now[f] != before[f] and not any(c in f for c in charger)] == []
    asyncio.run(go())


def test_time_left_and_a_weak_charger(world, monkeypatch):
    async def go():
        sent = []

        async def emit(*a):
            sent.append(a)
        monkeypatch.setattr(main.decky, "emit", emit)
        w = world(code="Galileo")
        bat = w.kernel.bat
        for name, value in (("current_now", 1_500_000), ("voltage_now", 8_000_000), ("charge_now", 3_000_000)):
            w.kernel.put(f"{bat}/{name}", value)      # counts in amperes, like the Deck's
        p = await w.start()
        await w.run(20)
        st = await p.get_state()
        assert (st["sensors"]["battery_w"], st["sensors"]["battery_wh"]) == (-12.0, 24.0)
        assert st["battery"] == {"minutes_left": 120, "weak_charger": False}

        w.kernel.plug(True)
        w.kernel.put(f"{bat}/status", "Discharging")       # what it takes is more than what it gets
        for percent in (60, 59, 58):
            w.kernel.put(f"{bat}/capacity", percent)
            await w.run(30)
        assert not (await p.get_state())["battery"]["weak_charger"]       # a point or two is normal
        w.kernel.put(f"{bat}/capacity", 57)
        await w.run(5)
        assert (await p.get_state())["battery"]["weak_charger"]
        w.kernel.put(f"{bat}/capacity", 55)
        await w.run(60)
        assert [a for a in sent if a[0] == "weak_charger"] == [("weak_charger", 57)]     # once is enough
        w.kernel.put(f"{bat}/status", "Charging")
        await w.run(20)
        st = await p.get_state()
        assert st["battery"] == {"minutes_left": None, "weak_charger": False}

        # A charge limit was set while the battery was fuller: it goes down on purpose.
        w.kernel.put(p.power.charge_file(), 80)
        w.kernel.put(f"{bat}/capacity", 90)
        await w.run(20)
        w.kernel.put(f"{bat}/status", "Discharging")
        for percent in range(89, 75, -1):
            w.kernel.put(f"{bat}/capacity", percent)
            await w.run(30)
        assert not (await p.get_state())["battery"]["weak_charger"]
    asyncio.run(go())
