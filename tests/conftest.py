import logging
import os
import sys
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "py_modules"), os.path.join(HERE, "..")]

# Decky provides this module on the device. Paths are set per test.
decky = types.ModuleType("decky")
decky.logger = logging.getLogger("decky")
decky.DECKY_PLUGIN_SETTINGS_DIR = decky.DECKY_PLUGIN_RUNTIME_DIR = decky.DECKY_PLUGIN_DIR = "/nonexistent/a/b"
decky.DECKY_HOME = decky.DECKY_USER_HOME = "/nonexistent"
decky.DECKY_PLUGIN_VERSION = "test"


async def _emit(*args):
    pass


decky.emit = _emit
sys.modules["decky"] = decky


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Makes pretend devices with the app on them."""
    from world import World
    made = []

    def make(**kw):
        made.append(World(tmp_path, monkeypatch, **kw))
        return made[-1]
    make.expected = []
    yield make
    # The loops of the app catch everything, so a mistake in them would go unnoticed.
    errors = [kw["error"] for w in made if hasattr(w, "plugin") for _, code, kw in w.plugin.log.read(4000) if code == "error"]
    assert [e for e in errors if not e.startswith(tuple(make.expected))] == []
