"""Review, execute and restore an explicit file selection."""

import hashlib
import json
import re
from pathlib import PurePosixPath

import streamlit as st

STATES = {
    "running": "Interrompue ou en cours",
    "completed": "Terminée",
    "partial": "Résultat partiel",
    "failed": "Échec",
    "restored": "Restaurée",
}
ITEM_STATES = {
    "linked": "Ajouté",
    "unlinked": "Lien retiré",
    "planned": "En attente",
    "copied": "Copié",
    "moved": "Déplacé",
    "renamed": "Renommé",
    "trashed": "En corbeille",
    "failed": "Échec",
    "restored": "Restauré",
    "restore_blocked": "Restauration bloquée",
}


LABELS = {
    "collection": "Collection",
    "move": "Déplacement",
    "rename": "Renommage",
    "group": "Copie",
    "clean": "Nettoyage",
    "delete": "Mise en corbeille",
}


def suggested_name(item, index):
    """Build a readable stem from the saved observation, with no extra model call."""
    stop = {
        "sur",
        "une",
        "des",
        "dans",
        "est",
        "avec",
        "les",
        "qui",
        "the",
        "and",
        "image",
        "photo",
        "vidéo",
        "voit",
        "montre",
        "cette",
        "pour",
        "que",
        "personne",
        "fichier",
    }
    tokens = re.findall(r"[^\W_]+", item.get("description", "").casefold())
    words = list(dict.fromkeys(t for t in tokens if len(t) > 2 and t not in stop))[:5]
    subject = "-".join(words)[:48].rstrip("-") or item["category"]
    return f"{item['modified_at'][:10]}_{subject}_{index:03d}"


def show_outcome(action):
    st.write(f"**{STATES[action['state']]}** · {action['library']['name']}")
    if action["destination"]:
        st.text("Destination · " + action["destination"])
    st.dataframe(
        [
            {
                "Fichier": item["path"],
                **(
                    {"Cible prévue": item["target"]}
                    if "target" in item
                    else ({"Collection": item["folder"]} if "folder" in item else {})
                ),
                "Résultat": ITEM_STATES[item["status"]],
                "Détail": item.get("message", ""),
            }
            for item in action["items"]
        ],
        hide_index=True,
        width="stretch",
    )
    if action["operation"] == "collection":
        st.caption(
            "Les collections sont accessibles depuis Fichiers. Les originaux restent à leur emplacement."
        )


def render_action(result, api):
    operation = result["criteria"]["operation"]
    if operation not in LABELS or not result["items"]:
        return
    paths = [item["path"] for item in result["items"]]
    key = hashlib.sha256(
        json.dumps(
            [result["scan_id"], operation, paths, result.get("destination"), result.get("planner")],
            ensure_ascii=False,
        ).encode(),
    ).hexdigest()[:16]
    heading = {
        "group": "Regrouper les fichiers",
        "move": "Déplacer les fichiers",
        "rename": "Renommer les fichiers",
    }.get(operation, "Déplacer vers la corbeille")
    with st.expander(heading, expanded=True):
        st.caption(
            {
                "group": "Les fichiers seront copiés dans un nouveau dossier.",
                "move": "Les originaux changeront de dossier. Vous pourrez annuler depuis l’historique.",
                "rename": "Modifiez les noms proposés à partir de la date de modification et de la description disponible. L’extension reste inchangée.",
            }.get(
                operation, "Les fichiers sélectionnés pourront être restaurés depuis l’historique."
            )
        )
        exact_paths = [item["path"] for item in result["items"] if not item.get("semantic_match")]
        if operation == "group" and len(exact_paths) < len(paths):
            st.caption(
                "Les correspondances par le sens sont à ajouter après avoir vérifié leur contenu."
            )
        picked = st.multiselect(
            "Fichiers à inclure",
            paths,
            default=exact_paths
            if operation == "group" and result.get("planner") != "ollama"
            else [],
            key=f"choose_action_{key}",
        )
        body = {"operation": operation, "paths": picked}
        if operation in ("group", "move"):
            body["destination"] = st.text_input(
                "Nom du nouveau dossier",
                value=result.get("destination", ""),
                placeholder="Par ex. Vidéos de chiens",
                max_chars=80,
                key=f"folder_action_{key}",
            ).strip()
        if operation == "rename":
            body["names"] = []
            for path in picked:
                index = paths.index(path)
                item = result["items"][index]
                name = st.text_input(
                    f"Nouveau nom sans extension · {path}",
                    value=suggested_name(item, index + 1),
                    max_chars=80,
                    key=f"name_{key}_{index}",
                ).strip()
                body["names"].append(name)
                st.caption("Nom proposé · " + name + PurePosixPath(path).suffix)
        if st.button("Vérifier l’opération", disabled=not picked, key=f"plan_action_{key}"):
            st.session_state.pop("prepared_action", None)
            st.session_state.pop("action_outcome", None)
            plan = api(f"/scans/{result['scan_id']}/actions", "POST", body, recoverable=True)
            if plan:
                st.session_state["prepared_action"] = (key, body, plan)
        saved = st.session_state.get("prepared_action")
        if saved and saved[:2] == (key, body):
            confirm_plan(saved[2], key, api)
        outcome = st.session_state.get("action_outcome")
        if outcome and outcome[0] == key:
            show_outcome(outcome[1])


