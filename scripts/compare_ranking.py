"""Reproducible, exploratory benchmark. Never promote or overwrite a model."""

import hashlib
import json
import os

import numpy as np
import pandas as pd
import pandera.pandas as pa
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import LeaveOneGroupOut
from sklearn.tree import DecisionTreeClassifier

from scripts.evaluate_selection import QUERIES, evaluate
from scripts.ranking import FEATURES, ROOT, examples
from smartfiles.semantic import MIN_SCORE, MODEL, _embed

# Related prompts must not be split over train and holdout.
FAMILIES = {
    "chien": "chien",
    "canidé avec collier": "chien",
    "animal de compagnie": "chien",
    "voilier": "voilier",
    "embarcation à voiles": "voilier",
    "bicyclette au cadre rouge": "vélo",
    "chat sur un canapé": "chat",
    "skieur sur une piste enneigée": "skieur",
}


def cross_validate(frame, classifier, columns):
    """Predict every pair once. Files can recur, query families cannot."""
    scores = np.full(len(frame), np.nan)
    groups = frame["query"].map(FAMILIES)
    if groups.isna().any():
        raise ValueError("Chaque requête doit avoir une famille explicite.")
    records = []
    for train, test in LeaveOneGroupOut().split(frame, groups=groups):
        model = clone(classifier)
        model.fit(frame.iloc[train][columns], frame.iloc[train].target)
        scores[test] = model.predict_proba(frame.iloc[test][columns])[:, 1]
        records.append(
            {
                "famille": groups.iloc[test[0]],
                "apprentissage": len(train),
                "evaluation": len(test),
                "positifs": int(frame.iloc[test].target.sum()),
            }
        )
    if not np.isfinite(scores).all():
        raise ValueError("Score absent.")
    target = frame.target
    prediction = scores >= 0.5
    tn, fp, fn, tp = confusion_matrix(target, prediction, labels=[0, 1]).ravel()
    top1 = []
    for _, group in frame.assign(score=scores).groupby("query"):
        if not group.target.sum():
            continue
        candidates = group[group.position >= 0].sort_values(
            ["score", "position"], ascending=[False, True]
        )
        top1.append(int(candidates.iloc[0].target) if len(candidates) else 0)
    return (
        {
            "precision": float(precision_score(target, prediction, zero_division=0)),
            "rappel": float(recall_score(target, prediction, zero_division=0)),
            "F1": float(f1_score(target, prediction, zero_division=0)),
            "AP": float(average_precision_score(target, scores)),
            "top1_hybride": float(np.mean(top1)),
            "VP": int(tp),
            "FP": int(fp),
            "FN": int(fn),
            "VN": int(tn),
        },
        records,
        scores,
    )


