from datetime import timedelta

import pytest
from conftest import login, run_scan
from flask_jwt_extended import create_access_token
from flask_migrate import upgrade

from smartfiles import create_app
from smartfiles.extensions import db
from smartfiles.models import Scan


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/v1/libraries"),
        ("get", "/api/v1/jobs"),
        ("get", "/api/v1/jobs/1"),
        ("post", "/api/v1/jobs/1/cancel"),
        ("post", "/api/v1/jobs/1/retry"),
        ("post", "/api/v1/libraries/1/jobs"),
        ("get", "/api/v1/history"),
        ("get", "/api/v1/scans/1"),
        ("post", "/api/v1/libraries/1/scans"),
        ("get", "/api/v1/auth/me"),
        ("post", "/api/v1/auth/logout"),
    ],
)
def test_requires_authentication(client, method, path):
    assert getattr(client, method)(path).status_code == 401


@pytest.mark.parametrize(
    "payload", [[], {}, {"username": 42, "password": "x"}, {"username": "alice", "password": ["x"]}]
)
def test_malformed_login(client, payload):
    assert client.post("/api/v1/auth/login", json=payload).status_code == 400


def test_wrong_credentials_and_invalid_token(client):
    errors = []
    for username in ("alice", "unknown"):
        response = client.post(
            "/api/v1/auth/login", json={"username": username, "password": "wrong"}
        )
        assert response.status_code == 401
        errors.append(response.json)
    assert errors[0] == errors[1]
    assert (
        client.get("/api/v1/libraries", headers={"Authorization": "Bearer broken"}).status_code
        == 401
    )


def test_owner_isolation(client, headers):
    bob = login(client, "bob")
    assert client.get("/api/v1/libraries", headers=headers).json == {
        "items": [{"id": 1, "name": "alice"}]
    }
    assert client.get("/api/v1/libraries", headers=bob).json == {
        "items": [{"id": 2, "name": "bob"}]
    }
    scan = run_scan(client, headers).json
    assert client.get(f"/api/v1/scans/{scan['id']}", headers=bob).status_code == 404
    assert client.post("/api/v1/libraries/1/scans", json={}, headers=bob).status_code == 404
    assert client.get("/api/v1/history", headers=bob).json["items"] == []
    assert len(client.get("/api/v1/history", headers=headers).json["items"]) == 1
    assert client.get("/api/v1/auth/me", headers=bob).json["username"] == "bob"


def test_expiration(client, app):
    with app.app_context():
        token = create_access_token(identity="1", expires_delta=timedelta(seconds=-1))
    assert (
        client.get("/api/v1/history", headers={"Authorization": "Bearer " + token}).status_code
        == 401
    )


def test_history_and_logout_survive_restart(client, headers, app):
    scan = run_scan(client, headers).json
    assert client.post("/api/v1/auth/logout", json={}, headers=headers).status_code == 200
    assert client.get("/api/v1/libraries", headers=headers).status_code == 401
    restarted = create_app(app.config["TEST_CONFIG"])
    second = restarted.test_client()
    with restarted.app_context():
        # Rejouer la migration ne doit pas effacer les données.
        upgrade()
    assert second.get("/api/v1/libraries", headers=headers).status_code == 401
    fresh = login(second)
    result = second.get(f"/api/v1/scans/{scan['id']}", headers=fresh)
    assert result.status_code == 200 and result.json["report"]["total_files"] == 2
    with restarted.app_context():
        db.session.remove()
        db.engine.dispose()


def test_history_pagination(client, headers, app):
    report = {"total_files": 0, "total_size_bytes": 0, "truncated": False, "warnings": []}
    with app.app_context():
        db.session.add_all(Scan(library_id=1, duration_ms=0, report=report) for _ in range(21))
        db.session.commit()
    first = client.get("/api/v1/history", headers=headers).json
    second = client.get("/api/v1/history?page=2", headers=headers).json
    assert len(first["items"]) == 20 and first["has_next"]
    assert len(second["items"]) == 1 and not second["has_next"]
    assert first["items"][0]["id"] > second["items"][0]["id"]
    assert client.get("/api/v1/history?page=abc", headers=headers).status_code == 400
    assert client.get("/api/v1/history?page=0", headers=headers).status_code == 400


def test_request_size_and_private_cache(client, headers):
    response = client.post("/api/v1/auth/login", json={"username": "a" * 20000})
    assert response.status_code == 413 and response.is_json
    assert client.get("/api/v1/libraries", headers=headers).headers["Cache-Control"] == "no-store"
