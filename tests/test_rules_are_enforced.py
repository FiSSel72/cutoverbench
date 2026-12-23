"""Every rule in instruction.md is enforced: break one in the oracle and the task must fail.

A rule that no data exercises, or no check looks at, is a rule an agent can ignore. Each case
edits the oracle's source; the edit must apply, the broken script must run, and the shipped
verifier must fail it on the tier's extract for every seed tried, with no help from the rerun.
"""

import importlib.util
from pathlib import Path

import pytest

from cutoverbench import oracle_migrate
from cutoverbench.generate import generate, write_legacy_db

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(oracle_migrate.__file__).read_text(encoding="utf-8")
SEEDS = range(7000, 7008)  # none is graded

_spec = importlib.util.spec_from_file_location("verify_rules", ROOT / "src" / "cutoverbench" / "verify.py")
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)

VAT_MATCH = "        for other in ids[1:]:\n            uf.union(ids[0], other)"
NAME_MATCH = 'if not norm_tax(a["STCD1"]) or not norm_tax(b["STCD1"]):'
ORPHAN = '        if r["LIFNR"] not in legacy_map:\n            exceptions[doc_id] = "ORPHAN_VENDOR"\n            continue\n'
NO_DATE = '        if r["BUDAT"] == "00000000":\n            exceptions[doc_id] = "INVALID_DATE"\n            continue\n'
TO_REAL = "real = stored * (Decimal(10) ** (2 - dec))"
TO_MINOR = "real * (Decimal(10) ** ISO_DECIMALS.get(currency, 2))"
FIND_COUNTRY = "        for r in recs:\n            country = country_lookup"
COUNTRY_KEYS = 'for k in (r["LAND1"], r["INTCA3"], r["LANDX"]):'
NORM_CITY = 'return " ".join(s.split()).upper()'
CLUSTERS = '        groups.setdefault(uf.find(r["LIFNR"]), []).append(r)\n'
# One pass over the records instead of the union-find: join the first vendor with a matching record.
ONE_PASS = """
        def same(a, b):
            x, y = norm_tax(a["STCD1"]), norm_tax(b["STCD1"])
            if x and y:
                return x == y
            return (norm_name(a["NAME1"]), norm_city(a["ORT01"])) == (norm_name(b["NAME1"]), norm_city(b["ORT01"]))

        key = next((k for k, g in groups.items() if any(same(q, r) for q in g)), r["LIFNR"])
        groups.setdefault(key, []).append(r)
"""
SKIP_REPEAT = "            duplicates_dropped += 1\n            continue"

