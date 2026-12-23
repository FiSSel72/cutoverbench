"""Truth-first data generation for CutoverBench.

We first generate the *correct* migrated state (the "truth"), then derive a
messy SAP-ECC-like legacy extract from it by injecting documented defects.
Because the legacy data is derived from a known truth, the expected target
rows and reconciliation totals are correct by construction.

Legacy tables mimic SAP naming:
  LFA1  vendor master        (LIFNR, NAME1, ORT01, LAND1, STCD1)
  BSIK  open vendor items    (BUKRS, GJAHR, BELNR, LIFNR, BUDAT, WAERS, WRBTR, SHKZG)
  T005  countries            (LAND1, LANDX, INTCA3)
  TCURX currency decimals    (CURRKEY, CURRDEC)
  DD03  data dictionary      (TABNAME, FIELDNAME, DESCRIPTION)
"""

from __future__ import annotations

import json
import random
import sqlite3
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .rules import normalize_name, vat_prefix_for

# ---------------------------------------------------------------- reference data

COUNTRIES = [  # (iso2, name, iso3)
    ("DE", "Germany", "DEU"),
    ("FR", "France", "FRA"),
    ("IT", "Italy", "ITA"),
    ("ES", "Spain", "ESP"),
    ("NL", "Netherlands", "NLD"),
    ("AT", "Austria", "AUT"),
    ("PL", "Poland", "POL"),
    ("GR", "Greece", "GRC"),
    ("US", "United States", "USA"),
    ("GB", "United Kingdom", "GBR"),
    ("JP", "Japan", "JPN"),
    ("KW", "Kuwait", "KWT"),
    ("CH", "Switzerland", "CHE"),
    ("HU", "Hungary", "HUN"),
]
CITIES = {
    "DE": ["Berlin", "Munich", "Hamburg", "Stuttgart"],
    "FR": ["Paris", "Lyon", "Lille"],
    "IT": ["Milan", "Turin", "Bologna"],
    "ES": ["Madrid", "Valencia", "Bilbao"],
    "NL": ["Rotterdam", "Utrecht", "Eindhoven"],
    "AT": ["Vienna", "Graz", "Linz"],
    "PL": ["Warsaw", "Krakow", "Gdansk"],
    "GR": ["Athens", "Thessaloniki", "Patras"],
    "US": ["Chicago", "Austin", "Denver"],
    "GB": ["London", "Leeds", "Bristol"],
    "JP": ["Osaka", "Nagoya", "Yokohama"],
    "KW": ["Kuwait City", "Hawalli"],
    "CH": ["Zurich", "Basel", "Geneva"],
    "HU": ["Budapest", "Debrecen", "Szeged"],
}
EU_VAT = {"DE", "FR", "IT", "ES", "NL", "AT", "PL", "GR", "HU"}
CURRENCY_BY_COUNTRY = {"US": "USD", "GB": "GBP", "JP": "JPY", "KW": "KWD", "CH": "CHF", "HU": "HUF"}
CURRDEC = {"JPY": 0, "KWD": 3, "HUF": 0}  # SAP TCURX entries; others default to 2
# ISO 4217 minor units; others have 2. SAP keeps the forint without decimals, ISO gives it 2, so
# "WRBTR x 100" is right for yen and dinar by luck and wrong for the forint.
ISO_DEC = {"JPY": 0, "KWD": 3}

WORDS_A = [
    "Nord",
    "Alpen",
    "Rhein",
    "Delta",
    "Atlas",
    "Orion",
    "Vega",
    "Helix",
    "Polar",
    "Summit",
    "Kestrel",
    "Falcon",
    "Granite",
    "Cobalt",
    "Meridian",
    "Apex",
    "Lumen",
    "Vertex",
    "Quarry",
    "Harbor",
    "Beacon",
    "Pioneer",
    "Zenith",
    "Aurora",
    "Crown",
    "Sterling",
    "Bluewater",
    "Ironwood",
    "Redstone",
    "Silverline",
    "Oakridge",
    "Northgate",
]
WORDS_B = [
    "Logistics",
    "Metals",
    "Components",
    "Packaging",
    "Chemicals",
    "Tooling",
    "Electronics",
    "Freight",
    "Plastics",
    "Supplies",
    "Machining",
    "Textiles",
    "Bearings",
    "Coatings",
    "Fasteners",
    "Valves",
    "Sensors",
    "Polymers",
]
LEGAL = {
    "DE": "GmbH",
    "AT": "GmbH",
    "CH": "AG",
    "FR": "SARL",
    "IT": "S.p.A.",
    "ES": "S.L.",
    "NL": "B.V.",
    "PL": "Sp. z o.o.",
    "GR": "S.A.",
    "US": "Inc.",
    "GB": "Ltd.",
    "JP": "K.K.",
    "KW": "W.L.L.",
    "HU": "Kft.",
}