def main():
    os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
    os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
    import mlflow

    raw = (ROOT / "dataset.json").read_bytes()
    data = json.loads(raw)["train"]
    _embed([QUERIES[0][1]], timeout=180)
    rows = [row for kind, q, expected in QUERIES for row in examples(data, kind, q, expected)]
    frame = pa.DataFrameSchema(
        {
            "query": pa.Column(str, pa.Check.isin(list(FAMILIES))),
            "target": pa.Column(int, pa.Check.isin([0, 1])),
            "position": pa.Column(int, pa.Check.ge(-1)),
            **{
                k: pa.Column(float, pa.Check.in_range(-1.00001, 1.00001), coerce=True)
                for k in FEATURES
            },
        },
        strict=True,
    ).validate(pd.DataFrame(rows))
    retrieval = evaluate(data)
    if not all(q["status"] == "used" for q in retrieval["hybrid"]["queries"]):
        raise RuntimeError("Recherche hybride incomplète.")
    common = {
        "dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "embedding": MODEL,
        "seuil_hybride": MIN_SCORE,
        "paires": len(frame),
        "positifs": int(frame.target.sum()),
        "requetes": frame["query"].nunique(),
        "medias": len(data["files"]),
    }
    mlflow.set_tracking_uri((ROOT / "runs").as_uri())
    experiment = mlflow.set_experiment("SmartFiles-comparaison")
    print("Comparaison", experiment.experiment_id)
    summary = {"experience": experiment.experiment_id, "corpus": common, "modeles": []}
    logistic = LogisticRegression(class_weight="balanced", random_state=42)
    models = [
        ("01 · Fréquence de référence", DummyClassifier(strategy="prior"), FEATURES),
        ("02 · Logistique sémantique", logistic, ["semantic"]),
        (
            "03 · Arbre de décision",
            DecisionTreeClassifier(max_depth=2, class_weight="balanced", random_state=42),
            FEATURES,
        ),
        ("04 · Logistique à quatre signaux", logistic, FEATURES),
    ]
    for name, model, columns in models:
        metrics, folds, scores = cross_validate(frame, model, columns)
        with mlflow.start_run(
            run_name=name,
            description="Diagnostic hors pli sur Demo. Une famille de requêtes exclue à chaque pli. Médias réutilisés. Aucun résultat sur le lot privé. Pas de promotion.",
        ) as run:
            mlflow.log_params(
                {
                    **common,
                    "modele": type(model).__name__,
                    "variables": ",".join(columns),
                    "validation": "5 familles exclues tour à tour",
                    "seuil_diagnostic": 0.5,
                    **{
                        k: v
                        for k, v in model.get_params().items()
                        if k
                        in ("C", "max_depth", "class_weight", "strategy", "random_state", "solver")
                    },
                }
            )
            mlflow.log_metrics(metrics)
            mlflow.log_dict({"plis": folds}, "plis.json")
            details = frame[["query", "position", "target"]].copy()
            details["score_hors_pli"] = scores.round(6)
            mlflow.log_text(details.to_csv(index=False), "predictions.csv")
            if name.startswith("04"):
                refit = clone(model).fit(frame[columns], frame.target)
                deployed = (ROOT / "reranker.json").read_bytes()
                active = json.loads(deployed)
                same = (
                    active["features"] == columns
                    and np.allclose(refit.coef_[0], active["weights"])
                    and np.isclose(refit.intercept_[0], active["intercept"])
                )
                summary["identique"] = bool(same)
                summary["version"] = hashlib.sha256(deployed).hexdigest()[:16]
                mlflow.set_tags(
                    {
                        "version_locale": summary["version"],
                        "coefficients_reproduits": str(bool(same)),
                    }
                )
                mlflow.log_dict(
                    {
                        "variables": columns,
                        "poids": refit.coef_[0].tolist(),
                        "constante": float(refit.intercept_[0]),
                    },
                    "ajustement_complet.json",
                )
            summary["modeles"].append({"nom": name, "run": run.info.run_id, **metrics})
            print(name, metrics, flush=True)
    search = mlflow.set_experiment("SmartFiles-recherche")
    summary["recherche"] = search.experiment_id
    summary["moteurs"] = {}
    for method, report in retrieval.items():
        name = "Mots exacts" if method == "lexical" else "Recherche hybride"
        with mlflow.start_run(
            run_name=name,
            description="Résultats directs sur les huit requêtes de Demo, avant reclassement.",
        ) as run:
            mlflow.log_params(
                {
                    "methode": method,
                    "dataset_sha256": common["dataset_sha256"],
                    "requetes": len(QUERIES),
                }
            )
            metrics = {k: report[k] for k in ("precision", "recall", "exact_sets")}
            metrics["faux_positifs"] = sum(len(q["false_positives"]) for q in report["queries"])
            metrics["manques"] = sum(len(q["missed"]) for q in report["queries"])
            mlflow.log_metrics(metrics)
            mlflow.log_dict(report, "resultats_demo.json")
            summary["moteurs"][method] = {"run": run.info.run_id, **metrics}
            print(name, metrics, flush=True)
    (ROOT / "comparaison.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Modèle local reproduit", summary["identique"], summary["version"])


if __name__ == "__main__":
    main()
