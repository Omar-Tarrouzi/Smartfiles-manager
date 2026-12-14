from pathlib import Path

from conftest import login, run_scan


def test_preview_is_limited_to_owned_current_inventory(client, headers, app, monkeypatch):
    library_api = "/api/v1/libraries/1/inventory"
    assert client.get(library_api, headers=headers).json == {"inventory": None}
    result = run_scan(client, headers).json
    bob = login(client, "bob")
    assert client.get(library_api, headers=bob).status_code == 404
    assert client.get(library_api, headers=headers).json["inventory"]["id"] == result["id"]
    path = f"/api/v1/scans/{result['id']}/file"
    assert client.get(path, query_string={"path": "notes.TXT"}).status_code == 401
    assert client.get(path, headers=bob, query_string={"path": "notes.TXT"}).status_code == 404
    for outside in ("../bob/private.txt", ".env", "sub/../notes.TXT"):
        assert client.get(path, headers=headers, query_string={"path": outside}).status_code == 404
    response = client.get(path, headers=headers, query_string={"path": "notes.TXT"})
    assert response.status_code == 200 and response.data == b"abc"
    assert response.mimetype == "application/octet-stream"
    assert response.headers["Cache-Control"] == "no-store"

    monkeypatch.setattr("smartfiles.file_preview.MAX_BYTES", 2)
    assert client.get(path, headers=headers, query_string={"path": "notes.TXT"}).status_code == 413
    changed = Path(app.config["ALLOWED_ROOTS"][0]) / "alice" / "notes.TXT"
    changed.write_text("changed", encoding="utf-8")
    assert client.get(path, headers=headers, query_string={"path": "notes.TXT"}).status_code == 409


def test_pdf_text_and_thumbnail(client, headers, app):
    from io import BytesIO

    from PIL import Image
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    root = Path(app.config["ALLOWED_ROOTS"][0]) / "alice"
    Image.new("RGB", (900, 600)).save(root / "photo.jpg")
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 100 Td (Un reseau de neurones) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(root / "cours.pdf")
    scan = run_scan(client, headers).json
    base = f"/api/v1/scans/{scan['id']}"
    body = {"query": "Réseau de NEURONES"}
    assert (
        client.post(base + "/pdf-search", headers=login(client, "bob"), json=body).status_code
        == 404
    )
    result = client.post(base + "/pdf-search", headers=headers, json=body).json
    assert result["items"] == [{"path": "cours.pdf", "page": 2, "excerpt": "Un reseau de neurones"}]
    data = client.get(
        base + "/file", headers=headers, query_string={"path": "photo.jpg", "thumbnail": "1"}
    ).data
    assert Image.open(BytesIO(data)).size == (420, 280)
    (root / "cours.pdf").write_bytes(b"changed")
    assert client.post(base + "/pdf-search", headers=headers, json=body).json["skipped"] == 1
