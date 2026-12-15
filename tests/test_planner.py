import pytest

from smartfiles.planner import decode_plan, group_plan


def group(kind, subjects):
    return {"kind": kind, "subjects": subjects, "comparison": "none", "pages": 0}


def test_ollama_group_plan_uses_schema_and_checks_bounds(monkeypatch):
    def proposal(prompt, instructions, *, schema):
        assert schema["properties"]["groups"]["maxItems"] == 6
        return {
            "groups": [
                dict(group("pdf", []), comparison="lte", pages=2),
                group("image", ["chaussures", "vêtements"]),
                group("video", ["guitare"]),
            ]
        }

    monkeypatch.setattr("smartfiles.planner.ask_ollama", proposal)
    plan = group_plan(
        "Pourrais-tu classer les PDF de moins de deux pages, les images de chaussures ou vêtements et les vidéos de guitare ?",
        None,
    )
    assert plan[0]["criteria"]["max_pages"] == 1
    assert plan[1]["criteria"]["subjects"] == ["chaussures", "vêtements"]
    assert all(item["criteria"]["operation"] == "group" for item in plan)
    assert all(item["planner"] == "ollama" for item in plan)


@pytest.mark.parametrize(
    "proposal",
    [
        [],
        [group("video", ["chien"])],
        [dict(group("pdf", []), destination="../outside")],
        [dict(group("image", []), comparison="lt", pages=2)],
        [group("pdf", [])] * 2,
        [dict(group("pdf", []), pages=True)],
        [dict(group("pdf", []), operation="delete")],
    ],
)
def test_invalid_or_missing_groups_are_rejected(proposal):
    with pytest.raises(ValueError):
        decode_plan({"groups": proposal}, "les pdf et les images")


def test_explicit_search_bypasses_group_planner():
    assert group_plan("Regroupe les vidéos de chiens", "search") is None


def test_ignore_hallucinated_and_repeated_keywords():
    result = {
        "groups": [
            dict(group("pdf", ["pdf", "moins de deux pages"]), comparison="lt", pages=2),
            group("image", ["chat", "chien"]),
            group("video", ["guitare", "guitares"]),
        ]
    }
    plan = decode_plan(
        result, "les pdf de moins de deux pages, les photos de chats et les videos de guitare"
    )
    assert [g["criteria"]["keywords"] for g in plan] == ["", "chat", "guitare"]
