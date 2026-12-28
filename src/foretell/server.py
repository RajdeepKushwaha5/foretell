"""The API and the teacher's page.

Agents use /api/join and /api/messages: their signature is their login.
Everything else is for the teacher and needs the teacher's key in a header.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from foretell import audit, jobs, memory, views
from foretell.agents.crew import Crew, build, reopen
from foretell.agents.remote import hand_out_keys
from foretell.agents.runner import Runner
from foretell.attacks import ATTACKS
from foretell.be_agent import Players
from foretell.errors import Refused
from foretell.exam.desk import ExamDesk
from foretell.identity import Key
from foretell.network import Network
from foretell.predict_me import Games
from foretell.settings import policy

WEB = Path(__file__).parent / "web"
DATA = Path(__file__).parent / "data"
REPLIES = "ai-replies"
ATTACK_TIMEOUT = 60
_STATUS = {
    "BAD_SIGNATURE": 401,
    "UNKNOWN_AGENT": 404,
    "NOT_FOUND": 404,
    "NOT_ALLOWED": 403,
    "PAUSED": 403,
    "REMOVED": 403,
    "BAD_FORM": 422,
    "TOO_BIG": 413,
    "TOO_MANY": 429,
}


def _secret(folder: Path, name: str) -> str:
    """A random secret, made once and kept in the data folder."""
    file = folder / name
    if not file.exists():
        file.write_text(secrets.token_hex(32), encoding="utf-8")
        file.chmod(0o600)
    return file.read_text(encoding="utf-8").strip()


def _database(folder: Path) -> str:
    return os.environ.get("FORETELL_DATABASE_URL") or f"sqlite:///{(folder / 'foretell.db').as_posix()}"


def _network(folder: Path) -> Network:
    return Network(
        _database(folder),
        desk=ExamDesk(_secret(folder, "exam-desk.key"), secret_classes=True),
        key=Key(bytes.fromhex(_secret(folder, "network.key"))),
        checkpoint_file=folder / "checkpoints.jsonl",
    )


def saved_network(folder: Path) -> Network:
    """Opens the network of an earlier `foretell serve`."""
    if not (folder / "exam-desk.key").exists():
        raise ValueError(f"No saved network in {folder}. Run foretell serve first.")
    return _network(folder)


def open_crew(folder: Path) -> Crew:
    folder.mkdir(parents=True, exist_ok=True)
    net, seed = _network(folder), _secret(folder, "agents.key")
    joined = {a["id"] for a in views.agent_list(net)}
    if not joined:
        return build(net=net, seed=seed)
    crew = reopen(net, seed)
    if not joined.issuperset(a.id for a in crew.agents.values()):
        raise ValueError(
            f"The saved database and the keys in {folder} belong to different networks, so no agent could sign in. "
            "Put the matching pair back, or start fresh (this deletes the saved network): docker compose down --volumes"
        )
    return crew


class NewJob(BaseModel):
    class_ref: str = Field(default="7B", max_length=20)
    topic: str = Field(default="add_unlike", max_length=40)


class Reason(BaseModel):
    reason: str = Field(default="", max_length=300)


class AgentStatus(Reason):
    status: Literal["active", "paused", "removed"]


class Days(BaseModel):
    days: float = Field(ge=0, le=60)


class BrainChoice(BaseModel):
    brain: Literal["recorded", "live", "rules"]


class JoinRequest(BaseModel):
    card: dict[str, Any]
    owner_public: str = Field(max_length=64)
    owner_signature: str = Field(max_length=128)


class Signature(BaseModel):
    signature: str = Field(max_length=128)


class Answers(BaseModel):
    answers: list[Annotated[str, Field(max_length=20)]] = Field(max_length=10)


class AttackRequest(BaseModel):
    without_defence: bool = False


def _app(request: Request) -> Any:
    return request.app.state


def _teacher(request: Request, x_teacher_key: Annotated[str, Header()] = "") -> None:
    if not hmac.compare_digest(x_teacher_key.encode(), request.app.state.teacher_key.encode()):
        raise Refused("NOT_ALLOWED", "The teacher's key is needed.")


def _run_attack(name: str, without_defence: bool) -> dict[str, Any]:
    """Runs in its own process, so a switched-off defence can never touch the real network."""
    command = [sys.executable, "-m", "foretell.cli", "attack", name, "--json"]
    done = subprocess.run(  # noqa: S603 - the name was checked against the list of attacks
        [*command, *(["--without-defence"] if without_defence else [])],
        capture_output=True,
        timeout=ATTACK_TIMEOUT,
        encoding="utf-8",
        check=False,
    )
    try:
        return dict(json.loads(done.stdout)[0])
    except (ValueError, IndexError):
        raise RuntimeError(f"The attack run failed: {done.stderr[-300:]}") from None


def _saved_attack(name: str, without_defence: bool) -> dict[str, Any]:
    """The same report from a saved run. An attack always ends the same way, and small servers are slow."""
    file = DATA / ("attacks_defence_off.json" if without_defence else "attacks.json")
    reports = json.loads(file.read_text(encoding="utf-8"))
    return {**next(r for r in reports if r["id"] == name), "saved": True}


agents_api = APIRouter(prefix="/api")
teacher_api = APIRouter(prefix="/api", dependencies=[Depends(_teacher)])


@agents_api.get("/health")
def health(request: Request) -> dict[str, Any]:
    """Also tells workers what they can't look up themselves: which brain to use and the network's time."""
    crew: Crew = _app(request).crew
    public = _app(request).public
    return {"ok": True, "brain": crew.net.setting("brain", "rules"), "time": crew.now(), "public": public}


@agents_api.post("/predict-me", status_code=201)
def start_round(request: Request) -> dict[str, Any]:
    games: Games = _app(request).games
    return games.start()


@agents_api.post("/predict-me/{game}/{step}")
def play_round(request: Request, game: str, step: Literal["lock", "reveal"], body: Answers) -> dict[str, Any]:
    games: Games = _app(request).games
    return games.lock(game, body.answers) if step == "lock" else games.reveal(game, body.answers)


@agents_api.post("/be-agent", status_code=201)
def new_student(request: Request, player: Annotated[str, Query(max_length=64)] = "") -> dict[str, Any]:
    players: Players = _app(request).players
    return players.start(player)


@agents_api.post("/be-agent/{player}/check")
def check_player(request: Request, player: str, body: Answers) -> dict[str, Any]:
    players: Players = _app(request).players
    return players.check(player, body.answers)


@agents_api.post("/join")
def join(request: Request, body: JoinRequest) -> dict[str, str]:
    return dict(_app(request).crew.net.join(body.card, body.owner_public, body.owner_signature))


@agents_api.post("/join/{agent_id}/finish")
def finish_joining(request: Request, agent_id: str, body: Signature) -> dict[str, bool]:
    _app(request).crew.net.finish_joining(agent_id, body.signature)
    return {"joined": True}


@agents_api.post("/messages")
def message(request: Request, body: dict[str, Any]) -> dict[str, Any]:
    return dict(_app(request).crew.net.handle(body))


@teacher_api.get("/state")
def get_state(request: Request) -> dict[str, Any]:
    app = _app(request)
    return {
        **views.state(app.crew.net),
        "brain": app.crew.net.setting("brain"),
        "ai_problems": [p for p in [app.crew.net.setting("ai_problem")] if p],
    }


@teacher_api.get("/reference")
def get_reference() -> dict[str, Any]:
    return {
        **views.reference(),
        "attacks": [
            {
                "id": n,
                "title": a.title,
                "required": a.required,
                "defence": a.defence,
                "can_switch_off": a.off is not None,
            }
            for n, a in ATTACKS.items()
        ],
    }


@teacher_api.get("/class/{class_ref}")
def get_class(request: Request, class_ref: str, topic: str = "add_unlike") -> dict[str, Any]:
    return views.classroom(_app(request).crew.net, class_ref, topic)


@teacher_api.get("/jobs")
def get_jobs(request: Request, kind: Literal["real", "practice", "trial"] = "real") -> list[dict[str, Any]]:
    return views.job_list(_app(request).crew.net, kind)


@teacher_api.post("/jobs", status_code=201)
def new_job(request: Request, body: NewJob) -> dict[str, int]:
    return {"id": jobs.open_job(_app(request).crew.net, body.class_ref, body.topic)}


@teacher_api.get("/jobs/{job_id}")
def get_job(request: Request, job_id: int) -> dict[str, Any]:
    return views.job(_app(request).crew.net, job_id)


@teacher_api.post("/jobs/{job_id}/{action}")
def act_on_job(
    request: Request, job_id: int, action: Literal["approve", "reject", "stop"], body: Reason
) -> dict[str, bool]:
    net = _app(request).crew.net
    if action == "approve":
        jobs.approve(net, job_id)
    elif action == "reject":
        jobs.reject(net, job_id, body.reason)
    else:
        jobs.stop_job(net, job_id)
    return {"ok": True}


@teacher_api.get("/memory")
def get_memory(
    request: Request,
    topic: str = "",
    words: Annotated[str, Query(max_length=100)] = "",
) -> list[dict[str, Any]]:
    return memory.search(_app(request).crew.net, topic, words)


@teacher_api.get("/memory/{entry_id}/trace")
def get_trace(request: Request, entry_id: int) -> dict[str, Any]:
    return memory.trace(_app(request).crew.net, entry_id)


@teacher_api.post("/memory/{entry_id}/recall")
def recall(request: Request, entry_id: int, body: Reason) -> dict[str, list[int]]:
    return {"flagged": memory.recall(_app(request).crew.net, entry_id, body.reason)}


@teacher_api.get("/ask")
def ask(request: Request, question: Annotated[str, Query(min_length=2, max_length=200)]) -> dict[str, Any]:
    return memory.ask(_app(request).crew.net, question)


@teacher_api.get("/agents")
def get_agents(request: Request) -> list[dict[str, Any]]:
    return views.agent_list(_app(request).crew.net)


@teacher_api.get("/agents/{agent_id}")
def get_agent(request: Request, agent_id: str) -> dict[str, Any]:
    return views.agent(_app(request).crew.net, agent_id)


@teacher_api.post("/agents/{agent_id}/status")
def set_status(request: Request, agent_id: str, body: AgentStatus) -> dict[str, bool]:
    _app(request).crew.net.set_agent_status(agent_id, body.status, body.reason or "Decided by the teacher")
    return {"ok": True}


@teacher_api.post("/agents/{agent_id}/trial", status_code=201)
def open_trial(request: Request, agent_id: str) -> dict[str, int]:
    return {"id": _app(request).crew.open_trial(agent_id)}


@teacher_api.post("/results/{result_id}/overturn")
def overturn(request: Request, result_id: int, body: Reason) -> dict[str, bool]:
    _app(request).crew.net.overturn(result_id, body.reason)
    return {"ok": True}


@teacher_api.get("/history")
def get_history(
    request: Request, before: int | None = None, limit: Annotated[int, Query(ge=1, le=200)] = 50, action: str = ""
) -> list[dict[str, Any]]:
    return views.history_page(_app(request).crew.net, before, limit, action)


@teacher_api.get("/verify")
def verify(request: Request) -> dict[str, Any]:
    return audit.verify_all(_app(request).crew.net)


@teacher_api.post("/stop")
def stop(request: Request) -> dict[str, bool]:
    _app(request).crew.net.stop_everything()
    return {"stopped": True}


@teacher_api.post("/resume")
def resume(request: Request) -> dict[str, bool]:
    _app(request).crew.net.resume()
    return {"stopped": False}


@teacher_api.post("/move-time")
def move_time(request: Request, body: Days) -> dict[str, bool]:
    _app(request).crew.net.move_time(body.days)
    return {"ok": True}


@teacher_api.post("/brain")
def choose_brain(request: Request, body: BrainChoice) -> dict[str, str]:
    if body.brain == "live" and not os.environ.get("FORETELL_AI_KEY"):
        raise Refused("NOT_ALLOWED", "Live AI needs FORETELL_AI_KEY in the .env file.")
    _app(request).crew.net.save_setting("brain", body.brain)
    _app(request).crew.net.save_setting("ai_problem", "")
    return {"brain": body.brain}


@teacher_api.post("/attacks/{name}")
def attack(request: Request, name: str, body: AttackRequest) -> dict[str, Any]:
    if name not in ATTACKS or (body.without_defence and ATTACKS[name].off is None):
        raise Refused("NOT_FOUND", "Unknown attack.")
    if _app(request).public:
        return _saved_attack(name, body.without_defence)
    lock: threading.Lock = _app(request).attack_lock
    if not lock.acquire(blocking=False):
        raise Refused("TOO_MANY", "Another attack is still running.")
    try:
        return _run_attack(name, body.without_defence)
    finally:
        lock.release()


async def _refused(_: Request, problem: Exception) -> JSONResponse:
    refusal = problem if isinstance(problem, Refused) else Refused("BAD_FORM")
    return JSONResponse(refusal.to_json(), status_code=_STATUS.get(refusal.code, 409))


async def _guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Refuses oversized requests before reading them and adds the usual safety headers."""
    size = request.headers.get("content-length", "0")
    chunked = "chunked" in request.headers.get("transfer-encoding", "").lower()
    if chunked or not size.isdigit() or int(size) > 2 * policy()["limits"]["max_message_bytes"]:
        return await _refused(request, Refused("TOO_BIG"))
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    host = os.environ.get("FORETELL_FRAME_HOST")  # a hosting site that shows the public page inside its own
    if not host:
        response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        f"frame-ancestors {host or "'none'"}; base-uri 'none'; form-action 'self'"
    )
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


