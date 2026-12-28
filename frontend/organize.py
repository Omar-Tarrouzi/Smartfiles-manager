"""Review a whole filing plan without changing the library."""

import hashlib
import json
from datetime import date
from html import escape

import streamlit as st

from .actions import confirm_plan, show_outcome

METHODS = {"group": "Copier", "collection": "Collection virtuelle", "move": "Déplacer"}


def size(value):
    for unit in ("o", "Kio", "Mio", "Gio"):
        if value < 1024 or unit == "Gio":
            return f"{value:.0f} o" if unit == "o" else f"{value:.1f} {unit}"
        value /= 1024


def describe(rule, kinds):
    terms = [kinds.get(rule["kind"], rule["kind"])]
    if rule.get("subjects"):
        terms.append(" ou ".join(rule["subjects"]))
    elif rule.get("keywords"):
        terms.append(rule["keywords"])
    for bound, sign in (("min", "≥"), ("max", "≤")):
        for measure in ("pages", "bytes"):
            value = rule.get(f"{bound}_{measure}")
            if value is not None:
                terms.append(sign + " " + (size(value) if measure == "bytes" else f"{value} p."))
    if rule.get("before"):
        terms.append("avant le " + rule["before"])
    return "  ·  ".join(terms)


def edit_groups(groups):
    state = st.session_state
    state["search_mode"] = "Par dossiers"
    state["rule_count"] = len(groups)
    for i, group in enumerate(groups):
        rule = group["criteria"]
        for field in (
            "kind",
            "before",
            "keywords",
            "min_pages",
            "max_pages",
            "min_bytes",
            "max_bytes",
            "destination",
        ):
            value = rule.get(field)
            if field == "destination":
                value = group[field]
            if field == "before":
                value = date.fromisoformat(value) if value else None
            if field == "keywords" and rule.get("subjects"):
                value = " ou ".join(rule["subjects"])
            state[f"rule_{i}_{field}"] = value
    state.pop("file_selection", None)


def rule_controls(kinds):
    state = st.session_state
    count = state.setdefault("rule_count", 2)
    types = [k for k in kinds if k != "doublon"]
    rows = []
    for i in range(count):
        base = f"rule_{i}_"
        with st.container(border=True):
            a, b, c = st.columns([1.1, 1, 1.5])
            name = a.text_input(
                f"Dossier {i + 1}",
                key=base + "destination",
                max_chars=80,
                placeholder="Nom du groupe",
            )
            kind = b.selectbox(
                "Type",
                types,
                format_func=kinds.get,
                index=types.index("pdf" if i == 0 else "image"),
                key=base + "kind",
            )
            keywords = c.text_input(
                "Sujet ou nom",
                key=base + "keywords",
                placeholder="Ex. vêtements ou chaussures",
                max_chars=120,
            )
            row = {"destination": name, "kind": kind, "keywords": keywords}
            if kind == "pdf":
                lo, hi = st.columns(2)
                for col, key, label in (
                    (lo, "min_pages", "Pages minimum"),
                    (hi, "max_pages", "Pages maximum"),
                ):
                    value = col.number_input(
                        label,
                        min_value=0,
                        value=None,
                        step=1,
                        key=base + key,
                        placeholder="Sans limite",
                    )
                    if value is not None:
                        row[key] = value
            with st.expander("Taille et date"):
                a, b, c = st.columns(3)
                for col, key, label in (
                    (a, "min_bytes", "Taille minimum"),
                    (b, "max_bytes", "Taille maximum"),
                ):
                    value = col.number_input(
                        label + " (octets)",
                        min_value=0,
                        value=None,
                        step=1,
                        key=base + key,
                        placeholder="Sans limite",
                    )
                    if value is not None:
                        row[key] = value
                        col.caption(size(value))
                before = c.date_input(
                    "Modifié avant le", value=None, key=base + "before", format="DD/MM/YYYY"
                )
                if before:
                    row["before"] = before.isoformat()
            rows.append(row)
    with st.container(horizontal=True):
        if st.button("Ajouter un dossier", icon=":material/add:", disabled=count >= 12):
            state["rule_count"] += 1
            st.rerun()
        if st.button("Retirer le dernier", disabled=count <= 1):
            state["rule_count"] -= 1
            st.rerun()
    return {"rules": rows}


