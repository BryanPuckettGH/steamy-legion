"""The whole backend against the pretend device, on a fast clock."""

import asyncio
import time
import types

from fakes import FakeEC, legion_go
from handheld_sim import Kernel

import main

MODE = "/sys/class/platform-profile/platform-profile-0/profile"
real_sleep = asyncio.sleep


class World:
    """`code`: one of the handhelds in handheld_sim, which answer as their kernels do. Without
    it a plain Legion Go. `sim`: what is special about this one."""
    kernel = None

    def __init__(self, tmp_path, monkeypatch, product="83E1", mode="balanced", code=None, sim=(), **ec):
        self.root, self.now, self.ec = tmp_path / "root", 1000.0, FakeEC(**ec)
        if code:
            self.root.mkdir()
            self.kernel = Kernel(self.root, code, **dict(sim))
            self.sys = self.kernel.attach(main.hw.Sys(str(self.root), log=lambda text: None))
        else:
            self.sys = legion_go(self.root, product=product, mode=mode)
        for name, value in {"SETTINGS_DIR": tmp_path / "Steamy Power", "RUNTIME_DIR": tmp_path / "data/Steamy Power",
                            "DIR": tmp_path / "decky/plugins/Steamy Power"}.items():
            value.mkdir(parents=True, exist_ok=True)
            monkeypatch.setattr(main.decky, f"DECKY_PLUGIN_{name}", str(value))
        main.find_folders()
        monkeypatch.setattr(main.hw, "Sys", lambda log=None: self.sys)
        monkeypatch.setattr(main.hw, "EC", lambda log=None: self.ec)
        # A stand-in module: patching the real one would stop asyncio's own clock.
        clock = types.SimpleNamespace(monotonic=lambda: self.now, time=time.time, strftime=time.strftime)
        monkeypatch.setattr(main, "time", clock)
        self.asleep = 0       # seconds, all sleeps together
        monkeypatch.setattr(main, "boottime", lambda: self.now + self.asleep)
        (tmp_path / "run").mkdir(exist_ok=True)
        monkeypatch.setitem(main.KidMode.__init__.__globals__, "RUN", str(tmp_path / "run"))
        monkeypatch.setattr(main.decky, "DECKY_USER_HOME", str(tmp_path))
        monkeypatch.setattr(main.system, "journal", lambda: ["a line"])
        monkeypatch.setattr(main.Plugin, "_shutting_down", staticmethod(lambda: False))
        self.waiting = []

        async def sleep(seconds):
            if seconds < 0.5:
                return await real_sleep(0)
            fut = asyncio.get_running_loop().create_future()
            self.waiting.append(fut)
            await fut
        fake = type("A", (), {k: getattr(asyncio, k) for k in ("CancelledError", "get_running_loop", "to_thread", "gather")})
        fake.sleep = staticmethod(sleep)
        monkeypatch.setattr(main, "asyncio", fake)

    def loops(self):
        return 3 if self.plugin._diagnosing() else 2

    def resting(self):
        return sum(not f.done() for f in self.waiting)

    async def start(self):
        p = self.plugin = main.Plugin()
        await p._main()
        p.power.delay = 0
        await asyncio.to_thread(p.power.look)
        return p

    async def run(self, seconds):
        for _ in range(seconds):
            for _ in range(500):
                if self.resting() >= self.loops():
                    break
                await real_sleep(0.001)
            self.now += 1
            self.ec.step()
            waiting, self.waiting = self.waiting, []
            for f in waiting:
                if not f.done():
                    f.set_result(None)
            await real_sleep(0)
        for _ in range(500):
            if self.resting() >= self.loops():
                return
            await real_sleep(0.001)
