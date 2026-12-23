import pytest

from tests.conftest import upload


DOCS = {
    "solar.txt": (
        "Solar panels convert sunlight into electricity using photovoltaic cells. "
        "A typical home installation produces between four and six kilowatts."
    ),
    "pasta.txt": (
        "To cook pasta, bring salted water to a rolling boil and add the noodles. "
        "Most dried pasta is ready after nine to eleven minutes."
    ),
    "berlin.txt": (
        "Berlin ist die Hauptstadt von Deutschland. "
        "Die Stadt hat ungefähr 3,7 Millionen Einwohner und liegt an der Spree."
    ),
}


@pytest.fixture(scope="module")
def doc_ids(client):
    ids = {}
    for name, text in DOCS.items():
        response = upload(client, name, text)
        assert response.status_code == 200
        ids[name] = response.json()["id"]
        assert response.json()["language"] == ("de" if name == "berlin.txt" else "en")
    return ids


def search(client, **body):
    response = client.post("/query/", json=body)
    assert response.status_code == 200, response.text
    return response.json()["results"]


def test_search_across_all_documents_finds_the_right_one(client, doc_ids):
    results = search(client, question="How long should I boil spaghetti?")
    assert results[0]["document_id"] == doc_ids["pasta.txt"]
    assert results[0]["filename"] == "pasta.txt"


def test_results_are_sorted_by_score(client, doc_ids):
    scores = [r["score"] for r in search(client, question="renewable energy at home")]
    assert scores == sorted(scores, reverse=True)


def test_document_filter_restricts_results(client, doc_ids):
    results = search(
        client,
        question="How long should I boil spaghetti?",
        document_id=doc_ids["solar.txt"],
    )
    assert results
    assert {r["document_id"] for r in results} == {doc_ids["solar.txt"]}


def test_top_k_limits_results(client, doc_ids):
    assert len(search(client, question="electricity", top_k=2)) == 2


def test_cross_language_query(client, doc_ids):
    """An English question should find the German document."""
    results = search(client, question="What is the capital of Germany?")
    assert results[0]["document_id"] == doc_ids["berlin.txt"]


def test_unknown_document_returns_no_results(client, doc_ids):
    assert search(client, question="anything", document_id=999999) == []


def test_empty_question_is_rejected(client):
    assert client.post("/query/", json={"question": ""}).status_code == 422


def test_exact_term_is_found_by_keyword_search(client):
    """A code that carries no meaning for the embedding model must still be findable."""
    filler = " ".join(f"Module {i} covers general topics in computing." for i in range(40))
    text = f"{filler} Module ZX-48213 is the capstone seminar. {filler}"
    doc_id = upload(client, "modules.txt", text).json()["id"]

    results = search(client, question="ZX-48213", document_id=doc_id, top_k=1)
    assert "ZX-48213" in results[0]["text"]


def test_keyword_index_ignores_stopwords_and_other_documents():
    from app.services.keyword_index import KeywordIndex

    index = KeywordIndex([
        {"document_id": 1, "chunk_index": 0, "text": "The thesis is worth thirty credits."},
        {"document_id": 2, "chunk_index": 0, "text": "The cat is on the mat."},
    ])

    assert index.search("what is the of") == []
    assert [c["document_id"] for c in index.search("thesis credits")] == [1]
    assert index.search("thesis credits", document_id=2) == []
