"""The fan test, and the three ways to steer a fan that it can unlock."""

import asyncio
import functools
import json
import os
import re
import subprocess
import sys
import time
import types

import fans
import pytest

from steamy import deck_program, deckfan, fan_keeper, fan_ports, fantest, hw, lenovo_map, portfan, settings, system, tablefan
from steamy.fan import STEP_TEMPS, interp

CPU, GPU = 52, 50


@pytest.fixture
def deck(world, monkeypatch):
    """A Steam Deck with Valve's program under a pretend systemd."""
    def make(code="Galileo", **kw):
        w = world(code=code, **kw)
        w.kernel.put(deck_program.VALVE, fans.VALVES)
        w.kernel.put("/sys/class/dmi/id/bios_version", {"Galileo": "F7G0112", "Jupiter": "F7A0131"}[code])
        w.systemd = fans.Systemd(w.root)
        monkeypatch.setattr(system, "run", w.systemd.run)
        w.fan = fans.Deck(w, w.systemd)
        w.ec.step = w.fan.step
        return w
    return make


@pytest.fixture
def gos(world, monkeypatch, tmp_path):
    """A Legion Go S with a description like Lenovo's and a piece of memory to go with it."""
    def make(code="83N6", description=None, **kw):
        w = world(code=code, **kw)
        path = w.root / "sys/firmware/acpi/tables/DSDT"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(description or fans.dsdt())
        w.kernel.put("/sys/class/dmi/id/ec_firmware_release", "1.27")
        w.kernel.put("/sys/class/dmi/id/bios_version", "S0CN27WW")
        w.fan = fans.Table(tmp_path, mode=lambda: w.kernel.get(w.sys.glob("/sys/class/platform-profile/*/profile")[0]))
        monkeypatch.setattr(fantest, "TableFan", functools.partial(tablefan.TableFan, memory=w.fan.path))
        monkeypatch.setattr(tablefan.time, "sleep", lambda s: None)
        monkeypatch.setattr(system, "run", lambda *a, **kw: None)
        shown = w.kernel._hwmon("lenovo_wmi_other", fan1_input=1600)

        def step():
            w.fan.step()
            w.kernel.put(f"{shown}/fan1_input", w.fan.rpm, ro=True)
        w.ec.step = step
        return w
    return make


async def unlock(w, p, most=250):
    """Presses the button and waits for the end."""
    await w.run(61)             # it just started
    assert await p.start_fan_test() == "started"
    for n in range(most):
        await w.run(1)
        if not p._diagnosing():
            break
    await w.run(2)
    return (await p.get_state())["fan_test"]


# ---------------------------------------------------------------- the whole test
@pytest.mark.parametrize("code", ["Galileo", "Jupiter"])
def test_a_deck_passes_and_gets_a_fan_choice(deck, code):
    async def go():
        w = deck(code)
        p = await w.start()
        st = await p.get_state()
        assert st["fan_test"]["locked"] == "never" and st["can"]["fan"] is None and not st["can"]["fan_missing"]
        test = await unlock(w, p)
        assert test["last"]["passed"] and test["locked"] is None and not test["last"]["restart"]
        first, second = test["last"]["tried"][0]["speeds"]
        assert abs(first - 4000) < 600 and abs(second - 3000) < 450
        assert not w.systemd.ours and not (w.root / "run/steamy-legion/deck-fan.json").exists()      # all of it undone
        # Now it is a choice, and nothing happens before somebody makes it.
        st = await p.get_state()
        assert st["can"]["fan"] == "curve" and st["fan"]["never_slower"] and not st["fan"]["driving"]
        starts = w.systemd.starts
        await w.run(20)
        assert w.systemd.starts == starts
        await p.set_control("separate")
        await p.set_fan_preset("loud")
        await p.set_setting("fan_enabled", True)
        await w.run(20)
        st = await p.get_state()
        want = round(interp([30, 45, 60, 80, 100, 100], CPU) * 73)
        assert st["fan"]["status"] == "ok" and abs(st["rpm"] - want) < 200 and w.systemd.ours
        assert w.systemd.starts == starts + 1               # one start, not one per second
        # Valve wants more: Valve gets it.
        w.fan.valve = 6000
        await w.run(12)
        assert (await p.get_state())["rpm"] == 6000
        w.fan.valve = 1500
        await p.set_control("off")
        await w.run(10)
        assert not w.systemd.ours and (await p.get_state())["fan"]["status"] == "off" and w.fan.rpm < 2300
        assert "fan test" in open(await p.save_report()).read()
        await p._unload()
        # Known from now on, also after a restart, until the BIOS changes.
        p = await w.start()
        assert (await p.get_state())["fan_test"]["locked"] is None
        await p._unload()
        w.kernel.put("/sys/class/dmi/id/bios_version", "F7G0200")
        p = await w.start()
        st = await p.get_state()
        assert st["fan_test"]["locked"] == "new_bios" and st["can"]["fan"] is None
        await p._unload()
    asyncio.run(go())


