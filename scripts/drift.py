# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["evidently>=0.7,<0.8", "pandas>=2.2,<3"]
# ///
"""Compare two score windows of a single version, or run an explicit simulation."""

import argparse
import random
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd
from evidently import Report
from evidently.presets import DataDriftPreset

ROOT = Path(__file__).resolve().parents[1] / "instance/ranking"


def windows(simulate, size):
    if simulate:
        generator = random.Random(42)
        return (
            "simulation",
            [generator.betavariate(5, 2) for _ in range(size)],
            [generator.betavariate(2, 5) for _ in range(size)],
        )
    with closing(
        sqlite3.connect((ROOT / "predictions.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as conn:
        rows = conn.execute(
            """SELECT model_version,probability FROM predictions
            WHERE model_version=(SELECT model_version FROM predictions ORDER BY rowid DESC LIMIT 1)
            ORDER BY rowid DESC LIMIT ?""",
            (size * 2,),
        ).fetchall()
    if len(rows) < size * 2:
        raise SystemExit(
            f"Seulement {len(rows)} scores disponibles, {size * 2} nécessaires pour une version."
        )
    values = [row[1] for row in reversed(rows)]
    return "observations-" + rows[0][0], values[:size], values[size:]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate", action="store_true")
    parser.add_argument("--size", type=int, default=100)
    args = parser.parse_args()
    if args.size < 30:
        parser.error("Au moins 30 scores par fenêtre.")
    label, baseline, recent = windows(args.simulate, args.size)
    reference = pd.DataFrame({"probability": baseline})
    current = pd.DataFrame({"probability": recent})
    report = Report([DataDriftPreset()]).run(reference_data=reference, current_data=current)
    ROOT.mkdir(parents=True, exist_ok=True)
    report.save_html(str(ROOT / f"drift-{label}.html"))
    report.save_json(str(ROOT / f"drift-{label}.json"))
    print(
        label,
        args.size,
        "scores par fenêtre, moyennes",
        round(reference.probability.mean(), 3),
        round(current.probability.mean(), 3),
    )
