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


@pytest.mark.parametrize("code, limited, free", [("83E1", "Long_Life", "Standard"), ("83Q2", "Long_Life", "Fast"),
                                                 ("RC72LA", "80", "100"), ("Galileo", "80", "100")])
def test_charge_to_100_this_one_time(world, monkeypatch, code, limited, free):
    async def go():
        sent = []

        async def emit(*a):
            sent.append(a[0])
        monkeypatch.setattr(main.decky, "emit", emit)
        w = world(code=code)
        p, before = await w.start(), files(w)
        assert await p.set_setting("charge_once", True) and not p.settings["charge_once"]      # there is no limit
        await p.set_setting("charge_limit", True)
        assert p.power.charge_type() == limited
        await p.set_setting("charge_once", True)
        assert p.power.charge_type() == free
        await w.run(200)                                  # still on battery, so it waits for the charger
        assert p.settings["charge_once"] and p.power.charge_type() == free
        w.kernel.plug(True)
        await w.run(70)
        w.kernel.plug(False)
        await w.run(20)
        w.kernel.plug(True)                               # a plug that wiggles
        await w.run(100)
        assert p.settings["charge_once"] and p.power.charge_type() == free and "charged_once" not in sent
        w.kernel.battery(100)
        await w.run(65)
        assert not p.settings["charge_once"] and p.power.charge_type() == limited and sent.count("charged_once") == 1

        w.kernel.battery(70)                              # and once more, but the plug is pulled before it is full
        await p.set_setting("charge_once", True)
        await w.run(10)
        w.kernel.plug(False)
        await w.run(125)
        assert not p.settings["charge_once"] and p.power.charge_type() == limited and sent.count("charged_once") == 1
        await p.set_setting("charge_once", True)
        await p.set_setting("charge_limit", False)        # the limit goes, and this with it
        assert not p.settings["charge_once"]
        await leave(w, p, before)
    asyncio.run(go())


def test_charged_to_100_while_it_was_off(world):
    async def go():
        w = world(code="83E1")
        p = await w.start()
        await p.set_setting("charge_limit", True)
        await p.set_setting("charge_once", True)
        w.kernel.battery(98)
        await w.run(65)
        assert not p.settings["charge_once"] and p.power.charge_type() == "Long_Life"
    asyncio.run(go())


@pytest.mark.parametrize("code, puts", [("83E1", ["Long_Life"]), ("RC72LA", ["80"]), ("Galileo", ["100", "80"])])
def test_a_limit_that_the_battery_ignores_is_written_again(world, code, puts):
    async def go():
        w = world(code=code)
        p = await w.start()
        await p.set_setting("charge_limit", True)
        file, log = p.power.charge_file(), []
        write = w.sys.write
        w.sys.write = lambda path, value: (log.append(str(value)) if path == file else None, write(path, value))[1]
        w.kernel.battery(82)
        w.kernel.plug(True)
        await w.run(400)
        assert log == []                          # a little above is normal
        w.kernel.battery(84)
        await w.run(170)
        assert log == []
        await w.run(15)
        assert log == puts and p.power.charge_limited()
        await w.run(590)
        assert log == puts                        # and not all the time
        await w.run(20)
        assert log == puts * 2
        await p.set_setting("charge_once", True)
        log.clear()
        await w.run(700)
        assert log == []                          # it should fill up now
    asyncio.run(go())


@pytest.mark.parametrize("left, least", [(40, 65), (255, 65), (150, 59)])
def test_speeds_that_another_tool_left_behind(world, left, least):
    """An ASUS keeps them until a restart, so they are not the maker's own."""
    async def go():
        w = world(code="RC72LA")
        p = await w.start()
        for f in p.fan._fans():
            for i in range(1, 9):
                w.kernel.put(f"{f}_auto_point{i}_pwm", left)
        assert p.fan._makers_least() == least
    asyncio.run(go())


@pytest.mark.parametrize("code", ["RC72LA", "MS-1T52", "MS-1T8K"])
def test_automatic_ends_the_fan_speeds_of_another_app(world, code):
    """On a Claw nothing else would: it kept following them while the panel said "Automatic"."""
    async def go():
        w = world(code=code)
        p = await w.start()

        def another_app():
            for f in p.fan._fans():
                w.kernel.put(f"{f}_enable", 1)

        async def seen():
            await w.run(8)
            return (await p.get_state())["fan"]["foreign_table"], {w.kernel.get(f"{f}_enable") for f in p.fan._fans()}
        assert await seen() == (False, {"2"})
        another_app()
        assert await seen() == (True, {"1"})        # said, not touched
        assert await p.set_control("off")
        assert await seen() == (True, {"1"})
        assert await p.set_control("separate")
        assert await seen() == (False, {"2"})
        another_app()
        assert await p.set_power("aaa") and (code == "RC72LA" or await seen() == (True, {"1"}))
        assert await p.set_control("together") and await p.set_game_mode("middle")
        assert await seen() == (False, {"2"})
    asyncio.run(go())


