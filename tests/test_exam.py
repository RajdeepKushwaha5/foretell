"""The Exam Desk: answers, mistakes, the made-up class and fair question picking."""

import random
from fractions import Fraction

import pytest

from foretell.exam.desk import DEMO_SEED, ExamDesk
from foretell.exam.mistakes import ASKABLE, LIBRARY, SHOWS_IN, Question, shows, solve
from foretell.exam.questions import make_question, pick_test, separating_questions
from foretell.exam.scoring import check_practice, confirmed_students, verdict
from foretell.exam.students import failing, make_class
from foretell.settings import check_topics, topics, unlocks


@pytest.mark.parametrize(
    ("mistake", "question", "expected"),
    [
        ("bottom_only", Question("add_unlike", (1, 2, 1, 3)), "2/6"),
        ("straight_across", Question("add_unlike", (1, 2, 1, 3)), "2/5"),
        ("bigger_bottom", Question("add_unlike", (1, 2, 1, 3)), "2/3"),
        ("big_bottom_big_value", Question("compare", (1, 8, 1, 4)), "1/8"),
        ("multiply_common", Question("multiply", (1, 2, 1, 3)), "6/6"),
        ("facts_7_8", Question("times_facts", (6, 7)), "48"),
        ("flip_first", Question("divide", (1, 2, 3, 4)), "6/4"),
        ("no_flip", Question("divide", (1, 2, 3, 4)), "3/8"),
        ("small_from_large", Question("subtract", (3, 1, 1, 3, 4)), "2 2/4"),
        ("simplify_top", Question("simplify", (4, 6)), "2/6"),
        ("drop_whole", Question("mixed", (2, 1, 1, 3)), "2/3"),
        ("product_as_lcm", Question("lcm", (4, 6)), "24"),
    ],
)
def test_each_mistake_gives_the_documented_answer(mistake, question, expected):
    assert solve(question, mistake).text == expected
    assert shows(question, mistake)


def _true_value(q: Question) -> Fraction:
    n = q.numbers
    f = Fraction
    return {
        "add_like": lambda: f(n[0], n[2]) + f(n[1], n[2]),
        "add_unlike": lambda: f(n[0], n[1]) + f(n[2], n[3]),
        "mixed": lambda: n[0] + f(n[1], n[3]) + f(n[2], n[3]),
        "subtract": lambda: n[0] + f(n[1], n[4]) - n[2] - f(n[3], n[4]),
        "multiply": lambda: f(n[0], n[1]) * f(n[2], n[3]),
        "divide": lambda: f(n[0], n[1]) / f(n[2], n[3]),
        "times_facts": lambda: f(n[0] * n[1]),
        "equivalent": lambda: f(n[0] * n[2]),
    }[q.topic]()


def test_a_thousand_random_answer_keys_match_plain_fraction_maths():
    rng = random.Random(3)
    checked = 0
    while checked < 1000:
        question = make_question(rng)
        if question.topic in ("compare", "simplify", "lcm"):
            continue
        assert Fraction(solve(question).key) == _true_value(question), question.text
        checked += 1


def test_every_mistake_shows_only_in_its_listed_topics():
    rng = random.Random(4)
    for mistake in LIBRARY:
        seen = {t for t in ASKABLE for _ in range(150) if shows(make_question(rng, t), mistake)}
        assert seen == set(SHOWS_IN[mistake])


def test_same_seed_gives_same_class_and_new_seed_differs():
    assert make_class(7) == make_class(7)
    assert make_class(7) != make_class(8)


def test_default_class_tells_the_story_in_the_readme():
    room = make_class(DEMO_SEED)
    groups = {m: {s.code for s in room.students if s.hidden_mistake == m} for m in ("bottom_only", "straight_across")}
    assert set(failing(room, "add_unlike")) == groups["bottom_only"] | groups["straight_across"]
    first = {a.student: a.answer.text for a in room.answers if a.question == room.paper[0]}
    assert {first[s] for s in groups["bottom_only"]} == {"2/6"}
    assert {first[s] for s in groups["straight_across"]} == {"2/5"}


PICK = {"secret": "s", "claim_hash": "c", "challenge_hash": "h", "round_number": 1, "mistake": "bottom_only"}


def test_picking_is_repeatable_and_follows_every_input():
    group = [f"S{i:02d}" for i in range(8)]
    base = pick_test(**PICK, group=group)
    assert base == pick_test(**PICK, group=group)
    for change in ({"secret": "x"}, {"claim_hash": "x"}, {"challenge_hash": "x"}, {"round_number": 2}):
        assert base != pick_test(**(PICK | change), group=group)


@pytest.mark.parametrize(("size", "total"), [(1, 5), (2, 5), (3, 5), (5, 8), (8, 13)])
def test_every_student_gets_a_question_that_would_show_the_mistake(size, total):
    group = [f"S{i:02d}" for i in range(size)]
    items = pick_test(**PICK, group=group)
    assert len(items) == total
    assert {i.student for i in items if i.shows_mistake} == set(group)
    assert all(shows(i.question, "bottom_only") == i.shows_mistake for i in items)


def test_challenger_can_fill_only_half_of_the_showing_questions():
    group = [f"S{i:02d}" for i in range(8)]
    offered = separating_questions(random.Random(1), "bottom_only", "bigger_bottom", 8)
    items = pick_test(**PICK, group=group, suggested=offered)
    assert sum(i.question in offered for i in items) == 4


def test_verdict_limits():
    assert [verdict(h, 5) for h in (5, 4, 3, 2)] == ["PASSED", "PASSED", "UNCLEAR", "WRONG"]
    assert verdict(11, 13) == "PASSED"
    assert verdict(10, 13) == "UNCLEAR"
    with pytest.raises(ValueError):
        verdict(1, 1)


def test_a_student_who_missed_is_not_confirmed():
    rows = [{"student": "S01", "hit": True}, {"student": "S02", "hit": False}, {"student": "S02", "hit": True}]
    assert confirmed_students(rows) == ["S01"]


def test_practice_with_a_wrong_answer_key_is_refused():
    questions = separating_questions(random.Random(2), "bottom_only", "bigger_bottom", 4)
    good = [(q, solve(q).text) for q in questions]
    assert check_practice("bottom_only", good).ok
    assert not check_practice("bottom_only", [*good[:3], (questions[3], "999")]).ok


def test_strange_questions_are_refused():
    for raw in (["nope", 1, 2], ["add_like", 1], ["add_like", 1, 2, 0], ["add_like", "1", 2, 3]):
        with pytest.raises(ValueError):
            Question.from_json(raw)


def test_topic_map_has_no_loops_and_unlocks_follow_links():
    assert len(topics()) == 16
    assert {"add_unlike", "subtract", "equations"} <= unlocks("equivalent")
    with pytest.raises(ValueError, match="loop"):
        check_topics([{"id": "a", "name": "a", "needs": ["b"]}, {"id": "b", "name": "b", "needs": ["a"]}])


def test_secret_classes_cannot_be_rebuilt_from_the_public_code():
    first, same, other = (ExamDesk(key, secret_classes=True) for key in ("one", "one", "two"))
    for ref in ("class-2", "class-3", "practice-1"):
        assert first.past_answers(ref) == same.past_answers(ref)
        assert first.past_answers(ref) != other.past_answers(ref) != ExamDesk("one").past_answers(ref)
    assert first.past_answers("7B") == other.past_answers("7B")
    assert len(first.failing("class-2", "add_unlike")) >= 8
    with pytest.raises(KeyError):
        first.failing("class-x", "add_unlike")
