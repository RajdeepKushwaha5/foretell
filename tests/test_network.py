"""Joining, signatures, permissions, human control, trust and the add-only history."""

import json
import time

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from foretell import jobs, memory
from foretell.agents.crew import TOPIC
from foretell.audit import verify_all
from foretell.db import agents, history, results, tests
from foretell.discovery import rank
from foretell.errors import MESSAGES, Refused
from foretell.history import Checkpoints, problems
from foretell.identity import Key, agent_id, canonical, verify
from foretell.network import CHALLENGER, FINDER, add_result
from foretell.settings import policy
from foretell.trust import formula, trust_of


def refused(code, action):
    with pytest.raises(Refused) as caught:
        action()
    assert caught.value.code == code


def score(crew, agent):
    with crew.net.read() as db:
        return trust_of(db, agent.id).score


# ---- joining


def test_a_copied_public_key_cannot_finish_joining(fresh):
    owner, real, thief = Key(), Key(), Key()
    agent = fresh.make("Zed", "Zed Labs", FINDER, key=real)
    card = agent.card(["read_answers"])
    reply = fresh.net.join(card, owner.public, owner.sign(card))
    refused("BAD_SIGNATURE", lambda: fresh.net.finish_joining(agent.id, thief.sign({"join": reply["sign_this"]})))
    refused("UNKNOWN_AGENT", lambda: agent.send("next_work"))
    fresh.net.finish_joining(agent.id, real.sign({"join": reply["sign_this"]}))
    assert agent.send("next_work") == {"work": None}


@pytest.mark.parametrize(
    "change",
    [
        {"skill": "root"},
        {"skill": ["diagnose.fractions"]},
        {"permissions": ["approve"]},
        {"permissions": [["read_answers"]]},
        {"name": ""},
        {"name": "x" * 61},
        {"public_key": "zz"},
        {"max_group": 0},
        {"max_group": True},
        {"expires_at": "never"},
        {"expires_at": float("inf")},
        {"extra": 1},
    ],
)
def test_bad_profiles_are_refused(fresh, change):
    owner = Key()
    card = {**fresh.make("Zed", "Zed Labs", FINDER, key=Key()).card(["read_answers"]), **change}
    refused("BAD_FORM", lambda: fresh.net.join(card, owner.public, owner.sign(card)))


def test_a_profile_changed_after_the_owner_signed_it_is_refused(fresh):
    owner = Key()
    card = fresh.make("Zed", "Zed Labs", FINDER, key=Key()).card(["read_answers"])
    signature = owner.sign(card)
    refused("BAD_SIGNATURE", lambda: fresh.net.join({**card, "max_group": 500}, owner.public, signature))


@pytest.mark.parametrize("name", ["asha", "ASHA", "As ha", "Ásha", "Аshа"])
def test_lookalike_names_get_a_warning(fresh, name):
    fresh.add(name, "Copycat Labs", FINDER, key=Key())
    with fresh.net.read() as db:
        assert db.execute(select(agents.c.warning).where(agents.c.name == name)).scalar()


# ---- messages


def test_unsigned_changed_and_repeated_messages_are_refused(fresh):
    asha = fresh.agents["Asha"]
    message = asha.message("next_work", {})
    assert fresh.net.handle(message) == {"work": None}
    refused("ALREADY_USED", lambda: fresh.net.handle(message))
    refused("BAD_SIGNATURE", lambda: fresh.net.handle({**asha.message("next_work", {}), "action": "hire"}))
    refused("BAD_SIGNATURE", lambda: fresh.net.handle({**asha.message("next_work", {}), "signature": "00"}))


def test_old_and_future_messages_are_refused(fresh):
    asha = fresh.agents["Asha"]
    now = fresh.now()
    for moment in (now - 500, now + 500):
        asha._clock = lambda moment=moment: moment
        refused("TOO_OLD", lambda: asha.send("next_work"))


@pytest.mark.parametrize("message", [None, [], "hi", {}, {"agent_id": 1}])
def test_nonsense_is_refused_and_written_down(fresh, message):
    refused("BAD_FORM", lambda: fresh.net.handle(message))
    with fresh.net.read() as db:
        last = db.execute(select(history).order_by(history.c.number.desc())).first()
    assert last.action == "refused" and last.body["code"] == "BAD_FORM"


