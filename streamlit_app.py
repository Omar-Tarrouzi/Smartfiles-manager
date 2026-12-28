"""Client Streamlit de SmartFiles Studio."""

from pathlib import Path

import streamlit as st

from frontend.actions import action_history
from frontend.annotation_studio import available, studio
from frontend.annotations import review
from frontend.client import ApiError, call
from frontend.file_preview import file_browser, open_file
from frontend.selection import DEMO, render_selection

STYLE = Path(__file__).with_name("frontend") / "studio.css"

st.set_page_config(
    page_title="SmartFiles Studio", page_icon=":material/folder_open:", layout="wide"
)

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


def api(path, method="GET", body=None, *, recoverable=False, read_timeout=10, binary=False):
    try:
        return call(
            path,
            token=st.session_state.get("token"),
            method=method,
            body=body,
            read_timeout=read_timeout,
            binary=binary,
        )
    except ApiError as error:
        if error.status == 401 and st.session_state.get("token"):
            clear_session("Session expirée. Reconnectez-vous pour retrouver vos analyses.")
            st.rerun()
        st.error(str(error))
        if not recoverable:
            st.stop()
        return None


def human_size(value):
    value = float(value)
    for unit in ("o", "Ko", "Mo", "Go"):
        if value < 1024:
            return f"{value:,.1f} {unit}"
        value /= 1024
    return f"{value:,.1f} To"


def brand():
    st.html(
        '<div class="sf-brand"><span class="sf-mark" aria-hidden="true">✦</span>'
        '<span class="sf-wordmark">SmartFiles <span>Studio</span></span></div>'
    )


def hero(title, description):
    st.html(f'<div class="sf-title"><h1>{title}</h1><p>{description}</p></div>')


def sign_in():
    with st.container(key="sf_login"):
        form, illustration = st.columns([1, 1.1], gap="large", vertical_alignment="center")
        with illustration:
            st.image(str(STYLE.with_name("studio-folder.png")), width="stretch")
        with form:
            brand()
            hero("Votre espace de travail", "Connectez-vous pour retrouver vos dossiers.")
            if DEMO:
                st.caption("Démo Docker · utilisez les accès générés au premier démarrage.")
            with st.form("login", clear_on_submit=True):
                username = st.text_input(
                    "Identifiant", max_chars=40, placeholder="Votre identifiant"
                )
                password = st.text_input(
                    "Mot de passe", type="password", max_chars=128, placeholder="Votre mot de passe"
                )
                submitted = st.form_submit_button("Se connecter", type="primary", width="stretch")
            if submitted:
                data = api("/auth/login", "POST", {"username": username, "password": password})
                st.session_state["token"] = data["access_token"]
                st.session_state["username"] = data["user"]["username"]
                st.rerun()


def header(libraries):
    if st.session_state.pop("open_annotation", False) and available(libraries):
        st.session_state["studio_view"] = "Annoter"
    with st.container(key="sf_header"):
        left, nav, right = st.columns([1.5, 3.3, 0.95], vertical_alignment="center")
        with left:
            brand()
        with right, st.popover("Compte", icon=":material/person:", width="stretch"):
            st.text(st.session_state["username"])
            if st.button("Se déconnecter", width="stretch"):
                message = "Vous êtes déconnecté."
                try:
                    call("/auth/logout", token=st.session_state["token"], method="POST", body={})
                except ApiError as error:
                    message = f"Session locale fermée. Révocation non confirmée. {error}"
                clear_session(message)
                st.rerun()
        with nav, st.container(key="sf_nav"):
            section = st.radio(
                "Navigation",
                ("Rechercher", "Fichiers", "Analyser", "Historique")
                + (("Annoter",) if available(libraries) else ()),
                horizontal=True,
                label_visibility="collapsed",
                key="studio_view",
            )
    titles = {
        "Annoter": (
            "Annotation Studio",
            "Corpus figé · Évaluez chaque média indépendamment des suggestions de l’IA.",
        ),
        "Rechercher": (
            "Que voulez-vous organiser ?",
            "Recherchez, triez ou renommez vos fichiers. Vous gardez le dernier mot.",
        ),
        "Fichiers": ("Mes fichiers", "Parcourez les fichiers du dernier inventaire."),
        "Analyser": (
            "Analyser un dossier",
            "Actualisez la liste des fichiers de démonstration."
            if DEMO
            else "Actualisez votre inventaire et les descriptions visuelles.",
        ),
        "Historique": (
            "Historique et corbeille",
            "Consultez vos analyses et restaurez des fichiers.",
        ),
    }
    library_id = None
    with st.container(key="sf_heading"):
        if libraries and section not in ("Historique", "Annoter"):
            heading, field = st.columns([2, 1], vertical_alignment="center")
            with heading:
                hero(*titles[section])
            with field:
                names = {item["id"]: item["name"] for item in libraries}
                library_id = st.selectbox(
                    "Dossier actif", list(names), format_func=names.get, key="active_library"
                )
        else:
            hero(*titles[section])
    return section, library_id


