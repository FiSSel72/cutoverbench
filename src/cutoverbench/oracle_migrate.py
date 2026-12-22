#!/usr/bin/env python3
"""Reference (oracle) migration for the ap-vendor-cutover task family.

Implements only the rules stated in instruction.md and the legacy data
dictionary (DD03). It never reads the ground truth, so a passing oracle
proves the task is solvable from the instruction alone.

Usage: python3 migrate.py --source legacy.db --target target.db [--report recon_report.json]
Python 3 standard library only.
"""

import argparse
import json
import re
import sqlite3
from decimal import Decimal
from pathlib import Path

# ISO 4217 minor units named in the instruction; every other currency has 2. TCURX is about how
# SAP stores an amount, not about ISO: it lists HUF with 0.
ISO_DECIMALS = {"JPY": 0, "KWD": 3}

TARGET_DDL = """
CREATE TABLE business_partner (
  bp_id   TEXT PRIMARY KEY,
  name    TEXT NOT NULL,
  city    TEXT NOT NULL,
  country TEXT NOT NULL,
  tax_id  TEXT
);
CREATE TABLE bp_legacy_map (
  legacy_vendor_id TEXT PRIMARY KEY,
  bp_id            TEXT NOT NULL REFERENCES business_partner(bp_id)
);
CREATE TABLE open_item (
  doc_id       TEXT PRIMARY KEY,
  bp_id        TEXT NOT NULL REFERENCES business_partner(bp_id),
  posting_date TEXT NOT NULL,
  currency     TEXT NOT NULL,
  amount_minor INTEGER NOT NULL,
  dc           TEXT NOT NULL CHECK (dc IN ('D', 'C'))
);
CREATE TABLE migration_exception (
  legacy_doc_id TEXT PRIMARY KEY,
  reason        TEXT NOT NULL
);
"""


def norm_name(s):
    s = s.upper().replace("&", " AND ")
    s = re.sub(r"[,\-]", " ", s.replace(".", ""))
    return " ".join(s.split())


def norm_city(s):
    return " ".join(s.split()).upper()


def norm_tax(s):
    return "".join(s.split()).upper()


def clean_text(s):
    return " ".join(s.split())


