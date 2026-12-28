"""Parse independently reviewable destinations in a grouping request."""

import re
import unicodedata

from .selection import ARTICLES, NUMBERS, START_ACTIONS, TYPE_WORDS, _direct_criteria, validate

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


BOUNDS = {"min_pages", "max_pages", "min_bytes", "max_bytes"}
UNITS = {
    "kio": 1024,
    "mio": 1024**2,
    "gio": 1024**3,
    "ko": 1024,
    "mo": 1024**2,
    "go": 1024**3,
    "kb": 1024,
    "mb": 1024**2,
    "gb": 1024**3,
    "octets": 1,
}
NUMBER = r"(?:\d+|une|" + "|".join(NUMBERS) + ")"
LIMIT = re.compile(
    rf"(?:entre ({NUMBER}) et |de ({NUMBER}) a |"
    r"(moins de |moins d'|au plus |au maximum |plus de |plus d'|au moins |minimum |maximum |min |max |exactement |<=|>=|<|>|=))?"
    rf"\s*({NUMBER})\s*(pages?|[kmg]i?o|[kmg]b|octets)\b"
    r"( (?:au )?(?:maximum|minimum|max|min)| ou (?:moins|plus))?"
)
TARGET = re.compile(
    r"\s*(?:→|->|=>|(?: dans | vers | into )(?:un |le |l')?"
    r"(?:(?:dossier|repertoire|folder) *(?:(?:nomme|appele|intitule) *:?\s*)?)?)"
    r'\s*(?:["«]([^"»]+)["»]|([\w][\w .-]*))$'
)


def rule(data):
    if not isinstance(data, dict) or not data:
        raise ValueError("Critères invalides.")
    criteria = validate({k: v for k, v in data.items() if k not in BOUNDS})
    if (
        BOUNDS.intersection(data)
        and criteria["kind"] == "any"
        and criteria["operation"] in ("group", "move")
        and not data.get("clarification")
    ):
        criteria["clarification"] = ""
    for key in BOUNDS.intersection(data):
        if type(data[key]) is not int or not 0 <= data[key] <= 2**53:
            raise ValueError("Limite numérique invalide.")
        if key.endswith("pages") and criteria["kind"] != "pdf":
            raise ValueError("Le nombre de pages nécessite le type PDF.")
        criteria[key] = data[key]
    for unit in ("pages", "bytes"):
        if criteria.get("min_" + unit, 0) > criteria.get("max_" + unit, 2**53):
            raise ValueError("Le minimum dépasse le maximum.")
    if criteria["operation"] in ("group", "move", "search") and criteria["keywords"]:
        subjects = re.split(r"\s+(?:et|ou|or)\s+|[,/]", criteria["keywords"], flags=re.IGNORECASE)
        if len(subjects) > 1:
            criteria["subjects"] = [
                re.sub(r"^(?:des? |les |une? |la |le |d[’'])", "", s.strip(), flags=re.IGNORECASE)
                for s in subjects
            ]
            if not all(re.search(r"[^\W_]", s) for s in criteria["subjects"]):
                raise ValueError("Précisez les sujets à rechercher.")
    return criteria


def guided_plan(data):
    if not isinstance(data, list) or not 1 <= len(data) <= 12:
        raise ValueError("Choisissez de 1 à 12 groupes.")
    groups = []
    for row in data:
        if not isinstance(row, dict) or row.keys() - (
            {"destination", "kind", "before", "keywords"} | BOUNDS
        ):
            raise ValueError("Critères de groupe invalides.")
        values = row.copy()
        name = values.pop("destination", "")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError("Nommez chaque groupe avec 1 à 80 caractères.")
        criteria = rule(dict(values, operation="group"))
        if criteria["kind"] == "doublon" or criteria["clarification"]:
            raise ValueError("Précisez un type ou un sujet pour chaque groupe.")
        groups.append({"destination": name.strip(), "criteria": criteria})
    return groups


def number(s):
    return int(s) if s.isdigit() else NUMBERS.get(s, 1)


