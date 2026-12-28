"""Translate a request into read-only criteria and match saved inventory entries."""

import json
import re
import unicodedata
from datetime import UTC, date, datetime, timedelta

import requests
from smartfiles_ai.ollama import OLLAMA_URL

from .scanner import CATEGORIES
from .semantic import score
from .vision import current_observations

OPERATIONS = ("search", "clean", "delete", "group", "move", "rename")
KINDS = ("any", *CATEGORIES, "autre", "powerpoint", "ppt", "pptx", "pdf", "doublon")
PREVIEW_LIMIT = 100
MODEL_KEYS = {"operation", "kind", "keywords", "before", "age_years", "clarification"}
INSTRUCTIONS = (
    "Translate a French or English file request to exactly one JSON object. No Markdown. "
    'Example: {"operation":"search","kind":"document","keywords":"budget","before":"",'
    '"age_years":0,"clarification":""}. '
    "Operations: search (find), group (regrouper), delete (supprimer), clean (nettoyer). "
    "Use move for déplacer and rename for renommer. Never invent a destination or a filename. "
    f"File types: {', '.join(KINDS)}. Use any if unspecified. "
    "Keywords are concrete subjects or filenames in French where possible, excluding types and actions. "
    "Before is an explicit modification date YYYY-MM-DD or empty. Age_years is a stated number "
    "of years or zero. If vague, ask a short French question in clarification, otherwise empty."
)


class InterpreterError(Exception):
    """A local model request could not be completed."""


START_ACTIONS = {
    "recherche": "search",
    "cherche": "search",
    "trouve": "search",
    "find": "search",
    "search": "search",
    "show": "search",
    "regroupe": "group",
    "déplace": "move",
    "déplacer": "move",
    "deplace": "move",
    "deplacer": "move",
    "move": "move",
    "renomme": "rename",
    "renommer": "rename",
    "rename": "rename",
    "rassemble": "group",
    "group": "group",
    "supprime": "delete",
    "efface": "delete",
    "delete": "delete",
    "remove": "delete",
    "nettoie": "clean",
    "clean": "clean",
}
TYPE_WORDS = {
    "vidéo": "video",
    "vidéos": "video",
    "video": "video",
    "videos": "video",
    "photo": "image",
    "photos": "image",
    "image": "image",
    "images": "image",
    "clips": "video",
    "clip": "video",
    "audio": "audio",
    "audios": "audio",
    "archives": "archive",
    "archive": "archive",
    "tableur": "tableur",
    "tableurs": "tableur",
    "presentation": "presentation",
    "presentations": "presentation",
    "pdf": "pdf",
    "pdfs": "pdf",
    "powerpoint": "powerpoint",
    "powerpoints": "powerpoint",
    "ppt": "powerpoint",
    "pptx": "pptx",
    "présentations": "presentation",
    "présentation": "presentation",
    "documents": "document",
    "document": "document",
    "doublon": "doublon",
    "doublons": "doublon",
    "duplicates": "doublon",
}
NUMBERS = dict(
    zip(
        ("un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix"),
        range(1, 11),
        strict=True,
    )
)
NUMBERS.update(
    zip(
        ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"),
        range(1, 11),
        strict=True,
    )
)
ARTICLES = re.compile(r"^(?:(?:tout(?:es|s)?|les|mes|des|all|my|the)\s+)+")


