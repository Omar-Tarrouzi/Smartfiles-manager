"""Tables persistantes : identité, droits, scans et révocation des jetons."""

import base64
import json
import time
import zlib
from datetime import UTC, datetime

from sqlalchemy.types import TypeDecorator
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utc_text(timestamp):
    return datetime.fromtimestamp(timestamp, UTC).isoformat()


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.Integer, default=lambda: int(time.time()), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Library(db.Model):
    __tablename__ = "libraries"
    __table_args__ = (db.UniqueConstraint("owner_id", "root_path", name="uq_library_owner_root"),)
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    root_path = db.Column(db.Text, nullable=False)

    def public(self):
        # Le navigateur choisit un identifiant, jamais un chemin disque arbitraire.
        return {"id": self.id, "name": self.name}


class InventoryJSON(TypeDecorator):
    """Keep old SQLite reports readable and compress large new inventories."""

    impl = db.JSON
    cache_ok = True
    marker = "_smartfiles_zlib_v1"

    def process_bind_param(self, value, dialect):
        if not isinstance(value, dict) or len(value.get("files", [])) < 25:
            return value
        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        packed = base64.b64encode(zlib.compress(raw, level=3)).decode("ascii")
        return {self.marker: packed} if len(packed) < len(raw) * 0.85 else value

    def process_result_value(self, value, dialect):
        if isinstance(value, dict) and value.keys() == {self.marker}:
            return json.loads(zlib.decompress(base64.b64decode(value[self.marker])))
        return value


class Scan(db.Model):
    __tablename__ = "scans"
    id = db.Column(db.Integer, primary_key=True)
    library_id = db.Column(db.Integer, db.ForeignKey("libraries.id"), nullable=False, index=True)
    created_at = db.Column(db.Integer, default=lambda: int(time.time()), nullable=False)
    duration_ms = db.Column(db.Integer, nullable=False)
    report = db.Column(InventoryJSON(), nullable=False)

    def public(self, library, detail=False):
        result = {
            "id": self.id,
            "library": library.public(),
            "created_at": utc_text(self.created_at),
            "duration_ms": self.duration_ms,
            "total_files": self.report["total_files"],
            "total_size_bytes": self.report["total_size_bytes"],
            "truncated": self.report["truncated"],
            "warning_count": len(self.report["warnings"]),
        }
        if detail:
            result["report"] = self.report
        return result


class RevokedToken(db.Model):
    __tablename__ = "revoked_tokens"
    jti = db.Column(db.String(64), primary_key=True)
    expires_at = db.Column(db.Integer, nullable=False, index=True)


class Job(db.Model):
    """Une demande durable ; le résultat final reste dans la table scans."""

    __tablename__ = "jobs"
    id = db.Column(db.Integer, primary_key=True)
    library_id = db.Column(db.Integer, db.ForeignKey("libraries.id"), nullable=False, index=True)
    state = db.Column(db.String(20), nullable=False, default="queued", index=True)
    processed_files = db.Column(db.Integer, nullable=False, default=0)
    mode = db.Column(db.String(16), nullable=False, server_default="inventory")
    processed_media = db.Column(db.Integer, nullable=False, server_default="0")
    total_media = db.Column(db.Integer)
    cancel_requested = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.Integer, nullable=False, default=lambda: int(time.time()))
    started_at = db.Column(db.Integer)
    finished_at = db.Column(db.Integer)
    error = db.Column(db.Text)
    scan_id = db.Column(db.Integer, db.ForeignKey("scans.id"))
    retry_of = db.Column(db.Integer, db.ForeignKey("jobs.id"))

    def public(self, library):
        return {
            "id": self.id,
            "library": library.public(),
            "state": self.state,
            "processed_files": self.processed_files,
            "mode": self.mode,
            "processed_media": self.processed_media,
            "total_media": self.total_media,
            "cancel_requested": self.cancel_requested,
            "created_at": utc_text(self.created_at),
            "started_at": utc_text(self.started_at) if self.started_at else None,
            "finished_at": utc_text(self.finished_at) if self.finished_at else None,
            "error": self.error,
            "scan_id": self.scan_id,
            "retry_of": self.retry_of,
        }


class FileAction(db.Model):
    """An owner-reviewed batch and its recoverable filesystem journal."""

    __tablename__ = "file_actions"
    id = db.Column(db.String(32), primary_key=True)
    library_id = db.Column(db.Integer, db.ForeignKey("libraries.id"), nullable=False, index=True)
    scan_id = db.Column(db.Integer, db.ForeignKey("scans.id"), nullable=False)
    operation = db.Column(db.String(10), nullable=False)
    destination = db.Column(db.String(80))
    state = db.Column(db.String(16), nullable=False)
    items = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.Integer, nullable=False, default=lambda: int(time.time()))

    def public(self, library):
        return {
            "id": self.id,
            "library": library.public(),
            "scan_id": self.scan_id,
            "operation": self.operation,
            "destination": self.destination,
            "state": self.state,
            "created_at": utc_text(self.created_at),
            "items": [
                {key: value for key, value in item.items() if key != "fingerprint"}
                for item in self.items
            ],
        }
