"""Local, blind annotation on the authenticated frozen inventory."""

import hashlib
import json
import os
from pathlib import Path

import streamlit as st
from filelock import FileLock

ROOT = Path(__file__).resolve().parents[1] / "instance" / "ranking"
OPTIONS = {"blank": "—", "yes": "Oui", "no": "Non", "unsure": "Incertain"}


def corpus(root):
    raw = (root / "dataset.json").read_bytes()
    data = json.loads(raw)
    plan = json.loads((root / "protocol.json").read_bytes())
    if plan["sha256"] != hashlib.sha256(raw).hexdigest():
        raise ValueError("Le corpus a changé.")
    return data, plan


def load_answers(root, data, plan):
    file = root / "annotations.json"
    if file.exists():
        payload = json.loads(file.read_bytes())
        if payload["sha256"] != plan["sha256"]:
            raise ValueError("Les réponses appartiennent à un autre corpus.")
        return payload["answers"]
    legacy = root / "labels.json"
    if not legacy.exists():
        return {}
    previous = json.loads(legacy.read_bytes())
    return {
        f["path"]: {
            q: ("yes" if f["path"] in previous[q] else "no")
            for q in data["prompts"][f["category"]]
            if q in previous
        }
        for f in data["evaluation"]["files"]
    }


def completed(data, answers):
    result = {}
    for kind, prompts in data["prompts"].items():
        paths = [f["path"] for f in data["evaluation"]["files"] if f["category"] == kind]
        for q in prompts:
            if paths and all(answers.get(p, {}).get(q) in ("yes", "no") for p in paths):
                result[q] = [p for p in paths if answers[p][q] == "yes"]
    return result


def atomic(path, payload):
    temp = path.with_suffix(".pending")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def update(root, data, plan, change):
    fingerprint, path, q, old, value = change
    kind = next((f["category"] for f in data["evaluation"]["files"] if f["path"] == path), None)
    if (
        fingerprint != plan["sha256"]
        or q not in data["prompts"].get(kind, [])
        or value not in OPTIONS
    ):
        raise ValueError("Choix incompatible avec le corpus.")
    with FileLock(str(root / "labels.lock"), timeout=5):
        answers = load_answers(root, data, plan)
        row = answers.setdefault(path, {})
        if row.get(q, "blank") not in (old, value):
            raise ValueError("Ce choix a changé dans une autre session. Vérifiez-le à nouveau.")
        if value == "blank":
            row.pop(q, None)
        else:
            row[q] = value
        atomic(root / "annotations.json", {"sha256": fingerprint, "answers": answers})
        atomic(root / "labels.json", completed(data, answers))
        return answers


def remember(key, version, path, q, old):
    st.session_state["annotation_change"] = (version, path, q, old, st.session_state[key])


def jump(idx):
    st.session_state["anno_index"] = idx


def available(libraries):
    file = ROOT / "protocol.json"
    try:
        plan = json.loads(file.read_bytes())
    except (OSError, ValueError):
        return False
    return (
        isinstance(plan, dict)
        and plan.get("owner") == st.session_state.get("username")
        and any(l["id"] == plan.get("library") for l in libraries)
    )