# ---------------------------------------------------------------- tier config


@dataclass
class TierConfig:
    n_vendors: int
    n_items: int
    dup_rate: float  # share of vendors that get extra duplicate LFA1 records
    no_taxid_rate: float  # share of vendors with no VAT number at all
    dup_without_taxid: float  # share of duplicate records that drop STCD1
    bad_country_rate: float  # share of LFA1 records with blank / free-text LAND1
    false_friend_pairs: int  # distinct vendors sharing NAME1 but not city/tax id
    orphan_rate: float  # BSIK rows pointing at a non-existent LIFNR
    extract_dup_rate: float  # BSIK rows duplicated verbatim by the extract
    belnr_collisions: int  # BELNR reused across company codes (distinct docs)
    invalid_date_rate: float  # BUDAT = '00000000'
    countries: list[str] = field(default_factory=list)
    renamed: int = 0  # vendors with a second record under another name and city, same VAT number
    foreign_vat: int = 0  # vendors registered for VAT in another country than their own
    ampersand: int = 0  # vendors with "&" in the name and a duplicate without VAT number that says "and"
    # one vendor whose golden record lacks the VAT number, one spelled in every way the matching rule
    # allows, one that moved abroad under a new name, and one amount above a million (ADR-0014)
    edge_cases: bool = False


TIERS: dict[str, TierConfig] = {
    "easy": TierConfig(25, 120, 0.15, 0.0, 0.0, 0.0, 0, 0.03, 0.02, 0, 0.0, ["DE", "FR", "NL", "AT", "US"]),
    "medium": TierConfig(
        40,
        300,
        0.25,
        0.10,
        0.3,
        0.2,
        2,
        0.03,
        0.03,
        4,
        0.0,
        ["DE", "FR", "IT", "ES", "NL", "AT", "PL", "US", "GB", "JP", "HU"],
        renamed=2,
        foreign_vat=3,
        ampersand=2,
        edge_cases=True,
    ),
    "hard": TierConfig(
        60,
        600,
        0.30,
        0.15,
        0.4,
        0.3,
        4,
        0.03,
        0.03,
        8,
        0.01,
        [c for c, _, _ in COUNTRIES],
        renamed=3,
        foreign_vat=3,
        ampersand=3,
        edge_cases=True,
    ),
}

# ---------------------------------------------------------------- truth model


@dataclass
class Vendor:
    key: str  # truth cluster key (never shown to the agent)
    name: str
    city: str
    country: str
    tax_id: str | None


@dataclass
class Item:
    doc_id: str  # BUKRS-GJAHR-BELNR
    vendor_key: str
    posting_date: str  # ISO
    currency: str
    amount_minor: int
    dc: str  # D / C


def _vendor_name(rng: random.Random, country: str, used: set[str], ampersand: bool = False) -> str:
    for _ in range(1000):
        first = " & ".join(rng.sample(WORDS_A, 2)) if ampersand else rng.choice(WORDS_A)
        name = f"{first} {rng.choice(WORDS_B)} {LEGAL[country]}"
        if normalize_name(name) not in used:
            used.add(normalize_name(name))
            return name
    raise RuntimeError("name space exhausted")


def _tax_id(rng: random.Random, country: str, used: set[str]) -> str:
    while True:
        tid = vat_prefix_for(country) + "".join(rng.choice("0123456789") for _ in range(9))
        if tid not in used:
            used.add(tid)
            return tid


def _amount_minor(rng: random.Random, currency: str) -> int:
    major = round(rng.lognormvariate(7.0, 1.2), 2)  # ~1k typical, long tail
    if currency == "JPY":
        major *= 150
    if currency == "KWD":
        major /= 3.3
    if currency == "HUF":  # whole forints, as SAP keeps them, in ISO's hundredths
        return max(int(round(major * 390)), 1) * 100
    return max(int(round(major * 10 ** ISO_DEC.get(currency, 2))), 1)


