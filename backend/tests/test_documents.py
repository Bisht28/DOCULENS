import io

import fitz
from docx import Document as DocxDocument

from app.config import settings
from app.services.vector_store import get_vector_store
from tests.conftest import upload


def test_get_document_returns_content(client):
    doc_id = upload(client, "note.txt", "The meeting is on Tuesday.").json()["id"]

    response = client.get(f"/documents/{doc_id}")
    assert response.status_code == 200
    assert response.json()["content"] == "The meeting is on Tuesday."
    assert response.json()["chunk_count"] == 1


def test_get_missing_document_is_404(client):
    assert client.get("/documents/999999").status_code == 404
    assert client.get("/documents/999999/download").status_code == 404
    assert client.delete("/documents/999999").status_code == 404


def test_list_omits_full_text(client):
    upload(client, "listed.txt", "Some listed text.")

    documents = client.get("/documents/").json()
    assert any(d["filename"] == "listed.txt" for d in documents)
    assert all("content" not in d for d in documents)


def test_download_returns_original_bytes(client):
    doc_id = upload(client, "original.txt", "exact bytes éß").json()["id"]

    response = client.get(f"/documents/{doc_id}/download")
    assert response.status_code == 200
    assert response.content == "exact bytes éß".encode()
    assert "original.txt" in response.headers["content-disposition"]


def test_delete_removes_row_file_and_chunks(client):
    doc_id = upload(client, "gone.txt", "Delete me please.").json()["id"]
    assert get_vector_store().count(doc_id) == 1

    assert client.delete(f"/documents/{doc_id}").status_code == 204

    assert client.get(f"/documents/{doc_id}").status_code == 404
    assert get_vector_store().count(doc_id) == 0
    results = client.post(
        "/query/", json={"question": "Delete me", "document_id": doc_id}
    ).json()["results"]
    assert results == []


def test_unsupported_extension_is_rejected(client):
    response = upload(client, "script.exe", "MZ")
    assert response.status_code == 415
    assert ".pdf" in response.json()["detail"]


def test_empty_file_is_rejected(client):
    assert upload(client, "empty.txt", "").status_code == 400


def test_oversized_file_is_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 0)
    assert upload(client, "big.txt", "more than zero megabytes").status_code == 413


def test_corrupt_pdf_is_rejected_and_not_kept(client):
    before = len(client.get("/documents/").json())
    response = upload(client, "broken.pdf", "this is not a pdf", "application/pdf")
    assert response.status_code == 422
    assert len(client.get("/documents/").json()) == before


def test_pdf_text_is_extracted(client):
    pdf = fitz.open()
    pdf.new_page().insert_text((72, 72), "Invoice total is 4200 euros.")
    response = client.post(
        "/documents/upload",
        files={"file": ("invoice.pdf", pdf.tobytes(), "application/pdf")},
    )
    assert response.status_code == 200
    assert "Invoice total is 4200 euros." in response.json()["content"]


def test_docx_text_is_extracted(client):
    docx = DocxDocument()
    docx.add_paragraph("Quarterly revenue grew by twelve percent.")
    buffer = io.BytesIO()
    docx.save(buffer)
    response = client.post(
        "/documents/upload",
        files={"file": ("report.docx", buffer.getvalue(), "application/octet-stream")},
    )
    assert response.status_code == 200
    assert "Quarterly revenue grew by twelve percent." in response.json()["content"]


def test_analytics_summary(client):
    upload(client, "counted.txt", "One more document for the totals.")

    summary = client.get("/analytics/summary").json()
    listed = client.get("/documents/").json()

    assert summary["documents"] == len(listed)
    assert summary["chunks"] == sum(d["chunk_count"] for d in listed)
    assert summary["characters"] > 0
    assert sum(row["count"] for row in summary["by_language"]) == len(listed)
    assert any(row["name"] == "text/plain" for row in summary["by_file_type"])


def test_pdf_running_headers_and_page_numbers_are_removed():
    from app.services.document_processor import clean_pages

    pages = [
        f"Official Gazette\n_____________\nNo. 48/2025\n{2150 + i}\nBody text of page {i}.\nIt has 3 items."
        for i in range(5)
    ]
    text = clean_pages(pages)

    assert "Official Gazette" not in text
    assert "No. 48/2025" not in text
    assert "____" not in text
    assert "2151" not in text
    for i in range(5):
        assert f"Body text of page {i}." in text
    assert text.count("It has 3 items.") == 0  # repeated on every page, so treated as furniture


def test_short_pdf_keeps_repeated_lines():
    from app.services.document_processor import clean_pages

    # With only two pages there is not enough evidence that a repeated line is a header.
    assert clean_pages(["Title\nfirst", "Title\nsecond"]) == "Title\nfirst\nTitle\nsecond"
