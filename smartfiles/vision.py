"""Connect the inventory and its authorized library to the local vision package."""

import os
import time

import requests
from smartfiles_ai import (
    IMAGE_FORMATS,
    PIPELINE_VERSION,
    VIDEO_FORMATS,
    MediaError,
    OllamaVision,
    VisionError,
    image_bytes,
    video_frames,
)

from .extensions import db
from .file_preview import ChangedFile, check_entry, inventory_path, open_regular
from .models import Job, Scan

SAVE_RESERVE_SECONDS = 12


class VisionBudgetReached(Exception):
    pass


def latest_vision(library_id):
    scan = db.session.scalar(
        db.select(Scan)
        .join(Job, Job.scan_id == Scan.id)
        .where(Scan.library_id == library_id, Job.mode == "vision")
        .order_by(Scan.id.desc())
        .limit(1)
    )
    return scan.report if scan else {}


def media_candidates(files):
    return [
        item
        for item in files
        if item["extension"] in IMAGE_FORMATS or item["extension"] in VIDEO_FORMATS
    ]


def current_observations(files, previous):
    original = {item["path"]: item for item in previous.get("files", [])}
    observations = {item["path"]: item for item in previous.get("vision", {}).get("items", [])}
    return {
        item["path"]: observations[item["path"]]
        for item in files
        if item["path"] in observations
        and item["size_bytes"] == original.get(item["path"], {}).get("size_bytes")
        and item["modified_at"] == original.get(item["path"], {}).get("modified_at")
    }


def coverage(files, previous):
    eligible = len(media_candidates(files))
    observations = list(current_observations(files, previous).values())
    described = sum("error" not in item for item in observations)
    failed = len(observations) - described
    return {
        "eligible": eligible,
        "described": described,
        "failed": failed,
        "pending": max(0, eligible - described - failed),
    }


def _result(path, *, client, ffmpeg, ffprobe, check, remaining):
    if path.suffix.lower() in IMAGE_FORMATS:
        image = image_bytes(path)
        check()
        return client.describe(image, timeout=remaining())

    frames = []
    error_message = None
    try:
        for frame in video_frames(
            path,
            ffmpeg=ffmpeg,
            ffprobe=ffprobe,
            remaining=remaining,
            checkpoint=check,
        ):
            check()
            observation = client.describe(frame.image, timeout=remaining())
            frames.append({"seconds": frame.seconds, **observation})
    except (MediaError, VisionError) as error:
        if not frames:
            raise
        error_message = str(error)

    return {
        "description": " ".join(dict.fromkeys(frame["description"] for frame in frames)),
        "tags": list(dict.fromkeys(tag for frame in frames for tag in frame["tags"]))[:12],
        "frames": frames,
        **({"note": error_message} if error_message else {}),
    }


def describe_inventory(folder, files, *, previous, config, remaining, checkpoint):
    candidates = media_candidates(files)
    total = len(candidates)
    snapshot = previous.get("vision", {})
    result = {}
    reused = 0
    digest = None

    def media_remaining():
        seconds = remaining() - SAVE_RESERVE_SECONDS
        if seconds <= 1:
            raise VisionBudgetReached
        return min(45, seconds)

    def check():
        media_remaining()
        checkpoint()

    with requests.Session() as session:
        client = OllamaVision(session, config["OLLAMA_MODEL"])
        if candidates:
            digest = client.model_digest(remaining())
        if (
            snapshot.get("model_digest") == digest
            and snapshot.get("model") == config["OLLAMA_MODEL"]
            and snapshot.get("pipeline_version") == PIPELINE_VERSION
        ):
            result = dict(current_observations(candidates, previous))
        reused = sum("error" not in item for item in result.values())
        checkpoint(force=True, media_progress=(len(result), total))
        # Describe untouched media first. Once the queue is covered, try errors again.
        pending = [item for item in candidates if item["path"] not in result]
        pending.extend(
            item
            for item in candidates
            if item["path"] in result and "error" in result[item["path"]]
        )
        for item in pending:
            start = time.monotonic()
            entry = {"path": item["path"], "category": item["category"]}
            try:
                check()
                path = inventory_path(folder, item["path"])
                with open_regular(path) as file:
                    check_entry(os.fstat(file.fileno()), item)
                    entry.update(
                        _result(
                            path,
                            client=client,
                            ffmpeg=config["FFMPEG"],
                            ffprobe=config["FFPROBE"],
                            check=check,
                            remaining=media_remaining,
                        )
                    )
                    check_entry(os.fstat(file.fileno()), item)
            except VisionBudgetReached:
                break
            except (MediaError, VisionError) as error:
                entry["error"] = str(error)
            except (OSError, ValueError, ChangedFile):
                entry = {
                    "path": item["path"],
                    "category": item["category"],
                    "error": "Fichier inaccessible ou modifié depuis l’inventaire.",
                }
            entry["duration_ms"] = round((time.monotonic() - start) * 1000)
            result[item["path"]] = entry
            checkpoint(force=True, media_progress=(len(result), total))

    return {
        "pipeline_version": PIPELINE_VERSION,
        "model": config["OLLAMA_MODEL"],
        "model_digest": digest,
        "eligible_media": total,
        "reused_media": reused,
        "pending_media": total - len(result),
        "items": list(result.values()),
    }