def test_a_deaf_deck_stays_locked(deck):
    async def go():
        w = deck()
        w.fan.deaf = True
        p = await w.start()
        test = await unlock(w, p)
        assert test["locked"] == "never" and not test["last"]["passed"] and not test["last"]["restart"]
        assert [t["why"] for t in test["last"]["tried"]] == ["does_not_follow"]
        assert not w.systemd.ours and p.settings["fan_proof"] is None
        await p.set_control("separate")
        await p.set_setting("fan_enabled", True)
        await w.run(10)
        assert not w.systemd.ours
        await p._unload()
    asyncio.run(go())


def test_a_go_s_passes_with_lenovos_table(gos):
    async def go():
        w = gos()
        p = await w.start()
        before = w.fan.table()
        test = await unlock(w, p)
        assert test["last"]["passed"] and [t["way"] for t in test["last"]["tried"]] == ["table"]
        assert w.fan.table() == before and not w.fan.on() and w.fan.get(fans.COMMIT) == [0b00100001]
        await p.set_control("separate")
        await p.set_fan_preset("balanced")
        await p.set_setting("fan_enabled", True)
        await w.run(10)
        assert w.fan.on() and (await p.get_state())["fan"]["status"] == "ok"
        assert all(have >= low for have, low in zip(w.fan.table(), tablefan.FLOOR)) and w.fan.table()[8:] == [100, 100]
        # Choosing another mode in Steam puts Lenovo's own table there. It comes back.
        w.fan.set(fans.COMMIT, 0b00100001)
        await w.run(3)
        assert w.fan.on() and w.fan.get(fans.COMMIT) == [0b01100001]
        # Too hot or no temperature: everything it has.
        w.kernel.heat(92)
        await w.run(4)
        assert w.fan.table() == [100] * 10
        w.kernel.heat(50)
        await w.run(6)
        assert w.fan.table()[0] < 100
        await p.set_control("off")
        await w.run(4)
        assert w.fan.table() == before and not w.fan.on()
        await p._unload()
    asyncio.run(go())


def test_a_table_that_only_counts_in_custom_mode(gos):
    async def go():
        w = gos()
        w.fan.only_custom = True
        p = await w.start()
        test = await unlock(w, p, 400)
        assert test["last"]["passed"] and [t["why"] for t in test["last"]["tried"]] == ["does_not_follow", None]
        assert w.fan.mode() == "balanced" and not w.fan.on()
        assert p.settings["fan_proof"]["custom"] and p.settings["fan_needs_custom"]
        await p._unload()
    asyncio.run(go())


def test_an_app_that_was_killed_gives_the_table_back_at_the_next_start(gos):
    async def go():
        w = gos()
        p = await w.start()
        before = w.fan.table()
        await unlock(w, p)
        await p.set_control("separate")
        await p.set_setting("fan_enabled", True)
        await w.run(8)
        assert w.fan.on()
        fan = tablefan.TableFan(w.sys, p._in_use_file(), memory=w.fan.path)
        assert w.fan.on()
        fan.startup()
        assert not w.fan.on() and w.fan.table() == before and not os.path.exists(p._in_use_file())
        await p._unload()
    asyncio.run(go())


MIDDLE = {
    "too_warm": lambda w, p: w.kernel.heat(66),
    "sensor": lambda w, p: w.kernel.unreadable.update(w.sys.glob("/sys/class/hwmon/hwmon*/temp1_input")),
    "changed": lambda w, p: w.kernel.plug(True),
    "game": lambda w, p: p.game.update(appid="5"),
    "sleep": lambda w, p: setattr(w, "asleep", 100),
    "broken": lambda w, p: w.kernel.put(f"{w.kernel.fan}/fan1_fault", 1),
}


@pytest.mark.parametrize("why", [*MIDDLE, "owner"])
def test_what_can_go_wrong_in_the_middle(deck, why):
    """Whatever it is: Valve's program again, nothing learned, and a reason."""
    async def go():
        w = deck()
        p = await w.start()
        await w.run(61)
        assert await p.start_fan_test() == "started"
        for _ in range(60):
            await w.run(1)
            if p.fan_test.step == "first":
                break
        await w.run(3)
        assert w.systemd.ours
        await (p.stop_fan_test() if why == "owner" else asyncio.to_thread(MIDDLE[why], w, p))
        for _ in range(90):
            await w.run(1)
            if not p._diagnosing():
                break
        last = p.fan_test.view()
        assert (last["why"], last["passed"], last["restart"]) == (why, False, False)
        assert not w.systemd.ours and p.settings["fan_proof"] is None
        await p._unload()
    asyncio.run(go())


