"""Saving and restoring settings. The files are open to anyone, so nothing in them is trusted."""

import asyncio
import json
import os

import pytest
from test_plugin import World

from steamy.backups import Backups, clean_name


@pytest.fixture
def world(tmp_path, monkeypatch):
    return lambda **kw: World(tmp_path, monkeypatch, **kw)


@pytest.fixture
def box(tmp_path):
    (tmp_path / "home/Desktop").mkdir(parents=True)
    (tmp_path / "media/CARD").mkdir(parents=True)
    (tmp_path / "media/not-mounted").mkdir()
    return Backups("App", "83E1", str(tmp_path / "home"), (f"{tmp_path}/media/*",), lambda p: p.endswith("CARD"))


def test_save_list_load_delete(box, tmp_path):
    card = str(tmp_path / "media/CARD")
    assert [p["id"] for p in box.places()] == ["device", card]
    assert box.save("device", "  Travel! /../ ", {"a": 1}, "2") == "Travel"
    assert box.save("device", "Travel", {"a": 2}, "2") == "Travel 2"      # never over another one
    assert box.save(card, "", {"a": 3}, "2") == "My settings"
    assert box.save("/etc", "x", {}, "2") is None
    assert {(b["place"], b["name"]) for b in box.list()} == {
        ("device", "Travel"), ("device", "Travel 2"), (card, "My settings")}
    assert box.load("device", "Travel 2") == {"a": 2} and box.load(card, "My settings") == {"a": 3}
    assert box.delete("device", "Travel") and not box.delete("device", "Travel") and len(box.list()) == 2
    # The same files on a second device.
    assert Backups("App", "83E1", box.home, box.media, box.is_mount).load("device", "Travel 2") == {"a": 2}


def test_only_own_files_are_touched(box, tmp_path):
    box.save("device", "ok", {}, "2")
    folder = tmp_path / "home/Desktop/App backups"
    secret = tmp_path / "secret.json"
    secret.write_text(json.dumps({"app": "App", "model": "83E1", "settings": {"s": 1}}))
    os.symlink(secret, folder / "link.json")
    os.mkfifo(folder / "pipe.json")
    (folder / "junk.json").write_text("{")
    (folder / "other.json").write_text(json.dumps({"app": "Other", "settings": {}}))
    (folder / "deep.json").write_text("[" * 200000)
    (folder / "model.json").write_text(json.dumps({"app": "App", "model": "83L3", "settings": {}, "saved_at": "x"}))
    assert {b["name"]: b["fits"] for b in box.list()} == {"ok": True, "model": False}
    for name in ("link", "../../../secret", "junk", "model"):
        assert box.load("device", name) is None
    assert not box.delete("device", "link") and not box.delete("device", "../../../secret") and secret.exists()


def test_a_folder_that_is_a_link_is_not_used(box, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    os.symlink(tmp_path / "elsewhere", tmp_path / "home/Desktop/App backups")
    assert box.save("device", "x", {}, "2") is None and box.list() == [] and not os.listdir(tmp_path / "elsewhere")


def test_names():
    assert clean_name("a" * 99) == "a" * 40 and clean_name(None) == "" and clean_name("..") == ""


def test_restoring_brings_every_choice_back(world, tmp_path):
    async def go():
        w = world(mode="balanced")
        p = await w.start()
        await w.run(3)
        await p.set_game_mode("indie", "battery")
        await p.set_game_mode("full", "charger")
        await p.set_setting("alert_temp", 80)
        await p.kid_setup("1234")
        assert await p.save_backup("device", "Both") == "Both"
        text = next((tmp_path).rglob("Both.json")).read_text()
        assert "salt" not in text and "1234" not in text
        saved = json.loads(json.dumps(p.settings))
        await p.set_control("off")
        await p.set_switch("same")
        await p.set_setting("alert_temp", 90)
        await w.run(5)
        assert not p.fan.driving
        assert await p.restore_backup("device", "Both") and p.settings == saved
        await w.run(8)
        assert p.power.mode() == "low-power" and p.fan.driving
        assert not await p.restore_backup("device", "nothing")
        await p.kid_lock()
        assert await p.restore_backup("device", "Both") is False
        assert await p.delete_backup("device", "Both") is False
        assert len((await p.get_backups())["backups"]) == 1
        await p._unload()
    asyncio.run(go())


def test_a_changed_backup_cannot_do_harm(world, tmp_path):
    async def go():
        w = world()
        p = await w.start()
        await w.run(3)
        await p.save_backup("device", "x")
        f = next((tmp_path).rglob("x.json"))
        d = json.loads(f.read_text())
        bad = {"tdp": 15, "minGpuFrequency": 1, "maxGpuFrequency": 2, "gpuMode": "BALANCE", "cpuMode": "manual"}
        d["settings"]["sets"] = {"battery": {
            "fan_enabled": True, "preset": "custom", "sync_fan": False, "steps": [0, 0, 0, 0, 0, 0], "profiles": {
                "1": dict(bad, tdp=999), "2": dict(bad, powerGovernor="../../x\n"), "3": dict(bad, smt="no"),
                "4": dict(bad, gpuMode="BOOM"), "5": dict(bad, tdp=True), "default": bad, "6": 7}}}
        f.write_text(json.dumps(d))
        assert await p.restore_backup("device", "x")
        s = p.settings["sets"]["battery"]
        assert set(s["profiles"]) == {"default"} and s["steps"][-1] == 100
        await w.run(5)
        await p._unload()
    asyncio.run(go())
