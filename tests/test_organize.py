"""Cross-check spoken filters, virtual membership and physical moves."""

from pathlib import Path

import pytest
from conftest import login, run_scan

from smartfiles.group_plan import rule_plan

BASE = "/api/v1"
LIBRARY = BASE + "/libraries/1"


def test_language_and_named_destinations():
    pdf, images, videos = rule_plan(
        "Mets les PDF de moins de deux pages dans « Courts », les images de vêtements ou chaussures dans « Mode » et les vidéos avec une guitare dans « Musique »",
        None,
    )
    assert [g["destination"] for g in (pdf, images, videos)] == ["Courts", "Mode", "Musique"]
    assert pdf["criteria"]["max_pages"] == 1
    assert images["criteria"]["subjects"] == ["vetements", "chaussures"]
    assert videos["criteria"]["keywords"] == "guitare"


@pytest.mark.parametrize(
    ("prompt", "bounds"),
    [
        ("Range les PDF de 1 à 3 pages dans « Cours »", {"min_pages": 1, "max_pages": 3}),
        ("Regroupe les PDF entre 2 et 5 pages", {"min_pages": 2, "max_pages": 5}),
        ("Regroupe les PDF >= 4 pages", {"min_pages": 4}),
        ("Regroupe les PDF de 3 pages ou plus", {"min_pages": 3}),
        ("Mets les vidéos de plus de 10 Mo dans un dossier", {"min_bytes": 10485761}),
        ("Regroupe les images de moins de 1 Mo", {"max_bytes": 1048575}),
    ],
)
def test_bounds(prompt, bounds):
    (group,) = rule_plan(prompt, None)
    assert bounds.items() <= group["criteria"].items()


def test_guided_plan_validates_and_applies_all_rows(client, headers):
    run_scan(client, headers)

    def preview(rows):
        return client.post(LIBRARY + "/selection", headers=headers, json={"rules": rows})

    response = preview(
        [
            {"kind": "document", "max_bytes": 2, "destination": "Petits"},
            {"kind": "image", "destination": "Visuels"},
        ]
    )
    assert response.status_code == 200
    assert [g["total"] for g in response.json["groups"]] == [0, 1]
    for bad in (
        {"min_pages": 1},
        {"min_bytes": 10, "max_bytes": 5},
        {"max_bytes": False},
        {"operation": "delete"},
    ):
        assert preview([{"kind": "image", "destination": "X", **bad}]).status_code == 400


def test_virtual_groups_are_private_and_reversible(client, headers, app):
    root = Path(app.config["ALLOWED_ROOTS"][0]) / "alice"
    scan = run_scan(client, headers).json["id"]
    before = set(root.rglob("*"))
    groups = [{"paths": ["notes.TXT"], "destination": name} for name in ("Projet", "Cours")]
    plan = client.post(
        f"{BASE}/scans/{scan}/actions",
        headers=headers,
        json={"operation": "collection", "groups": groups},
    )
    assert plan.status_code == 201
    endpoint = f"{BASE}/actions/{plan.json['id']}"
    assert (
        client.post(endpoint + "/execute", headers=headers, json={"confirm": True}).status_code
        == 200
    )
    overview = LIBRARY + "/overview"
    assert client.get(overview, headers=login(client, "bob")).status_code == 404
    assert [c["paths"] for c in client.get(overview, headers=headers).json["collections"]] == [
        ["notes.TXT"]
    ] * 2
    assert (
        client.post(endpoint + "/restore", headers=headers, json={"confirm": True}).status_code
        == 200
    )
    assert not client.get(overview, headers=headers).json["collections"]
    assert set(root.rglob("*")) == before


def test_move_checks_whole_plan_and_restores(client, headers, app):
    root = Path(app.config["ALLOWED_ROOTS"][0]) / "alice"
    scan = run_scan(client, headers).json["id"]
    groups = [
        {"destination": "sub", "existing": True, "paths": ["notes.TXT"]},
        {"destination": "Photos", "paths": ["sub/photo.jpg"]},
    ]

    def prepare():
        return client.post(
            f"{BASE}/scans/{scan}/actions",
            headers=headers,
            json={"operation": "move", "groups": groups},
        )

    groups[1]["paths"].append("notes.TXT")
    assert prepare().status_code == 409
    groups[1]["paths"].pop()
    plan = prepare()
    assert plan.status_code == 201, plan.json
    endpoint = f"{BASE}/actions/{plan.json['id']}"
    (root / "sub/notes.TXT").write_bytes(b"protected")
    assert (
        client.post(endpoint + "/execute", headers=headers, json={"confirm": True}).status_code
        == 409
    )
    assert not (root / "Photos").exists()
    assert (root / "sub/notes.TXT").read_bytes() == b"protected"
    (root / "sub/notes.TXT").unlink()
    result = client.post(endpoint + "/execute", headers=headers, json={"confirm": True})
    assert result.json["state"] == "completed"
    assert (root / "Photos/photo.jpg").exists() and (root / "sub/notes.TXT").exists()
    assert (
        client.post(endpoint + "/restore", headers=headers, json={"confirm": True}).json["state"]
        == "restored"
    )
    assert (root / "sub/photo.jpg").exists() and (root / "notes.TXT").exists()


def test_automatic_categories_do_not_overlap(client, headers):
    run_scan(client, headers)
    response = client.post(
        LIBRARY + "/selection", headers=headers, json={"prompt": "Trie mes fichiers par type"}
    )
    assert response.status_code == 200
    assert {
        g["destination"]: [item["path"] for item in g["items"]] for g in response.json["groups"]
    } == {"Documents": ["notes.TXT"], "Images": ["sub/photo.jpg"]}


def test_large_inventory_roundtrip_preserves_old_json(app):
    import json

    from sqlalchemy import text

    from smartfiles.extensions import db
    from smartfiles.models import Scan

    report = {
        "files": [
            {"path": f"répertoire/long/exemple_{i}.jpg", "category": "image", "size_bytes": 512}
            for i in range(200)
        ]
    }
    with app.app_context():
        record = Scan(library_id=1, duration_ms=1, report=report)
        db.session.add(record)
        db.session.flush()
        sql = f"SELECT report FROM {Scan.__tablename__} WHERE id=:key"
        params = {"key": record.id}
        raw = db.session.execute(text(sql), params).scalar_one()
        assert len(raw) < len(json.dumps(report)) / 2
        db.session.expire_all()
        assert record.report == report
        db.session.execute(
            text(f"UPDATE {Scan.__tablename__} SET report=:report WHERE id=:key"),
            {**params, "report": json.dumps(report)},
        )
        db.session.expire_all()
        assert record.report == report