def test_it_does_not_start(deck):
    async def go():
        w = deck()
        p = await w.start()
        await w.run(61)
        await p.kid_setup("1234")
        await p.kid_lock()
        assert await p.start_fan_test() is False and p.fan_test is None
        await p._unload()
    asyncio.run(go())
    good = dict(cpu=50, gpu=48, rpm=1500, fault=False, game=None)
    ask = functools.partial(fantest.before_test, temps=[50, 50], percent=60, plugged=False, awake=100, downloads=False, rivals=False)
    assert ask(good) is None
    for change, why in (({"game": "1"}, "game"), ({"rpm": None}, "no_speed"), ({"fault": True}, "broken"), ({"cpu": None}, "no_sensor"),
                        ({"cpu": 70}, "too_warm"), ({"cpu": 5, "gpu": 5}, "too_cold")):
        assert ask({**good, **change}) == why
    for more, why in (({"temps": [44, 50]}, "rising"), ({"percent": 15}, "battery"), ({"awake": 20}, "just_woke"),
                      ({"downloads": True}, "downloads"), ({"rivals": True}, "other_app")):
        assert ask(good, **more) == why
    assert ask(good, percent=15, plugged=True) is None


def test_two_stops_in_a_day_mean_the_test_again(deck):
    async def go():
        w = deck()
        p = await w.start()
        await unlock(w, p)
        await p.set_control("separate")
        await p.set_fan_preset("loud")
        await p.set_setting("fan_enabled", True)
        await w.run(20)
        w.fan.deaf = True
        await w.run(130)
        st = await p.get_state()
        assert st["fan"]["gave_up"] == "mismatch" and st["fan_test"]["locked"] is None and not w.systemd.ours
        await p.retry_fan()
        await w.run(130)
        st = await p.get_state()
        assert st["fan_test"]["locked"] == "stopped" and st["can"]["fan"] is None and not w.systemd.ours
        assert len(p.settings["fan_proof"]["stops"]) == 2
        w.fan.deaf = False
        assert (await unlock(w, p))["locked"] is None and p.settings["fan_proof"]["stops"] == []
        await p._unload()
    asyncio.run(go())


@pytest.mark.parametrize("device", [{}, {"code": "RC72LA"}, {"code": "UNKNOWN"}])
def test_nothing_to_test_where_the_way_is_known_or_there_is_none(world, device):
    async def go():
        w = world(**device)
        p = await w.start()
        assert (await p.get_state())["fan_test"] is None and await p.start_fan_test() == "unavailable"
        await p._unload()
    asyncio.run(go())


def test_a_pick_by_hand_opens_no_way(deck):
    """What the handheld calls itself counts, not what somebody says it is."""
    async def go():
        w = deck()
        w.kernel.put("/sys/class/dmi/id/product_name", "Something")
        p = await w.start()
        assert await p.pick_handheld("deck_oled")
        await w.run(3)
        assert (await p.get_state())["fan_test"] is None and await p.start_fan_test() == "unavailable"
        await p._unload()
    asyncio.run(go())


# ---------------------------------------------------------------- what is remembered
def test_the_proof():
    dmi = {"product_name": "83N6", "sys_vendor": "LENOVO", "bios_version": "S0CN27WW", "ec_firmware_release": "1.27"}

    def read(path):
        return dmi.get(path.rsplit("/", 1)[1])
    proof = {"way": "table", "speeds": [3400, 4080], "custom": True, "stops": [], "at": "2026-12-22", "version": "2.13.0", **fantest.identity(read)}
    assert fantest.clean_proof(json.loads(json.dumps(proof))) == proof and fantest.valid(proof, read) is None
    assert settings.clean({"fan_proof": proof})["fan_proof"] == proof
    for bad in (None, 5, {}, {**proof, "way": "magic"}, {**proof, "speeds": [1]}, {**proof, "speeds": [0, 5]}, {**proof, "stops": "x"}):
        assert fantest.clean_proof(bad) is None
    assert fantest.valid({**proof, "way": "deck"}, read) == "never" and fantest.valid(None, read) == "never"
    assert fantest.valid({**proof, "bios": "S0CN26WW"}, read) == fantest.valid({**proof, "chip": None}, read) == "new_bios"
    now = time.time()
    assert fantest.valid({**proof, "stops": [now - 90000, now]}, read) is None
    assert fantest.valid({**proof, "stops": [now - 5000, now]}, read) == "stopped"
    dmi["product_name"] = "83L3"                # the drive moved to another handheld
    assert fantest.valid(proof, read) == "never"
    dmi["sys_vendor"] = "Somebody"
    assert fantest.ways(read) == ()


