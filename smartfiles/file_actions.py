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


def _folder(root, name, existing):
    if not existing:
        return _new_group(root, name)
    folder = allowed_folder(str(root / name), [str(root)])
    if folder.parent != root:
        raise PlanError("Destination hors du dossier actif.")
    return folder


def _organize(root, operation, groups, entries):
    if (
        operation not in ("move", "group", "collection")
        or not isinstance(groups, list)
        or not 1 <= len(groups) <= 12
    ):
        raise PlanError("Préparez de 1 à 12 groupes.")
    folders = set()
    sources = set()
    items = []
    for group in groups:
        if not isinstance(group, dict) or group.keys() - {"destination", "paths", "existing"}:
            raise PlanError("Groupe invalide.")
        name = _destination(group.get("destination"))
        existing = group.get("existing", False)
        if type(existing) is not bool or (existing and operation == "collection"):
            raise PlanError("Destination invalide.")
        if name.casefold() in folders:
            raise PlanError("Choisissez un nom différent pour chaque groupe.")
        folders.add(name.casefold())
        paths = group.get("paths")
        if not isinstance(paths, list) or not paths or len(items) + len(paths) > MAX_ACTION_ITEMS:
            raise PlanError("Sélectionnez de 1 à 100 fichiers au total, au moins un par groupe.")
        if any(not isinstance(path, str) or path not in entries for path in paths) or len(
            set(paths)
        ) != len(paths):
            raise PlanError("Sélection absente de l’inventaire ou répétée.")
        if operation == "move" and sources.intersection(paths):
            raise PlanError("Un fichier doit avoir une seule destination de déplacement.")
        sources.update(paths)
        if operation != "collection":
            folder = _folder(root, name, existing)
            used = {f.name.casefold() for f in folder.iterdir()} if existing else set()
        for path in paths:
            item = _source_item(root, path, entries[path])
            item["folder"] = name
            if operation != "collection":
                filename = Path(path).name
                if filename.casefold() in used:
                    raise PlanError(
                        f"Nom en conflit dans « {name} » · {filename}. Modifiez la sélection."
                    )
                used.add(filename.casefold())
                item["target"] = (Path(name) / filename).as_posix()
                item["existing"] = existing
            items.append(item)
    if operation == "group":
        _check_space(root, items)
    return items


def _check_space(root, items):
    size = sum(i["size_bytes"] for i in items)
    if size > MAX_COPY_BYTES:
        raise PlanError(
            "Maximum 1 Gio de copies par opération. Utilisez une collection ou réduisez la sélection."
        )
    if size > shutil.disk_usage(root).free:
        raise PlanError("Espace libre insuffisant pour la copie.")


def _source_item(root, relative, entry):
    with open_regular(inventory_path(root, relative)) as source:
        info = os.fstat(source.fileno())
        check_entry(info, entry)
    return {
        "path": relative,
        "size_bytes": info.st_size,
        "fingerprint": _fingerprint(info),
        "status": "planned",
    }


