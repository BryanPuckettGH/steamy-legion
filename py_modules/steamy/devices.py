"""Which handheld is this? Reads the name the maker put in the BIOS, or takes the one that
its owner picked by hand, because a modified BIOS or system can hide the name.

Used unchanged by Steamy Power, Glowy Lights and Remappy Buttons. It only says who the device is,
never what an app may do with it: that is for each app to decide. A pick can be wrong, so
an app must still look for the parts it wants to steer before it writes to them.
"""

import json
import os

DMI = "/sys/class/dmi/id/"
PICKED = "legion-handheld.json"      # in Decky's settings folder. All our apps read it, so the name stays

# By product name. Lenovo's are machine types, which no other device has.
LENOVO = {
    "83E1": ("go1", "Legion Go"),
    "83N0": ("go2", "Legion Go 2"),       # Ryzen Z2 Extreme
    "83N1": ("go2", "Legion Go 2"),       # Ryzen Z2
    "83L3": ("gos", "Legion Go S"),       # Ryzen Z2 Go
    "83Q2": ("gos", "Legion Go S"),       # Ryzen Z2 Go
    "83N6": ("gos", "Legion Go S"),       # Ryzen Z1 Extreme
    "83Q3": ("gos", "Legion Go S"),       # Ryzen Z1 Extreme
}
# By maker, then board name. ASUS adds a letter to some of them, so there the beginning counts.
BOARDS = {
    "ASUS": ("ally", {
        "RC71L": ("ally", "ROG Ally"),
        "RC72L": ("ally_x", "ROG Ally X"),
        "RC73YA": ("xbox_ally", "ROG Xbox Ally"),
        "RC73XA": ("xbox_ally_x", "ROG Xbox Ally X"),
        "RC74XA": ("xbox_ally_x20", "ROG Xbox Ally X20"),
    }),
    "Valve": ("deck", {
        "Jupiter": ("deck_lcd", "Steam Deck LCD"),
        "Galileo": ("deck_oled", "Steam Deck OLED"),
    }),
    "Micro-Star": ("claw", {
        "MS-1T41": ("claw_a1m", "MSI Claw A1M"),
        "MS-1T42": ("claw_7", "MSI Claw 7 AI+"),
        "MS-1T52": ("claw_8", "MSI Claw 8 AI+"),
        "MS-1T8K": ("claw_a8", "MSI Claw A8"),
        "MS-1T91": ("claw_8_ex", "MSI Claw 8 EX AI+"),
    }),
    "ZOTAC": ("zotac", {
        "G0A1W": ("zotac_zone", "Zotac Zone"),
        "G1A1W": ("zotac_zone", "Zotac Zone"),
    }),
}
# By maker, then product or board name. The longest beginning that fits wins.
PRODUCTS = {
    "GPD": ("gpd", {
        "G1617-01": ("gpd_win_mini", "GPD Win Mini"),
        "G1617-02": ("gpd_win_mini", "GPD Win Mini"),
        "G1618-03": ("gpd_win_3", "GPD Win 3"),
        "G1618-04": ("gpd_win_4", "GPD Win 4"),
        "G1618-05": ("gpd_win_5", "GPD Win 5"),
        "G1619-04": ("gpd_win_max_2", "GPD Win Max 2"),
        "G1619-05": ("gpd_win_max_2", "GPD Win Max 2"),
    }),
    "AYA": ("ayaneo", {     # AYANEO, and AYA NEO on the oldest ones
        "AYANEO 2": ("ayaneo_2", "AYANEO 2"),
        "AYANEO 2021": ("ayaneo_2021", "AYANEO 2021"),
        "AYANEO 3": ("ayaneo_3", "AYANEO 3"),
        "AYA NEO": ("ayaneo_2021", "AYANEO 2021"),
        "AIR": ("ayaneo_air", "AYANEO AIR"),
        "AYANEO AIR": ("ayaneo_air", "AYANEO AIR"),
        "GEEK": ("ayaneo_geek", "AYANEO GEEK"),
        "AYANEO GEEK": ("ayaneo_geek", "AYANEO GEEK"),
        "NEXT": ("ayaneo_next", "AYANEO NEXT"),
        "AYANEO NEXT": ("ayaneo_next", "AYANEO NEXT"),
        "KUN": ("ayaneo_kun", "AYANEO KUN"),
        "AYANEO KUN": ("ayaneo_kun", "AYANEO KUN"),
        "SLIDE": ("ayaneo_slide", "AYANEO SLIDE"),
        "FLIP": ("ayaneo_flip", "AYANEO FLIP"),
    }),
    "ONE-NETBOOK": ("onexplayer", {
        "ONEXPLAYER": ("onexplayer", "ONEXPLAYER"),
        "ONE XPLAYER": ("onexplayer", "ONEXPLAYER"),
        "ONEXPLAYER F1": ("onexplayer_f1", "OneXFly F1"),
        "ONEXPLAYER 2": ("onexplayer_2", "ONEXPLAYER 2"),
        "ONEXPLAYER 3": ("onexplayer_3", "ONEXPLAYER 3"),
        "OXP-3": ("onexplayer_3", "ONEXPLAYER 3"),
        "ONEXPLAYER APEX": ("onexplayer_apex", "ONEXPLAYER APEX"),
        "OXP-APEX": ("onexplayer_apex", "ONEXPLAYER APEX"),
        "ONEXPLAYER X2Mini": ("onexplayer_x2_mini", "ONEXPLAYER X2 Mini"),
        "ONEXPLAYER X1": ("onexplayer_x1", "ONEXPLAYER X1"),
        "ONEXPLAYER G1": ("onexplayer_g1", "ONEXPLAYER G1"),
    }),
    "AOKZOE": ("onexplayer", {      # made by the same company
        "AOKZOE A1": ("aokzoe_a1", "AOKZOE A1"),
        "AOKZOE A2": ("aokzoe_a2", "AOKZOE A2"),
    }),
    "ayn": ("ayn", {"Loki": ("ayn_loki", "AYN Loki")}),
}
# To pick from by hand, in this order.
MAKERS = (("Lenovo", ("legion", LENOVO)), ("ASUS", BOARDS["ASUS"]), ("Valve", BOARDS["Valve"]), ("MSI", BOARDS["Micro-Star"]),
          ("ZOTAC", BOARDS["ZOTAC"]), ("GPD", PRODUCTS["GPD"]), ("AYANEO", PRODUCTS["AYA"]),
          ("ONEXPLAYER", PRODUCTS["ONE-NETBOOK"]), ("AOKZOE", PRODUCTS["AOKZOE"]), ("AYN", PRODUCTS["ayn"]))