def test_a_backup_brings_no_proof(deck):
    """It may come from another handheld."""
    async def go():
        w = deck()
        p = await w.start()
        await unlock(w, p)
        assert await p.save_backup("device", "One") == "One"
        proof = p.settings["fan_proof"] = {**p.settings["fan_proof"], "at": "2027-01-01"}
        assert await p.restore_backup("device", "One")
        assert p.settings["fan_proof"] == proof and (await p.get_state())["can"]["fan"] == "curve"
        await p._unload()
    asyncio.run(go())


@pytest.mark.parametrize("bios,old", [("N3CN28WW", True), ("N3CN17WW", True), ("N3CN29WW", False), ("N3CN40WW", False),
                                      ("N3CN100WW", False), ("something", False), (None, False)])
def test_an_old_bios_of_the_first_legion_go(bios, old):
    assert hw.too_old(bios) is old


def test_the_old_bios_is_left_alone(world):
    async def go():
        w = world()
        path = w.root / "sys/class/dmi/id/bios_version"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("N3CN28WW\n")
        p = await w.start()
        await p.set_control("together")
        await w.run(10)
        st = await p.get_state()
        assert st["old_bios"] and st["can"]["fan"] is None and st["can"]["fan_missing"] and w.ec.ops == []
        await p._unload()
    asyncio.run(go())


# ---------------------------------------------------------------- the Deck's program
def test_valves_program_with_a_lower_limit(tmp_path):
    valve, wish = tmp_path / "fancontrol.py", tmp_path / "wish.json"
    valve.write_text(fans.VALVES)
    text = open(deck_program.__file__).read().replace(deck_program.VALVE, str(valve)).replace(deck_program.WISH, str(wish))
    ours = tmp_path / "ours.py"
    ours.write_text(text)

    def run():
        return subprocess.run([sys.executable, "-I", str(ours)], capture_output=True, text=True, timeout=20).stdout

    def ask(rpm, age=0):
        wish.write_text(json.dumps({"rpm": rpm, "at": time.clock_gettime(time.CLOCK_BOOTTIME) - age}))
    assert run() == "[0, 2000, 5000]\n"
    ask(3000)
    assert run() == "[3000, 3000, 5000]\n"
    ask(3000, age=30)
    assert run() == "[0, 2000, 5000]\n"
    ask(99999)
    assert run() == "[7300, 7300, 7300]\n"
    for bad in ("", "[]", '{"rpm": 3000}', '{"rpm": "x", "at": 1}'):
        wish.write_text(bad)
        assert run() == "[0, 2000, 5000]\n"
    # Another program than the one we know: it runs as it is.
    ask(3000)
    valve.write_text("#!/bin/sh\necho valve $1\n")
    valve.chmod(0o755)
    out = run()
    assert "stays with Valve" in out and out.endswith("valve --run\n")


def test_the_deck_when_steamos_stops_its_service(deck):
    w = deck()
    said = []
    fan = deckfan.DeckFan(w.sys, "Galileo", lambda code, **kw: said.append(code))
    assert fan.missing() is None and fan.available()
    for now in range(30):
        fan.tick(now, 60, 50, w.fan.rpm)
        w.fan.step()
    assert fan.status == "ok" and w.systemd.ours
    starts, w.systemd.state = w.systemd.starts, ["inactive"]          # games download
    for now in range(30, 200):
        fan.tick(now, 60, 50, w.fan.rpm)
        w.fan.step()
    assert fan.status == "switched_off" and fan.gave_up is None and said == [] and w.systemd.starts == starts
    assert fan.missing() == "switched_off" and fan.available()
    w.systemd.state = ["active"]
    for now in range(200, 240):
        fan.tick(now, 60, 50, w.fan.rpm)
        w.fan.step()
    assert fan.status == "ok" and fan.release() and not w.systemd.ours
    # A program we do not know, an old BIOS, or a systemd that says no: nothing is steered.
    w.kernel.put(deck_program.VALVE, "print('something else')")
    assert fan.missing() == "not_recognized" and not fan.available()
    w.kernel.put(deck_program.VALVE, fans.VALVES)
    w.kernel.put("/sys/class/dmi/id/bios_version", "F7G0006")
    assert fan.missing() == "old_bios"
    w.systemd.refuses = ("daemon-reload",)
    fan.reset()
    fan.tick(300, 60, 50, 1500)
    assert fan.gave_up == "write_failed" and not (w.root / deckfan.DROP_IN[1:]).exists()


