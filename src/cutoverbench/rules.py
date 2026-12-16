"""Normalization rules shared by the generator.

These mirror the business rules stated in the task instruction. The oracle
solution and the verifier are standalone files (they ship inside task
containers), so they re-implement what they need instead of importing this.
"""

import re


def normalize_name(s: str) -> str:
    s = s.upper().replace("&", " AND ")
    s = re.sub(r"[,\-]", " ", s.replace(".", ""))
    return " ".join(s.split())


def normalize_city(s: str) -> str:
    return " ".join(s.split()).upper()


def normalize_tax(s: str) -> str:
    return "".join(s.split()).upper()


def vat_prefix_for(country: str) -> str:
    return "EL" if country == "GR" else country
