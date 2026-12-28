"""The public page: every visitor has a network of their own."""

import pytest
from fastapi.testclient import TestClient

from foretell import public
from foretell.errors import Refused
from foretell.exam.mistakes import solve


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.delenv("FORETELL_TEACHER_KEY", raising=False)
    monkeypatch.delenv("FORETELL_DATABASE_URL", raising=False)
    app = public.create_public_app(tmp_path, pace=0.05)
    yield app
    app.state.visits.end_all()
    app.state.crew.net.engine.dispose()


def visitor(site):
    key = TestClient(site).post("/api/visit").json()["key"]
    return TestClient(site, headers={"X-Teacher-Key": key})


def test_visitors_never_see_each_other(site):
    one, two = visitor(site), visitor(site)
    before = len(two.get("/api/jobs").json())
    assert one.post("/api/jobs", json={}).status_code == 201
    assert one.post("/api/stop").json()["stopped"]
    assert len(one.get("/api/jobs").json()) == before + 1
    assert len(two.get("/api/jobs").json()) == before and not two.get("/api/state").json()["stopped"]


def test_without_a_visit_only_the_open_parts_answer(site):
    stranger = TestClient(site)
    assert stranger.get("/api/health").json()["public"]
    assert stranger.get("/api/state").status_code == 403
    assert stranger.post("/api/messages", json={}).status_code == 403
    assert stranger.post("/api/join", json={}).status_code == 403
    assert "key" not in stranger.get("/api/health").json()


def test_live_ai_stays_off(site, monkeypatch):
    monkeypatch.delenv("FORETELL_AI_KEY", raising=False)
    assert visitor(site).post("/api/brain", json={"brain": "live"}).status_code == 403


def test_a_full_house_never_throws_out_an_active_visitor(tmp_path, monkeypatch):
    monkeypatch.setattr(public, "MAX_VISITS", 1)
    now = [0.0]
    visits = public.Visits(tmp_path, pace=1, clock=lambda: now[0])
    first = visits.start()
    with pytest.raises(Refused, match="in use"):
        visits.start()
    now[0] = public.MIN_STAY_SECONDS + 1
    second = visits.start()
    assert visits.find(first) is None and visits.find(second)
    now[0] += public.IDLE_SECONDS + 1
    third = visits.start()
    assert visits.find(second) is None and visits.find(third)
    visits.end_all()
    assert not list(tmp_path.glob("visit-*"))


def test_a_round_of_predict_me_over_http(site):
    web = TestClient(site)
    started = web.post("/api/predict-me").json()
    game = site.state.games._games[started["game"]]
    path = f"/api/predict-me/{started['game']}"
    locked = web.post(f"{path}/lock", json={"answers": [solve(q, "straight_across").text for q in game.first]}).json()
    assert locked["found"] and len(locked["hash"]) == 64
    seen = web.post(f"{path}/reveal", json={"answers": [solve(q, "straight_across").text for q in game.next]}).json()
    assert seen["hits"] == 5
    assert web.post(f"{path}/reveal", json={"answers": []}).status_code == 404


def test_attacks_show_their_saved_runs(site):
    web = visitor(site)
    assert web.get("/api/health").json()["public"]  # the page asks this to choose its words
    on = web.post("/api/attacks/bad-work", json={}).json()
    off = web.post("/api/attacks/bad-work", json={"without_defence": True}).json()
    assert on["saved"] and not on["got_through"]
    assert off["saved"] and off["got_through"]
    assert web.post("/api/attacks/nope", json={}).status_code == 404
