from conftest import login

from smartfiles.extensions import db
from smartfiles.models import Job, Scan


def file(path, extension, kind, modified, size=128):
    return {
        "path": path,
        "extension": extension,
        "category": kind,
        "modified_at": modified + "T12:00:00+00:00",
        "size_bytes": size,
    }


def reports(app):
    old = file("archives.pptx", ".pptx", "presentation", "2022-01-01")
    fresh = file("atelier.ppt", ".ppt", "presentation", "2025-01-01")
    open_format = file("autre.odp", ".odp", "presentation", "2022-01-01")
    dog = file("VID_001.mp4", ".mp4", "video", "2025-01-01")
    replaced = file("VID_002.mp4", ".mp4", "video", "2025-01-01")
    with app.app_context():
        vision = Scan(
            library_id=1,
            duration_ms=1,
            report={
                "files": [dog, replaced],
                "truncated": False,
                "vision": {
                    "items": [
                        {
                            "path": item["path"],
                            "description": "Un chien brun.",
                            "tags": ["chiens"],
                            "frames": [
                                {"seconds": 0, "description": "Une plage", "tags": []},
                                {"seconds": 2, "description": "Un chien", "tags": []},
                            ],
                        }
                        for item in (dog, replaced)
                    ]
                },
            },
        )
        db.session.add(vision)
        db.session.flush()
        db.session.add(Job(library_id=1, state="completed", mode="vision", scan_id=vision.id))
        db.session.add(
            Scan(
                library_id=1,
                duration_ms=1,
                report={
                    "files": [old, fresh, open_format, dog, {**replaced, "size_bytes": 512}],
                    "truncated": False,
                },
            )
        )
        db.session.commit()


def test_guided_delete_previews_old_powerpoints_and_respects_library_access(client, headers, app):
    reports(app)
    endpoint = "/api/v1/libraries/1/selection"
    body = {"operation": "delete", "kind": "powerpoint", "before": "2024-01-01"}
    assert client.post(endpoint, json=body).status_code == 401
    assert client.post(endpoint, json=body, headers=login(client, "bob")).status_code == 404
    response = client.post(endpoint, json=body, headers=headers)
    assert response.status_code == 200
    result = response.json
    assert result["criteria"]["operation"] == "delete"
    assert result["total"] == 1
    assert [item["path"] for item in result["items"]] == ["archives.pptx"]
    assert (
        client.post(endpoint, json={**body, "before": "2024-02-31"}, headers=headers).status_code
        == 400
    )


def test_free_mode_reuses_matching_vision_and_keeps_explicit_operation(
    client,
    headers,
    app,
    monkeypatch,
):
    reports(app)
    monkeypatch.setattr(
        "smartfiles.selection.interpret",
        lambda *_: {
            "operation": "delete",
            "kind": "video",
            "keywords": "chiens",
        },
    )
    endpoint = "/api/v1/libraries/1/selection"
    response = client.post(
        endpoint,
        json={"prompt": "Mes vidéos de chiens", "operation": "group"},
        headers=headers,
    )
    assert response.status_code == 200
    result = response.json
    assert result["criteria"]["operation"] == "group"
    assert result["visual_matches"] == result["total"] == 1
    assert [(item["path"], item["timestamps"]) for item in result["items"]] == [
        ("VID_001.mp4", [2])
    ]


def test_ambiguous_requests_require_clarification_before_showing_candidates(
    client,
    headers,
    app,
    monkeypatch,
):
    reports(app)
    monkeypatch.setattr(
        "smartfiles.selection.interpret",
        lambda *_: {
            "operation": "delete",
            "kind": "powerpoint",
            "clarification": "Modifiés avant quelle date ?",
        },
    )
    response = client.post(
        "/api/v1/libraries/1/selection",
        json={"prompt": "Vieux PowerPoint"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json["needs_clarification"] and response.json["items"] == []


def test_semantic_suggestions_keep_exact_filters_and_never_expand_deletion(
    client,
    headers,
    app,
    monkeypatch,
):
    reports(app)
    monkeypatch.setattr(
        "smartfiles.selection.score",
        lambda _, observed: (
            ({"VID_001.mp4": (0.9, [2])}, "used") if observed else ({}, "no_descriptions")
        ),
    )
    url = "/api/v1/libraries/1/selection"
    query = {"semantic": True, "kind": "video", "keywords": "chiot"}
    result = client.post(url, json={**query, "operation": "group"}, headers=headers).json
    assert result["semantic_status"] == "used"
    assert [(x["path"], x["timestamps"], x["semantic_match"]) for x in result["items"]] == [
        ("VID_001.mp4", [2], True),
    ]
    assert (
        client.post(url, json={**query, "operation": "delete"}, headers=headers).json["total"] == 0
    )
    assert (
        client.post(
            url,
            json={**query, "operation": "search", "before": "2024-01-01"},
            headers=headers,
        ).json["total"]
        == 0
    )
