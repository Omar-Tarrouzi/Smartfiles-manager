"""Créer un secret local sans écraser une configuration existante."""

import secrets
from pathlib import Path

from dotenv import dotenv_values


def main():
    project = Path(__file__).resolve().parent.parent
    path = project / ".env"
    values = dotenv_values(path) if path.exists() else {}
    for name in (
        "SMARTFILES_JWT_SECRET",
        "SMARTFILES_FILES_KEY",
        "SMARTFILES_CATALOG_KEY",
        "SMARTFILES_INGEST_KEY",
        "SMARTFILES_GRAFANA_PASSWORD",
    ):
        if name in values:
            if len(values[name] or "") < 32:
                raise SystemExit(f"{name} trop court. Vérifiez .env.")
            continue
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(f"\n{name}={secrets.token_hex(32)}\n")
        print(f"{name} initialisé dans .env.")


if __name__ == "__main__":
    main()
