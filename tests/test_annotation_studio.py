import hashlib
import json

from streamlit.testing.v1 import AppTest

from frontend import annotation_studio as studio
from scripts.prepare_studio import groups_for


def test_blind_review_and_resume(monkeypatch, tmp_path):
    monkeypatch.setattr(studio, "ROOT", tmp_path)
    files = [{"path": "x.jpg", "category": "image"}]
    data = {
        "evaluation": {"scan_id": 7, "files": files},
        "prompts": {"image": ["chaussures", "guitare"]},
    }
    raw = json.dumps(data).encode()
    (tmp_path / "dataset.json").write_bytes(raw)
    version = hashlib.sha256(raw).hexdigest()
    plan = {"sha256": version, "library": 3, "owner": "alice", "identities": {"x.jpg": "key"}}
    (tmp_path / "protocol.json").write_text(json.dumps(plan))
    from PIL import Image

    folder = tmp_path / "previews" / version / "key"
    folder.mkdir(parents=True)
    Image.new("RGB", (25, 25)).save(folder / "review.jpg")
    at = AppTest.from_string(
        """
from frontend.annotation_studio import studio
import streamlit as st
st.session_state["username"]="alice"
studio(lambda path: {"library":{"id":3},"report":{"files":[{"path":"x.jpg","category":"image"}]}})
""",
        default_timeout=80,
    ).run()
    assert not at.exception
    at.radio(key="judge_0_0").set_value("yes").run()
    at.radio(key="judge_0_1").set_value("unsure").run()
    assert not at.exception
    assert json.loads((tmp_path / "labels.json").read_bytes()) == {"chaussures": ["x.jpg"]}
    at.radio(key="judge_0_1").set_value("no").run()
    assert studio.load_answers(tmp_path, data, plan)["x.jpg"] == {
        "chaussures": "yes",
        "guitare": "no",
    }
    at.radio(key="judge_0_0").set_value("blank").run()
    assert json.loads((tmp_path / "labels.json").read_bytes()) == {"guitare": []}


def test_duplicates_never_cross_partitions():
    files = [
        {"path": f"{kind}{i}", "category": kind} for kind in ("image", "video") for i in range(5)
    ]
    ids = {f["path"]: f["path"] for f in files}
    ids["image4"] = "image1"
    mapping = groups_for(files, ids)
    assert mapping["image4"] == mapping["image1"]
    for kind in ("image", "video"):
        assert {mapping[f["path"]] for f in files if f["category"] == kind} == {
            "train",
            "validation",
            "test",
        }