def confirm_plan(plan, key, api):
    st.write(f"**{len(plan['items'])} fichier(s) à confirmer**")
    if plan["destination"]:
        st.text("Destination · " + plan["destination"])
    for item in plan["items"]:
        st.text(
            item["path"]
            + (
                " → " + item["target"]
                if "target" in item
                else (" → " + item["folder"] if "folder" in item else "")
            )
        )
    with st.form(f"confirm_action_{plan['id']}"):
        confirmed = st.checkbox("J’ai vérifié la liste et je confirme cette opération.")
        submit = st.form_submit_button(
            {
                "group": "Confirmer la copie",
                "collection": "Créer les collections",
                "move": "Confirmer le déplacement",
                "rename": "Confirmer le renommage",
            }.get(plan["operation"], "Confirmer la mise en corbeille"),
            type="primary",
        )
    if submit and not confirmed:
        st.warning("Cochez la confirmation pour continuer.")
    if submit and confirmed:
        outcome = api(
            f"/actions/{plan['id']}/execute",
            "POST",
            {"confirm": True},
            recoverable=True,
            read_timeout=90,
        )
        if outcome:
            st.session_state.pop("prepared_action", None)
            st.session_state["action_outcome"] = (key, outcome)
            refresh(outcome, api)
            st.rerun()


def refresh(action, api):
    if action["operation"] == "collection":
        return
    library_id = action["library"]["id"]
    job = api(f"/libraries/{library_id}/jobs", "POST", {}, recoverable=True)
    if job:
        st.session_state["job_id"] = job["id"]
        st.session_state["refresh_job"] = job["id"]
    else:
        st.session_state["notice"] = "Opération enregistrée. Relancez l’inventaire dans Analyser."


def action_history(api):
    st.subheader("Opérations et corbeille")
    actions = api("/actions")["items"]
    if not actions:
        st.caption("Les opérations confirmées apparaîtront ici.")
        return
    by_id = {action["id"]: action for action in actions}

    def label(action_id):
        action = by_id[action_id]
        name = LABELS[action["operation"]] + (
            " · " + action["destination"] if action["destination"] else ""
        )
        return (
            f"{name} · {action['library']['name']} · {action['created_at'][:16].replace('T', ' ')}"
        )

    selected = st.selectbox("Opération", list(by_id), format_func=label)
    action = by_id[selected]
    show_outcome(action)
    if action["operation"] != "group" and action["state"] in ("running", "completed", "partial"):
        with st.form(f"restore_{selected}"):
            collection = action["operation"] == "collection"
            confirmed = st.checkbox(
                "Retirer ces collections de la bibliothèque, en conservant les fichiers."
                if collection
                else "Rétablir le nom et l’emplacement d’origine des fichiers."
            )
            submit = st.form_submit_button(
                "Retirer les collections" if collection else "Restaurer les fichiers",
                type="primary",
            )
        if submit and not confirmed:
            st.warning("Cochez la confirmation pour restaurer.")
        if (
            submit
            and confirmed
            and api(
                f"/actions/{selected}/restore",
                "POST",
                {"confirm": True},
                recoverable=True,
            )
        ):
            refresh(action, api)
            st.rerun()
