"""Catalogue constraints must be deterministic across the guided and free-text flows."""

import pytest

from smartfiles.catalog import search
from smartfiles.group_plan import guided_plan, rule_plan
from smartfiles.planner import group_plan
from smartfiles.selection import validate


def test_search_checks_both_page_and_size_bounds(app):
    report = {
        "files": [
            {
                "path": f"{i}.pdf",
                "extension": ".pdf",
                "category": "document",
                "pages": pages,
                "size_bytes": size,
                "modified_at": "2026-01-01",
            }
            for i, (pages, size) in enumerate(((2, 1024), (1, 1024), (None, 100), (2, 1025)))
        ],
        "truncated": False,
    }
    snapshot = {
        "report": report,
        "scan_id": 1,
        "inventory_at": "2026-01-01",
        "library_name": "Exemple",
    }
    with app.app_context():
        response = search(snapshot, {"prompt": "Trouve les PDF de 2 pages et de 1 Kio maximum"})
    assert response.json["criteria"]["operation"] == "search"
    assert [row["path"] for row in response.json["items"]] == ["0.pdf"]


def test_limits_keep_subjects_and_named_folders():
    photos, videos = rule_plan(
        "Mets les images de vêtements et chaussures de moins de 5 Mo dans « Mode » et les vidéos avec une guitare ≥ 2 Mio dans « Scène »",
        None,
    )
    assert photos["destination"] == "Mode"
    assert photos["criteria"]["subjects"] == ["vetements", "chaussures"]
    assert photos["criteria"]["max_bytes"] == 5 * 1024**2 - 1
    assert videos["destination"] == "Scène"
    assert videos["criteria"]["keywords"] == "guitare"
    assert videos["criteria"]["min_bytes"] == 2 * 1024**2


def test_bad_bounds_are_not_reinterpreted_by_a_model():
    with pytest.raises(ValueError, match="minimum dépasse"):
        group_plan("Regroupe les PDF entre 9 et 2 pages", None)


def test_punctuation_cannot_match_every_file():
    with pytest.raises(ValueError, match="mot ou chiffre"):
        validate({"operation": "delete", "kind": "image", "keywords": "***"})


def test_size_can_be_a_criterion_across_all_kinds():
    grouped = guided_plan([{"kind": "any", "min_bytes": 123, "destination": "Gros fichiers"}])
    assert grouped[0]["criteria"]["min_bytes"] == 123


def test_free_search_and_guided_search_agree_on_alternatives(app):
    files = [
        {
            "path": name,
            "extension": ".jpg",
            "category": "image",
            "size_bytes": 120,
            "modified_at": "2026-01-01",
        }
        for name in ("vêtement.jpg", "chaussures.jpg", "plage.jpg")
    ]
    snapshot = {
        "report": {"files": files, "truncated": False},
        "scan_id": 1,
        "inventory_at": "2026-01-01",
        "library_name": "Exemple",
    }
    with app.app_context():
        for query in (
            {"prompt": "Trouve les photos de vêtements ou de chaussures"},
            {"operation": "search", "kind": "image", "keywords": "vêtements / chaussures"},
        ):
            result = search(snapshot, query)
            assert [row["path"] for row in result.json["items"]] == [
                "vêtement.jpg",
                "chaussures.jpg",
            ]


def test_abbreviated_bound_is_not_a_keyword_or_exact_count():
    (group,) = rule_plan("Regroupe les PDF de max 2 pages et sur le sport", None)
    assert group["criteria"]["keywords"] == "sport"
    assert group["criteria"]["max_pages"] == 2
    assert "min_pages" not in group["criteria"]