def test_valves_program_crashes_at_the_same_moment(deck, monkeypatch):
    """systemd is about to start it again then. "reset-failed" would make it forget that."""
    monkeypatch.setattr(deckfan.time, "sleep", lambda s: None)
    monkeypatch.setattr(deckfan.DeckFan, "restarts", type(deckfan.DeckFan.restarts)(maxlen=deckfan.MANY))
    w = deck()
    fan = deckfan.DeckFan(w.sys, "Galileo")
    fan.ask(4000)
    w.systemd.state = ["deactivating", "activating", "activating", "active"]
    assert fan.take()
    words = [" ".join(c[1:3]) for c in w.systemd.asked]
    assert words == ["daemon-reload"] + [f"show {deckfan.SERVICE}"] * 4 + ["--no-block try-restart"]
    for _ in range(4):          # somebody presses On and Off many times: systemd would refuse the fifth
        assert fan.release() and fan.take()
    assert ("systemctl", "reset-failed", deckfan.SERVICE) in w.systemd.asked
    # Our version crashes again and again, until systemd gives up. Valve's runs in the end.
    now, told = 0, []
    fan.event = lambda code, **kw: told.append(kw.get("what") or code)
    while not fan.gave_up and now < 200:
        if w.systemd.ours:
            w.systemd.state = ["failed"]
        fan.tick(now, 60, 50, 1500)
        now += 1
    assert told == ["crashed"] * 3 + ["gave_up"] and w.systemd.state == ["active"] and not w.systemd.ours


def test_steamos_stops_its_service_in_the_middle_of_the_test(deck):
    """Nothing is broken then, and nobody has to turn anything off."""
    async def go():
        w = deck()
        p = await w.start()
        await w.run(61)
        assert await p.start_fan_test() == "started"
        for _ in range(60):
            await w.run(1)
            if p.fan_test.step == "first":
                break
        await w.run(3)
        w.systemd.state = ["inactive"]
        await w.run(60)
        last = p.fan_test.view()
        assert not p._diagnosing() and [t["why"] for t in last["tried"]] == ["switched_off"] and not last["restart"] and not last["passed"]
        await p._unload()
    asyncio.run(go())


def test_sensors_that_answer_late(deck):
    """Every second of the test would take many. It ends instead."""
    async def go():
        w = deck()
        p = await w.start()
        await w.run(61)
        assert await p.start_fan_test() == "started"
        await w.run(5)
        w.now += 5
        await w.run(30)
        assert p.fan_test.view()["why"] == "sensor" and not p._diagnosing()
        await p._unload()
    asyncio.run(go())


# ---------------------------------------------------------------- Lenovo's description
def test_lenovos_description():
    found = lenovo_map.read(fans.dsdt())
    assert found == {"kind": "table-s", "window": fans.BASE, "version": fans.ERAM, "points": fans.POINTS, "commit": (fans.COMMIT, fans.BIT),
                     "full": fans.FULL, "mode": fans.MODE, "speed_word": 0x6C0}
    assert lenovo_map.read(fans.dsdt(points=0x20))["points"] == fans.SMA2 + 0x20
    assert lenovo_map.read(fans.dsdt(words=(0x6C0,)))["speed_word"] is None
    broken = bytearray(fans.dsdt())
    broken[60] ^= 1
    twice = fans.dsdt(extra=fans._region(b"SMA2", fans.SMA2, 0xFF))
    for bad in (b"", b"DSDT", bytes(broken), twice, fans.dsdt()[:-4]):
        assert lenovo_map.read(bad) is None


def test_the_table_is_only_touched_when_it_is_the_right_one(gos):
    w = gos()

    def fan():
        return tablefan.TableFan(w.sys, str(w.root / "marker"), memory=w.fan.path)
    assert fan().missing() is None
    w.kernel.put("/sys/class/dmi/id/ec_firmware_release", "1.26")
    assert fan().missing() == "not_recognized"
    w.kernel.put("/sys/class/dmi/id/ec_firmware_release", "1.27")
    w.fan.set(fans.POINTS + 3, 200)
    assert fan().missing() == "not_recognized"
    w.fan.set(fans.POINTS + 3, 4)
    w.fan.set(fans.FULL, 1)
    assert fan().missing() == "full_speed"
    window = fan().window()
    with pytest.raises(ValueError):
        window.read(fans.BASE + 1)
    with pytest.raises(ValueError):
        window.put([255] * 10)
    (w.root / "sys/firmware/acpi/tables/DSDT").unlink()
    assert fan().missing() == "not_recognized"


@pytest.mark.parametrize("steps", [[0] * 6, [100] * 6, [0, 0, 0, 0, 0, 100], [70, 80, 90, 95, 100, 100]])
def test_no_table_is_slower_than_lenovos(steps):
    table = tablefan.TableFan.table_for(steps)
    assert table == sorted(table) and all(v >= low for v, low in zip(table, tablefan.FLOOR)) and table[8:] == [100, 100]


