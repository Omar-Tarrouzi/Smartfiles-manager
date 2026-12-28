"""Evaluate fixed media-disjoint splits. Validation chooses one reranker before the final test."""

import argparse
import hashlib
import json
import math
import os
from importlib.metadata import version
from pathlib import Path

from filelock import FileLock

from frontend.annotation_studio import ROOT, atomic, completed, corpus, load_answers
from scripts.ranking import FEATURES, examples
from smartfiles.selection import preview, validate
from smartfiles.semantic import MIN_SCORE, MODEL, _embed

SEED = 42


def partition(data, plan, answers):
    result = {k: [] for k in ("train", "validation", "test")}
    seen = {}
    paths = {item["path"] for item in data["evaluation"]["files"]}
    if (
        len(paths) != len(data["evaluation"]["files"])
        or set(plan["identities"]) != paths
        or set(plan["split"]) != paths
    ):
        raise ValueError("Le protocole ne couvre pas exactement les médias à évaluer.")
    for item in data["evaluation"]["files"]:
        path = item["path"]
        identity = plan["identities"][path]
        split = plan["split"][path]
        if split not in result:
            raise ValueError("Lot d’évaluation inconnu.")
        values = tuple(answers.get(path, {}).get(q) for q in data["prompts"][item["category"]])
        if any(v not in ("yes", "no") for v in values):
            raise ValueError("Terminez les annotations et résolvez les incertitudes dans Studio.")
        if identity in seen:
            if seen[identity] != (split, values):
                raise ValueError(
                    "Un doublon présente des réponses divergentes ou deux lots distincts."
                )
            continue
        seen[identity] = (split, values)
        result[split].append(item)
    for split, items in result.items():
        if {i["category"] for i in items} != {"image", "video"}:
            raise ValueError(f"Lot {split} incomplet.")
    return result


def scores(groups):
    """Macro over positive queries, P@min(5, pool size). Empty queries count separately."""
    totals = []
    negatives = 0
    false_alarms = 0
    for truth, ordered, n in groups:
        if not truth:
            negatives += 1
            false_alarms += int(bool(ordered))
            continue
        hits = [int(p in truth) for p in ordered[:5]]
        ideal = sum(1 / math.log2(i + 2) for i in range(min(5, len(truth))))
        gain = sum(h / math.log2(i + 2) for i, h in enumerate(hits))
        totals.append((sum(hits) / min(5, n), sum(hits) / len(truth), gain / ideal))
    if not totals:
        raise ValueError("Aucune requête positive dans ce lot. Ne pas conclure sur sa qualité.")
    return dict(
        zip(
            ["precision_5", "recall_5", "ndcg_5"],
            [sum(col) / len(totals) for col in zip(*totals, strict=True)],
            strict=True,
        )
    ) | {"positives": len(totals), "negatives": negatives, "false_alarms": false_alarms}


def records(data, files, labels):
    report = {**data["evaluation"], "files": files}
    for kind, queries in data["prompts"].items():
        paths = [f["path"] for f in files if f["category"] == kind]
        for q in queries:
            truth = set(labels[q]).intersection(paths)
            rows = list(examples(report, kind, q, truth))
            if len(rows) != len(paths):
                raise ValueError("Inventaire incomplet")
            yield kind, q, paths, truth, rows, report


def train_rows(data, files, labels):
    return [r for _, _, _, _, rows, _ in records(data, files, labels) for r in rows]


def choose(metrics):
    """Include both baselines and prefer hybrid on exact ties."""
    return max(
        ["hybride", *(k for k in metrics if k != "hybride")], key=lambda k: metrics[k]["ndcg_5"]
    )


