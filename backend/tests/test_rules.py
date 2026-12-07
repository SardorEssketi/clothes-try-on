from app.catalog.base import Product
from app.config import slots_config
from app.outfit.rules import SlotRules

R = SlotRules(slots_config())


def P(pid: str, cat: str, subtype: str = "x") -> Product:
    return Product(id=pid, name={"uz": pid, "ru": pid, "en": pid}, category=cat,
                   subtype=subtype, section="women", price=1, sizes=[], image_path="")


def ids(outfit):
    return [p.id for p in outfit]


def test_initial_slot_limits_match_brief():
    expected = {"top": 1, "outerwear": 1, "bottom": 1, "one_piece": 1, "shoes": 1,
                "headwear": 1, "bag": 1, "eyewear": 1, "accessories": 2}
    assert {s.id: s.max_items for s in R.slots.values()} == expected


def test_one_piece_replaces_top_and_bottom():
    o, n = R.add([P("t", "top"), P("b", "bottom"), P("s", "shoes")], P("d", "one_piece"), 6)
    assert ids(o) == ["s", "d"]
    assert n[0].code == "replaced_conflict" and sorted(n[0].removed) == ["b", "t"]


def test_top_replaces_one_piece():
    o, n = R.add([P("d", "one_piece")], P("t", "top"), 6)
    assert ids(o) == ["t"]
    assert n[0].code == "replaced_conflict" and n[0].removed == ["d"]


def test_single_slot_swaps():
    o, n = R.add([P("t1", "top")], P("t2", "top"), 6)
    assert ids(o) == ["t2"] and n[0].code == "replaced_same_slot"


def test_accessories_hold_two_then_refuse():
    o, _ = R.add([], P("a1", "accessories"), 6)
    o, _ = R.add(o, P("a2", "accessories"), 6)
    o2, n = R.add(o, P("a3", "accessories"), 6)
    assert ids(o2) == ["a1", "a2"] and n[0].code == "slot_full"


def test_outfit_limit():
    o = [P("t", "top"), P("b", "bottom"), P("s", "shoes"), P("h", "headwear"), P("e", "eyewear"), P("g", "bag")]
    o2, n = R.add(o, P("j", "outerwear"), 6)
    assert ids(o2) == ids(o) and n[0].code == "outfit_full"


def test_swap_allowed_when_outfit_full():
    o = [P("t", "top"), P("b", "bottom"), P("s", "shoes"), P("h", "headwear"), P("e", "eyewear"), P("g", "bag")]
    o2, n = R.add(o, P("s2", "shoes"), 6)
    assert "s2" in ids(o2) and "s" not in ids(o2)


def test_outerwear_layers_over_top_and_one_piece():
    layered = R.layered([P("j", "outerwear"), P("s", "shoes"), P("t", "top"), P("b", "bottom")])
    assert ids(layered) == ["b", "t", "s", "j"]
    layered = R.layered([P("j", "outerwear"), P("d", "one_piece")])
    assert ids(layered) == ["d", "j"]


def test_subtype_placement():
    assert R.worn(P("w", "accessories", "watch")) == "on the left wrist"
    assert R.worn(P("c", "headwear", "cap")) == "on the head"


def test_validate():
    assert R.validate([P("t", "top"), P("d", "one_piece")], 6)
    assert R.validate([P("t", "top"), P("b", "bottom")], 6) == []
