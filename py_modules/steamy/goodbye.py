"""Lets this app clean up when Decky stops it.

When an app is switched off, updated or removed, Decky hangs up first and only then asks
the app to stop. The part of Decky that runs inside the app then keeps reading from the
closed line without a pause, so `_unload` never gets its turn, and after five seconds
Decky ends the app by force (decky-loader issues 975 and 983). With this patch it waits
quietly instead. Decky itself is not touched, only the copy of it in this app's process.

Used unchanged by Steamy Power, Glowy Lights and Remappy Buttons. Call it as soon as main.py is loaded.
"""

import asyncio
import inspect
import os
import signal
import sys

ALONE_S = 15     # longer than a clean stop ever takes


def patch():
    """False if this version of Decky works differently. Then nothing was changed."""
    module = next((m for name, m in list(sys.modules.items()) if name.endswith("localplatform.localsocket")), None)
    socket = getattr(module, "UnixSocket", None)
    read = getattr(socket, "_read_single_line", None)
    if not inspect.iscoroutinefunction(read):
        return False
    decky = os.getppid()

    async def read_or_wait(self, reader):
        line = await read(self, reader)
        if line or not reader.at_eof():
            return line
        # Decky hung up. Usually it asks us to stop right after that. If it crashed, nobody
        # will, and a forgotten app would go on steering the device next to the new one.
        alone = 0
        while alone < ALONE_S:
            await asyncio.sleep(1)
            alone = alone + 1 if os.getppid() != decky else 0
        os.kill(os.getpid(), signal.SIGTERM)
        await asyncio.Event().wait()

    socket._read_single_line = read_or_wait
    return True
