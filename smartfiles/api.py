"""API v1 : vérifier l'identité, puis les droits, puis appeler le scanner."""

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from .extensions import db
from .jobs import ACTIVE, WorkerBusy, WorkerUnavailable
from .models import Job, Library, Scan, utc_text
from .safety import allowed_folder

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
