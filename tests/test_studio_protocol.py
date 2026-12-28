"""Protocol invariants without a model, real media, or network access."""

import pytest

from scripts.evaluate_studio import choose, fingerprint, partition, scores, validated_training


def test_single_source_splitting():
    paths = ["aa", "bb", "cc", "dd", "ee", "ff", "gg"]
    data = {
        "evaluation": {
            "files": [
                {"path": p, "category": "image" if i % 2 == 0 else "video"}
                for i, p in enumerate(paths)
            ]
        },
        "prompts": {"image": ["robe"], "video": ["bateau"]},
    }
    answers = {p: {"robe": "no", "bateau": "yes"} for p in paths}
    plan = {
        "identities": {p: p for p in paths},
        "split": dict(
            zip(paths, ["train"] * 2 + ["validation"] * 2 + ["test"] * 2 + ["train"], strict=True)
        ),
    }
    plan["identities"]["gg"] = "aa"
    assert len(partition(data, plan, answers)["train"]) == 2
    plan["split"]["gg"] = "test"
    with pytest.raises(ValueError, match="doublon"):
        partition(data, plan, answers)
    plan["split"]["gg"] = "train"
    answers["gg"]["robe"] = "yes"
    with pytest.raises(ValueError, match="doublon"):
        partition(data, plan, answers)
    answers["gg"]["robe"] = "unsure"
    with pytest.raises(ValueError, match="annotations"):
        partition(data, plan, answers)


def test_empty_queries_and_short_lists():
    result = scores([({"b"}, ["a", "b"], 2), (set(), ["a"], 2)])
    assert result["precision_5"] == 0.5
    assert result["recall_5"] == 1
    assert result["ndcg_5"] == pytest.approx(0.63092975)
    assert result["false_alarms"] == 1
    with pytest.raises(ValueError, match="positive"):
        scores([(set(), [], 3)])


def test_validation_freezes_the_winning_method_and_numeric_features():
    metrics = {"lexical": {"ndcg_5": 0.5}, "hybride": {"ndcg_5": 0.5}, "arbre": {"ndcg_5": 0.5}}
    assert choose(metrics) == "hybride"
    metrics["lexical"]["ndcg_5"] = 0.8
    assert choose(metrics) == "lexical"
    rows = [{"semantic": 0.7, "target": 1}]
    choice = {
        "signature": "sig",
        "training": rows,
        "training_sha256": fingerprint(rows),
        "metrics": metrics,
        "selected": "lexical",
    }
    assert validated_training(choice, "sig") == rows
    with pytest.raises(ValueError):
        validated_training(choice, "different")
    rows[0]["semantic"] = 0.5
    with pytest.raises(ValueError):
        validated_training(choice, "sig")
