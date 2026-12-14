"""API v1 : vérifier l'identité, puis les droits, puis appeler le scanner."""

from filelock import Timeout
from flask import Blueprint, Response, current_app, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from . import file_actions
from .duplicates import duplicate_paths
from .extensions import db
from .file_preview import ChangedFile, LargeFile, read_inventory_file
from .jobs import ACTIVE, WorkerBusy, WorkerUnavailable
from .models import FileAction, Job, Library, Scan, utc_text
from .safety import allowed_folder
from .vision import coverage, latest_vision

bp = Blueprint("api", __name__, url_prefix="/api/v1")


@bp.get("/libraries")
@jwt_required()
def libraries():
    rows = db.session.scalars(
        db.select(Library).where(Library.owner_id == current_user.id).order_by(Library.id)
    )
    return jsonify(items=[row.public() for row in rows])


def owned_library(library_id):
    return db.session.scalar(
        db.select(Library).where(Library.id == library_id, Library.owner_id == current_user.id)
    )


def owned_job(job_id):
    return db.session.execute(
        db.select(Job, Library)
        .join(Library, Job.library_id == Library.id)
        .where(Job.id == job_id, Library.owner_id == current_user.id)
    ).first()


def enqueue(library, retry_of=None, *, mode="inventory"):
    if request.get_json(silent=True) != {}:
        return jsonify(
            error="Envoyez un objet JSON vide ; le dossier est configuré sur le serveur."
        ), 400
    try:
        allowed_folder(library.root_path, current_app.config["ALLOWED_ROOTS"])
    except (ValueError, OSError):
        return jsonify(error="Bibliothèque inaccessible ou non autorisée."), 403
    payload = current_app.extensions["job_runner"].submit(library, retry_of, mode=mode)
    response = jsonify(payload)
    response.status_code = 202
    response.headers["Location"] = f"/api/v1/jobs/{payload['id']}"
    return response


@bp.errorhandler(WorkerBusy)
def busy(_error):
    return jsonify(error="Une analyse est déjà en cours. Réessayez après sa fin."), 409


@bp.errorhandler(WorkerUnavailable)
def unavailable(_error):
    return jsonify(error="Exécuteur indisponible. Utilisez une seule instance de l’API."), 503


@bp.post("/libraries/<int:library_id>/scans")
@bp.post("/libraries/<int:library_id>/jobs")
@jwt_required()
def create_job(library_id):
    library = owned_library(library_id)
    if not library:
        return jsonify(error="Bibliothèque introuvable."), 404
    return enqueue(library)


@bp.post("/libraries/<int:library_id>/vision-jobs")
@jwt_required()
def create_vision_job(library_id):
    library = owned_library(library_id)
    if not library:
        return jsonify(error="Bibliothèque introuvable."), 404
    return enqueue(library, mode="vision")


@bp.post("/libraries/<int:library_id>/selection")
@jwt_required()
def selection(library_id):
    from .selection import OPERATIONS, InterpreterError, interpret, preview, validate

    library = owned_library(library_id)
    if not library:
        return jsonify(error="Bibliothèque introuvable."), 404
    root_path = library.root_path
    library_name = library.name
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.keys() - {
        "operation",
        "kind",
        "keywords",
        "before",
        "prompt",
        "semantic",
    }:
        return jsonify(error="La demande de sélection est invalide."), 400
    semantic = body.pop("semantic", False)
    if not isinstance(semantic, bool):
        return jsonify(error="La recherche par sens doit être activée ou désactivée."), 400
    prompt = body.get("prompt")
    if "prompt" in body and (
        body.keys() - {"prompt", "operation"}
        or not isinstance(prompt, str)
        or not prompt.strip()
        or len(prompt) > 360
        or ("operation" in body and body["operation"] not in OPERATIONS)
    ):
        return jsonify(error="Saisissez une demande de 1 à 360 caractères."), 400
    scan = db.session.scalar(
        db.select(Scan).where(Scan.library_id == library_id).order_by(Scan.id.desc()).limit(1)
    )
    if scan is None:
        return jsonify(error="Analysez d’abord ce dossier pour créer son inventaire."), 409
    report, scan_id, created_at = scan.report, scan.id, scan.created_at
    visual_report = report if report.get("vision") else latest_vision(library_id)
    # Release the read transaction before waiting for the local model.
    db.session.rollback()
    from .group_plan import rule_plan as group_plan

    try:
        groups = group_plan(prompt, body.get("operation")) if prompt else None
        if groups:
            common = {
                "scan_id": scan_id,
                "inventory_at": utc_text(created_at),
                "coverage": coverage(report["files"], visual_report),
            }
            for group in groups:
                group.update(
                    preview(
                        report,
                        visual_report,
                        group["criteria"],
                        semantic=semantic,
                        ranking=current_app.config,
                    ),
                    **common,
                )
            missing = sum(
                f["extension"] == ".pdf" and f.get("pages") is None for f in report["files"]
            )
            return jsonify(
                groups=groups,
                unknown_pdf_pages=missing,
                library_name=library_name,
                inventory_count=len(report["files"]),
            )
        criteria = validate(
            interpret(prompt.strip(), body.get("operation")) if prompt else body,
            selected_operation=body.get("operation") if prompt else None,
        )
    except InterpreterError as error:
        return jsonify(error=str(error)), 503
    except ValueError as error:
        return jsonify(error=str(error)), 400
    duplicates, duplicate_partial = None, False
    if criteria["kind"] == "doublon" and not criteria["clarification"]:
        try:
            folder = allowed_folder(root_path, current_app.config["ALLOWED_ROOTS"])
            duplicates, duplicate_partial = duplicate_paths(folder, report["files"])
        except (OSError, ValueError):
            return jsonify(error="Le dossier doit être accessible pour comparer les doublons."), 409
    result = preview(
        report,
        visual_report,
        criteria,
        semantic=semantic,
        duplicates=duplicates,
        ranking=current_app.config,
    )
    return jsonify(
        **result,
        duplicate_partial=duplicate_partial,
        scan_id=scan_id,
        inventory_at=utc_text(created_at),
        coverage=coverage(report["files"], visual_report),
    )