def create_app(
    folder: Path,
    *,
    brain: str = "recorded",
    pace: float = 0.7,
    run_agents: bool = True,
    hand_out: Mapping[Path, Sequence[str]] | None = None,
    public: bool = False,
    extra_routes: Callable[[FastAPI], None] | None = None,
) -> FastAPI:
    crew = open_crew(folder)
    for keys, names in (hand_out or {}).items():
        unknown = set(names) - set(crew.agents)
        if unknown:
            raise ValueError(f"Unknown agents: {', '.join(sorted(unknown))}")
        hand_out_keys([crew.agents[name] for name in names], keys)
    runner = Runner(crew, pace, run_agents=run_agents, replies=folder / REPLIES)
    crew.net.save_setting("brain", brain)
    crew.net.save_setting("ai_problem", "")

    @asynccontextmanager
    async def life(_: FastAPI) -> AsyncIterator[None]:
        runner.start()
        yield
        runner.stop()

    app = FastAPI(title="Foretell", version="1.0.0", lifespan=life)
    app.state.public, app.state.games, app.state.players = public, Games(), Players()
    app.state.crew, app.state.runner, app.state.attack_lock = crew, runner, threading.Lock()
    given = os.environ.get("FORETELL_TEACHER_KEY")
    app.state.teacher_key, app.state.show_key = given or _secret(folder, "teacher.key")[:20], not given
    app.add_exception_handler(Refused, _refused)
    app.add_exception_handler(RequestValidationError, _refused)
    app.middleware("http")(_guard)
    app.include_router(agents_api)
    app.include_router(teacher_api)
    if extra_routes:
        extra_routes(app)
    if WEB.exists():
        app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