# The only one somebody really tried these apps on.
TESTED = ("go1",)


def makers():
    """[{"maker", "models": [{"id", "name"}]}]: every handheld once, for somebody to pick from."""
    return [{"maker": maker, "models": [{"id": id_, "name": name} for id_, name in dict.fromkeys(models.values())]}
            for maker, (_, models) in MAKERS]


def detect(read, picked=None):
    """{"id", "name", "family", "code", "tested", "by_hand", "found"}. `read(path)` gives the
    text of a file, or None. The id is None for a handheld this list does not know; its name
    is then what the device calls itself, which may be None too. `picked` is an id from
    `makers`, and wins. "code" always comes from the device, "found" is the name it was
    recognized by without anybody's help, or None, and a pick never counts as "tested"."""
    device = _by_itself(read)
    device.update(by_hand=False, found=device["name"] if device["id"] else None)
    if picked and picked != device["id"]:
        for _, (family, models) in MAKERS:
            name = dict(models.values()).get(picked)
            if name:
                device.update(id=picked, name=name, family=family, tested=False, by_hand=True)
    return device


class Picked:
    """What was picked by hand, for all our apps: one small file in Decky's settings folder,
    next to the one of Kid Mode. It only counts on the device it was picked on, so a drive
    that moves to another handheld does not take the pick along."""

    def __init__(self, settings_root, read):
        self.path = os.path.join(settings_root, PICKED)
        self.own = _by_itself(read)["id"]
        self.on = [(read(DMI + name) or "").strip() for name in ("sys_vendor", "product_name", "board_name")]

    def get(self):
        """An id, or None: the app finds out by itself."""
        try:
            with open(self.path) as f:
                data = json.load(f)
            return data["id"] if data["on"] == self.on and isinstance(data["id"], str) else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def put(self, id_):
        """None, or what the device says itself anyway, brings back "by itself"."""
        if id_ is not None and id_ not in [m["id"] for maker in makers() for m in maker["models"]]:
            return False
        try:
            if id_ is None or id_ == self.own:
                if os.path.exists(self.path):
                    os.remove(self.path)
                return True
            with open(self.path + ".tmp", "w") as f:
                json.dump({"id": id_, "on": self.on}, f)
            os.replace(self.path + ".tmp", self.path)
            return True
        except OSError:
            return False


def _by_itself(read):
    def dmi(name):
        return (read(DMI + name) or "").strip()

    def found(family, code, id_, name):
        return {"id": id_, "name": name, "family": family, "code": code, "tested": id_ in TESTED}

    vendor, product, board = dmi("sys_vendor"), dmi("product_name"), dmi("board_name")
    if product in LENOVO:
        return found("legion", product, *LENOVO[product])
    for maker, (family, boards) in BOARDS.items():
        if vendor.lower().startswith(maker.lower()):
            fits = [b for b in boards if board == b or maker == "ASUS" and board.startswith(b)]
            if fits:
                return found(family, board, *boards[fits[0]])
    for maker, (family, products) in PRODUCTS.items():
        fits = [p for p in products if product.startswith(p) or board.startswith(p)] if vendor.startswith(maker) else []
        if fits:
            return found(family, product, *products[max(fits, key=len)])
    return found(None, None, None, product or None)
