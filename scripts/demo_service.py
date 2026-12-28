"""First-run setup inside isolated Docker volumes."""

import os
import secrets
import shutil
import sys
import time
from pathlib import Path

from flask_migrate import upgrade
from PIL import Image, ImageDraw
from waitress import serve

from smartfiles.extensions import db
from smartfiles.models import Library, Scan, User
from smartfiles.scanner import analyze
from smartfiles.services import catalog, files, gateway

STATE = Path("/state")


def secret(path):
    if not path.exists():
        temp = path.with_suffix(".tmp")
        temp.write_text(secrets.token_hex(32))
        temp.replace(path)
    return path.read_text().strip()


def seed(folder):
    if folder.exists():
        return
    tmp = STATE / "seed"
    shutil.copytree("/app/demo", tmp, dirs_exist_ok=True)
    for path in (tmp / "00-test").glob("*archive.pptx"):
        stamp = time.time() - 4 * 365 * 86400
        os.utime(path, (stamp, stamp))
    for path in (tmp / "00-test").glob("CLIP*.mp4"):
        path.rename(path.with_name("chien-" + path.name))
    (tmp / "README.md").write_text("Démo locale. Recherche par noms et métadonnées.")
    image = Image.new("RGB", (500, 400), "#e4f6f2")
    draw = ImageDraw.Draw(image)
    draw.polygon(
        [
            (88, 128),
            (182, 48),
            (319, 48),
            (413, 128),
            (354, 194),
            (320, 165),
            (320, 350),
            (181, 350),
            (181, 165),
            (147, 194),
        ],
        fill="#116c74",
    )
    draw.ellipse((213, 19, 287, 95), fill="#e4f6f2")
    image.save(tmp / "vision" / "vetements-tshirt.png")
    for count in (1, 3):
        pages = []
        for index in range(count):
            page = Image.new("RGB", (600, 800), "white")
            ImageDraw.Draw(page).text(
                (60, 120), f"SmartFiles / {index + 1} sur {count}", fill="#116c74", font_size=32
            )
            pages.append(page)
        pages[0].save(
            tmp / "documents" / f"demo-{count}.pdf", save_all=True, append_images=pages[1:]
        )
    tmp.replace(folder)


def initialize():
    upgrade()
    folder = STATE / "bibliotheque"
    seed(folder)
    if db.session.scalar(db.select(User).where(User.username == "prof")):
        return
    password = secrets.token_hex(8)
    (STATE / "acces.txt").write_text(f"Identifiant : prof\nMot de passe : {password}\n")
    user = User(username="prof")
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    library = Library(owner_id=user.id, name="Démonstration", root_path=str(folder))
    db.session.add(library)
    db.session.flush()
    start = time.monotonic()
    report = analyze(folder)
    report.pop("folder", None)
    db.session.add(
        Scan(
            library_id=library.id, report=report, duration_ms=int((time.monotonic() - start) * 1000)
        )
    )
    db.session.commit()


def main(role):
    os.umask(0o077)
    if role in ("files", "gateway"):
        os.environ["SMARTFILES_FILES_KEY"] = secret(Path("/keys/files/secret"))
    if role in ("files", "catalog"):
        os.environ["SMARTFILES_CATALOG_KEY"] = secret(Path("/keys/catalog/secret"))
    if role == "files":
        os.environ["SMARTFILES_JWT_SECRET"] = secret(STATE / "jwt")
        app = files()
        with app.app_context():
            initialize()
    else:
        app = catalog() if role == "catalog" else gateway()
    serve(app, host="0.0.0.0", port={"files": 8030, "catalog": 8020, "gateway": 5000}[role])


if __name__ == "__main__":
    main(sys.argv[1])