# ---------------------------------------------------------------- the chip
def test_no_dangerous_speed_on_the_way():
    speeds = [*range(fan_ports.LEAST, fan_ports.MOST + 1, 97), fan_ports.MOST, 1791, 1792, 2047, 2048]
    for now in (0, *speeds):
        for wanted in speeds:
            value = now
            plan = fan_ports.steps(now, wanted)
            for address, byte in plan:
                value = byte << 8 | value & 255 if address == fan_ports.WANTED + 1 else value & 0xFF00 | byte
                assert fan_ports.LEAST <= value <= fan_ports.MOST
            assert value == wanted and len(plan) <= 3
    for bad in ((0, 1000), (0, 5000), (700, 2000), (2000, 0)):
        with pytest.raises(RuntimeError):
            fan_ports.steps(*bad)


class Clock:
    """Both clocks of the keeper, which only move when it waits."""
    CLOCK_BOOTTIME = 7

    def __init__(self):
        self.now, self.asleep, self.each = 100.0, 0, []

    def monotonic(self):
        return self.now

    def clock_gettime(self, _):
        return self.now + self.asleep

    def sleep(self, seconds):
        self.now += seconds
        for f in self.each:
            f()


@pytest.fixture
def go2(tmp_path, monkeypatch):
    """A Legion Go 2 for the keeper alone. `at`: {second: what happens then}."""
    root, folder = tmp_path / "root", tmp_path / "keeper"
    folder.mkdir()

    def put(path, value):
        path = root / path.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{value}\n")
    for name, value in {"sys_vendor": "LENOVO", "product_name": "83N0", "product_version": "Legion Go 8ASP2", "ec_firmware_release": "1.16"}.items():
        put(fan_keeper.DMI + name, value)
    for n, (name, file, value) in enumerate((("k10temp", "temp1_input", 45000), ("amdgpu", "temp1_input", 44000), ("lenovo_wmi_other", "fan1_input", 1800))):
        put(f"/sys/class/hwmon/hwmon{n}/name", name)
        put(f"/sys/class/hwmon/hwmon{n}/{file}", value)
    path = root / fan_keeper.DSDT.lstrip("/")
    path.parent.mkdir(parents=True)
    path.write_bytes(fans.dsdt())
    (root / "proc").mkdir()
    t = types.SimpleNamespace(root=root, folder=folder, put=put, chip=fans.Chip(), clock=Clock(), at={}, wish={"speeds": [2000, 2400, 3000, 3600, 4200, 4800]},
                              until=60, sleep_soon=False, closed=[])
    monkeypatch.setattr(fan_keeper, "time", t.clock)
    monkeypatch.setattr(fan_ports.time, "sleep", lambda s: None)
    begun = t.clock.now

    def heat(cpu, gpu=None):
        put("/sys/class/hwmon/hwmon0/temp1_input", "" if cpu is None else cpu * 1000)
        put("/sys/class/hwmon/hwmon1/temp1_input", 1000 * (gpu or cpu or 44))
    t.heat = heat

    def second():
        n = t.clock.now - begun
        for when in [w for w in t.at if w <= n]:
            t.at.pop(when)()
        t.chip.turn()
        put("/sys/class/hwmon/hwmon2/fan1_input", t.chip.rpm)
        if n < t.until and t.wish:
            (folder / "wish.json").write_text(json.dumps({"at": t.clock.clock_gettime(7), **t.wish}))
        assert n < 400
    t.clock.each.append(second)
    second()

    class Sleep:
        def check(self):
            if t.sleep_soon:
                raise fan_keeper.fan_sleep.Pause("sleep")

        def close(self):
            t.closed.append(t.chip.wanted)
    t.make = lambda: fan_keeper.Keeper(str(folder), str(root), lambda: t.chip, Sleep, t.clock.sleep, t.clock.monotonic)
    t.keeper = fan_keeper.Keeper(str(folder), str(root), lambda: t.chip, Sleep, t.clock.sleep, lambda: t.clock.clock_gettime(7))
    t.state = lambda: json.loads((folder / "state.json").read_text())
    return t


def safe(t):
    """Never a speed that stops the fan, and no address left changed."""
    between = [v for v in t.chip.trail if 0 < v < fan_ports.LEAST or v > fan_ports.MOST]
    return between == [] and (t.chip.first, t.chip.second, t.chip.at) == (0x2E, 0x12, {0x10: 0, 0x11: 0})


def test_the_keeper_steers_and_gives_back(go2):
    seen = {}
    go2.at = {15: lambda: seen.update(cool=go2.chip.wanted) or go2.heat(75), 25: lambda: seen.update(warm=go2.chip.wanted) or go2.heat(92),
              30: lambda: seen.update(hot=go2.chip.wanted) or go2.heat(None), 35: lambda: seen.update(blind=go2.chip.wanted) or go2.heat(45),
              59: lambda: seen.update(cooler=go2.chip.wanted)}
    assert go2.keeper.look()[0] is None
    assert go2.keeper.run() == "no_wish"
    assert seen["cool"] == 2200 and seen["warm"] == round(3600 + 600 * 5 / 10) and seen["hot"] == seen["blind"] == 4800
    assert 2200 <= seen["cooler"] < 4800
    assert go2.chip.wanted == 0 and go2.closed == [0] and safe(go2)
    assert go2.state()["state"] == "released" and not (go2.folder / "armed").exists()