def limits(match):
    low, first, prefix, value, unit, suffix = match.groups()
    field = "pages" if unit.startswith("page") else "bytes"
    scale = UNITS.get(unit, 1)
    value = number(value) * scale
    lower, upper = "min_" + field, "max_" + field
    if low or first:
        return {lower: number(low or first) * scale, upper: value}
    if prefix in ("moins de ", "moins d'", "<"):
        return {upper: value - 1}
    if prefix in ("plus de ", "plus d'", ">"):
        return {lower: value + 1}
    if (
        prefix in ("au moins ", "minimum ", "min ", ">=")
        or suffix
        and ("min" in suffix or "plus" in suffix)
    ):
        return {lower: value}
    if prefix in ("au plus ", "au maximum ", "maximum ", "max ", "<=") or suffix:
        return {upper: value}
    return {lower: value, upper: value}


def bounded_search(prompt, operation):
    """Read the same bounds in a single search, without a model guessing the numbers."""
    text = " ".join(normalized(prompt).split()).strip(".!? ")
    verb, _, rest = text.partition(" ")
    if operation not in (None, "search") or not LIMIT.search(text):
        return None
    if START_ACTIONS.get(verb) == "search" or verb in (
        "montre",
        "affiche",
        "chercher",
        "rechercher",
    ):
        text = rest
    if ARTICLES.sub("", text).partition(" ")[0] not in TYPE_WORDS:
        return None
    groups = rule_plan("regroupe " + text, "group")
    if not groups or len(groups) != 1:
        raise ValueError("Utilisez Par dossiers pour plusieurs sélections.")
    return groups[0]["criteria"] | {"operation": "search"}


def _remove_limits(clause):
    # Strip words introducing a constraint only in front of that constraint.
    # Removing all occurrences of « de », « avec » or « et » changes subjects.
    stripped = LIMIT.sub(" \x00 ", clause).replace("(", " ").replace(")", " ")
    stripped = re.sub(
        r"\b(?:(?:et|courts?|longs?|ayant|avec|contenant|comptant|faisant|pesant|"
        r"qui (?:ont|contiennent|comptent|font)|de taille|dont la taille est|de)\s+)+(?=\x00)",
        "",
        stripped,
    )
    # In « PDF de deux pages et sur le sport », the conjunction belongs to the bound.
    stripped = re.sub(r"\x00\s+et\s+(?=(?:sur|avec|contenant|de)\s)", " ", stripped)
    return " ".join(stripped.replace("\x00", " ").split())


