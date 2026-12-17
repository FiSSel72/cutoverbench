"""Normalisation rules stated in the task instruction. Expected values are hand-written."""

import pytest

from cutoverbench.rules import normalize_city, normalize_name, normalize_tax, vat_prefix_for


@pytest.mark.parametrize(
    "raw",
    [
        "Delta Freight GmbH",
        "delta  freight  gmbh ",
        "Delta - Freight G.m.b.H.",
        "DELTA FREIGHT GMBH",
    ],
)
def test_spelling_variants_of_one_vendor_normalise_to_the_same_name(raw):
    assert normalize_name(raw) == "DELTA FREIGHT GMBH"


def test_ampersand_becomes_and_and_periods_are_deleted_not_spaced():
    assert normalize_name("Smith & Sons S.p.A.") == "SMITH AND SONS SPA"


def test_commas_and_hyphens_become_spaces():
    assert normalize_name("Nord-Ost,Logistik") == "NORD OST LOGISTIK"


def test_city_is_trimmed_collapsed_and_uppercased():
    assert normalize_city("  san   sebastián ") == "SAN SEBASTIÁN"


def test_tax_id_drops_all_whitespace_and_uppercases():
    assert normalize_tax("at 255 594 312") == "AT255594312"


def test_greece_uses_vat_prefix_el_everyone_else_their_iso_code():
    assert vat_prefix_for("GR") == "EL"
    assert vat_prefix_for("DE") == "DE"
