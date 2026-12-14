"""User service: registers users, logs them in and verifies their tokens."""

import logging
import os
import time

from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from werkzeug.security import check_password_hash, generate_password_hash

from metrics import init_metrics

TOKEN_MAX_AGE_SECONDS = 8 * 60 * 60
MIN_PASSWORD_LENGTH = 8
MAX_USERNAME_LENGTH = 50
DB_CONNECT_ATTEMPTS = 15
DB_RETRY_SECONDS = 2

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("user-service")

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(MAX_USERNAME_LENGTH), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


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


def read_credentials() -> tuple[str, str]:
    """Return (username, password) from the JSON body, or empty strings."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return "", ""
    username, password = data.get("username"), data.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return "", ""
    if "\x00" in username:  # PostgreSQL cannot store this character
        return "", ""
    return username.strip(), password


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    if config is None:
        config = {
            "SQLALCHEMY_DATABASE_URI": os.environ["DATABASE_URL"],
            "SECRET_KEY": os.environ["SECRET_KEY"],
        }
    app.config.update(config)
    app.config.setdefault("SQLALCHEMY_ENGINE_OPTIONS", {"pool_pre_ping": True})

    db.init_app(app)
    init_metrics(app)
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="auth-token")

    with app.app_context():
        create_tables()

    @app.get("/health")
    def health():
        """Liveness: the process is running."""
        return jsonify(status="ok", service="user-service")

    @app.get("/ready")
    def ready():
        """Readiness: the database is reachable, so we can accept traffic."""
        try:
            db.session.execute(text("SELECT 1"))
        except OperationalError:
            logger.exception("Readiness check failed")
            return jsonify(status="database unavailable"), 503
        return jsonify(status="ready")

    @app.post("/register")
    def register():
        username, password = read_credentials()
        if not username or len(username) > MAX_USERNAME_LENGTH:
            return jsonify(
                error=f"Enter a username of up to {MAX_USERNAME_LENGTH} characters."
            ), 400
        if len(password) < MIN_PASSWORD_LENGTH:
            return jsonify(
                error=f"Use a password of at least {MIN_PASSWORD_LENGTH} characters."
            ), 400

        user = User(username=username, password_hash=generate_password_hash(password))
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify(error="That username is taken. Choose another one."), 409
        return jsonify(id=user.id, username=user.username), 201

    @app.post("/login")
    def login():
        username, password = read_credentials()
        user = User.query.filter_by(username=username).first()
        if user is None or not check_password_hash(user.password_hash, password):
            return jsonify(error="Wrong username or password."), 401
        token = serializer.dumps({"id": user.id, "username": user.username})
        return jsonify(token=token, username=user.username)

    @app.get("/verify")
    def verify():
        """Called by the task service to find out who a token belongs to."""
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        try:
            identity = serializer.loads(token, max_age=TOKEN_MAX_AGE_SECONDS)
        except SignatureExpired:
            return jsonify(error="Session expired. Log in again."), 401
        except BadSignature:
            return jsonify(error="Invalid token."), 401
        return jsonify(identity)

    return app
