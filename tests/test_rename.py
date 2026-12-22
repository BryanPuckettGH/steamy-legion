"""The app got a new name. Nobody may lose anything over it, and never may two copies run at once."""

import asyncio
import json
import os

import pytest

from steamy import rename

import main

NEW, OLD = "Steamy Power", "Steamy Legion"


@pytest.fixture
def home(tmp_path):
    for folder in ("plugins", "settings", "data"):
        (tmp_path / folder).mkdir()
    return tmp_path


def put(home, name, folder=None):
    d = home / "plugins" / (folder or name)
    d.mkdir()
    (d / "plugin.json").write_text(json.dumps({"name": name, "flags": ["root"]}))
    return d


def off(home, *names):
    (home / "settings/loader.json").write_text(json.dumps({"disabled_plugins": names}))


# ------------------------------------------------------------ settings and data
def test_settings_are_copied_and_data_is_moved(home):
    for root in ("settings", "data"):
        (home / root / OLD / "deeper").mkdir(parents=True)
        (home / root / OLD / "a.json").write_text("1")
        os.chmod(home / root / OLD / "a.json", 0o600)
        (home / root / OLD / "deeper/b.json").write_text("2")
        (home / root / OLD / "link").symlink_to("nowhere")
    assert rename.folder(str(home / "settings" / OLD), NEW, OLD) == str(home / "settings" / NEW)
    assert rename.folder(str(home / "data" / OLD), NEW, OLD, move=True) == str(home / "data" / NEW)
    for root in ("settings", "data"):
        new = home / root / NEW
        assert (new / "a.json").read_text() == "1" and (new / "deeper/b.json").read_text() == "2"
        assert (new / "a.json").stat().st_mode & 0o777 == 0o600 and (new / "link").is_symlink()
    assert (home / "settings" / OLD / "a.json").read_text() == "1" and not (home / "data" / OLD).exists()
    assert sorted(p.name for p in (home / "settings").iterdir()) == [OLD, NEW]      # nothing half done is left


@pytest.mark.parametrize("move", [True, False])
def test_what_is_under_the_new_name_wins(home, move):
    for name in (OLD, NEW):
        (home / "settings" / name).mkdir()
        (home / "settings" / name / "settings.json").write_text(name)
    for given in (OLD, NEW):      # Decky may have the app in either folder
        assert rename.folder(str(home / "settings" / given), NEW, OLD, move) == str(home / "settings" / NEW)
    assert (home / "settings" / NEW / "settings.json").read_text() == NEW
    assert (home / "settings" / OLD / "settings.json").read_text() == OLD


@pytest.mark.parametrize("move", [True, False])
def test_an_empty_new_folder_does_not_hide_the_old_one(home, move):
    """Decky makes one before it starts an app."""
    (home / "settings" / NEW).mkdir()
    (home / "settings" / OLD).mkdir()
    (home / "settings" / OLD / "settings.json").write_text("mine")
    (home / "settings" / f"{NEW}.half").mkdir()       # the battery ran out here the last time
    (home / "settings" / f"{NEW}.half/settings.json").write_text("mi")
    rename.folder(str(home / "settings" / NEW), NEW, OLD, move)
    assert (home / "settings" / NEW / "settings.json").read_text() == "mine"
    assert move or not (home / "settings" / f"{NEW}.half").exists()


def test_a_first_start(home):
    (home / "settings" / NEW).mkdir()
    assert rename.folder(str(home / "settings" / NEW), NEW, OLD) == str(home / "settings" / NEW)
    assert rename.folder(str(home / "data" / OLD), NEW, OLD, move=True) == str(home / "data" / NEW)
    assert (home / "data" / NEW).is_dir()
    assert rename.folder(str(home / "data/Remappy Buttons"), "Remappy Buttons", None, move=True) == str(home / "data/Remappy Buttons")


def test_an_app_in_a_folder_with_another_name(home):
    (home / "settings/steamy-legion-main").mkdir()
    (home / "settings/steamy-legion-main/settings.json").write_text("mine")
    new = rename.folder(str(home / "settings/steamy-legion-main"), NEW, OLD)
    assert new == str(home / "settings" / NEW) and open(new + "/settings.json").read() == "mine"


