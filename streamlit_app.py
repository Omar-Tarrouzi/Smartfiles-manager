"""Phase 2 : interface Streamlit, exclusivement cliente de l'API Flask."""

import streamlit as st

from frontend.client import ApiError, call

st.set_page_config(page_title="SmartFiles Studio", page_icon="📂", layout="wide")

STATES = {
    "queued": "En attente",
    "running": "Analyse en cours",
    "completed": "Terminée",
    "failed": "Échec",
    "cancelled": "Annulée",
    "interrupted": "Interrompue",
}


def clear_session(message=None):
    for key in list(st.session_state):
        del st.session_state[key]
    if message:
        st.session_state["notice"] = message


def api(path, method="GET", body=None):
    try:
        return call(path, token=st.session_state.get("token"), method=method, body=body)
    except ApiError as error:
        if error.status == 401 and st.session_state.get("token"):
            clear_session("Session expirée. Reconnectez-vous pour retrouver vos analyses.")
            st.rerun()
        st.error(str(error))
        st.stop()


def human_size(value):
    value = float(value)
    for unit in ("o", "Ko", "Mo", "Go"):
        if value < 1024:
            return f"{value:,.1f} {unit}"
        value /= 1024
    return f"{value:,.1f} To"


st.title("SmartFiles Studio")
st.caption("Comprendre vos fichiers, étape par étape.")
st.info(
    "Phase 2 · Inventaire réel des noms, types, tailles et dates. "
    "La description du contenu des images et vidéos arrive en phase 3."
)
if notice := st.session_state.pop("notice", None):
    st.info(notice)

if not st.session_state.get("token"):
    st.subheader("Votre espace")
    st.write("Connectez-vous avec le compte créé dans le terminal à la phase 1.")
    with st.form("login", clear_on_submit=True):
        username = st.text_input("Identifiant", max_chars=40)
        password = st.text_input("Mot de passe", type="password", max_chars=128)
        submitted = st.form_submit_button("Se connecter", type="primary")
    if submitted:
        data = api("/auth/login", "POST", {"username": username, "password": password})
        st.session_state["token"] = data["access_token"]
        st.session_state["username"] = data["user"]["username"]
        st.rerun()
    st.caption("Aucun compte ni résultat de démonstration n’est chargé automatiquement.")
    st.stop()

with st.sidebar:
    st.header("Votre session")
    st.write(st.session_state["username"])
    if st.button("Se déconnecter", use_container_width=True):
        message = "Vous êtes déconnecté."
        try:
            call("/auth/logout", token=st.session_state["token"], method="POST", body={})
        except ApiError as error:
            message = f"Session locale fermée. Révocation non confirmée : {error}"
        clear_session(message)
        st.rerun()
    st.caption("Le jeton est propre à cette session. Recharger la page demande une connexion.")
    st.divider()
    st.write("**Ce que cette étape réalise**")
    st.write("1. Lire un dossier autorisé.\n2. Suivre une tâche.\n3. Conserver son inventaire.")
    st.caption("Les fichiers d’origine restent inchangés.")

libraries = api("/libraries")["items"]
st.subheader("1 · Choisir votre dossier")
if libraries:
    library_by_id = {item["id"]: item for item in libraries}
    library_id = st.selectbox(
        "Bibliothèque",
        list(library_by_id),
        format_func=lambda i: library_by_id[i]["name"],
    )
    st.caption("La bibliothèque correspond à un vrai dossier sur la machine de l’API.")
    if st.button("Analyser ce dossier", type="primary"):
        job = api(f"/libraries/{library_id}/jobs", "POST", {})
        st.session_state["job_id"] = job["id"]
        st.session_state["pending_job"] = job["id"]
        st.rerun()
else:
    st.warning("Aucun dossier attribué à ce compte.")

with st.expander("Comment ajouter mes propres fichiers ?"):
    st.write(
        "Sur le PC qui exécute Flask, ouvrez un terminal dans le projet. "
        "Remplacez le dossier et l’identifiant dans ces commandes, puis redémarrez l’API."
    )
    st.code(
        'uv run flask --app app root-add --path "C:/Users/VotreNom/Pictures/MonDossier"\n'
        'uv run flask --app app library-add --username votre_compte --name "Mes médias" '
        '--path "C:/Users/VotreNom/Pictures/MonDossier"',
        language="powershell",
    )
    st.caption(
        "La commande locale accorde l’accès. Le navigateur ne peut pas parcourir le PC librement."
    )

