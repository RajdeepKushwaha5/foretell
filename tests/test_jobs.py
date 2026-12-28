"""The job from start to finish, the fair order, recovery, discovery and the shared memory."""

import pytest
from sqlalchemy import select

from foretell import jobs, memory, rounds, views
from foretell.agents.crew import TOPIC
from foretell.agents.worker import RulesBrain
from foretell.attacks import LazyCoach
from foretell.db import entries, history, tests
from foretell.db import jobs as job_table
from foretell.discovery import rank
from foretell.exam.mistakes import LIBRARY
from foretell.network import CHALLENGER, FINDER
from foretell.settings import policy_hash
from test_network import refused, score

ORDER = (
    "job_opened",
    "claim_locked",
    "challenge_locked",
    "questions_picked",
    "predictions_locked",
    "answers_revealed",
    "lesson_ready",
)


class WrongAboutEveryone(RulesBrain):
    def __init__(self, mistake="big_bottom_big_value"):
        self.mistake = mistake

    def find_causes(self, answers, work=None):
        return [
            {
                "group": sorted({a.student for a in answers}),
                "mistake": self.mistake,
                "teach_first": LIBRARY[self.mistake].teach_first,
                "evidence": [answers[0].id],
                "reason": "Trust me",
            }
        ]


@pytest.fixture
def job(crew):
    return jobs.open_job(crew.net, "7B", TOPIC)


def actions(crew, job_id):
    with crew.net.read() as db:
        rows = db.execute(select(history.c.action).where(history.c.job_id == job_id).order_by(history.c.number))
        return list(rows.scalars())


def claims(crew, job_id):
    return [e for e in reversed(memory.search(crew.net)) if e["job_id"] == job_id and e["kind"] == "claim"]


def test_three_agents_finish_a_real_job_without_a_person_choosing(crew, job):
    assert crew.run(job) == "WAITING_FOR_TEACHER"
    view = views.job(crew.net, job)
    assert len({view["finder"], view["challenger"], view["coach"]}) == 3
    assert [(c["status"], len(c["body"]["group"])) for c in view["claims"]] == [("PASSED", 8), ("PASSED", 3)]
    assert "8 of the 11" in view["plan"]["body"]["summary"]
    jobs.approve(crew.net, job)
    assert views.job(crew.net, job)["plan"]["status"] == "APPROVED"


def test_the_order_is_fair(crew, job):
    crew.run(job)
    assert tuple(a for a in dict.fromkeys(actions(crew, job)) if a in ORDER) == ORDER


def test_no_answer_and_no_prediction_is_visible_before_the_reveal(crew, job):
    crew.run(job, until="PREDICTING")
    crew.agents["Asha"].step()
    view = views.job(crew.net, job)
    assert view["state"] == "PREDICTING" and view["secret"] is None
    asked = [t for c in view["claims"] for t in c["tests"]]
    assert asked and all(t["real"] is None and t["expected"] is None for t in asked)
    with crew.net.read() as db:
        assert not db.execute(select(tests).where(tests.c.job_id == job, tests.c.answer_key.is_not(None))).all()


def test_group_and_predictions_cannot_change_later(crew, job):
    asha = crew.agents["Asha"]
    crew.run(job, until="CHALLENGING")
    other = RulesBrain().find_causes(crew.net.desk.past_answers("7B"))
    refused("GROUP_LOCKED", lambda: asha.send("submit_claims", {"claims": other}, job))
    crew.run(job)
    refused("TOO_LATE", lambda: asha.send("submit_predictions", {"round": 1, "answers": {}}, job))


@pytest.mark.parametrize(
    "change",
    [
        {"group": []},
        {"group": ["S01"]},  # not failing this topic
        {"group": "S07"},
        {"group": [["S07"]]},
        {"mistake": "made_up"},
        {"teach_first": "magic"},
        {"evidence": []},
        {"evidence": ["ans_S01_00"]},
        {"evidence": None},
    ],
)
def test_bad_claims_are_refused(crew, job, change):
    asha = crew.agents["Asha"]
    good = asha.brain.find_causes(asha._answers(job))[0]
    refused("BAD_FORM", lambda: asha.send("submit_claims", {"claims": [{**good, **change}]}, job))
    refused("BAD_FORM", lambda: asha.send("submit_claims", {"claims": [good, good]}, job))
    refused("BAD_FORM", lambda: asha.send("submit_claims", {}, job))
    assert claims(crew, job) == []


def test_a_wrong_claim_sends_its_students_to_another_finder(crew, job):
    crew.agents["Asha"].brain = WrongAboutEveryone()
    before = score(crew, crew.agents["Asha"])
    assert crew.run(job) == "WAITING_FOR_TEACHER"
    assert [c["status"] for c in claims(crew, job)] == ["WRONG", "PASSED", "PASSED"]
    assert views.job(crew.net, job)["finder"] == "Dev"
    assert score(crew, crew.agents["Asha"]) < before


