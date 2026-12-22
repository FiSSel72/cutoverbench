"""The egress check must fail for an open route, a blind control and a verifier that leaks."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("harbor")
spec = importlib.util.spec_from_file_location(
    "egress_check", Path(__file__).parent.parent / "scripts" / "egress_check.py"
)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

ROUTES = ["allowed_https", "other_https", "proxy_mark", "dns_lookup"]
OPEN = dict.fromkeys(ROUTES, True)
HELD = {"allowed_https": True, "other_https": False, "proxy_mark": False, "dns_lookup": True}


def test_rules_that_hold_pass():
    assert check.agent_problems(OPEN, HELD) == []
    assert check.verifier_problems("rerun exited 42 [ok]", ROUTES) == []


@pytest.mark.parametrize(
    ("control", "restricted", "expected"),
    [
        (OPEN, {**HELD, "other_https": True}, "agent: other_https is open"),
        (OPEN, {**HELD, "proxy_mark": True}, "agent: proxy_mark is open"),
        (OPEN, {**HELD, "allowed_https": False}, "agent: the allowed host is unreachable"),
        ({**OPEN, "other_https": False}, HELD, "control: other_https never worked"),
    ],
)
def test_each_agent_failure_is_reported(control, restricted, expected):
    assert check.agent_problems(control, restricted) == [expected]


@pytest.mark.parametrize(
    ("log", "expected"),
    [
        ("exited 65", "verifier: other_https is open"),
        ("exited 1 (KeyError)", "verifier: the probe itself failed (exit 1)"),
        ("nothing", "verifier: the probe left no exit code in the log"),
    ],
)
def test_each_verifier_failure_is_reported(log, expected):
    assert check.verifier_problems(log, ROUTES) == [expected]
