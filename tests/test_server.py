"""The API, the teacher's key, an outside agent over HTTP, and the command line."""

import json
import shutil

import httpx
import pytest
from fastapi.testclient import TestClient

from foretell import cli, jobs, server, views
from foretell.agents import remote
from foretell.agents.outside import Remote
from foretell.agents.remote import RemoteCrew
from foretell.agents.runner import Runner
from foretell.agents.worker import Agent, RulesBrain
from foretell.errors import Refused
from foretell.identity import Key
from foretell.network import CHALLENGER


@pytest.fixture(scope="session")
def saved_folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("saved")
    server.open_crew(folder).net.engine.dispose()
    return folder


@pytest.fixture
def folder(saved_folder, tmp_path, monkeypatch):
    monkeypatch.delenv("FORETELL_TEACHER_KEY", raising=False)
    monkeypatch.delenv("FORETELL_DATABASE_URL", raising=False)
    return shutil.copytree(saved_folder, tmp_path / "data")


@pytest.fixture
def app(folder):
    app = server.create_app(folder, brain="rules", run_agents=False)
    yield app
    app.state.crew.net.engine.dispose()


@pytest.fixture
def web(app):
    return TestClient(app, headers={"X-Teacher-Key": app.state.teacher_key})


@pytest.mark.parametrize("path", ["/api/state", "/api/jobs", "/api/agents", "/api/history", "/api/class/7B"])
def test_teacher_pages_need_the_key(app, path):
    stranger = TestClient(app)
    assert stranger.get(path).status_code == 403
    assert stranger.get(path, headers={"X-Teacher-Key": "wrong"}).status_code == 403
    assert stranger.post("/api/stop").status_code == 403


def test_a_whole_job_through_the_api(app, web):
    job = web.post("/api/jobs", json={}).json()["id"]
    app.state.crew.run(job)
    view = web.get(f"/api/jobs/{job}").json()
    assert view["state"] == "WAITING_FOR_TEACHER" and view["secret"]
    assert web.post(f"/api/jobs/{job}/approve", json={}).status_code == 200
    assert web.post(f"/api/jobs/{job}/approve", json={}).status_code == 409
    assert web.get("/api/ask", params={"question": "Why is adding hard?"}).json()["known"]
    chain = web.get(f"/api/memory/{view['plan']['id']}/trace").json()["chain"]
    assert len(chain) == 3
    claim = view["claims"][0]["id"]
    assert web.post(f"/api/memory/{claim}/recall", json={"reason": "Wrong"}).json()["flagged"]
    assert web.get("/api/verify").json()["ok"]


def test_reading_pages(web):
    assert web.get("/api/health").json()["ok"]
    room = web.get("/api/class/7B").json()
    assert len(room["students"]) == 24 and sum(s["failing"] for s in room["students"]) == 11
    assert "hidden" not in json.dumps(room)
    assert web.get("/api/class/nope").status_code == 404
    found = web.get("/api/agents").json()
    assert found[0]["trust"] >= found[-1]["trust"]
    assert web.get(f"/api/agents/{found[0]['id']}").json()["results"]
    assert web.get("/api/agents/nobody").status_code == 404
    assert len(web.get("/api/history", params={"limit": 5}).json()) == 5
    assert web.get("/api/history", params={"limit": 0}).status_code == 422
    assert len(web.get("/api/reference").json()["attacks"]) == 8
    assert web.get("/api/jobs", params={"kind": "practice"}).json()
    assert web.get("/api/memory").json()
    assert web.get("/api/state").json()["brain"] == "rules"


def test_controls(web, app, monkeypatch):
    assert web.post("/api/stop").json()["stopped"]
    assert web.post("/api/jobs", json={}).json()["refused"] == "NETWORK_STOPPED"
    web.post("/api/resume")
    asha = app.state.crew.agents["Asha"].id
    assert web.post(f"/api/agents/{asha}/status", json={"status": "paused"}).status_code == 200
    assert web.post(f"/api/agents/{asha}/status", json={"status": "king"}).status_code == 422
    assert web.post("/api/move-time", json={"days": 15}).status_code == 200
    assert web.get("/api/state").json()["days_moved"] == 15
    assert web.post("/api/move-time", json={"days": -1}).status_code == 422
    result = web.get(f"/api/agents/{asha}").json()["results"][0]["id"]
    assert web.post(f"/api/results/{result}/overturn", json={"reason": "Checked by hand"}).status_code == 200
    monkeypatch.delenv("FORETELL_AI_KEY", raising=False)
    assert web.post("/api/brain", json={"brain": "live"}).status_code == 403
    assert web.post("/api/brain", json={"brain": "recorded"}).json() == {"brain": "recorded"}
    job = web.post("/api/jobs", json={}).json()["id"]
    assert web.post(f"/api/jobs/{job}/stop", json={}).status_code == 200
    assert web.post(f"/api/jobs/{job}/explode", json={}).status_code == 422