def _direct_criteria(prompt, selected_operation):
    """Read common unambiguous requests without asking the model to guess."""
    text = prompt.strip().casefold().rstrip(".!? ")
    first, _, rest = text.partition(" ")
    if first in START_ACTIONS:
        operation = selected_operation or START_ACTIONS[first]
        text = rest
    elif selected_operation:
        operation = selected_operation
    else:
        return None
    text = ARTICLES.sub("", text)
    if re.fullmatch(
        r"(?:vieux|vieilles?|anciennes?|anciens?|old) (?:powerpoints?|pptx?)(?: files)?", text
    ):
        return {
            "operation": operation,
            "kind": "powerpoint",
            "clarification": "Modifiés avant quelle date, ou depuis combien d’années ?",
        }
    first, _, details = text.partition(" ")
    kind = TYPE_WORDS.get(first)
    if kind is None:
        return None
    if not details:
        return {"operation": operation, "kind": kind}
    if details in {"vieux", "anciennes", "anciens", "old"}:
        return {
            "operation": operation,
            "kind": kind,
            "clarification": "Modifiés avant quelle date, ou depuis combien d’années ?",
        }
    age = re.fullmatch(
        r"(?:de plus de|older than|more than) ([0-9]{1,3}|[a-z]+) (?:ans?|years?)(?: ago)?", details
    )
    if age:
        number = age[1]
        years = int(number) if number.isdigit() else NUMBERS.get(number, 0)
        if years:
            return {"operation": operation, "kind": kind, "age_years": years}
    if kind != "doublon":
        subject = re.fullmatch(
            r"(?:de |des |du |d['’]|avec |of |with |montrant |contenant |sur |showing |containing "
            r"|o[uù] (?:on voit|appara[iî]t) )"
            r"(.+?)(?: dans un dossier| in one folder)?",
            details,
        )
        if subject:
            phrase = re.sub(r"^(?:(?:un|une|le|la|les|des|a|an|the)\s+|l['’])", "", subject[1])
            # Keep the established interpretation path for complex destructive requests.
            if operation in {"clean", "delete"} and not re.fullmatch(r"[^\W\d_]+", subject[1]):
                return None
            if not words(phrase):
                return None
            keyword = {
                "dog": "chien",
                "dogs": "chien",
                "clothes": "vêtements",
                "clothing": "vêtements",
            }.get(phrase, phrase)
            return {"operation": operation, "kind": kind, "keywords": keyword}
    return None


def interpret(prompt, selected_operation):
    direct = _direct_criteria(prompt, selected_operation)
    if direct is not None:
        return direct

    instructions = INSTRUCTIONS
    if selected_operation:
        instructions += f" Selected operation: {selected_operation}."
    criteria = ask_ollama(prompt, instructions)
    if not isinstance(criteria, dict) or criteria.keys() != MODEL_KEYS:
        raise InterpreterError("Les critères générés sont incomplets. Reformulez la demande.")
    return criteria


def ask_ollama(prompt, instructions, *, schema=None):

    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.post(
                OLLAMA_URL + "/api/chat",
                json={
                    "model": "llama3.2:3b",
                    "stream": False,
                    # The Windows CUDA runner interrupted some short structured requests.
                    # Text interpretation uses CPU and the API validates the JSON itself.
                    "format": schema or "json",
                    "options": {
                        "temperature": 0,
                        "num_predict": 512 if schema else 128,
                        "num_gpu": 0,
                    },
                    "messages": [
                        {
                            "role": "system",
                            "content": instructions,
                        },
                        {
                            "role": "user",
                            "content": prompt,
                        },
                    ],
                },
                timeout=(3, 120 if schema else 55),
                allow_redirects=False,
            )
            if response.status_code != 200:
                raise InterpreterError(
                    "Ollama a refusé la demande. Vérifiez que llama3.2:3b est installé."
                )
            result = response.json()
            if not result.get("done"):
                raise InterpreterError(
                    "Ollama a interrompu la réponse. Réessayez ou utilisez le mode guidé."
                )
            content = result["message"]["content"].strip()
            if content.startswith("```json") and content.endswith("```"):
                content = content[7:-3].strip()
            return json.loads(content)
    except requests.Timeout as error:
        raise InterpreterError(
            "Ollama a dépassé son délai. Le mode guidé reste disponible."
        ) from error
    except requests.RequestException as error:
        raise InterpreterError(
            "Ollama local ne répond pas. Le mode guidé reste disponible."
        ) from error
    except (KeyError, ValueError, TypeError) as error:
        raise InterpreterError(
            "La réponse du modèle est illisible. Reformulez la demande."
        ) from error


