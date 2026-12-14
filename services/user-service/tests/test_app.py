"""Unit tests for the user service, using an in-memory database."""

import pytest

from app import create_app

ALICE = {"username": "alice", "password": "alice-test-pass"}


@pytest.fixture
def client():
    app = create_app(
        {"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:", "SECRET_KEY": "test-key"}
    )
    return app.test_client()


def test_health_and_ready(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200


def test_register_creates_user(client):
    response = client.post("/register", json=ALICE)
    assert response.status_code == 201
    assert response.json["username"] == "alice"
    assert "password" not in response.text


def test_register_rejects_duplicate_username(client):
    client.post("/register", json=ALICE)
    assert client.post("/register", json=ALICE).status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        {"username": "", "password": "long-enough"},
        {"username": "bob", "password": "short"},
        {"username": "x" * 51, "password": "long-enough"},
        {"username": 123, "password": "long-enough"},
        {"username": "a\x00b", "password": "long-enough"},
    ],
)
def test_register_rejects_bad_input(client, body):
    response = client.post("/register", json=body)
    assert response.status_code == 400
    assert response.json["error"]


def test_login_returns_token_that_verifies(client):
    client.post("/register", json=ALICE)
    token = client.post("/login", json=ALICE).json["token"]
    response = client.get("/verify", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json["username"] == "alice"


def test_login_rejects_wrong_password(client):
    client.post("/register", json=ALICE)
    response = client.post("/login", json={**ALICE, "password": "not-the-password"})
    assert response.status_code == 401


def test_login_rejects_unknown_user(client):
    assert client.post("/login", json=ALICE).status_code == 401


def test_verify_rejects_invalid_token(client):
    response = client.get("/verify", headers={"Authorization": "Bearer made-up"})
    assert response.status_code == 401


def test_metrics_count_requests(client):
    client.post("/login", json=ALICE)
    metrics = client.get("/metrics").text
    assert (
        'http_requests_total{endpoint="/login",method="POST",status="401"} 1.0'
        in metrics
    )
