"""Exécuteur local borné : une tâche, aucune file d'attente illimitée.

Le verrou interprocessus protège SQLite des doubles workers. Les tâches d'un
processus arrêté deviennent « interrupted » ; seule une relance explicite repart.
"""

import atexit
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from filelock import FileLock, Timeout
from smartfiles_ai import VisionError
from sqlalchemy.exc import SQLAlchemyError

from .extensions import db
from .models import Job, Library, Scan
from .safety import allowed_folder
from .scanner import analyze
from .vision import describe_inventory, latest_vision

ACTIVE = ("queued", "running")


class WorkerBusy(Exception):
    pass


class WorkerUnavailable(Exception):
    pass


class JobCancelled(Exception):
    pass


class JobTimedOut(Exception):
    pass


class JobRunner:
    def __init__(self, app):
        self.app = app
        self.mutex = threading.Lock()
        self.stopping = threading.Event()
        self.executor = None
        self.future = None
        self.file_lock = None

    def ensure_started(self):
        with self.mutex:
            if self.stopping.is_set():
                raise WorkerUnavailable
            if self.executor:
                return
            # Un contexte distinct évite de valider la transaction de la requête.
            with self.app.app_context():
                database = db.engine.url.database
                lock_path = self.app.config.get("JOB_LOCK_PATH") or str(
                    Path(database).with_suffix(".worker.lock")
                )
                lock = FileLock(lock_path, thread_local=False)
                try:
                    lock.acquire(timeout=0)
                except Timeout as error:
                    raise WorkerUnavailable from error
                try:
                    db.session.execute(
                        db.update(Job)
                        .where(Job.state.in_(ACTIVE))
                        .values(
                            state="interrupted",
                            finished_at=int(time.time()),
                            error="Le serveur a été arrêté. Relancez explicitement cette tâche.",
                        )
                    )
                    db.session.commit()
                    self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scan")
                    self.file_lock = lock
                    atexit.register(self.shutdown)
                except Exception:
                    lock.release()
                    raise

    def submit(self, library, retry_of=None, *, mode="inventory"):
        self.ensure_started()
        with self.mutex:
            if self.stopping.is_set():
                raise WorkerUnavailable
            if self.future and not self.future.done():
                raise WorkerBusy
            job = Job(library_id=library.id, retry_of=retry_of, mode=mode)
            db.session.add(job)
            db.session.flush()
            payload = job.public(library)
            job_id = job.id
            db.session.commit()
            self.future = self.executor.submit(self._run, job_id)
            return payload

    def _run(self, job_id):
        with self.app.app_context():
            start = time.monotonic()
            last_check = 0.0

            def remaining():
                seconds = timeout - (time.monotonic() - start)
                if seconds <= 0:
                    raise JobTimedOut
                return seconds

            def checkpoint(count=None, force=False, *, media_progress=None):
                nonlocal last_check
                now = time.monotonic()
                if self.stopping.is_set():
                    raise JobCancelled
                remaining()
                if not force and now - last_check < 0.15:
                    return
                last_check = now
                # Fermer chaque transaction : les autres requêtes peuvent annuler.
                db.session.expire_all()
                job = db.session.get(Job, job_id)
                if job.cancel_requested:
                    db.session.rollback()
                    raise JobCancelled
                if count is not None:
                    job.processed_files = count
                if media_progress is not None:
                    job.processed_media, job.total_media = media_progress
                db.session.commit()

            try:
                job = db.session.get(Job, job_id)
                library = db.session.get(Library, job.library_id)
                root_path, library_id = library.root_path, library.id
                mode = job.mode
                timeout_key = (
                    "VISION_TIMEOUT_SECONDS" if mode == "vision" else "JOB_TIMEOUT_SECONDS"
                )
                timeout = self.app.config[timeout_key]
                job.state = "running"
                job.started_at = int(time.time())
                db.session.commit()
                checkpoint(0, force=True)
                folder = allowed_folder(root_path, self.app.config["ALLOWED_ROOTS"])
                options = {}
                if self.app.extensions.get("ingestion"):
                    previous = db.session.scalar(
                        db.select(Scan)
                        .where(Scan.library_id == library_id)
                        .order_by(Scan.id.desc())
                        .limit(1)
                    )
                    options["previous"] = previous.report if previous else None
                    db.session.rollback()
                report = analyze(
                    folder,
                    self.app.config["MAX_FILES"],
                    checkpoint=checkpoint,
                    max_entries=self.app.config["MAX_ENTRIES"],
                    **options,
                )
                checkpoint(report["total_files"], force=True)
                if mode == "vision":
                    previous = latest_vision(library_id)
                    db.session.rollback()
                    report["vision"] = describe_inventory(
                        folder,
                        report["files"],
                        previous=previous,
                        config=self.app.config,
                        remaining=remaining,
                        checkpoint=checkpoint,
                    )
                    checkpoint(force=True)
                report.pop("folder", None)
                report["warnings"] = [w.replace(str(folder), ".") for w in report["warnings"]]
                scan = Scan(
                    library_id=library_id,
                    report=report,
                    duration_ms=int((time.monotonic() - start) * 1000),
                )
                db.session.add(scan)
                db.session.flush()
                updated = db.session.execute(
                    db.update(Job)
                    .where(
                        Job.id == job_id,
                        Job.state == "running",
                        Job.cancel_requested.is_(False),
                    )
                    .values(state="completed", scan_id=scan.id, finished_at=int(time.time()))
                )
                if updated.rowcount != 1:
                    db.session.rollback()
                    raise JobCancelled
                # Le scan et le statut sont validés ensemble, jamais de résultat orphelin.
                db.session.commit()
            except JobCancelled:
                state = "interrupted" if self.stopping.is_set() else "cancelled"
                self._finish(
                    job_id, state, "Analyse interrompue ; aucun résultat partiel enregistré."
                )
            except VisionError as error:
                self._finish(job_id, "failed", str(error))
            except JobTimedOut:
                self._finish(
                    job_id, "failed", "Durée maximale atteinte. Choisissez un dossier plus petit."
                )
            except (ValueError, OSError):
                self._finish(
                    job_id,
                    "failed",
                    "Dossier inaccessible ou non autorisé. Vérifiez sa configuration.",
                )
            except Exception:  # noqa: BLE001 — frontière du worker : persister tout échec
                # Pas de chemins privés ni de paramètres SQL dans les logs publics.
                self.app.logger.error("Job %s failed; no scan committed.", job_id)
                self._finish(
                    job_id, "failed", "Erreur de traitement. Vérifiez le serveur puis réessayez."
                )
            finally:
                db.session.remove()

    def _finish(self, job_id, state, message):
        db.session.rollback()
        try:
            db.session.execute(
                db.update(Job)
                .where(Job.id == job_id)
                .values(
                    state=state,
                    error=message,
                    finished_at=int(time.time()),
                )
            )
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            self.app.logger.error("Could not persist job %s; restart recovery required.", job_id)

    def shutdown(self):
        with self.mutex:
            self.stopping.set()
            executor = self.executor
        if executor:
            executor.shutdown(wait=True, cancel_futures=False)
        with self.mutex:
            if self.file_lock:
                self.file_lock.release()
                self.file_lock = None
            self.executor = None
        atexit.unregister(self.shutdown)