def test_the_second_finder_hears_what_was_ruled_out_and_which_rival_did_well(crew, job):
    """Only the group of eight gets a wrong cause, so the other claim is kept."""

    class HalfRight(RulesBrain):
        def find_causes(self, answers, work=None):
            first, *rest = super().find_causes(answers, work)
            return [{**first, "mistake": "big_bottom_big_value"}, *rest]

    heard = {}

    class Listener(RulesBrain):
        def find_causes(self, answers, work=None):
            heard.update(work, students={a.student for a in answers})
            return super().find_causes(answers, work)

    crew.agents["Asha"].brain, crew.agents["Dev"].brain = HalfRight(), Listener()
    assert crew.run(job) == "WAITING_FOR_TEACHER"
    assert heard["ruled_out"] == ["big_bottom_big_value"] and len(heard["students"]) == 8
    assert heard["leads"][0]["mistake"] == "bottom_only"
    assert [c["status"] for c in claims(crew, job)] == ["WRONG", "PASSED", "PASSED"]


def test_questions_are_never_asked_twice_in_one_job(crew, job):
    crew.agents["Asha"].brain = WrongAboutEveryone("bigger_bottom")
    crew.run(job)
    with crew.net.read() as db:
        rows = db.execute(select(tests.c.claim_id, tests.c.question).where(tests.c.job_id == job)).all()
    first = min(r.claim_id for r in rows)
    old = {str(r.question) for r in rows if r.claim_id == first}
    assert old and not old & {str(r.question) for r in rows if r.claim_id != first}


def test_a_cause_that_was_ruled_out_cannot_be_claimed_again(crew, job):
    for name in ("Asha", "Dev"):
        crew.agents[name].brain = WrongAboutEveryone()
    refused("BAD_FORM", lambda: crew.run(job))


def test_saying_unknown_costs_nothing(crew, job):
    class Honest(RulesBrain):
        def find_causes(self, answers, work=None):
            return []

    crew.agents["Asha"].brain = Honest()
    before = score(crew, crew.agents["Asha"])
    assert crew.run(job) == "CLOSED"
    assert score(crew, crew.agents["Asha"]) == before


def test_an_unclear_result_gets_exactly_one_retest(crew, job, monkeypatch):
    monkeypatch.setattr(rounds, "verdict", lambda hits, total: "UNCLEAR")
    before = score(crew, crew.agents["Asha"])
    assert crew.run(job) == "CLOSED"
    assert actions(crew, job).count("retest") == 1
    assert {c["status"] for c in claims(crew, job)} == {"UNCLEAR"}
    assert score(crew, crew.agents["Asha"]) == before


def test_a_failing_coach_is_replaced(crew, job):
    crew.run(job, until="WRITING_LESSON")
    first = views.job(crew.net, job)["coach"]
    crew.agents[first].brain = LazyCoach()
    assert crew.run(job) == "WAITING_FOR_TEACHER"
    assert views.job(crew.net, job)["coach"] != first


def test_a_coach_cannot_use_a_claim_that_did_not_pass(crew, job):
    crew.agents["Asha"].brain = WrongAboutEveryone()
    crew.run(job, until="WRITING_LESSON")
    view = views.job(crew.net, job)
    wrong = next(c["id"] for c in view["claims"] if c["status"] == "WRONG")
    lesson = {"lessons": [{"claim_id": wrong, "note": "", "practice": []}]}
    refused("NOT_PASSED", lambda: crew.agents[view["coach"]].send("submit_lessons", lesson, job))


@pytest.mark.parametrize(
    "state", ["FINDING_CAUSE", "NEEDS_CHALLENGER", "CHALLENGING", "PREDICTING", "NEEDS_COACH", "WRITING_LESSON"]
)
@pytest.mark.parametrize("role", ["finder", "challenger", "coach"])
def test_the_job_survives_when_any_agent_is_removed_at_any_step(crew, job, state, role):
    if state != "FINDING_CAUSE":
        crew.run(job, until=state)
    name = views.job(crew.net, job)[role]
    if name:
        crew.net.set_agent_status(crew.agents[name].id, "removed", "Lost its key")
    assert crew.run(job) == "WAITING_FOR_TEACHER"


def test_silent_agents_are_replaced(crew, job):
    crew.agents.pop("Asha")  # still hired, but no longer answers
    clock = crew.net._clock
    crew.net._clock = lambda: clock() + 60
    assert jobs.check_timeouts(crew.net) == 1
    assert views.job(crew.net, job)["finder"] == "Dev"
    assert crew.run(job) == "WAITING_FOR_TEACHER"


