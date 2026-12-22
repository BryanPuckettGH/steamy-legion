"""Every handheld is recognized by what its maker wrote in the BIOS, and by nothing less."""
import pytest

from steamy import devices

DEVICES = [
    # sys_vendor, product_name, board_name, id, family
    ("LENOVO", "83E1", "LNVNB161216", "go1", "legion"),
    ("LENOVO", "83N0", "LNVNB161216", "go2", "legion"),
    ("LENOVO", "83N1", "LNVNB161216", "go2", "legion"),
    ("LENOVO", "83L3", "LNVNB161216", "gos", "legion"),
    ("LENOVO", "83N6", "LNVNB161216", "gos", "legion"),
    ("LENOVO", "83Q2", "LNVNB161216", "gos", "legion"),
    ("LENOVO", "83Q3", "LNVNB161216", "gos", "legion"),
    ("ASUSTeK COMPUTER INC.", "ROG Ally RC71L_RC71L", "RC71L", "ally", "ally"),
    ("ASUSTeK COMPUTER INC.", "ROG Ally X RC72LA_RC72LA", "RC72LA", "ally_x", "ally"),
    ("ASUSTeK COMPUTER INC.", "ROG Ally X RC72L_RC72L", "RC72L", "ally_x", "ally"),
    ("ASUSTeK COMPUTER INC.", "ROG Xbox Ally RC73YA_RC73YA", "RC73YA", "xbox_ally", "ally"),
    ("ASUSTeK COMPUTER INC.", "ROG Xbox Ally X RC73XA_RC73XA", "RC73XA", "xbox_ally_x", "ally"),
    ("ASUSTeK COMPUTER INC.", "ROG Xbox Ally X20 RC74XA_RC74XA", "RC74XA", "xbox_ally_x20", "ally"),
    ("Valve", "Jupiter", "Jupiter", "deck_lcd", "deck"),
    ("Valve", "Galileo", "Galileo", "deck_oled", "deck"),
    ("Micro-Star International Co., Ltd.", "Claw 8 AI+ A2VM", "MS-1T52", "claw_8", "claw"),
    ("Micro-Star International Co., Ltd.", "Claw A8 BZ2EM", "MS-1T8K", "claw_a8", "claw"),
    ("ZOTAC", "ZOTAC GAMING ZONE", "G0A1W", "zotac_zone", "zotac"),
    ("GPD", "G1618-04", "G1618-04", "gpd_win_4", "gpd"),
    ("AYANEO", "AYANEO 2S", "AYANEO 2S", "ayaneo_2", "ayaneo"),
    ("AYANEO", "AYANEO 2021 Pro", "AYANEO 2021 Pro", "ayaneo_2021", "ayaneo"),
    ("ONE-NETBOOK", "ONEXPLAYER F1Pro", "ONEXPLAYER F1Pro", "onexplayer_f1", "onexplayer"),
    ("ONE-NETBOOK", "ONEXPLAYER 3", "ONEXPLAYER 3", "onexplayer_3", "onexplayer"),
    ("ONE-NETBOOK", "ONEXPLAYER X2Mini PRO", "ONEXPLAYER X2Mini PRO", "onexplayer_x2_mini", "onexplayer"),
    ("ONE-NETBOOK", "ONEXPLAYER mini A07", "ONEXPLAYER mini A07", "onexplayer", "onexplayer"),
    ("ONE-NETBOOK", "ONE XPLAYER", "ONE XPLAYER", "onexplayer", "onexplayer"),
    ("ONE-NETBOOK", "Something new", "OXP-APEX", "onexplayer_apex", "onexplayer"),
    ("ayn", "Loki Max", "Loki Max", "ayn_loki", "ayn"),
    # Not on the list, or only half a match
    ("LENOVO", "82XX", "LNVNB161216", None, None),
    ("ASUSTeK COMPUTER INC.", "ROG Strix", "G614JV", None, None),
    ("Somebody", "Copy", "RC71L", None, None),
    ("Valve", "Fremont", "Fremont", None, None),
    ("Valve", "Jupiter 2", "Jupiter 2", None, None),
    ("GPD", "G9999-99", "G9999-99", None, None),
    ("", "", "", None, None),
]


@pytest.mark.parametrize("vendor,product,board,id_,family", DEVICES)
def test_detect(vendor, product, board, id_, family):
    files = {"sys_vendor": vendor, "product_name": product, "board_name": board}
    d = devices.detect(lambda path: files.get(path.rsplit("/", 1)[1]))
    assert (d["id"], d["family"]) == (id_, family)
    assert d["tested"] == (product == "83E1")
    assert d["name"] == (d["name"] if id_ else product or None)


def test_nothing_readable():
    assert devices.detect(lambda path: None) == {
        "id": None, "name": None, "family": None, "code": None, "tested": False, "by_hand": False, "found": None}


def test_only_the_bios_name_is_read():
    asked = []
    devices.detect(lambda path: asked.append(path))
    assert set(asked) == {devices.DMI + n for n in ("sys_vendor", "product_name", "board_name")}
