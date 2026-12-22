"""Valve's own fan program for the Steam Deck, with one thing added: the fan never turns
slower than Steamy Legion asks for. Everything else stays Valve's, also when it is hot.

While somebody uses that, Valve's own service starts this file (see deckfan.py). It stands
in /run, runs without the app, and becomes plain Valve again seven seconds after the app
stops asking, or when anything here does not fit.
"""

import ast
import json
import os
import sys
import time

VALVE = "/usr/share/jupiter-fan-control/fancontrol.py"
WISH = "/run/steamy-legion/deck-fan.json"
LEASE_S = 7
MOST = 7300     # RPM. The driver takes no more


def wish(path=WISH):
    """The speed the app asks for right now, or 0."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            asked = json.loads(os.read(fd, 100))
        finally:
            os.close(fd)
        age = time.clock_gettime(time.CLOCK_BOOTTIME) - asked["at"]
        return max(0, min(MOST, int(asked["rpm"]))) if 0 <= age <= LEASE_S else 0
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return 0


def split(source, name=VALVE):
    """(everything but the start, the start). ValueError when it is not the program we know."""
    tree = ast.parse(source, name)
    start = tree.body.pop()
    fan = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "Fan"]
    speeds = [f for c in fan for f in c.body if isinstance(f, ast.FunctionDef) and f.name == "set_speed"]
    if not (isinstance(start, ast.If) and "__main__" in ast.dump(start.test) and not start.orelse
            and len(speeds) == 1 and [a.arg for a in speeds[0].args.args] == ["self", "speed"]):
        raise ValueError("Valve's fan program has changed")
    return compile(tree, name, "exec"), compile(ast.Module([start], []), name, "exec")


def main():
    sys.argv = [VALVE, "--run"]
    sys.path.insert(0, os.path.dirname(VALVE))
    try:
        with open(VALVE, encoding="utf-8") as f:
            body, start = split(f.read())
        space = {"__name__": "__main__", "__file__": VALVE}
        exec(body, space)
        valves = space["Fan"].set_speed
        space["Fan"].set_speed = lambda self, speed: valves(self, max(speed, wish()))
    except Exception as e:
        print(f"Steamy Legion: {type(e).__name__}: {e}. The fan stays with Valve's program.", flush=True)
        os.execv(VALVE, sys.argv)
    exec(start, space)      # from here on it runs, stops and fails as Valve's program does


if __name__ == "__main__":
    main()
