"""Task service: stores each user's tasks.

It asks the user service who is calling before it touches any data.
"""

import logging
import os
import time
from datetime import datetime, timezone
from functools import wraps

import requests
from flask import Flask, current_app, g, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from metrics import init_metrics

MAX_TITLE_LENGTH = 200
MAX_TASK_ID = 2**31 - 1  # largest value of a PostgreSQL integer
USER_SERVICE_TIMEOUT_SECONDS = 5
DB_CONNECT_ATTEMPTS = 15
DB_RETRY_SECONDS = 2

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("task-service")

db = SQLAlchemy()


class Task(db.Model):
    __tablename__ = "tasks"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False, index=True)
    title = db.Column(db.String(MAX_TITLE_LENGTH), nullable=False)
    done = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "done": self.done,
            "created_at": self.created_at.isoformat(),
        }


def create_tables() -> None:
    """Create missing tables, retrying while the database is still starting.

    The retry also covers two replicas creating the same table at once.
    """
    for attempt in range(1, DB_CONNECT_ATTEMPTS + 1):
        try:
            db.create_all()
            return
        except (OperationalError, ProgrammingError, IntegrityError):
            if attempt == DB_CONNECT_ATTEMPTS:
                raise
            logger.warning("Database not ready (attempt %d), retrying", attempt)
            time.sleep(DB_RETRY_SECONDS)


def login_required(view):
    """Check the caller's token with the user service before running the view."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        try:
            response = requests.get(
                f"{current_app.config['USER_SERVICE_URL']}/verify",
                headers={"Authorization": request.headers.get("Authorization", "")},
                timeout=USER_SERVICE_TIMEOUT_SECONDS,
            )
        except requests.RequestException:
            logger.exception("User service is unreachable")
            return jsonify(error="User service is unavailable."), 503
        if response.status_code == 401:
            return jsonify(error="Log in to continue."), 401
        if not response.ok:
            logger.error("User service answered %d", response.status_code)
            return jsonify(error="User service is unavailable."), 503
        g.user_id = response.json()["id"]
        return view(*args, **kwargs)

    return wrapper


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    if config is None:
        config = {
            "SQLALCHEMY_DATABASE_URI": os.environ["DATABASE_URL"],
            "USER_SERVICE_URL": os.environ["USER_SERVICE_URL"],
        }
    app.config.update(config)
    app.config.setdefault("SQLALCHEMY_ENGINE_OPTIONS", {"pool_pre_ping": True})

    db.init_app(app)
    init_metrics(app)

    with app.app_context():
        create_tables()

    def find_own_task(task_id: int) -> Task | None:
        """Look up a task, but only if it belongs to the current user."""
        if task_id > MAX_TASK_ID:
            return None
        return Task.query.filter_by(id=task_id, user_id=g.user_id).first()

    @app.get("/health")
    def health():
        """Liveness: the process is running."""
        return jsonify(status="ok", service="task-service")

    @app.get("/ready")
    def ready():
        """Readiness: the database is reachable, so we can accept traffic."""
        try:
            db.session.execute(text("SELECT 1"))
        except OperationalError:
            logger.exception("Readiness check failed")
            return jsonify(status="database unavailable"), 503
        return jsonify(status="ready")

    @app.get("/tasks")
    @login_required
    def list_tasks():
        tasks = Task.query.filter_by(user_id=g.user_id).order_by(Task.id.desc()).all()
        return jsonify([task.to_dict() for task in tasks])

    @app.post("/tasks")
    @login_required
    def add_task():
        data = request.get_json(silent=True)
        title = data.get("title") if isinstance(data, dict) else None
        title = title.strip() if isinstance(title, str) else ""
        if not title or len(title) > MAX_TITLE_LENGTH or "\x00" in title:
            return jsonify(
                error=f"Enter a task of up to {MAX_TITLE_LENGTH} characters."
            ), 400
        task = Task(user_id=g.user_id, title=title)
        db.session.add(task)
        db.session.commit()
        return jsonify(task.to_dict()), 201

    @app.patch("/tasks/<int:task_id>")
    @login_required
    def update_task(task_id: int):
        data = request.get_json(silent=True)
        done = data.get("done") if isinstance(data, dict) else None
        if not isinstance(done, bool):
            return jsonify(error="'done' must be true or false."), 400
        task = find_own_task(task_id)
        if task is None:
            return jsonify(error="Task not found."), 404
        task.done = done
        db.session.commit()
        return jsonify(task.to_dict())

    @app.delete("/tasks/<int:task_id>")
    @login_required
    def delete_task(task_id: int):
        task = find_own_task(task_id)
        if task is None:
            return jsonify(error="Task not found."), 404
        db.session.delete(task)
        db.session.commit()
        return "", 204

    return app
