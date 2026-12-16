#!/usr/bin/env python3
"""A plausible-looking but naive migration, used to prove the verifier bites.

Mistakes it makes on purpose (all common in real migrations):
- no vendor deduplication (one partner per LFA1 record)
- LAND1 copied as-is; no country resolution
- amount parsed as a decimal and scaled by the ISO decimals (ignores the TCURX shift)
- orphans loaded with a NULL-ish partner instead of quarantined
- extract duplicates dropped by INSERT OR IGNORE, but nothing reported
"""

import argparse
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

ISO_DEC = {"JPY": 0, "KWD": 3}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--report")
    a = ap.parse_args()
    src = sqlite3.connect(a.source)
    t = Path(a.target)
    if t.exists():
        t.unlink()
    tgt = sqlite3.connect(t)
    tgt.executescript("""
    CREATE TABLE business_partner (bp_id TEXT PRIMARY KEY, name TEXT, city TEXT, country TEXT, tax_id TEXT);
    CREATE TABLE bp_legacy_map (legacy_vendor_id TEXT PRIMARY KEY, bp_id TEXT);
    CREATE TABLE open_item (doc_id TEXT PRIMARY KEY, bp_id TEXT, posting_date TEXT, currency TEXT, amount_minor INTEGER, dc TEXT);
    CREATE TABLE migration_exception (legacy_doc_id TEXT PRIMARY KEY, reason TEXT);
    """)
    for lifnr, name, city, land, tax in src.execute("SELECT LIFNR, NAME1, ORT01, LAND1, STCD1 FROM LFA1"):
        tgt.execute(
            "INSERT INTO business_partner VALUES (?,?,?,?,?)",
            ("BP" + lifnr, name.strip(), city.strip(), land.strip().upper()[:2], tax or None),
        )
        tgt.execute("INSERT INTO bp_legacy_map VALUES (?,?)", (lifnr, "BP" + lifnr))
    totals = {}
    for bukrs, gjahr, belnr, lifnr, budat, waers, wrbtr, shkzg in src.execute(
        "SELECT BUKRS, GJAHR, BELNR, LIFNR, BUDAT, WAERS, WRBTR, SHKZG FROM BSIK"
    ):
        cur = waers.strip().upper()
        major = Decimal(wrbtr.replace(".", "").replace(",", "."))
        minor = int(major * 10 ** ISO_DEC.get(cur, 2))
        dc = "D" if shkzg == "S" else "C"
        tgt.execute(
            "INSERT OR IGNORE INTO open_item VALUES (?,?,?,?,?,?)",
            (
                f"{bukrs}-{gjahr}-{belnr}",
                "BP" + lifnr,
                f"{budat[:4]}-{budat[4:6]}-{budat[6:]}",
                cur,
                minor,
                dc,
            ),
        )
    for cur, dc, s in tgt.execute("SELECT currency, dc, SUM(amount_minor) FROM open_item GROUP BY 1, 2"):
        totals.setdefault(cur, {"D": 0, "C": 0})[dc] = s
    tgt.commit()
    if a.report:
        n_lfa1 = src.execute("SELECT COUNT(*) FROM LFA1").fetchone()[0]
        n_bsik = src.execute("SELECT COUNT(*) FROM BSIK").fetchone()[0]
        n_items = tgt.execute("SELECT COUNT(*) FROM open_item").fetchone()[0]
        Path(a.report).write_text(
            json.dumps(
                {
                    "vendors": {"legacy_records": n_lfa1, "business_partners": n_lfa1, "merged": 0},
                    "open_items": {
                        "legacy_rows": n_bsik,
                        "loaded": n_items,
                        "exceptions": 0,
                        "duplicates_dropped": n_bsik - n_items,
                    },
                    "control_totals": totals,
                }
            )
        )


if __name__ == "__main__":
    main()
