"""Shadow inference. Only numerical features cross the service boundary."""

import re

import requests

from .semantic import MODEL


def features(terms, path, media, similarity):
    from .selection import words

    def overlap(text):
        return len(terms & words(text)) / len(terms)

    return {
        "semantic": similarity,
        "name_overlap": overlap(path),
        "description_overlap": overlap(media.get("description", "")),
        "tag_overlap": overlap(" ".join(media.get("tags", []))),
    }


def observe(url, key, rows):
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.post(
                url.rstrip("/") + "/rank",
                headers={"X-API-Key": key},
                json={"embedding": MODEL, "candidates": rows},
                timeout=(0.4, 1.2),
                allow_redirects=False,
            )
            if response.status_code != 200:
                return {"status": "fallback"}
            result = response.json()
        scores = result["scores"]
        if (
            not isinstance(scores, list)
            or len(scores) != len(rows)
            or any(type(value) not in (float, int) or not 0 <= value <= 1 for value in scores)
            or not re.fullmatch("[0-9a-f]{16}", result["model_version"])
            or not re.fullmatch("[0-9a-f]{32}", result["request_id"])
        ):
            return {"status": "fallback"}
        return {
            "status": "shadow",
            "version": result["model_version"],
            "request_id": result["request_id"],
            "candidates": len(rows),
            "order_changed": scores != sorted(scores, reverse=True),
        }
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return {"status": "fallback"}
