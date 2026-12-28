"""Guided and natural-language entry points for the same file preview."""

import os
from html import escape

import streamlit as st

from .actions import render_action
from .file_preview import open_file
from .organize import review_groups, rule_controls, size

DEMO = os.getenv("SMARTFILES_DEMO") == "1"

ACTIONS = {
    "search": "Rechercher",
    "clean": "Nettoyer",
    "delete": "Supprimer",
    "group": "Regrouper",
    "move": "Déplacer",
    "rename": "Renommer",
}
KINDS = {
    "any": "Tous les types",
    "image": "Images",
    "video": "Vidéos",
    "audio": "Audio",
    "powerpoint": "PowerPoint (.ppt et .pptx)",
    "presentation": "Présentations",
    "document": "Documents",
    "tableur": "Tableurs",
    "temporaire": "Fichiers temporaires",
    "doublon": "Doublons exacts",
    "archive": "Archives",
    "code": "Code",
    "autre": "Autres fichiers",
    "pdf": "PDF",
    "ppt": "PowerPoint (.ppt)",
    "pptx": "PowerPoint (.pptx)",
}


def discard_preview():
    """A changed request can never confirm the plan of an earlier search."""
    for key in ("file_selection", "prepared_action", "action_outcome"):
        st.session_state.pop(key, None)


def use_example(prompt):
    discard_preview()
    st.session_state["natural_query"] = prompt
    st.session_state["natural_action"] = "auto"


def go_to(section):
    st.session_state["studio_view"] = section


def storage(info):
    scan = info.get("inventory")
    if not scan:
        return
    colors = ["#119479", "#6476df", "#e5aa49", "#cc708a", "#66adcc", "#9377b9", "#889b97"]
    categories = sorted(info["categories"].items(), key=lambda pair: -pair[1]["size_bytes"])
    spans = []
    labels = []
    for i, (kind, stats) in enumerate(categories):
        color = colors[i % len(colors)]
        spans.append(f'<span style="flex:{stats["size_bytes"]};background:{color}"></span>')
        labels.append(
            f'<span><i style="background:{color}"></i>{escape(KINDS.get(kind, kind))} <b>{size(stats["size_bytes"])}</b></span>'
        )
    cov = info["coverage"]
    vision = (
        f"{cov['described']} / {cov['eligible']} médias décrits"
        if cov["eligible"]
        else "Aucun média à décrire"
    )
    if DEMO:
        vision = "Démo · noms et métadonnées"
    st.html(f"""<section class="sf-storage"><div class="sf-line"><strong>{scan["total_files"]} fichiers · {size(scan["total_size_bytes"])}</strong><span>{vision}</span></div>
        <div class="sf-bar">{"".join(spans)}</div><div class="sf-labels">{"".join(labels)}</div></section>""")
    if scan["truncated"]:
        st.warning("Inventaire partiel. Les totaux couvrent uniquement les fichiers analysés.")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(f"Inventaire du {scan['created_at'][:10]} · {scan['created_at'][11:16]} UTC")
        st.button("Parcourir", icon=":material/folder_open:", on_click=go_to, args=("Fichiers",))
        st.button(
            "Actualiser" if DEMO else "Actualiser ou décrire",
            icon=":material/refresh:",
            on_click=go_to,
            args=("Analyser",),
        )


