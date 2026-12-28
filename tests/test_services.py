"""Real HTTP hops with temporary libraries, service keys and SQLite databases."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from threading import Thread

import requests
from conftest import login, run_scan
from werkzeug.serving import make_server

from smartfiles.services import catalog, files, gateway


@contextmanager
def listen(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        worker.join()
        server.server_close()


def test_services(app, tmp_path, monkeypatch):
    index = tmp_path / "catalog.sqlite3"
    monkeypatch.setenv("SMARTFILES_FILES_KEY", "f" * 40)
    monkeypatch.setenv("SMARTFILES_CATALOG_KEY", "c" * 40)
    monkeypatch.setenv("SMARTFILES_CATALOG_DB", str(index))
    endpoint = "/api/v1/libraries/1/selection"
    query = {"operation": "search", "kind": "image"}
    local = app.test_client()
    token = login(local)
    scan = run_scan(local, token).json
    # Release the single-worker lock before handing this test database to Files.
    app.extensions["job_runner"].shutdown()
    expected = local.post(endpoint, headers=token, json=query)
    assert expected.status_code == 200 and expected.json["total"] == 1, expected.json

    with listen(catalog()) as url:
        monkeypatch.setenv("SMARTFILES_CATALOG_URL", url)
        assert requests.post(url + "/libraries/1/unknown/search", json={}).status_code == 401
        service = files(app.config["TEST_CONFIG"])
        with listen(service) as address:
            monkeypatch.setenv("SMARTFILES_FILES_URL", address)
            assert requests.get(address + "/api/v1/libraries", headers=token).status_code == 401
            client = gateway().test_client()
            headers = login(client)
            assert (
                client.post(endpoint, headers=login(client, "bob"), json=query).status_code == 404
            )
            preview = client.get(f"/api/v1/scans/{scan['id']}/file?path=notes.TXT", headers=headers)
            assert preview.data == b"abc"
            for attempt in range(3):
                result = client.post(endpoint, headers=headers, json=query)
                assert result.json == expected.json
                assert result.headers["X-Request-ID"]
                with closing(sqlite3.connect(index)) as conn, conn:
                    assert conn.execute("SELECT count(*) FROM snapshots").fetchone() == (1,)
                    import zlib

                    payload = zlib.decompress(
                        conn.execute("SELECT payload FROM snapshots").fetchone()[0]
                    )
                    assert b'"folder"' not in payload
                    if attempt == 1:
                        conn.execute("DELETE FROM snapshots")
            root = Path(app.config["ALLOWED_ROOTS"][0]) / "alice"
            for operation in ("group", "delete"):
                options = {"destination": "Copies"} if operation == "group" else {}
                plan = client.post(
                    f"/api/v1/scans/{scan['id']}/actions",
                    headers=headers,
                    json={"operation": operation, "paths": ["notes.TXT"], **options},
                )
                assert plan.status_code == 201, plan.json
                action = f"/api/v1/actions/{plan.json['id']}"
                assert (
                    client.post(
                        action + "/execute", headers=headers, json={"confirm": True}
                    ).status_code
                    == 200
                )
                if operation == "delete":
                    assert not (root / "notes.TXT").exists()
                    assert (
                        client.post(
                            action + "/restore", headers=headers, json={"confirm": True}
                        ).status_code
                        == 200
                    )
                assert (root / "notes.TXT").read_bytes() == (root / "Copies/notes.TXT").read_bytes()
            updated = run_scan(client, headers).json
            duplicates = client.post(
                endpoint, headers=headers, json={"operation": "clean", "kind": "doublon"}
            )
            assert duplicates.json["scan_id"] == updated["id"]
            assert duplicates.json["total"] == 1
            service.config["CATALOG_URL"] = "http://127.0.0.1:0"
            assert client.post(endpoint, headers=headers, json=query).status_code == 503
            assert client.get("/api/v1/libraries", headers=headers).status_code == 200
        service.extensions["job_runner"].shutdown()
        assert client.get("/api/v1/libraries", headers=headers).status_code == 503
