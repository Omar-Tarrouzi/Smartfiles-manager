"""Recompute the published metrics with standard Python. No user data or training."""

import csv
import json
import math
from pathlib import Path

PROOFS = Path(__file__).resolve().parent / "preuves"


def compare(expected, **observed):
    for metric, value in observed.items():
        if not math.isclose(expected[metric], value, abs_tol=1e-6):
            raise ValueError(f"{metric} · calcul {value}, rapport {expected[metric]}")


def verify():
    report = json.loads((PROOFS / "comparaison.json").read_bytes())
    corpus = report["corpus"]
    for engine in ("lexical", "hybrid"):
        data = json.loads((PROOFS / f"recherche-{engine}.json").read_bytes())
        queries = data["queries"]
        exact = sum(not (q["false_positives"] or q["missed"]) for q in queries)
        fp = sum(len(q["false_positives"]) for q in queries)
        tp = sum(len(q["found"]) for q in queries) - fp
        fn = sum(len(q["missed"]) for q in queries)
        compare(corpus, requetes=len(queries), positifs=tp + fn)
        compare(
            data,
            exact_sets=exact,
            precision=round(tp / (tp + fp), 3),
            recall=round(tp / (tp + fn), 3),
        )
        print(f"{engine} · rappel {tp}/{tp + fn} · groupes exacts {exact}/{len(queries)}")
    for i, model in enumerate(report["modeles"], 1):
        path = PROOFS / f"essai-{i}"
        with (path / "predictions.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        folds = json.loads((path / "plis.json").read_bytes())["plis"]
        if any(f["apprentissage"] + f["evaluation"] != len(rows) for f in folds):
            raise ValueError("Taille de pli incohérente")
        pairs = [(float(r["score_hors_pli"]), int(r["target"])) for r in rows]
        if any(not 0 <= score <= 1 or y not in (0, 1) for score, y in pairs):
            raise ValueError("Score ou annotation hors limites")
        positives = sum(y for _, y in pairs)
        compare(
            corpus, paires=len(rows), positifs=positives, requetes=len({r["query"] for r in rows})
        )
        compare(
            corpus,
            paires=sum(f["evaluation"] for f in folds),
            positifs=sum(f["positifs"] for f in folds),
        )
        tp = sum(score >= 0.5 and y for score, y in pairs)
        fp = sum(score >= 0.5 and not y for score, y in pairs)
        fn = positives - tp
        precision = tp / (tp + fp) if tp + fp else 0
        f1 = 2 * tp / (2 * tp + fp + fn)
        # Group equal scores to compute non-interpolated average precision.
        ap = 0
        for threshold in {score for score, y in pairs if y}:
            selected = [y for score, y in pairs if score >= threshold]
            hits = sum(y for score, y in pairs if score == threshold)
            ap += hits / positives * sum(selected) / len(selected)
        compare(
            model,
            VP=tp,
            FP=fp,
            FN=fn,
            VN=len(rows) - positives - fp,
            precision=precision,
            rappel=tp / positives,
            F1=f1,
            AP=ap,
        )
        print(f"{model['nom']} · F1 {f1:.3f} · AP {ap:.3f} · {fn} faux négatifs")


if __name__ == "__main__":
    verify()