def render_selection(library_id, api):
    info = api(f"/libraries/{library_id}/overview")
    scan = info["inventory"]
    if scan is None or not scan["total_files"]:
        st.info(
            "Lancez un inventaire pour pouvoir rechercher et organiser vos fichiers."
            if not scan
            else "Aucun fichier indexé. Ajoutez des fichiers au dossier puis actualisez l’inventaire."
        )
        st.button("Ouvrir l’analyse", type="primary", on_click=go_to, args=("Analyser",))
        return
    with st.container(key="sf_composer"):
        with st.container(key="sf_search_mode"):
            mode = st.radio(
                "Mode de recherche",
                ("Demande libre", "Guidé", "Par dossiers"),
                horizontal=True,
                key="search_mode",
                on_change=discard_preview,
                label_visibility="collapsed",
            )
        guided = mode == "Guidé"
        manual = mode == "Par dossiers"
        if manual:
            body = rule_controls(KINDS)
        natural = not guided and not manual
        # Outside a form, editing a request clears its stale confirmation immediately.
        with st.container() if natural else st.form("selection_" + mode):
            if guided:
                action = st.radio(
                    "Action",
                    list(ACTIONS),
                    format_func=ACTIONS.get,
                    horizontal=True,
                    key="guided_action",
                )
                left, right, date_field = st.columns([1, 1.35, 1])
                kind = left.selectbox("Type de fichier", list(KINDS), format_func=KINDS.get)
                keywords = right.text_input(
                    "Mots-clés", placeholder="Ex. budget annuel", max_chars=120
                )
                before = date_field.date_input("Modifié avant le", value=None, format="DD/MM/YYYY")
                body = {
                    "operation": action,
                    "kind": kind,
                    "keywords": keywords,
                    "before": before.isoformat() if before else "",
                }
                with st.expander("Filtrer par taille ou nombre de pages"):
                    for col, field, label in zip(
                        st.columns(4),
                        ("min_bytes", "max_bytes", "min_pages", "max_pages"),
                        ("Min. en Mio", "Max. en Mio", "Min. pages PDF", "Max. pages PDF"),
                        strict=True,
                    ):
                        value = col.number_input(
                            label, min_value=0, step=1, value=None, placeholder="Libre"
                        )
                        if value is not None:
                            body[field] = value * (1024**2 if field.endswith("bytes") else 1)
            elif not manual:
                prompt = st.text_area(
                    "Votre demande",
                    height=106,
                    on_change=discard_preview,
                    placeholder="Ex. Mets les PDF de 1 à 3 pages dans « Cours » et les vidéos de guitare dans « Musique »",
                    max_chars=360,
                    key="natural_query",
                    label_visibility="collapsed",
                )
                body = {"prompt": prompt.strip()}
            options, submit = st.columns([2.15, 1], vertical_alignment="center")
            with options, st.container(horizontal=True, vertical_alignment="center"):
                if not guided and not manual:
                    with st.popover("Action", icon=":material/tune:"):
                        actions = {"auto": "Détection automatique", **ACTIONS}
                        action = st.radio(
                            "Forcer une action",
                            list(actions),
                            format_func=actions.get,
                            key="natural_action",
                            on_change=discard_preview,
                        )
                    if action != "auto":
                        body["operation"] = action
                        st.caption(ACTIONS[action])
                if DEMO:
                    body["semantic"] = False
                    st.caption("Démo sans Ollama · noms, dates, tailles et pages PDF")
                else:
                    body["semantic"] = st.checkbox(
                        "Inclure les résultats proches par le sens",
                        value=not guided,
                        help="Compare les descriptions visuelles. Le type, la taille, la date et les pages restent des critères stricts.",
                        on_change=discard_preview if natural else None,
                        key="semantic_" + mode,
                    )
            with submit:
                show_files = st.button if natural else st.form_submit_button
                submitted = show_files(
                    "Afficher les fichiers ciblés",
                    width="stretch",
                    type="primary",
                    icon=":material/search:",
                )
        if not guided and not manual:
            with st.container(horizontal=True, key="sf_samples", vertical_alignment="center"):
                st.caption("Essayer")
                for label, example, icon in (
                    (
                        "Trier en 3 dossiers",
                        "Mets les PDF de moins de deux pages dans « Courts », les images de vêtements ou chaussures dans « Mode » et les vidéos avec une guitare dans « Musique »",
                        "folder_copy",
                    ),
                    ("Doublons", "Trouve les doublons", "difference"),
                    ("Vieux PowerPoint", "Trouve les PowerPoint de plus de deux ans", "history"),
                    ("Par type", "Trie mes fichiers par type", "category"),
                ):
                    st.button(
                        label, on_click=use_example, args=(example,), icon=f":material/{icon}:"
                    )
    selection_key = (library_id, mode)
    if submitted:
        discard_preview()
        if body.get("prompt") != "":
            with st.spinner("Recherche dans l’inventaire…"):
                result = api(
                    f"/libraries/{library_id}/selection",
                    "POST",
                    body,
                    recoverable=True,
                    read_timeout=300,
                )
            if result is not None:
                st.session_state["file_selection"] = (selection_key, result)
            elif not manual:
                st.info(
                    "Pour définir plusieurs groupes sans interprétation automatique, choisissez Par dossiers."
                )
        else:
            st.warning("Saisissez une demande ou choisissez un exemple.")
    saved = st.session_state.get("file_selection")
    if saved and saved[0] == selection_key:
        result = saved[1]
        groups = result.get("groups", [])
        first = groups[0] if groups else result
        if first["scan_id"] != scan["id"]:
            st.info(
                "Inventaire actualisé. Relancez la recherche pour utiliser les fichiers à jour."
            )
        else:
            with st.container(border=True, key="sf_results"):
                if result.get("unknown_pdf_pages") and any(
                    "min_pages" in g["criteria"] or "max_pages" in g["criteria"]
                    for g in (groups or [result])
                ):
                    st.warning(
                        f"{result['unknown_pdf_pages']} PDF sans pagination lisible exclus du filtre de longueur."
                    )
                if (
                    not groups
                    and result["criteria"]["operation"] in ("group", "move")
                    and not result["needs_clarification"]
                ):
                    groups = [
                        dict(
                            result,
                            destination=KINDS[result["criteria"]["kind"]]
                            + " "
                            + result["criteria"]["keywords"],
                        )
                    ]
                if groups:
                    review_groups(groups, api, KINDS, info["folders"], show_details, library_id)
                else:
                    show_selection(result, api, library_id)
    with st.container(key="sf_overview"):
        storage(info)


