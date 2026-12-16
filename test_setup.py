"""A supplied setup check. Write feature tests of your own for the final project."""
import sqlite3
from fastapi.testclient import TestClient
from app import create_app


def test_separate_database(tmp_path):
    path = tmp_path / "test.db"
    app = create_app(path)
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ready"}
        with sqlite3.connect(path) as db:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            assert {"users", "messages"} <= tables
