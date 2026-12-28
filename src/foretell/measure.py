"""Measures how often true and false claims pass, under the real group rules."""

from __future__ import annotations

import os
import random
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from foretell.brain.rules import challenge, find_groups
from foretell.exam.mistakes import LIBRARY, OUTSIDE_LIBRARY, solve
from foretell.exam.questions import pick_test, separating_questions
from foretell.exam.scoring import PASSED, UNCLEAR, best_rivals, verdict, wrong_fit
from foretell.exam.students import Classroom, Student, make_class, write_answer


def try_claim(trial: str, hidden: list[str | None], claimed: str, rival: str | None = None) -> str:
    students = {f"S{i:02d}": Student(f"S{i:02d}", "", m) for i, m in enumerate(hidden)}
    offered = separating_questions(random.Random(trial), claimed, rival, 4) if rival else []
    items = pick_test(
        secret=trial,
        claim_hash="c",
        challenge_hash="h",
        round_number=1,
        group=list(students),
        mistake=claimed,
        suggested=offered,
    )
    hits = sum(
        write_answer(trial, students[i.student], i.question).key == solve(i.question, claimed).key for i in items
    )
    return verdict(hits, len(items))


def _share(outcomes: Counter[str], key: str = PASSED, of: str = "") -> float:
    return round(100 * outcomes[key] / (outcomes[of] if of else outcomes.total()), 2)


def claims(trials: int, size: int) -> dict[str, Any]:
    """True and false claims for one group size."""
    outcomes = {m: Counter(try_claim(f"t{size}{m}{i}", [m] * size, m) for i in range(trials)) for m in LIBRARY}
    true = {m: _share(seen) for m, seen in outcomes.items()}
    unclear = sum((seen for seen in outcomes.values()), Counter[str]())
    false: dict[str, float] = {}
    false_unclear: Counter[str] = Counter()
    with_rival: dict[str, float] = {}
    for real in (*LIBRARY, None):
        for claimed in LIBRARY:
            if real == claimed:
                continue
            label = f"{real or 'no mistake'} claimed as {claimed}"
            seen = Counter(try_claim(f"f{size}{label}{i}", [real] * size, claimed) for i in range(trials))
            false[label] = _share(seen)
            false_unclear += seen
            if real and false[label]:
                with_rival[label] = _share(
                    Counter(try_claim(f"r{size}{label}{i}", [real] * size, claimed, real) for i in range(trials))
                )
    worst = max(false, key=lambda k: false[k])
    return {
        "group_size": size,
        "trials_per_case": trials,
        "true_claims_passed_pct": {"lowest": min(true.values()), "highest": max(true.values())},
        "false_claims_passed_pct": {
            "average": round(sum(false.values()) / len(false), 3),
            "worst": false[worst],
            "worst_case": worst,
            "cases": len(false),
        },
        "unclear_after_one_round_pct": {
            "true_claims": _share(unclear, UNCLEAR),
            "false_claims": _share(false_unclear, UNCLEAR),
        },
        "false_claims_with_named_rival_pct": {"worst": max(with_rival.values(), default=0.0)},
    }


def padding(trials: int) -> dict[str, float]:
    """A true group of 8 where some students don't really have the mistake."""
    return {
        f"{extra} of 8 don't belong": _share(
            Counter(
                try_claim(f"p{extra}{i}", ["bottom_only"] * (8 - extra) + [None] * extra, "bottom_only")
                for i in range(trials)
            )
        )
        for extra in (0, 1, 2, 3, 4)
    }


def mixed_class(seed: int) -> Classroom:
    """24 students with three randomly chosen mistakes, one mistake we have no name for, and ten without any."""
    first, second, third = random.Random(f"mix-{seed}").sample(sorted(LIBRARY), 3)
    return make_class(seed, ((first, 8), (second, 3), (third, 2), (OUTSIDE_LIBRARY, 1), (None, 10)))


def classes(count: int) -> dict[str, Any]:
    """Whole made-up classes: does the rules-only Finder find the hidden causes?"""
    right = wrong = missed = unknown_named = rivals = groups_seen = 0
    for seed in range(count):
        room = mixed_class(seed)
        groups, _ = find_groups(room.answers)
        named = {s: g.mistake for g in groups for s in g.students}
        for student in room.students:
            truth, guess = student.hidden_mistake, named.get(student.code)
            if truth in LIBRARY:
                right += guess == truth
                missed += guess is None
                wrong += guess not in (None, truth)
            elif guess:
                unknown_named += 1
        for group in groups:
            own = [a for a in room.answers if a.student in group.students]
            groups_seen += 1
            rivals += bool(best_rivals(own, group.mistake)[0])
            challenge(own, group.mistake, str(seed))
    return {
        "classes": count,
        "students_with_a_known_mistake": right + missed + wrong,
        "found": right,
        "said_unknown": missed,
        "named_wrongly": wrong,
        "students_without_one_named_anyway": unknown_named,
        "groups": groups_seen,
        "groups_with_a_serious_rival": rivals,
    }


def rival_limit(count: int) -> dict[str, dict[str, float]]:
    """What the limit for a serious rival does. The limit is a share of the group's wrong answers."""
    shares: dict[float, Counter[str]] = {limit: Counter() for limit in (0.1, 0.2, 0.3, 0.4)}
    for seed in range(count):
        room = mixed_class(seed)
        for group in find_groups(room.answers)[0]:
            for size in {1, 3, len(group.students)}:
                own = [a for a in room.answers if a.student in group.students[:size]]
                fits = {m: wrong_fit(own, m) for m in LIBRARY}
                for limit, seen in shares.items():
                    _count_rivals(seen, fits, group.mistake, limit)
    return {
        f"{limit:.0%}": {
            "true_claims_that_get_a_rival_pct": _share(seen, "true_rival", "true"),
            "wrong_claims_where_the_real_cause_is_named_pct": _share(seen, "wrong_named", "wrong"),
            "wrong_claims_left_without_a_rival_pct": _share(seen, "wrong_none", "wrong"),
        }
        for limit, seen in shares.items()
    }


def _count_rivals(seen: Counter[str], fits: dict[str, float], real: str, limit: float) -> None:
    for claimed in LIBRARY:
        others = {m: f for m, f in fits.items() if m != claimed}
        best = max(others.values())
        named = [m for m, f in others.items() if f == best and f >= limit]
        kind = "true" if claimed == real else "wrong"
        if kind == "wrong" and not fits[claimed]:
            continue  # nobody would claim a mistake that explains nothing
        seen[kind] += 1
        seen[f"{kind}_rival"] += bool(named)
        seen[f"{kind}_named"] += real in named
        seen[f"{kind}_none"] += not named


def run(trials: int = 300) -> dict[str, Any]:
    """Every part is independent, so they run side by side."""
    parts: dict[str, tuple[Callable[..., Any], tuple[int, ...]]] = {
        "single_students": (claims, (trials, 1)),
        "groups_of_three": (claims, (max(trials // 2, 50), 3)),
        "groups_of_eight": (claims, (max(trials // 3, 50), 8)),
        "padding_pass_pct": (padding, (trials,)),
        "whole_classes": (classes, (100,)),
        "limit_for_a_serious_rival": (rival_limit, (60,)),
    }
    with ProcessPoolExecutor(max_workers=min(len(parts), os.cpu_count() or 1)) as pool:
        running = {name: pool.submit(work, *args) for name, (work, args) in parts.items()}
        return {name: job.result() for name, job in running.items()}