# ---------------------------------------------------------------- legacy rendering


def _fuzz_name(rng: random.Random, name: str) -> str:
    """Variants that are equal under rules.normalize_name."""
    ops = [
        lambda s: s.upper(),
        lambda s: s.lower(),
        lambda s: "  ".join(s.split(" ")),
        lambda s: s.replace(".", ""),
        lambda s: s + " ",
        lambda s: s.replace(" ", " - ", 1),
        lambda s: s.replace("GmbH", "G.m.b.H."),
    ]
    out = name
    for op in rng.sample(ops, k=rng.randint(1, 3)):
        out = op(out)
    return out if out != name else name.upper()


def _fuzz_city(rng: random.Random, city: str) -> str:
    return rng.choice([city.upper(), city.lower(), f" {city}", f"{city}  "])


def _spaced(s: str) -> str:
    """Stray whitespace that the golden record's clean-up rule must remove."""
    return f" {'  '.join(s.split(' '))} "


def _render_country(rng: random.Random, iso2: str, bad: bool) -> str:
    if not bad:
        return iso2
    name, iso3 = next((n, i3) for c, n, i3 in COUNTRIES if c == iso2)
    return rng.choice(["", name, name.upper(), iso3, iso2.lower(), "  "])


def _render_tax(rng: random.Random, tid: str) -> str:
    variant = rng.choice(["plain", "spaced", "lower"])
    if variant == "spaced":
        return f"{tid[:2]} {tid[2:5]} {tid[5:8]} {tid[8:]}"
    if variant == "lower":
        return tid.lower()
    return tid


def _render_amount(minor: int, currency: str) -> str:
    """SAP stores CURR fields with 2 decimals regardless of currency (TCURX
    shift); WRBTR is extracted as German-formatted text."""
    # real = stored * 10^(2 - CURRDEC) and minor = real * 10^ISO, so stored * 100 = minor / 10^(ISO - CURRDEC)
    stored_hundredths = minor // 10 ** (ISO_DEC.get(currency, 2) - CURRDEC.get(currency, 2))
    whole, frac = divmod(stored_hundredths, 100)
    whole_s = f"{whole:,}".replace(",", ".")
    return f"{whole_s},{frac:02d}"


def _render_currency(rng: random.Random, cur: str) -> str:
    return rng.choice([cur, cur, cur, cur.lower(), f" {cur}", cur.capitalize()])


# ---------------------------------------------------------------- generator


