"""The handheld picked by hand, right and wrong. Nothing may be steered that is not there."""

import asyncio
import json

import pytest
from handheld_sim import CODES, PP

import main
from steamy import devices, handhelds

DMI = devices.DMI
IDS = [m["id"] for maker in devices.makers() for m in maker["models"]]


def rename(w, vendor="Default string", product="Default string", board="Default string"):
    """As after a modified BIOS."""
    for name, value in (("sys_vendor", vendor), ("product_name", product), ("board_name", board)):
        w.kernel.put(DMI + name, value)


def test_every_known_handheld_can_be_picked_once():
    known = {id_ for id_, _ in devices.LENOVO.values()}
    for _, models in (*devices.BOARDS.values(), *devices.PRODUCTS.values()):
        known |= {id_ for id_, _ in models.values()}
    assert len(IDS) == len(set(IDS)) and set(IDS) == known
    assert set(handhelds.KNOWN) <= known


def test_the_file(tmp_path):
    bios = {"sys_vendor": "LENOVO", "product_name": "83ZZ", "board_name": "LNVNB"}

    def read(path):
        return bios.get(path.rsplit("/", 1)[1])
    pick = devices.Picked(str(tmp_path), read)
    assert pick.get() is None and pick.put(None) and not pick.put("toaster")
    assert pick.put("gos") and pick.get() == "gos"
    d = devices.detect(read, pick.get())
    assert (d["id"], d["name"], d["family"], d["code"], d["by_hand"], d["found"], d["tested"]) == ("gos", "Legion Go S", "legion", None, True, None, False)
    for broken in ("", "[]", "{", '{"id": 5}', '{"id": "gos"}'):
        (tmp_path / "legion-handheld.json").write_text(broken)
        assert pick.get() is None
    assert pick.put("go2")
    bios["product_name"] = "83E1"               # the drive moved to another handheld
    other = devices.Picked(str(tmp_path), read)
    assert other.get() is None
    assert other.put("go2") and other.get() == "go2" and not devices.detect(read, "go2")["tested"]
    assert other.put("go1") and other.get() is None and not (tmp_path / "legion-handheld.json").exists()
    assert devices.detect(read, "nobody knows this")["id"] == "go1"


@pytest.mark.parametrize("code", ["83E1", "83N0", "83N6", "RC72LA", "RC73XA", "Galileo", "MS-1T52", "G0A1W", "RC73YA"])
def test_the_right_one_on_a_device_without_its_name(world, code):
    """Then it can do the same as before, without the fan chip of the Legion Go."""
    async def go():
        w = world(code=code)
        real = handhelds.find(devices.detect(w.sys.read), w.sys)
        id_ = devices.detect(w.sys.read)["id"]
        rename(w)
        w.kernel.log.clear()
        p = await w.start()
        await w.run(40)
        st = await p.get_state()
        assert not st["supported"] and st["handheld"]["id"] is None and w.kernel.log == [] and w.ec.ops == []
        assert await p.set_game_mode("aaa") is False
        assert await p.pick_handheld(id_)
        await w.run(5)
        st = await p.get_state()
        assert st["supported"] and st["handheld"]["by_hand"] and st["handheld"]["found"] is None and not st["handheld"]["unfit"]
        assert st["control"] == "off" and w.kernel.log == []
        assert p.hand == (real if real.fan != "chip" else handhelds.replace(real, fan=None))
        assert await p.set_game_mode("aaa")
        await w.run(20)
        st = await p.get_state()
        assert st["power"]["status"] == "ok" and w.kernel.log
        assert w.ec.ops == []
        assert w.kernel.problems() == []
        assert await p.pick_handheld(None)
        await w.run(5)
        st = await p.get_state()
        assert not st["supported"] and not st["handheld"]["by_hand"]
        w.kernel.log.clear()
        await w.run(60)
        assert w.kernel.log == []
        await p._unload()
    asyncio.run(go())