def show_selection(result, api, library_id=None):
    criteria = result["criteria"]
    st.subheader("Résultats" if criteria["operation"] == "search" else "Aperçu de l’action")
    st.caption(f"{ACTIONS[criteria['operation']]} · {KINDS[criteria['kind']]}")
    for field, label in (("min_pages", "Minimum de pages"), ("max_pages", "Maximum de pages")):
        if field in criteria:
            st.caption(f"{label} · {criteria[field]}")
    for field, label in (("min_bytes", "Taille minimale"), ("max_bytes", "Taille maximale")):
        if field in criteria:
            st.caption(f"{label} · {size(criteria[field])}")
    if criteria.get("subjects"):
        st.text("Au moins un sujet · " + " ou ".join(criteria["subjects"]))
    elif criteria["keywords"]:
        st.text("Mots-clés · " + criteria["keywords"])
    if criteria["before"]:
        st.text("Modifié avant le · " + criteria["before"])
    if result["needs_clarification"]:
        st.warning(criteria["clarification"])
        return
    coverage = result.get("coverage", {})
    ranking = result.get("ranking", {})
    if ranking.get("status") == "shadow":
        st.caption(
            f"Classement expérimental évalué en parallèle · {ranking['candidates']} fichier(s) · modèle {ranking['version'][:8]}"
        )
    elif ranking.get("status") == "fallback":
        st.caption("Classement expérimental indisponible · résultats de la recherche hybride.")
    if coverage.get("eligible") and criteria["kind"] in ("video", "image", "any"):
        st.caption(
            f"Couverture visuelle du dossier · {coverage['described']}/{coverage['eligible']} décrits · "
            f"{coverage['pending']} en attente · {coverage['failed']} en erreur"
        )

    st.caption(
        f"Inventaire #{result['scan_id']} · {result['inventory_at'][:16].replace('T', ' ')} UTC"
    )
    if result.get("semantic_status") == "unavailable":
        st.caption(
            "Recherche par sens indisponible. Seules les correspondances par mots sont affichées."
        )
    if result.get("semantic_status") == "partial":
        st.caption(
            "La recherche par sens est limitée aux 100 premiers médias correspondants aux filtres."
        )
    if result.get("duplicate_partial"):
        st.warning("La comparaison des doublons est partielle ou certains fichiers ont changé.")
    if result["truncated_inventory"]:
        st.warning("L’inventaire est partiel. La sélection peut manquer des fichiers.")
    if not result["items"]:
        st.write("Aucun fichier dans cet inventaire ne correspond à ces critères.")
        if DEMO:
            st.caption("Essayez « Trier en 3 dossiers » ou parcourez les noms dans Fichiers.")
        elif criteria["keywords"]:
            st.caption("Pour rechercher dans le contenu, lancez une analyse avec l’option Ollama.")
        return

    total = result["total"]
    st.write(f"**{total} fichier**" if total == 1 else f"**{total} fichiers**")
    if result["total"] > len(result["items"]):
        st.caption(f"{len(result['items'])} premiers résultats affichés.")
    if result["visual_matches"]:
        st.caption(
            f"{result['visual_matches']} résultat(s) trouvé(s) grâce aux descriptions visuelles."
        )
    st.dataframe(
        [
            {
                "Fichier": item["path"],
                "Type": KINDS.get(item["category"], item["category"]),
                "Taille": size(item["size_bytes"]),
                "Modifié le (UTC)": item["modified_at"][:10],
                **({"Pages": item["pages"]} if "pages" in item else {}),
                "Description": item["description"],
                "Correspondance": "Par le sens" if item.get("semantic_match") else "Critères",
                **({"Copie conservée": item["duplicate_of"]} if "duplicate_of" in item else {}),
                "Scènes (s)": ", ".join(f"{seconds:g}" for seconds in item["timestamps"]),
            }
            for item in result["items"]
        ],
        hide_index=True,
        width="stretch",
    )

    show_details(result, api, library_id)
    if criteria["operation"] == "search" and library_id is not None:
        st.button("Organiser cette sélection", on_click=organize_search, args=(result,))
    else:
        render_action(result, api)