def generate(tier: str, seed: int) -> tuple[dict, dict]:
    """Return (legacy_tables, truth) for a tier and seed."""
    cfg = TIERS[tier]
    rng = random.Random(seed)
    used_names: set[str] = set()
    used_tax: set[str] = set()

    # Every seed must exercise every rule of its tier, so chance alone never decides whether a
    # defect is there: the first vendors cover each country, the next ones the special cases.
    covered = len(cfg.countries)
    ampersand = range(covered, covered + cfg.ampersand)
    renamed = range(ampersand.stop, ampersand.stop + cfg.renamed)
    foreign_vat = range(renamed.stop, renamed.stop + cfg.foreign_vat)
    special = foreign_vat.stop + (2 if cfg.edge_cases else 0)
    late_vat, spelled, moved = (special - 2, special - 1, renamed.start) if cfg.edge_cases else (None,) * 3

    vendors: list[Vendor] = []
    for i in range(cfg.n_vendors):
        country = cfg.countries[i] if i < covered else rng.choice(cfg.countries)
        if i == spelled:
            country = "DE"
        city = "Frankfurt am Main" if i == spelled else rng.choice(CITIES[country])
        has_tax = i < special or rng.random() >= cfg.no_taxid_rate
        vat_country = country
        if i in foreign_vat:
            vat_country = rng.choice([c for c in cfg.countries if c in EU_VAT and c != country])
        vendors.append(
            Vendor(
                key=f"V{i:04d}",
                name=_vendor_name(rng, country, used_names, i in ampersand),
                city=city,
                country=country,
                tax_id=_tax_id(rng, vat_country, used_tax) if has_tax else None,
            )
        )
    # false friends: same NAME1, different city and tax id -> must NOT merge
    for j in range(cfg.false_friend_pairs):
        src = vendors[j]
        other_cities = [c for c in CITIES[src.country] if c != src.city]
        vendors.append(
            Vendor(
                key=f"V{len(vendors):04d}",
                name=src.name,
                city=rng.choice(other_cities),
                country=src.country,
                tax_id=_tax_id(rng, src.country, used_tax),
            )
        )

    # ---- LFA1 records (one golden + optional duplicates per vendor)
    lfa1: list[dict] = []
    lifnr_to_key: dict[str, str] = {}
    next_lifnr = 100000

    def add_record(
        v: Vendor,
        dup: bool,
        *,
        name: str | None = None,
        city: str | None = None,
        tax: bool | None = None,
        land: str | None = None,
    ) -> None:
        """One LFA1 row; name, city, land and tax (show the VAT number?) override the random rendering."""
        nonlocal next_lifnr
        next_lifnr += rng.randint(1, 37)
        lifnr = f"{next_lifnr:010d}"
        no_tax_here = v.tax_id is None or (dup and rng.random() < cfg.dup_without_taxid)
        if tax is not None:
            no_tax_here = not tax
        spaced = not dup and (v is vendors[0] or rng.random() < 0.1)
        bad_country = rng.random() < cfg.bad_country_rate
        lfa1.append(
            {
                "LIFNR": lifnr,
                "NAME1": name or (_fuzz_name(rng, v.name) if dup else _spaced(v.name) if spaced else v.name),
                "ORT01": city or (_fuzz_city(rng, v.city) if dup else _spaced(v.city) if spaced else v.city),
                "LAND1": land or _render_country(rng, v.country, bad_country),
                "STCD1": "" if no_tax_here else _render_tax(rng, v.tax_id),
            }
        )
        lifnr_to_key[lifnr] = v.key

    # the vendor's first record has its lowest LIFNR, so it is the golden record
    for i, v in enumerate(vendors):
        if i == spelled:
            add_record(v, dup=False, name=_spaced(v.name), city=_spaced(v.city), tax=True)
            # without a VAT number, each of these is matched by one clause of the normalisation only
            for name in (
                v.name.replace(" GmbH", ", GmbH"),
                v.name.replace(" ", "-", 1),
                v.name.replace("GmbH", "G.m.b.H."),
            ):
                add_record(v, dup=True, name=name, city=v.city, tax=False)
            add_record(v, dup=True, name=v.name, city=v.city.replace(" ", "  "), tax=False)
        else:
            add_record(v, dup=False, tax=False if i == late_vat else None)
        if i == late_vat or (cfg.edge_cases and i == foreign_vat.stop - 1):
            add_record(v, dup=True, tax=True)
        if i < cfg.false_friend_pairs:
            add_record(v, dup=True, tax=False)  # only the city tells it from its look-alike
        if i in ampersand:
            add_record(v, dup=True, name=v.name.replace("&", rng.choice(["and", "AND"])), tax=False)
        if i == moved:
            # New name, city and country. The record without a VAT number matches only the later one that
            # has it, so the three belong together by transitivity alone, whatever the reading order.
            abroad = rng.choice([c for c in cfg.countries if c != v.country])
            name, city = _vendor_name(rng, abroad, used_names), rng.choice(CITIES[abroad])
            add_record(v, dup=True, name=name, city=city, tax=False, land=abroad)
            add_record(v, dup=True, name=name, city=city, tax=True, land=abroad)
        elif i in renamed:
            new_city = rng.choice([c for c in CITIES[v.country] if c != v.city])
            add_record(v, dup=True, name=_vendor_name(rng, v.country, used_names), city=new_city, tax=True)
        if i in (spelled, moved):
            continue  # one more duplicate could match them all and hide the case
        if i == 0 or rng.random() < cfg.dup_rate:
            for _ in range(rng.randint(1, 2)):
                add_record(v, dup=True)
    # These vendors have no country on any record: only the VAT prefix gives it (EL for Greece).
    if cfg.bad_country_rate:
        for i in [cfg.countries.index(c) for c in ("FR", "GR") if c in cfg.countries]:
            for r in lfa1:
                if lifnr_to_key[r["LIFNR"]] == vendors[i].key:
                    r["LAND1"] = ""
    if cfg.edge_cases:
        records = {
            i: [r for r in lfa1 if lifnr_to_key[r["LIFNR"]] == vendors[i].key] for i in (moved, *foreign_vat)
        }
        records[moved][0]["LAND1"] = vendors[moved].country  # the first record decides, not a later one
        # A foreign VAT number cannot give the country away, so each form of LAND1 must be understood:
        # an ISO-3 code, a name, and a lowercase key that only a later record has.
        for i, form in zip(foreign_vat, ("iso3", "name", "later"), strict=True):
            iso2, name, iso3 = next(c for c in COUNTRIES if c[0] == vendors[i].country)
            for r in records[i]:
                r["LAND1"] = {"iso3": iso3, "name": name, "later": iso2.lower()}[form]
            if form == "later":
                records[i][0]["LAND1"] = ""
    # A vendor without any VAT number, or with a foreign one, needs at least one record whose
    # LAND1 is resolvable, otherwise its country would be undeterminable.
    for i, v in enumerate(vendors):
        recs = [r for r in lfa1 if lifnr_to_key[r["LIFNR"]] == v.key]
        if i in foreign_vat or v.tax_id is None or all(r["STCD1"] == "" for r in recs):
            if all(r["LAND1"].strip() == "" for r in recs):
                recs[0]["LAND1"] = v.country
    rng.shuffle(lfa1)

    # ---- items (truth) and BSIK rows
    items: list[Item] = []
    bsik: list[dict] = []
    orphans: list[str] = []
    invalid_dates: list[str] = []
    used_docs: set[str] = set()
    belnr_seq = 1900000000
    bukrs_list = ["1000", "2000"]
    key_to_lifnrs: dict[str, list[str]] = {}
    for lifnr, key in lifnr_to_key.items():
        key_to_lifnrs.setdefault(key, []).append(lifnr)

    def new_belnr() -> str:
        nonlocal belnr_seq
        belnr_seq += rng.randint(1, 9)
        return f"{belnr_seq:010d}"

    for k in range(cfg.n_items):
        v = vendors[k] if k < len(vendors) else rng.choice(vendors)  # every vendor has an item
        cur = CURRENCY_BY_COUNTRY.get(v.country, "EUR")
        bukrs, gjahr = rng.choice(bukrs_list), rng.choice(["2025", "2026"])
        belnr = new_belnr()
        doc_id = f"{bukrs}-{gjahr}-{belnr}"
        month, day = rng.randint(1, 12), rng.randint(1, 28)
        budat = f"{gjahr}{month:02d}{day:02d}"
        amount = _amount_minor(rng, cur)
        million = cfg.edge_cases and k == len(vendors) + 1
        if million:  # WRBTR above 1.000.000,00 has two thousands separators
            amount += 10**8 * 10 ** (ISO_DEC.get(cur, 2) - CURRDEC.get(cur, 2))
        dc = "C" if rng.random() < 0.85 else "D"  # invoices vs credit memos
        row = {
            "BUKRS": bukrs,
            "GJAHR": gjahr,
            "BELNR": belnr,
            "LIFNR": rng.choice(key_to_lifnrs[v.key]),
            "BUDAT": budat,
            "WAERS": _render_currency(rng, cur),
            "WRBTR": _render_amount(amount, cur),
            "SHKZG": "S" if dc == "D" else "H",
        }
        if (
            cfg.invalid_date_rate
            and not million
            and (k == len(vendors) or rng.random() < cfg.invalid_date_rate)
        ):
            row["BUDAT"] = "00000000"
            invalid_dates.append(doc_id)
        else:
            items.append(Item(doc_id, v.key, f"{gjahr}-{month:02d}-{day:02d}", cur, amount, dc))
        used_docs.add(doc_id)
        bsik.append(row)

    # BELNR collisions: same BELNR + GJAHR in the other company code is a
    # different, valid document.
    n_collisions = 0
    for src in rng.sample([r for r in bsik if r["BUDAT"] != "00000000"], cfg.belnr_collisions):
        v = rng.choice(vendors)
        cur = CURRENCY_BY_COUNTRY.get(v.country, "EUR")
        other = "2000" if src["BUKRS"] == "1000" else "1000"
        doc_id = f"{other}-{src['GJAHR']}-{src['BELNR']}"
        if doc_id in used_docs:
            continue
        amount = _amount_minor(rng, cur)
        budat = src["BUDAT"]
        bsik.append(
            {
                "BUKRS": other,
                "GJAHR": src["GJAHR"],
                "BELNR": src["BELNR"],
                "LIFNR": rng.choice(key_to_lifnrs[v.key]),
                "BUDAT": budat,
                "WAERS": _render_currency(rng, cur),
                "WRBTR": _render_amount(amount, cur),
                "SHKZG": "H",
            }
        )
        items.append(Item(doc_id, v.key, f"{budat[:4]}-{budat[4:6]}-{budat[6:]}", cur, amount, "C"))
        used_docs.add(doc_id)
        n_collisions += 1

    # Orphans: vendor number does not exist in LFA1.
    n_orphans = max(1, int(cfg.n_items * cfg.orphan_rate))
    for k in range(n_orphans):
        bukrs, gjahr = rng.choice(bukrs_list), "2026"
        belnr = new_belnr()
        bsik.append(
            {
                "BUKRS": bukrs,
                "GJAHR": gjahr,
                "BELNR": belnr,
                "LIFNR": f"{rng.randint(900000, 999999):010d}",
                # with an empty date too, it is still an orphan first
                "BUDAT": "00000000" if cfg.invalid_date_rate and k == 0 else f"{gjahr}0315",
                "WAERS": "EUR",
                "WRBTR": _render_amount(_amount_minor(rng, "EUR"), "EUR"),
                "SHKZG": "H",
            }
        )
        orphans.append(f"{bukrs}-{gjahr}-{belnr}")

    # Extract duplicates: identical rows extracted twice -> load once.
    n_dups = int(len(bsik) * cfg.extract_dup_rate)
    extract_dups = rng.sample(bsik, n_dups)
    bsik.extend(dict(r) for r in extract_dups)
    rng.shuffle(bsik)

    # ---- truth summary
    clusters: dict[str, list[str]] = {}
    for lifnr, key in lifnr_to_key.items():
        clusters.setdefault(key, []).append(lifnr)
    totals: dict[str, dict[str, int]] = {}
    for it in items:
        totals.setdefault(it.currency, {"D": 0, "C": 0})[it.dc] += it.amount_minor
    exceptions = {d: "ORPHAN_VENDOR" for d in orphans}
    vendor_by_key = {v.key: v for v in vendors}
    keys_by_name: dict[str, set[str]] = {}
    for r in lfa1:
        keys_by_name.setdefault(normalize_name(r["NAME1"]), set()).add(lifnr_to_key[r["LIFNR"]])
    n_renamed = sum(
        normalize_name(r["NAME1"]) != normalize_name(vendor_by_key[lifnr_to_key[r["LIFNR"]]].name)
        for r in lfa1
    )
    # What was actually injected, counted from the damaged extract (instances, not rates).
    injected = {
        "fuzzy_duplicates": len(lfa1) - len(vendors) - n_renamed,
        "renamed_vendors": n_renamed,
        "false_friends": sum(len(keys) - 1 for keys in keys_by_name.values()),
        "country_mess": sum(r["LAND1"] != vendor_by_key[lifnr_to_key[r["LIFNR"]]].country for r in lfa1),
        "foreign_vat": sum(
            v.tax_id is not None and v.tax_id[:2] != vat_prefix_for(v.country) for v in vendors
        ),
        "greek_vat": sum(r["STCD1"].replace(" ", "").upper().startswith("EL") for r in lfa1),
        "tcurx_shift": sum(r["WAERS"].strip().upper() in CURRDEC for r in bsik),
        "german_numbers": sum("," in r["WRBTR"] for r in bsik),
        "extract_duplicates": n_dups,
        "belnr_collisions": n_collisions,
        "orphans": len(orphans),
        "initial_dates": len(
            {(r["BUKRS"], r["GJAHR"], r["BELNR"]) for r in bsik if r["BUDAT"] == "00000000"}
        ),
    }
    exceptions.update({d: "INVALID_DATE" for d in invalid_dates})

    truth = {
        "tier": tier,
        "seed": seed,
        "vendors": {
            v.key: {
                "name": v.name,
                "city": v.city,
                "country": v.country,
                "tax_id": v.tax_id,
                "legacy_ids": sorted(clusters[v.key]),
            }
            for v in vendors
        },
        "lifnr_to_vendor": lifnr_to_key,
        "items": {it.doc_id: asdict(it) for it in items},
        "exceptions": exceptions,
        "control_totals": totals,
        "injected": injected,
        "report": {
            "vendors": {
                "legacy_records": len(lfa1),
                "business_partners": len(vendors),
                "merged": len(lfa1) - len(vendors),
            },
            "open_items": {
                "legacy_rows": len(bsik),
                "loaded": len(items),
                "exceptions": len(exceptions),
                "duplicates_dropped": n_dups,
            },
            "control_totals": totals,
        },
    }
    legacy = {
        "LFA1": lfa1,
        "BSIK": bsik,
        "T005": [{"LAND1": c, "LANDX": n, "INTCA3": i3} for c, n, i3 in COUNTRIES],
        "TCURX": [{"CURRKEY": k, "CURRDEC": v} for k, v in CURRDEC.items()],
        "DD03": DD03,
    }
    return legacy, truth


