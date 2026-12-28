"""Independent inference service for the exported logistic regression."""

import hashlib
import math
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


class Features(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    semantic: float = Field(ge=-1.00001, le=1.00001)
    name_overlap: float = Field(ge=0, le=1)
    description_overlap: float = Field(ge=0, le=1)
    tag_overlap: float = Field(ge=0, le=1)


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    embedding: str
    candidates: list[Features] = Field(min_length=1, max_length=100)


class Model(BaseModel):
    features: list[str]
    weights: list[FiniteFloat]
    intercept: FiniteFloat
    embedding: str
    threshold: FiniteFloat

    def probability(self, row):
        logit = self.intercept + sum(
            weight * getattr(row, name)
            for weight, name in zip(self.weights, self.features, strict=True)
        )
        return 1 / (1 + math.exp(-max(-700, min(logit, 700))))


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    request_id: str = Field(pattern="^[a-f0-9]{32}$")
    position: int = Field(ge=0, lt=100)
    relevant: bool


def create_app():
    key = os.environ.get("SMARTFILES_RANKING_KEY", "")
    if len(key) < 32:
        raise RuntimeError("SMARTFILES_RANKING_KEY must contain at least 32 characters")
    raw = Path(os.getenv("RANKING_MODEL", "instance/ranking/reranker.json")).read_bytes()
    model = Model.model_validate_json(raw)
    if model.features != list(Features.model_fields) or len(model.weights) != len(model.features):
        raise ValueError("Unsupported model feature schema")
    version = hashlib.sha256(raw).hexdigest()[:16]
    database = Path(os.getenv("RANKING_DB", "instance/ranking/predictions.sqlite3"))
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS predictions(
            request_id TEXT, position INTEGER, probability REAL NOT NULL,
            model_version TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(request_id,position))""")
        conn.execute("""CREATE TABLE IF NOT EXISTS feedback(
            request_id TEXT, position INTEGER, relevant INTEGER NOT NULL,
            reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(request_id,position))""")
    app = FastAPI(title="SmartFiles Ranking", version="1.0.0")

    def authorize(api_key: str | None = Security(key_header)):
        if not api_key or not secrets.compare_digest(api_key.encode(), key.encode()):
            raise HTTPException(401, "Invalid API key")

    @app.get("/health")
    def health():
        return {"status": "ok", "model_version": version}

    @app.post("/rank", dependencies=[Security(authorize)])
    def rank(batch: Batch):
        if batch.embedding != model.embedding:
            raise HTTPException(409, "Embedding model mismatch")
        request_id = uuid4().hex
        scores = [model.probability(row) for row in batch.candidates]
        with closing(sqlite3.connect(database, timeout=0.4)) as conn, conn:
            conn.executemany(
                "INSERT INTO predictions(request_id,position,probability,model_version) VALUES (?,?,?,?)",
                [(request_id, i, value, version) for i, value in enumerate(scores)],
            )
        return {"request_id": request_id, "model_version": version, "scores": scores}

    @app.post("/feedback", dependencies=[Security(authorize)])
    def feedback(review: Feedback):
        with closing(sqlite3.connect(database)) as conn, conn:
            row = conn.execute(
                "SELECT model_version FROM predictions WHERE request_id=? AND position=?",
                (review.request_id, review.position),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Unknown prediction")
            conn.execute(
                """INSERT INTO feedback(request_id,position,relevant) VALUES (?,?,?)
                   ON CONFLICT(request_id,position) DO UPDATE SET
                   relevant=excluded.relevant, reviewed_at=CURRENT_TIMESTAMP""",
                (review.request_id, review.position, review.relevant),
            )
        return {"model_version": row[0], "saved": True}

    @app.get("/evaluation", dependencies=[Security(authorize)])
    def evaluation():
        with closing(sqlite3.connect(database)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""SELECT model_version, count(*) AS predictions,
                count(relevant) AS reviewed, avg((probability-relevant)*(probability-relevant)) AS brier
                FROM predictions LEFT JOIN feedback USING(request_id,position)
                GROUP BY model_version""").fetchall()
        return {"versions": [dict(row) for row in rows]}

    return app
