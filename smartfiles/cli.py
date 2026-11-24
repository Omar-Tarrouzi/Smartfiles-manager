"""Provisionnement local : le client HTTP ne choisit pas ses permissions."""

import json
from pathlib import Path

import click
from dotenv import set_key
from flask import current_app
from sqlalchemy.exc import IntegrityError

from .auth import normalize_username
from .extensions import db
from .models import Library, User
from .safety import allowed_folder


def register_commands(app):
    @app.cli.command("root-add")
    @click.option("--path", required=True, type=click.Path(exists=True, file_okay=False))
    def root_add(path):
        """Autoriser un dossier local dans .env ; redémarrer ensuite l'API."""
        raw = str(Path(path).absolute())
        try:
            folder = allowed_folder(raw, [raw])
        except (ValueError, OSError) as error:
            raise click.ClickException("Dossier invalide, exclu ou contenant un lien.") from error
        roots = list(current_app.config["ALLOWED_ROOTS"])
        if str(folder) not in roots:
            roots.append(str(folder))
        env_file = current_app.config.get("ENV_FILE") or Path(app.root_path).parent / ".env"
        set_key(str(env_file), "SMARTFILES_ALLOWED_ROOTS", json.dumps(roots, ensure_ascii=False))
        click.echo("Dossier ajouté à .env. Attribuez-le avec library-add, puis redémarrez l’API.")
        click.echo(
            "Si SMARTFILES_ALLOWED_ROOTS est défini dans le terminal/Docker, modifiez-le aussi."
        )

    @app.cli.command("user-create")
    @click.option("--username", required=True)
    @click.password_option(confirmation_prompt=True)
    def user_create(username, password):
        """Créer un compte ; mot de passe saisi dans le terminal, jamais dans Git."""
        try:
            username = normalize_username(username)
        except (TypeError, ValueError) as error:
            raise click.ClickException(str(error)) from error
        if not 12 <= len(password) <= 128:
            raise click.ClickException("Utilisez un mot de passe de 12 à 128 caractères.")
        user = User(username=username)
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            raise click.ClickException("Cet identifiant existe déjà.") from error
        click.echo(f"Compte créé : {username}")

    @app.cli.command("library-add")
    @click.option("--username", required=True)
    @click.option("--name", required=True)
    @click.option("--path", required=True, type=click.Path(exists=True, file_okay=False))
    def library_add(username, name, path):
        """Attribuer un dossier autorisé à un compte existant."""
        try:
            username = normalize_username(username)
            # allowed_folder doit voir le chemin non résolu pour détecter un lien.
            folder = allowed_folder(str(Path(path).absolute()), current_app.config["ALLOWED_ROOTS"])
        except (TypeError, ValueError, OSError) as error:
            raise click.ClickException("Identifiant ou dossier non autorisé.") from error
        name = name.strip()
        if not 1 <= len(name) <= 80:
            raise click.ClickException("Nom de bibliothèque : 1 à 80 caractères.")
        user = db.session.scalar(db.select(User).where(User.username == username))
        if not user:
            raise click.ClickException("Compte introuvable.")
        db.session.add(Library(owner_id=user.id, name=name, root_path=str(folder)))
        try:
            db.session.commit()
        except IntegrityError as error:
            db.session.rollback()
            raise click.ClickException("Ce dossier est déjà attribué à ce compte.") from error
        click.echo(f"Bibliothèque attribuée à {username} : {name}")