def test_the_keeper_never_goes_below_its_own_least(go2):
    go2.wish, seen = {"speeds": [0] * 6}, []
    go2.at = {10 + i * 4: lambda i=i: (seen.append(go2.chip.wanted), go2.heat((62, 71, 79, 86, 95, 50)[i])) for i in range(6)}
    assert go2.keeper.run() == "no_wish"
    assert seen == [1536, 2400, 3000, 3700, 4400, 4800] and safe(go2)


@pytest.mark.parametrize("what,why", [("deaf", "does_not_follow"), ("sleep", "sleep"), ("nap", "sleep"), ("lenovo", "taken_away"), ("other", "other_app"), ("end", "stopped")])
def test_the_keeper_ends_and_the_fan_is_lenovos_again(go2, what, why):
    def now():
        if what == "deaf":
            go2.chip.deaf = True
            go2.heat(75)            # it asks for much more than Lenovo does
        elif what == "sleep":
            go2.sleep_soon = True
        elif what == "nap":
            go2.clock.asleep = 500
        elif what == "end":
            go2.keeper.end = "stopped"
        else:
            go2.chip.memory[0xC6C9] = 0 if what == "lenovo" else 0x0C
            go2.chip.memory[0xC6C8] = 0
    go2.at = {20: now}
    assert go2.keeper.run() == why and go2.chip.wanted == 0 and go2.state()["reason"] == why and safe(go2)


def test_a_chip_that_does_not_let_go(go2):
    go2.until, go2.at = 20, {15: lambda: setattr(go2.chip, "swallows", True)}
    go2.keeper.run()
    assert go2.state()["state"] == "stuck" and go2.chip.wanted == fan_ports.MOST and (go2.folder / "armed").exists()     # loud, but safe
    assert go2.keeper.clean_up() is False
    go2.chip.swallows = False
    assert go2.make().clean_up() is True and go2.chip.wanted == 0 and not (go2.folder / "armed").exists()
    go2.chip.trail.clear()
    assert go2.make().clean_up() is True and go2.chip.trail == []         # nothing of ours: hands off


def test_a_speed_that_outlived_a_restart_of_the_device(go2):
    """The chip keeps it, /run does not. So the keeper looks first, and does not give up early."""
    def left():
        (go2.folder / "armed").write_text('{"look": true}')
        go2.chip.memory[0xC6C9] = 0x0A
    left()
    assert go2.make().clean_up() is True and go2.chip.wanted == 0
    left()
    go2.chip.dead = True                    # passes
    for _ in range(5):
        assert go2.make().clean_up() is False and (go2.folder / "armed").exists()
    go2.chip.dead = False
    assert go2.make().clean_up() is True and go2.chip.wanted == 0
    left()
    go2.put(fan_keeper.DMI + "product_name", "83E1")        # the drive is in another handheld now
    assert [go2.make().clean_up() for _ in range(3)] == [False, False, True] and go2.chip.wanted == 0x0A00


def test_somebody_disturbs_a_write(go2):
    """Half of the way is a speed too, and the rest follows."""
    chip = fan_ports.Chip(go2.chip)
    write, n = go2.chip.write, [0]

    def disturbed(port, value):
        write(port, value)
        if port == 0x4F and go2.chip.first == 0x2F and go2.chip.second == 0x12:
            n[0] += 1
            if n[0] == 1:
                raise fan_ports.Disturbed("somebody else")
    go2.chip.write = disturbed
    with chip.visit():
        chip.steer(3000)
    assert go2.chip.wanted == 3000 and safe(go2)


def test_the_keeper_only_steers_what_it_recognizes(go2):
    def refused():
        go2.chip.trail.clear()
        why = go2.make().run()
        assert go2.chip.trail == []
        return why
    dmi = fan_keeper.DMI
    for file, wrong, right in (("product_name", "83E1", "83N0"), ("product_version", "Legion Go 8APU1", "Legion Go 8ASP2"), ("sys_vendor", "X", "LENOVO")):
        go2.put(dmi + file, wrong)
        assert refused() == "not_recognized"
        go2.put(dmi + file, right)
    go2.chip.memory[0xC307] = 200
    assert refused() == "not_recognized"
    go2.chip.memory[0xC307] = 45
    go2.chip.memory[0xC6C9] = 0x0C              # another program steers already
    assert refused() == "in_use"
    go2.chip.memory[0xC6C9] = 0
    go2.put("/proc/ioports", "0000-0cf7 : PCI Bus 0000:00\n  004e-004f : it87")
    assert refused() == "other_app"
    go2.put("/proc/ioports", "0000-0cf7 : PCI Bus 0000:00")
    go2.put(dmi + "product_name", "83Q3")       # nobody measured this one: everything has to agree
    go2.put(dmi + "ec_firmware_release", "9.9")
    assert refused() == "not_recognized"
    go2.chip.dead = True
    go2.put(dmi + "product_name", "83N0")
    assert go2.make().run() == "unreadable"