def _before_years(years):
    today = datetime.now(UTC).date()
    target = today.year - years
    try:
        return today.replace(year=target)
    except ValueError:
        # 29 février dans une année non bissextile.
        return (today - timedelta(days=1)).replace(year=target)


def validate(data, selected_operation=None):
    if not isinstance(data, dict) or data.keys() - MODEL_KEYS:
        raise ValueError("Les critères de sélection sont invalides.")
    operation = selected_operation or data.get("operation")
    kind = data.get("kind", "any")
    keywords = data.get("keywords", "")
    before = data.get("before", "")
    age = data.get("age_years", 0)
    question = data.get("clarification", "")
    if operation not in OPERATIONS or kind not in KINDS:
        raise ValueError("Choisissez une action et un type de fichier pris en charge.")
    if not isinstance(keywords, str) or len(keywords) > 120:
        raise ValueError("Utilisez au plus 120 caractères pour les mots-clés.")
    if keywords.strip() and not words(keywords):
        raise ValueError("Précisez au moins un mot ou chiffre dans les mots-clés.")
    if not isinstance(question, str) or len(question) > 240:
        raise ValueError("La clarification renvoyée est invalide. Reformulez la demande.")
    if type(age) is not int or not 0 <= age <= 100 or (age and before):
        raise ValueError("Précisez une seule date limite ou un âge en années.")
    if not isinstance(before, str) or (
        before and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", before)
    ):
        raise ValueError("La date limite doit suivre le format AAAA-MM-JJ.")
    if before:
        date.fromisoformat(before)
    elif age:
        before = _before_years(age).isoformat()
    if operation == "clean" and kind == "any" and not (words(keywords) or before):
        kind = "temporaire"
    if (
        not question
        and operation in ("delete", "group", "move", "rename")
        and kind == "any"
        and not (words(keywords) or before)
    ):
        question = "Précisez un type de fichier, un mot-clé ou une date limite."
    return {
        "operation": operation,
        "kind": kind,
        "keywords": keywords.strip(),
        "before": before,
        "clarification": question.strip(),
    }


def words(value):
    plain = unicodedata.normalize("NFKD", value.casefold())
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    plain = re.sub(r"\bbateau(?:x)?\s+a\s+voiles?\b", "voilier", plain)
    return {
        token.rstrip("s") if len(token) >= 4 and token.endswith("s") else token
        for token in re.findall(r"[^\W_]+", plain)
    }


def _kind_matches(file, kind):
    if kind in ("any", "doublon"):
        return True
    if kind == "powerpoint":
        return file["extension"] in (".ppt", ".pptx")
    if kind in ("ppt", "pptx", "pdf"):
        return file["extension"] == f".{kind}"
    return file["category"] == kind


def _observed_text(item):
    return " ".join([item.get("description", ""), *item.get("tags", [])])


GARMENTS = {
    "tshirt",
    "chemise",
    "veste",
    "pantalon",
    "jupe",
    "robe",
    "pull",
    "sweat",
    "manteau",
    "jean",
    "blouson",
    "polo",
    "short",
    "casquette",
}


