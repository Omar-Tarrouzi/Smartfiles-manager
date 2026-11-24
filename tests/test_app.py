from pathlib import Path

import pytest
from conftest import run_scan

from smartfiles import create_app
from smartfiles.extensions import db
from smartfiles.models import Library, User
from smartfiles.safety import allowed_folder


def test_public_pages_do_not_disclose_roots(client, app):
    page = client.get("/")
    assert page.status_code == 200
    assert app.config["ALLOWED_ROOTS"][0] not in page.text
    assert client.get("/health").json["version"] == "0.3.0"
    assert client.post("/scan", json={"path": app.config["ALLOWED_ROOTS"][0]}).status_code == 410
    assert client.get("/", headers={"Host": "hostile.example"}).status_code == 400


def test_recursive_read_only_scan(client, headers, app):
    root = Path(app.config["ALLOWED_ROOTS"][0]) / "alice"
    before = {str(p): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    response = run_scan(client, headers)
    assert response.status_code == 200
    data = response.json["report"]
    assert data["total_files"] == 2
    assert data["total_size_bytes"] == 8
    assert data["categories"]["document"]["count"] == 1
    assert {f["path"] for f in data["files"]} == {"notes.TXT", "sub/photo.jpg"}
    assert "folder" not in data
    assert before == {str(p): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("payload", [None, [], {"path": "C:/"}, {"max_files": 999999}])
def test_client_cannot_supply_scan_paths(client, headers, payload):
    assert (
        client.post("/api/v1/libraries/1/scans", json=payload, headers=headers).status_code == 400
    )


def test_paths_outside_roots_and_excluded(app):
    root = Path(app.config["ALLOWED_ROOTS"][0])
    sibling = root.parent / "allowed-other"
    sibling.mkdir()
    for path in (root.parent, sibling, root / "..", root / "alice" / ".git"):
        with pytest.raises(PermissionError):
            allowed_folder(str(path), [str(root)])
    with pytest.raises(ValueError):
        allowed_folder("relative", [str(root)])
    with pytest.raises(ValueError):
        allowed_folder(str(root / "alice" / "notes.TXT"), [str(root)])


def test_root_is_revalidated(client, headers, app):
    app.config["ALLOWED_ROOTS"] = [str(Path(app.config["ALLOWED_ROOTS"][0]) / "bob")]
    assert client.post("/api/v1/libraries/1/scans", json={}, headers=headers).status_code == 403
    assert client.get("/api/v1/history", headers=headers).json["items"] == []


def test_limit_empty_and_inaccessible(client, headers, app):
    app.config["MAX_FILES"] = 1
    data = run_scan(client, headers).json["report"]
    assert data["truncated"] and data["total_files"] == 1
    empty = Path(app.config["ALLOWED_ROOTS"][0]) / "empty"
    empty.mkdir()
    with app.app_context():
        db.session.get(Library, 1).root_path = str(empty)
        db.session.commit()
    data = run_scan(client, headers).json["report"]
    assert data["total_files"] == 0 and not data["truncated"]
    empty.rmdir()
    assert client.post("/api/v1/libraries/1/scans", json={}, headers=headers).status_code == 403


def test_links_are_not_followed(client, headers, app):
    root = Path(app.config["ALLOWED_ROOTS"][0]) / "alice"
    link = root / "linked"
    try:
        link.symlink_to(root.parent / "bob", target_is_directory=True)
    except OSError:
        pytest.skip("La création de liens nécessite un droit Windows spécifique.")
    with pytest.raises(PermissionError):
        allowed_folder(str(link), [str(root.parent)])
    assert run_scan(client, headers).json["total_files"] == 2


def test_cli_provisioning_and_validation(app):
    runner = app.test_cli_runner()
    assert (
        runner.invoke(args=["user-create", "--username", "eve"], input="short\nshort\n").exit_code
        != 0
    )
    password = "demo-only-long-password"
    created = runner.invoke(
        args=["user-create", "--username", "eve"], input=f"{password}\n{password}\n"
    )
    assert created.exit_code == 0, created.output
    duplicate = runner.invoke(
        args=["user-create", "--username", "eve"], input=f"{password}\n{password}\n"
    )
    assert duplicate.exit_code != 0
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.username == "eve"))
        assert user.password_hash != password and user.check_password(password)
    root = app.config["ALLOWED_ROOTS"][0]
    args = ["library-add", "--username", "eve", "--name", "My library", "--path", root]
    assert runner.invoke(args=args).exit_code == 0
    assert runner.invoke(args=args).exit_code != 0
    args[-1] = str(Path(root).parent)
    assert runner.invoke(args=args).exit_code != 0


def test_secret_required(app):
    with pytest.raises(ValueError, match="secret"):
        create_app({**app.config["TEST_CONFIG"], "JWT_SECRET_KEY": ""})
