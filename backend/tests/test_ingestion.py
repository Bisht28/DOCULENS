import pytest

from app.config import settings
from app.services.ingestion import chunk_text
from app.services.vector_store import get_vector_store
from tests.conftest import upload


LONG_TEXT = "\n\n".join(
    f"Paragraph {i}. " + " ".join(f"Sentence {j} of paragraph {i}." for j in range(12))
    for i in range(20)
)


def test_short_text_is_one_chunk():
    assert chunk_text("Hello world.", 1000, 150) == ["Hello world."]


def test_empty_text_gives_no_chunks():
    assert chunk_text("", 1000, 150) == []
    assert chunk_text("   \n\n  ", 1000, 150) == []


def test_chunks_respect_max_size():
    chunks = chunk_text(LONG_TEXT, 500, 80)
    assert len(chunks) > 1
    assert all(len(chunk) <= 500 for chunk in chunks)


def test_no_content_is_lost():
    chunks = chunk_text(LONG_TEXT, 500, 80)
    joined = " ".join(chunks)
    for i in range(20):
        for j in range(12):
            assert f"Sentence {j} of paragraph {i}." in joined


def test_consecutive_chunks_overlap():
    chunks = chunk_text(LONG_TEXT, 500, 80)
    for previous, current in zip(chunks, chunks[1:]):
        assert previous[-20:] in current


def test_unbreakable_text_is_hard_cut():
    chunks = chunk_text("x" * 2500, 500, 0)
    assert all(len(chunk) <= 500 for chunk in chunks)
    assert "".join(chunks) == "x" * 2500


@pytest.mark.parametrize("size,overlap", [(0, 0), (100, 100), (100, -1)])
def test_invalid_sizes_are_rejected(size, overlap):
    with pytest.raises(ValueError):
        chunk_text("text", size, overlap)


def test_upload_stores_one_embedding_per_chunk(client):
    response = upload(client, "long.txt", LONG_TEXT)
    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "long.txt"

    expected = len(chunk_text(LONG_TEXT, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP))
    assert expected > 1
    assert get_vector_store().count(body["id"]) == expected