def select(report, visual_report, criteria, *, semantic=False, duplicates=None, shadow=None):
    terms = words(criteria["keywords"])
    alternatives = [words(subject) for subject in criteria.get("subjects", [])] or [terms]
    files = [
        file
        for file in report["files"]
        if _kind_matches(file, criteria["kind"])
        and criteria.get("min_bytes", 0) <= file["size_bytes"] <= criteria.get("max_bytes", 2**63)
        and (not criteria["before"] or file["modified_at"][:10] < criteria["before"])
        and (
            "min_pages" not in criteria
            or file.get("pages") is not None
            and file["pages"] >= criteria["min_pages"]
        )
        and (
            "max_pages" not in criteria
            or file.get("pages") is not None
            and file["pages"] <= criteria["max_pages"]
        )
        and (duplicates is None or file["path"] in duplicates)
    ]
    observations = {
        path: item
        for path, item in current_observations(files, visual_report).items()
        if "error" not in item
    }
    extra, mode = {}, "off"
    similarities = {}
    if (
        semantic
        and terms
        and criteria["operation"] in ("search", "group", "move", "rename")
        and duplicates is None
    ):
        options = {"similarities": similarities} if shadow is not None else {}
        extra, mode = score(
            criteria.get("subjects") or criteria["keywords"], observations, **options
        )

    matches = []
    visual_matches = 0
    for file in files:
        path = file["path"]
        media = observations.get(path, {})
        path_words = words(path)
        by_name = any(subject <= path_words for subject in alternatives)
        indexed_words = path_words | words(_observed_text(media))
        lexical = any(subject <= indexed_words for subject in alternatives)
        suggestion = extra.get(path)
        garment_suggestion = (
            semantic
            and criteria["operation"] in ("group", "search", "move", "rename")
            and {"vetement"} in alternatives
            and bool(
                GARMENTS
                & words(
                    re.sub(r"t[\s-]+shirts?", "tshirt", _observed_text(media), flags=re.IGNORECASE)
                )
            )
        )
        if not lexical and suggestion is None and not garment_suggestion:
            continue
        if terms and not by_name:
            visual_matches += 1
        timestamps = {
            frame["seconds"]
            for frame in media.get("frames", [])
            if terms and terms & words(_observed_text(frame))
        }
        if suggestion and (not lexical or not timestamps):
            timestamps.update(suggestion[1])
        matches.append(
            {
                "path": path,
                "category": file["category"],
                "modified_at": file["modified_at"],
                "size_bytes": file["size_bytes"],
                **({"pages": file["pages"]} if file.get("pages") is not None else {}),
                "description": media.get("description", ""),
                "timestamps": sorted(timestamps),
                "semantic_match": not lexical,
                "reason": "Doublon vérifié"
                if duplicates is not None
                else "Sens proche"
                if not lexical
                else "Filtres"
                if not terms
                else "Nom"
                if by_name
                else "Description",
                **({"duplicate_of": duplicates[path]} if duplicates is not None else {}),
                "_rank": (not lexical, -(suggestion[0] if suggestion else 0)),
            }
        )
    matches.sort(key=lambda item: item.pop("_rank"))
    if shadow is not None and matches and mode == "used" and not criteria.get("subjects"):
        from .ranking import features, observe

        paths = [item["path"] for item in matches[:PREVIEW_LIMIT]]
        rows = [
            features(terms, path, observations.get(path, {}), similarities.get(path, 0))
            for path in paths
        ]
        shadow["result"] = observe(shadow["url"], shadow["key"], rows)
    return matches[:PREVIEW_LIMIT], len(matches), visual_matches, mode


def preview(report, visual_report, criteria, *, semantic=False, duplicates=None, ranking=None):
    if criteria["clarification"]:
        return {"criteria": criteria, "items": [], "needs_clarification": True}
    shadow = None
    if (
        ranking
        and ranking.get("RANKING_URL")
        and ranking.get("RANKING_KEY")
        and criteria["kind"] in ("image", "video")
    ):
        shadow = {"url": ranking["RANKING_URL"], "key": ranking["RANKING_KEY"]}
    items, match_count, visual_matches, mode = select(
        report,
        visual_report,
        criteria,
        semantic=semantic,
        duplicates=duplicates,
        shadow=shadow,
    )
    return {
        "criteria": criteria,
        "items": items,
        "needs_clarification": False,
        "total": match_count,
        "visual_matches": visual_matches,
        "semantic_status": mode,
        **({"ranking": shadow["result"]} if shadow and "result" in shadow else {}),
        "truncated_inventory": report["truncated"],
    }
