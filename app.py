"""CMS Sports Page message board -- FastAPI + SQLite.

Server scaffolding (connect, create_app, lifespan) is from the starter.
Everything inside create_app below is the final-project work: signup, login,
logout, posting, plus chosen features (edit/delete, search, pagination) and
extra features (profiles, replies). Every query uses ? placeholders so form
input is treated as data, never SQL, and Jinja autoescapes text.
"""
import os
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from pathlib import Path
import sqlite3

from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from db_create import initialize_database
from security import hash_password, verify_password

HERE = Path(__file__).resolve().parent
PAGE_SIZE = 50  # posts per page (pagination feature)


@contextmanager
def connect(request):
    """Use `with connect(request) as db:` to run queries and auto-commit/close."""
    connection = sqlite3.connect(request.app.state.database_path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def readable(created_at):
    """Turn a stored timestamp into a friendly string for display."""
    return datetime.fromisoformat(created_at).strftime("%b %d, %Y at %I:%M %p")


def create_app(database_path="social.db"):
    @asynccontextmanager
    async def lifespan(app):
        initialize_database(app.state.database_path)
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.database_path = Path(database_path).resolve()
    app.add_middleware(
        SessionMiddleware,
        secret_key=os.environ.get("SECRET_KEY", "dev-secret-change-me"),
    )
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")

    def current_user(request, db):
        uid = request.session.get("user_id")
        if uid is None:
            return None
        return db.execute(
            "SELECT id, username FROM users WHERE id = ?", (uid,)
        ).fetchone()

    def render(request, name, context=None, db=None, status_code=200):
        context = dict(context or {})
        if "user" not in context:
            if db is not None:
                context["user"] = current_user(request, db)
            else:
                with connect(request) as own:
                    context["user"] = current_user(request, own)
        return templates.TemplateResponse(
            request, name, context, status_code=status_code
        )

    @app.get("/health")
    def health():
        return {"status": "ready"}

    # ---- Home feed: top-level posts, newest first, with search + pagination ----
    @app.get("/")
    def index(request: Request, q: str = "", page: int = 1):
        if page < 1:
            page = 1
        offset = (page - 1) * PAGE_SIZE
        where = "WHERE messages.parent_id IS NULL"  # only top-level posts
        params = []
        if q:
            where += " AND messages.message LIKE ?"  # search feature
            params.append(f"%{q}%")
        with connect(request) as db:
            user = current_user(request, db)
            total = db.execute(
                f"SELECT COUNT(*) AS n FROM messages {where}", params
            ).fetchone()["n"]
            rows = db.execute(
                f"""
                SELECT messages.id, messages.message, messages.created_at,
                       messages.edited_at, messages.sender_id, users.username
                FROM messages
                JOIN users ON messages.sender_id = users.id
                {where}
                ORDER BY messages.created_at DESC, messages.id DESC
                LIMIT ? OFFSET ?
                """,
                params + [PAGE_SIZE, offset],
            ).fetchall()
            posts = [
                {**dict(r), "readable_time": readable(r["created_at"])} for r in rows
            ]
            # Replies feature: load replies for the posts being shown.
            replies_by_parent = {}
            if posts:
                ids = [p["id"] for p in posts]
                marks = ",".join("?" for _ in ids)
                for r in db.execute(
                    f"""
                    SELECT messages.id, messages.message, messages.created_at,
                           messages.parent_id, users.username
                    FROM messages
                    JOIN users ON messages.sender_id = users.id
                    WHERE messages.parent_id IN ({marks})
                    ORDER BY messages.created_at ASC, messages.id ASC
                    """,
                    ids,
                ).fetchall():
                    replies_by_parent.setdefault(r["parent_id"], []).append(
                        {**dict(r), "readable_time": readable(r["created_at"])}
                    )
            for p in posts:
                p["replies"] = replies_by_parent.get(p["id"], [])
        return render(
            request,
            "index.html",
            {
                "user": user,
                "messages": posts,
                "q": q,
                "page": page,
                "has_prev": page > 1,
                "has_next": offset + PAGE_SIZE < total,
                "total": total,
            },
        )

    # ---- Sign up ----
    @app.get("/create_user")
    def create_user_form(request: Request):
        return render(request, "create_user.html", {})

    @app.post("/create_user")
    def create_user_submit(
        request: Request,
        username: str = Form(...),
        password: str = Form(...),
        confirm: str = Form(...),
    ):
        username = username.strip()
        if not username or not password:
            return render(
                request, "create_user.html",
                {"error": "Username and password are required."}, status_code=400,
            )
        if password != confirm:
            return render(
                request, "create_user.html",
                {"error": "The passwords do not match."}, status_code=400,
            )
        with connect(request) as db:
            taken = db.execute(
                "SELECT 1 FROM users WHERE username = ?", (username,)
            ).fetchone()
            if taken:
                return render(
                    request, "create_user.html",
                    {"error": "That username is already taken."}, db=db, status_code=400,
                )
            cur = db.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (username, hash_password(password)),
            )
            request.session["user_id"] = cur.lastrowid
        return RedirectResponse("/", status_code=303)

    # ---- Log in ----
    @app.get("/login")
    def login_form(request: Request):
        return render(request, "login.html", {})

    @app.post("/login")
    def login_submit(
        request: Request, username: str = Form(...), password: str = Form(...)
    ):
        with connect(request) as db:
            row = db.execute(
                "SELECT id, password FROM users WHERE username = ?", (username,)
            ).fetchone()
            if row is None or not verify_password(password, row["password"]):
                return render(
                    request, "login.html",
                    {"error": "Wrong username or password."}, db=db, status_code=401,
                )
            request.session["user_id"] = row["id"]
        return RedirectResponse("/", status_code=303)

    # ---- Log out ----
    @app.get("/logout")
    def logout(request: Request):
        request.session.clear()
        return RedirectResponse("/", status_code=303)

    # ---- Post a message (members only) ----
    @app.get("/create_message")
    def create_message_form(request: Request):
        with connect(request) as db:
            if current_user(request, db) is None:
                return RedirectResponse("/login", status_code=303)
            return render(request, "create_message.html", {}, db=db)

    @app.post("/create_message")
    def create_message_submit(request: Request, message: str = Form(...)):
        with connect(request) as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            text = message.strip()
            if text:
                db.execute(
                    "INSERT INTO messages (sender_id, message) VALUES (?, ?)",
                    (user["id"], text),
                )
        return RedirectResponse("/", status_code=303)

    # ---- Reply to a post (extra feature) ----
    @app.post("/reply/{message_id}")
    def reply(request: Request, message_id: int, message: str = Form(...)):
        with connect(request) as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            parent = db.execute(
                "SELECT id FROM messages WHERE id = ? AND parent_id IS NULL",
                (message_id,),
            ).fetchone()
            text = message.strip()
            if parent and text:
                db.execute(
                    "INSERT INTO messages (sender_id, message, parent_id) "
                    "VALUES (?, ?, ?)",
                    (user["id"], text, message_id),
                )
        return RedirectResponse("/", status_code=303)

    # ---- Profile page (extra feature) ----
    @app.get("/user/{username}")
    def profile(request: Request, username: str):
        with connect(request) as db:
            viewer = current_user(request, db)
            owner = db.execute(
                "SELECT id, username, description FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            if owner is None:
                return RedirectResponse("/", status_code=303)
            rows = db.execute(
                """
                SELECT id, message, created_at, edited_at
                FROM messages
                WHERE sender_id = ? AND parent_id IS NULL
                ORDER BY created_at DESC, id DESC
                LIMIT 20
                """,
                (owner["id"],),
            ).fetchall()
            posts = [
                {**dict(r), "readable_time": readable(r["created_at"])} for r in rows
            ]
            is_owner = viewer is not None and viewer["id"] == owner["id"]
            return render(
                request,
                "profile.html",
                {"profile_user": owner, "posts": posts, "is_owner": is_owner},
                db=db,
            )

    @app.post("/user/{username}")
    def update_profile(request: Request, username: str, description: str = Form("")):
        with connect(request) as db:
            viewer = current_user(request, db)
            owner = db.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            if viewer is None or owner is None or viewer["id"] != owner["id"]:
                return RedirectResponse(f"/user/{username}", status_code=303)
            db.execute(
                "UPDATE users SET description = ? WHERE id = ?",
                (description.strip(), owner["id"]),
            )
        return RedirectResponse(f"/user/{username}", status_code=303)

    # ---- Edit own post ----
    @app.get("/edit_message/{message_id}")
    def edit_message_form(request: Request, message_id: int):
        with connect(request) as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            row = db.execute(
                "SELECT id, sender_id, message FROM messages WHERE id = ?",
                (message_id,),
            ).fetchone()
            if row is None or row["sender_id"] != user["id"]:
                return RedirectResponse("/", status_code=303)
            return render(request, "edit_message.html", {"message": row}, db=db)

    @app.post("/edit_message/{message_id}")
    def edit_message_submit(
        request: Request, message_id: int, message: str = Form(...)
    ):
        with connect(request) as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            row = db.execute(
                "SELECT sender_id FROM messages WHERE id = ?", (message_id,)
            ).fetchone()
            if row is None or row["sender_id"] != user["id"]:
                return RedirectResponse("/", status_code=303)
            text = message.strip()
            if text:
                db.execute(
                    "UPDATE messages SET message = ?, edited_at = current_timestamp "
                    "WHERE id = ?",
                    (text, message_id),
                )
        return RedirectResponse("/", status_code=303)

    # ---- Delete own post ----
    @app.post("/delete_message/{message_id}")
    def delete_message(request: Request, message_id: int):
        with connect(request) as db:
            user = current_user(request, db)
            if user is None:
                return RedirectResponse("/login", status_code=303)
            row = db.execute(
                "SELECT sender_id FROM messages WHERE id = ?", (message_id,)
            ).fetchone()
            if row is not None and row["sender_id"] == user["id"]:
                db.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        return RedirectResponse("/", status_code=303)

    return app


app = create_app()
