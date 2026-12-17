"""Truth-first generator: determinism and an answer key that is internally consistent."""

import pytest

from cutoverbench.generate import TIERS, generate


@pytest.mark.parametrize("tier", sorted(TIERS))
def test_same_seed_gives_identical_extract_and_truth(tier):
    assert generate(tier, 5) == generate(tier, 5)


def test_different_seeds_give_different_extracts():
    assert generate("easy", 5)[0] != generate("easy", 6)[0]


@pytest.mark.parametrize(("tier", "seed"), [("easy", 11), ("medium", 21), ("hard", 31)])
def test_open_item_footing_ties_out(tier, seed):
    legacy, truth = generate(tier, seed)
    oi = truth["report"]["open_items"]
    assert oi["legacy_rows"] == len(legacy["BSIK"])
    assert oi["loaded"] == len(truth["items"])
    assert oi["exceptions"] == len(truth["exceptions"])
    assert oi["legacy_rows"] == oi["loaded"] + oi["exceptions"] + oi["duplicates_dropped"]


@pytest.mark.parametrize(("tier", "seed"), [("easy", 11), ("hard", 31)])
def test_vendor_footing_and_mapping_cover_every_legacy_record(tier, seed):
    legacy, truth = generate(tier, seed)
    lifnrs = {r["LIFNR"] for r in legacy["LFA1"]}
    v = truth["report"]["vendors"]
    assert v["legacy_records"] == len(lifnrs)
    assert v["business_partners"] == len(truth["vendors"])
    assert v["merged"] == v["legacy_records"] - v["business_partners"]
    assert set(truth["lifnr_to_vendor"]) == lifnrs
    clustered = sorted(i for p in truth["vendors"].values() for i in p["legacy_ids"])
    assert clustered == sorted(lifnrs)


def test_control_totals_are_the_sum_of_items_per_currency_and_side():
    _, truth = generate("medium", 21)
    sums = {}
    for it in truth["items"].values():
        side = sums.setdefault(it["currency"], {"D": 0, "C": 0})
        side[it["dc"]] += it["amount_minor"]
    assert sums == truth["control_totals"] == truth["report"]["control_totals"]


def test_exceptions_are_never_loaded_as_items():
    _, truth = generate("hard", 31)
    assert truth["exceptions"]
    assert not set(truth["exceptions"]) & set(truth["items"])
    assert set(truth["exceptions"].values()) <= {"ORPHAN_VENDOR", "INVALID_DATE"}
