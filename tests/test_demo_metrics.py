"""The defence dashboard reports aggregates, even before any feedback exists."""

from types import SimpleNamespace

from scripts import demo_metrics


def test_service_routes_are_closed(monkeypatch):
    calls = []

    def get(endpoint, headers=None):
        calls.append(endpoint)
        return SimpleNamespace(text="smartfiles_request_seconds_count 4\n")

    monkeypatch.setattr(demo_metrics, "fetch", get)
    client = demo_metrics.app.test_client()
    assert client.get("/metrics/unknown").status_code == 404
    assert client.get("/metrics/gateway").status_code == 200
    assert calls == ["5000/metrics"]


def test_only_active_model_no_invented_brier(monkeypatch):
    version = "1" * 16

    def get(endpoint, headers=None):
        if endpoint == "8010/health":
            return SimpleNamespace(json=lambda: {"model_version": version})
        assert endpoint == "8010/evaluation"
        assert headers == {"X-API-Key": "integration-secret"}
        return SimpleNamespace(
            json=lambda: {
                "versions": [
                    {"model_version": "2" * 16, "predictions": 999, "reviewed": 1, "brier": 0.5},
                    {"model_version": version, "predictions": 23, "reviewed": 0, "brier": None},
                ]
            }
        )

    monkeypatch.setenv("SMARTFILES_RANKING_KEY", "integration-secret")
    monkeypatch.setattr(demo_metrics, "fetch", get)
    client = demo_metrics.app.test_client()
    result = client.get("/metrics/ranking")
    assert result.status_code == 200
    assert b"23\n" in result.data and b"999" not in result.data
    assert b"brier" not in result.data and b"integration-secret" not in result.data


def test_unavailable_service_reports_an_error(monkeypatch):
    def get(endpoint, headers=None):
        raise demo_metrics.requests.ConnectionError("internal information")

    monkeypatch.setattr(demo_metrics, "fetch", get)
    result = demo_metrics.app.test_client().get("/metrics/files")
    assert result.status_code == 503
    assert b"internal information" not in result.data
