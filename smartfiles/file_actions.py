"""Plan and confirm bounded, owner-scoped operations on real library files."""

import os
import re
import shutil
import time
from pathlib import Path
from uuid import uuid4

from filelock import FileLock

from .extensions import db
from .file_preview import ChangedFile, check_entry, inventory_path, open_regular
from .models import FileAction
from .safety import IGNORED, allowed_folder, is_link

MAX_ACTION_ITEMS = 100
PLAN_LIFETIME_SECONDS = 30 * 60
MAX_COPY_BYTES = 1024**3
TRASH = ".smartfiles_trash"
WINDOWS_RESERVED = re.compile(
    r"^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)", re.IGNORECASE
)


class PlanError(Exception):
    """A validation or conflict message safe to return to the user."""


def lock():
    return FileLock(str(Path(db.engine.url.database).with_suffix(".actions.lock")), timeout=0)


def _destination(raw):
    if not isinstance(raw, str):
        raise PlanError("Donnez un nom au nouveau dossier.")
    name = raw.strip()
    if (
        not 1 <= len(name) <= 80
        or name.startswith(".")
        or name.endswith(".")
        or name.casefold() in {item.casefold() for item in IGNORED}
        or WINDOWS_RESERVED.match(name)
        or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in name)
    ):
        raise PlanError(
            "Choisissez un nom simple pour le dossier, sans chemin ni caractères réservés."
        )
    return name


def _exists(path):
    return os.path.lexists(path)


def _fingerprint(info):
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


def _fingerprint_at(path):
    with open_regular(path) as file:
        return _fingerprint(os.fstat(file.fileno()))


def _verify_source(root, item):
    path = inventory_path(root, item["path"])
    if _fingerprint_at(path) != item["fingerprint"]:
        raise ChangedFile
    return path


def _new_group(root, name):
    if any(child.name.casefold() == name.casefold() for child in root.iterdir()):
        raise PlanError("Ce dossier existe déjà. Choisissez un autre nom.")
    return root / name


def prepare(scan, library, root, body):
    if not isinstance(body, dict) or body.keys() - {"operation", "paths", "destination"}:
        raise PlanError("La demande de préparation est invalide.")
    operation, paths = body.get("operation"), body.get("paths")
    if operation not in ("group", "delete", "clean"):
        raise PlanError("Choisissez regrouper, supprimer ou nettoyer.")
    if not isinstance(paths, list) or not 1 <= len(paths) <= MAX_ACTION_ITEMS:
        raise PlanError("Sélectionnez entre 1 et 100 fichiers.")
    if any(not isinstance(path, str) for path in paths) or len(set(paths)) != len(paths):
        raise PlanError("La liste des fichiers est invalide.")
    entries = {entry["path"]: entry for entry in scan.report["files"]}
    if any(path not in entries for path in paths):
        raise PlanError("Certains fichiers ne figurent pas dans cet inventaire.")
    destination = _destination(body.get("destination")) if operation == "group" else None
    if destination:
        _new_group(root, destination)
        names = [Path(path).name.casefold() for path in paths]
        if len(set(names)) != len(names):
            raise PlanError(
                "Deux fichiers ont le même nom. Retirez l’un d’eux avant le regroupement."
            )
        if sum(entries[path]["size_bytes"] for path in paths) > MAX_COPY_BYTES:
            raise PlanError(
                "La limite est de 1 Gio par regroupement. Sélectionnez moins de fichiers."
            )
    items = []
    for relative in paths:
        entry = entries[relative]
        with open_regular(inventory_path(root, relative)) as source:
            info = os.fstat(source.fileno())
            check_entry(info, entry)
        items.append(
            {
                "path": relative,
                "size_bytes": info.st_size,
                "fingerprint": _fingerprint(info),
                "status": "planned",
            }
        )
    action = FileAction(
        id=uuid4().hex,
        library_id=library.id,
        scan_id=scan.id,
        operation=operation,
        destination=destination,
        state="planned",
        items=items,
    )
    db.session.add(action)
    db.session.commit()
    return action


