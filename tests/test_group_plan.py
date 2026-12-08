from pypdf import PdfWriter

from smartfiles.extensions import db
from smartfiles.models import Scan
from smartfiles.scanner import analyze


def test_group_pdf_lengths_and_clothing(client, headers, app, tmp_path):
    for filename, count in (("court.pdf", 1), ("long.pdf", 3)):
        writer = PdfWriter()
        for _ in range(count):
            writer.add_blank_page(width=100, height=100)
        writer.write(tmp_path / filename)
    (tmp_path / "illisible.pdf").write_bytes(b"bad")
    (tmp_path / "vetements.jpg").write_bytes(b"fixture")
    (tmp_path / "budget.txt").write_text("PDF")
    report = analyze(tmp_path)
    with app.app_context():
        db.session.add(Scan(library_id=1, duration_ms=1, report=report))
        db.session.commit()
    for wording, expected in (
        ("moins d'une page", [[], ["court.pdf", "long.pdf"]]),
        ("une page maximum", [["court.pdf"], ["long.pdf"]]),
    ):
        prompt = f"regroupe les pdf courts ({wording}) dans un dossier, les longs dans un autre, les photos de clothes dans un autre"
        response = client.post(
            "/api/v1/libraries/1/selection", headers=headers, json={"prompt": prompt}
        )
        assert response.status_code == 200
        assert response.json["unknown_pdf_pages"] == 1
        groups = response.json["groups"]
        assert [[i["path"] for i in g["items"]] for g in groups] == expected + [["vetements.jpg"]]
        assert len({g["destination"] for g in groups}) == 3


def test_multiword_descriptions_match_visual_inventory_by_kind(client, headers, app, tmp_path):
    for filename in ("VID_001.mp4", "IMG_001.jpg", "budget annuel.xlsx"):
        (tmp_path / filename).touch()
    report = analyze(tmp_path)
    report["vision"] = {
        "items": [
            {"path": "VID_001.mp4", "description": "Guitare électrique sur scène."},
            {"path": "IMG_001.jpg", "description": "Vélo rouge à côté d’une guitare électrique."},
        ]
    }
    with app.app_context():
        db.session.add(Scan(library_id=1, duration_ms=1, report=report))
        db.session.commit()
    endpoint = "/api/v1/libraries/1/selection"
    prompt = "Regroupe les vidéos avec une guitare, les photos montrant un vélo rouge et les tableurs de budget annuel"
    response = client.post(endpoint, headers=headers, json={"prompt": prompt})
    assert response.status_code == 200
    groups = response.json["groups"]
    assert [[i["path"] for i in g["items"]] for g in groups] == [
        ["VID_001.mp4"],
        ["IMG_001.jpg"],
        ["budget annuel.xlsx"],
    ]
    lone = client.post(
        endpoint,
        headers=headers,
        json={"prompt": "Regroupe les vidéos avec une guitare électrique"},
    )
    assert [i["path"] for i in lone.json["items"]] == ["VID_001.mp4"]


def test_pdf_maximum_and_final_group_with_two_subjects(client, headers, app, tmp_path, monkeypatch):
    for count in (1, 2):
        writer = PdfWriter()
        for _ in range(count):
            writer.add_blank_page(width=100, height=100)
        writer.write(tmp_path / f"{count}.pdf")
    for path in ("guitare.mp4", "vêtements.jpg", "chaussure.png", "guitare.jpg", "IMG_2.jpg"):
        (tmp_path / path).touch()
    report = analyze(tmp_path)
    report["vision"] = {"items": [{"path": "IMG_2.jpg", "description": "Un t-shirt noir."}]}
    with app.app_context():
        db.session.add(Scan(library_id=1, duration_ms=1, report=report))
        db.session.commit()
    monkeypatch.setattr("smartfiles.selection.score", lambda *_: ({}, "used"))
    prompt = (
        "regroupe les pdf ayant une page maximum  dans un dossier , les vidéos avec des "
        "guitares dans un autre  et enfin les images de vétements et chaussures dans un autre dossier"
        "\nInclure les résultats proches par le sens"
    )
    result = client.post(
        "/api/v1/libraries/1/selection", headers=headers, json={"prompt": prompt, "semantic": True}
    )
    assert result.status_code == 200, result.json
    groups = result.json["groups"]
    assert groups[-1]["criteria"]["subjects"] == ["vetements", "chaussures"]
    assert groups[0]["criteria"]["max_pages"] == 1
    assert [{item["path"] for item in group["items"]} for group in groups] == [
        {"1.pdf"},
        {"guitare.mp4"},
        {"vêtements.jpg", "chaussure.png", "IMG_2.jpg"},
    ]
    assert [i["path"] for i in groups[-1]["items"] if i["semantic_match"]] == ["IMG_2.jpg"]

    alternate = client.post(
        "/api/v1/libraries/1/selection",
        headers=headers,
        json={
            "prompt": "met les pdf avec moins de  deux pages  quelque soit leur sujet dans un meme dossier , les images de vétements /chaussures dans un autre et les vidéos avec des guitares dans un troisiéme dossier",
            "semantic": True,
        },
    )
    assert alternate.status_code == 200
    pdf, images, videos = alternate.json["groups"]
    assert pdf["items"] == groups[0]["items"]
    assert images["items"] == groups[2]["items"]
    assert videos["items"] == groups[1]["items"]
    assert images["criteria"]["subjects"] == ["vetements", "chaussures"]
    assert videos["criteria"]["keywords"] == "guitares"
    assert all("/" not in g["destination"] for g in (pdf, images, videos))