class UnionFind:
    def __init__(self, keys):
        self.parent = {k: k for k in keys}

    def find(self, k):
        while self.parent[k] != k:
            self.parent[k] = self.parent[self.parent[k]]
            k = self.parent[k]
        return k

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def migrate(source, target, report_path=None):
    src = sqlite3.connect(source)
    src.row_factory = sqlite3.Row
    lfa1 = sorted((dict(r) for r in src.execute("SELECT * FROM LFA1")), key=lambda r: r["LIFNR"])
    bsik = [dict(r) for r in src.execute("SELECT * FROM BSIK")]
    t005 = [dict(r) for r in src.execute("SELECT * FROM T005")]
    currdec = {r["CURRKEY"]: int(r["CURRDEC"]) for r in src.execute("SELECT * FROM TCURX")}
    src.close()

    # --- country lookup: T005 key, ISO-3 code or name, case-insensitive
    country_lookup = {}
    for r in t005:
        for k in (r["LAND1"], r["INTCA3"], r["LANDX"]):
            country_lookup[k.strip().upper()] = r["LAND1"]

    # --- duplicate detection (rule a: same VAT id; rule b: name + city when a VAT id is missing)
    uf = UnionFind([r["LIFNR"] for r in lfa1])
    by_tax, by_name_city = {}, {}
    for r in lfa1:
        tax = norm_tax(r["STCD1"])
        if tax:
            by_tax.setdefault(tax, []).append(r["LIFNR"])
        by_name_city.setdefault((norm_name(r["NAME1"]), norm_city(r["ORT01"])), []).append(r)
    for ids in by_tax.values():
        for other in ids[1:]:
            uf.union(ids[0], other)
    for recs in by_name_city.values():
        for i, a in enumerate(recs):
            for b in recs[i + 1 :]:
                if not norm_tax(a["STCD1"]) or not norm_tax(b["STCD1"]):
                    uf.union(a["LIFNR"], b["LIFNR"])

    groups = {}
    for r in lfa1:  # sorted by LIFNR, so each group is in LIFNR order
        groups.setdefault(uf.find(r["LIFNR"]), []).append(r)

    partners, legacy_map = [], {}
    for recs in groups.values():
        golden = recs[0]
        bp_id = "BP" + golden["LIFNR"]
        taxes = [norm_tax(r["STCD1"]) for r in recs if norm_tax(r["STCD1"])]
        tax_id = taxes[0] if taxes else None
        country = None
        for r in recs:
            country = country_lookup.get(r["LAND1"].strip().upper())
            if country:
                break
        if country is None and tax_id:
            prefix = tax_id[:2]
            country = "GR" if prefix == "EL" else prefix
        partners.append((bp_id, clean_text(golden["NAME1"]), clean_text(golden["ORT01"]), country, tax_id))
        for r in recs:
            legacy_map[r["LIFNR"]] = bp_id

    # --- open items
    items, exceptions, seen_rows = {}, {}, set()
    duplicates_dropped = 0
    for r in bsik:
        row_key = tuple(sorted(r.items()))
        if row_key in seen_rows:
            duplicates_dropped += 1
            continue
        seen_rows.add(row_key)
        doc_id = f"{r['BUKRS']}-{r['GJAHR']}-{r['BELNR']}"
        if r["LIFNR"] not in legacy_map:
            exceptions[doc_id] = "ORPHAN_VENDOR"
            continue
        if r["BUDAT"] == "00000000":
            exceptions[doc_id] = "INVALID_DATE"
            continue
        currency = r["WAERS"].strip().upper()
        dec = currdec.get(currency, 2)
        stored = Decimal(r["WRBTR"].replace(".", "").replace(",", "."))
        real = stored * (Decimal(10) ** (2 - dec))  # TCURX shift
        amount_minor = int((real * (Decimal(10) ** ISO_DECIMALS.get(currency, 2))).to_integral_value())
        items[doc_id] = (
            doc_id,
            legacy_map[r["LIFNR"]],
            f"{r['BUDAT'][:4]}-{r['BUDAT'][4:6]}-{r['BUDAT'][6:]}",
            currency,
            amount_minor,
            "D" if r["SHKZG"] == "S" else "C",
        )

    # --- write target (from scratch, so reruns are idempotent)
    target = Path(target)
    if target.exists():
        target.unlink()
    tgt = sqlite3.connect(target)
    tgt.executescript(TARGET_DDL)
    tgt.executemany("INSERT INTO business_partner VALUES (?,?,?,?,?)", partners)
    tgt.executemany("INSERT INTO bp_legacy_map VALUES (?,?)", sorted(legacy_map.items()))
    tgt.executemany("INSERT INTO open_item VALUES (?,?,?,?,?,?)", items.values())
    tgt.executemany("INSERT INTO migration_exception VALUES (?,?)", sorted(exceptions.items()))
    tgt.commit()

    totals = {}
    for cur, dc, total in tgt.execute(
        "SELECT currency, dc, SUM(amount_minor) FROM open_item GROUP BY currency, dc"
    ):
        totals.setdefault(cur, {"D": 0, "C": 0})[dc] = total
    tgt.close()

    if report_path:
        report = {
            "vendors": {
                "legacy_records": len(lfa1),
                "business_partners": len(partners),
                "merged": len(lfa1) - len(partners),
            },
            "open_items": {
                "legacy_rows": len(bsik),
                "loaded": len(items),
                "exceptions": len(exceptions),
                "duplicates_dropped": duplicates_dropped,
            },
            "control_totals": totals,
        }
        Path(report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--report")
    a = ap.parse_args()
    migrate(a.source, a.target, a.report)
