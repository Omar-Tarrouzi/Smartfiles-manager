"""Pages publiques sans données personnelles ; API métier séparée."""

from flask import Blueprint, jsonify, render_template

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    return render_template("index.html")


@bp.get("/health")
def health():
    return jsonify(status="ok", version="0.4.0")


@bp.post("/scan")
def legacy_scan():
    return jsonify(
        error="Cette route est retirée. Connectez-vous et sélectionnez une bibliothèque."
    ), 410
