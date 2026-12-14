"""Review, execute and restore an explicit file selection."""

import hashlib
import json

import streamlit as st

STATES = {
    "running": "Interrompue ou en cours",
    "completed": "Terminée",
    "partial": "Résultat partiel",
    "failed": "Échec",
    "restored": "Restaurée",
}
ITEM_STATES = {
    "planned": "En attente",
    "copied": "Copié",
    "trashed": "En corbeille",
    "failed": "Échec",
    "restored": "Restauré",
    "restore_blocked": "Restauration bloquée",
}


def show_outcome(action):
    st.write(f"**{STATES[action['state']]}** · {action['library']['name']}")
    if action["destination"]:
        st.text("Dossier de destination · " + action["destination"])
    st.dataframe(
        [
            {
                "Fichier": item["path"],
                "Résultat": ITEM_STATES[item["status"]],
                "Détail": item.get("message", ""),
            }
            for item in action["items"]
        ],
        hide_index=True,
        width="stretch",
    )
    st.caption("Actualisez l’inventaire pour voir les changements dans Fichiers.")


def render_action(result, api):
    operation = result["criteria"]["operation"]
    if operation not in ("group", "delete", "clean") or not result["items"]:
        return
    paths = [item["path"] for item in result["items"]]
    key = hashlib.sha256(
        json.dumps(
            [result["scan_id"], operation, paths, result.get("destination"), result.get("planner")],
            ensure_ascii=False,
        ).encode(),
    ).hexdigest()[:16]
    heading = "Regrouper les fichiers" if operation == "group" else "Déplacer vers la corbeille"
    with st.expander(heading, expanded=True):
        st.caption(
            "Les fichiers seront copiés dans un nouveau dossier."
            if operation == "group"
            else "Les fichiers sélectionnés pourront être restaurés depuis l’historique."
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
        if operation == "group":
            body["destination"] = st.text_input(
                "Nom du nouveau dossier",
                value=result.get("destination", ""),
                placeholder="Par ex. Vidéos de chiens",
                max_chars=80,
                key=f"folder_action_{key}",
            ).strip()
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
        st.text(item["path"])
    with st.form(f"confirm_action_{plan['id']}"):
        confirmed = st.checkbox("J’ai vérifié la liste et je confirme cette opération.")
        submit = st.form_submit_button(
            "Confirmer la copie"
            if plan["operation"] == "group"
            else "Confirmer la mise en corbeille",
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
            st.rerun()


def action_history(api):
    st.subheader("Opérations et corbeille")
    actions = api("/actions")["items"]
    if not actions:
        st.caption("Vos regroupements et mises en corbeille apparaîtront ici.")
        return
    by_id = {action["id"]: action for action in actions}

    def label(action_id):
        action = by_id[action_id]
        name = action["destination"] or "Mise en corbeille"
        return (
            f"{name} · {action['library']['name']} · {action['created_at'][:16].replace('T', ' ')}"
        )

    selected = st.selectbox("Opération", list(by_id), format_func=label)
    action = by_id[selected]
    show_outcome(action)
    if action["operation"] != "group" and action["state"] in ("running", "completed", "partial"):
        with st.form(f"restore_{selected}"):
            confirmed = st.checkbox("Remettre les fichiers à leur emplacement d’origine.")
            submit = st.form_submit_button("Restaurer les fichiers", type="primary")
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
            st.rerun()
