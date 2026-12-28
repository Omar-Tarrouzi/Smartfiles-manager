from conftest import login, run_scan
from test_file_actions import execute, library_root, prepare

from frontend.actions import suggested_name


def test_rename_move_restore(client, headers, app):
    root = library_root(app)
    scan = run_scan(client, headers).json
    bob = login(client, "bob")
    for invalid in ("../secret", "NUL", "file.exe", "notes", ""):
        assert (
            prepare(client, headers, scan, "rename", ["notes.TXT"], names=[invalid]).status_code
            == 409
        )
    plan = prepare(client, headers, scan, "rename", ["notes.TXT"], names=["Résumé"]).json
    assert plan["items"][0]["target"] == "Résumé.TXT"
    assert execute(client, bob, plan).status_code == 404
    target = root / "Résumé.TXT"
    target.write_bytes(b"other")
    assert execute(client, headers, plan).status_code == 409
    assert target.read_bytes() == b"other"
    target.unlink()
    assert execute(client, headers, plan).json["state"] == "completed"
    assert not (root / "notes.TXT").exists()
    assert target.read_bytes() == b"abc"

    def undo(plan):
        return client.post(
            f"/api/v1/actions/{plan['id']}/restore", headers=headers, json={"confirm": True}
        ).json

    assert undo(plan)["state"] == "restored"
    move = prepare(client, headers, scan, "move", ["sub/photo.jpg"], destination="Photos").json
    assert move["items"][0]["target"] == "Photos/photo.jpg"
    assert execute(client, headers, move, {"confirm": False}).status_code == 400
    assert not (root / "Photos").exists()
    assert execute(client, headers, move).json["items"][0]["status"] == "moved"
    original = root / "sub/photo.jpg"
    assert not original.exists()
    original.write_bytes(b"new")
    assert undo(move)["state"] == "partial"
    assert original.read_bytes() == b"new"
    original.unlink()
    assert undo(move)["state"] == "restored"
    assert original.read_bytes() == b"12345"
    assert not (root / "Photos/photo.jpg").exists()


def test_free_requests(client, headers):
    run_scan(client, headers)

    def select(prompt):
        return client.post(
            "/api/v1/libraries/1/selection", headers=headers, json={"prompt": prompt}
        )

    assert select("Renomme mes photos").json["criteria"]["operation"] == "rename"
    assert select("Déplace les images").json["criteria"]["operation"] == "move"
    groups = select(
        "Déplace les PDF de deux pages maximum dans un dossier, les images dans un autre"
    ).json["groups"]
    assert [g["criteria"]["operation"] for g in groups] == ["move", "move"]
    assert groups[0]["criteria"]["max_pages"] == 2
    assert select("Déplace les images puis supprime les vidéos").status_code == 400
    assert select("Regroupe les photos et renomme les vidéos").status_code == 400
    item = {
        "category": "image",
        "description": "Une guitare rouge sur une table",
        "modified_at": "2026-05-01T12:00:00",
    }
    assert suggested_name(item, 3) == "2026-05-01_guitare-rouge-table_003"