def library_help():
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


def find_files(library_id):
    if library_id is None:
        st.info("Aucun dossier attribué à ce compte.")
        library_help()
        return
    render_selection(library_id, api)


def display_date(value):
    return value[8:10] + "/" + value[5:7] + "/" + value[:4] + " à " + value[11:16] + " UTC"


def analyze_library(library_id):
    if library_id is None:
        st.info("Aucun dossier attribué à ce compte.")
    else:
        with st.container(border=True, key="sf_analysis_card"):
            st.subheader("Nouvelle analyse")
            if DEMO:
                st.caption(
                    "Cette démo lit les noms et métadonnées. L’analyse visuelle nécessite le profil local avec Ollama."
                )
            visual = not DEMO and st.checkbox(
                "Décrire aussi les images et vidéos",
                help="L’analyse avance par lots et réutilise les descriptions des fichiers inchangés. Jusqu’à 3 images par vidéo.",
            )
            if st.button("Analyser ce dossier", type="primary", icon=":material/folder_open:"):
                endpoint = "vision-jobs" if visual else "jobs"
                job = api(f"/libraries/{library_id}/{endpoint}", "POST", {}, recoverable=True)
                if job:
                    st.session_state["job_id"] = job["id"]
                    st.session_state["pending_job"] = job["id"]
                    st.session_state.pop("result_id", None)
                    st.rerun()
    library_help()
    analyze_jobs()
    if result_id := st.session_state.get("result_id"):
        show_report(result_id)


def analyze_jobs():
    st.subheader("Suivi des analyses")
    jobs = api("/jobs")["items"]
    if not jobs:
        st.caption("Le suivi s’affichera après votre première analyse.")
        return
    by_id = {job["id"]: job for job in jobs}
    if next_id := st.session_state.pop("next_job_id", None):
        st.session_state["job_id"] = next_id
    if st.session_state.get("job_id") not in by_id:
        st.session_state["job_id"] = jobs[0]["id"]
    selected = st.selectbox(
        "Analyse à suivre",
        list(by_id),
        key="job_id",
        format_func=lambda i: (
            f"#{i} · {by_id[i]['library']['name']} · {display_date(by_id[i]['created_at'])}"
        ),
    )
    if by_id[selected]["state"] in ("queued", "running"):
        watch_job(selected)
    else:
        show_job(by_id[selected])


@st.fragment(run_every=2)
def watch_job(job_id):
    show_job(api(f"/jobs/{job_id}"))


def show_job(job):
    job_id, state = job["id"], job["state"]
    with st.container(border=True, key="sf_job_card"):
        st.write(f"**{STATES[state]}** · {job['processed_files']} fichier(s) inventorié(s)")
        if job["mode"] == "vision" and job["total_media"]:
            st.progress(
                job["processed_media"] / job["total_media"],
                text=f"Médias traités : {job['processed_media']} / {job['total_media']}",
            )
        if state in ("queued", "running"):
            if job["cancel_requested"]:
                st.warning("Annulation demandée.")
            elif st.button("Annuler cette analyse", key=f"cancel_{job_id}"):
                api(f"/jobs/{job_id}/cancel", "POST", {})
                st.rerun()
        elif state == "completed":
            st.success("Inventaire prêt.")
            if st.session_state.get("pending_job") == job_id:
                st.session_state["result_id"] = job["scan_id"]
                st.session_state.pop("pending_job", None)
                st.rerun()
            if st.button("Afficher ce résultat", key=f"result_{job_id}"):
                st.session_state["result_id"] = job["scan_id"]
                st.rerun()
        else:
            if job["error"]:
                st.warning(job["error"])
            if st.button("Relancer cette analyse", key=f"retry_{job_id}"):
                fresh = api(f"/jobs/{job_id}/retry", "POST", {}, recoverable=True)
                if fresh:
                    st.session_state["next_job_id"] = fresh["id"]
                    st.session_state["pending_job"] = fresh["id"]
                    st.rerun()


def history_view():
    reports, actions = st.tabs(["Rapports d’analyse", "Opérations et corbeille"])
    with reports:
        report_history()
    with actions:
        action_history(api)


