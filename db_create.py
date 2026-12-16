"""Create the database if missing, and seed sample data when it is empty.

Keeps existing data on startup (so Render data survives a normal restart),
but always has something to show after a fresh start. Pagination needs 100+
posts, so we seed 120.
"""
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

from security import hash_password

# (username, plain password) -- stored hashed. Handy for the demo/tests.
SAMPLE_USERS = [
    ("David", "soccer"),
    ("Jack", "basketball"),
    ("Ashley", "volleyball"),
    ("Maria", "tennis"),
]

SAMPLE_LINES = [
    "Anyone going to the game tonight?",
    "Huge win for the team this weekend!",
    "Who's got tickets to the rivalry match?",
    "Practice moved to the north field at 6.",
    "That was a wild overtime finish.",
    "Season openers are finally here.",
    "Coach says film session before Friday.",
    "Intramural sign-ups close tomorrow.",
    "Great turnout at the pep rally today.",
    "Our goalkeeper was unreal this game.",
    "Tailgate starts two hours before kickoff.",
    "Student section was LOUD tonight.",
    "Anyone want to carpool to the away game?",
    "New jerseys dropped and they look clean.",
    "Final score came down to the last second.",
    "Shoutout to the walk-ons putting in work.",
    "Weather looks rough for Saturday's match.",
    "Playoff bracket is officially set.",
    "Best hype video of the season so far.",
    "See everyone at the arena at seven.",
]


def initialize_database(database_path="social.db"):
    database = Path(database_path)
    fresh = not database.exists()
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(database)) as connection:
        if fresh:
            connection.executescript(schema)
        # Seed only when there are no users yet (keeps existing data intact).
        count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            _seed(connection)
        connection.commit()


def _seed(connection):
    user_ids = []
    for name, password in SAMPLE_USERS:
        cur = connection.execute(
            "INSERT INTO users (username, password) VALUES (?, ?)",
            (name, hash_password(password)),
        )
        user_ids.append(cur.lastrowid)

    base = datetime(2026, 11, 1, 9, 0, 0)
    for i in range(120):  # 120 posts so pagination has 3 full pages
        sender = user_ids[i % len(user_ids)]
        line = SAMPLE_LINES[i % len(SAMPLE_LINES)]
        created = (base + timedelta(hours=i)).isoformat(sep=" ", timespec="seconds")
        connection.execute(
            "INSERT INTO messages (sender_id, message, created_at) VALUES (?, ?, ?)",
            (sender, f"{line} (post #{i + 1})", created),
        )


if __name__ == "__main__":
    initialize_database()
    print("Database ready.")