def test_rejecting_a_plan_asks_for_a_new_one(crew, job):
    crew.run(job)
    refused("WRONG_STEP", lambda: jobs.approve(crew.net, 1))
    jobs.reject(crew.net, job, "Please use smaller numbers")
    assert crew.run(job) == "WAITING_FOR_TEACHER"
    assert len([e for e in memory.search(crew.net) if e["job_id"] == job and e["status"] == "REJECTED"]) == 3


def test_a_topic_nobody_fails_closes_politely(crew):
    job = jobs.open_job(crew.net, "7B", "lcm")
    assert crew.state(job) == "CLOSED"
    refused("NOT_FOUND", lambda: jobs.open_job(crew.net, "7B", "poetry"))
    refused("NOT_FOUND", lambda: jobs.open_job(crew.net, "class-x", TOPIC))


# ---- discovery


def test_every_refused_candidate_gets_a_reason(crew):
    asha = crew.agents["Asha"]
    crew.net.set_agent_status(crew.agents["Ravi"].id, "paused", "Holiday")
    now = crew.now()
    with crew.net.read() as db:
        found = rank(db, skill=CHALLENGER, kind="real", group_size=8, team=[asha.id], excluded=[], now=now)
    reasons = {c.name: c.reason for c in found}
    assert found[0].chosen and found[0].name == "Meera"
    assert reasons["Echo"] == "Same owner as Asha"
    assert reasons["Ravi"] == "Paused by a person"
    assert "needs 40" in reasons["NewBot"]


def test_group_size_and_expiry_limit_who_can_be_hired(crew):
    crew.add("Tiny", "Tiny Labs", FINDER, max_group=2)
    now = crew.now()
    with crew.net.read() as db:
        found = rank(db, skill=FINDER, kind="practice", group_size=8, team=[], excluded=[], now=now)
        assert "groups up to 2" in next(c.reason for c in found if c.name == "Tiny")
        old = rank(db, skill=FINDER, kind="real", group_size=8, team=[], excluded=[], now=now + 91 * 86400)
        assert {c.reason for c in old} == {"Its profile has expired"}


# ---- memory


def test_memory_answers_only_from_passed_claims_and_shows_sources(crew, job):
    crew.run(job)
    answer = memory.ask(crew.net, "Why is adding fractions with different bottoms hard?")
    assert answer["known"] and answer["sources"]
    chain = memory.trace(crew.net, views.job(crew.net, job)["plan"]["id"])["chain"]
    assert {e["kind"] for e in chain} == {"plan", "claim"}
    assert any(s.startswith("ans_") for e in chain for s in e["sources"])


def test_an_answer_about_one_class_never_uses_another_class(crew, job):
    crew.run(job)
    answer = memory.ask(crew.net, "Why can't 7B add fractions?")["answer"]
    assert "Class 7B" in answer and answer.count("Class ") == answer.count("Class 7B")
    assert not memory.ask(crew.net, "Why can't class 99 add fractions?")["known"]


def test_an_empty_memory_says_it_does_not_know(fresh):
    assert memory.ask(fresh.net, "Why?")["answer"] == "The memory doesn't know yet."
    refused("NOT_FOUND", lambda: memory.trace(fresh.net, 1))
    refused("NOT_FOUND", lambda: memory.search(fresh.net, "poetry"))


def test_agents_see_findings_but_not_students(crew, job):
    crew.run(job)
    seen = crew.agents["Dev"].send("search_memory", {"topic": TOPIC})["entries"]
    assert seen and "S07" not in str(seen) and {e["status"] for e in seen} == {"PASSED"}


def test_a_passed_claim_gets_old(crew, job):
    crew.run(job)
    crew.net.move_time(15)
    assert {c["status"] for c in claims(crew, job)} == {"OLD"}
    assert not memory.ask(crew.net, "Why is adding hard?")["known"]


def test_recalling_a_claim_flags_everything_built_on_it(crew, job):
    crew.run(job)
    jobs.approve(crew.net, job)
    claim = claims(crew, job)[0]["id"]
    flagged = memory.recall(crew.net, claim, "Found a mistake")
    with crew.net.read() as db:
        kinds = {e.kind for e in db.execute(select(entries).where(entries.c.id.in_(flagged)))}
    assert kinds == {"lesson", "plan"}
    refused("WRONG_STEP", lambda: memory.recall(crew.net, claim, "Again"))
    refused("NOT_FOUND", lambda: memory.recall(crew.net, 9999, ""))


def test_every_job_records_the_settings_it_used(crew, job):
    with crew.net.read() as db:
        assert db.execute(select(job_table.c.policy_hash).where(job_table.c.id == job)).scalar() == policy_hash()
