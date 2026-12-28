"""A public page where every visitor gets a private network of their own.

The visitor's teacher key decides which network answers. Nothing is shared between visitors, live AI is
off, and a network that nobody uses is deleted.
"""

from __future__ import annotations

import secrets
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from foretell.errors import Refused
from foretell.server import create_app, open_crew

MAX_VISITS = 12
IDLE_SECONDS = 15 * 60
MIN_STAY_SECONDS = 3 * 60  # a new visitor may only take the place of someone who left
ATTACKS_AT_ONCE = 2


@dataclass
class Visit:
    app: FastAPI
    folder: Path
    seen: float

    def end(self) -> None:
        self.app.state.runner.stop()
        self.app.state.crew.net.engine.dispose()
        shutil.rmtree(self.folder, ignore_errors=True)


class Visits:
    def __init__(self, home: Path, *, pace: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._home, self._pace, self._clock = home, pace, clock
        self._open: dict[str, Visit] = {}
        self._guard, self._opening = threading.Lock(), threading.Lock()
        self._attacks = threading.BoundedSemaphore(ATTACKS_AT_ONCE)
        self._ready = home / "ready"
        open_crew(self._ready).net.engine.dispose()  # every visit starts as a copy of this network

    def start(self) -> str:
        with self._opening:  # one at a time, and without holding up visitors who are already in
            with self._guard:
                leaving = self._make_room()
            for visit in leaving:
                visit.end()
            folder = Path(tempfile.mkdtemp(prefix="visit-", dir=self._home))
            shutil.copytree(self._ready, folder, dirs_exist_ok=True)
            app = create_app(folder, pace=self._pace)
            key = app.state.teacher_key = secrets.token_urlsafe(18)
            app.state.attack_lock = self._attacks
            app.state.runner.start()
            with self._guard:
                self._open[key] = Visit(app, folder, self._clock())
            return key

    def find(self, key: str) -> FastAPI | None:
        with self._guard:
            visit = self._open.get(key)
            if visit is None:
                return None
            visit.seen = self._clock()
            return visit.app

    def end_all(self) -> None:
        with self._guard:
            for visit in self._open.values():
                visit.end()
            self._open.clear()

    def _make_room(self) -> list[Visit]:
        now = self._clock()
        leaving = [self._open.pop(k) for k in [k for k, v in self._open.items() if now - v.seen > IDLE_SECONDS]]
        if len(self._open) < MAX_VISITS:
            return leaving
        key, longest_away = min(self._open.items(), key=lambda kv: kv[1].seen)
        if now - longest_away.seen < MIN_STAY_SECONDS:
            raise Refused("TOO_MANY", "Every private copy is in use. Please try again in a few minutes.")
        return [*leaving, self._open.pop(key)]


_NO_NETWORK = JSONResponse(Refused("NOT_ALLOWED", "Open the teacher's desk first.").to_json(), status_code=403)


class _ToOwnNetwork:
    """Sends a visitor's requests to that visitor's network."""

    def __init__(self, app: ASGIApp, visits: Visits) -> None:
        self._app, self._visits = app, visits

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        target: ASGIApp = self._app
        if scope["type"] == "http" and scope["path"].startswith("/api/"):
            key = dict(scope["headers"]).get(b"x-teacher-key", b"").decode("latin-1")
            own: ASGIApp | None = self._visits.find(key)
            if own is None and scope["path"].startswith(("/api/join", "/api/messages")):
                own = _NO_NETWORK
            target = own or self._app
        await target(scope, receive, send)


def create_public_app(home: Path, *, pace: float = 1.0) -> FastAPI:
    visits = Visits(home, pace=pace)

    # The front page has a network too, but nobody holds its key and its agents don't run.
    def add_visit(app: FastAPI) -> None:
        @app.post("/api/visit", status_code=201)
        def visit(_: Request) -> dict[str, Any]:
            return {"key": visits.start()}

    front = create_app(home / "ready", run_agents=False, public=True, extra_routes=add_visit)
    front.state.visits = visits
    front.add_middleware(_ToOwnNetwork, visits=visits)
    return front
