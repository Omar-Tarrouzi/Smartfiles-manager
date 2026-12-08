"""Compare exact-word and hybrid retrieval on the annotated SmartFiles Demo."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from smartfiles.selection import preview, validate

DOGS = {"00-test/CLIP_101.mp4", "00-test/CLIP_102.mp4"}
BOAT = {"vision/VID_042.mp4"}
BIKE = {"vision/IMG_001.jpg"}
QUERIES = (
    ("video", "chien", DOGS),
    ("video", "canidé avec collier", DOGS),
    ("video", "animal de compagnie", DOGS),
    ("video", "voilier", BOAT),
    ("video", "embarcation à voiles", BOAT),
    ("image", "bicyclette au cadre rouge", BIKE),
    ("video", "chat sur un canapé", set()),
    ("video", "skieur sur une piste enneigée", set()),
)


def evaluate(report):
    measures = {}
    for semantic in (False, True):
        rows = []
        total_tp = total_fp = total_fn = 0
        for kind, keyword, expected in QUERIES:
            criteria = validate({"operation": "search", "kind": kind, "keywords": keyword})
            start = perf_counter()
            result = preview(report, report, criteria, semantic=semantic)
            elapsed = perf_counter() - start
            actual = {item["path"] for item in result["items"]}
            total_tp += len(actual & expected)
            total_fp += len(actual - expected)
            total_fn += len(expected - actual)
            rows.append(
                {
                    "query": keyword,
                    "status": result["semantic_status"],
                    "seconds": round(elapsed, 3),
                    "found": sorted(actual),
                    "false_positives": sorted(actual - expected),
                    "missed": sorted(expected - actual),
                }
            )
        measures["hybrid" if semantic else "lexical"] = {
            "precision": round(total_tp / (total_tp + total_fp), 3)
            if total_tp + total_fp
            else None,
            "recall": round(total_tp / (total_tp + total_fn), 3),
            "exact_sets": sum(not row["false_positives"] and not row["missed"] for row in rows),
            "queries": rows,
        }
    return measures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Rapport JSON de l’inventaire visuel Demo")
    args = parser.parse_args()
    data = json.loads(args.report.read_text(encoding="utf-8-sig"))
    report = data.get("report", data)
    indexed = {
        item["path"] for item in report.get("vision", {}).get("items", []) if "error" not in item
    }
    if not DOGS | BOAT | BIKE <= indexed:
        parser.error("Le rapport doit contenir les quatre médias Demo décrits.")
    print(json.dumps(evaluate(report), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
