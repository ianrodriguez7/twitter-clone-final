"""Create the database if missing, migrate old ones, and seed sample data.

Keeps existing data on startup, adds any new columns (description, parent_id)
to an older database, and seeds sample users, posts, and a few replies when
the database is empty.
"""
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

from security import hash_password

SAMPLE_USERS = [
    ("David", "soccer", "Midfielder. Lives for game day."),
    ("Jack", "basketball", "Point guard and hype man."),
    ("Ashley", "volleyball", "Outside hitter, team captain."),
    ("Maria", "tennis", "Singles player, early riser."),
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
        _migrate(connection)
        count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            _seed(connection)
        connection.commit()


def _migrate(connection):
    """Add columns to an older database so new features don't break it."""
    user_cols = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
    if "description" not in user_cols:
        connection.execute("ALTER TABLE users ADD COLUMN description TEXT")
    msg_cols = {row[1] for row in connection.execute("PRAGMA table_info(messages)")}
    if "parent_id" not in msg_cols:
        connection.execute("ALTER TABLE messages ADD COLUMN parent_id INTEGER")


def _seed(connection):
    user_ids = []
    for name, password, description in SAMPLE_USERS:
        cur = connection.execute(
            "INSERT INTO users (username, password, description) VALUES (?, ?, ?)",
            (name, hash_password(password), description),
        )
        user_ids.append(cur.lastrowid)

    base = datetime(2026, 11, 1, 9, 0, 0)
    post_ids = []
    for i in range(120):  # 120 top-level posts so pagination has 3 pages
        sender = user_ids[i % len(user_ids)]
        line = SAMPLE_LINES[i % len(SAMPLE_LINES)]
        created = (base + timedelta(hours=i)).isoformat(sep=" ", timespec="seconds")
        cur = connection.execute(
            "INSERT INTO messages (sender_id, message, created_at) VALUES (?, ?, ?)",
            (sender, f"{line} (post #{i + 1})", created),
        )
        post_ids.append(cur.lastrowid)

    # A few replies on the two newest posts so the feature is visible.
    replies = [
        (post_ids[-1], user_ids[1], "Count me in!"),
        (post_ids[-1], user_ids[2], "See you there."),
        (post_ids[-2], user_ids[0], "That video was awesome."),
    ]
    reply_time = base + timedelta(hours=121)
    for parent_id, sender, text in replies:
        created = reply_time.isoformat(sep=" ", timespec="seconds")
        connection.execute(
            "INSERT INTO messages (sender_id, message, created_at, parent_id) "
            "VALUES (?, ?, ?, ?)",
            (sender, text, created, parent_id),
        )
        reply_time += timedelta(minutes=5)


if __name__ == "__main__":
    initialize_database()
    print("Database ready.")