@pytest.mark.parametrize("per_second,why", [(3, None), (-3, None), (12, "not_recognized")])
def test_a_handheld_that_warms_up_is_still_recognized(go2, per_second, why):
    """Somebody may start the test right after a game. No chip changes by 12 degrees every second."""
    def warmer():
        go2.chip.memory[0xC307] += per_second
    go2.clock.each.append(warmer)
    assert go2.make().look()[0] == why


def test_the_apps_side_of_the_keeper(world, monkeypatch):
    """It only leaves wishes, reads the answers, and stops after three failures."""
    w = world(code="83N0")
    w.kernel.put("/dev/port", "")
    asked, said = [], []
    monkeypatch.setattr(system, "run", lambda *a, **kw: asked.append(a) or "")
    fan = portfan.PortFan(w.sys, str(w.root / "marker"), lambda code, **kw: said.append((code, kw)))
    folder = w.root / portfan.FOLDER.lstrip("/")

    def say(state, **kw):
        (folder / "state.json").write_text(json.dumps({"state": state, "at": time.clock_gettime(time.CLOCK_BOOTTIME), **kw}))
    fan.startup()
    assert asked == []                      # never used here
    fan.tick(1, [40, 50, 65, 80, 100, 100], 55, 1800)
    assert ("systemctl", "start", "--no-block", portfan.KEEPER) in asked and fan.status == "settling" and os.path.exists(fan.marker)
    assert json.loads((folder / "wish.json").read_text())["speeds"] == [1920, 2400, 3120, 3840, 4800, 4800]
    units = w.root / "run/systemd/system"
    assert sorted(os.listdir(units)) == sorted((portfan.KEEPER, portfan.CHECK, portfan.TIMER)) and set(portfan.FILES) <= set(os.listdir(folder))
    say("steering", target=2700, rpm=2650)
    fan.tick(2, [40, 50, 65, 80, 100, 100], 55, 2650)
    assert (fan.status, fan.target) == ("ok", 2700)
    fan.tick(3, [40, 50, 65, 80, 100, 100], None, 2650)
    assert fan.status == "guard"
    say("released", reason="sleep")         # that is no failure
    fan.tick(4, [40] * 6, 50, 1800)
    assert fan.attempts == 0 and fan.gave_up is None
    now = 20
    for _ in range(400):
        now += 1
        if fan.gave_up:
            break
        fan.tick(now, [40] * 6, 50, 1800)
        if fan.status == "settling" and (folder / "wish.json").exists() and not (folder / "state.json").exists():
            say("released", reason="does_not_follow")
    assert fan.gave_up == "mismatch" and fan.attempts == 3 and [c for c, _ in said].count("keeper_ended") == 3


# ---------------------------------------------------------------- the words for the panel
def test_every_reason_has_words():
    """What the backend can say as a reason is in the window, or has the general sentence on purpose."""
    here = os.path.join(os.path.dirname(__file__), "..", "src", "strings", "en.ts")
    block = open(here, encoding="utf-8").read().split("fanTest: {")[1].split("\n  },")[0]
    source = open(fantest.__file__, encoding="utf-8").read()
    before = source[source.index("def before_test"):]
    for why in set(re.findall(r'return "(\w+)"', before)) | {"running", "unavailable"}:
        assert f"\n      {why}: " in block, why
    for why in set(fantest.ENDS) - {"undo_failed", "stays_fast"} | {"other_app", "in_use", "switched_off", "old_bios", "restless", "cancelled"}:
        assert f"\n      {why}: " in block.split("why: {")[1], why


def test_the_least_that_somebody_can_draw_is_what_the_fan_does():
    keeper = [max(rpm for t, rpm in fan_keeper.FLOOR if t <= c) / fan_ports.MOST * 100 for c in STEP_TEMPS]
    table = [tablefan.TableFan.table_for([0] * 6)[c // 10 - 1] for c in STEP_TEMPS]
    for fan, floor in ((portfan.PortFan, keeper), (tablefan.TableFan, table)):
        assert all(low - 1 <= least <= low + 5 for least, low in zip(fan.least[:-1], floor)) and fan.least[-1] == 100, floor
        assert all(v >= least for steps in fan.presets.values() for v, least in zip(steps, fan.least))
