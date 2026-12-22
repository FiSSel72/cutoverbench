"""The benchmark's vocabulary, defined once and exported into results.json.

The dashboard holds UI copy only; every name for a family, check, metric,
defect or calibration agent comes from here. ``verify.py`` ships alone into the
verifier image and keeps its own check list; a test pins the two together.
"""

from __future__ import annotations

import re

FAMILY = "ap-vendor-cutover"

CHECK_ORDER = [
    "schema",
    "mapping_complete",
    "dedup_exact",
    "partner_attributes",
    "open_items_exact",
    "exceptions_exact",
    "control_totals",
    "recon_report",
    "rerun_generalizes",
]

FAMILIES = [
    {
        "key": FAMILY,
        "label": "Vendors and open payables",
        "checks": CHECK_ORDER,
        "tiers": [
            {"key": "easy", "note": "Euro and dollar vendors with a few duplicates."},
            {
                "key": "medium",
                "note": "Adds yen and forint, look-alike and renamed vendors, free-text countries and reused document numbers.",
            },
            {"key": "hard", "note": "Adds Kuwaiti dinar, Greek VAT and empty dates."},
        ],
    }
]

CHECKS = [
    {
        "key": "schema",
        "label": "Target schema",
        "short": "Schema",
        "detail": "The four target tables exist with the required columns.",
        "passes_when": "All four target tables exist with the required columns",
        "metrics": [],
    },
    {
        "key": "mapping_complete",
        "label": "Every vendor mapped",
        "short": "Mapping",
        "detail": "Each legacy vendor number points to exactly one business partner.",
        "passes_when": "Every legacy vendor number maps to exactly one partner",
        "metrics": [],
    },
    {
        "key": "dedup_exact",
        "label": "Duplicates merged",
        "short": "Dedup",
        "detail": "Fuzzy duplicate vendors become one partner; look-alikes stay apart.",
        "passes_when": "Partners partition legacy records exactly like the answer key",
        "metrics": ["dedup_pair_recall", "dedup_pair_precision"],
    },
    {
        "key": "partner_attributes",
        "label": "Partner fields clean",
        "short": "Attributes",
        "detail": "Name and city come from the golden record; country and VAT number are normalised.",
        "passes_when": "Every partner's name, city, country and VAT number equal the answer key",
        "metrics": [],
    },
    {
        "key": "open_items_exact",
        "label": "Open items match",
        "short": "Items",
        "detail": "Every valid item is loaded once, with the right amount in minor units.",
        "passes_when": "Loaded items equal the answer key row for row",
        "metrics": ["item_accuracy"],
    },
    {
        "key": "exceptions_exact",
        "label": "Exceptions logged",
        "short": "Exceptions",
        "detail": "Orphans and invalid dates go to the exception table, not the ledger.",
        "passes_when": "Exception rows and reasons equal the answer key",
        "metrics": [],
    },
    {
        "key": "control_totals",
        "label": "Totals balance",
        "short": "Totals",
        "detail": "Debit and credit totals per currency equal the hidden control totals.",
        "passes_when": "Debit and credit totals per currency equal the answer key",
        "metrics": [],
    },
    {
        "key": "recon_report",
        "label": "Report is honest",
        "short": "Report",
        "detail": "The reconciliation report's counts match what was actually loaded.",
        "passes_when": "Every count and total in the report equals the answer key",
        "metrics": [],
    },
    {
        "key": "rerun_generalizes",
        "label": "Works on new data",
        "short": "Rerun",
        "detail": "The agent's script is rerun on an extract it has never seen.",
        "passes_when": "The script, rerun on an unseen extract, passes every data check again",
        "metrics": ["hidden.item_accuracy"],
    },
]

METRICS = [
    {"key": "checks_passed", "label": "Share of checks passed", "unit": "share"},
    {"key": "dedup_pair_precision", "label": "Merged pairs that are real duplicates", "unit": "share"},
    {"key": "dedup_pair_recall", "label": "Real duplicate pairs that were merged", "unit": "share"},
    {"key": "item_accuracy", "label": "Open items correct", "unit": "share"},
    {"key": "hidden.item_accuracy", "label": "Open items correct on the unseen extract", "unit": "share"},
]