@pytest.mark.parametrize("move,broken", [(True, "rename"), (False, "rename"), (False, "chown")])
def test_without_space_everything_stays_where_it_is(home, monkeypatch, move, broken):
    (home / "settings" / OLD).mkdir()
    (home / "settings" / OLD / "settings.json").write_text("mine")

    def full(*args, **kw):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(rename.os, broken, full)
    assert rename.folder(str(home / "settings" / OLD), NEW, OLD, move) == str(home / "settings" / OLD)
    monkeypatch.undo()
    assert [p.name for p in (home / "settings").iterdir()] == [OLD]
    assert rename.folder(str(home / "settings" / OLD), NEW, OLD, move) == str(home / "settings" / NEW)      # and the next start does it


# ------------------------------------------------------------ two copies
def test_the_old_name_gives_way(home):
    assert not rename.two(str(home / "nothing"), OLD, NEW, OLD)
    put(home, OLD)
    assert not rename.two(str(home), OLD, NEW, OLD)
    put(home, NEW)
    assert rename.two(str(home), OLD, NEW, OLD) and rename.two(str(home), NEW, NEW, OLD)
    off(home, NEW)      # then nobody else is there
    assert not rename.two(str(home), OLD, NEW, OLD)
    off(home, OLD)
    assert not rename.two(str(home), NEW, NEW, OLD)
    assert not rename.two(str(home), "Remappy Buttons", "Remappy Buttons", None)


def test_the_name_counts_and_not_the_folder(home):
    put(home, NEW, folder=OLD)
    assert rename.installed(str(home)) == {NEW: True} and not rename.two(str(home), NEW, NEW, OLD)


def test_waiting_for_the_old_copy_keeps_the_pin(home):
    """Decky removes the old one, which forgets the PIN: it takes that for the way out."""
    put(home, NEW)
    old, pin, pick = put(home, OLD), home / "settings/legion-kid-mode.json", home / "settings/legion-handheld.json"
    pin.write_text("secret")
    pin.chmod(0o600)

    async def go():
        task = asyncio.create_task(rename.alone(str(home), NEW, NEW, OLD, [str(pin), str(pick)], every=0.01))
        await asyncio.sleep(0.05)
        assert not task.done()
        pin.unlink()
        await asyncio.sleep(0.05)
        (old / "plugin.json").unlink()
        assert await asyncio.wait_for(task, 1)
    asyncio.run(go())
    assert pin.read_text() == "secret" and pin.stat().st_mode & 0o777 == 0o600 and not pick.exists()


def test_nobody_waits_alone(home):
    put(home, OLD)
    assert asyncio.run(rename.alone(str(home), OLD, NEW, OLD, ["/nonexistent"])) is False


# ------------------------------------------------------------ the name in Decky
def test_the_new_name_when_decky_stops(home):
    d = put(home, OLD)
    (d / "plugin.json").chmod(0o755)
    assert not rename.settle(str(d), str(home), NEW, OLD, stops=lambda: False)      # only this app stops
    assert json.loads((d / "plugin.json").read_text())["name"] == OLD
    assert rename.settle(str(d), str(home), NEW, OLD, stops=lambda: True)
    assert json.loads((d / "plugin.json").read_text()) == {"name": NEW, "flags": ["root"]}
    assert (d / "plugin.json").stat().st_mode & 0o777 == 0o755 and [p.name for p in d.iterdir()] == ["plugin.json"]
    assert not rename.settle(str(d), str(home), NEW, OLD, stops=lambda: True)


def test_never_two_with_the_new_name(home):
    d = put(home, OLD)
    put(home, NEW)
    assert not rename.settle(str(d), str(home), NEW, OLD, stops=lambda: True)
    assert not rename.settle(str(home / "gone"), str(home), NEW, OLD, stops=lambda: True)


@pytest.mark.parametrize("group,answer,stops", [
    ("0::/system.slice/plugin_loader.service\n", "deactivating\n", True), ("0::/system.slice/plugin_loader.service\n", "active\n", False),
    ("0::/system.slice/plugin_loader.service\n", "", False), ("0::/user.slice/session-2.scope\n", "deactivating\n", False)])
