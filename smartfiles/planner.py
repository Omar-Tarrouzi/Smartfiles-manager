"""Translate free-form grouping into bounded, read-only selection rules."""

import re

from .group_plan import LIMIT, normalized, rule_plan
from .selection import (
    NUMBERS,
    START_ACTIONS,
    TYPE_WORDS,
    _direct_criteria,
    ask_ollama,
    validate,
    words,
)

LABELS = {
    "image": "Images",
    "video": "Vidéos",
    "pdf": "PDF",
    "document": "Documents",
    "powerpoint": "PowerPoint",
    "pptx": "PPTX",
    "audio": "Audio",
    "archive": "Archives",
    "tableur": "Tableurs",
    "presentation": "Présentations",
}
FIELDS = {
    "kind": {"type": "string", "enum": list(LABELS)},
    "subjects": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
    "comparison": {"type": "string", "enum": ["none", "lt", "lte", "eq", "gt", "gte"]},
    "pages": {"type": "integer", "minimum": 0, "maximum": 10000},
}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["groups"],
    "properties": {
        "groups": {
            "type": "array",
            "maxItems": 6,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": FIELDS,
                "required": list(FIELDS),
            },
        }
    },
}
INSTRUCTIONS = """Extract a French or English request to copy files into folders.
Return one group per requested destination in order. No paths, no action.
subjects: short alternative subjects in French, singular, without articles. Empty if unrestricted.
Only PDF can have page limits. Use comparison none and pages 0 if unrestricted.
moins de deux pages = lt 2, une page maximum = lte 1, plus de deux pages = gt 2.
If ambiguous, destructive or unsupported, return an empty groups array.
Example: Sépare les PDF de trois pages maximum et les photos de chats ou chiens.
{"groups":[{"kind":"pdf","subjects":[],"comparison":"lte","pages":3},
{"kind":"image","subjects":["chat","chien"],"comparison":"none","pages":0}]}"""
UNCLEAR = "Plan incomplet. Précisez les types, les sujets et les limites de pages par dossier."


def grounded_subjects(subjects, kind, text):
    """Remove repeated inflections and terms copied from the model's examples."""
    source = words(text)
    kept = {}
    for subject in subjects:
        tokens = frozenset(words(subject))
        if kind == "pdf" and ("page" in tokens or tokens == {"pdf"}):
            continue
        if tokens <= source:
            kept.setdefault(tokens, subject.strip())
    if subjects and not kept and kind != "pdf":
        raise ValueError(UNCLEAR)
    return list(kept.values())


