"""Créer un secret local sans écraser une configuration existante."""

import secrets
from pathlib import Path

from dotenv import dotenv_values


def main():
    project = Path(__file__).resolve().parent.parent
    path = project / ".env"
    values = dotenv_values(path) if path.exists() else {}
    if "SMARTFILES_JWT_SECRET" in values:
        if len(values["SMARTFILES_JWT_SECRET"] or "") < 32:
            raise SystemExit(
                "Secret existant trop court : retirez sa ligne puis relancez ce script."
            )
        print("Secret déjà configuré ; aucun changement.")
        return
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write("\nSMARTFILES_JWT_SECRET=" + secrets.token_hex(32) + "\n")
    print("Secret créé dans .env (ignoré par Git).")


if __name__ == "__main__":
    main()
