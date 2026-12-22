"""Where this Lenovo handheld keeps its fan controls, read from its own firmware.

Every PC carries a table from its maker (the DSDT) that Linux itself runs. Lenovo names the
fan bytes in it. So the app can ask the device before it writes, and never has to guess an
address from the model number. Nothing here writes or opens the fan chip.

    find("/sys/firmware/acpi/tables/DSDT")   (root only) returns
    {"kind": "table-s", "window": 0xFE0B0000, "version": 0xFE0B0300, "points": 0xFE0B0A06,
     "commit": (0xFE0B0316, 6), "full": 0xFE0B0A14, "mode": 0xFE0B0A13, "speed_word": 0x06C0}      Go S
    {"kind": "table-1", "window": ..., "points": ..., "switch": ..., "full": (address, bit), "switch_on": 1}   83E1
    None: anything that is not exactly one of these. Then do not write.
"""

import re

MEMORY, LIMIT = 0x00, 1 << 20
WINDOW = range(0xFE000000, 0xFF000000)   # the chip's place on these AMD devices, never RAM


def _length(d, i):
    n = d[i] >> 6
    if not n:
        return d[i] & 0x3F, 1
    return sum([d[i] & 0x0F] + [d[i + 1 + k] << (4 + 8 * k) for k in range(n)]), 1 + n


def _number(d, i):
    if d[i] in (0, 1):
        return d[i], 1
    n = {0x0A: 1, 0x0B: 2, 0x0C: 4}[d[i]]
    return int.from_bytes(d[i + 1:i + 1 + n], "little"), 1 + n


def region(d, name):
    """(first address, length) of a piece of memory that the firmware names exactly once."""
    at = [m.start() for m in re.finditer(re.escape(b"\x5b\x80" + name), d)]
    if len(at) != 1 or d[at[0] + 6] != MEMORY:
        return None
    base, n = _number(d, at[0] + 7)
    return base, _number(d, at[0] + 7 + n)[0]


def fields(d, name):
    """{field: (bit, width)} of that memory. ValueError when anything in it is unknown or named twice."""
    out = {}
    for m in re.finditer(rb"\x5b\x81", d):
        size, n = _length(d, m.end())
        p, end, bit = m.end() + n, m.end() + size, 0
        if d[p:p + 4] != name:
            continue
        p += 5
        while p < end:
            if d[p] == 0x00:                     # unnamed gap
                w, n = _length(d, p + 1)
                p += 1 + n
            elif d[p] == 0x01:                   # access rule
                p += 3
                continue
            elif re.match(rb"[A-Z_]", d[p:p + 1]):
                w, n = _length(d, p + 4)
                key = d[p:p + 4].decode()
                if key in out:
                    raise ValueError(key)
                out[key] = (bit, w)
                p += 4 + n
            else:
                raise ValueError(hex(d[p]))
            bit += w
        if p != end:
            raise ValueError("size")
    return out


def _row(f, names):
    """The first byte of whole bytes that stand in one row, in this order."""
    spots = [f.get(n) for n in names]
    if None in spots or any(w != 8 or b % 8 for b, w in spots):
        return None
    first = spots[0][0] // 8
    return first if [b // 8 for b, _ in spots] == list(range(first, first + len(spots))) else None


def _whole(f, name):
    b, w = f.get(name, (1, 0))
    return b // 8 if w == 8 and not b % 8 else None


def read(d):
    try:
        if d[:4] != b"DSDT" or int.from_bytes(d[4:8], "little") != len(d) or sum(d) & 0xFF:
            return None
        if region(d, b"ERAM") and region(d, b"SMA2"):
            (a, n), (b, m) = region(d, b"ERAM"), region(d, b"SMA2")
            e, s = fields(d, b"ERAM"), fields(d, b"SMA2")
            points = _row(s, [f"F9F{i}" for i in range(10)])
            commit, full, mode = e.get("CMFT"), _whole(s, "FFSD"), _whole(s, "THMM")
            if (None in (points, commit, full, mode) or commit[1] != 1 or a not in WINDOW or a >> 12 != b >> 12
                    or commit[0] // 8 >= n or points + 10 > m or full >= m or mode >= m):
                return None
            # Lenovo's own "how fast is the fan" reads this word of the chip's memory.
            speed = 0x06C0 if all(d.count(b"RDER\x0b" + w.to_bytes(2, "little")) == 1 for w in (0x6C0, 0x6C1)) else None
            return {"kind": "table-s", "window": a & ~0xFFF, "version": a, "points": b + points,
                    "commit": (a + commit[0] // 8, commit[0] % 8), "full": b + full, "mode": b + mode, "speed_word": speed}
        if region(d, b"ECMM") and region(d, b"EFAN"):
            (a, n), (b, m) = region(d, b"ECMM"), region(d, b"EFAN")
            e, t = fields(d, b"ECMM"), fields(d, b"EFAN")
            points, switch, full = _row(t, [f"F10{i:X}" for i in range(1, 11)]), _whole(e, "SFNT"), e.get("FFSS")
            if (None in (points, switch, full) or full[1] != 1 or a not in WINDOW or a >> 12 != b >> 12
                    or switch >= n or points + 10 > m or full[0] // 8 >= n):
                return None
            at = d.find(b"SFAN")                 # Method (SFAN) switches the table on: SFNT = One, or 0xAA before N3CN29WW
            on = re.search(rb"SFAN.{0,24}?\x70(\x01|\x0a.)[\x5e/A-Z0-9_\x03\x04.]{0,24}SFNT", d[at:], re.S)
            return {"kind": "table-1", "window": a & ~0xFFF, "points": b + points, "switch": a + switch,
                    "full": (a + full[0] // 8, full[0] % 8), "switch_on": _number(on[1], 0)[0] if on else None}
    except (IndexError, KeyError, ValueError):
        pass
    return None


def find(path="/sys/firmware/acpi/tables/DSDT"):
    try:
        with open(path, "rb") as f:
            return read(f.read(LIMIT))
    except OSError:
        return None


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        r = find(p)
        print(p.rsplit("/", 1)[-1], r and {k: hex(v) if isinstance(v, int) and v > 9 else
                                           (hex(v[0]), v[1]) if isinstance(v, tuple) else v for k, v in r.items()})
