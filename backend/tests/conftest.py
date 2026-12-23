"""Point the app at throwaway storage before any app module is imported."""

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="doculens-test-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TMP}/test.db"
os.environ["UPLOAD_DIR"] = f"{_TMP}/uploads"
os.environ["CHROMA_DB_DIR"] = f"{_TMP}/chroma"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


def upload(client, name: str, text: str, content_type: str = "text/plain"):
    return client.post(
        "/documents/upload",
        files={"file": (name, text.encode(), content_type)},
    )
