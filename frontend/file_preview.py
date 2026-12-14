"""Show file contents only after an explicit open action."""

import io
import re
import zipfile
from pathlib import PurePosixPath
from urllib.parse import urlencode
from xml.etree import ElementTree

import streamlit as st
from PIL import Image
from smartfiles_ai.media import IMAGE_FORMATS, MAX_IMAGE_PIXELS

PLAYABLE = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}
AUDIO = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".flac": "audio/flac"}
TEXT = {".txt", ".md", ".csv", ".tsv", ".log", ".tmp", ".bak", ".json", ".py"}
SLIDE = re.compile(r"ppt/slides/slide([1-9][0-9]*)\.xml")
DRAWING_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def slide_text(data):
    slides = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = []
        for member in archive.infolist():
            matched = SLIDE.fullmatch(member.filename)
            if matched:
                entries.append((int(matched[1]), member))
        for number, member in sorted(entries, key=lambda entry: entry[0])[:15]:
            with archive.open(member) as slide:
                xml = slide.read(128 * 1024 + 1).decode("utf-8-sig")
            if len(xml) > 128 * 1024 or "<!DOCTYPE" in xml or "<!ENTITY" in xml:
                continue
            document = ElementTree.fromstring(xml)
            text = "\n".join(node.text for node in document.iter(DRAWING_NS + "t") if node.text)
            slides.append((number, text[:3000]))
    return slides


def render_content(filename, data):
    extension = PurePosixPath(filename).suffix.lower()
    if extension in IMAGE_FORMATS:
        try:
            with Image.open(io.BytesIO(data), formats=[IMAGE_FORMATS[extension]]) as image:
                if image.width * image.height > MAX_IMAGE_PIXELS:
                    st.info("Image trop grande pour l’aperçu. Téléchargez-la pour l’ouvrir.")
                else:
                    image.thumbnail((1280, 1280))
                    st.image(image.copy(), width="stretch")
        except (OSError, ValueError, Image.DecompressionBombError):
            st.info("L’image ne peut pas être affichée ici.")
    elif extension in PLAYABLE:
        st.video(data, format=PLAYABLE[extension])
        st.caption("Si le lecteur ne reconnaît pas le codec, téléchargez la vidéo.")
    elif extension in AUDIO:
        st.audio(data, format=AUDIO[extension])
    elif extension == ".pptx":
        try:
            slides = slide_text(data)
        except (
            ValueError,
            OSError,
            NotImplementedError,
            RuntimeError,
            zipfile.BadZipFile,
            ElementTree.ParseError,
        ):
            st.info("L’aperçu de cette présentation est indisponible.")
        else:
            if slides:
                st.caption("Texte des diapositives · jusqu’à 15 diapositives")
                for number, text in slides:
                    with st.expander(f"Diapositive {number}", expanded=number == slides[0][0]):
                        st.text(text or "Aucun texte dans cette diapositive.")
            else:
                st.info("Cette présentation ne contient pas de texte prévisualisable.")
    elif extension in TEXT:
        st.code(data[:16000].decode("utf-8-sig", errors="replace"), language=None)
        if len(data) > 16000:
            st.caption("Début du fichier. Téléchargez-le pour consulter le reste.")
    else:
        st.info("Ce format s’ouvre après téléchargement.")


def open_file(scan_id, path, api, *, context, requested=False):
    key = (context, scan_id, path)
    state_key = "opened_file"
    if (
        st.button(
            "Ouvrir le fichier", icon=":material/visibility:", key=f"open_{context}_{scan_id}"
        )
        or requested
    ):
        st.session_state.pop(state_key, None)
        query = urlencode({"path": path})
        with st.spinner("Ouverture du fichier…"):
            data = api(f"/scans/{scan_id}/file?{query}", binary=True, recoverable=True)
        if data is not None:
            st.session_state[state_key] = (key, data)
    saved = st.session_state.get(state_key)
    if not saved or saved[0] != key:
        return
    data = saved[1]
    filename = PurePosixPath(path).name
    st.subheader(filename)
    render_content(filename, data)
    st.download_button(
        "Télécharger l’original",
        data=data,
        file_name=filename,
        mime="application/octet-stream",
        on_click="ignore",
        key=f"download_{context}_{scan_id}",
    )


