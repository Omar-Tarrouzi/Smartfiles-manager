"""Bounded hybrid search using a local multilingual embedding model."""

import math
import threading
from collections import OrderedDict

import requests
from smartfiles_ai.ollama import OLLAMA_URL

MODEL = "qwen3-embedding:0.6b"
MAX_CANDIDATES = 100
CACHE_LIMIT = 600
# Conservative starting point for this model. Tune with labelled media.
MIN_SCORE = 0.59
_cache = OrderedDict()
_cache_lock = threading.Lock()


class SemanticUnavailable(Exception):
    pass


def _embed(texts, *, timeout=24):
    with _cache_lock:
        vectors = {text: _cache[text] for text in texts if text in _cache}
    missing = [text for text in dict.fromkeys(texts) if text not in vectors]
    if missing:
        try:
            with requests.Session() as session:
                session.trust_env = False
                response = session.post(
                    f"{OLLAMA_URL}/api/embed",
                    json={
                        "model": MODEL,
                        "input": missing,
                        "dimensions": 256,
                        "options": {"num_ctx": 1024},
                    },
                    timeout=(3, timeout),
                    allow_redirects=False,
                )
                if response.status_code != 200:
                    raise SemanticUnavailable
                result = response.json()["embeddings"]
            if len(result) != len(missing):
                raise ValueError
            for text, vector in zip(missing, result, strict=True):
                if len(vector) != 256 or not all(math.isfinite(value) for value in vector):
                    raise ValueError
                norm = math.sqrt(sum(value * value for value in vector))
                if not norm:
                    raise ValueError
                vectors[text] = tuple(value / norm for value in vector)
        except (requests.RequestException, KeyError, ValueError, TypeError) as error:
            raise SemanticUnavailable from error
        with _cache_lock:
            _cache.update({text: vectors[text] for text in missing})
            while len(_cache) > CACHE_LIMIT:
                _cache.popitem(last=False)
    return [vectors[text] for text in texts]


def _text(item):
    return " ".join([item.get("description", ""), *item.get("tags", [])])[:1800]


def score(keyword, observations, *, threshold=MIN_SCORE, similarities=None):
    """Rank each description or sampled scene, preserving its concrete timestamp."""
    if not observations:
        return {}, "no_descriptions"
    pool = list(observations.items())[:MAX_CANDIDATES]
    evidence = [
        (path, scene.get("seconds"), _text(scene))
        for path, media in pool
        for scene in (media.get("frames") or [media])
        if _text(scene)
    ]
    if not evidence:
        return {}, "no_descriptions"
    subjects = keyword if isinstance(keyword, list) else [keyword]
    queries = [
        f"Instruct: Retrieve visual descriptions that depict the requested subject.\nQuery: {subject}"
        for subject in subjects
    ]
    try:
        vectors = _embed([*queries, *(entry[2] for entry in evidence)])
    except SemanticUnavailable:
        return {}, "unavailable"
    scored = {}
    queries, descriptions = vectors[: len(subjects)], vectors[len(subjects) :]
    for (path, seconds, _), vector in zip(evidence, descriptions, strict=True):
        similarity = max(
            sum(a * b for a, b in zip(query, vector, strict=True)) for query in queries
        )
        if similarities is not None:
            similarities[path] = max(similarities.get(path, -1.0), similarity)
        if similarity >= threshold:
            best, positions = scored.get(path, (-1.0, []))
            scored[path] = (
                max(best, similarity),
                positions + ([seconds] if seconds is not None else []),
            )
    return scored, "partial" if len(observations) > MAX_CANDIDATES else "used"