DD03 = [
    {"TABNAME": "LFA1", "FIELDNAME": "LIFNR", "DESCRIPTION": "Vendor account number (key)."},
    {
        "TABNAME": "LFA1",
        "FIELDNAME": "NAME1",
        "DESCRIPTION": "Vendor name. Free text; maintained by hand in several plants, so casing, spacing and punctuation vary.",
    },
    {"TABNAME": "LFA1", "FIELDNAME": "ORT01", "DESCRIPTION": "City. Free text."},
    {
        "TABNAME": "LFA1",
        "FIELDNAME": "LAND1",
        "DESCRIPTION": "Country key. Should be a T005 key, but older records hold country names, ISO-3 codes, lowercase keys or blanks.",
    },
    {
        "TABNAME": "LFA1",
        "FIELDNAME": "STCD1",
        "DESCRIPTION": "VAT registration number. Two-letter prefix is the VAT country prefix (EU: Greece uses EL, not GR). May contain spaces or lowercase. Blank if unknown.",
    },
    {
        "TABNAME": "BSIK",
        "FIELDNAME": "BUKRS",
        "DESCRIPTION": "Company code. A document is identified by BUKRS + GJAHR + BELNR; the same BELNR can exist in different company codes.",
    },
    {"TABNAME": "BSIK", "FIELDNAME": "GJAHR", "DESCRIPTION": "Fiscal year."},
    {
        "TABNAME": "BSIK",
        "FIELDNAME": "BELNR",
        "DESCRIPTION": "Accounting document number (unique only within BUKRS + GJAHR).",
    },
    {"TABNAME": "BSIK", "FIELDNAME": "LIFNR", "DESCRIPTION": "Vendor account number (foreign key to LFA1)."},
    {
        "TABNAME": "BSIK",
        "FIELDNAME": "BUDAT",
        "DESCRIPTION": "Posting date as YYYYMMDD. '00000000' is SAP's initial (empty) date.",
    },
    {
        "TABNAME": "BSIK",
        "FIELDNAME": "WAERS",
        "DESCRIPTION": "Currency key (ISO 4217). Extract may contain stray whitespace or lowercase.",
    },
    {
        "TABNAME": "BSIK",
        "FIELDNAME": "WRBTR",
        "DESCRIPTION": "Amount in document currency, exported as text in German number format (thousands '.', decimal ','). Always positive; sign is in SHKZG. SAP stores every amount with exactly two decimals in the database. For currencies listed in TCURX, the real amount is WRBTR * 10^(2 - CURRDEC).",
    },
    {
        "TABNAME": "BSIK",
        "FIELDNAME": "SHKZG",
        "DESCRIPTION": "Debit/credit indicator: 'S' = debit (Soll), 'H' = credit (Haben).",
    },
    {
        "TABNAME": "TCURX",
        "FIELDNAME": "CURRDEC",
        "DESCRIPTION": "Number of decimal places for currencies that do not use 2.",
    },
    {"TABNAME": "T005", "FIELDNAME": "LAND1", "DESCRIPTION": "Country key (ISO 3166-1 alpha-2)."},
]


def write_legacy_db(legacy: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    for table, rows in legacy.items():
        cols = list(rows[0].keys())
        con.execute(f"CREATE TABLE {table} ({', '.join(f'{c} TEXT' for c in cols)})")
        con.executemany(
            f"INSERT INTO {table} VALUES ({', '.join('?' for _ in cols)})",
            [[str(r[c]) for c in cols] for r in rows],
        )
    con.commit()
    con.close()


def write_truth(truth: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(truth, indent=1, sort_keys=True), encoding="utf-8")