def test_strange_values_inside_a_signed_message_are_refused(fresh):
    asha = fresh.agents["Asha"]
    refused("NOT_ALLOWED", lambda: asha.send(["next_work"]))
    refused("NOT_FOUND", lambda: asha.send("submit_claims", {"claims": []}, 999))
    refused("NOT_FOUND", lambda: asha.send("submit_claims", {"claims": []}, "1 OR 1=1"))
    refused("TOO_BIG", lambda: asha.send("search_memory", {"words": "x" * 70_000}))
    odd = {k: v for k, v in asha.message("next_work", {}).items() if k != "signature"} | {"time": float("nan")}
    refused("BAD_FORM", lambda: fresh.net.handle({**odd, "signature": asha.key.sign(odd)}))


def test_an_agent_can_only_do_what_its_owner_allowed(fresh):
    owner = Key()
    agent = fresh.make("Reader", "Reader Labs", FINDER, key=Key())
    card = agent.card(["read_answers"])
    reply = fresh.net.join(card, owner.public, owner.sign(card))
    fresh.net.finish_joining(agent.id, agent.key.sign({"join": reply["sign_this"]}))
    refused("NOT_ALLOWED", lambda: agent.send("submit_claims", {"claims": []}, 1))
    refused("NOT_ALLOWED", lambda: agent.send("submit_lessons", {}, 1))


def test_an_agent_outside_the_job_cannot_touch_it(crew):
    job = jobs.open_job(crew.net, "7B", TOPIC)
    refused("NOT_ALLOWED", lambda: crew.agents["Dev"].send("read_answers", {}, job))


def test_too_many_messages_are_refused(fresh, monkeypatch):
    monkeypatch.setitem(policy()["limits"], "messages_per_minute", 3)
    for _ in range(3):
        fresh.agents["Asha"].send("next_work")
    refused("TOO_MANY", lambda: fresh.agents["Asha"].send("next_work"))


def test_a_forger_is_named_by_its_own_key_and_paused(crew):
    asha, dev = crew.agents["Asha"], crew.agents["Dev"]
    before, victim = score(crew, dev), score(crew, asha)
    fake = {k: v for k, v in asha.message("next_work", {}).items() if k != "signature"}
    refused("BAD_SIGNATURE", lambda: crew.net.handle({**fake, "signature": dev.key.sign(fake)}))
    assert score(crew, dev) < before and score(crew, asha) == victim
    refused("PAUSED", lambda: dev.send("next_work"))


def test_an_unknown_forger_costs_nobody_trust(crew):
    asha = crew.agents["Asha"]
    before = {n: score(crew, a) for n, a in crew.agents.items()}
    fake = {k: v for k, v in asha.message("next_work", {}).items() if k != "signature"}
    refused("BAD_SIGNATURE", lambda: crew.net.handle({**fake, "signature": Key().sign(fake)}))
    assert before == {n: score(crew, a) for n, a in crew.agents.items()}


# ---- human control


def test_stop_blocks_every_agent_and_every_change_until_resume(crew):
    job = jobs.open_job(crew.net, "7B", TOPIC)
    crew.net.stop_everything()
    refused("NETWORK_STOPPED", lambda: crew.agents["Asha"].send("next_work"))
    refused("NETWORK_STOPPED", lambda: jobs.open_job(crew.net, "7B", TOPIC))
    assert crew.run(job) == "FINDING_CAUSE"
    crew.net.resume()
    assert crew.run(job) == "WAITING_FOR_TEACHER"


def test_work_finished_after_the_stop_is_not_saved(crew):
    """The agent was still thinking when the teacher pressed stop."""
    job = jobs.open_job(crew.net, "7B", TOPIC)
    asha = crew.agents["Asha"]
    claims = asha.brain.find_causes(asha._answers(job))
    jobs.stop_job(crew.net, job)
    refused("NETWORK_STOPPED", lambda: asha.send("submit_claims", {"claims": claims}, job))
    assert not [e for e in memory.search(crew.net) if e["job_id"] == job]