def review_groups(groups, api, kinds, folders, show_details, library_id):
    first = groups[0]
    scan = first["scan_id"]
    key = hashlib.sha256(
        json.dumps(
            [
                scan,
                [
                    (g["criteria"], g["destination"], [i["path"] for i in g["items"]])
                    for g in groups
                ],
            ]
        ).encode()
    ).hexdigest()[:16]
    outcome = st.session_state.get("action_outcome")
    if outcome and outcome[0] == key:
        show_outcome(outcome[1])
        return
    st.subheader("Plan de rangement")
    badges = []
    for group in groups:
        count = group["total"]
        label = "fichier" if count == 1 else "fichiers"
        folder = escape(group["destination"])
        css = "" if count else "empty"
        badges.append(f'<span class="{css}"><b>{folder}</b>{count} {label}</span>')
    st.html('<div class="sf-summary">' + "".join(badges) + "</div>")
    if any(not group["items"] for group in groups):
        st.warning(
            "Une destination est vide. Seuls les groupes avec des fichiers cochés seront traités."
        )
    st.button("Modifier les critères", icon=":material/tune:", on_click=edit_groups, args=(groups,))
    if any(g.get("planner") == "ollama" for g in groups):
        st.warning(
            "Ollama a proposé ces critères. Vérifiez les résultats et cochez les fichiers à retenir."
        )
    if any(g.get("truncated_inventory") for g in groups):
        st.warning("Inventaire partiel. Des fichiers peuvent manquer.")
    if any(g.get("semantic_status") in ("unavailable", "partial") for g in groups):
        st.caption(
            "Recherche par sens limitée ou indisponible. Les noms et descriptions restent consultables."
        )
    if not any(g["items"] for g in groups):
        st.info(
            "Modifiez les critères ou parcourez les fichiers pour vérifier leurs noms et descriptions."
        )
        return
    method = st.radio(
        "Mode de rangement",
        list(METHODS),
        index=2 if first["criteria"]["operation"] == "move" else 0,
        format_func=METHODS.get,
        horizontal=True,
        key="method_" + key,
    )
    st.caption(
        {
            "group": "Les originaux restent en place. Les copies occupent de l’espace supplémentaire.",
            "move": "Les originaux changent de dossier. Annulation possible depuis Historique.",
            "collection": "Visible dans Fichiers. Un même fichier peut appartenir à plusieurs collections sans être dupliqué.",
        }[method]
    )
    batch = []
    volume = 0
    for idx, group in enumerate(groups):
        prefix = f"{key}_{idx}_"
        entries = {i["path"]: i for i in group["items"]}
        with st.container(border=True):
            st.badge(
                f"Groupe {idx + 1}   ·   {len(entries)} {'fichier' if len(entries) == 1 else 'fichiers'}",
                icon=":material/folder_open:",
                color="green",
            )
            st.text(describe(group["criteria"], kinds))
            if not entries:
                st.info(
                    "Aucun résultat pour ce groupe. Utilisez « Modifier les critères » pour ajuster la recherche."
                )
                continue
            existing = bool(
                method != "collection"
                and folders
                and st.checkbox("Utiliser un dossier existant", key=prefix + "existing")
            )
            if existing:
                dest = st.selectbox("Destination", folders, key=prefix + "to")
            else:
                dest = st.text_input(
                    "Nom de la collection" if method == "collection" else "Nouveau dossier",
                    value=group["destination"],
                    key=prefix + "new",
                    max_chars=80,
                ).strip()
            if group["total"] > len(entries):
                st.warning(
                    f"{len(entries)} premiers fichiers sur {group['total']}. Affinez si nécessaire."
                )
            manual = group.get("planner") == "ollama" or method == "move"
            if manual or any(item.get("semantic_match") for item in entries.values()):
                st.caption(
                    "Cochez les fichiers après vérification. Les suggestions par sens restent décochées par défaut."
                )
            if len(entries) <= 8:
                paths = []
                for n, (path, item) in enumerate(entries.items()):
                    pages = f" · {item['pages']} p." if "pages" in item else ""
                    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                        checked = st.checkbox(
                            "Retenir le fichier " + str(n + 1),
                            value=not manual and not item.get("semantic_match", False),
                            label_visibility="collapsed",
                            key=prefix + method + str(n),
                        )
                        st.text(path)
                        st.caption(
                            f"{item.get('reason', 'Filtres')}{pages} · {size(item['size_bytes'])}"
                        )
                    if checked:
                        paths.append(path)
            else:
                rows = st.data_editor(
                    [
                        {
                            "Choix": not manual and not item.get("semantic_match", False),
                            "Fichier": path,
                            "Critère": item.get("reason", "Filtres"),
                            "Pages": item.get("pages"),
                            "Taille": size(item["size_bytes"]),
                        }
                        for path, item in entries.items()
                    ],
                    hide_index=True,
                    width="stretch",
                    disabled=["Fichier", "Critère", "Pages", "Taille"],
                    column_order=["Choix", "Fichier", "Critère"]
                    + (["Pages"] if group["criteria"]["kind"] == "pdf" else [])
                    + ["Taille"],
                    key=prefix + method,
                )
                paths = [r["Fichier"] for r in rows if r["Choix"]]
            amount = sum(entries[p]["size_bytes"] for p in paths)
            st.caption(f"Sélection · {len(paths)} sur {len(entries)}   ·   {size(amount)}")
            if paths:
                batch.append({"paths": paths, "destination": dest, "existing": existing})
                volume += amount
            if st.checkbox("Voir le contenu et donner un avis", key=prefix + "inspect"):
                show_details(group, api, library_id, prefix)
    paths = [p for g in batch for p in g["paths"]]
    if not paths:
        st.caption("Cochez au moins un fichier pour vérifier l’opération.")
        return
    conflict = method == "move" and len(paths) != len(set(paths))
    if conflict:
        st.error(
            "Un fichier apparaît dans plusieurs destinations. Gardez une seule case cochée pour ce fichier."
        )
    if len(paths) > 100:
        st.warning("Sélectionnez au plus 100 fichiers par opération.")
    extra = size(volume) + " à copier" if method == "group" else "Aucune copie"
    st.write(
        f"**Destinations · {len(batch)} sur {len(groups)}**   ·   Fichiers cochés · {len(paths)}   ·   {extra}"
    )
    body = {"operation": method, "groups": batch}
    missing_name = any(not g["destination"] for g in batch)
    if missing_name:
        st.warning("Donnez un nom à chaque destination sélectionnée.")
    if st.button(
        "Vérifier l’opération",
        type="primary",
        disabled=conflict or missing_name or len(paths) > 100,
    ):
        st.session_state.pop("prepared_action", None)
        plan = api(f"/scans/{scan}/actions", "POST", body, recoverable=True)
        if plan:
            st.session_state["prepared_action"] = (key, body, plan)
    saved = st.session_state.get("prepared_action")
    if saved and saved[:2] == (key, body):
        confirm_plan(saved[2], key, api)
