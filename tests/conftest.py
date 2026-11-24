import time
from pathlib import Path

import pytest
from flask_migrate import upgrade

from smartfiles import create_app
from smartfiles.extensions import db
from smartfiles.models import Library, User

PASSWORD = "test-only-password-42"


@pytest.fixture
def app(tmp_path):
    root = tmp_path / "allowed"
    root.mkdir()
    alice_root = root / "alice"
    bob_root = root / "bob"
    alice_root.mkdir()
    bob_root.mkdir()
    (alice_root / "notes.TXT").write_text("abc", encoding="utf-8")
    (alice_root / "sub").mkdir()
    (alice_root / "sub" / "photo.jpg").write_bytes(b"12345")
    (alice_root / ".env").write_text("secret", encoding="utf-8")
    (alice_root / ".git").mkdir()
    (alice_root / ".git" / "config").write_text("secret", encoding="utf-8")
    (bob_root / "private.txt").write_text("Bob only", encoding="utf-8")
    config = {
        "TESTING": True,
        "ALLOWED_ROOTS": [str(root)],
        "SQLALCHEMY_DATABASE_URI": "sqlite:///" + (tmp_path / "test.sqlite3").as_posix(),
        "JWT_SECRET_KEY": "test-only-secret-with-at-least-32-characters",
    }
    app = create_app(config)
    app.config["TEST_CONFIG"] = config
    with app.app_context():
        # Tester les migrations réelles, pas uniquement db.create_all().
        upgrade(directory=str(Path(__file__).resolve().parents[1] / "migrations"))
        for username, folder in (("alice", alice_root), ("bob", bob_root)):
            user = User(username=username)
            user.set_password(PASSWORD)
            db.session.add(user)
            db.session.flush()
            db.session.add(Library(owner_id=user.id, name=username, root_path=str(folder)))
        db.session.commit()
    yield app
    app.extensions["job_runner"].shutdown()
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username="alice"):
    response = client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json["access_token"]}


@pytest.fixture
def headers(client):
    return login(client)


def wait_job(client, headers, job_id):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
        assert response.status_code == 200, response.json
        if response.json["state"] not in ("queued", "running"):
            return response.json
        time.sleep(0.02)
    raise AssertionError("The background job did not finish")


def run_scan(client, headers, library_id=1):
    response = client.post(f"/api/v1/libraries/{library_id}/jobs", json={}, headers=headers)
    assert response.status_code == 202, response.json
    assert response.headers["Location"].endswith(str(response.json["id"]))
    job = wait_job(client, headers, response.json["id"])
    assert job["state"] == "completed", job
    return client.get(f"/api/v1/scans/{job['scan_id']}", headers=headers)
