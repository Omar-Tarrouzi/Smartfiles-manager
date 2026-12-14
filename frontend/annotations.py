"""Review the frozen local evaluation set from its authorized scan."""

import json
from pathlib import Path

import streamlit as st
from filelock import FileLock

from .file_preview import open_file

ROOT = Path(__file__).resolve().parents[1] / "instance" / "ranking"


def review(scan_id, report, api):
    dataset = ROOT / "dataset.json"
    if not dataset.exists():
        return
    data = json.loads(dataset.read_bytes())
    frozen = data["evaluation"]
    media = [f for f in report["files"] if f["category"] in ("image", "video")]
    if scan_id != frozen["scan_id"] or media != frozen["files"]:
        return
    target = ROOT / "labels.json"
    labels = json.loads(target.read_bytes()) if target.exists() else {}
    prompts = {q: kind for kind, queries in data["prompts"].items() for q in queries}
    with st.expander(f"Évaluer la recherche · {len(labels)}/{len(prompts)} requêtes vérifiées"):
        query = st.selectbox(
            "Requête à annoter",
            list(prompts),
            format_func=lambda q: ("✓ " if q in labels else "") + q,
        )
        paths = [f["path"] for f in media if f["category"] == prompts[query]]
        st.caption(
            "Vérifiez les originaux. Sélectionnez tous les fichiers pertinents, y compris ceux que la recherche a oubliés."
        )
        path = st.selectbox("Média à examiner", paths, key=f"inspect_{query}")
        open_file(scan_id, path, api, context="annotation")
        with st.form(f"annotation_{query}"):
            selected = st.multiselect("Fichiers pertinents", paths, default=labels.get(query, []))
            confirmed = st.checkbox(
                f"J’ai vérifié les {len(paths)} fichiers, y compris ceux que je laisse de côté."
            )
            if st.form_submit_button("Enregistrer les réponses"):
                if not confirmed:
                    st.warning("Vérifiez la liste complète avant de valider.")
                    return
                with FileLock(str(target) + ".lock"):
                    current = json.loads(target.read_bytes()) if target.exists() else {}
                    current[query] = selected
                    temp = target.with_suffix(".tmp")
                    temp.write_text(
                        json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    temp.replace(target)
                st.rerun()
