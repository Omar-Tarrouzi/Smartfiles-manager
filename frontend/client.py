"""Le frontend connaît HTTP ; il ne connaît ni SQLite, ni le secret JWT."""

import os
from urllib.parse import urlsplit

import requests


class ApiError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def call(path, *, token=None, method="GET", body=None):
    base = os.getenv("SMARTFILES_API_URL", "http://127.0.0.1:5000").rstrip("/")
    parsed = urlsplit(base)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.netloc
        or parsed.query
        or parsed.fragment
    ):
        raise ApiError("SMARTFILES_API_URL doit désigner l’API configurée par l’administrateur.")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = requests.request(
            method,
            base + "/api/v1" + path,
            json=body,
            headers=headers,
            timeout=(3, 10),
            allow_redirects=False,
        )
    except requests.RequestException as error:
        raise ApiError("API injoignable. Vérifiez que le serveur Flask est démarré.") from error
    try:
        data = response.json()
    except ValueError as error:
        raise ApiError("Réponse inattendue du serveur.", response.status_code) from error
    if not response.ok or 300 <= response.status_code < 400:
        message = (
            data.get("error", "La demande a échoué.")
            if isinstance(data, dict)
            else "La demande a échoué."
        )
        raise ApiError(message, response.status_code)
    if not isinstance(data, dict):
        raise ApiError("Réponse inattendue du serveur.")
    return data