@pytest.mark.parametrize("code", CODES)
def test_a_wrong_one_is_harmless(world, code):
    """Every handheld taken for every other one that this app can steer."""
    async def go():
        w = world(code=code)
        p = await w.start()
        own = p.device["id"]
        maker = p.hand.maker
        for wrong in [i for i in handhelds.KNOWN if i != own] + ["gpd_win_4"]:
            w.kernel.log.clear()
            assert await p.pick_handheld(wrong)
            await w.run(3)
            st = await p.get_state()
            assert st["handheld"]["id"] == wrong and st["control"] == "off" and not st["handheld"]["tested"]
            if handhelds.find({"id": wrong, "by_hand": False}, w.sys).maker != maker:
                assert not st["can"]["power"] and not st["can"]["fan"]
            await p.set_game_mode("aaa")
            await p.set_control("separate")
            await p.set_fan_preset("custom")
            await w.run(8)
        assert w.kernel.problems() == [] and w.ec.ops == []
        assert await p.pick_handheld(own)
        await w.run(3)
        st = await p.get_state()
        assert st["handheld"]["id"] == own and not st["handheld"]["by_hand"] and st["handheld"]["tested"] == (code == "83E1")
        await p._unload()
    asyncio.run(go())


def test_the_fan_goes_back_before_the_legion_go_becomes_something_else(world):
    async def go():
        w = world(code="83E1")
        p = await w.start()
        await p.set_control("together")
        await p.set_game_mode("indie")
        await w.run(20)
        assert w.ec.switch() == 1
        assert await p.pick_handheld("go2")
        await w.run(5)
        assert w.ec.switch() == 0 and (await p.get_state())["control"] == "off"
        w.ec.ops.clear()
        await p.set_game_mode("aaa")
        await w.run(30)
        assert w.ec.ops == []
        assert await p.pick_handheld(None)
        await w.run(5)
        st = await p.get_state()
        assert st["handheld"]["tested"] and st["can"]["fan"] == "chip" and st["control"] == "off"
        await p.set_game_mode("indie")
        await w.run(10)
        assert w.ec.switch() == 1
        await p._unload()
        assert w.ec.switch() == 0
    asyncio.run(go())


def test_the_other_app_picked(world):
    async def go():
        w = world(code="83N6")
        rename(w, "LENOVO")
        p = await w.start()
        p.game = {"appid": 7, "name": "A game"}
        devices.Picked(main.SETTINGS_ROOT, w.sys.read).put("gos")
        assert not (await p.get_state())["supported"]
        await p.get_state()             # asked again before it is done
        await p.changing
        await w.run(3)
        st = await p.get_state()
        assert st["supported"] and st["handheld"]["id"] == "gos" and st["game"]["appid"] == 7 and st["can"]["power"]
        await p._unload()
    asyncio.run(go())


@pytest.mark.parametrize("theirs", ["Glowy Legion", "Glowy Lights", "Remappy Buttons"])
def test_kid_mode_and_uninstalling(world, monkeypatch, theirs):
    async def go():
        w = world(code="83E1")
        p = await w.start()
        p.kid.setup("1234")
        p.kid.lock()
        assert await p.pick_handheld("go2") is False and p.picked.get() is None
        p.kid.unlock("1234")
        assert await p.pick_handheld("toaster") is False
        assert await p.pick_handheld("go2") and p.picked.get() == "go2"
        monkeypatch.setattr(main.rename, "installed", lambda home: {theirs: True})
        await p._uninstall()
        assert p.picked.get() == "go2"
        monkeypatch.setattr(main.rename, "installed", lambda home: {})
        await p._uninstall()
        assert p.picked.get() is None
    asyncio.run(go())


def test_stopped_while_it_starts_over(world):
    async def go():
        w = world(code="RC72LA")
        p = await w.start()
        task = asyncio.ensure_future(p.pick_handheld("ally"))
        await asyncio.sleep(0)
        await p._unload()
        await task
        assert all(t.done() for t in p.tasks)
    asyncio.run(go())


