import logging
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "py_modules"), os.path.join(HERE, "..")]

# Decky provides this module on the device. Paths are set per test.
decky = types.ModuleType("decky")
decky.logger = logging.getLogger("decky")
decky.DECKY_PLUGIN_SETTINGS_DIR = decky.DECKY_PLUGIN_RUNTIME_DIR = "/nonexistent"
decky.DECKY_HOME = decky.DECKY_USER_HOME = "/nonexistent"
decky.DECKY_PLUGIN_VERSION = "test"


async def _emit(*args):
    pass


decky.emit = _emit
sys.modules["decky"] = decky
