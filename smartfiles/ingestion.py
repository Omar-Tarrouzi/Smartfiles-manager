"""Files owns all disk access. Prefect only advances the queue through a private endpoint."""

import atexit
import hashlib
import threading
import time
from pathlib import Path

import requests
from flask import jsonify
from prometheus_client import Counter, Gauge, Histogram
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .api import catalog_snapshot
from .extensions import db
from .jobs import ACTIVE, WorkerBusy, WorkerUnavailable
from .models import Job, Library, Scan
from .safety import IGNORED, allowed_folder
from .scanner import analyze
from .services import call, encode
from .vision import latest_vision


def signature(report):
    return sorted((f["path"], f["size_bytes"], f["modified_at"]) for f in report["files"])


class Changes(FileSystemEventHandler):
    def __init__(self, root, notify):
        self.root = root
        self.notify = notify

    def on_any_event(self, event):
        if event.event_type not in {"created", "deleted", "modified", "moved"}:
            return
        if event.is_directory and event.event_type == "modified":
            return
        for name in (event.src_path, event.dest_path):
            if not name:
                continue
            path = Path(name)
            if path.is_relative_to(self.root) and not any(
                part.startswith(".") or part in IGNORED
                for part in path.relative_to(self.root).parts
            ):
                self.notify()
                return


class Queue:
    def __init__(self, app, ids, mode):
        if mode not in {"inventory", "vision"} or any(i < 1 for i in ids):
            raise ValueError("Configuration de surveillance invalide.")
        self.app, self.ids, self.mode = app, ids, mode
        self.lock = threading.Lock()
        self.dispatch = threading.Lock()
        self.due = {}
        self.active = None
        self.next_check = 0
        self.watches = {}
        self.published = {}
        self.observer = Observer()
        reg = app.extensions["metrics"]
        self.events = Counter("smartfiles_events", "Filesystem events", registry=reg)
        self.runs = Counter("smartfiles_ingestion", "Automatic checks", ["result"], registry=reg)
        self.pending = Gauge("smartfiles_pending", "Pending libraries", registry=reg)
        self.watched = Gauge("smartfiles_watched", "Active watches", registry=reg)
        self.last = Gauge("smartfiles_last_poll", "Last Prefect contact", registry=reg)
        self.duration = Histogram(
            "smartfiles_scan_seconds", "Completed automatic scans", registry=reg
        )
        self.reused = Counter("smartfiles_media_reused", "Reused media descriptions", registry=reg)

    def notify(self, library_id):
        self.events.inc()
        with self.lock:
            self.due[library_id] = time.monotonic() + 3

    def reconcile(self):
        for ident in sorted(self.ids):
            library = db.session.get(Library, ident)
            try:
                root = (
                    allowed_folder(library.root_path, self.app.config["ALLOWED_ROOTS"])
                    if library
                    else None
                )
            except (OSError, ValueError):
                root = None
            if ident in self.watches and self.watches[ident][0] != root:
                self.observer.unschedule(self.watches.pop(ident)[1])
            if not root:
                self.runs.labels("unavailable").inc()
                continue
            if ident not in self.watches:
                try:
                    handler = Changes(root, lambda i=ident: self.notify(i))
                    self.watches[ident] = (
                        root,
                        self.observer.schedule(handler, str(root), recursive=True),
                    )
                except OSError:
                    self.runs.labels("watch_error").inc()
            with self.lock:
                self.due.setdefault(ident, 0)
        self.watched.set(len(self.watches))
        self.next_check = time.monotonic() + 120

    def publish(self, library, scan):
        if self.published.get(library.id) == scan.id:
            return
        report = scan.report
        visual = report if report.get("vision") else latest_vision(library.id)
        payload = encode(
            catalog_snapshot(library.id, library.name, scan.id, scan.created_at, report, visual)
        )
        version = hashlib.sha256(payload).hexdigest()
        ident, scan_id = library.id, scan.id
        db.session.rollback()
        config = self.app.config
        url = f"{config['CATALOG_URL']}/libraries/{ident}/{version}"
        result = call(
            url,
            config["CATALOG_KEY"],
            method="PUT",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        if result.status_code != 204:
            raise OSError("Catalog unavailable")
        self.published[ident] = scan_id

    def step(self, ident):
        library = db.session.get(Library, ident)
        if not library:
            return "missing"
        config = self.app.config
        root = allowed_folder(library.root_path, config["ALLOWED_ROOTS"])
        scan = db.session.scalar(
            db.select(Scan).where(Scan.library_id == ident).order_by(Scan.id.desc()).limit(1)
        )
        current = analyze(
            root, config["MAX_FILES"], max_entries=config["MAX_ENTRIES"], metadata_only=True
        )
        if (
            scan
            and signature(current) == signature(scan.report)
            and current["truncated"] == scan.report["truncated"]
        ) and (
            self.mode != "vision"
            or (scan.report.get("vision") and not scan.report["vision"].get("pending_media"))
        ):
            self.publish(library, scan)
            return "unchanged"
        with self.lock:
            if ident in self.due:
                return "changing"
        payload = self.app.extensions["job_runner"].submit(library, mode=self.mode)
        self.active = (ident, payload["id"])
        return "queued"

    def tick(self):
        self.last.set_to_current_time()
        if time.monotonic() >= self.next_check:
            self.reconcile()
        if self.active:
            ident, job_id = self.active
            job = db.session.get(Job, job_id)
            if job.state in ACTIVE:
                return "running"
            self.active = None
            if job.state != "completed":
                if job.state != "cancelled":
                    self.retry(ident, 60)
                return job.state
            scan = db.session.get(Scan, job.scan_id)
            self.duration.observe(scan.duration_ms / 1000)
            self.reused.inc(scan.report.get("vision", {}).get("reused_media", 0))
            try:
                self.publish(db.session.get(Library, ident), scan)
            except (OSError, requests.RequestException):
                self.retry(ident, 15)
                return "catalog_error"
            return "completed"
        with self.lock:
            ident = next((i for i, d in self.due.items() if d <= time.monotonic()), None)
            if ident is None:
                return "idle"
            del self.due[ident]
        try:
            return self.step(ident)
        except (WorkerBusy, WorkerUnavailable):
            self.retry(ident, 5)
            return "busy"
        except (OSError, ValueError, requests.RequestException):
            self.retry(ident, 30)
            return "unavailable"

    def retry(self, ident, seconds):
        with self.lock:
            self.due.setdefault(ident, time.monotonic() + seconds)

    def close(self):
        self.observer.stop()
        self.observer.join(timeout=5)


def register(app, ids, mode):
    queue = Queue(app, ids, mode)
    app.extensions["ingestion"] = queue
    queue.observer.start()
    atexit.register(queue.close)

    @app.post("/internal/ingestion")
    def ingestion():
        with queue.dispatch:
            result = queue.tick()
            queue.runs.labels(result).inc()
            with queue.lock:
                queue.pending.set(len(queue.due) + int(queue.active is not None))
            return jsonify(state=result)
