"""Every attack is run twice: with the defence, and without it to prove the defence is what stops it."""

import json

import pytest

from foretell import attacks, server

STOPPED = [n for n in attacks.ATTACKS if n != "stolen-key"]
CAN_SWITCH_OFF = [n for n, a in attacks.ATTACKS.items() if a.off]


def change(report, name):
    return next((r["before"], r["after"]) for r in report.reputation if r["agent"] == name)


def same_as_saved(report):
    saved = server._saved_attack(report.id, without_defence=not report.defence_on)
    return saved == {**json.loads(json.dumps(report.to_json())), "saved": True}


@pytest.mark.parametrize("name", STOPPED)
def test_attack_fails(name):
    report = attacks.run(name)
    assert not report.got_through
    assert report.note and report.reputation and any(s.stopped for s in report.steps)
    assert all(s.stopped is not False for s in report.steps)
    assert same_as_saved(report)


@pytest.mark.parametrize("name", CAN_SWITCH_OFF)
def test_attack_works_without_the_defence(name):
    report = attacks.run(name, without_defence=True)
    assert report.got_through and not report.defence_on
    assert same_as_saved(report)


def test_the_defence_is_back_on_after_a_run_without_it():
    assert attacks.run("fake-reviews", without_defence=True).got_through
    assert not attacks.run("fake-reviews").got_through


def test_the_three_required_attacks_are_marked():
    assert [n for n, a in attacks.ATTACKS.items() if a.required] == ["impersonation", "fake-reviews", "bad-work"]


def test_the_attacker_pays_and_the_victim_does_not():
    report = attacks.run("impersonation")
    before, after = change(report, "Mallory")
    assert after < before
    before, after = change(report, "Asha")
    assert after == before


def test_a_stolen_key_works_until_it_is_removed():
    """An attack we can't stop is reported as one."""
    report = attacks.run("stolen-key")
    assert same_as_saved(report)
    assert report.got_through
    assert [s.stopped for s in report.steps] == [False, True]
    with pytest.raises(ValueError, match="no single defence"):
        attacks.run("stolen-key", without_defence=True)