@bp.get("/jobs")
@jwt_required()
def jobs():
    current_app.extensions["job_runner"].ensure_started()
    rows = db.session.execute(
        db.select(Job, Library)
        .join(Library, Job.library_id == Library.id)
        .where(Library.owner_id == current_user.id)
        .order_by(Job.id.desc())
        .limit(20)
    ).all()
    return jsonify(items=[job.public(library) for job, library in rows])


@bp.get("/jobs/<int:job_id>")
@jwt_required()
def job_detail(job_id):
    current_app.extensions["job_runner"].ensure_started()
    row = owned_job(job_id)
    if not row:
        return jsonify(error="Tâche introuvable."), 404
    return jsonify(row[0].public(row[1]))


@bp.post("/jobs/<int:job_id>/cancel")
@jwt_required()
def cancel_job(job_id):
    row = owned_job(job_id)
    if not row:
        return jsonify(error="Tâche introuvable."), 404
    if request.get_json(silent=True) != {}:
        return jsonify(error="Envoyez un objet JSON vide."), 400
    job, library = row
    db.session.execute(
        db.update(Job)
        .where(Job.id == job_id, Job.state.in_(ACTIVE))
        .values(
            cancel_requested=True,
        )
    )
    db.session.commit()
    return jsonify(job.public(library))


@bp.post("/jobs/<int:job_id>/retry")
@jwt_required()
def retry_job(job_id):
    current_app.extensions["job_runner"].ensure_started()
    row = owned_job(job_id)
    if not row:
        return jsonify(error="Tâche introuvable."), 404
    job, library = row
    if job.state not in ("failed", "interrupted", "cancelled"):
        return jsonify(error="Seule une tâche arrêtée sans résultat peut être relancée."), 409
    return enqueue(library, retry_of=job.id, mode=job.mode)


def owned_scan(scan_id):
    return db.session.execute(
        db.select(Scan, Library)
        .join(Library, Scan.library_id == Library.id)
        .where(Scan.id == scan_id, Library.owner_id == current_user.id)
    ).first()


@bp.get("/scans/<int:scan_id>")
@jwt_required()
def scan_detail(scan_id):
    row = owned_scan(scan_id)
    if not row:
        return jsonify(error="Analyse introuvable."), 404
    scan, library = row
    return jsonify(scan.public(library, detail=True))


@bp.get("/libraries/<int:library_id>/inventory")
@jwt_required()
def latest_inventory(library_id):
    library = owned_library(library_id)
    if not library:
        return jsonify(error="Bibliothèque introuvable."), 404
    scan = db.session.scalar(
        db.select(Scan).where(Scan.library_id == library.id).order_by(Scan.id.desc()).limit(1)
    )
    if scan is None:
        return jsonify(inventory=None)
    visual_report = scan.report if scan.report.get("vision") else latest_vision(library.id)
    return jsonify(
        inventory=scan.public(library, detail=True),
        coverage=coverage(scan.report["files"], visual_report),
    )


@bp.post("/scans/<int:scan_id>/pdf-search")
@jwt_required()
def pdf_search(scan_id):
    from .pdf_search import search_pdfs

    row = owned_scan(scan_id)
    if row is None:
        return jsonify(error="Inventaire introuvable."), 404
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Requête invalide."), 400
    query = body.get("query")
    offset = body.get("offset", 0)
    if (
        not isinstance(query, str)
        or not 1 <= len(query.strip()) <= 120
        or type(offset) is not int
        or offset < 0
    ):
        return jsonify(error="Saisissez une expression de 1 à 120 caractères."), 400
    scan, library = row
    try:
        folder = allowed_folder(library.root_path, current_app.config["ALLOWED_ROOTS"])
    except (ValueError, OSError):
        return jsonify(error="Dossier inaccessible."), 409
    files = scan.report["files"]
    db.session.rollback()
    return jsonify(search_pdfs(folder, files, query, offset))


