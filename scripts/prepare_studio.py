"""Freeze media identities and build private, silent copies for visual review."""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from filelock import FileLock
from PIL import Image, ImageOps

from smartfiles.file_preview import check_entry, inventory_path, open_regular
from smartfiles.safety import allowed_folder

ROOT = Path(__file__).resolve().parents[1] / "instance" / "ranking"


def groups_for(files, identities, seed="smartfiles-42"):
    """Stratify by type and split unique media, never individual query pairs."""
    assignment = {}
    for kind in ("image", "video"):
        ids = {identities[f["path"]] for f in files if f["category"] == kind}
        ids = sorted(ids, key=lambda value: hashlib.sha256((seed + value).encode()).digest())
        if len(ids) < 3:
            raise ValueError("Trois sources distinctes par type sont nécessaires.")
        n = max(1, round(len(ids) * 0.2))
        for idx, group in enumerate(ids):
            assignment[group] = "test" if idx < n else "validation" if idx < 2 * n else "train"
    return {path: assignment[group] for path, group in identities.items()}


def encoder(name):
    local = ROOT.parent / "tools" / (name + ".exe")
    return str(local) if local.is_file() else shutil.which(name) or name


def movie(path, folder):
    ffmpeg = encoder("ffmpeg")
    ffprobe = encoder("ffprobe")

    def duration(filename):
        return float(
            subprocess.check_output(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "csv=p=0",
                    str(filename),
                ],
                timeout=90,
            )
        )

    def transcode(source, dest, *options):
        tmp = dest.with_name("pending" + dest.suffix)
        subprocess.run(
            [
                ffmpeg,
                "-nostdin",
                "-y",
                "-v",
                "error",
                "-threads",
                "2",
                "-i",
                str(source),
                "-map",
                "0:v:0",
                "-map_metadata",
                "-1",
                "-an",
                "-sn",
                *options,
                str(tmp),
            ],
            check=True,
            timeout=2400,
        )
        if dest.suffix == ".mp4" and abs(duration(tmp) - duration(source)) > 1:
            raise ValueError("Aperçu incomplet")
        tmp.replace(dest)

    poster = folder / "thumb.jpg"
    if not poster.exists():
        transcode(
            path,
            poster,
            "-ss",
            "0.3",
            "-frames:v",
            "1",
            "-vf",
            "scale=300:180:force_original_aspect_ratio=decrease",
        )
    target = folder / "review.mp4"
    if not target.exists():
        print("encodage", round(duration(path)), "secondes", flush=True)
        transcode(
            path,
            target,
            "-vf",
            "fps=12,scale=768:480:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-crf",
            "25",
            "-maxrate",
            "460k",
            "-bufsize",
            "920k",
            "-movflags",
            "+faststart",
        )


def prepare():
    from app import app
    from smartfiles.extensions import db
    from smartfiles.models import Library, Scan, User

    raw = (ROOT / "dataset.json").read_bytes()
    data = json.loads(raw)
    corpus = hashlib.sha256(raw).hexdigest()
    preview = ROOT / "previews" / corpus
    files = data["evaluation"]["files"]
    identities = {}
    paths = {}
    training = set()
    with app.app_context():
        for phase in ("train", "evaluation"):
            report = data[phase]
            scan = db.session.get(Scan, report["scan_id"])
            library = db.session.get(Library, scan.library_id)
            owner = db.session.get(User, library.owner_id)
            if owner.username != "demo-local" or any(
                f not in scan.report["files"] for f in report["files"]
            ):
                raise ValueError("Le corpus ne correspond pas au compte de démonstration.")
            root = allowed_folder(library.root_path, app.config["ALLOWED_ROOTS"])
            for item in report["files"]:
                path = inventory_path(root, item["path"])
                with open_regular(path) as stream:
                    check_entry(os.fstat(stream.fileno()), item)
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                    check_entry(os.fstat(stream.fileno()), item)
                if phase == "train":
                    training.add(digest)
                else:
                    identities[item["path"]] = digest
                    paths[item["path"]] = path
        if training.intersection(identities.values()):
            raise ValueError("Un fichier de démonstration figure également dans l’évaluation.")
        plan = {
            "sha256": corpus,
            "scan": scan.id,
            "library": library.id,
            "owner": owner.username,
            "identities": identities,
            "split": groups_for(files, identities),
        }
    plan_file = ROOT / "protocol.json"
    if plan_file.exists() and json.loads(plan_file.read_bytes()) != plan:
        raise ValueError("Le protocole existant doit rester figé.")
    if not plan_file.exists():
        with plan_file.open("x", encoding="utf-8") as output:
            json.dump(plan, output, ensure_ascii=False, indent=2)
    print("Protocole", len(identities), len(set(identities.values())), flush=True)
    for item in sorted(files, key=lambda f: (f["category"] == "video", f["size_bytes"])):
        path = paths[item["path"]]
        folder = preview / identities[item["path"]]
        folder.mkdir(exist_ok=True, parents=True)
        check_entry(path.stat(), item)
        if item["category"] == "video":
            movie(path, folder)
        else:
            with Image.open(path) as image:
                image = ImageOps.exif_transpose(image).convert("RGB")
                for name, width, height in (("review", 1400, 960), ("thumb", 300, 180)):
                    image.thumbnail((width, height))
                    image.save(folder / (name + ".jpg"), quality=88, exif=b"")
        check_entry(path.stat(), item)
    print("Aperçus prêts", flush=True)


if __name__ == "__main__":
    with FileLock(str(ROOT / "prepare.lock"), timeout=1):
        prepare()