def pdf_browser(scan_id, api):
    with st.form(f"pdf_query_{scan_id}"):
        query = st.text_input(
            "Expression dans le texte des PDF", max_chars=120, placeholder="Ex. réseaux de neurones"
        ).strip()
        submitted = st.form_submit_button("Chercher dans les PDF", type="primary")
    st.caption(
        "Expression exacte, sans distinction de casse ou d’accents · 100 premières pages · 16 Mio par PDF"
    )
    key = f"pdf_results_{scan_id}"
    if submitted:
        st.session_state.pop(key, None)
        if not query:
            st.info("Saisissez une expression.")
            return
    result = st.session_state.get(key)
    more = result and result["checked"] < result["total"] and st.button("Continuer la recherche")
    if submitted or more:
        phrase = result["query"] if more else query
        offset = result["checked"] if more else 0
        with st.spinner("Lecture des PDF…"):
            batch = api(
                f"/scans/{scan_id}/pdf-search",
                "POST",
                {"query": phrase, "offset": offset},
                recoverable=True,
                read_timeout=60,
            )
        if batch is not None:
            if more:
                batch["items"] = result["items"] + batch["items"]
                batch["skipped"] += result["skipped"]
                batch["partial"] += result["partial"]
            st.session_state[key] = dict(batch, query=phrase)
            st.rerun()
    if not result:
        return
    st.text(
        f"« {result['query']} » · {len(result['items'])} résultat(s) · {result['checked']}/{result['total']} PDF parcourus"
    )
    if result["skipped"] or result["partial"]:
        st.warning(
            f"{result['skipped']} PDF inaccessibles ou sans texte exploitable · {result['partial']} limités à 100 pages."
        )
    for item in result["items"]:
        with st.container(border=True):
            st.text(item["path"])
            st.caption(f"Page {item['page']}")
            st.text(item["excerpt"])
    if result["items"]:
        path = st.selectbox("PDF à télécharger", [item["path"] for item in result["items"]])
        open_file(scan_id, path, api, context="pdf")


def gallery(scan_id, matches, api):
    pages = (len(matches) + 8) // 9
    page = (
        st.number_input(
            "Page", min_value=1, max_value=pages, value=1, key=f"grid_{scan_id}_{len(matches)}"
        )
        if pages > 1
        else 1
    )
    start = (page - 1) * 9
    for index, item in enumerate(matches[start : start + 9]):
        if index % 3 == 0:
            columns = st.columns(3)
        with columns[index % 3].container(border=True):
            path = item["path"]
            picture = None
            if item["extension"] in IMAGE_FORMATS and item["size_bytes"] <= 16 * 1024**2:
                query = urlencode({"path": path, "thumbnail": 1})
                picture = api(f"/scans/{scan_id}/file?{query}", binary=True, recoverable=True)
            if picture:
                st.image(picture, width="stretch")
            else:
                st.subheader(item["extension"].lstrip(".").upper() or "Fichier")
            st.text(path)
            st.caption(f"{item['modified_at'][:10]} · {item['size_bytes'] / 1024:,.1f} Kio")
            if st.button("Consulter", key=f"grid_open_{scan_id}_{start + index}"):
                st.session_state[f"sf_browse_{scan_id}"] = path
                st.session_state["grid_requested"] = True


def file_browser(library_id, api):
    payload = api(f"/libraries/{library_id}/inventory")
    inventory = payload["inventory"]
    if inventory is None:
        st.info("Lancez une analyse dans l’onglet Analyser pour afficher les fichiers du dossier.")
        return
    report = inventory["report"]
    files = report["files"]
    total = len(files)
    st.caption(f"{total} fichier(s) dans le dernier inventaire")
    coverage = payload.get("coverage", {})
    if coverage.get("eligible"):
        st.caption(
            f"{coverage['described']}/{coverage['eligible']} médias décrits · "
            f"{coverage['pending']} en attente · {coverage['failed']} en erreur"
        )
    if report["truncated"]:
        st.warning("Cet inventaire est partiel.")
    if not files:
        st.info("Ce dossier ne contient aucun fichier dans l’inventaire.")
        return
    view = st.radio("Affichage", ["Liste", "Grille", "Texte des PDF"], horizontal=True)
    if view == "Texte des PDF":
        pdf_browser(inventory["id"], api)
        return
    filter_text = st.text_input("Filtrer par nom ou dossier", placeholder="Par ex. CLIP ou 00-test")
    kinds = sorted({item["category"] for item in files})
    chosen = st.multiselect("Types de fichiers", kinds, placeholder="Tous les types")
    order = st.radio("Trier par", ["Nom", "Plus récents", "Plus volumineux"], horizontal=True)
    term = filter_text.strip().casefold()
    matches = [
        item
        for item in files
        if term in item["path"].casefold() and (not chosen or item["category"] in chosen)
    ]
    if order == "Nom":
        matches.sort(key=lambda item: item["path"].casefold())
    else:
        field = "modified_at" if order == "Plus récents" else "size_bytes"
        matches.sort(key=lambda item: item[field], reverse=True)
    if not matches:
        st.info("Aucun fichier ne correspond à ce nom.")
        return
    st.caption(
        f"{len(matches)} fichier(s) · {sum(item['size_bytes'] for item in matches) / 1024**2:,.2f} Mio"
    )
    if view == "Grille":
        gallery(inventory["id"], matches, api)
    else:
        st.dataframe(
            [
                {
                    "Fichier": item["path"],
                    "Modifié le": item["modified_at"][:10],
                    "Taille (octets)": item["size_bytes"],
                }
                for item in matches
            ],
            hide_index=True,
            width="stretch",
            height=min(350, 38 + 35 * len(matches)),
        )
    path = st.selectbox(
        "Choisir un fichier",
        [item["path"] for item in matches],
        key=f"sf_browse_{inventory['id']}",
    )
    open_file(
        inventory["id"],
        path,
        api,
        context="browse",
        requested=st.session_state.pop("grid_requested", False),
    )
