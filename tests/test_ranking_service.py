import json
import math
import sqlite3
from contextlib import closing

import pytest
import requests

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from ranking_service.main import create_app
from smartfiles.ranking import observe
from smartfiles.semantic import MODEL

ROW = {"semantic": 0.8, "name_overlap": 0.0, "description_overlap": 1.0, "tag_overlap": 0.5}


def test_rank_contract_and_logging(tmp_path, monkeypatch):
    model = tmp_path / "model.json"
    model.write_text(
        json.dumps(
            {
                "features": list(ROW),
                "weights": [1, 0, 1, 0],
                "intercept": -1,
                "threshold": 0.59,
                "embedding": MODEL,
            }
        )
    )
    database = tmp_path / "scores.db"
    monkeypatch.setenv("RANKING_MODEL", str(model))
    monkeypatch.setenv("RANKING_DB", str(database))
    monkeypatch.setenv("SMARTFILES_RANKING_KEY", "a" * 32)
    client = TestClient(create_app())
    body = {"embedding": MODEL, "candidates": [ROW]}
    assert client.post("/rank", json=body).status_code == 401
    headers = {"X-API-Key": "a" * 32}
    assert (
        client.post(
            "/rank", headers=headers, json={**body, "candidates": [{**ROW, "path": "test"}]}
        ).status_code
        == 422
    )
    result = client.post("/rank", headers=headers, json=body).json()
    assert result["scores"][0] == pytest.approx(1 / (1 + math.exp(-0.8)))
    review = {"request_id": result["request_id"], "position": 0, "relevant": True}
    assert client.post("/feedback", json=review).status_code == 401
    assert (
        client.post("/feedback", headers=headers, json={**review, "position": 1}).status_code == 404
    )
    for relevant in [False, True]:
        assert (
            client.post(
                "/feedback", headers=headers, json={**review, "relevant": relevant}
            ).status_code
            == 200
        )
    summary = client.get("/evaluation", headers=headers).json()["versions"][0]
    assert summary["reviewed"] == 1
    assert summary["brier"] == pytest.approx((1 - result["scores"][0]) ** 2)
    with closing(sqlite3.connect(database)) as conn:
        assert conn.execute("SELECT request_id,model_version FROM predictions").fetchall() == [
            (result["request_id"], result["model_version"])
        ]


def test_down_service(monkeypatch):
    def offline(*args, **kwargs):
        raise requests.Timeout

    monkeypatch.setattr(requests.Session, "post", offline)
    assert observe("http://localhost", "key", [ROW]) == {"status": "fallback"}


def test_shadow_preserves_candidates_when_service_offline(monkeypatch):
    from smartfiles.selection import preview, validate

    def scores(query, observations, *, similarities=None):
        if similarities is not None:
            similarities["clip.mp4"] = 0.83
        return {"clip.mp4": (0.83, [1])}, "used"

    monkeypatch.setattr("smartfiles.selection.score", scores)
    report = {
        "truncated": False,
        "files": [
            {"path": "clip.mp4", "category": "video", "size_bytes": 10, "modified_at": "2026-01-01"}
        ],
    }
    criteria = validate({"operation": "group", "kind": "video", "keywords": "guitare"})
    expected = preview(report, report, criteria, semantic=True)
    actual = preview(
        report,
        report,
        criteria,
        semantic=True,
        ranking={"RANKING_URL": "http://127.0.0.1:1", "RANKING_KEY": "a" * 32},
    )
    assert actual.pop("ranking") == {"status": "fallback"}
    assert actual == expected
    assert actual["items"][0]["semantic_match"] is True
