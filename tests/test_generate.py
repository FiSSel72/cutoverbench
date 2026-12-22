"""Truth-first generator: determinism and an answer key that is internally consistent."""

import pytest

from cutoverbench.generate import TIERS, generate
from cutoverbench.rules import normalize_name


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


@pytest.mark.parametrize(("tier", "seed"), [("easy", 11), ("medium", 21), ("hard", 31)])
def test_injected_counts_match_what_is_visible_in_the_extract(tier, seed):
    legacy, truth = generate(tier, seed)
    inj = truth["injected"]
    lifnrs = {r["LIFNR"] for r in legacy["LFA1"]}
    rows = [tuple(sorted(r.items())) for r in legacy["BSIK"]]
    assert inj["extract_duplicates"] == len(rows) - len(set(rows))
    assert inj["orphans"] == len({r["BELNR"] for r in legacy["BSIK"] if r["LIFNR"] not in lifnrs})
    initial = {(r["BUKRS"], r["GJAHR"], r["BELNR"]) for r in legacy["BSIK"] if r["BUDAT"] == "00000000"}
    assert inj["initial_dates"] == len(initial)
    tcurx = {r["CURRKEY"] for r in legacy["TCURX"]}
    assert inj["tcurx_shift"] == sum(r["WAERS"].strip().upper() in tcurx for r in legacy["BSIK"])
    assert inj["fuzzy_duplicates"] + inj["renamed_vendors"] == truth["report"]["vendors"]["merged"]
    keys = {(r["GJAHR"], r["BELNR"]) for r in legacy["BSIK"]}
    reused = {
        k for k in keys if len({r["BUKRS"] for r in legacy["BSIK"] if (r["GJAHR"], r["BELNR"]) == k}) > 1
    }
    assert inj["belnr_collisions"] == len(reused)
    # vendor-side defects, counted against the answer key's partner for each record
    partner = {lifnr: truth["vendors"][key] for lifnr, key in truth["lifnr_to_vendor"].items()}
    by_name: dict[str, set[str]] = {}
    for r in legacy["LFA1"]:
        by_name.setdefault(normalize_name(r["NAME1"]), set()).add(truth["lifnr_to_vendor"][r["LIFNR"]])
    assert inj["false_friends"] == sum(len(k) - 1 for k in by_name.values()) == TIERS[tier].false_friend_pairs
    assert inj["country_mess"] == sum(r["LAND1"] != partner[r["LIFNR"]]["country"] for r in legacy["LFA1"])
    assert inj["renamed_vendors"] == sum(
        normalize_name(r["NAME1"]) != normalize_name(partner[r["LIFNR"]]["name"]) for r in legacy["LFA1"]
    )
    prefix = {"GR": "EL"}
    assert inj["foreign_vat"] == sum(
        bool(p["tax_id"]) and p["tax_id"][:2] != prefix.get(p["country"], p["country"])
        for p in truth["vendors"].values()
    )
    assert inj["greek_vat"] == sum(
        r["STCD1"].replace(" ", "").upper().startswith("EL") for r in legacy["LFA1"]
    )
    assert inj["german_numbers"] == sum("," in r["WRBTR"] for r in legacy["BSIK"]) == len(legacy["BSIK"])
    assert set(inj) == {
        "fuzzy_duplicates",
        "false_friends",
        "country_mess",
        "greek_vat",
        "tcurx_shift",
        "german_numbers",
        "extract_duplicates",
        "belnr_collisions",
        "orphans",
        "initial_dates",
        "renamed_vendors",
        "foreign_vat",
    }


def test_easy_tier_injects_none_of_the_harder_defects():
    _, truth = generate("easy", 11)
    for k in (
        "false_friends",
        "country_mess",
        "greek_vat",
        "tcurx_shift",
        "belnr_collisions",
        "initial_dates",
        "renamed_vendors",
        "foreign_vat",
    ):
        assert truth["injected"][k] == 0


# Written from the README's tier sentence and defect table, not printed from the generator:
# every tier writes euro amounts in German format and has duplicates and orphans; medium adds
# false friends, renamed vendors, foreign VAT numbers, country mess, JPY and HUF (TCURX shifts) and
# BELNR collisions; hard adds KWD (also a
# TCURX shift), Greek VAT and SAP initial dates.
EASY = {"fuzzy_duplicates", "extract_duplicates", "orphans", "german_numbers"}
MEDIUM = EASY | {
    "false_friends",
    "renamed_vendors",
    "foreign_vat",
    "country_mess",
    "tcurx_shift",
    "belnr_collisions",
}
PROMISED = {"easy": EASY, "medium": MEDIUM, "hard": MEDIUM | {"greek_vat", "initial_dates"}}


@pytest.mark.parametrize(
    ("tier", "seed"),
    [("easy", 11), ("easy", 12), ("medium", 21), ("medium", 22), ("hard", 31), ("hard", 32)]
    + [(tier, seed) for tier in ("easy", "medium", "hard") for seed in range(7000, 7040)],
)
def test_every_seed_injects_exactly_the_defects_its_tier_promises(tier, seed):
    _, truth = generate(tier, seed)
    assert {k for k, n in truth["injected"].items() if n > 0} == PROMISED[tier]