def rule_plan(prompt, operation):
    original = " ".join(
        re.sub(
            r"(?m)(?<![,;])\n+(?=\s*(?:les|mes|des|pdf|images|photos|vid[eé]os)\b)",
            "; ",
            prompt,
            flags=re.IGNORECASE,
        ).split()
    ).strip(".!? ")
    text = (
        normalized(original)
        .removesuffix(" inclure les resultats proches par le sens")
        .rstrip(".!? ")
    )
    text = re.sub(
        r"^(?:(?:peux[- ]tu |merci de |je veux |stp |j\x27aimerais |s\x27il te plait )+)", "", text
    )
    verb, _, rest = text.partition(" ")
    action = START_ACTIONS.get(verb)
    if verb in {
        "met",
        "mets",
        "mettez",
        "mettre",
        "range",
        "ranger",
        "classe",
        "organise",
        "trie",
        "regrouper",
        "groupe",
        "trier",
        "organiser",
        "rassembler",
        "classer",
        "copie",
        "sort",
        "group",
        "separe",
    }:
        action = "group"
    if (operation or action) != "group":
        return None
    if action == "group":
        text = rest
    types = "|".join(re.escape(normalized(k)) for k in (*TYPE_WORDS, "longs", "courts"))
    connector = r"(?:et|and|puis|ensuite)(?: (?:enfin|puis|ensuite|finally))? "
    split = re.compile(
        rf"\s*[,;]\s*(?:{connector})?|\s+{connector}(?=(?:(?:les|mes|des|the) )?(?:{types})\b)"
    )
    clauses = split.split(text)
    if (
        len(clauses) == 1
        and not re.search(r"\bpdfs?\b| dans | vers |→|->|=>| ou |/| et ", text)
        and not LIMIT.search(text)
    ):
        return None
    groups = []
    short_limit = None
    offset = normalized(original).find(text)
    if len(clauses) > 12:
        raise ValueError("Préparez au plus 12 dossiers par demande.")
    for clause in clauses:
        pos = text.find(clause)
        clause = DESTINATION.sub("", clause).strip()
        dest = TARGET.search(clause)
        name = None
        if dest:
            i = dest.start(1 if dest[1] else 2)
            j = dest.end(1 if dest[1] else 2)
            name = original[offset + pos + i : offset + pos + j] if offset >= 0 else clause[i:j]
            clause = clause[: dest.start()].strip()
        clause = ARTICLES.sub("", ANY_SUBJECT.sub("", clause)).strip()
        if re.fullmatch(r"(?:pdfs? )?longs?", clause) and short_limit is not None:
            criteria = rule({"operation": "group", "kind": "pdf", "min_pages": short_limit + 1})
            label = "PDF longs"
        else:
            bounds = {}
            clause = clause.replace("≤", "<=").replace("≥", ">=")
            clause = re.sub(
                r"\b(?:inferieur|superieur)(e?s?) ou egal\w* a ",
                lambda m: "<=" if m[0].startswith("inf") else ">=",
                clause,
            )
            clause = re.sub(r"\b(?:inferieurs? a|under) ", "<", clause)
            clause = re.sub(r"\b(?:superieurs? a|over) ", ">", clause)
            for match in LIMIT.finditer(clause):
                new = limits(match)
                if bounds.keys() & new.keys():
                    raise ValueError("Précisez une seule plage par critère.")
                bounds.update(new)
            if bounds:
                clause = _remove_limits(clause)
            elif re.match(r"pdfs? .*\b(?:courts?|longs?|pages?)\b", clause):
                raise ValueError(
                    "Précisez la longueur, par exemple « PDF courts (une page maximum), les longs dans un autre »."
                )
            clause = re.sub(r"\s*/\s*", " ou ", clause)
            data = _direct_criteria("regroupe " + clause, "group")
            kind, _, topic = clause.partition(" ")
            if (
                not data
                and kind in TYPE_WORDS
                and topic
                and not re.search(
                    r"\b(?:sauf|sans|hors|pas|except|avant|apres|dans|moins|plus|pages?)\b", topic
                )
            ):
                data = {"kind": TYPE_WORDS[kind], "operation": "group", "keywords": topic}
            if not data or data.get("clarification") or data.get("kind") == "doublon":
                raise ValueError(f"Groupe à préciser · {clause}. Utilisez le mode Par dossiers.")
            criteria = rule(data | bounds)
            label = clause.capitalize()
            if criteria["kind"] == "pdf" and not criteria["keywords"]:
                label = "PDF"
                if "max_pages" in bounds and "min_pages" not in bounds:
                    short_limit = bounds["max_pages"]
                    label = "PDF courts"
                elif "min_pages" in bounds and "max_pages" not in bounds:
                    label = "PDF longs"
                elif "min_pages" in bounds:
                    label = f"PDF {bounds['min_pages']} à {bounds['max_pages']} pages"
            elif criteria["kind"] == "image" and criteria["keywords"] == "vêtements":
                label = "Photos de vêtements"
        groups.append({"destination": name.strip() if name else label, "criteria": criteria})
    return groups


FOLDERS = {
    "image": "Images",
    "video": "Vidéos",
    "audio": "Audio",
    "document": "Documents",
    "presentation": "Présentations",
    "tableur": "Tableurs",
    "archive": "Archives",
    "code": "Code",
    "temporaire": "Temporaires",
    "autre": "Autres",
}


def automatic_groups(prompt, operation, report):
    text = " ".join(normalized(prompt).split()).strip(".!? ")
    by_kind = re.fullmatch(
        r"(regroupe|groupe|classe|trie|organise|range|deplace|separe|trier|classer|regrouper) (?:(?:(?:tous|les|mes|ces) )*fichiers )?(?:par|selon (?:leur|le)) (?:types?|categories?)",
        text,
    )
    if not by_kind or operation not in (None, "group", "move"):
        return None
    action = operation or ("move" if by_kind[1] == "deplace" else "group")
    categories = {entry["category"] for entry in report["files"]}
    return [
        {"destination": label, "criteria": rule({"kind": kind, "operation": action})}
        for kind, label in FOLDERS.items()
        if kind in categories
    ]
