"""Manage local shadow ranking models in MLflow. No automatic promotion."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path

from filelock import FileLock

from smartfiles.semantic import MODEL

NAME = "SmartFiles-ranking"
ROOT = Path(__file__).resolve().parents[1] / "instance/ranking"


def client_for(root):
    os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
    from mlflow import MlflowClient

    uri = (root / "runs").as_uri()
    return MlflowClient(tracking_uri=uri, registry_uri=uri)


def validate(raw):
    model = json.loads(raw)
    if (
        model["embedding"] != MODEL
        or model["features"] != ["semantic", "name_overlap", "description_overlap", "tag_overlap"]
        or len(model["weights"]) != 4
        or not all(
            math.isfinite(x) for x in [*model["weights"], model["threshold"], model["intercept"]]
        )
    ):
        raise ValueError("Modèle incompatible avec le service.")
    return hashlib.sha256(raw).hexdigest()


def register(root, client, path, run_id=None):
    raw = path.read_bytes()
    digest = validate(raw)
    models = client.search_registered_models(filter_string=f"name = '{NAME}'")
    if not models:
        client.create_registered_model(NAME)
    for record in client.search_model_versions(f"name = '{NAME}'"):
        if record.tags.get("sha256") == digest:
            return record.version
    directory = root / "versions" / digest
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "reranker.json").write_bytes(raw)
    record = client.create_model_version(
        NAME, directory.as_uri(), run_id=run_id, tags={"sha256": digest}
    )
    return record.version


def activate(root, client, version):
    record = client.get_model_version(NAME, str(version))
    digest = record.tags["sha256"]
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Empreinte invalide.")
    raw = (root / "versions" / digest / "reranker.json").read_bytes()
    if validate(raw) != digest:
        raise ValueError("Archive modifiée.")
    active = root / "reranker.json"
    if active.exists():
        previous = register(root, client, active)
        if str(previous) == str(version):
            client.set_registered_model_alias(NAME, "active", str(version))
            return
        client.set_registered_model_alias(NAME, "previous", str(previous))
    temp = active.with_suffix(".pending")
    temp.write_bytes(raw)
    temp.replace(active)
    client.set_registered_model_alias(NAME, "active", str(version))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["register", "list", "promote", "rollback"])
    parser.add_argument("--version", type=int)
    args = parser.parse_args()
    with FileLock(str(ROOT / "registry.lock"), timeout=10):
        client = client_for(ROOT)
        if args.action == "register":
            current = register(ROOT, client, ROOT / "reranker.json")
            client.set_registered_model_alias(NAME, "active", str(current))
            print("Version", current)
        elif args.action == "list":
            print(client.get_registered_model(NAME).aliases)
            for item in client.search_model_versions(f"name = '{NAME}'"):
                print(item.version, item.tags.get("sha256", "")[:16])
        else:
            version = args.version
            if args.action == "rollback":
                version = client.get_model_version_by_alias(NAME, "previous").version
            if not version:
                parser.error("Indiquez --version N")
            activate(ROOT, client, version)
            print("Version sélectionnée", version, "· redémarrez le service de classement.")


if __name__ == "__main__":
    main()
