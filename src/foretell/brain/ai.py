"""Agents that think with a real AI model.

The model names a cause, a rival or a lesson. The agent's own code turns the named mistake into exact
answers, and the agent signs them. The Exam Desk only compares: it never helps an agent predict.
Text written by other agents is never put into a prompt.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from foretell.agents.worker import RulesBrain
from foretell.exam.mistakes import LIBRARY, SHOWS_IN, shows, solve
from foretell.exam.questions import make_question
from foretell.exam.scoring import wrong_answers
from foretell.exam.students import PastAnswer

RECORDED = Path(__file__).parent.parent / "data" / "recorded"
DEFAULT_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"
LONGEST_WAIT = 30
MAX_TOKENS = {"low": 1500, "medium": 5000}  # the service counts this against its limit per minute
SHOWN_PER_GROUP = 8


class AiUnavailable(Exception):
    """The model couldn't be used. The message is safe to show."""


def load_env(path: Path = Path(".env")) -> None:
    """Reads a local .env file. Real environment variables win."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, found, value = line.partition("=")
            if found and not name.lstrip().startswith("#"):
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def _call_model(prompt: str, effort: str) -> dict[str, Any]:
    key = os.environ.get("FORETELL_AI_KEY")
    if not key:
        raise AiUnavailable("No AI key is set. Put FORETELL_AI_KEY in .env.")
    url = os.environ.get("FORETELL_AI_URL") or DEFAULT_URL
    body = {
        "model": model_name(),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_completion_tokens": MAX_TOKENS[effort],
    }
    if "gpt-oss" in model_name():
        body["reasoning_effort"] = effort
    try:
        for attempt in (1, 2):
            reply = httpx.post(
                f"{url.rstrip('/')}/chat/completions",
                json=body,
                timeout=60,
                headers={"Authorization": f"Bearer {key}", "User-Agent": "foretell/1.0"},
            )
            wait = reply.headers.get("retry-after", "")
            if attempt == 1 and reply.status_code == 429 and wait.isdigit() and int(wait) <= LONGEST_WAIT:
                time.sleep(int(wait))  # the service asked us to slow down
                continue
            break
        reply.raise_for_status()
        data = reply.json()
        if not data["choices"][0]["message"]["content"] and effort != "low":
            return _call_model(prompt, "low")  # it used up its budget on reasoning
        return {
            "model": model_name(),
            "tokens": data["usage"]["total_tokens"],
            "reply": _read_json(data["choices"][0]["message"]["content"]),
        }
    except httpx.HTTPStatusError as problem:
        detail = re.search(r'"code":\s*"([a-z_]+)"', problem.response.text)
        raise AiUnavailable(
            f"The AI service answered with status {problem.response.status_code}{f' ({detail[1]})' if detail else ''}."
        ) from None
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as problem:
        raise AiUnavailable(f"The AI service gave no usable answer ({type(problem).__name__}).") from None


def _read_json(text: str) -> Any:
    """The JSON object in a reply, even when the model wrote words around it."""
    return json.loads(text[text.index("{") : text.rindex("}") + 1])


def model_name() -> str:
    return os.environ.get("FORETELL_AI_MODEL") or DEFAULT_MODEL


class AiBrain:
    """`live` calls the model and saves each reply. Without it, saved replies are played back.

    If there is no usable reply, the fixed rules answer instead and the claim says so.
    """

    def __init__(
        self, *, live: bool, folder: Path | None = None, call: Callable[[str, str], dict[str, Any]] = _call_model
    ) -> None:
        self.live, self._call = live, call
        self._folder = folder or (Path("foretell-data") / "ai-replies" if live else RECORDED)
        self._rules = RulesBrain()
        self.label = "Live AI" if live else "Recorded AI"
        self.problems: list[str] = []
        self.calls = 0

    def _ask(self, prompt: str, effort: str = "low") -> dict[str, Any] | None:
        file = self._folder / f"{hashlib.sha256(prompt.encode()).hexdigest()[:24]}.json"
        try:
            if not self.live:
                if not file.exists():
                    raise AiUnavailable("No saved AI reply for this question.")
                saved = json.loads(file.read_text(encoding="utf-8"))
            else:
                saved = {**self._call(prompt, effort), "effort": effort, "prompt": prompt}
                self.calls += 1
                self._folder.mkdir(parents=True, exist_ok=True)
                file.write_text(json.dumps(saved, indent=1, ensure_ascii=False), encoding="utf-8")
            if not isinstance(saved["reply"], dict):
                raise AiUnavailable("The AI reply had the wrong shape.")
            return dict(saved["reply"])
        except AiUnavailable as problem:
            self.problems.append(str(problem))
            return None

    def find_causes(self, answers: list[PastAnswer], work: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        by_student: dict[str, list[PastAnswer]] = defaultdict(list)
        for a in answers:
            by_student[a.student].append(a)
        alike = _answered_alike(by_student)
        reply = self._ask(_finder_prompt(by_student, alike, work or {}), "medium")
        if reply is None:
            return self._rules.find_causes(answers, work)
        found: dict[str, tuple[list[str], str]] = {}
        groups = reply.get("groups")
        for item in groups if isinstance(groups, list) else []:
            if not isinstance(item, dict) or type(item.get("group")) is not int:
                continue
            if item.get("mistake") not in tuple(LIBRARY) or item["mistake"] in (work or {}).get("ruled_out", ()):
                continue
            if 1 <= item["group"] <= len(alike):
                codes, reason = found.get(item["mistake"], ([], str(item.get("reason", ""))))
                new = [c for c in alike[item["group"] - 1] if all(c not in taken for taken, _ in found.values())]
                found[item["mistake"]] = (codes + new, reason)
        claims = [self._claim(m, codes, by_student, reason) for m, (codes, reason) in found.items() if codes]
        return sorted(claims, key=lambda c: (-len(c["group"]), c["mistake"]))

    def _claim(
        self, mistake: str, codes: list[str], by_student: dict[str, list[PastAnswer]], reason: str
    ) -> dict[str, Any]:
        wrong = [a for s in codes for a in wrong_answers(by_student[s])]
        # Evidence is what the model's cause explains. If that is nothing, its own claim still goes to the test.
        evidence = [a.id for a in wrong if solve(a.question, mistake).key == a.answer.key] or [a.id for a in wrong]
        return {
            "group": sorted(codes),
            "mistake": mistake,
            "teach_first": LIBRARY[mistake].teach_first,
            "evidence": evidence,
            "reason": reason[:400],
            "made_with": self.label,
        }

    def challenge(self, answers: list[PastAnswer], claim: dict[str, Any]) -> dict[str, Any]:
        from foretell.brain.rules import questions_against

        reply = self._ask(_challenger_prompt(answers, claim["mistake"]), "medium")
        if reply is None:
            return self._rules.challenge(answers, claim)
        rival = reply.get("rival")
        if rival not in tuple(LIBRARY) or rival == claim["mistake"]:
            return {
                "rival": None,
                "reason": str(reply.get("reason", ""))[:400],
                "questions": [],
                "made_with": self.label,
            }
        questions = questions_against(claim["mistake"], rival, f"challenge-{claim['claim_id']}")
        return {
            "rival": rival,
            "reason": str(reply.get("reason", ""))[:400],
            "questions": [q.to_json() for q in questions],
            "made_with": self.label,
        }

    def write_lesson(self, claim: dict[str, Any], note: str) -> dict[str, Any]:
        lesson = self._rules.write_lesson(claim, note)
        reply = self._ask(_coach_prompt(claim["mistake"]))
        text = str((reply or {}).get("note", "")).strip()
        return {**lesson, "note": text[:800], "made_with": self.label} if text else lesson


def _library() -> str:
    """Each mistake with two worked examples. Names alone led the model to pick a similar-sounding one."""
    lines = []
    for m in LIBRARY.values():
        rng, examples = random.Random(m.id), []
        for topic in (SHOWS_IN[m.id] * 2)[:2]:
            question = make_question(rng, topic)
            while not shows(question, m.id):
                question = make_question(rng, topic)
            examples.append(f"{question.text} -> {solve(question, m.id).text}")
        lines.append(f"- {m.id}: {m.name}. Only in: {', '.join(SHOWS_IN[m.id])}. For example {'; '.join(examples)}")
    return "\n".join(lines)


def _answered_alike(by_student: dict[str, list[PastAnswer]]) -> list[list[str]]:
    """Puts students together when at least half of their wrong answers are the same."""
    written = {
        code: {(a.question, a.answer.key) for a in wrong_answers(own)} for code, own in sorted(by_student.items())
    }
    groups: list[list[str]] = []
    for code, mine in written.items():
        for group in groups:
            first = written[group[0]]
            if mine and len(mine & first) * 2 >= len(mine | first):
                group.append(code)
                break
        else:
            groups.append([code])
    return sorted(groups, key=lambda g: (-len(g), g[0]))


def _finder_prompt(by_student: dict[str, list[PastAnswer]], groups: list[list[str]], work: dict[str, Any]) -> str:
    lines = []
    for number, codes in enumerate(groups, 1):
        counted: dict[str, int] = defaultdict(int)
        for a in (a for code in codes for a in wrong_answers(by_student[code])):
            counted[f"{a.question.text} -> {a.answer.text}"] += 1
        common = sorted(counted.items(), key=lambda kv: (-kv[1], kv[0]))[:SHOWN_PER_GROUP]
        lines.append(f"Group {number} ({len(codes)} students): " + "; ".join(text for text, _ in common))
    return (
        "You find out why students get fraction questions wrong. The students are made up. Each group below wrote "
        "nearly the same wrong answers.\n"
        "For each group, name the mistake on the list that produces most of these answers exactly. Check it on two "
        'answers. One mistake can show up in several kinds of question. If none fits, use "unknown", which costs '
        "nothing. A wrong cause will fail a prediction test.\n\n"
        f"Mistakes:\n{_library()}\n\n"
        + "\n".join(lines)
        + _tested_already(work)
        + '\n\nReply with JSON only: {"groups":[{"group":1,"mistake":"id or unknown","reason":"one short plain '
        'sentence"}]}'
    )


def _tested_already(work: dict[str, Any]) -> str:
    """What earlier tests in this job showed. Only names worked out by code, never another agent's text."""
    text = ""
    if work.get("ruled_out"):
        text += f"\n\nAlready tested and wrong for these students: {', '.join(work['ruled_out'])}."
    for lead in work.get("leads") or []:
        text += f"\nIn that test, {lead['mistake']} predicted most answers correctly. Check it yourself."
    return text