def test_safety_headers_and_size_limit(web):
    reply = web.get("/api/health")
    assert (
        reply.headers["X-Frame-Options"] == "DENY" and "default-src 'self'" in reply.headers["Content-Security-Policy"]
    )
    assert web.post("/api/messages", content=b"x" * 200_000).status_code == 413
    assert web.post("/api/messages", content=iter([b"{}"])).status_code == 413
    assert web.post("/api/messages", content=b"not json").status_code == 422


def test_an_outside_agent_joins_practises_and_earns_trust(app):
    client = TestClient(app)
    remote = Remote(client)
    visitor = Agent("Visitor", "Your team", Key(), CHALLENGER, remote.send, RulesBrain())
    remote.join(visitor)
    with pytest.raises(Refused, match="already joined"):
        remote.join(visitor)
    runner = Runner(app.state.crew, pace=0)
    for _ in range(80):
        runner.tick()
        visitor.step()
    from foretell.views import agent

    seen = agent(app.state.crew.net, visitor.id)
    assert seen["trust"] == 28.6 and seen["passes"] == 2 and seen["no_trial"] is None
    assert client.post(f"/api/agents/{visitor.id}/trial").status_code == 403  # only the teacher


def test_the_runner_survives_stop_and_broken_agents(app, caplog):
    crew = app.state.crew
    crew.net.stop_everything()
    runner = Runner(crew, pace=0.01)
    runner.tick()
    crew.net.resume()
    crew.agents["Asha"].step = lambda: 1 / 0
    runner.start()
    runner._over.wait(0.3)
    runner.stop()
    assert "An agent step failed" in caplog.text


def test_attacks_run_in_their_own_process(web, app):
    report = web.post("/api/attacks/fake-reviews", json={"without_defence": True}).json()
    assert report["got_through"] and not report["defence_on"]
    assert web.post("/api/attacks/nope", json={}).status_code == 404
    assert web.post("/api/attacks/stolen-key", json={"without_defence": True}).status_code == 404
    app.state.attack_lock.acquire()
    assert web.post("/api/attacks/fake-reviews", json={}).status_code == 429


def test_a_restart_keeps_everything(folder):
    first = server.create_app(folder, brain="rules", run_agents=False)
    job = first.state.crew.net
    from foretell import jobs

    number = jobs.open_job(job, "7B", "add_unlike")
    first.state.crew.net.engine.dispose()
    second = server.create_app(folder, brain="rules", run_agents=False)
    assert second.state.teacher_key == first.state.teacher_key
    assert second.state.crew.run(number) == "WAITING_FOR_TEACHER"
    second.state.crew.net.engine.dispose()


# ---- command line


def test_demo_command(capsys):
    assert cli.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "Asha's claim was wrong" in out and "everything matches" in out and "MISS" in out


def test_attack_command(capsys):
    assert cli.main(["attack", "impersonation"]) == 0
    assert "The attack failed" in capsys.readouterr().out
    assert cli.main(["attack", "impersonation", "--without-defence"]) == 0
    assert "THE ATTACK GOT THROUGH" in capsys.readouterr().out
    assert cli.main(["attack", "stolen-key", "--without-defence"]) == 2


def test_verify_command(folder, tmp_path, capsys):
    assert cli.main(["verify", "--data", str(folder)]) == 0
    assert json.loads(capsys.readouterr().out)["ok"]
    assert cli.main(["verify", "--data", str(tmp_path / "empty")]) == 2


def test_measure_command(tmp_path, monkeypatch, capsys):
    from foretell import measure

    monkeypatch.setattr(measure, "run", lambda trials: {"trials": trials})
    assert cli.main(["measure", "--trials", "3", "--save", str(tmp_path / "m.json")]) == 0
    assert json.loads((tmp_path / "m.json").read_text()) == {"trials": 3}