def organize_search(result):
    st.session_state["file_selection"][1]["criteria"] = {**result["criteria"], "operation": "group"}


def show_details(result, api, library_id, prefix=""):
    ranking = result.get("ranking", {})
    # This alternative makes long names, descriptions and timestamps readable on narrow screens.
    by_path = {item["path"]: item for item in result["items"]}
    with st.expander("Détails d’un fichier"):
        path = st.selectbox("Fichier", list(by_path), key=f"{prefix}sf_detail_{result['scan_id']}")
        item = by_path[path]
        st.text(path)
        st.caption(
            f"{KINDS.get(item['category'], item['category'])} · Modifié le {item['modified_at'][:10]} UTC"
        )
        if item["description"]:
            st.text(item["description"])
        if item.get("duplicate_of"):
            st.text("Copie conservée · " + item["duplicate_of"])
        if item["timestamps"]:
            st.caption("Scènes : " + ", ".join(f"{value:g} s" for value in item["timestamps"]))

        open_file(result["scan_id"], path, api, context=prefix + "selection")
        if library_id and ranking.get("receipt"):
            st.caption("Ce fichier correspond-il à votre demande ?")
            position = list(by_path).index(path)
            for column, relevant, label in zip(
                st.columns(2), (True, False), ("Oui, pertinent", "Hors sujet"), strict=True
            ):
                if column.button(
                    label, key=f"{prefix}review_{ranking['request_id']}_{position}_{relevant}"
                ):
                    saved = api(
                        f"/libraries/{library_id}/feedback",
                        "POST",
                        {"receipt": ranking["receipt"], "position": position, "relevant": relevant},
                        recoverable=True,
                    )
                    if saved:
                        st.success("Avis enregistré pour cette prédiction.")
