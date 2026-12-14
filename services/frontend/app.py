"""Frontend: the web pages. It stores nothing and calls the other two services."""

import logging
import os
import socket

import requests
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from metrics import init_metrics

BACKEND_TIMEOUT_SECONDS = 10
UNAVAILABLE_MESSAGE = "The service is not responding. Try again in a moment."

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("frontend")


class ApiError(Exception):
    """A backend service refused a request or could not be reached."""

    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.message = message
        self.status = status


def call_api(method: str, url: str, **kwargs):
    """Call a backend service and return its JSON, or raise ApiError."""
    try:
        response = requests.request(
            method, url, timeout=BACKEND_TIMEOUT_SECONDS, **kwargs
        )
    except requests.RequestException as exc:
        logger.exception("Call to %s failed", url)
        raise ApiError(UNAVAILABLE_MESSAGE, 503) from exc
    if response.status_code == 204:
        return None
    try:
        body = response.json()
    except ValueError as exc:
        logger.error("%s answered %d without JSON", url, response.status_code)
        raise ApiError(UNAVAILABLE_MESSAGE, 502) from exc
    if not response.ok:
        raise ApiError(body.get("error", UNAVAILABLE_MESSAGE), response.status_code)
    return body


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    if config is None:
        config = {
            "SECRET_KEY": os.environ["SECRET_KEY"],
            "USER_SERVICE_URL": os.environ["USER_SERVICE_URL"],
            "TASK_SERVICE_URL": os.environ["TASK_SERVICE_URL"],
            "APP_VERSION": os.environ.get("APP_VERSION", "dev"),
        }
    app.config.update(config)
    # Lax stops other websites from submitting our forms with the user's cookie.
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True)
    init_metrics(app)

    user_url = app.config["USER_SERVICE_URL"]
    task_url = app.config["TASK_SERVICE_URL"]

    def call_tasks(method: str, path: str = "", **kwargs):
        headers = {"Authorization": f"Bearer {session.get('token', '')}"}
        return call_api(method, f"{task_url}/tasks{path}", headers=headers, **kwargs)

    def log_in(username: str, password: str) -> None:
        body = call_api(
            "POST",
            f"{user_url}/login",
            json={"username": username, "password": password},
        )
        session.clear()
        session["token"] = body["token"]
        session["username"] = body["username"]

    @app.context_processor
    def deployment_info():
        """Show the version and pod name, to make updates and scaling visible."""
        return {
            "app_version": app.config.get("APP_VERSION", "dev"),
            "pod_name": socket.gethostname(),
        }

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        """Errors from the task actions, which all return to the task list."""
        if error.status == 401:
            session.clear()
            flash("Your session has ended. Log in again.", "error")
            return redirect(url_for("login"))
        flash(error.message, "error")
        return redirect(url_for("tasks"))

    @app.get("/health")
    def health():
        return jsonify(status="ok", service="frontend")

    @app.get("/ready")
    def ready():
        return jsonify(status="ready")

    @app.get("/")
    def index():
        return redirect(url_for("tasks" if "token" in session else "login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "GET":
            return render_template("register.html")
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        try:
            call_api(
                "POST",
                f"{user_url}/register",
                json={"username": username, "password": password},
            )
        except ApiError as error:
            return render_template(
                "register.html", error=error.message, username=username
            ), error.status
        try:
            log_in(username, password)
        except ApiError:
            flash("Your account was created. Log in to continue.", "error")
            return redirect(url_for("login"))
        return redirect(url_for("tasks"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_template("login.html")
        username = request.form.get("username", "")
        try:
            log_in(username, request.form.get("password", ""))
        except ApiError as error:
            return render_template(
                "login.html", error=error.message, username=username
            ), error.status
        return redirect(url_for("tasks"))

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/tasks")
    def tasks():
        if "token" not in session:
            return redirect(url_for("login"))
        try:
            items = call_tasks("GET")
        except ApiError as error:
            if error.status == 401:
                raise
            # Render here: redirecting back to this page would loop forever.
            return render_template(
                "tasks.html", items=None, error=error.message
            ), error.status
        return render_template("tasks.html", items=items)

    @app.post("/tasks")
    def add_task():
        call_tasks("POST", json={"title": request.form.get("title", "")})
        return redirect(url_for("tasks"))

    @app.post("/tasks/<int:task_id>/done")
    def set_done(task_id: int):
        done = request.form.get("done") == "true"
        call_tasks("PATCH", f"/{task_id}", json={"done": done})
        return redirect(url_for("tasks"))

    @app.post("/tasks/<int:task_id>/delete")
    def delete_task(task_id: int):
        call_tasks("DELETE", f"/{task_id}")
        return redirect(url_for("tasks"))

    return app
