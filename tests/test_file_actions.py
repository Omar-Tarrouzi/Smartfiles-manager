from pathlib import Path

from conftest import login, run_scan


def library_root(app):
    return Path(app.config["ALLOWED_ROOTS"][0]) / "alice"


def prepare(client, headers, scan, operation, paths, **options):
    return client.post(
        f"/api/v1/scans/{scan['id']}/actions",
        headers=headers,
        json={"operation": operation, "paths": paths, **options},
    )


def execute(client, headers, plan, body=None):
    return client.post(
        f"/api/v1/actions/{plan['id']}/execute",
        headers=headers,
        json=body or {"confirm": True},
    )


def test_group_is_reviewed_copies_without_replacing_and_is_private(client, headers, app):
    root = library_root(app)
    scan = run_scan(client, headers).json
    bob = login(client, "bob")
    items = ["notes.TXT", "sub/photo.jpg"]
    assert prepare(client, bob, scan, "group", items, destination="Sélection").status_code == 404
    for name in ("../ailleurs", "C:/ailleurs", ".smartfiles_trash", "NUL.txt", "a:b"):
        assert prepare(client, headers, scan, "group", items, destination=name).status_code == 409
    plan = prepare(client, headers, scan, "group", items, destination="Sélection")
    assert plan.status_code == 201
    assert not (root / "Sélection").exists()
    assert execute(client, headers, plan.json, {"confirm": False}).status_code == 400
    assert execute(client, headers, plan.json, {"confirm": 1}).status_code == 400
    assert execute(client, bob, plan.json).status_code == 404
    outcome = execute(client, headers, plan.json)
    assert outcome.status_code == 200 and outcome.json["state"] == "completed", outcome.json
    for source in items:
        assert (root / source).read_bytes() == (root / "Sélection" / Path(source).name).read_bytes()
    assert execute(client, headers, plan.json).status_code == 409
    assert (
        prepare(client, headers, scan, "group", items, destination="SÉLECTION").status_code == 409
    )


def test_trash_restore_and_conflict_preserve_both_files(client, headers, app):
    root = library_root(app)
    scan = run_scan(client, headers).json
    original = root / "notes.TXT"
    plan = prepare(client, headers, scan, "delete", ["notes.TXT"]).json
    assert original.read_bytes() == b"abc"
    done = execute(client, headers, plan)
    assert done.status_code == 200 and done.json["items"][0]["status"] == "trashed", done.json
    assert not original.exists()
    assert run_scan(client, headers).json["total_files"] == 1
    restore_url = f"/api/v1/actions/{plan['id']}/restore"
    assert client.post(restore_url, headers=headers, json={}).status_code == 400
    original.write_bytes(b"replacement")
    blocked = client.post(restore_url, headers=headers, json={"confirm": True})
    assert blocked.json["items"][0]["status"] == "restore_blocked"
    assert original.read_bytes() == b"replacement"
    original.rename(root / "new-file.txt")
    restored = client.post(restore_url, headers=headers, json={"confirm": True})
    assert restored.json["state"] == "restored" and original.read_bytes() == b"abc"
    assert (root / "new-file.txt").read_bytes() == b"replacement"
    assert client.get("/api/v1/actions", headers=headers).json["items"][0]["state"] == "restored"


def test_changed_files_stop_whole_batch_before_any_move(client, headers, app):
    root = library_root(app)
    scan = run_scan(client, headers).json
    plan = prepare(client, headers, scan, "delete", ["notes.TXT", "sub/photo.jpg"]).json
    (root / "sub" / "photo.jpg").write_bytes(b"modified")
    result = execute(client, headers, plan)
    assert result.status_code == 409
    assert (root / "notes.TXT").exists() and (root / "sub" / "photo.jpg").exists()
    assert not (root / ".smartfiles_trash").exists()


def test_clean_exact_duplicates_keeps_one_and_ignores_equal_sizes(client, headers, app):
    root = library_root(app)
    (root / "actual-copy.txt").write_bytes(b"abc")
    (root / "same-size.txt").write_bytes(b"xyz")
    run_scan(client, headers)
    response = client.post(
        "/api/v1/libraries/1/selection",
        headers=headers,
        json={"operation": "clean", "kind": "doublon"},
    )
    assert response.status_code == 200
    assert response.json["total"] == 1
    item = response.json["items"][0]
    assert {item["path"], item["duplicate_of"]} == {"notes.TXT", "actual-copy.txt"}
