"""Connexion par jeton Bearer limité dans le temps et révocable."""

import re
import secrets
import time

from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, current_user, get_jwt, jwt_required
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, jwt
from .models import RevokedToken, User

bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")
# Effectuer aussi un calcul de hachage pour un utilisateur inexistant.
_DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))


def normalize_username(value):
    if not isinstance(value, str):
        raise TypeError("Identifiant invalide.")
    value = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,39}", value):
        raise ValueError("Identifiant : 3 à 40 caractères (lettres, chiffres, _, . ou -).")
    return value


@bp.post("/login")
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Un objet JSON est requis."), 400
    try:
        username = normalize_username(data.get("username"))
    except (TypeError, ValueError) as error:
        return jsonify(error=str(error)), 400
    password = data.get("password")
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        return jsonify(error="Mot de passe invalide."), 400
    user = db.session.scalar(db.select(User).where(User.username == username))
    valid = check_password_hash(user.password_hash if user else _DUMMY_HASH, password)
    if not user or not valid:
        return jsonify(error="Identifiants incorrects."), 401
    return jsonify(
        access_token=create_access_token(identity=str(user.id)),
        user={"id": user.id, "username": user.username},
    )


@bp.get("/me")
@jwt_required()
def me():
    return jsonify(id=current_user.id, username=current_user.username)


@bp.post("/logout")
@jwt_required()
def logout():
    token = get_jwt()
    # Les jetons expirés n'ont plus besoin d'une entrée de révocation.
    db.session.execute(db.delete(RevokedToken).where(RevokedToken.expires_at < int(time.time())))
    db.session.merge(RevokedToken(jti=token["jti"], expires_at=token["exp"]))
    db.session.commit()
    return jsonify(message="Déconnexion effectuée.")


@jwt.token_in_blocklist_loader
def token_is_revoked(_header, payload):
    return db.session.get(RevokedToken, payload["jti"]) is not None


@jwt.user_lookup_loader
def lookup_user(_header, payload):
    try:
        return db.session.get(User, int(payload["sub"]))
    except (ValueError, TypeError):
        return None


@jwt.unauthorized_loader
def missing_token(_reason):
    return jsonify(error="Connexion requise."), 401


@jwt.invalid_token_loader
def invalid_token(_reason):
    return jsonify(error="Jeton invalide. Reconnectez-vous."), 401


@jwt.expired_token_loader
def expired_token(_header, _payload):
    return jsonify(error="Session expirée. Reconnectez-vous."), 401


@jwt.revoked_token_loader
def revoked_token(_header, _payload):
    return jsonify(error="Session révoquée. Reconnectez-vous."), 401


@jwt.user_lookup_error_loader
def missing_user(_header, _payload):
    return jsonify(error="Compte indisponible."), 401