def test_is_decky_being_stopped(monkeypatch, tmp_path, group, answer, stops):
    asked = []
    (tmp_path / "cgroup").write_text(group)
    monkeypatch.setattr(rename, "open", lambda *a, **kw: open(tmp_path / "cgroup"), raising=False)
    monkeypatch.setattr(rename.subprocess, "run", lambda cmd, **kw: asked.append(cmd) or type("R", (), {"stdout": answer}))
    assert rename.decky_stops() is stops
    assert asked == ([["systemctl", "is-active", "plugin_loader.service"]] if "plugin_loader" in group else [])


# ------------------------------------------------------------ the whole app
def test_the_app_after_the_update(world, tmp_path, monkeypatch):
    """Installed as Steamy Legion, with settings, a PIN, a backup and its notes about the device."""
    w = world(code="83E1")
    decky, root = main.decky, tmp_path / "homebrew"
    d = (root / "plugins" / OLD)
    d.mkdir(parents=True)
    (d / "plugin.json").write_text(json.dumps({"name": OLD}))
    for name, value in {"SETTINGS_DIR": root / "settings" / OLD, "RUNTIME_DIR": root / "data" / OLD, "DIR": d, "NAME": OLD}.items():
        monkeypatch.setattr(decky, f"DECKY_PLUGIN_{name}", str(value), raising=False)
    monkeypatch.setattr(decky, "DECKY_HOME", str(root))
    settings = root / "settings" / OLD
    settings.mkdir(parents=True)
    (root / "data" / OLD).mkdir(parents=True)
    (root / "data" / OLD / "history.jsonl").write_text(json.dumps([1.0, "started", {}]) + "\n")
    kept = main.cfg.load(str(settings / "none.json"))
    kept.update(alert_temp=77, welcomed="83E1")
    main.cfg.save(str(settings / "settings.json"), kept)
    backups = tmp_path / "Steamy Legion backups"
    backups.mkdir()
    (backups / "Calm.json").write_text(json.dumps({"app": OLD, "model": "83E1", "saved_at": 5, "settings": {"alert_temp": 66}}))
    main.KidMode(str(root / "settings"), main.boottime).setup("1234")

    async def go():
        p = await w.start()
        st = await p.get_state()
        assert st["settings"]["alert_temp"] == 77 and not st["welcome"] and st["kid"]["on"]
        assert main.SETTINGS == str(root / "settings" / NEW / "settings.json") and main.RUNTIME == str(root / "data" / NEW)
        assert st["others"] == {"glowy": None, "remappy": None} and st["sister"] is None
        assert [b["name"] for b in p.backups.list()] == ["Calm"] and p.backups.load("device", "Calm") == {"alert_temp": 66}
        assert p.backups.save("device", "Calm", {}, "3.0.0") == "Calm 2" and (tmp_path / "Steamy Power backups/Calm 2.json").exists()
        assert p.backups.delete("device", "Calm") and not list(backups.iterdir())
        monkeypatch.setattr(rename.settle, "__defaults__", (lambda: True,))
        await p._unload()
        assert json.loads((d / "plugin.json").read_text())["name"] == NEW
        monkeypatch.setattr(decky, "DECKY_PLUGIN_NAME", NEW)       # Decky starts again
        p = await w.start()
        assert (await p.get_state())["settings"]["alert_temp"] == 77
        await p._unload()
    asyncio.run(go())


@pytest.mark.parametrize("me", [NEW, OLD])
def test_beside_its_other_copy_the_app_does_nothing(world, tmp_path, monkeypatch, me):
    w = world()
    monkeypatch.setattr(main.decky, "DECKY_HOME", str(tmp_path / "decky"))
    monkeypatch.setattr(main.decky, "DECKY_PLUGIN_NAME", me, raising=False)
    for name in (NEW, OLD):
        (tmp_path / "decky/plugins" / name).mkdir(parents=True, exist_ok=True)
        (tmp_path / "decky/plugins" / name / "plugin.json").write_text(json.dumps({"name": name}))
    pin = main.KidMode(str(tmp_path), main.boottime)
    pin.setup("1234")

    async def go():
        p = main.Plugin()
        task = asyncio.create_task(p._main())
        await asyncio.sleep(0.05)
        assert await p.get_state() is None and not hasattr(p, "power") and not task.done()
        if me == OLD:            # Decky removes it
            await p._uninstall()
            await p._unload()
            assert pin.on()
        task.cancel()
    asyncio.run(go())
    assert w.sys.writes == [] and w.ec.ops == []
