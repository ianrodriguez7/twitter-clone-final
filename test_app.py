"""Feature tests for the College Sports board.

Each test builds its own database with create_app(tmp_path / "test.db") and a
fresh TestClient, so the suite is repeatable: `python -m pytest` passes twice
because no test depends on another's data.
"""
import re
from fastapi.testclient import TestClient
from app import create_app


def _client(tmp_path):
    return TestClient(create_app(tmp_path / "test.db"))


# 1. Sign up, log in, and post; the feed shows the text and author.
def test_signup_and_post_appears_on_feed(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/create_user",
            data={"username": "casey", "password": "pw12345", "confirm": "pw12345"},
        )
        client.post("/create_message", data={"message": "Go team, hello feed"})
        home = client.get("/").text
        assert "Go team, hello feed" in home
        assert "casey" in home


# 2. Rejected requests: wrong password stays logged out; logged-out posts don't appear.
def test_wrong_password_and_logged_out_post_rejected(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/create_user",
            data={"username": "dana", "password": "rightpw", "confirm": "rightpw"},
        )
        client.get("/logout")
        bad = client.post(
            "/login",
            data={"username": "dana", "password": "wrongpw"},
            follow_redirects=False,
        )
        assert bad.status_code == 401
        # Still a visitor: the login link is shown.
        assert "/login" in client.get("/").text
        # A logged-out post must not be saved.
        client.post(
            "/create_message",
            data={"message": "SHOULD NOT APPEAR"},
            follow_redirects=False,
        )
        assert "SHOULD NOT APPEAR" not in client.get("/").text


# 3. SQL injection fails to log in, and real credentials still work.
def test_sql_injection_fails_real_credentials_work(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/create_user",
            data={"username": "erin", "password": "secretpw", "confirm": "secretpw"},
        )
        client.get("/logout")
        inject1 = client.post(
            "/login",
            data={"username": "erin'--", "password": "anything"},
            follow_redirects=False,
        )
        inject2 = client.post(
            "/login",
            data={"username": "' OR '1'='1", "password": "' OR '1'='1"},
            follow_redirects=False,
        )
        assert inject1.status_code == 401
        assert inject2.status_code == 401
        good = client.post(
            "/login",
            data={"username": "erin", "password": "secretpw"},
            follow_redirects=False,
        )
        assert good.status_code == 303  # redirected to Home on success


# 4. Catch-a-bug test: a user cannot edit someone else's post (server-side check).
def test_cannot_edit_another_users_post(tmp_path):
    with _client(tmp_path) as client:
        client.post(
            "/create_user",
            data={"username": "owner", "password": "pw12345", "confirm": "pw12345"},
        )
        client.post("/create_message", data={"message": "owner original post"})
        newest = client.get("/").text
        message_id = re.search(r'data-message-id="(\d+)"', newest).group(1)
        client.get("/logout")

        client.post(
            "/create_user",
            data={"username": "attacker", "password": "pw12345", "confirm": "pw12345"},
        )
        client.post(
            f"/edit_message/{message_id}",
            data={"message": "HACKED"},
            follow_redirects=False,
        )
        client.get("/logout")
        feed = client.get("/").text
        assert "HACKED" not in feed
        assert "owner original post" in feed
