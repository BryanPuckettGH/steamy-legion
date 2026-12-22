"""Decky hangs up before it asks an app to stop. The app must still get its turn."""

import asyncio
import sys
import types

from steamy import goodbye


class Reader:
    def at_eof(self):
        return True


def test_a_closed_line_does_not_keep_the_app_busy(monkeypatch):
    class UnixSocket:
        reads = 0

        async def _read_single_line(self, reader):      # as in Decky: at the end it returns at once, every time
            UnixSocket.reads += 1
            return ""

    module = types.SimpleNamespace(UnixSocket=UnixSocket)
    monkeypatch.setitem(sys.modules, "decky_loader.localplatform.localsocket", module)
    assert goodbye.patch()

    async def day():
        async def decky():
            while True:
                await UnixSocket()._read_single_line(Reader())
        listening = asyncio.create_task(decky())
        await asyncio.wait_for(asyncio.sleep(0.05), 2)      # never got its turn before
        listening.cancel()
        assert UnixSocket.reads == 1
    asyncio.run(day())


def test_another_decky_is_left_alone(monkeypatch):
    monkeypatch.setitem(sys.modules, "decky_loader.localplatform.localsocket", types.SimpleNamespace())
    assert goodbye.patch() is False