def studio(api):
    try:
        data, plan = corpus(ROOT)
    except (OSError, ValueError, KeyError):
        st.error(
            "La copie de travail ne correspond plus au corpus figé. Vérifiez le protocole avant de poursuivre."
        )
        return
    frozen = data["evaluation"]
    scan = api(f"/scans/{frozen['scan_id']}")
    media = [f for f in scan["report"]["files"] if f["category"] in ("image", "video")]
    if (
        scan["library"]["id"] != plan["library"]
        or media != frozen["files"]
        or st.session_state.get("username") != plan["owner"]
    ):
        st.error("Inventaire incompatible avec cette session.")
        return
    try:
        change = st.session_state.pop("annotation_change", None)
        answers = update(ROOT, data, plan, change) if change else load_answers(ROOT, data, plan)
    except (ValueError, OSError, TimeoutError) as error:
        st.error("Enregistrement non confirmé. " + str(error))
        st.button("Recharger les réponses")
        return
    prompts = data["prompts"]

    def counts(i):
        item = media[i]
        values = [answers.get(item["path"], {}).get(q) for q in prompts[item["category"]]]
        return sum(v in ("yes", "no") for v in values), values.count("unsure"), len(values)

    stats = [counts(i) for i in range(len(media))]
    done, unsure, total = [sum(column) for column in zip(*stats, strict=True)]
    complete = sum(a == c for a, _, c in stats)
    with st.container(border=True):
        st.progress(
            done / total,
            text=f"**{done} / {total} décisions**   ·   {complete} / {len(media)} médias terminés   ·   {unsure} à revoir",
        )
        st.caption(
            "Sauvegarde automatique sur ce PC. Oui si le sujet est visible, Non si vous avez vérifié son absence. Incertain reste à revoir. Le tiret efface une réponse."
        )
    kinds = {"image": "Images", "video": "Vidéos"}
    if "anno_kind" not in st.session_state:
        st.session_state["anno_kind"] = next(
            (
                kind
                for kind in kinds
                if any(
                    f["category"] == kind and a < c
                    for f, (a, _, c) in zip(media, stats, strict=True)
                )
            ),
            "image",
        )
    with st.container(horizontal=True, vertical_alignment="center"):
        kind = st.radio(
            "Médias",
            list(kinds),
            format_func=kinds.get,
            horizontal=True,
            label_visibility="collapsed",
            key="anno_kind",
        )
        mode = st.radio(
            "Afficher",
            ["Tous", "À compléter", "Incertains"],
            horizontal=True,
            label_visibility="collapsed",
            key="anno_mode",
        )
    subset = [i for i, f in enumerate(media) if f["category"] == kind]
    ids = [
        i
        for i in subset
        if mode == "Tous"
        or (mode == "Incertains" and stats[i][1])
        or (mode == "À compléter" and stats[i][0] < stats[i][2])
    ]
    conflicts = []
    seen = {}
    for n, f in enumerate(media):
        previous = seen.setdefault(plan["identities"][f["path"]], n)
        if previous == n:
            continue
        for q in prompts[f["category"]]:
            pair = {answers.get(media[j]["path"], {}).get(q) for j in (previous, n)}
            if pair == {"yes", "no"}:
                numbers = [
                    sum(row["category"] == f["category"] for row in media[: j + 1])
                    for j in (previous, n)
                ]
                conflicts.append(f"{f['category']} {numbers[0]} et {numbers[1]} · {q}")
    if conflicts:
        st.warning("Doublons à harmoniser · " + " / ".join(conflicts))
    elif done == total:
        unique = len(seen)
        st.success(
            f"Annotations complètes · {unique} médias distincts. Les doublons exacts sont comptés une seule fois."
        )
        if (ROOT / "test-final.json").exists():
            st.warning(
                "Un résultat final est déjà figé. Toute correction ultérieure reste distincte de ce résultat."
            )
        else:
            st.caption(
                "Étape suivante · comparer les méthodes sur le lot de validation. Le test final reste réservé."
            )
            st.code("python -m scripts.evaluate_studio", language="bash")
    if not ids:
        st.info("Aucun média dans ce filtre. Choisissez Tous ou changez de type.")
        return

    def asset(i):
        return ROOT / "previews" / plan["sha256"] / plan["identities"][media[i]["path"]]

    def name(i):
        return ("Photo" if kind == "image" else "Vidéo") + f" {subset.index(i) + 1:02}"

    idx = st.session_state.get("anno_index")
    if idx not in ids:
        idx = next((i for i in ids if stats[i][0] < stats[i][2]), ids[0])
    jump(idx)
    pos = ids.index(idx)
    item = media[idx]
    path = item["path"]
    folder = asset(idx)
    preview = folder / ("review.jpg" if kind == "image" else "review.mp4")
    left, right = st.columns([1.08, 1], gap="medium")
    with left, st.container(border=True):
        st.subheader(f"{name(idx)} · {stats[idx][0]}/{stats[idx][2]}")
        if preview.is_file():
            if kind == "image":
                st.image(str(preview), width="stretch")
            else:
                st.video(str(preview))
                st.caption(
                    "Aperçu visuel sans son, 12 images/s. Parcourez toute la vidéo avant de répondre."
                )
        else:
            st.warning("Aperçu en préparation. Passez au média suivant.")
        with st.container(horizontal=True):
            st.button(
                "Précédent",
                disabled=not pos,
                on_click=jump,
                args=(ids[pos - 1],),
                icon=":material/arrow_back:",
            )
            st.button(
                "Suivant",
                disabled=pos == len(ids) - 1,
                on_click=jump,
                args=(ids[(pos + 1) % len(ids)],),
                type="primary",
                icon=":material/arrow_forward:",
            )
        remaining = [i for i in ids[pos + 1 :] + ids[:pos] if stats[i][0] < stats[i][2]]
        if remaining:
            st.button(
                "Prochain média incomplet", on_click=jump, args=(remaining[0],), width="stretch"
            )
        with st.expander("Consignes de jugement"):
            st.write(
                "Jugez uniquement ce qui est visible. Une guitare électrique compte aussi comme guitare. Une chemise bleue compte comme vêtement. Les chaussures et casquettes ont leur propre catégorie. Pour une scène trop brève ou illisible, choisissez Incertain."
            )
            st.caption(
                "Chaque sujet se juge indépendamment. Les scores et descriptions automatiques sont masqués."
            )
    with right, st.container(border=True, key="anno_matrix"):
        st.subheader("Que voyez-vous ?")
        for k, q in enumerate(prompts[kind]):
            old = answers.get(path, {}).get(q, "blank")
            key = f"judge_{idx}_{k}"
            if st.session_state.get(key) != old:
                st.session_state[key] = old
            st.radio(
                q,
                list(OPTIONS),
                format_func=OPTIONS.get,
                horizontal=True,
                key=key,
                on_change=remember,
                args=(key, plan["sha256"], path, q, old),
                disabled=not preview.exists(),
            )
    st.subheader("Galerie")
    for start in range(0, len(ids), 5):
        cols = st.columns(5)
        for col, i in zip(cols, ids[start : start + 5], strict=False):
            with col, st.container(border=True):
                thumb = asset(i) / "thumb.jpg"
                if thumb.is_file():
                    st.image(str(thumb), width="stretch")
                a, b, c = stats[i]
                st.button(
                    name(i),
                    key=f"pick_{i}",
                    on_click=jump,
                    args=(i,),
                    width="stretch",
                    type="primary" if i == idx else "secondary",
                )
                st.caption(f"{a}/{c}" + (f" · {b} à revoir" if b else ""))
