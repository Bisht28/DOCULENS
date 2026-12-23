from sqlalchemy import create_engine, text

from app.main import _add_missing_columns


def test_old_database_gets_new_columns(tmp_path):
    """A database created before chunking must keep its rows and gain the new columns."""
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE documents (id INTEGER PRIMARY KEY, filename VARCHAR NOT NULL, "
            "file_type VARCHAR NOT NULL, language VARCHAR, content TEXT, created_at DATETIME)"
        ))
        conn.execute(text(
            "INSERT INTO documents (filename, file_type, content) VALUES ('a.pdf', 'application/pdf', 'x')"
        ))

        _add_missing_columns(conn)
        _add_missing_columns(conn)  # running twice must be harmless

        row = conn.execute(
            text("SELECT filename, stored_filename, chunk_count FROM documents")
        ).one()
    assert row == ("a.pdf", None, 0)
