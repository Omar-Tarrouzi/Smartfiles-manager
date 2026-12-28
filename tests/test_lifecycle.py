import json
from pathlib import Path

import pytest
from conftest import login, run_scan


def test_reversible_registry(tmp_path, monkeypatch):
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "true")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", (tmp_path / "runs").as_uri())
    pytest.importorskip("mlflow")
    from scripts.registry import NAME, activate, client_for, register

    client = client_for(tmp_path)
    path = Path(__file__).parent / "fixtures/lab_model.json"
    initial = register(tmp_path, client, path)
    activate(tmp_path, client, initial)
    second = tmp_path / "candidate.json"
    second.write_text(json.dumps({**json.loads(path.read_bytes()), "intercept": 0.0}))
    version = register(tmp_path, client, second)
    activate(tmp_path, client, version)
    assert (tmp_path / "reranker.json").read_bytes() == second.read_bytes()
    activate(tmp_path, client, client.get_model_version_by_alias(NAME, "previous").version)
    assert (tmp_path / "reranker.json").read_bytes() == path.read_bytes()


def test_feedback_bound_to_owner_and_prediction(app, client, headers, monkeypatch):
    run_scan(client, headers)
    app.config.update(RANKING_URL="http://ranking", RANKING_KEY="test")

    def preview(*args, **kwargs):
        return {
            "items": [{"path": "notes.TXT"}],
            "ranking": {"status": "shadow", "request_id": "a" * 32},
        }

    monkeypatch.setattr("smartfiles.selection.preview", preview)
    url = "/api/v1/libraries/1/"
    result = client.post(
        url + "selection", headers=headers, json={"operation": "search", "kind": "document"}
    )
    review = {"receipt": result.json["ranking"]["receipt"], "position": 0, "relevant": True}
    assert (
        client.post(url + "feedback", headers=login(client, "bob"), json=review).status_code == 404
    )
    assert (
        client.post(
            url + "feedback", headers=headers, json={**review, "receipt": "invalid"}
        ).status_code
        == 403
    )
    assert (
        client.post(url + "feedback", headers=headers, json={**review, "position": 1}).status_code
        == 400
    )

    def post(session, endpoint, **kwargs):
        assert kwargs["json"] == {"request_id": "a" * 32, "position": 0, "relevant": True}
        return type("Saved", (), {"status_code": 200})()

    monkeypatch.setattr("requests.Session.post", post)
    assert client.post(url + "feedback", headers=headers, json=review).json == {"saved": True}