def fingerprint(value):
    raw = json.dumps(value, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def validated_training(choice, signature):
    """Reuse the exact validation rows, avoiding a second extraction from Ollama."""
    rows = choice.get("training")
    if (
        choice.get("signature") != signature
        or not rows
        or choice.get("training_sha256") != fingerprint(rows)
        or choose(choice["metrics"]) != choice.get("selected")
    ):
        raise ValueError("Validez d’abord cette version des annotations et du protocole.")
    return rows


def evaluate(final=False):
    import pandas as pd
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.tree import DecisionTreeClassifier

    os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
    import mlflow

    data, plan = corpus(ROOT)
    with FileLock(str(ROOT / "labels.lock"), timeout=5):
        answers = load_answers(ROOT, data, plan)
    sets = partition(data, plan, answers)
    labels = completed(data, answers)
    # A different model configuration or feature extractor requires fresh validation.
    project = Path(__file__).resolve().parents[1]
    sources = [
        "scripts/evaluate_studio.py",
        "scripts/ranking.py",
        "smartfiles/ranking.py",
        "smartfiles/semantic.py",
        "smartfiles/selection.py",
        "smartfiles/vision.py",
    ]
    code = {f: hashlib.sha256((project / f).read_bytes()).hexdigest() for f in sources}
    dependencies = {p: version(p) for p in ("scikit-learn", "pandas", "numpy")}
    signature = fingerprint([plan, answers, MODEL, MIN_SCORE, code, dependencies])
    decision = ROOT / "validation.json"
    lock = ROOT / "test-final.json"
    split = "test" if final else "validation"
    if lock.exists():
        raise ValueError("Test déjà consulté. Utilisez les résultats figés dans test-final.json.")
    if final:
        if not decision.exists():
            raise ValueError("Validez d’abord cette version des annotations.")
        choice = json.loads(decision.read_bytes())
        rows = validated_training(choice, signature)
    _embed([next(iter(labels))], timeout=180)
    if not final:
        rows = [
            {k: row[k] for k in [*FEATURES, "target"]}
            for row in train_rows(data, sets["train"], labels)
        ]
    if {row["target"] for row in rows} != {0, 1}:
        raise ValueError(
            "L’entraînement nécessite au moins un exemple pertinent et un non pertinent."
        )
    train = pd.DataFrame(rows)
    training_hash = fingerprint(rows)
    models = {
        "logistique": LogisticRegression(class_weight="balanced", random_state=SEED),
        "arbre": DecisionTreeClassifier(class_weight="balanced", max_depth=3, random_state=SEED),
        "foret": RandomForestClassifier(
            n_estimators=100, max_depth=4, class_weight="balanced", random_state=SEED
        ),
    }
    methods = (
        ["lexical", "hybride", *models]
        if not final
        else list(dict.fromkeys(["lexical", "hybride", choice["selected"]]))
    )
    for name in methods:
        if name in models:
            models[name].fit(train[FEATURES], train.target)
    results = {name: [] for name in methods}
    for kind, q, paths, truth, rows, report in records(data, sets[split], labels):
        frame = pd.DataFrame(rows, index=paths)
        candidates = frame.loc[frame.position >= 0].sort_values("position")
        criteria = validate({"kind": kind, "operation": "search", "keywords": q})
        for name in methods:
            if name == "lexical":
                order = [
                    f["path"] for f in preview(report, report, criteria, semantic=False)["items"]
                ]
            elif name == "hybride" or candidates.empty:
                order = candidates.index.tolist()
            else:
                prob = models[name].predict_proba(candidates[FEATURES])[:, 1]
                order = (
                    candidates.assign(score=prob)
                    .sort_values("score", ascending=False, kind="stable")
                    .index.tolist()
                )
            results[name].append((truth, order, len(paths)))
    metrics = {key: scores(groups) for key, groups in results.items()}
    # A tie keeps the hybrid baseline. Never use the test to choose a method.
    winner = choice["selected"] if final else choose(metrics)
    report = {
        "signature": signature,
        "selected": winner,
        "metrics": metrics,
        "training_sha256": training_hash,
        "dependencies": dependencies,
    }
    with FileLock(str(ROOT / "labels.lock"), timeout=5):
        if load_answers(ROOT, data, plan) != answers:
            raise ValueError("Les réponses ont changé en cours de calcul. Relancez la validation.")
        if final:
            atomic(lock, report)
        else:
            atomic(decision, {**report, "training": train.to_dict(orient="records")})
    mlflow.set_tracking_uri((ROOT / "runs").as_uri())
    mlflow.set_experiment("SmartFiles-Studio-" + split)
    for name, values in metrics.items():
        with mlflow.start_run(run_name=name):
            mlflow.log_params(
                {
                    "signature": signature,
                    "split": split,
                    "seed": SEED,
                    "training_pairs": len(train),
                    "training_sha256": training_hash,
                    "precision_denominator": "min(5, taille du lot de ce type)",
                    "selection_metric": "ndcg_5",
                    "sklearn": dependencies["scikit-learn"],
                    "media": len(sets[split]),
                    "selected": winner,
                    "embedding": MODEL,
                    "threshold": MIN_SCORE,
                }
            )
            mlflow.log_metrics(values)
            if name in models:
                mlflow.log_dict(models[name].get_params(), "parametres.json")
            mlflow.log_dict(report, "evaluation.json")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--test", action="store_true", help="Consulter une fois le lot final après validation"
    )
    args = parser.parse_args()
    with FileLock(str(ROOT / "eval.lock"), timeout=1):
        try:
            evaluate(args.test)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
