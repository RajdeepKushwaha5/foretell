"""Questions, right answers and the 12 mistakes. Exact fractions only, never decimals.

A mistake is a rule: given a question, it returns the answer a student with that
mistake would write. `solve(question, None)` returns the right answer.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import gcd, lcm


@dataclass(frozen=True, order=True)
class Question:
    topic: str
    numbers: tuple[int, ...]

    @property
    def text(self) -> str:
        return _TEXT[self.topic](*self.numbers)

    def to_json(self) -> list[object]:
        return [self.topic, *self.numbers]

    @staticmethod
    def from_json(raw: list[object]) -> Question:
        topic, numbers = raw[0], raw[1:]
        if not isinstance(topic, str) or topic not in _SOLVERS:
            raise ValueError("Unknown question topic")
        if len(numbers) != _SIZES[topic] or not all(type(n) is int and 0 < n <= 999 for n in numbers):
            raise ValueError("Question numbers have the wrong shape")
        question = Question(topic, tuple(numbers))  # type: ignore[arg-type]
        solve(question)  # a question that can't be answered is refused here
        return question


@dataclass(frozen=True)
class Answer:
    text: str  # as the student writes it
    key: str  # what is compared: the exact value, or the written form when simplifying


@dataclass(frozen=True)
class Mistake:
    id: str
    name: str
    teach_first: str
    note: str


LIBRARY: dict[str, Mistake] = {
    m.id: m
    for m in (
        Mistake(
            "bottom_only",
            "Changes the bottom number but not the top",
            "equivalent",
            "When you multiply the bottom, multiply the top by the same number.",
        ),
        Mistake(
            "straight_across",
            "Adds the tops and adds the bottoms",
            "add_like",
            "The bottom names the size of the piece. Adding pieces doesn't change their size.",
        ),
        Mistake(
            "bigger_bottom",
            "Adds the tops and keeps the bigger bottom",
            "add_unlike",
            "Make the bottoms match first, and change both fractions fairly.",
        ),
        Mistake(
            "big_bottom_big_value",
            "Thinks a bigger bottom means a bigger fraction",
            "fraction_meaning",
            "Cutting a pizza into more slices makes each slice smaller.",
        ),
        Mistake(
            "multiply_common",
            "Finds a common bottom before multiplying, then keeps it",
            "multiply",
            "To multiply, multiply the tops and multiply the bottoms. No common bottom is needed.",
        ),
        Mistake(
            "facts_7_8",
            "Counts one group too many when multiplying by 7 or 8",
            "times_facts",
            "Build 7 and 8 times facts from ones you know, such as 5 times plus 2 times.",
        ),
        Mistake(
            "flip_first",
            "Flips the first fraction when dividing",
            "divide",
            "Keep the first fraction. Flip only the one you are dividing by.",
        ),
        Mistake(
            "no_flip",
            "Multiplies without flipping when dividing",
            "divide",
            "Dividing asks how many fit. Flip the second fraction, then multiply.",
        ),
        Mistake(
            "small_from_large",
            "Always takes the smaller part from the larger",
            "subtract",
            "If the first part is too small, borrow one whole.",
        ),
        Mistake(
            "simplify_top",
            "Divides only the top when simplifying",
            "simplify",
            "Divide the top and the bottom by the same number.",
        ),
        Mistake(
            "drop_whole",
            "Ignores the whole number",
            "mixed",
            "A mixed number is a whole part and a fraction part. Keep both.",
        ),
        Mistake(
            "product_as_lcm",
            "Multiplies instead of finding the lowest multiple",
            "lcm",
            "List multiples of the bigger number and stop at the first one that fits both.",
        ),
    )
}

# One student's mistake is deliberately missing from the library. Agents are never told it exists.
OUTSIDE_LIBRARY = "adds_bottoms_when_multiplying"


def _times(x: int, y: int, mistake: str | None) -> int:
    if mistake == "facts_7_8":
        if y in (7, 8):
            return x * y + x
        if x in (7, 8):
            return x * y + y
    return x * y


def _frac(top: int, bottom: int) -> Answer:
    return Answer(f"{top}/{bottom}", str(Fraction(top, bottom)))


def _with_whole(whole: int, top: int, bottom: int) -> Answer:
    text = f"{whole} {top}/{bottom}" if top else str(whole)
    return Answer(text, str(whole + Fraction(top, bottom)))


def _number(value: int) -> Answer:
    return Answer(str(value), str(value))


def _times_facts(a: int, b: int, m: str | None) -> Answer:
    return _number(_times(a, b, m))


def _lcm(a: int, b: int, m: str | None) -> Answer:
    return _number(a * b if m == "product_as_lcm" else lcm(a, b))


def _equivalent(top: int, bottom: int, factor: int, m: str | None) -> Answer:
    return _number(top if m == "bottom_only" else _times(top, factor, m))


def _simplify(top: int, bottom: int, m: str | None) -> Answer:
    shared = gcd(top, bottom)
    text = f"{top // shared}/{bottom if m == 'simplify_top' else bottom // shared}"
    return Answer(text, text)


def _compare(a: int, b: int, c: int, d: int, m: str | None) -> Answer:
    if m == "big_bottom_big_value":
        first = b > d
    elif m == "bottom_only" and a != c:
        first = a > c
    else:
        first = Fraction(a, b) > Fraction(c, d)
    text = f"{a}/{b}" if first else f"{c}/{d}"
    return Answer(text, "first" if first else "second")


def _add_like(a: int, c: int, b: int, m: str | None) -> Answer:
    return _frac(a + c, 2 * b if m == "straight_across" else b)


def _add_unlike(a: int, b: int, c: int, d: int, m: str | None) -> Answer:
    if m == "straight_across":
        return _frac(a + c, b + d)
    if m == "bigger_bottom":
        return _frac(a + c, max(b, d))
    common = lcm(b, d)
    if m == "bottom_only":
        return _frac(a + c, common)
    return _frac(_times(a, common // b, m) + _times(c, common // d, m), common)


def _mixed(whole: int, a: int, c: int, b: int, m: str | None) -> Answer:
    if m == "drop_whole":
        return _frac(a + c, b)
    return _with_whole(whole, a + c, 2 * b if m == "straight_across" else b)


def _subtract(w1: int, a: int, w2: int, c: int, b: int, m: str | None) -> Answer:
    if m == "small_from_large":
        return _with_whole(w1 - w2, abs(a - c), b)
    total = (w1 - w2) * b + a - c
    return _with_whole(total // b, total % b, b) if total >= b else _frac(total, b)


def _multiply(a: int, b: int, c: int, d: int, m: str | None) -> Answer:
    if m == "multiply_common":
        common = lcm(b, d)
        return _frac(a * (common // b) * c * (common // d), common)
    if m == OUTSIDE_LIBRARY:
        return _frac(a * c, b + d)
    return _frac(_times(a, c, m), _times(b, d, m))


def _divide(a: int, b: int, c: int, d: int, m: str | None) -> Answer:
    if m == "flip_first":
        return _frac(b * c, a * d)
    if m == "no_flip":
        return _frac(a * c, b * d)
    return _frac(_times(a, d, m), _times(b, c, m))


_SOLVERS: dict[str, Callable[..., Answer]] = {
    "times_facts": _times_facts,
    "lcm": _lcm,
    "equivalent": _equivalent,
    "simplify": _simplify,
    "compare": _compare,
    "add_like": _add_like,
    "add_unlike": _add_unlike,
    "mixed": _mixed,
    "subtract": _subtract,
    "multiply": _multiply,
    "divide": _divide,
}
_SIZES = {
    "times_facts": 2,
    "lcm": 2,
    "equivalent": 3,
    "simplify": 2,
    "compare": 4,
    "add_like": 3,
    "add_unlike": 4,
    "mixed": 4,
    "subtract": 5,
    "multiply": 4,
    "divide": 4,
}
_TEXT: dict[str, Callable[..., str]] = {
    "times_facts": lambda a, b: f"{a} × {b}",
    "lcm": lambda a, b: f"Lowest common multiple of {a} and {b}",
    "equivalent": lambda a, b, k: f"{a}/{b} = ?/{b * k}",
    "simplify": lambda a, b: f"Simplify {a}/{b}",
    "compare": lambda a, b, c, d: f"Which is bigger, {a}/{b} or {c}/{d}?",
    "add_like": lambda a, c, b: f"{a}/{b} + {c}/{b}",
    "add_unlike": lambda a, b, c, d: f"{a}/{b} + {c}/{d}",
    "mixed": lambda w, a, c, b: f"{w} {a}/{b} + {c}/{b}",
    "subtract": lambda w1, a, w2, c, b: f"{w1} {a}/{b} − {w2} {c}/{b}",
    "multiply": lambda a, b, c, d: f"{a}/{b} × {c}/{d}",
    "divide": lambda a, b, c, d: f"{a}/{b} ÷ {c}/{d}",
}
ASKABLE = tuple(_SOLVERS)

SHOWS_IN: dict[str, tuple[str, ...]] = {
    "bottom_only": ("equivalent", "add_unlike", "compare"),
    "straight_across": ("add_like", "add_unlike", "mixed"),
    "bigger_bottom": ("add_unlike",),
    "big_bottom_big_value": ("compare",),
    "multiply_common": ("multiply",),
    "facts_7_8": ("times_facts", "equivalent", "add_unlike", "multiply", "divide"),
    "flip_first": ("divide",),
    "no_flip": ("divide",),
    "small_from_large": ("subtract",),
    "simplify_top": ("simplify",),
    "drop_whole": ("mixed",),
    "product_as_lcm": ("lcm",),
}


@lru_cache(maxsize=200_000)
def solve(question: Question, mistake: str | None = None) -> Answer:
    if mistake is not None and mistake not in LIBRARY and mistake != OUTSIDE_LIBRARY:
        raise ValueError(f"Unknown mistake {mistake}")
    return _SOLVERS[question.topic](*question.numbers, mistake)


def shows(question: Question, mistake: str) -> bool:
    """True when a student with this mistake would get this question wrong."""
    return solve(question, mistake).key != solve(question).key


def read_answer(question: Question, text: object) -> Answer:
    """Reads what someone wrote and turns it into the exact value used for comparing."""
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 20:
        raise ValueError("An answer must be short text")
    clean = " ".join(text.split())
    if question.topic == "compare":
        a, b, c, d = question.numbers
        if clean not in (f"{a}/{b}", f"{c}/{d}"):
            raise ValueError("The answer must be one of the two fractions")
        return Answer(clean, "first" if clean == f"{a}/{b}" else "second")
    parts = clean.split(" ")
    if len(parts) > 2 or not all(ch.isascii() and (ch.isdigit() or ch in "/ ") for ch in clean):
        raise ValueError("An answer must be a number or a fraction")
    try:
        value = sum((Fraction(p) for p in parts), Fraction(0))
    except (ValueError, ZeroDivisionError):
        raise ValueError("An answer must be a number or a fraction") from None
    return Answer(clean, clean if question.topic == "simplify" else str(value))
