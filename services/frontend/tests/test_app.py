"""Unit tests for the frontend, with fake replies from the other services."""

import pytest
import requests

import app as frontend_app

FORM = {"username": "alice", "password": "alice-test-pass"}


class FakeResponse:
    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self.ok = status_code < 400
        self._body = body

    def json(self):
        return self._body


@pytest.fixture
def backend(monkeypatch):
    """Replies by (method, path). Tests change them to simulate problems."""
    replies = {
        ("POST", "/register"): FakeResponse(201, {"id": 1, "username": "alice"}),
        ("POST", "/login"): FakeResponse(200, {"token": "t", "username": "alice"}),
        ("GET", "/tasks"): FakeResponse(200, []),
        ("POST", "/tasks"): FakeResponse(201, {"id": 1}),
    }

    def fake_request(method, url, **kwargs):
        reply = replies[(method, "/" + url.split("/", 3)[3])]
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(frontend_app.requests, "request", fake_request)
    return replies


@pytest.fixture
def client(backend):
    app = frontend_app.create_app(
        {
            "SECRET_KEY": "test-key",
            "USER_SERVICE_URL": "http://user-service",
            "TASK_SERVICE_URL": "http://task-service",
            "APP_VERSION": "9.9",
        }
    )
    return app.test_client()


def test_health_and_ready(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200


def test_tasks_page_requires_login(client):
    response = client.get("/tasks")
    assert response.status_code == 302
    assert response.location == "/login"


def test_register_logs_in_and_shows_empty_list(client):
    response = client.post("/register", data=FORM, follow_redirects=True)
    assert response.status_code == 200
    assert "You have no tasks" in response.text
    assert "alice" in response.text


def test_login_shows_backend_error(client, backend):
    backend[("POST", "/login")] = FakeResponse(401, {"error": "Wrong username."})
    response = client.post("/login", data=FORM)
    assert response.status_code == 401
    assert "Wrong username." in response.text


def test_task_titles_are_escaped(client, backend):
    backend[("GET", "/tasks")] = FakeResponse(
        200, [{"id": 1, "title": "<script>x</script>", "done": False}]
    )
    client.post("/login", data=FORM)
    page = client.get("/tasks").text
    assert "<script>x" not in page
    assert "&lt;script&gt;x" in page


def test_task_service_down_shows_error_page(client, backend):
    client.post("/login", data=FORM)
    backend[("GET", "/tasks")] = requests.ConnectionError()
    response = client.get("/tasks")
    assert response.status_code == 503
    assert "not responding" in response.text


def test_expired_session_returns_to_login(client, backend):
    client.post("/login", data=FORM)
    backend[("POST", "/tasks")] = FakeResponse(401, {"error": "expired"})
    response = client.post("/tasks", data={"title": "x"}, follow_redirects=True)
    assert "Your session has ended" in response.text


def test_footer_shows_version(client):
    assert "9.9" in client.get("/login").text
