"""The public showcase: real rows from a seed that is never graded.

The dashboard shows example rows (before and after) from this extract only.
Its answer-key values are public by design, so it must never share a seed
with a graded task or a hidden rerun.
"""

from __future__ import annotations

from dataclasses import dataclass

from .build import graded_seeds
from .catalog import footings
from .generate import CURRDEC, generate


class ShowcaseSeedError(ValueError):
    pass


@dataclass(frozen=True)
class ShowcaseSpec:
    tier: str
    seed: int


SHOWCASE = ShowcaseSpec("medium", 907)


def _doc_id(row: dict) -> str:
    return f"{row['BUKRS']}-{row['GJAHR']}-{row['BELNR']}"


def _vendor_row(row: dict, partner: dict) -> dict:
    clean = {
        "NAME1": partner["name"],
        "ORT01": partner["city"],
        "LAND1": partner["country"],
        "STCD1": partner["tax_id"] or "",
    }
    return {"legacy": row, "dirty": [f for f, v in clean.items() if row[f] != v]}


def _partner(p: dict) -> dict:
    return {k: p[k] for k in ("name", "city", "country", "tax_id", "legacy_ids")}


def _item(row: dict, item: dict) -> dict:
    dirty = ["WRBTR"] + (["WAERS"] if row["WAERS"] != item["currency"] else [])
    return {
        "legacy": row,
        "dirty": dirty,
        "currdec": CURRDEC.get(item["currency"], 2),
        "doc_id": item["doc_id"],
        "currency": item["currency"],
        "amount_minor": item["amount_minor"],
        "dc": item["dc"],
        "posting_date": item["posting_date"],
    }


def build_showcase(spec: ShowcaseSpec = SHOWCASE) -> dict:
    if spec.seed in graded_seeds():
        raise ShowcaseSeedError(f"seed {spec.seed} grades a published task; pick another showcase seed")
    legacy, truth = generate(spec.tier, spec.seed)
    lfa1 = {r["LIFNR"]: r for r in legacy["LFA1"]}
    partners = truth["vendors"]
    key_of = truth["lifnr_to_vendor"]
    bsik = {}
    for r in legacy["BSIK"]:
        bsik.setdefault(_doc_id(r), r)

    # lowest-LIFNR cluster with at least three legacy records
    dup_key = min(
        (k for k, p in partners.items() if len(p["legacy_ids"]) >= 3),
        key=lambda k: partners[k]["legacy_ids"][0],
    )
    dup = partners[dup_key]

    by_name: dict[str, list[str]] = {}
    for k in sorted(partners):
        by_name.setdefault(partners[k]["name"], []).append(k)
    friends = next(ks for _, ks in sorted(by_name.items()) if len(ks) > 1)

    bad = [r for lifnr, r in sorted(lfa1.items()) if r["LAND1"] != partners[key_of[lifnr]]["country"]][:4]

    items = [{"doc_id": d, **it} for d, it in sorted(truth["items"].items())]
    jpy = next(it for it in items if it["currency"] in CURRDEC)
    eur = next(it for it in items if it["currency"] == "EUR" and "." in bsik[it["doc_id"]]["WRBTR"])
    orphan_id, reason = min((d, r) for d, r in truth["exceptions"].items() if r == "ORPHAN_VENDOR")

    dup_rows = [_vendor_row(lfa1[i], dup) for i in dup["legacy_ids"]]
    ff = [
        {
            "partner": _partner(partners[k]),
            "records": [_vendor_row(lfa1[i], partners[k]) for i in partners[k]["legacy_ids"]],
        }
        for k in friends
    ]
    tcurx = _item(bsik[jpy["doc_id"]], jpy)
    german = _item(bsik[eur["doc_id"]], eur)
    examples = {
        "fuzzy_duplicates": " / ".join(repr(r["legacy"]["NAME1"]) for r in dup_rows),
        "false_friends": f"{ff[0]['partner']['name']} in {ff[0]['partner']['city']} and {ff[1]['partner']['city']}",
        "country_mess": ", ".join(repr(r["LAND1"]) for r in bad),
        "tcurx_shift": f"WRBTR {tcurx['legacy']['WRBTR']} {tcurx['currency']} is {tcurx['amount_minor']:,} {tcurx['currency']}",
        "german_numbers": f"WRBTR {german['legacy']['WRBTR']}",
        "orphans": f"LIFNR {bsik[orphan_id]['LIFNR']} is not in LFA1",
    }
    return {
        "tier": spec.tier,
        "seed": spec.seed,
        "graded": False,
        "footings": footings(truth["report"]),
        "duplicate": {"partner": _partner(dup), "records": dup_rows},
        "false_friends": ff,
        "bad_countries": [
            {"legacy": r, "dirty": ["LAND1"], "country": partners[key_of[r["LIFNR"]]]["country"]} for r in bad
        ],
        "tcurx_item": tcurx,
        "german_item": german,
        "orphan": {"legacy": bsik[orphan_id], "dirty": ["LIFNR"], "reason": reason},
        "examples": {k: v for k, v in examples.items() if truth["injected"].get(k)},
    }