def _challenger_prompt(answers: list[PastAnswer], mistake: str) -> str:
    counted: dict[str, int] = defaultdict(int)
    for a in wrong_answers(answers):
        counted[f"{a.question.text} -> {a.answer.text}"] += 1
    lines = "\n".join(f"{text} ({n} times)" for text, n in sorted(counted.items(), key=lambda kv: (-kv[1], kv[0])))
    return (
        "You challenge a claim about why a group of made-up students gets fraction questions wrong.\n"
        f"Claimed mistake: {mistake}: {LIBRARY[mistake].name}\n\nMistakes:\n{_library()}\n\n"
        f"The group's wrong answers:\n{lines}\n\n"
        "Which OTHER mistake on the list also produces the largest number of these exact wrong answers? Work the "
        "numbers through. Name it only if it produces at least a fifth of them. Otherwise answer null.\n"
        'Reply with JSON only: {"rival":"id or null","reason":"one short plain sentence"}'
    )


def _coach_prompt(mistake: str) -> str:
    return (
        "Write a note a teacher can read aloud to students aged 10 to 12 who make this fraction mistake: "
        f"{LIBRARY[mistake].name}. The idea to teach: {LIBRARY[mistake].note}\n"
        "Three short, friendly sentences with one small correct worked example. "
        "Check that every sentence is true. Plain words, and fractions written like 2/3, never LaTeX.\n"
        'Reply with JSON only: {"note":"..."}'
    )
