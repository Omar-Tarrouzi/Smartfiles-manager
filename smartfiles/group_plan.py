"""Parse independently reviewable destinations in a grouping request."""

import re
import unicodedata

from .selection import NUMBERS, START_ACTIONS, TYPE_WORDS, _direct_criteria, validate

DESTINATION = re.compile(
    r" dans (?:un|le|l') *(?:(?:meme|autre|premier|deuxieme|second|troisieme|"
    r"quatrieme|cinquieme|\d+(?:er|e|eme)?) *)?(?:dossier|repertoire)?$"
)
ANY_SUBJECT = re.compile(
    r" (?:quel ?que soit (?:leur|le|son) (?:sujet|theme)|peu importe (?:leur|le) (?:sujet|theme))$"
)


def normalized(text):
    text = unicodedata.normalize("NFKD", text.casefold().replace("’", "'"))
    return "".join(c for c in text if not unicodedata.combining(c))


def rule_plan(prompt, operation):
    text = " ".join(normalized(prompt).split()).strip(".!? ")
    text = text.removesuffix(" inclure les resultats proches par le sens").rstrip(".!? ")
    verb, _, rest = text.partition(" ")
    action = START_ACTIONS.get(verb)
    if verb in {"met", "mets", "mettez", "mettre", "range", "classe"} and " dossier" in rest:
        action = "group"
    if (operation or action) != "group":
        return None
    if action == "group":
        text = rest
    types = "|".join(re.escape(normalized(kind)) for kind in (*TYPE_WORDS, "longs", "courts"))
    connector = r"(?:et|and|puis|ensuite)(?: (?:enfin|puis|ensuite|finally))? "
    clauses = re.split(
        rf"\s*[,;]\s*(?:{connector})?|\s+{connector}(?=(?:(?:les|mes|des|the) )?(?:{types})\b)",
        text,
    )
    if len(clauses) == 1 and not re.search(r"\bpdfs?\b", text) and not DESTINATION.search(text):
        return None
    groups = []
    short_limit = None
    for clause in clauses:
        clause = DESTINATION.sub("", clause).strip()
        clause = re.sub(r"^(?:les|des|mes|the)\s+", "", clause)
        if re.match(r"pdfs?\b", clause):
            clause = ANY_SUBJECT.sub("", clause)
        if re.match(r"(?:images?|photos?|videos?|clips?)\b", clause):
            clause = re.sub(r"\s*/\s*", " ou ", clause)
        pdf_length = re.match(r"^(?:pdfs?\b|longs?\b)", clause) and (
            clause in {"pdf", "pdfs"} or re.search(r"\b(?:courts?|longs?|pages?)\b", clause)
        )
        if pdf_length:
            if clause in {"pdf", "pdfs"}:
                label, bounds = "PDF", {}
            elif re.fullmatch(r"(?:pdfs? )?longs?", clause) and short_limit is not None:
                label, bounds = "PDF longs", {"min_pages": short_limit + 1}
            else:
                match = re.fullmatch(
                    r"pdfs?\s+(?:courts?\s*)?\(?\s*"
                    r"(?:(?:ayant|avec|contenant|comptant|qui (?:ont|contiennent|comptent)) )?"
                    r"(moins de |moins d'|au plus |au maximum |plus de |de )?"
                    r"(\d+|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix) pages?"
                    r"( (?:au )?maximum| max| ou moins)?\s*\)?",
                    clause,
                )
                if not match:
                    raise ValueError(
                        "Précisez la longueur, par exemple « PDF courts (une page maximum), les longs dans un autre »."
                    )
                prefix, number, inclusive = match.groups()
                n = int(number) if number.isdigit() else NUMBERS.get(number, 1)
                if prefix == "plus de ":
                    label, bounds = "PDF longs", {"min_pages": n + 1}
                else:
                    short_limit = n - 1 if prefix in {"moins de ", "moins d'"} else n
                    label, bounds = "PDF courts", {"max_pages": short_limit}
                    if prefix in (None, "de ") and not inclusive:
                        bounds["min_pages"] = n
            criteria = validate({"operation": "group", "kind": "pdf"}) | bounds
        else:
            data = _direct_criteria("regroupe " + clause, "group")
            if not data or data.get("clarification") or data.get("kind") == "doublon":
                raise ValueError(
                    f"Groupe à préciser : « {clause} ». Indiquez le type et le sujet de ce groupe."
                )
            criteria = validate(data)
            if criteria["kind"] in {"image", "video"} and (
                " ou " in criteria["keywords"] or re.match(r"^\w+ (?:de |des |d')", clause)
            ):
                subjects = re.split(r"\s+(?:et|ou)\s+", criteria["keywords"])
                if len(subjects) > 1:
                    criteria["subjects"] = [re.sub(r"^(?:des? |les |d')", "", s) for s in subjects]
            label = clause.capitalize()
            if criteria["kind"] == "image" and criteria["keywords"] == "vêtements":
                label = "Photos de vêtements"
        groups.append({"destination": label, "criteria": criteria})
    return groups
