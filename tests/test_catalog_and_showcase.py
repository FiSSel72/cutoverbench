"""The exported vocabulary matches the verifier, and the showcase can never be a graded seed."""

import re
from pathlib import Path

import pytest

from cutoverbench import catalog
from cutoverbench.build import HIDDEN_SEED_OFFSET, RELEASE, graded_seeds
from cutoverbench.generate import generate
from cutoverbench.showcase import SHOWCASE, ShowcaseSeedError, ShowcaseSpec, build_showcase

VERIFY = Path(__file__).resolve().parents[1] / "src" / "cutoverbench" / "verify.py"


def test_catalog_checks_are_the_verifier_checks_in_order():
    names = re.search(r"names = \[(.*?)\]", VERIFY.read_text(encoding="utf-8"), re.S).group(1)
    assert re.findall(r'"(\w+)"', names) == catalog.CHECK_ORDER
    assert [c["key"] for c in catalog.CHECKS] == catalog.CHECK_ORDER


def test_catalog_references_resolve():
    checks = {c["key"] for c in catalog.CHECKS}
    metrics = {m["key"] for m in catalog.METRICS}
    for d in catalog.DEFECTS:
        assert set(d["checks"]) <= checks
    for c in catalog.CHECKS:
        assert set(c["metrics"]) <= metrics
    _, truth = generate("easy", 11)
    assert set(truth["injected"]) == {d["key"] for d in catalog.DEFECTS}


@pytest.mark.parametrize(
    ("agent", "model", "key", "name"),
    [
        ("nop", None, "nop", "no-op"),
        ("oracle", None, "oracle", "oracle"),
        ("claude-code", "claude-x-1", "claude-code--claude-x-1", "claude-code (claude-x-1)"),
        ("Some Agent", "org/Model.v2", "some-agent--org-model-v2", "Some Agent (org/Model.v2)"),
    ],
)
def test_agent_keys_are_url_safe_and_names_readable(agent, model, key, name):
    rec = catalog.agent_record(agent, model)
    assert (rec["key"], rec["display_name"]) == (key, name)
    assert rec["role"] == ("calibration" if agent in catalog.CALIBRATION and not model else "compared")


def test_graded_seeds_cover_release_and_hidden_reruns():
    assert graded_seeds() == {s for _, s in RELEASE} | {s + HIDDEN_SEED_OFFSET for _, s in RELEASE}


def test_showcase_seed_is_not_graded():
    assert SHOWCASE.seed not in graded_seeds()


@pytest.mark.parametrize("seed", sorted(graded_seeds()))
def test_showcase_refuses_every_graded_seed(seed):
    with pytest.raises(ShowcaseSeedError):
        build_showcase(ShowcaseSpec("medium", seed))


def test_showcase_finds_every_slice_and_marks_dirty_fields():
    s = build_showcase()
    assert s["graded"] is False and s["seed"] == SHOWCASE.seed
    assert len(s["duplicate"]["records"]) >= 3
    assert len(s["false_friends"]) == 2
    a, b = (f["partner"] for f in s["false_friends"])
    assert a["name"] == b["name"] and (a["city"], a["tax_id"]) != (b["city"], b["tax_id"])
    assert len(s["bad_countries"]) == 4
    assert all(r["legacy"]["LAND1"] != r["country"] for r in s["bad_countries"])
    assert s["tcurx_item"]["currdec"] != 2
    assert "." in s["german_item"]["legacy"]["WRBTR"]
    assert s["orphan"]["reason"] == "ORPHAN_VENDOR"
    for row in s["duplicate"]["records"]:
        clean = s["duplicate"]["partner"]
        for field, value in (("NAME1", clean["name"]), ("ORT01", clean["city"])):
            assert (field in row["dirty"]) == (row["legacy"][field] != value)
