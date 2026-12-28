"""Local read-only metrics for Windows services. Never export paths or credentials."""

import os
import re
from pathlib import Path

import requests
from dotenv import load_dotenv
from flask import Flask, Response, abort

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
app = Flask(__name__, static_folder=None)
app.config["TRUSTED_HOSTS"] = ["127.0.0.1", "localhost", "host.docker.internal"]
ENDPOINTS = {
    "gateway": "5000/metrics",
    "files": "8030/metrics",
    "catalog": "8020/metrics",
    "studio": "8502/_stcore/health",
    "ranking": "8010/health",
}


def fetch(endpoint, headers=None):
    with requests.Session() as session:
        session.trust_env = False
        response = session.get(
            "http://127.0.0.1:" + endpoint, timeout=(1, 3), headers=headers, allow_redirects=False
        )
    if response.status_code != 200:
        raise ValueError("Source indisponible")
    return response


def ranking_metrics(health):
    version = health["model_version"]
    if not re.fullmatch("[a-f0-9]{16}", version):
        raise ValueError("Version invalide")
    rows = fetch("8010/evaluation", {"X-API-Key": os.environ["SMARTFILES_RANKING_KEY"]}).json()[
        "versions"
    ]
    current = next((item for item in rows if item["model_version"] == version), None)
    key = 'version="' + version + '"'
    metrics = [
        f"smartfiles_model{{{key}}} 1",
        f"smartfiles_predictions{{{key}}} {int(current['predictions']) if current else 0}",
        f"smartfiles_reviews{{{key}}} {int(current['reviewed']) if current else 0}",
    ]
    if current and current["brier"] is not None:
        metrics.append(f"smartfiles_brier{{{key}}} {float(current['brier'])}")
    return "\n".join(metrics) + "\n"


@app.get("/metrics/<service>")
def collect(service):
    if service not in ENDPOINTS:
        abort(404)
    try:
        response = fetch(ENDPOINTS[service])
        if service == "ranking":
            payload = ranking_metrics(response.json())
        elif service == "studio":
            if response.text.strip() != "ok":
                abort(503)
            payload = "smartfiles_studio_ready 1\n"
        else:
            payload = response.text
            if "smartfiles_request_seconds" not in payload:
                abort(503)
    except (requests.RequestException, ValueError, KeyError, TypeError):
        abort(503)
    return Response(payload, content_type="text/plain; version=0.0.4; charset=utf-8")
