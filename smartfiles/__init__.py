"""Fabrique Flask : configuration, extensions, routes et commandes."""

import json
import math
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from smartfiles_ai.ollama import DEFAULT_MODEL
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from .extensions import db, jwt, migrate

PROJECT = Path(__file__).resolve().parent.parent


def create_app(test_config=None):
    load_dotenv(PROJECT / ".env")
    instance = Path(os.getenv("SMARTFILES_INSTANCE_PATH", str(PROJECT / "instance"))).resolve()
    app = Flask(__name__, instance_path=str(instance))
    roots = json.loads(os.getenv("SMARTFILES_ALLOWED_ROOTS", "[]"))
    if not isinstance(roots, list) or any(not isinstance(p, str) for p in roots):
        raise ValueError("SMARTFILES_ALLOWED_ROOTS doit être une liste JSON de chemins.")

    def media_tool(name):
        executable = f"{name}.exe" if os.name == "nt" else name
        portable = instance / "tools" / executable
        return os.getenv(f"SMARTFILES_{name.upper()}") or (
            str(portable) if portable.is_file() else name
        )

    app.config.from_mapping(
        ALLOWED_ROOTS=roots or [str(PROJECT / "demo")],
        MAX_FILES=int(os.getenv("SMARTFILES_MAX_FILES", "10000")),
        MAX_ENTRIES=int(os.getenv("SMARTFILES_MAX_ENTRIES", "100000")),
        JOB_TIMEOUT_SECONDS=float(os.getenv("SMARTFILES_JOB_TIMEOUT_SECONDS", "120")),
        VISION_TIMEOUT_SECONDS=float(os.getenv("SMARTFILES_VISION_TIMEOUT_SECONDS", "360")),
        OLLAMA_MODEL=os.getenv("SMARTFILES_OLLAMA_MODEL", DEFAULT_MODEL),
        FFMPEG=media_tool("ffmpeg"),
        FFPROBE=media_tool("ffprobe"),
        MAX_CONTENT_LENGTH=16 * 1024,
        SQLALCHEMY_DATABASE_URI=os.getenv(
            "SMARTFILES_DATABASE_URL", "sqlite:///smartfiles.sqlite3"
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY=os.getenv("SMARTFILES_JWT_SECRET", ""),
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=30),
        JWT_TOKEN_LOCATION=["headers"],
        TRUSTED_HOSTS=json.loads(
            os.getenv("SMARTFILES_TRUSTED_HOSTS", '["localhost", "127.0.0.1", "[::1]"]')
        ),
    )
    if test_config:
        app.config.update(test_config)
    if not app.testing:
        app.config["RANKING_URL"] = os.getenv("SMARTFILES_RANKING_URL")
        app.config["RANKING_KEY"] = os.getenv("SMARTFILES_RANKING_KEY")
    secret = app.config["JWT_SECRET_KEY"]
    if not isinstance(secret, str) or len(secret) < 32:
        raise ValueError("Initialisez le secret local : uv run python scripts/init_local.py")
    if app.config["MAX_FILES"] < 1:
        raise ValueError("MAX_FILES doit être positif.")
    if app.config["MAX_ENTRIES"] < 1 or app.config["JOB_TIMEOUT_SECONDS"] <= 0:
        raise ValueError("Les limites de traitement doivent être positives.")
    if (
        not math.isfinite(app.config["VISION_TIMEOUT_SECONDS"])
        or app.config["VISION_TIMEOUT_SECONDS"] <= 0
    ):
        raise ValueError("La durée maximale de l’analyse visuelle doit être positive et finie.")
    # Pas de création de tables ici : les migrations pilotent le schéma.
    if not app.testing:
        instance.mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    migrate.init_app(app, db, directory=str(PROJECT / "migrations"))
    jwt.init_app(app)
    from . import api, auth, routes
    from .cli import register_commands

    app.register_blueprint(routes.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(api.bp)
    register_commands(app)
    from .jobs import JobRunner

    # Aucun accès aux tâches ici : une commande de migration ne doit pas les interrompre.
    app.extensions["job_runner"] = JobRunner(app)

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.name), error.code

    @app.errorhandler(SQLAlchemyError)
    def database_error(_error):
        db.session.rollback()
        # Ne pas journaliser de paramètres SQL pouvant contenir des données privées.
        app.logger.error("Database operation failed; check migrations and local database access.")
        return jsonify(error="Base indisponible. Vérifiez les migrations et réessayez."), 503

    @app.after_request
    def protect_response(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    return app
