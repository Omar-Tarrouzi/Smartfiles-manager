"""Local training and evaluation on frozen, explicitly labelled inventories."""

import argparse
import hashlib
import json
from pathlib import Path

from scripts.evaluate_selection import BIKE, BOAT, DOGS, QUERIES
from smartfiles.ranking import features
from smartfiles.selection import preview, validate, words
from smartfiles.semantic import MIN_SCORE, MODEL, SemanticUnavailable, _embed, score
from smartfiles.vision import current_observations, latest_vision

ROOT = Path(__file__).resolve().parents[1] / "instance" / "ranking"
FEATURES = ["semantic", "name_overlap", "description_overlap", "tag_overlap"]
PROMPTS = {
    "image": [
        "vêtements",
        "chaussures",
        "chemise bleue",
        "t-shirt noir",
        "montagne",
        "capture de terminal",
        "calendrier",
        "diagramme",
        "casquette",
    ],
    "video": [
        "guitare",
        "personnage animé",
        "jeu vidéo",
        "école",
        "guitare électrique",
        "bateau",
        "personnage aux cheveux roux",
        "sac à dos",
    ],
}


def snapshot(name):
    from smartfiles.models import Library, Scan, User

    library = (
        Library.query.join(User).filter(User.username == "demo-local", Library.name == name).one()
    )
    scan = Scan.query.filter_by(library_id=library.id).order_by(Scan.id.desc()).first()
    if not scan:
        raise SystemExit(f"Analyse requise pour {name}")
    files = [f for f in scan.report["files"] if f["category"] in ("image", "video")]
    observations = current_observations(files, latest_vision(library.id))
    return {
        "files": files,
        "vision": {"items": list(observations.values())},
        "truncated": scan.report["truncated"],
        "scan_id": scan.id,
    }


def prepare():
    from app import app

    ROOT.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        demo = snapshot("Demo")
        private = snapshot("Mes fichiers test")
    demo["files"] = [f for f in demo["files"] if f["path"] in BIKE | BOAT | DOGS]
    if len(demo["files"]) != 4:
        raise SystemExit("Les quatre médias annotés de Demo sont nécessaires.")
    data = {"train": demo, "evaluation": private, "prompts": PROMPTS}
    with (ROOT / "dataset.json").open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
    print("Médias de test et validation :", len(private["files"]))


def examples(report, kind, query, expected):
    criteria = validate({"kind": kind, "operation": "search", "keywords": query})
    result = preview(report, report, criteria, semantic=True)
    if result["semantic_status"] != "used":
        raise SystemExit(f"Recherche sémantique incomplète : {result['semantic_status']}")
    order = {item["path"]: i for i, item in enumerate(result["items"])}
    files = [f for f in report["files"] if f["category"] == kind]
    media = {k: v for k, v in current_observations(files, report).items() if "error" not in v}
    similarities, status = score(query, media, threshold=-1.0)
    if status != "used":
        raise SystemExit("Scores Ollama incomplets.")
    terms = words(query)

    for file in files:
        path = file["path"]
        item = media.get(path, {})
        yield {
            "query": query,
            "target": int(path in expected),
            "position": order.get(path, -1),
            **features(terms, path, item, similarities.get(path, (0,))[0]),
        }


def metrics(frame, model):
    results = []
    for _, group in frame.groupby("query"):
        candidates = group[group.position >= 0].sort_values("position")
        hits = candidates.target.tolist()
        if hits:
            probabilities = model.predict_proba(candidates[FEATURES])[:, 1]
            hits = (
                candidates.assign(probability=probabilities)
                .sort_values("probability", ascending=False, kind="stable")
                .target.tolist()
            )
        baseline = candidates.target.tolist()
        results.append(
            {
                "base_p5": sum(baseline[:5]) / 5,
                "model_p5": sum(hits[:5]) / 5,
                "base_top1": sum(baseline[:1]),
                "model_top1": sum(hits[:1]),
                "missed": int(group.target.sum() - sum(hits)),
            }
        )
    return {key: sum(row[key] for row in results) / len(results) for key in results[0]}


