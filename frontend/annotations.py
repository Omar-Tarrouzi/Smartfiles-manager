"""Link the frozen scan to the only annotation editor."""

import json

import streamlit as st

from .annotation_studio import ROOT


def review(scan_id, report, api):
    plan_file = ROOT / "protocol.json"
    if not plan_file.exists():
        return
    plan = json.loads(plan_file.read_bytes())
    if (
        plan["scan"] == scan_id
        and plan["owner"] == st.session_state.get("username")
        and st.button("Ouvrir Annotation Studio")
    ):
        st.session_state["open_annotation"] = True
        st.rerun()
