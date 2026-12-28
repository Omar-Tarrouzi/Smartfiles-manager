"""Private HTTP boundaries for the three Waitress processes."""

import hashlib
import hmac
import json
import os
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import requests
from dotenv import load_dotenv
from flask import Flask, Response, current_app, g, jsonify, request
from werkzeug.exceptions import HTTPException

from . import PROJECT, create_app
from .catalog import search
from .metrics import instrument


def secret(name):
    value = os.environ.get("SMARTFILES_" + name + "_KEY", "")
    if len(value) < 32 or not value.isascii():
        raise ValueError("Configure the internal keys with scripts/init_local.py")
    return value


def protect(app, key):
    instrument(app)

    @app.before_request
    def authorize():
        supplied = request.headers.get("X-Service-Key", "")
        expected = app.config.get("INGEST_KEY") if request.endpoint == "ingestion" else key
        if request.path not in ("/health", "/metrics") and (
            not expected or not hmac.compare_digest(supplied.encode(), expected.encode())
        ):
            return jsonify(error="Accès interne refusé."), 401
        g.trace = request.headers.get("X-Request-ID") or uuid4().hex

    @app.after_request
    def trace(response):
        response.headers["X-Request-ID"] = getattr(g, "trace", "")
        return response


def call(url, key, **kwargs):
    with requests.Session() as session:
        session.trust_env = False
        headers = kwargs.pop("headers", {})
        headers.update({"X-Service-Key": key, "X-Request-ID": g.trace})
        return session.request(
            url=url, headers=headers, allow_redirects=False, timeout=(3, 180), **kwargs
        )


def gateway():
    load_dotenv(PROJECT / ".env")
    key = secret("FILES")
    url = os.getenv("SMARTFILES_FILES_URL", "http://127.0.0.1:8030").rstrip("/")
    app = Flask("smartfiles")
    instrument(app)
    app.config.update(
        MAX_CONTENT_LENGTH=16384, TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]", "smartfiles"]
    )
    from .routes import bp

    app.register_blueprint(bp)

    @app.errorhandler(HTTPException)
    def error(exc):
        return jsonify(error=exc.name), exc.code

    @app.after_request
    def secure(response):
        response.headers["X-Request-ID"] = getattr(g, "trace", uuid4().hex)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.route("/api/v1/<path:resource>", methods=["GET", "POST"])
    def forward(resource):
        g.trace = uuid4().hex
        if not all(
            part.isascii() and part.replace("-", "").isalnum() for part in resource.split("/")
        ):
            return jsonify(error="Route inconnue."), 404
        headers = {
            k: request.headers[k] for k in ("Authorization", "Content-Type") if k in request.headers
        }
        try:
            upstream = call(
                url + "/api/v1/" + resource,
                key,
                method=request.method,
                params=list(request.args.items(multi=True)),
                headers=headers,
                data=request.get_data(),
            )
        except requests.RequestException:
            return jsonify(
                error="Service Fichiers indisponible. Vérifiez l’historique avant de réessayer."
            ), 503
        allowed = (
            "Content-Type",
            "Content-Disposition",
            "Location",
            "Retry-After",
            "WWW-Authenticate",
        )
        return Response(
            upstream.content,
            status=upstream.status_code,
            headers={k: upstream.headers[k] for k in allowed if k in upstream.headers},
        )

    return app


def files(config=None):
    app = create_app(config)
    protect(app, secret("FILES"))
    app.config.update(
        CATALOG_URL=os.getenv("SMARTFILES_CATALOG_URL", "http://127.0.0.1:8020").rstrip("/"),
        CATALOG_KEY=secret("CATALOG"),
    )
    watch = app.config.get(
        "WATCH_IDS", os.getenv("SMARTFILES_WATCH_IDS", "") if not app.testing else ""
    )
    if watch:
        from .ingestion import register

        app.config["INGEST_KEY"] = secret("INGEST")
        register(
            app,
            {int(item) for item in watch.split(",")},
            os.getenv("SMARTFILES_WATCH_MODE", "inventory"),
        )
    return app


def encode(snapshot):
    return json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()


def remote_search(snapshot, body):
    url = current_app.config["CATALOG_URL"]
    key = current_app.config["CATALOG_KEY"]
    data = encode(snapshot)
    version = hashlib.sha256(data).hexdigest()
    endpoint = f"{url}/libraries/{snapshot['library_id']}/{version}"
    try:
        result = call(endpoint + "/search", key, method="POST", json=body)
        if result.status_code == 404:
            index = call(
                endpoint, key, method="PUT", data=data, headers={"Content-Type": "application/json"}
            )
            if index.status_code != 204:
                raise ValueError
            result = call(endpoint + "/search", key, method="POST", json=body)
        if result.status_code in (200, 202, 400, 503):
            payload = result.json()
            if isinstance(payload, dict) and (
                result.status_code != 202 or isinstance(payload.get("duplicate_check"), dict)
            ):
                return current_app.make_response((jsonify(payload), result.status_code))
    except (requests.RequestException, ValueError):
        pass
    return current_app.make_response(
        (jsonify(error="Catalogue indisponible. Réessayez la recherche."), 503)
    )


def catalog():
    load_dotenv(PROJECT / ".env")
    app = Flask("catalog", static_folder=None)
    protect(app, secret("CATALOG"))
    app.config.update(
        MAX_CONTENT_LENGTH=64 * 1024 * 1024,
        RANKING_URL=os.getenv("SMARTFILES_RANKING_URL"),
        RANKING_KEY=os.getenv("SMARTFILES_RANKING_KEY"),
    )
    path = Path(os.getenv("SMARTFILES_CATALOG_DB", PROJECT / "instance/catalog/index.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS snapshots (library INTEGER PRIMARY KEY, version TEXT NOT NULL, payload BLOB NOT NULL)"
        )

    @app.get("/health")
    def health():
        return jsonify(status="ok", service="catalog")

    @app.put("/libraries/<int:library>/<version>")
    def index(library, version):
        payload = request.get_data()
        snapshot = request.get_json(silent=True)
        if (
            hashlib.sha256(payload).hexdigest() != version
            or not isinstance(snapshot, dict)
            or snapshot.get("library_id") != library
            or not {"scan_id", "inventory_at", "library_name", "report"} <= snapshot.keys()
            or not isinstance(snapshot["report"], dict)
            or not isinstance(snapshot["report"].get("files"), list)
        ):
            return jsonify(error="Inventaire invalide."), 400
        with closing(sqlite3.connect(path)) as conn, conn:
            conn.execute(
                "INSERT OR REPLACE INTO snapshots VALUES (?,?,?)",
                (library, version, zlib.compress(payload, level=3)),
            )
        return "", 204

    @app.post("/libraries/<int:library>/<version>/search")
    def query(library, version):
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="Requête invalide."), 400
        with closing(sqlite3.connect(path)) as conn:
            row = conn.execute(
                "SELECT payload FROM snapshots WHERE library=? AND version=?", (library, version)
            ).fetchone()
        if row is None:
            return jsonify(error="Version absente."), 404
        payload = row[0]
        if payload.startswith(b"x"):
            payload = zlib.decompress(payload)
        return search(json.loads(payload), body)

    return app
