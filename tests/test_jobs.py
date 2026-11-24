import json
import threading
from pathlib import Path

from conftest import login, run_scan, wait_job
from dotenv import dotenv_values

from smartfiles import create_app
from smartfiles import jobs as worker
from smartfiles.extensions import db
from smartfiles.models import Job
from smartfiles.scanner import analyze


def test_background_progress_busy_cancellation_and_retry(client, headers, app, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    original = worker.analyze

    def controlled(folder, max_files, *, checkpoint, max_entries):
        checkpoint(1, force=True)
        entered.set()
        assert release.wait(8)
        checkpoint(1, force=True)
        return original(folder, max_files, checkpoint=checkpoint, max_entries=max_entries)

    monkeypatch.setattr(worker, "analyze", controlled)
    try:
        response = client.post("/api/v1/libraries/1/jobs", json={}, headers=headers)
        assert response.status_code == 202  # La requête finit alors que le travail est bloqué.
        job_id = response.json["id"]
        assert entered.wait(5)
        progress = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json
        assert progress["state"] == "running" and progress["processed_files"] == 1
        assert client.post("/api/v1/libraries/1/jobs", json={}, headers=headers).status_code == 409
        bob = login(client, "bob")
        assert client.get("/api/v1/jobs", headers=bob).json["items"] == []
        for method, suffix in (("get", ""), ("post", "/cancel"), ("post", "/retry")):
            denied = getattr(client, method)(f"/api/v1/jobs/{job_id}{suffix}", json={}, headers=bob)
            assert denied.status_code == 404
        response = client.post(f"/api/v1/jobs/{job_id}/cancel", json={}, headers=headers)
        assert response.json["cancel_requested"]
    finally:
        release.set()
    job = wait_job(client, headers, job_id)
    assert job["state"] == "cancelled" and job["scan_id"] is None
    assert client.get("/api/v1/history", headers=headers).json["items"] == []
    app.extensions["job_runner"].future.result(timeout=5)
    monkeypatch.setattr(worker, "analyze", original)
    retry = client.post(f"/api/v1/jobs/{job_id}/retry", json={}, headers=headers)
    assert retry.status_code == 202 and retry.json["retry_of"] == job_id
    completed = wait_job(client, headers, retry.json["id"])
    assert completed["state"] == "completed" and completed["processed_files"] == 2
    assert (
        client.post(f"/api/v1/jobs/{completed['id']}/retry", json={}, headers=headers).status_code
        == 409
    )


def test_restart_marks_pending_jobs_and_requires_explicit_retry(client, headers, app):
    with app.app_context():
        db.session.add_all([Job(library_id=1, state="queued"), Job(library_id=1, state="running")])
        db.session.commit()
    # Créer l'application (comme le fait une migration) ne touche pas aux travaux.
    restarted = create_app(app.config["TEST_CONFIG"])
    try:
        with restarted.app_context():
            assert db.session.get(Job, 1).state == "queued"
        second = restarted.test_client()
        recovered = second.get("/api/v1/jobs", headers=headers)
        assert recovered.status_code == 200
        assert {j["state"] for j in recovered.json["items"]} == {"interrupted"}
        assert second.get("/api/v1/history", headers=headers).json["items"] == []
        # Un second worker ne peut ni reprendre ni interrompre celui qui possède le verrou.
        assert client.get("/api/v1/jobs", headers=headers).status_code == 503
        retry = second.post("/api/v1/jobs/1/retry", json={}, headers=headers)
        assert retry.status_code == 202
        assert wait_job(second, headers, retry.json["id"])["state"] == "completed"
    finally:
        restarted.extensions["job_runner"].shutdown()
        with restarted.app_context():
            db.session.remove()
            db.engine.dispose()


def test_failure_is_safe_and_does_not_block_later_work(client, headers, app, monkeypatch):
    original = worker.analyze

    def broken(*args, **kwargs):
        raise RuntimeError("C:/private/secret-file.txt")

    monkeypatch.setattr(worker, "analyze", broken)
    start = client.post("/api/v1/libraries/1/jobs", json={}, headers=headers)
    failed = wait_job(client, headers, start.json["id"])
    assert failed["state"] == "failed" and "private" not in failed["error"]
    assert failed["scan_id"] is None
    app.extensions["job_runner"].future.result(timeout=5)
    monkeypatch.setattr(worker, "analyze", original)
    assert run_scan(client, headers).json["total_files"] == 2


def test_timeout_is_visible(client, headers, app):
    app.config["JOB_TIMEOUT_SECONDS"] = 0.000001
    start = client.post("/api/v1/libraries/1/jobs", json={}, headers=headers)
    job = wait_job(client, headers, start.json["id"])
    assert job["state"] == "failed" and "Durée maximale" in job["error"]
    assert client.get("/api/v1/history", headers=headers).json["items"] == []


def test_tree_budget_bounds_empty_directories(tmp_path):
    for i in range(20):
        (tmp_path / str(i)).mkdir()
    counts = []
    report = analyze(tmp_path, checkpoint=counts.append, max_entries=5)
    assert report["truncated"] and report["total_files"] == 0
    assert len(counts) == 6


def test_local_root_add_preserves_secret(app, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("SMARTFILES_JWT_SECRET=test-preserved-value\n", encoding="utf-8")
    app.config["ENV_FILE"] = env_file
    real_folder = tmp_path / "mes vidéos"
    real_folder.mkdir()
    result = app.test_cli_runner().invoke(args=["root-add", "--path", str(real_folder)])
    assert result.exit_code == 0, result.output
    config = dotenv_values(env_file)
    assert config["SMARTFILES_JWT_SECRET"] == "test-preserved-value"
    assert str(real_folder) in json.loads(config["SMARTFILES_ALLOWED_ROOTS"])
    assert Path(app.config["ALLOWED_ROOTS"][0]).is_dir()
