"""Freeze the local ranking corpus and artifacts with DVC, keeping private files out of Git."""

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from filelock import FileLock

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / "instance"
STORE = PROJECT / "datasets"


def dvc(*args):
    subprocess.run(
        ["uvx", "--from", "dvc==3.68.0", "dvc", *args],
        cwd=STORE,
        env={**os.environ, "DVC_NO_ANALYTICS": "1"},
        check=True,
    )


def freeze():
    STORE.mkdir(parents=True, exist_ok=True)
    if not (STORE / ".dvc").exists():
        dvc("init", "--no-scm")
    remote = ROOT / "dvc-storage"
    remote.mkdir(exist_ok=True)
    dvc("remote", "add", "--force", "local", "../instance/dvc-storage")
    files = [
        ROOT / "ranking" / name
        for name in (
            "dataset.json",
            "reranker.json",
            "labels.json",
            "candidate.json",
            "annotations.json",
            "protocol.json",
        )
    ]
    if not all(path.exists() for path in files[:2]):
        raise SystemExit("Corpus ou modèle manquant.")
    fingerprint = hashlib.sha256()
    for path in files:
        if path.exists():
            fingerprint.update(path.name.encode())
            fingerprint.update(hashlib.sha256(path.read_bytes()).digest())
    directory = STORE / ("snapshot-" + fingerprint.hexdigest()[:16])
    directory.mkdir(exist_ok=True)
    for path in files:
        if path.exists():
            target = directory / path.name
            if target.exists() and target.read_bytes() != path.read_bytes():
                raise ValueError("Archive locale modifiée.")
            if not target.exists():
                shutil.copyfile(path, target)
    pointer = directory.name + ".dvc"
    dvc("add", directory.name)
    dvc("push", "-r", "local", pointer)
    history = ROOT / "dvc-history"
    history.mkdir(exist_ok=True)
    shutil.copyfile(STORE / pointer, history / pointer)
    print(pointer)


if __name__ == "__main__":
    with FileLock(str(ROOT / "freeze.lock"), timeout=10):
        freeze()