def report_history():
    page = st.session_state.get("history_page", 1)
    history = api(f"/history?page={page}")
    if history["items"]:
        by_id = {scan["id"]: scan for scan in history["items"]}
        selected = st.selectbox(
            "Rapport",
            list(by_id),
            format_func=lambda i: (
                f"{by_id[i]['library']['name']} · {display_date(by_id[i]['created_at'])} · {by_id[i]['total_files']} fichiers"
            ),
            key=f"sf_history_choice_{page}",
        )
        if st.button("Ouvrir le rapport", type="primary", icon=":material/open_in_new:"):
            st.session_state["result_id"] = selected
    else:
        st.info("Aucun rapport sur cette page.")
    prev, following = st.columns(2)
    if page > 1 and prev.button("Précédente"):
        st.session_state["history_page"] = page - 1
        st.rerun()
    if history["has_next"] and following.button("Suivante"):
        st.session_state["history_page"] = page + 1
        st.rerun()
    if page > 1 or history["has_next"]:
        st.caption(f"Page {page}")
    if result_id := st.session_state.get("result_id"):
        show_report(result_id)


def show_report(result_id):
    result = api(f"/scans/{result_id}")
    report = result["report"]
    st.divider()
    st.subheader(f"Inventaire · {result['library']['name']}")
    st.caption(f"{display_date(result['created_at'])} · Analyse #{result_id}")
    review(result_id, report, api)
    with st.container(key="sf_metrics"):
        a, b, c = st.columns(3)
        a.metric("Fichiers", report["total_files"], border=True)
        b.metric("Taille", human_size(report["total_size_bytes"]), border=True)
        c.metric("Durée", f"{result['duration_ms'] / 1000:.2f} s", border=True)
    if report["truncated"]:
        st.warning("Limite atteinte : inventaire partiel. Choisissez un sous-dossier plus petit.")
    if report["warnings"]:
        with st.expander(f"{len(report['warnings'])} avertissement(s)"):
            for warning in report["warnings"]:
                st.text(warning)
    if visual_report := report.get("vision"):
        st.subheader("Descriptions visuelles")
        digest = visual_report["model_digest"]
        provenance = f" · {digest[:12]}" if digest else ""
        st.caption(
            f"{visual_report['model']}{provenance} · Pipeline {visual_report['pipeline_version']}"
        )
        items = visual_report["items"]
        if not items:
            st.info("Ce dossier ne contient aucun média dans un format pris en charge.")
        elif len(items) < visual_report["eligible_media"]:
            pending = visual_report["eligible_media"] - len(items)
            st.info(f"{pending} média(s) en attente. Relancez l’analyse visuelle pour continuer.")
        errors = sum("error" in item for item in items)
        st.caption(
            f"{len(items) - errors} décrits sur {visual_report['eligible_media']} · "
            f"{errors} en erreur · {visual_report.get('reused_media', 0)} réutilisés"
        )
        for item in items:
            with st.expander(item["path"]):
                if "error" in item:
                    st.warning(item["error"])
                    continue
                if "frames" in item:
                    for frame in item["frames"]:
                        st.text(f"{frame['seconds']:.3f} s · {frame['description']}")
                    if "note" in item:
                        st.warning(item["note"])
                else:
                    st.text(item["description"])
                if item["tags"]:
                    st.text("Mots-clés · " + ", ".join(item["tags"]))
                st.caption(f"Traitement : {item['duration_ms'] / 1000:.2f} s")
    if report["categories"]:
        with st.expander("Répartition par type"):
            st.bar_chart(
                [
                    {"Type": name, "Fichiers": data["count"]}
                    for name, data in report["categories"].items()
                ],
                x="Type",
                y="Fichiers",
            )
    if report["files"]:
        with st.expander("Ouvrir un fichier de cet inventaire"):
            selected = st.selectbox(
                "Choisir un fichier",
                [item["path"] for item in report["files"]],
                key=f"sf_report_file_{result_id}",
            )
            open_file(result_id, selected, api, context="report")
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
            width="stretch",
        )
    else:
        st.info("Ce dossier ne contient aucun fichier admissible.")


@st.fragment(run_every=2)
def track_refresh(job_id):
    job = api(f"/jobs/{job_id}", recoverable=True)
    if job and job["state"] in ("queued", "running"):
        st.caption("Mise à jour de l’inventaire en cours…")
    else:
        st.session_state.pop("refresh_job", None)
        st.session_state["notice"] = (
            "Inventaire actualisé après l’opération."
            if job and job["state"] == "completed"
            else "Relancez l’inventaire depuis Analyser."
        )
        st.rerun()


st.html(STYLE)
if notice := st.session_state.pop("notice", None):
    st.info(notice)
if not st.session_state.get("token"):
    sign_in()
    st.stop()

section, library_id = header(api("/libraries")["items"])
if refresh_job := st.session_state.get("refresh_job"):
    track_refresh(refresh_job)
with st.container(key="sf_workspace"):
    if section == "Annoter":
        studio(api)
    elif section == "Rechercher":
        find_files(library_id)
    elif section == "Fichiers":
        if library_id is None:
            st.info("Aucun dossier attribué à ce compte.")
            library_help()
        else:
            file_browser(library_id, api)
    elif section == "Analyser":
        analyze_library(library_id)
    else:
        history_view()