st.subheader("2 · Suivre le traitement")
jobs = api("/jobs")["items"]


@st.fragment(run_every=2)
def watch_job(job_id):
    job = api(f"/jobs/{job_id}")
    state = job["state"]
    left, right = st.columns(2)
    left.metric("État", STATES[state])
    right.metric("Fichiers inventoriés", job["processed_files"])
    st.caption(f"{job['library']['name']} · Tâche #{job_id} · {job['created_at']}")
    if state in ("queued", "running"):
        st.caption(
            "Actualisation toutes les 2 secondes. Le total est découvert pendant le parcours."
        )
        if job["cancel_requested"]:
            st.warning("Annulation demandée ; attente du prochain point de contrôle.")
        elif st.button("Annuler cette analyse", key=f"cancel_{job_id}"):
            api(f"/jobs/{job_id}/cancel", "POST", {})
            st.rerun(scope="fragment")
    elif state == "completed":
        st.success("Inventaire enregistré. Aucun fichier source modifié.")
        if st.session_state.get("pending_job") == job_id:
            st.session_state["result_id"] = job["scan_id"]
            st.session_state.pop("pending_job", None)
            st.rerun()
        if st.button("Afficher ce résultat", key=f"result_{job_id}"):
            st.session_state["result_id"] = job["scan_id"]
            st.rerun()
    else:
        st.warning(job["error"] or STATES[state])
        if st.button("Relancer cette analyse", key=f"retry_{job_id}"):
            fresh = api(f"/jobs/{job_id}/retry", "POST", {})
            st.session_state["next_job_id"] = fresh["id"]
            st.session_state["pending_job"] = fresh["id"]
            st.rerun()


if jobs:
    by_id = {job["id"]: job for job in jobs}
    if next_id := st.session_state.pop("next_job_id", None):
        st.session_state["job_id"] = next_id
    if st.session_state.get("job_id") not in by_id:
        st.session_state["job_id"] = jobs[0]["id"]
    selected = st.selectbox(
        "Tâche à suivre (20 dernières)",
        list(by_id),
        key="job_id",
        format_func=lambda i: f"#{i} · {by_id[i]['library']['name']}",
    )
    watch_job(selected)
else:
    st.write("Lancez votre première analyse pour voir sa progression.")

st.subheader("3 · Retrouver les résultats")
page = st.session_state.get("history_page", 1)
history = api(f"/history?page={page}")
for scan in history["items"]:
    if st.button(
        f"{scan['library']['name']} · {scan['total_files']} fichiers · {scan['created_at']}",
        key=f"history_{scan['id']}",
    ):
        st.session_state["result_id"] = scan["id"]
        st.rerun()
prev, following, label = st.columns([1, 1, 3])
if prev.button("Précédente", disabled=page <= 1):
    st.session_state["history_page"] = page - 1
    st.rerun()
if following.button("Suivante", disabled=not history["has_next"]):
    st.session_state["history_page"] = page + 1
    st.rerun()
label.caption(f"Historique · page {page}")
if not history["items"]:
    st.caption("Aucun inventaire enregistré sur cette page.")

if result_id := st.session_state.get("result_id"):
    result = api(f"/scans/{result_id}")
    report = result["report"]
    st.divider()
    st.subheader(f"Inventaire · {result['library']['name']}")
    st.caption(f"Photographie du dossier au {result['created_at']} · Analyse #{result_id}")
    a, b, c = st.columns(3)
    a.metric("Fichiers", report["total_files"])
    b.metric("Taille totale", human_size(report["total_size_bytes"]))
    c.metric("Durée", f"{result['duration_ms'] / 1000:.2f} s")
    if report["truncated"]:
        st.warning("Limite atteinte : inventaire partiel. Choisissez un sous-dossier plus petit.")
    if report["warnings"]:
        with st.expander(f"{len(report['warnings'])} avertissement(s)"):
            for warning in report["warnings"]:
                st.text(warning)
    if report["categories"]:
        st.bar_chart(
            [
                {"Type": name, "Fichiers": data["count"]}
                for name, data in report["categories"].items()
            ],
            x="Type",
            y="Fichiers",
        )
    if report["files"]:
        st.dataframe(
            [
                {
                    "Fichier": item["path"],
                    "Type": item["category"],
                    "Taille (octets)": item["size_bytes"],
                    "Modifié le": item["modified_at"],
                }
                for item in report["files"]
            ],
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.info("Ce dossier ne contient aucun fichier admissible.")
