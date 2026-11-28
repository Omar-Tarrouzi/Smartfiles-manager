import io

from conftest import login, wait_job
from PIL import Image
from smartfiles_ai import VisionError, image_bytes

from smartfiles.vision import OllamaVision


def test_vision_job_decodes_real_photo_and_is_private(client, headers, app, monkeypatch):
    from pathlib import Path

    root = Path(app.config["ALLOWED_ROOTS"][0]) / "alice"
    photo = root / "IMG_001.png"
    Image.new("RGB", (1600, 1000), "orange").save(photo)
    original = photo.read_bytes()

    def describe(_self, data, *, timeout):
        assert timeout > 0
        with Image.open(io.BytesIO(data)) as frame:
            assert frame.format == "JPEG"
            assert frame.size == (768, 480)
        return {"description": "Une image orange.", "tags": ["orange"]}

    monkeypatch.setattr(OllamaVision, "model_digest", lambda *_: "test-digest")
    monkeypatch.setattr(OllamaVision, "describe", describe)

    route = "/api/v1/libraries/1/vision-jobs"
    assert client.post(route, json={}).status_code == 401
    assert client.post(route, json={"path": str(photo)}, headers=headers).status_code == 400
    bob = login(client, "bob")
    assert client.post(route, json={}, headers=bob).status_code == 404
    request = client.post(route, json={}, headers=headers)
    assert request.status_code == 202
    job = wait_job(client, headers, request.json["id"])
    assert job["state"] == "completed", job
    assert job["mode"] == "vision" and job["processed_media"] == 2 and job["total_media"] == 2
    path = f"/api/v1/scans/{job['scan_id']}"
    assert client.get(path, headers=bob).status_code == 404
    report = client.get(path, headers=headers).json["report"]
    assert report["vision"]["model_digest"] == "test-digest"
    image, broken = report["vision"]["items"]
    assert image["path"] == photo.name and image["description"] == "Une image orange."
    assert broken["path"] == "sub/photo.jpg" and "error" in broken
    assert str(root) not in str(report)
    assert photo.read_bytes() == original


def test_retry_preserves_vision_mode_when_ollama_is_unavailable(client, headers, app, monkeypatch):
    def offline(*_):
        raise VisionError("Ollama local est injoignable.")

    monkeypatch.setattr(OllamaVision, "model_digest", offline)
    start = client.post("/api/v1/libraries/1/vision-jobs", json={}, headers=headers)
    failed = wait_job(client, headers, start.json["id"])
    assert failed["state"] == "failed" and "injoignable" in failed["error"]
    assert failed["scan_id"] is None
    app.extensions["job_runner"].future.result(timeout=5)
    retry = client.post(f"/api/v1/jobs/{failed['id']}/retry", json={}, headers=headers)
    assert retry.status_code == 202
    assert retry.json["mode"] == "vision"


def test_image_preprocessing_keeps_exif_orientation(tmp_path):
    source = tmp_path / "phone.jpg"
    image = Image.new("RGB", (120, 60), "navy")
    image.getexif()[274] = 6
    image.save(source, exif=image.getexif())
    with Image.open(io.BytesIO(image_bytes(source))) as normalized:
        assert normalized.size == (60, 120)


def test_vision_describes_more_than_four_and_reuses_unchanged_media(tmp_path, monkeypatch):
    import time

    from smartfiles.scanner import analyze
    from smartfiles.vision import describe_inventory

    calls = []
    monkeypatch.setattr(OllamaVision, "model_digest", lambda *_: "same-model")
    monkeypatch.setattr(
        OllamaVision,
        "describe",
        lambda *_, **__: calls.append(1) or {"description": "Image orange", "tags": ["orange"]},
    )
    for index in range(6):
        Image.new("RGB", (28, 28), "orange").save(tmp_path / f"test-{index}.png")
    config = {"OLLAMA_MODEL": "test", "FFMPEG": "unused", "FFPROBE": "unused"}

    def run(previous):
        report = analyze(tmp_path)
        end = time.monotonic() + 20
        report["vision"] = describe_inventory(
            tmp_path,
            report["files"],
            previous=previous,
            config=config,
            remaining=lambda: end - time.monotonic(),
            checkpoint=lambda **_: None,
        )
        return report

    first = run({})
    assert len(first["vision"]["items"]) == len(calls) == 6
    Image.new("RGB", (50, 50), "blue").save(tmp_path / "test-0.png")
    second = run(first)
    assert second["vision"]["reused_media"] == 5 and len(calls) == 7
