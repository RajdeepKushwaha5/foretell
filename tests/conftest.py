"""One warmed-up network is built once and copied for each test, so tests stay fast and separate."""

import shutil
from pathlib import Path

import pytest

from foretell.agents.crew import Crew, build, reopen
from foretell.exam.desk import ExamDesk
from foretell.identity import Key
from foretell.network import Network

SEED = "demo"


def _open(file: Path) -> Network:
    return Network(f"sqlite:///{file.as_posix()}", desk=ExamDesk(f"desk|{SEED}"), key=Key.from_seed(f"{SEED}|network"))


@pytest.fixture(scope="session")
def warm_file(tmp_path_factory) -> Path:
    file = tmp_path_factory.mktemp("warm") / "warm.db"
    crew = build(net=_open(file), seed=SEED)
    crew.net.engine.dispose()
    return file


@pytest.fixture
def crew(warm_file, tmp_path) -> Crew:
    file = tmp_path / "copy.db"
    shutil.copy(warm_file, file)
    crew = reopen(_open(file), SEED)
    yield crew
    crew.net.engine.dispose()


@pytest.fixture
def fresh() -> Crew:
    """Agents that have just joined, with no work done yet."""
    return build(seed=SEED, warm_up=False)
