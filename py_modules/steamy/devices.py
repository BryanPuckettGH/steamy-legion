"""Which handheld is this? Reads the name the maker put in the BIOS, nothing else.

Used unchanged by Steamy Legion and Glowy Legion. It only says who the device is,
never what an app may do with it: that is for each app to decide.
"""

DMI = "/sys/class/dmi/id/"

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
# The only one somebody really tried these apps on.
TESTED = ("go1",)


def detect(read):
    """{"id", "name", "family", "code", "tested"}. `read(path)` gives the text of a
    file, or None. The id is None for a handheld this list does not know; its name is
    then what the device calls itself, which may be None too."""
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