def test_join_command_explains_a_missing_server(capsys):
    assert cli.main(["join", "--url", "http://127.0.0.1:9", "--seconds", "1"]) == 1
    assert "Is foretell serve running?" in capsys.readouterr().out


@pytest.fixture
def workers(folder, tmp_path):
    """A server that runs no agents, and two workers that only have a client and their own keys."""
    crew = server.open_crew(folder)
    others = [name for name in crew.agents if name not in ("Asha", "Dev")]
    crew.net.engine.dispose()
    split = {tmp_path / "finders": ["Asha", "Dev"], tmp_path / "others": others}
    app = server.create_app(folder, brain="rules", run_agents=False, hand_out=split)
    client = TestClient(app)
    yield app, [RemoteCrew(client, keys, 0, tmp_path / "replies") for keys in split]
    app.state.crew.net.engine.dispose()


def test_workers_finish_a_job_with_signed_messages_only(workers):
    app, crews = workers
    job = jobs.open_job(app.state.crew.net, "7B", "add_unlike")
    for _ in range(40):
        for crew in crews:
            crew.tick()
    assert app.state.crew.state(job) == "WAITING_FOR_TEACHER"


def test_a_worker_gets_only_its_own_agents_keys(workers, tmp_path):
    _, crews = workers
    assert [a.name for a in crews[0].agents] == ["Asha", "Dev"]
    assert sorted(f.name for f in (tmp_path / "finders").iterdir()) == ["Asha.json", "Dev.json"]
    assert set(json.loads((tmp_path / "finders" / "Asha.json").read_text())) == {"name", "owner", "skill", "private"}


def test_a_worker_never_sees_an_answer_before_it_has_predicted(workers):
    app, (finders, others) = workers
    job = jobs.open_job(app.state.crew.net, "class-2", "add_unlike")
    for _ in range(40):
        if app.state.crew.state(job) == "PREDICTING":
            break
        finders.tick()
        others.tick()
    asked = [w for a in (*finders.agents, *others.agents) if (w := a.send("next_work")["work"])]
    questions = [q for w in asked for c in w["claims"] for q in c["questions"]]
    assert questions and all(set(q) == {"student", "question"} for q in questions)
    with pytest.raises(Refused):
        finders.agents[0].send("reveal", {}, job)
    stranger = TestClient(app)
    for page in (f"/api/jobs/{job}", "/api/class/class-2", "/api/history"):
        assert stranger.get(page).status_code == 403


def test_workers_follow_the_brain_the_clock_and_the_stop_button(workers):
    app, (finders, _) = workers
    net = app.state.crew.net
    net.save_setting("brain", "recorded")
    net.move_time(30)
    finders.tick()
    assert finders.agents[0].brain.label == "Recorded AI"
    jobs.open_job(net, "7B", "add_unlike")
    net.stop_everything()
    before = views.state(net)["history_records"]
    finders.tick()
    assert views.state(net)["history_records"] == before


def test_a_worker_keeps_going_when_the_server_is_away(workers, monkeypatch, caplog):
    _, (finders, _) = workers
    monkeypatch.setattr(remote, "RETRY_SECONDS", 0)
    tries = []

    def broken():
        tries.append(1)
        if len(tries) == 3:
            finders.stop()
        raise httpx.ConnectError("gone") if len(tries) < 3 else ValueError("odd reply")

    monkeypatch.setattr(finders, "tick", broken)
    finders.run()
    assert len(tries) == 3 and "didn't answer" in caplog.text and "An agent step failed" in caplog.text


def test_unknown_agents_and_empty_key_folders_are_explained(folder, tmp_path):
    with pytest.raises(ValueError, match="Nobody"):
        server.create_app(folder, run_agents=False, hand_out={tmp_path / "k": ["Nobody"]})
    with pytest.raises(ValueError, match="No agent keys"):
        RemoteCrew(httpx.Client(), tmp_path, 0, tmp_path)
    assert cli.main(["work", "--keys", str(tmp_path)]) == 2


def test_a_database_with_the_wrong_keys_is_refused_with_a_clear_message(folder):
    (folder / "agents.key").write_text("0" * 64)
    with pytest.raises(ValueError, match="docker compose down --volumes"):
        server.open_crew(folder)