def prepare(scan, library, root, body):
    if not isinstance(body, dict):
        raise PlanError("Plan invalide.")
    operation = body.get("operation")
    if operation in ("group", "move", "collection"):
        if "groups" in body:
            if body.keys() != {"groups", "operation"}:
                raise PlanError("Choisissez un seul format de plan.")
            groups = body["groups"]
        else:
            groups = [{k: v for k, v in body.items() if k != "operation"}]
        entries = {item["path"]: item for item in scan.report["files"]}
        items = _organize(root, operation, groups, entries)
        destination = items[0]["folder"] if len(groups) == 1 else None
        return _save_plan(scan, library, operation, destination, items)
    if (
        operation not in ("rename", "clean", "delete")
        or body.keys() - {"operation", "paths", "names"}
        or ("names" in body and operation != "rename")
    ):
        raise PlanError("Paramètres incompatibles avec cette opération.")
    paths = body.get("paths")
    if not isinstance(paths, list) or not 1 <= len(paths) <= MAX_ACTION_ITEMS:
        raise PlanError("Sélectionnez entre 1 et 100 fichiers.")
    if any(not isinstance(path, str) for path in paths) or len(set(paths)) != len(paths):
        raise PlanError("La liste des fichiers est invalide.")
    entries = {entry["path"]: entry for entry in scan.report["files"]}
    if any(path not in entries for path in paths):
        raise PlanError("Certains fichiers ne figurent pas dans cet inventaire.")
    destination = None
    stems = body.get("names")
    if operation == "rename" and (not isinstance(stems, list) or len(stems) != len(paths)):
        raise PlanError("Précisez un nouveau nom par fichier, sans extension.")
    items = []
    targets = set()
    for index, relative in enumerate(paths):
        items.append(_source_item(root, relative, entries[relative]))
        if operation == "rename":
            try:
                stem = _destination(stems[index])
            except PlanError as error:
                raise PlanError(
                    "Choisissez un nom de fichier simple, sans chemin ni caractères réservés."
                ) from error
            old = Path(relative)
            if "." in stem:
                raise PlanError("Saisissez le nom seul, sans point. L’extension est conservée.")
            target = old.with_name(stem + old.suffix).as_posix()
            target_path = inventory_path(root, target)
            if target.casefold() in targets or any(
                child.name.casefold() == target_path.name.casefold()
                for child in target_path.parent.iterdir()
            ):
                raise PlanError("Un nom proposé est déjà utilisé. Choisissez un nom différent.")
            targets.add(target.casefold())
            items[-1]["target"] = target
    return _save_plan(scan, library, operation, destination, items)


def _save_plan(scan, library, operation, destination, items):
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
    if action.operation == "collection":
        for item in items:
            item["status"] = "linked"
        action.items = items
        action.state = "completed"
        db.session.commit()
        return
    folders = {}
    if action.operation in ("group", "move"):
        if action.operation == "group":
            _check_space(root, items)
        for item in items:
            name = item.get("folder", action.destination)
            if name not in folders:
                existing = item.get("existing", False)
                folders[name] = (_folder(root, name, existing), existing)
            target = folders[name][0] / Path(item["path"]).name
            if _exists(target):
                raise PlanError("Une destination a changé. Vérifiez à nouveau les noms.")
    if action.operation == "rename" and any(
        _exists(inventory_path(root, i["target"])) for i in items
    ):
        raise PlanError("Un nom est désormais occupé. Préparez un nouvel aperçu.")
    action.state = "running"
    db.session.commit()
    try:
        for folder, existing in folders.values():
            if not existing:
                folder.mkdir(exist_ok=False)
        if action.operation in ("delete", "clean"):
            destination = _trash_dir(root, action.id, create=True)
    except OSError:
        action.state = "failed"
        db.session.commit()
        raise

    for index, item in enumerate(items):
        try:
            source = _verify_source(root, item)
            if action.operation == "group":
                destination = folders[item.get("folder", action.destination)][0]
                allowed_folder(str(destination), [str(root)])
                _copy(source, destination / source.name, item["fingerprint"])
                item["status"] = "copied"
            elif action.operation in ("move", "rename"):
                target = inventory_path(root, item["target"])
                _move_without_overwrite(source, target, item["fingerprint"])
                item["status"] = "moved" if action.operation == "move" else "renamed"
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
    if action.operation == "collection" and action.state == "completed":
        action.state = "restored"
        action.items = [{**i, "status": "unlinked"} for i in action.items]
        db.session.commit()
        return
    if action.operation in ("group", "collection") or action.state not in (
        "running",
        "completed",
        "partial",
        "restored",
    ):
        raise PlanError("Cette opération ne contient pas de fichiers à restaurer.")
    relocation = action.operation in ("move", "rename")
    directory = None if relocation else _trash_dir(root, action.id)
    items = [dict(item) for item in action.items]
    for index, item in enumerate(items):
        if item["status"] in ("restored", "failed"):
            continue
        try:
            archived = (
                inventory_path(root, item["target"]) if relocation else directory / str(index)
            )
            if not _exists(archived):
                if item["status"] == "planned":
                    continue
                raise ChangedFile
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
                "Restauration impossible. Vérifiez les deux emplacements et la version du fichier."
            )
        _persist(action, items)
    remaining = any(item["status"] == "restore_blocked" for item in items)
    action.state = "partial" if remaining else "restored"
    db.session.commit()
