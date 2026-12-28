import sqlite3
import time
from contextlib import closing
from pathlib import Path

from conftest import login, wait_job
from test_services import listen

from smartfiles.services import catalog, files


def test_ingestion(app, tmp_path, monkeypatch):
    index = tmp_path / "catalog.db"
    for name in ("INGEST", "FILES", "CATALOG"):
        monkeypatch.setenv(f"SMARTFILES_{name}_KEY", name * 10)
    monkeypatch.setenv("SMARTFILES_CATALOG_DB", str(index))
    monkeypatch.setenv("SMARTFILES_WATCH_MODE", "inventory")
    with listen(catalog()) as url:
        monkeypatch.setenv("SMARTFILES_CATALOG_URL", url)
        service = files({**app.config["TEST_CONFIG"], "WATCH_IDS": "1"})
        client = service.test_client()
        queue = service.extensions["ingestion"]
        runner = service.extensions["job_runner"]
        endpoint = "/internal/ingestion"

        def tick():
            return client.post(endpoint, headers={"X-Service-Key": "INGEST" * 10}).json["state"]

        def finish():
            assert tick() == "queued"
            job = wait_job(client, headers, queue.active[1])
            assert job["state"] == "completed"
            assert tick() == "completed"
            return job["scan_id"]

        try:
            assert client.post(endpoint).status_code == 401
            client.environ_base["HTTP_X_SERVICE_KEY"] = "FILES" * 10
            assert client.post(endpoint).status_code == 401
            headers = login(client)
            first = finish()
            queue.next_check = 0
            assert tick() == "unchanged"
            root = Path(app.config["ALLOWED_ROOTS"][0]) / "alice"
            item = root / "new.jpg"
            item.write_bytes(b"temporary")
            deadline = time.monotonic() + 6
            while 1 not in queue.due and time.monotonic() < deadline:
                time.sleep(0.05)
            assert 1 in queue.due
            queue.notify(1)
            assert tick() == "idle"
            time.sleep(3.3)
            assert finish() == first + 1
            with closing(sqlite3.connect(index)) as conn:
                import zlib

                assert b"new.jpg" in zlib.decompress(
                    conn.execute("SELECT payload FROM snapshots").fetchone()[0]
                )
            query = {"operation": "search", "kind": "image"}
            assert (
                client.post("/api/v1/libraries/1/selection", headers=headers, json=query).json[
                    "total"
                ]
                == 2
            )
            item.unlink()
            time.sleep(3.5)
            assert finish() == first + 2
            assert (
                client.post("/api/v1/libraries/1/selection", headers=headers, json=query).json[
                    "total"
                ]
                == 1
            )
            metrics = client.get("/metrics").data
            assert b'smartfiles_ingestion_total{result="completed"} 3.0' in metrics
            assert b"alice" not in metrics and b"new.jpg" not in metrics
        finally:
            queue.close()
            runner.shutdown()
