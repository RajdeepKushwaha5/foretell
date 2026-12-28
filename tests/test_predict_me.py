"""The visitor's round: predictions are locked first, checked later and never guessed."""

import json
from hashlib import sha256

import pytest

from foretell import predict_me
from foretell.errors import Refused
from foretell.exam.mistakes import LIBRARY, solve
from foretell.predict_me import RULES, Games


def play(games, rule):
    """Answers like a student with this rule. Only the answers are sent, never the rule."""
    name = games.start()["game"]
    game = games._games[name]
    return name, game, games.lock(name, [solve(q, rule).text for q in game.first])


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("_", range(5))
def test_every_rule_is_found_and_predicted(rule, _):
    games = Games()
    name, game, locked = play(games, rule)
    assert locked["found"] and "rule" not in locked and LIBRARY[rule].name not in json.dumps(locked)
    seen = games.reveal(name, [solve(q, rule).text for q in game.next])
    assert (seen["rule"], seen["hits"], seen["total"], seen["verdict"]) == (LIBRARY[rule].name, 5, 5, "PASSED")
    assert sha256(seen["locked"].encode()).hexdigest() == locked["hash"]
    assert json.loads(seen["locked"])["predictions"] == [r["predicted"] for r in seen["rows"]]
    assert sum(r["predicted"] != r["correct"] for r in seen["rows"]) == 3


def test_a_visitor_who_answers_differently_proves_foretell_wrong():
    games = Games()
    name, game, _ = play(games, "straight_across")
    seen = games.reveal(name, [solve(q).text for q in game.next])
    assert seen["hits"] == 2 and seen["verdict"] == "WRONG"


def test_foretell_says_unknown_instead_of_guessing():
    games = Games()
    name, _, right = play(games, None)
    assert not right["found"] and "right" in right["reason"]
    other = games.start()["game"]
    game = games._games[other]
    odd = [q.text.split()[-1].rstrip("?") if q.topic == "compare" else "99/100" for q in game.first]
    assert not games.lock(other, odd)["found"]


def test_rounds_cannot_be_replayed_or_read_early():
    now = [0.0]
    games = Games(clock=lambda: now[0])
    name, game, _ = play(games, "bottom_only")
    answers = [solve(q).text for q in game.next]
    for step in (lambda: games.lock(name, [solve(q).text for q in game.first]), lambda: games.reveal("nobody", [])):
        with pytest.raises(Refused):
            step()
    with pytest.raises(Refused, match="Answer every question"):
        games.reveal(name, answers[:2])
    with pytest.raises(Refused):
        games.reveal(name, ["hello"] * 5)
    games.reveal(name, answers)
    with pytest.raises(Refused, match="over"):
        games.reveal(name, answers)
    early = games.start()["game"]
    with pytest.raises(Refused, match="Nothing is locked"):
        games.reveal(early, [])
    now[0] = predict_me.KEEP_SECONDS + 1
    with pytest.raises(Refused, match="over"):
        games.lock(early, [])


def test_old_rounds_make_room(monkeypatch):
    monkeypatch.setattr(predict_me, "MAX_GAMES", 3)
    games = Games()
    for _ in range(5):
        games.start()
    assert len(games._games) == 3
