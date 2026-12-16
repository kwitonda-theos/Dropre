import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.data import get_data_dir
from app.main import app

FIXTURES = Path(__file__).parent / "fixtures"

MakeClient = Callable[[Path], TestClient]


@pytest.fixture
def make_client() -> Iterator[MakeClient]:
    """A TestClient whose data folder is the given path."""

    def make(data_dir: Path) -> TestClient:
        app.dependency_overrides[get_data_dir] = lambda: data_dir
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()


@pytest.fixture
def client(make_client: MakeClient) -> TestClient:
    return make_client(FIXTURES)


@pytest.fixture
def data_copy(tmp_path: Path) -> Path:
    """A writable copy of the fixtures, for tests that break or remove a file."""
    shutil.copytree(FIXTURES, tmp_path / "data")
    return tmp_path / "data"
