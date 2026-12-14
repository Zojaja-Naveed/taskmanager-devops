"""Unit tests for the task service.

The user service is replaced by a fake, so only this service is tested.
"""

import pytest
import requests

import app as task_app

ALICE = {"Authorization": "Bearer alice"}
BOB = {"Authorization": "Bearer bob"}
USER_IDS = {"Bearer alice": 1, "Bearer bob": 2}


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self.ok = status_code < 400
        self._body = body

    def json(self):
        return self._body


def fake_verify(url, headers, timeout):
    """Stand in for the user service's /verify."""
    user_id = USER_IDS.get(headers["Authorization"])
    if user_id is None:
        return FakeResponse(401, {"error": "Invalid token."})
    return FakeResponse(200, {"id": user_id})


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(task_app.requests, "get", fake_verify)
    app = task_app.create_app(
        {
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "USER_SERVICE_URL": "http://user-service",
        }
    )
    return app.test_client()


@pytest.fixture
def task_id(client):
    """A task that belongs to Alice."""
    return client.post("/tasks", json={"title": "Buy milk"}, headers=ALICE).json["id"]


def test_health_and_ready(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200


def test_requires_valid_token(client):
    assert client.get("/tasks").status_code == 401


def test_new_task_is_listed_as_open(client, task_id):
    tasks = client.get("/tasks", headers=ALICE).json
    assert [(t["id"], t["title"], t["done"]) for t in tasks] == [
        (task_id, "Buy milk", False)
    ]


@pytest.mark.parametrize(
    "body", [None, {}, {"title": "  "}, {"title": 5}, {"title": "x" * 201}]
)
def test_add_rejects_bad_title(client, body):
    assert client.post("/tasks", json=body, headers=ALICE).status_code == 400


def test_complete_and_reopen(client, task_id):
    for done in (True, False):
        client.patch(f"/tasks/{task_id}", json={"done": done}, headers=ALICE)
        assert client.get("/tasks", headers=ALICE).json[0]["done"] is done


def test_update_rejects_non_boolean(client, task_id):
    response = client.patch(f"/tasks/{task_id}", json={"done": "yes"}, headers=ALICE)
    assert response.status_code == 400


def test_delete_removes_task(client, task_id):
    assert client.delete(f"/tasks/{task_id}", headers=ALICE).status_code == 204
    assert client.get("/tasks", headers=ALICE).json == []


def test_users_cannot_touch_each_others_tasks(client, task_id):
    url = f"/tasks/{task_id}"
    assert client.get("/tasks", headers=BOB).json == []
    assert client.patch(url, json={"done": True}, headers=BOB).status_code == 404
    assert client.delete(url, headers=BOB).status_code == 404
    assert len(client.get("/tasks", headers=ALICE).json) == 1


def test_task_id_too_large_is_not_found(client):
    assert client.delete("/tasks/99999999999", headers=ALICE).status_code == 404


def test_user_service_down_returns_503(client, monkeypatch):
    def unreachable(*args, **kwargs):
        raise requests.ConnectionError

    monkeypatch.setattr(task_app.requests, "get", unreachable)
    assert client.get("/tasks", headers=ALICE).status_code == 503
