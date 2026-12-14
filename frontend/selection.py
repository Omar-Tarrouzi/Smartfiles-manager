"""Guided and natural-language entry points for the same file preview."""

import streamlit as st

from .actions import render_action
from .file_preview import open_file

ACTIONS = {
    "search": "Rechercher",
    "clean": "Nettoyer",
    "delete": "Supprimer",
    "group": "Regrouper",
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


def use_example(prompt):
    st.session_state["natural_query"] = prompt
    st.session_state["natural_action"] = "auto"


def render_selection(library_id, api):
    with st.container(key="sf_composer"):
        search_controls(library_id, api)


def search_controls(library_id, api):
    with st.container(key="sf_search_mode"):
        mode = st.radio(
            "Mode de recherche",
            ("Guidé", "Demande libre"),
            horizontal=True,
            key="search_mode",
            label_visibility="collapsed",
        )
    guided = mode == "Guidé"
    if not guided:
        with st.expander("Exemples de demandes"):
            for example in (
                "Regroupe mes vidéos de chiens",
                "Supprime les PowerPoint de plus de deux ans",
            ):
                st.button(
                    example,
                    on_click=use_example,
                    args=(example,),
                    width="stretch",
                    key=f"sample_{example}",
                )
    with st.form("selection_guided" if guided else "selection_prompt"):
        actions = ACTIONS if guided else {"auto": "Détection automatique", **ACTIONS}
        action = st.radio(
            "Action",
            list(actions),
            format_func=actions.get,
            horizontal=True,
            key="guided_action" if guided else "natural_action",
        )
        if guided:
            left, right, date_field = st.columns([1, 1.35, 1])
            kind = left.selectbox("Type de fichier", list(KINDS), format_func=KINDS.get)
            keywords = right.text_input(
                "Mots-clés",
                placeholder="Par ex. chien, budget",
                max_chars=120,
            )
            before = date_field.date_input(
                "Modifié avant le",
                value=None,
                format="DD/MM/YYYY",
                help="Laissez vide pour inclure toutes les dates.",
            )
            body = {
                "operation": action,
                "kind": kind,
                "keywords": keywords,
                "before": before.isoformat() if before else "",
            }
        else:
            prompt = st.text_input(
                "Votre demande",
                placeholder="Ex. Regroupe mes vidéos de chiens",
                max_chars=360,
                key="natural_query",
            )
            body = {"prompt": prompt.strip()}
            if action != "auto":
                body["operation"] = action
        options, submit = st.columns([1.6, 1], vertical_alignment="center")
        body["semantic"] = options.checkbox(
            "Inclure les résultats proches par le sens",
            value=not guided,
            help="Compare les descriptions d’images et vidéos. Les filtres de type et de date restent exacts.",
            key="semantic_guided" if guided else "semantic_natural",
        )
        with submit:
            submitted = st.form_submit_button(
                "Afficher les fichiers ciblés",
                width="stretch",
                type="primary",
                icon=":material/search:",
            )

    selection_key = (library_id, mode)
    if submitted:
        st.session_state.pop("file_selection", None)
        if not guided and not body["prompt"]:
            st.warning("Saisissez une demande.")
            return
        with st.spinner("Préparation de la sélection…"):
            result = api(
                f"/libraries/{library_id}/selection",
                "POST",
                body,
                recoverable=True,
                read_timeout=300 if not guided else 30,
            )
        if result is not None:
            st.session_state["file_selection"] = (selection_key, result)
    saved = st.session_state.get("file_selection")
    if saved and saved[0] == selection_key:
        with st.container(border=True, key="sf_results"):
            result = saved[1]
            if "groups" in result:
                groups = result["groups"]
                if groups[0].get("planner") == "ollama":
                    st.info(
                        "Plan proposé par Ollama. Vérifiez les critères et sélectionnez les fichiers à copier dans chaque groupe."
                    )
                    for group in groups:
                        rule = group["criteria"]
                        details = [KINDS[rule["kind"]]]
                        if rule["keywords"]:
                            details.append(rule["keywords"])
                        if "min_pages" in rule:
                            details.append(f"minimum {rule['min_pages']} page(s)")
                        if "max_pages" in rule:
                            details.append(f"maximum {rule['max_pages']} page(s)")
                        st.text(f"{group['destination']} · " + " · ".join(details))
                if "library_name" in result:
                    st.caption(
                        f"Dossier analysé · {result['library_name']} · {result['inventory_count']} fichiers"
                    )
                    if not any(group["total"] for group in groups):
                        st.info(
                            "Vérifiez le dossier actif en haut de la page, puis relancez la recherche."
                        )
                if result["unknown_pdf_pages"]:
                    st.warning(
                        f"{result['unknown_pdf_pages']} PDF sans nombre de pages connu. Relancez Analyser. Les PDF protégés, illisibles ou de plus de 16 Mio sont exclus du tri par longueur."
                    )
                if any(g["criteria"].get("max_pages") == 0 for g in groups):
                    st.info(
                        "« Moins d’une page » signifie strictement moins de 1. Pour inclure les PDF d’une page, écrivez « une page maximum »."
                    )
                index = st.radio(
                    "Dossier à vérifier",
                    range(len(groups)),
                    format_func=lambda i: f"{groups[i]['destination']} ({groups[i]['total']})",
                    key=f"group_choice_{library_id}_{groups[0]['scan_id']}",
                    horizontal=True,
                )
                result = groups[index]
            show_selection(result, api)


def show_selection(result, api):
    criteria = result["criteria"]
    st.subheader("Résultats" if criteria["operation"] == "search" else "Aperçu de l’action")
    st.caption(f"{ACTIONS[criteria['operation']]} · {KINDS[criteria['kind']]}")
    for field, label in (("min_pages", "Minimum de pages"), ("max_pages", "Maximum de pages")):
        if field in criteria:
            st.caption(f"{label} · {criteria[field]}")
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
        if criteria["keywords"]:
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

    # This alternative makes long names, descriptions and timestamps readable on narrow screens.
    by_path = {item["path"]: item for item in result["items"]}
    with st.expander("Détails d’un fichier"):
        path = st.selectbox("Fichier", list(by_path), key=f"sf_detail_{result['scan_id']}")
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

        open_file(result["scan_id"], path, api, context="selection")
    render_action(result, api)