@pytest.mark.parametrize("code", ["RC72LA", "83E1"])
@pytest.mark.parametrize("new_linux", [True, False])
def test_cores_that_another_app_left_without_boost(world, code, new_linux):
    """SimpleDeckyTDP switches boost off core by core. The switch for all of them still says on."""
    async def go():
        w = world(code=code)
        k, every = w.kernel, "/sys/devices/system/cpu/cpufreq/boost"
        cores = [every.replace("boost", f"policy{i}/boost") for i in range(8)]

        def left_behind():
            for f in cores:
                k.put(f, 0)
        write = w.sys.write
        if not new_linux:      # this one only does something when the number changes
            w.sys.write = lambda f, v: True if f == every and k.get(every) == str(v) else write(f, v)
        left_behind()
        p = await w.start()
        await w.run(5)
        assert {k.get(f) for f in cores} == {"0"}             # "Off" changes nothing
        assert await p.set_game_mode("indie") is not False
        await w.run(5)
        assert {k.get(f) for f in cores} == {"1"}
        await p.set_control("separate")
        await p.set_engine("cpu", "battery", "always")
        await w.run(5)
        assert p.power.originals["cpu"]["cpuBoost"] is True
        assert {k.get(f) for f in [every, *cores]} == {"0"}   # and this is a choice
        await p.set_engine("cpu", "max", "always")
        await w.run(5)
        left_behind()
        await w.run(12)
        assert {k.get(f) for f in [every, *cores]} == {"1"}   # it noticed
        await p.set_control("off")
        await w.run(5)
        assert {k.get(f) for f in [every, *cores]} == {"1"}
    asyncio.run(go())


def test_boost_is_left_alone_while_the_other_app_is_on(world, monkeypatch):
    async def go():
        monkeypatch.setattr(main.system, "conflicts", lambda *a: [{"name": "SimpleDeckyTDP", "controls": "power"}])
        w = world(code="RC72LA")
        core = "/sys/devices/system/cpu/cpufreq/policy0/boost"
        w.kernel.put(core, 0)
        p = await w.start()
        await w.run(5)
        await p.set_game_mode("aaa")
        await w.run(40)
        assert w.kernel.get(core) == "0"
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


@pytest.mark.parametrize("code", ["RC71L", "RC72LA"])
def test_an_ally_is_told_other_watts_first_after_sleep(world, code):
    """With the same ones again it stayed at a few watts, see _woke_up."""
    async def go():
        w = world(code=code)
        p, before = await w.start(), files(w)

        async def sleep():
            w.kernel.log.clear()
            w.kernel.wake()
            w.asleep += 600
            await w.run(60)
            assert p.power_status == "ok"
            return [(path.split("/")[-2] if "current_value" in path else "mode", v) for path, v, how in w.kernel.log
                    if how == "ok" and ("ppt_pl1" in path or path.endswith("platform-profile-0/profile"))]
        for choice, first, then in (("middle", "performance", "balanced"), ("aaa", "balanced", "performance")):
            await p.set_game_mode(choice)
            await w.run(5)
            modes = [v for what, v in await sleep() if what == "mode"]
            assert modes == [first, then]
        await p.set_control("separate")
        await p.set_power("own")
        await p.set_profile_value("tdp", 12)
        await w.run(5)
        wrote = [int(v) for what, v in await sleep() if what != "mode"]
        assert wrote[0] == p.power.rail_targets(p.power.top())["ppt_pl1_spl"] > 12 and wrote[-1] == 12 and wrote == sorted(wrote, reverse=True)
        assert p.power.rails()["ppt_pl1_spl"] == 12

        w.kernel.log.clear()              # nothing to do with ours when the app does not have the power
        await p.set_control("off")
        await w.run(5)
        assert await sleep() == []
        await leave(w, p, before)
    asyncio.run(go())


@pytest.mark.parametrize("code, cure", [("RC71L", "plug"), ("Galileo", "nap"), ("83E1", None)])
def test_slow_since_it_slept(world, monkeypatch, code, cure):
    async def go():
        sent = []

        async def emit(*a):
            sent.append(a)
        monkeypatch.setattr(main.decky, "emit", emit)
        w = world(code=code)
        k = w.kernel
        p = await w.start()
        await p.set_game_mode("aaa")

        def chip(busy, watts, mhz):
            k.put("/sys/class/drm/card0/device/gpu_busy_percent", busy)
            k.put(f"{k.gpu}/power1_average", watts * 1_000_000)
            k.put(f"{k.gpu}/freq1_input", mhz * 1_000_000)

        async def slow():
            await w.run(60)
            return (await p.get_state())["stays_slow"]
        chip(99, 5, 200)
        assert await slow() is None              # it did not sleep
        chip(40, 5, 200)
        k.wake()
        w.asleep += 600
        assert await slow() is None              # a light game
        chip(99, 14, 1400)
        assert await slow() is None              # a big one
        chip(99, 5, 200)
        assert await slow() == cure
        chip(30, 4, 200)
        assert await slow() == cure              # the menu, and it is still the same
        chip(99, 14, 1400)
        assert await slow() is None
        assert [a for a in sent if a[0] == "slow_after_sleep"] == ([("slow_after_sleep", cure)] if cure else [])
        if cure == "nap":
            await p.set_power("own")
            await p.set_profile_value("tdp", 5)      # then the lowest clock is right
            chip(99, 5, 200)
            assert await slow() is None
        await p._unload()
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