def train():
    if (ROOT / "protocol.json").exists():
        raise SystemExit(
            "Corpus Annotation Studio · utiliser python -m scripts.evaluate_studio pour respecter les lots figés."
        )
    import os

    import pandas as pd
    import pandera.pandas as pa
    from sklearn.linear_model import LogisticRegression

    os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
    import mlflow

    raw = (ROOT / "dataset.json").read_bytes()
    data = json.loads(raw)
    labels_path = ROOT / "labels.json"
    labels = json.loads(labels_path.read_bytes()) if labels_path.exists() else {}
    # The offline job can wait longer than an interactive search for a cold model.
    try:
        _embed([QUERIES[0][1]], timeout=120)
    except SemanticUnavailable as error:
        raise SystemExit(f"Impossible de charger {MODEL} dans Ollama.") from error
    schema = pa.DataFrameSchema(
        {
            "query": pa.Column(str),
            "target": pa.Column(int, pa.Check.isin([0, 1])),
            "position": pa.Column(int, pa.Check.ge(-1)),
            **{
                key: pa.Column(float, pa.Check.in_range(-1.00001, 1.00001), coerce=True)
                for key in FEATURES
            },
        },
        strict=True,
    )
    rows = [
        row for kind, q, expected in QUERIES for row in examples(data["train"], kind, q, expected)
    ]
    frame = schema.validate(pd.DataFrame(rows))
    model = LogisticRegression(class_weight="balanced", random_state=42).fit(
        frame[FEATURES], frame.target
    )
    artifact = {
        "features": FEATURES,
        "weights": model.coef_[0].tolist(),
        "intercept": model.intercept_[0],
        "embedding": MODEL,
        "threshold": MIN_SCORE,
    }
    mlflow.set_tracking_uri((ROOT / "runs").as_uri())
    mlflow.set_experiment("SmartFiles-ranking")
    with mlflow.start_run() as run:
        mlflow.log_params(
            {
                "model": "LogisticRegression",
                "embedding": MODEL,
                "threshold": MIN_SCORE,
                "dataset": hashlib.sha256(raw).hexdigest(),
                "annotations": hashlib.sha256(
                    json.dumps(labels, sort_keys=True).encode()
                ).hexdigest(),
            }
        )
        mlflow.log_dict(artifact, "reranker.json")
        print("Train:", len(rows), "paires,", int(frame.target.sum()), "positives")
        for kind, split in [("image", "validation"), ("video", "test")]:
            prompts = data["prompts"][kind]
            if not all(q in labels for q in prompts):
                print(
                    split,
                    sum(q in labels for q in prompts),
                    "/",
                    len(prompts),
                    "requêtes vérifiées",
                )
                continue
            valid = {f["path"] for f in data["evaluation"]["files"] if f["category"] == kind}
            if any(not isinstance(labels[q], list) or not set(labels[q]) <= valid for q in prompts):
                raise ValueError("Annotations incompatibles avec le corpus.")
            records = [
                row for q in prompts for row in examples(data["evaluation"], kind, q, labels[q])
            ]
            scores = metrics(schema.validate(pd.DataFrame(records)), model)
            print(split, scores)
            mlflow.log_metrics({f"{split}_{key}": value for key, value in scores.items()})
        print("MLflow", run.info.run_id)
    from filelock import FileLock

    from scripts.registry import activate, client_for, register

    with FileLock(str(ROOT / "registry.lock"), timeout=10):
        candidate = ROOT / "candidate.json"
        candidate.write_text(json.dumps(artifact, indent=2), encoding="utf-8")
        client = client_for(ROOT)
        version = register(ROOT, client, candidate, run.info.run_id)
        print("Version candidate", version)
        if not (ROOT / "reranker.json").exists():
            activate(ROOT, client, version)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "train"])
    if parser.parse_args().action == "prepare":
        prepare()
    else:
        train()