def decode_plan(result, text):
    if not isinstance(result, dict) or set(result) != {"groups"}:
        raise ValueError(UNCLEAR)
    groups = result["groups"]
    if not isinstance(groups, list) or not 1 <= len(groups) <= 6:
        raise ValueError(UNCLEAR)
    plan = []
    for group in groups:
        if not isinstance(group, dict) or group.keys() != FIELDS.keys():
            raise ValueError(UNCLEAR)
        kind, subjects = group["kind"], group["subjects"]
        op, n = group["comparison"], group["pages"]
        if (
            not isinstance(kind, str)
            or kind not in LABELS
            or not isinstance(subjects, list)
            or len(subjects) > 5
        ):
            raise ValueError(UNCLEAR)
        if any(not isinstance(s, str) or not words(s) or len(s) > 60 for s in subjects):
            raise ValueError(UNCLEAR)
        if type(n) is not int or not 0 <= n <= 10000 or op not in FIELDS["comparison"]["enum"]:
            raise ValueError(UNCLEAR)
        if (op == "none") != (n == 0) or (n and kind != "pdf"):
            raise ValueError(UNCLEAR)
        subjects = grounded_subjects(subjects, kind, text)
        keywords = " ou ".join(subjects)
        criteria = validate({"operation": "group", "kind": kind, "keywords": keywords})
        if len(subjects) > 1:
            criteria["subjects"] = subjects
        if n:
            if op in ("gt", "gte", "eq"):
                criteria["min_pages"] = n + int(op == "gt")
            if op in ("lt", "lte", "eq"):
                criteria["max_pages"] = n - int(op == "lt")
        if any(g["criteria"] == criteria for g in plan):
            raise ValueError(UNCLEAR)
        # Only locally constructed, filesystem-safe folder names.
        label = LABELS[kind]
        if keywords:
            label += " - " + re.sub(r"[^\w -]", " ", keywords)[:55].strip()
        plan.append(
            {"destination": f"{len(plan) + 1} - {label}", "criteria": criteria, "planner": "ollama"}
        )
    expected = {TYPE_WORDS[word] for word in re.findall(r"\w+", text) if word in TYPE_WORDS}
    if not expected.issubset({g["criteria"]["kind"] for g in plan}):
        raise ValueError(UNCLEAR)
    pdfs = [g["criteria"] for g in plan if g["criteria"]["kind"] == "pdf"]
    if re.search(r"\bpages?\b", text) and not any(
        "min_pages" in c or "max_pages" in c for c in pdfs
    ):
        raise ValueError(UNCLEAR)
    if len(pdfs) == 1:
        bound = re.search(
            r"\b(moins de |moins d'|plus de |au plus |au moins )(\d+|\w+) pages?\b", text
        )
        if bound:
            number = (
                int(bound[2])
                if bound[2].isdigit()
                else NUMBERS.get(bound[2], 1 if bound[2] == "une" else None)
            )
            if not number:
                raise ValueError(UNCLEAR)
            if bound[1] in ("moins de ", "moins d'", "au plus "):
                pdfs[0].pop("min_pages", None)
                pdfs[0]["max_pages"] = number - int(bound[1] != "au plus ")
            else:
                pdfs[0].pop("max_pages", None)
                pdfs[0]["min_pages"] = number + int(bound[1] == "plus de ")
    return plan


def group_plan(prompt, operation):
    text = " ".join(normalized(prompt).split())
    verb = text.split(" ", 1)[0]
    action = operation or START_ACTIONS.get(verb)
    if re.search(r"\b(?:et|puis|ensuite) (?:renomme\w*|deplace\w*)\b", text):
        raise ValueError("Validez le renommage ou le déplacement séparément.")
    if action in ("move", "rename"):
        if re.search(r"\b(?:supprim\w*|effac\w*|delete|remove|corbeille)\b", text) or re.search(
            r"\b(?:et|puis|ensuite) (?:renomme\w*|deplace\w*|regroupe\w*)\b", text
        ):
            raise ValueError("Effectuez chaque opération séparément pour vérifier ses effets.")
        if action == "rename":
            return None
        rewritten = (
            prompt.strip().split(maxsplit=1)[-1] if START_ACTIONS.get(verb) == "move" else prompt
        )
        groups = group_plan("regroupe " + rewritten, "group")
        for group in groups or []:
            group["criteria"]["operation"] = "move"
        return groups
    if operation not in (None, "group"):
        return None
    if not operation and START_ACTIONS.get(verb) in ("search", "clean", "delete"):
        return None
    failed_rules = False
    try:
        direct = rule_plan(prompt, operation)
    except ValueError:
        if (
            LIMIT.search(text)
            or re.search(r"\b(?:[kmg]i?o|[kmg]b|octets)\b", text)
            or text.count(";") + text.count(",") >= 12
        ):
            raise
        if re.search(r"\b(?:courts?|longs?)\b", text) and "page" not in text:
            raise
        failed_rules = True
        direct = None
    if direct:
        return direct
    if not operation and not re.search(
        r"\b(?:regroup\w*|rassembl\w*|classer?|rang\w*|trier?|separ\w*|organis\w*|group|sort|folders?|dossiers?|repertoires?)\b",
        text,
    ):
        return None
    if not failed_rules and _direct_criteria(prompt, operation) is not None:
        return None
    if re.search(r"\b(?:supprim\w*|effac\w*|delete|remove|corbeille)\b", text):
        raise ValueError("Séparez la mise en corbeille du regroupement.")
    return decode_plan(ask_ollama(prompt, INSTRUCTIONS, schema=SCHEMA), text)