@bp.get("/scans/<int:scan_id>/file")
@jwt_required()
def scan_file(scan_id):
    row = owned_scan(scan_id)
    if row is None:
        return jsonify(error="Fichier introuvable."), 404
    scan, library = row
    relative = request.args.get("path", "")
    entry = next((file for file in scan.report["files"] if file["path"] == relative), None)
    if entry is None:
        return jsonify(error="Fichier introuvable dans cet inventaire."), 404
    try:
        folder = allowed_folder(library.root_path, current_app.config["ALLOWED_ROOTS"])
        data = read_inventory_file(folder, entry)
        if request.args.get("thumbnail") == "1":
            from .file_preview import thumbnail

            data = thumbnail(data, entry["extension"])
    except ChangedFile:
        return jsonify(error="Ce fichier a changé. Actualisez l’inventaire pour l’ouvrir."), 409
    except LargeFile:
        return jsonify(
            error="Ce fichier dépasse la limite de 16 Mio pour l’ouverture dans Studio."
        ), 413
    except (OSError, ValueError):
        return jsonify(error="Ce fichier n’est plus accessible dans le dossier autorisé."), 404
    return Response(
        data,
        mimetype="application/octet-stream",
        headers={
            "Content-Disposition": "attachment",
        },
    )


@bp.errorhandler(file_actions.PlanError)
def invalid_plan(error):
    return jsonify(error=str(error)), 409


@bp.errorhandler(ChangedFile)
def changed_file(_error):
    return jsonify(
        error="Un fichier a changé depuis l’inventaire. Relancez l’analyse avant de continuer."
    ), 409


@bp.errorhandler(Timeout)
def action_busy(_error):
    return jsonify(error="Une opération est en cours. Réessayez dans un instant."), 409


@bp.post("/scans/<int:scan_id>/actions")
@jwt_required()
def plan_action(scan_id):
    row = owned_scan(scan_id)
    if row is None:
        return jsonify(error="Inventaire introuvable."), 404
    scan, library = row
    body = request.get_json(silent=True)
    try:
        folder = allowed_folder(library.root_path, current_app.config["ALLOWED_ROOTS"])
        action = file_actions.prepare(scan, library, folder, body)
    except (OSError, ValueError):
        return jsonify(
            error="Un fichier ou le dossier n’est plus accessible. Vérifiez l’inventaire."
        ), 409
    return jsonify(action.public(library)), 201


def owned_action(action_id):
    return db.session.execute(
        db.select(FileAction, Library)
        .join(Library, FileAction.library_id == Library.id)
        .where(FileAction.id == action_id, Library.owner_id == current_user.id)
    ).first()


def apply_action(action_id, handler):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.keys() != {"confirm"} or body["confirm"] is not True:
        return jsonify(error="Confirmez explicitement cette opération."), 400
    with file_actions.lock():
        row = owned_action(action_id)
        if row is None:
            return jsonify(error="Opération introuvable."), 404
        action, library = row
        try:
            folder = allowed_folder(library.root_path, current_app.config["ALLOWED_ROOTS"])
            handler(action, folder)
        except (OSError, ValueError):
            return jsonify(error="Le dossier ou une destination n’est plus accessible."), 409
        return jsonify(action.public(library))


@bp.post("/actions/<action_id>/execute")
@jwt_required()
def execute_action(action_id):
    return apply_action(action_id, file_actions.execute)


@bp.post("/actions/<action_id>/restore")
@jwt_required()
def restore_action(action_id):
    return apply_action(action_id, file_actions.restore)


@bp.get("/actions")
@jwt_required()
def action_history():
    rows = db.session.execute(
        db.select(FileAction, Library)
        .join(Library, FileAction.library_id == Library.id)
        .where(Library.owner_id == current_user.id, FileAction.state != "planned")
        .order_by(FileAction.created_at.desc(), FileAction.id.desc())
        .limit(100)
    ).all()
    return jsonify(items=[action.public(library) for action, library in rows])


@bp.get("/history")
@jwt_required()
def history():
    try:
        page = int(request.args.get("page", "1"))
        if not 1 <= page <= 1000000:
            raise ValueError
    except ValueError:
        return jsonify(error="page doit être un entier positif."), 400
    per_page = 20
    rows = db.session.execute(
        db.select(Scan, Library)
        .join(Library, Scan.library_id == Library.id)
        .where(Library.owner_id == current_user.id)
        .order_by(Scan.id.desc())
        .offset((page - 1) * per_page)
        .limit(per_page + 1)
    ).all()
    return jsonify(
        items=[scan.public(library) for scan, library in rows[:per_page]],
        page=page,
        has_next=len(rows) > per_page,
    )
