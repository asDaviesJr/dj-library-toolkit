from pathlib import Path

import pytest

from djlib import db
from djlib.config import Rules


class FakeTags:
    """Tag reader that returns tags set by the test, keyed by file name."""

    def __init__(self) -> None:
        self.by_name: dict[str, dict] = {}

    def __call__(self, path: Path) -> dict:
        return dict(self.by_name.get(path.name, {}))


@pytest.fixture
def rules() -> Rules:
    return Rules()


@pytest.fixture
def fake_tags() -> FakeTags:
    return FakeTags()


@pytest.fixture
def make_file():
    def _make(root: Path, rel: str, size: int = 1000, fill: bytes = b"a") -> Path:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fill * size)
        return path

    return _make


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "test.db")
    yield c
    c.close()