def test_drivers_that_come_late(world):
    async def go():
        w = world(code="83N0")
        rename(w)
        name = w.kernel.get(f"{PP}/name")
        attributes = w.root / "sys/class/firmware-attributes"
        attributes.rename(w.root / "later")
        w.kernel.put(f"{PP}/name", "something-else")
        p = await w.start()
        assert await p.pick_handheld("go2")
        await w.run(3)
        assert (await p.get_state())["handheld"]["unfit"]
        (w.root / "later").rename(attributes)
        w.kernel.put(f"{PP}/name", name)
        await w.run(40)
        st = await p.get_state()
        assert not st["handheld"]["unfit"] and st["can"]["power"]
        await p._unload()
    asyncio.run(go())


def test_choices_from_another_handheld_start_switched_off(world, tmp_path):
    """The drive moved, so the app finds other choices than its own."""
    async def go():
        w = world(code="83N6")
        p = await w.start()
        await p.set_game_mode("aaa")
        await w.run(5)
        await p._unload()
        saved = json.loads(open(main.SETTINGS).read())
        assert saved["handheld"] == "gos"
        saved["handheld"] = "go1"
        open(main.SETTINGS, "w").write(json.dumps(saved))
        w.waiting.clear()
        w.kernel.log.clear()
        p = await w.start()
        await w.run(20)
        st = await p.get_state()
        assert st["control"] == "off" and w.kernel.log == [] and st["settings"]["power"] == "aaa"
        await p._unload()
        saved.pop("handheld")                    # from a version before this one: carry on
        open(main.SETTINGS, "w").write(json.dumps(saved))
        w.waiting.clear()
        p = await w.start()
        assert (await p.get_state())["control"] == "together"
        await p._unload()
    asyncio.run(go())


def test_the_welcome_window_comes_once_per_handheld(world):
    async def go():
        w = world(code="83N0")
        p = await w.start()
        assert (await p.get_state())["welcome"]
        assert await p.welcomed() and not (await p.get_state())["welcome"]
        assert await p.pick_handheld("ally")               # picking another one is no reason to greet again
        await w.run(3)
        assert not (await p.get_state())["welcome"]
        assert p.settings["welcomed"] == p.info["model"]
        p.settings = {**p.settings, "welcomed": "83E1"}      # the drive comes from another handheld
        assert (await p.get_state())["welcome"]
        await p._unload()
    asyncio.run(go())


@pytest.mark.parametrize("theirs,asked", [('{"welcomed": "83E1"}', True), ('{"welcomed": "83N0"}', False), ("{}", False), ("nonsense", False),
                                          ("[]", False), (None, False)])
@pytest.mark.parametrize("name,folder", [("Glowy Legion", "Glowy Legion"), ("Glowy Legion", "Glowy Lights"), ("Glowy Lights", "Glowy Lights"),
                                         ("Remappy Buttons", "Remappy Buttons")])
def test_another_app_has_asked_already(world, tmp_path, monkeypatch, theirs, asked, name, folder):
    """Then this one does not ask again which handheld it is."""
    monkeypatch.setattr(main.decky, "DECKY_HOME", str(tmp_path / "decky"))
    for d in ("plugins/glowy", f"settings/{folder}"):
        (tmp_path / "decky" / d).mkdir(parents=True)
    (tmp_path / "decky/plugins/glowy/plugin.json").write_text(json.dumps({"name": name}))
    if theirs:
        (tmp_path / "decky/settings" / folder / "settings.json").write_text(theirs)

    async def go():
        p = await world(code="83E1").start()
        st = await p.get_state()
        assert st["welcome"] and st["asked"] is asked
        await p.welcomed()
        assert not (await p.get_state())["asked"]
        await p._unload()
    asyncio.run(go())