ALL, MESSY, HARD = ("easy", "medium", "hard"), ("medium", "hard"), ("hard",)
# broken rule -> (tiers that must catch it, [(text in the oracle, replacement)])
BROKEN = {
    "duplicates are not merged by VAT number": (MESSY, [(VAT_MATCH, "        pass")]),
    "duplicates are matched on name and city whatever the VAT number": (MESSY, [(VAT_MATCH, "        pass"), (NAME_MATCH, "if True:")]),
    # an unmatched record can lack any country: leave it empty instead of failing on NOT NULL
    "duplicates are not matched on name and city": (MESSY, [(NAME_MATCH, "if False:"), ("country, tax_id))", 'country or "", tax_id))')]),
    "the city is ignored when matching": (MESSY, [(', norm_city(r["ORT01"])), []', ', ""), []')]),
    "matches are not transitive": (MESSY, [(CLUSTERS, ONE_PASS.replace("any(same(q, r) for q in g)", "same(g[0], r)"))]),
    "matches depend on the reading order": (MESSY, [(CLUSTERS, ONE_PASS)]),
    "a comma in the name is kept": (MESSY, [(r'r"[,\-]"', r'r"[\-]"')]),
    "a hyphen in the name is kept": (MESSY, [(r'r"[,\-]"', r'r"[,]"')]),
    "dots in the name are kept": (MESSY, [('s.replace(".", "")', "s")]),
    "spaces inside the city are kept when matching": (MESSY, [(NORM_CITY, "return s.strip().upper()")]),
    "the city is only trimmed": (MESSY, [('clean_text(golden["ORT01"])', 'golden["ORT01"].strip()')]),
    "the VAT number comes from the golden record only": (MESSY, [("taxes[0] if taxes else None", 'norm_tax(golden["STCD1"]) or None')]),
    "the country comes from the golden record only": (MESSY, [(FIND_COUNTRY, FIND_COUNTRY.replace("recs:", "recs[:1]:"))]),
    "the country comes from the last record": (MESSY, [(FIND_COUNTRY, FIND_COUNTRY.replace("recs:", "recs[::-1]:"))]),
    "ISO-3 country codes are not looked up": (MESSY, [(COUNTRY_KEYS, COUNTRY_KEYS.replace('r["INTCA3"], ', ""))]),
    "country names are not looked up": (MESSY, [(COUNTRY_KEYS, COUNTRY_KEYS.replace(', r["LANDX"]', ""))]),
    "country keys are case-sensitive": (MESSY, [('country_lookup.get(r["LAND1"].strip().upper())', 'country_lookup.get(r["LAND1"].strip())')]),
    "millions are cut off at the second thousands separator": (MESSY, [('r["WRBTR"].replace(".", "")', '"".join(r["WRBTR"].split(".")[-2:])')]),
    "'&' is not read as AND": (MESSY, [('.replace("&", " AND ")', "")]),
    "the golden record is the highest LIFNR": (MESSY, [("golden = recs[0]", "golden = recs[-1]")]),
    "the name is not cleaned": (ALL, [('clean_text(golden["NAME1"])', 'golden["NAME1"]')]),
    "the city is not cleaned": (ALL, [('clean_text(golden["ORT01"])', 'golden["ORT01"]')]),
    "the VAT prefix wins over LAND1": (MESSY, [("if country is None and tax_id:", "if tax_id:")]),
    "Greece keeps its VAT prefix": (HARD, [('"GR" if prefix == "EL" else prefix', "prefix")]),
    "a blank country is left blank": (MESSY, [('country = "GR" if prefix == "EL" else prefix', 'country = ""')]),
    "an empty date is checked before the vendor": (HARD, [(ORPHAN + NO_DATE, NO_DATE + ORPHAN)]),
    "an empty date is loaded": (HARD, [(NO_DATE, "")]),
    "TCURX is ignored": (MESSY, [(TO_REAL, "real = stored")]),
    "every amount is WRBTR x 100": (MESSY, [(TO_REAL, "real = stored"), (TO_MINOR, "stored * 100")]),
    "TCURX decimals are taken for ISO decimals": (MESSY, [("ISO_DECIMALS.get(currency, 2)", "dec")]),
    "debit and credit are swapped": (ALL, [('"D" if r["SHKZG"] == "S" else "C"', '"C" if r["SHKZG"] == "S" else "D"')]),
    "repeated rows are loaded twice": (ALL, [
        (" PRIMARY KEY", ""),
        (SKIP_REPEAT, SKIP_REPEAT.replace("continue", "repeats.append(r)\n            continue")),
        ("    duplicates_dropped = 0\n", "    duplicates_dropped = 0\n    repeats = []\n"),
        ('?,?,?,?,?,?)", items.values())', '?,?,?,?,?,?)", items.values())\n'
         "    keys = [f\"{r['BUKRS']}-{r['GJAHR']}-{r['BELNR']}\" for r in repeats]\n"
         '    tgt.executemany("INSERT INTO open_item VALUES (?,?,?,?,?,?)", [items[k] for k in keys if k in items])'),
    ]),
}  # fmt: skip


def failed_checks(source: str, tier: str, seed: int, tmp: Path) -> list[str] | None:
    """Checks the script fails on this extract; None if it crashed instead."""
    legacy, truth = generate(tier, seed)
    write_legacy_db(legacy, tmp / "legacy.db")
    scope = {"__name__": "broken_oracle"}
    exec(compile(source, "broken_oracle", "exec"), scope)
    try:
        scope["migrate"](tmp / "legacy.db", tmp / "target.db", tmp / "report.json")
    except Exception:  # any crash is a failed task
        return None
    g = verify.Grader()
    verify.grade_target(tmp / "target.db", truth, g)
    verify.grade_report(tmp / "report.json", truth, g)
    return [name for name, ok in g.checks.items() if not ok]


@pytest.mark.parametrize("tier", ALL)
def test_the_unbroken_oracle_passes_the_same_seeds(tier, tmp_path):
    assert {seed: failed_checks(SOURCE, tier, seed, tmp_path) for seed in SEEDS} == {
        seed: [] for seed in SEEDS
    }


@pytest.mark.parametrize(("rule", "tier"), [(r, t) for r, (tiers, _) in BROKEN.items() for t in tiers])
def test_breaking_one_rule_fails_every_seed(rule, tier, tmp_path):
    source = SOURCE
    for old, new in BROKEN[rule][1]:
        assert old in source, f"the oracle changed; update this case: {old!r}"
        source = source.replace(old, new)
    outcomes = [failed_checks(source, tier, seed, tmp_path) for seed in SEEDS]
    assert [] not in outcomes, "the broken script passed"
    assert any(outcomes), "it only ever crashed, so no check was tested"