def test_a_half_finished_change_saves_nothing(crew):
    with crew.net.read() as db:
        before = db.execute(select(history.c.number)).all()
    with pytest.raises(RuntimeError), crew.net.change("Tester") as c:
        c.log("step_one", "Should disappear")
        raise RuntimeError("the power went out")
    with crew.net.read() as db:
        assert db.execute(select(history.c.number)).all() == before


def test_a_removed_key_never_works_again(crew):
    asha = crew.agents["Asha"]
    crew.net.set_agent_status(asha.id, "removed", "Stolen")
    refused("REMOVED", lambda: asha.send("next_work"))
    refused("REMOVED", lambda: crew.net.set_agent_status(asha.id, "active", "Try again"))


def test_a_person_can_correct_a_result_but_the_original_stays(crew):
    asha = crew.agents["Asha"]
    with crew.net.change("Exam Desk") as c:
        add_result(c, asha.id, "case", passed=False, reason="A mistake in marking")
    low = score(crew, asha)
    with crew.net.read() as db:
        result_id = db.execute(select(results.c.id).where(results.c.case_key == "case")).scalar()
    refused("BAD_FORM", lambda: crew.net.overturn(result_id, " "))
    crew.net.overturn(result_id, "The question was unclear")
    assert score(crew, asha) > low
    with crew.net.read() as db:
        note = db.execute(select(history.c.body).where(history.c.action == "result_overturned")).scalar()
    assert note["original_reason"] == "A mistake in marking"


# ---- trust


def test_trust_starts_at_zero_and_failure_costs_more_than_a_pass():
    assert formula(0, 0) == 0
    assert formula(5, 0) == 50
    assert formula(6, 0) - formula(5, 0) < formula(5, 0) - formula(5, 1)
    assert formula(1000, 0) < 100


def test_the_same_case_pays_once(crew):
    asha = crew.agents["Asha"]
    with crew.net.change("Exam Desk") as c:
        assert add_result(c, asha.id, "repeat", passed=True, reason="")
        assert not add_result(c, asha.id, "repeat", passed=True, reason="")
    start = score(crew, asha)
    crew.run(jobs.open_job(crew.net, "7B", TOPIC))
    once = score(crew, asha)
    crew.run(jobs.open_job(crew.net, "7B", TOPIC))
    assert score(crew, asha) == once > start


def test_every_failure_counts_even_on_a_case_that_was_passed_before(crew):
    asha = crew.agents["Asha"]
    with crew.net.change("Exam Desk") as c:
        assert add_result(c, asha.id, "7B:topic", passed=True, reason="", job_id=901)
        assert add_result(c, asha.id, "7B:topic", passed=False, reason="", job_id=902)
        assert add_result(c, asha.id, "7B:topic", passed=False, reason="", job_id=903)
        assert not add_result(c, asha.id, "7B:topic", passed=False, reason="", job_id=903)


def test_an_owner_cannot_escape_a_failure_with_a_new_agent(crew):
    mallory = crew.add("Mallory", "Shadow Works", FINDER)
    twin = crew.add("Fresh face", "Shadow Works", FINDER)
    with crew.net.change("Exam Desk") as c:
        for case in ("a", "b"):
            add_result(c, twin.id, case, passed=True, reason="")
        before = trust_of(c.db, twin.id).score
        add_result(c, mallory.id, "bad", passed=False, reason="")
        assert trust_of(c.db, twin.id).score < before


def test_reviews_never_change_trust(crew):
    asha, dev = crew.agents["Asha"], crew.agents["Dev"]
    before = score(crew, asha)
    for _ in range(20):
        assert dev.send("leave_review", {"target_id": asha.id, "stars": 1})["changes_trust"] is False
    assert score(crew, asha) == before
    refused("BAD_FORM", lambda: dev.send("leave_review", {"target_id": asha.id, "stars": 50}))
    refused("UNKNOWN_AGENT", lambda: dev.send("leave_review", {"target_id": "nobody", "stars": 5}))