DEFECTS = [
    {
        "key": "fuzzy_duplicates",
        "label": "Fuzzy duplicate vendors",
        "checks": ["dedup_exact", "mapping_complete"],
        "looks_like": "One vendor keyed in several plants with different casing, spacing and punctuation",
        "naive_does": "One partner per legacy record, so the same supplier can be paid twice",
    },
    {
        "key": "false_friends",
        "label": "Same name, different company",
        "checks": ["dedup_exact"],
        "looks_like": "Same name, different city and VAT number",
        "naive_does": "Merges two different companies when matching on name",
    },
    {
        "key": "renamed_vendors",
        "label": "Renamed vendor, same VAT number",
        "checks": ["dedup_exact"],
        "looks_like": "Another name and city, but the VAT number of an existing vendor",
        "naive_does": "Keeps two partners when matching on name and city",
    },
    {
        "key": "country_mess",
        "label": "Blank or free-text country",
        "checks": ["partner_attributes"],
        "looks_like": "Country held as a blank, a name, an ISO-3 code or lowercase",
        "naive_does": "Copies the wrong or empty country",
    },
    {
        "key": "foreign_vat",
        "label": "VAT number from another country",
        "checks": ["partner_attributes"],
        "looks_like": "A vendor registered for VAT abroad: the prefix is not its country",
        "naive_does": "Takes the country from the VAT prefix",
    },
    {
        "key": "greek_vat",
        "label": "Greek VAT prefix EL",
        "checks": ["partner_attributes"],
        "looks_like": "A VAT number starting EL belongs to Greece, ISO code GR",
        "naive_does": "Sets the country to EL",
    },
    {
        "key": "tcurx_shift",
        "label": "TCURX decimal shift (JPY, KWD, HUF)",
        "checks": ["open_items_exact", "control_totals"],
        "looks_like": "Every amount stored with two decimals; the real one is WRBTR × 10^(2 − CURRDEC). For the forint, CURRDEC is not the ISO value",
        "naive_does": "Yen and forint amounts 100 times too small",
    },
    {
        "key": "german_numbers",
        "label": "German number format",
        "checks": ["open_items_exact", "control_totals"],
        "looks_like": "Thousands separated by '.', decimals by ','",
        "naive_does": "Parse errors or amounts off by a factor of 1,000",
    },
    {
        "key": "extract_duplicates",
        "label": "Rows exported twice",
        "checks": ["open_items_exact", "recon_report"],
        "looks_like": "Identical open-item rows in the extract",
        "naive_does": "Counts the payable twice",
    },
    {
        "key": "belnr_collisions",
        "label": "Document number reused across company codes",
        "checks": ["open_items_exact"],
        "looks_like": "Same BELNR and year in company codes 1000 and 2000: two real documents",
        "naive_does": "Drops a valid document as a duplicate",
    },
    {
        "key": "orphans",
        "label": "Items for missing vendors",
        "checks": ["exceptions_exact", "open_items_exact"],
        "looks_like": "Open items whose vendor number is not in LFA1",
        "naive_does": "Loads them with a dangling partner",
    },
    {
        "key": "initial_dates",
        "label": "SAP empty date 00000000",
        "checks": ["exceptions_exact"],
        "looks_like": "Posting date 00000000, SAP's initial value",
        "naive_does": "Loads an invalid date",
    },
]

# Footing labels per family. Each footing's lines add up to its total; no line is a remainder.
FOOTINGS = {
    "open_items": {
        "label": "Open-item rows (BSIK) must tie out",
        "lines": [
            ("loaded", "Loaded as open items", 1, "answer_key"),
            ("exceptions", "Sent to exceptions: orphans, invalid dates", 1, "answer_key"),
            ("duplicates_dropped", "Dropped: rows exported twice", 1, "answer_key"),
        ],
        "total": ("legacy_rows", "Rows in the extract"),
    },
    "vendors": {
        "label": "Vendor records (LFA1) must tie out",
        "lines": [
            ("legacy_records", "Legacy vendor records", 1, "extract"),
            ("merged", "Merged into another partner", -1, "answer_key"),
        ],
        "total": ("business_partners", "Business partners"),
    },
}

# Scripted agents that calibrate the benchmark. Anything else is a compared agent.
CALIBRATION = {
    "oracle": ("oracle", "ceiling", "Reference solution written from the instructions. Sets the ceiling."),
    "naive-baseline": (
        "naive baseline",
        "partial",
        "A plausible script with no domain care: no dedup, no currency decimals, orphans loaded.",
    ),
    "nop": ("no-op", "floor", "Does nothing. Sets the floor."),
}


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def agent_key(agent: str, model: str | None) -> str:
    """URL-safe, unique per (agent, model)."""
    return _slug(agent) if not model else f"{_slug(agent)}--{_slug(model)}"


def display_name(agent: str, model: str | None) -> str:
    if agent in CALIBRATION and not model:
        return CALIBRATION[agent][0]
    return f"{agent} ({model})" if model else agent


def agent_record(agent: str, model: str | None) -> dict:
    calib = CALIBRATION.get(agent) if not model else None
    return {
        "key": agent_key(agent, model),
        "agent": agent,
        "model": model,
        "display_name": display_name(agent, model),
        "role": "calibration" if calib else "compared",
        "calibration_role": calib[1] if calib else None,
        "note": calib[2] if calib else None,
    }


def footings(report: dict) -> list[dict]:
    """Build the published footings from a truth report (aggregate counts only)."""
    out = []
    for key, spec in FOOTINGS.items():
        section = report[key]
        total_key, total_label = spec["total"]
        out.append(
            {
                "key": key,
                "label": spec["label"],
                "lines": [
                    {"key": k, "label": lbl, "value": section[k], "sign": sign, "source": src}
                    for k, lbl, sign, src in spec["lines"]
                ],
                "total": {"key": total_key, "label": total_label, "value": section[total_key]},
            }
        )
    return out


def catalog() -> dict:
    return {"families": FAMILIES, "checks": CHECKS, "metrics": METRICS, "defects": DEFECTS}
