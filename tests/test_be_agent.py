"""A visitor plays the agent: same questions, same scoring and same trust formula as a real one."""

import json
from hashlib import sha256

import pytest

from foretell import be_agent
from foretell.be_agent import Players
from foretell.errors import Refused
from foretell.exam.mistakes import LIBRARY, solve


def play(players, name="", good=True):
    given = players.start(name)
    student = players._players[given["player"]]
    # Someone who misses the mistake thinks the student will answer correctly.
    guesses = [solve(q, student.rule if good else None).text for q in student.next]
    return given, players.check(given["player"], guesses)


@pytest.mark.parametrize("_", range(12))
def test_the_students_answers_are_fixed_before_the_visitor_predicts(_):
    given, seen = play(Players())
    assert sha256(seen["locked"].encode()).hexdigest() == given["hash"]
    assert json.loads(seen["locked"])["answers"] == [r["wrote"] for r in seen["rows"]]
    assert (seen["hits"], seen["agent_hits"], seen["verdict"]) == (5, 5, "PASSED")
    assert sum(not p["right"] for p in given["past"]) >= 2


def test_the_hidden_mistake_is_never_given_away():
    given = json.dumps(Players().start())
    assert not any(m in given or c.name in given for m, c in LIBRARY.items())


def test_trust_moves_like_a_real_agents():
    players = Players()
    given, seen = play(players)
    scores = [seen["standing"]]
    for good in (True, True, True, False):
        scores.append(play(players, given["player"], good)[1]["standing"])
    assert [s["trust"] for s in scores] == [16.7, 28.6, 37.5, 44.4, 33.3]
    assert [s["may_take"] for s in scores] == ["none", "none", "small", "class", "small"]


def test_an_unclear_result_changes_nothing():
    players = Players()
    name = players.start()["player"]
    student = players._players[name]
    guesses = [solve(q, student.rule).text for q in student.next]
    wrong = [i for i, q in enumerate(student.next) if solve(q).text != guesses[i]][:2]
    seen = players.check(name, [solve(q).text if i in wrong else guesses[i] for i, q in enumerate(student.next)])
    assert (seen["hits"], seen["verdict"], seen["standing"]["trust"]) == (3, "UNCLEAR", 0)


def test_one_check_for_each_student_and_no_bad_input(monkeypatch):
    now = [0.0]
    players = Players(clock=lambda: now[0])
    name = players.start()["player"]
    for answers in (["1/2"], ["hello"] * 5):
        with pytest.raises(Refused):
            players.check(name, answers)
    players.check(name, [solve(q).text for q in players._players[name].next])
    with pytest.raises(Refused, match="new student"):
        players.check(name, ["1/2"] * 5)
    now[0] = be_agent.KEEP_SECONDS + 1
    with pytest.raises(Refused, match="over"):
        players.start(name)
    monkeypatch.setattr(be_agent, "MAX_PLAYERS", 3)
    for _ in range(6):
        players.start()
    assert len(players._players) == 3