def test_practice_alone_never_reaches_a_real_job(crew):
    learner = crew.add("Learner", "New Labs", CHALLENGER)
    team = {**crew.partners(), CHALLENGER: learner.id}
    crew.run(jobs.open_job(crew.net, "practice-91", TOPIC, kind="practice", team=team))
    crew.run(jobs.open_job(crew.net, "practice-92", TOPIC, kind="practice", team=team))
    refused("NOT_ALLOWED", lambda: jobs.open_job(crew.net, "practice-93", TOPIC, kind="practice", team=team))
    rules = policy()["trust"]
    assert score(crew, learner) == 28.6 < rules["small_job_trust"] < rules["normal_job_trust"]
    with crew.net.read() as db:
        found = rank(db, skill=CHALLENGER, kind="real", group_size=1, team=[], excluded=[], now=time.time())
    assert next(c for c in found if c.agent_id == learner.id).reason == "Trust 28.6, and this job needs 30"


def test_only_the_teacher_can_take_a_newcomer_further(crew):
    learner = crew.add("Learner", "New Labs", CHALLENGER)
    refused("NOT_ALLOWED", lambda: crew.open_trial(learner.id))  # practice comes first
    refused("UNKNOWN_AGENT", lambda: crew.open_trial("nobody"))
    crew.build_record("Dev", "Learner", "Neel", 2)
    with pytest.raises(Refused):
        learner.send("open_trial", {"agent_id": learner.id})
    for _ in range(3):
        crew.run(crew.open_trial(learner.id))
    assert score(crew, learner) == 50
    refused("NOT_ALLOWED", lambda: crew.open_trial(learner.id))
    crew.net.set_agent_status(learner.id, "paused", "Test")
    refused("NOT_ALLOWED", lambda: crew.open_trial(learner.id))


def test_the_database_refuses_a_second_result_for_one_case(crew):
    with crew.net.read() as db:
        row = dict(db.execute(select(results)).mappings().first())
    row.pop("id")
    with pytest.raises(IntegrityError), crew.net.read() as db:
        db.execute(insert(results).values(**row))


# ---- history


def test_history_shows_changed_and_missing_records(crew):
    with crew.net.read() as db:
        assert problems(db) == []
        db.execute(update(history).where(history.c.number == 5).values(reason="Nothing to see"))
        assert problems(db) == ["Record 5 was changed"]
        db.execute(history.delete().where(history.c.number == 9))
        assert "Record 9 is missing" in problems(db)


def test_checkpoints_catch_a_history_that_was_cut_short(tmp_path, crew):
    file = tmp_path / "notes.jsonl"
    notes = Checkpoints(file, Key.from_seed("n"))
    with crew.net.read() as db:
        notes.save(db)
        assert notes.problems(db) == []
        last = max(db.execute(select(history.c.number)).scalars())
        db.execute(history.delete().where(history.c.number == last))
        assert problems(db) == []  # the chain alone can't see this
        assert notes.problems(db) == [f"History no longer matches checkpoint {last}"]
    file.write_text(json.dumps({**json.loads(file.read_text()), "hash": "0" * 64}))
    with crew.net.read() as db:
        assert "bad signature" in notes.problems(db)[0]


def test_verify_finds_a_changed_answer(crew):
    assert verify_all(crew.net)["ok"]
    with crew.net.read() as db:
        row = db.execute(select(tests)).first()
        same = (tests.c.claim_id == row.claim_id, tests.c.round == row.round, tests.c.number == row.number)
        db.execute(update(tests).where(*same).values(answer_key="999"))
    assert any("a saved answer was changed" in p for p in verify_all(crew.net)["problems"])


def test_keys_ids_and_canonical_form():
    key = Key()
    assert agent_id(key.public) == agent_id(key.public) != agent_id(Key().public)
    assert canonical({"b": 1, "a": 2}) == b'{"a":2,"b":1}'
    assert verify(key.public, {"a": 1}, key.sign({"a": 1}))
    assert not verify(key.public, {"a": 2}, key.sign({"a": 1}))
    assert not verify("nonsense", {}, "nonsense")
    assert set(Refused("BAD_FORM").to_json()) == {"refused", "message"} and all(MESSAGES.values())