def _trash_dir(root, action_id, *, create=False):
    parent = root / TRASH
    directory = parent / action_id
    if create:
        parent.mkdir(exist_ok=True)
    if is_link(parent) or not parent.is_dir():
        raise PermissionError
    if create:
        directory.mkdir(exist_ok=False)
    if (
        is_link(directory)
        or not directory.is_dir()
        or not directory.resolve(strict=True).is_relative_to(root)
    ):
        raise PermissionError
    return directory


def _persist(action, items):
    action.items = [dict(item) for item in items]
    db.session.commit()


def _copy(source, target, fingerprint):
    made = False
    try:
        with open_regular(source) as from_file:
            if _fingerprint(os.fstat(from_file.fileno())) != fingerprint:
                raise ChangedFile
            with target.open("xb") as to_file:
                made = True
                shutil.copyfileobj(from_file, to_file, length=1024 * 1024)
            if (
                _fingerprint(os.fstat(from_file.fileno())) != fingerprint
                or target.stat().st_size != fingerprint[2]
            ):
                raise ChangedFile
        os.utime(target, ns=(fingerprint[3], fingerprint[3]))
    except (OSError, ChangedFile):
        if made:
            target.unlink(missing_ok=True)
        raise


def _move_without_overwrite(source, target, fingerprint):
    # A hard link on the same volume reserves the destination atomically.
    os.link(source, target, follow_symlinks=False)
    try:
        if _fingerprint_at(target) != fingerprint or _fingerprint_at(source) != fingerprint:
            raise ChangedFile
        source.unlink()
    except (OSError, ChangedFile):
        target.unlink(missing_ok=True)
        raise


def execute(action, root):
    if action.state != "planned":
        raise PlanError("Cette opération a déjà été traitée ou interrompue.")
    if time.time() - action.created_at > PLAN_LIFETIME_SECONDS:
        raise PlanError("Cet aperçu a expiré. Vérifiez à nouveau la liste.")
    items = [dict(item) for item in action.items]
    # Check every file before creating a directory or moving anything.
    for item in items:
        _verify_source(root, item)
    destination = _new_group(root, action.destination) if action.operation == "group" else None
    action.state = "running"
    db.session.commit()
    try:
        if destination:
            destination.mkdir(exist_ok=False)
        else:
            destination = _trash_dir(root, action.id, create=True)
    except OSError:
        action.state = "failed"
        db.session.commit()
        raise

    for index, item in enumerate(items):
        try:
            source = _verify_source(root, item)
            if action.operation == "group":
                allowed_folder(str(destination), [str(root)])
                _copy(source, destination / source.name, item["fingerprint"])
                item["status"] = "copied"
            else:
                directory = _trash_dir(root, action.id)
                _move_without_overwrite(source, directory / str(index), item["fingerprint"])
                item["status"] = "trashed"
        except (OSError, ChangedFile):
            item["status"] = "failed"
            item["message"] = "Fichier changé, inaccessible ou destination indisponible."
        _persist(action, items)
    action.state = "partial" if any(item["status"] == "failed" for item in items) else "completed"
    db.session.commit()


def restore(action, root):
    if action.operation == "group" or action.state not in (
        "running",
        "completed",
        "partial",
        "restored",
    ):
        raise PlanError("Cette opération ne contient pas de fichiers à restaurer.")
    directory = _trash_dir(root, action.id)
    items = [dict(item) for item in action.items]
    for index, item in enumerate(items):
        archived = directory / str(index)
        if not _exists(archived):
            continue
        try:
            if _fingerprint_at(archived) != item["fingerprint"]:
                raise ChangedFile
            original = inventory_path(root, item["path"])
            allowed_folder(str(original.parent), [str(root)])
            if _exists(original) and _fingerprint_at(original) == item["fingerprint"]:
                # Recover the interrupted interval between hard-linking and unlinking.
                archived.unlink()
            else:
                _move_without_overwrite(archived, original, item["fingerprint"])
            item["status"] = "restored"
            item.pop("message", None)
        except (OSError, ChangedFile):
            item["status"] = "restore_blocked"
            item["message"] = (
                "Chemin d’origine occupé ou inaccessible. Le fichier reste en corbeille."
            )
        _persist(action, items)
    remaining = any(_exists(directory / str(index)) for index in range(len(items)))
    action.state = "partial" if remaining else "restored"
    db.session.commit()