# ------------------------------------------------------------ a fan that roars after sleep

def roaring(world, monkeypatch, code="RC73XA", **how):
    """Awake again, with a fan at full speed although it is cool."""
    async def start(control="together"):
        w = world(code=code)
        w.told = []

        async def emit(name, *a):
            w.told.append((name, *a))
        monkeypatch.setattr(main.decky, "emit", emit)
        p = await w.start()
        await p.set_control(control)
        if control == "together":
            await p.set_game_mode("aaa")
        await w.run(60)
        w.kernel.heat(how.get("temp", 50))
        w.kernel.wake(3000, roars=True)
        w.asleep += 3000
        assert w.kernel.roars
        w.kernel.log.clear()
        return w, p
    return start


def fan_files(w):
    return [w.kernel.get(f"{w.kernel.fan}/pwm{n}_enable") for n in (1, 2)]


@pytest.mark.parametrize("code", ["RC71L", "RC72LA", "RC73XA", "RC74XA"])
def test_a_roar_after_sleep_ends_and_the_maker_gets_the_fan_back(world, monkeypatch, code):
    async def go():
        w, p = await roaring(world, monkeypatch, code)()
        await w.run(5)
        assert w.kernel.roars               # SteamOS has a cure too and comes first
        await w.run(8)
        assert not w.kernel.roars and fan_files(w) == ["1", "1"]
        factory = {k: v for k, v in w.kernel.factory.items() if "_auto_" in k}
        assert {k: int(w.kernel.get(f"{w.kernel.fan}/{k}")) for k in factory} == factory
        assert (await p.get_state())["fan"]["status"] == "off"
        await w.run(60)
        assert fan_files(w) == ["2", "2"] and not Path(p.fan.marker).exists()
        assert [t for t in w.told if t[0] == "fan_calmed"] == [("fan_calmed", True, 6800, 2300)]
        assert w.kernel.chip[0] >= 15       # giving the fan back also resets the watts
        assert w.kernel.problems() == []
    asyncio.run(go())


def test_a_roar_that_does_not_end_is_tried_twice_and_told(world, monkeypatch):
    async def go():
        w, p = await roaring(world, monkeypatch)()
        turn, w.kernel._turn = w.kernel._turn, lambda rpm: None
        await w.run(150)
        writes = [x for x in w.kernel.log if "_enable" in str(x)]
        assert fan_files(w) == ["2", "2"] and [t for t in w.told if t[0] == "fan_calmed"] == [("fan_calmed", False, 6800, 6800)]
        await w.run(300)
        assert [x for x in w.kernel.log if "_enable" in str(x)] == writes
        w.kernel._turn = turn
    asyncio.run(go())


@pytest.mark.parametrize("why", ["off", "hot", "other"])
def test_a_loud_fan_is_left_alone(world, monkeypatch, why):
    async def go():
        w, p = await roaring(world, monkeypatch, temp=72 if why == "hot" else 50)("off" if why == "off" else "together")
        for _ in range(150):
            if why == "other":
                w.kernel.put(f"{w.kernel.fan}/pwm1_enable", 1)      # it insists
            await w.run(1)
        assert not any("_auto_point" in str(x) for x in w.kernel.log) and "fan_calmed" not in {t[0] for t in w.told}
    asyncio.run(go())


def test_hot_while_the_roar_is_ended(world, monkeypatch):
    async def go():
        w, p = await roaring(world, monkeypatch)()
        await w.run(12)
        assert fan_files(w) == ["1", "1"]
        w.kernel.heat(80)
        await w.run(2)
        assert fan_files(w) == ["2", "2"]
    asyncio.run(go())


def test_killed_while_the_roar_is_ended(world, monkeypatch):
    async def go():
        w, p = await roaring(world, monkeypatch)()
        await w.run(12)
        assert fan_files(w) == ["1", "1"]
        for t in p.tasks:
            t.cancel()
        await asyncio.gather(*p.tasks, return_exceptions=True)
        w.waiting.clear()
        p = await w.start()
        assert fan_files(w) == ["2", "2"]
    asyncio.run(go())
