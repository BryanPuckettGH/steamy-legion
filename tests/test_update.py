"""Updates, without a network. The last test guards the zip that is really shipped."""

import io
import json
import pathlib
import zipfile

import pytest

from steamy import update

ROOT = pathlib.Path(__file__).parent.parent
ZIP = (ROOT / "download/SteamyLegion.zip").read_bytes()
VERSION = json.loads((ROOT / "package.json").read_text())["version"]


def server(version=VERSION, data=ZIP):
    return lambda path: json.dumps({"version": version}).encode() if path == "package.json" else data


def rebuilt(change):
    """The real zip with `change(name, bytes)` applied; None drops a file."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(ZIP)) as old, zipfile.ZipFile(out, "w") as new:
        for n in old.namelist():
            r = change(n, old.read(n))
            if r is not None:
                new.writestr(*r)
    return out.getvalue()


def test_versions():
    assert update.newer("1.10.0", "1.9.9") and not update.newer("1.3.0", "1.3.0")
    assert not update.newer("1.4.0-beta", "1.3.0") and not update.newer(None, "1.3.0") and not update.newer("2.0.0", "?")


def test_good_update(tmp_path):
    r = update.download(str(tmp_path), "1.0.0", server())
    assert r["version"] == VERSION and open(r["path"], "rb").read() == ZIP


@pytest.mark.parametrize("code,current,fetch", [
    ("up_to_date", VERSION, server()),
    ("too_soon", "1.0.0", server(version="99.0.0")),
    ("bad_file", "1.0.0", server(data=ZIP[:5000])),
    ("bad_file", "1.0.0", server(data=b"<html>")),
    ("bad_file", "1.0.0", server(version="latest")),
    ("bad_file", "1.0.0", server(data=rebuilt(lambda n, b: None if n.endswith("fan.py") else (n, b)))),
    ("bad_file", "1.0.0", server(data=rebuilt(lambda n, b: (n.replace("main.py", "../main.py"), b)))),
    ("bad_file", "1.0.0", server(data=rebuilt(lambda n, b: (n, b.replace(b"Steamy Legion", b"Other") if n.endswith("plugin.json") else b)))),
])
def test_bad_updates_never_reach_decky(tmp_path, code, current, fetch):
    with pytest.raises(update.UpdateError, match=code):
        update.download(str(tmp_path), current, fetch)
    assert not list(tmp_path.iterdir())


def test_the_shipped_zip_matches_the_source():
    """Fails when somebody forgets `pnpm run package`."""
    update.check_zip(ZIP, VERSION)
    with zipfile.ZipFile(io.BytesIO(ZIP)) as z:
        for f in ("main.py", "plugin.json", "package.json", *map(str, pathlib.Path("py_modules/steamy").glob("*.py"))):
            assert z.read(f"Steamy Legion/{f}") == (ROOT / f).read_bytes(), f


def test_the_sister_app_is_checked_the_same_way(tmp_path):
    def app(name):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for f in ("main.py", "dist/index.js", "py_modules/glowy/engine.py"):
                z.writestr(f"{name}/{f}", "x")
            z.writestr(f"{name}/plugin.json", json.dumps({"name": name}))
            z.writestr(f"{name}/package.json", '{"version": "1.0.0"}')
        return {"package.json": b'{"version": "1.0.0"}', "download/GlowyLegion.zip": out.getvalue()}
    r = update.download(str(tmp_path), None, app(update.SISTER).__getitem__, update.SISTER)
    assert (r["name"], r["version"]) == ("Glowy Legion", "1.0.0") and r["path"].endswith("sister.zip")
    with pytest.raises(update.UpdateError, match="bad_file"):
        update.download(str(tmp_path), None, app("Something Else").__getitem__, update.SISTER)


def test_whether_the_sister_app_is_there(tmp_path):
    from steamy import system
    assert system.plugins(str(tmp_path)) == {}
    (tmp_path / "plugins/x").mkdir(parents=True)
    (tmp_path / "plugins/x/plugin.json").write_text('{"name": "Glowy Legion"}')
    assert system.plugins(str(tmp_path)) == {update.SISTER: True}
    (tmp_path / "settings").mkdir()
    (tmp_path / "settings/loader.json").write_text('{"disabled_plugins": ["Glowy Legion"]}')
    assert system.plugins(str(tmp_path)) == {update.SISTER: False}


CHANGES = json.loads((ROOT / "changes.json").read_text())


def test_every_version_says_what_changed():
    versions = [v["version"] for v in CHANGES]
    assert versions[0] == VERSION
    assert versions == sorted(versions, key=update.parse, reverse=True) and len(set(versions)) == len(versions)
    assert all(v["changes"] and len(set(v["changes"])) == len(v["changes"]) for v in CHANGES)


def test_changes_of_all_skipped_versions():
    listed = lambda path: json.dumps(CHANGES).encode()
    assert [v["version"] for v in update.changes("1.9.1", "2.1.0", listed)] == ["2.1.0", "2.0.0"]
    assert update.changes(VERSION, VERSION, listed) == []


@pytest.mark.parametrize("data", [b"", b"<html>", b"{}", b"[1]", b'[{"version": "9.0.0"}]', b'[{"version": "9.0.0", "changes": 3}]', b"null"])
def test_a_broken_list_of_changes_does_not_stop_an_update(data):
    assert update.changes("1.0.0", "9.0.0", lambda path: data) == []


def test_no_network_for_the_list():
    def fetch(path):
        raise update.UpdateError("offline")
    assert update.changes("1.0.0", "9.0.0", fetch) == []
