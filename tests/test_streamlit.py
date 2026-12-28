import threading
from pathlib import Path

import pytest
from conftest import PASSWORD
from streamlit.testing.v1 import AppTest
from werkzeug.serving import make_server


@pytest.fixture
def live_api(app, monkeypatch):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("SMARTFILES_API_URL", f"http://127.0.0.1:{server.server_port}")
    yield
    server.shutdown()
    thread.join(timeout=5)
    server.server_close()


def button(at, label):
    return next(item for item in at.button if item.label == label)


def test_streamlit_real_api_login_scan_history_and_session_isolation(live_api, app):
    # Le premier rendu charge pandas/Altair : laisser finir ces imports sur Windows.
    path = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
    alice = AppTest.from_file(path, default_timeout=60).run()
    assert not alice.exception
    alice.text_input[0].set_value("alice")
    alice.text_input[1].set_value(PASSWORD)
    button(alice, "Se connecter").click().run()
    assert not alice.exception
    assert alice.session_state["username"] == "alice"
    alice.radio(key="studio_view").set_value("Analyser").run()
    button(alice, "Analyser ce dossier").click().run()
    app.extensions["job_runner"].future.result(timeout=5)
    alice.run()
    assert not alice.exception
    assert any(metric.label == "Fichiers" and metric.value == "2" for metric in alice.metric)
    assert len(alice.dataframe) == 1
    assert "notes.TXT" in str(alice.dataframe[0].value)
    alice.radio(key="studio_view").set_value("Fichiers").run()
    assert "notes.TXT" in alice.selectbox(key="sf_browse_1").options
    button(alice, "Ouvrir le fichier").click().run()
    assert not alice.exception and alice.code[0].value == "abc"
    alice.radio(key="studio_view").set_value("Historique").run()
    button(alice, "Ouvrir le rapport").click().run()
    assert "notes.TXT" in str(alice.dataframe[0].value)
    alice.radio(key="studio_view").set_value("Rechercher").run()
    # Vérifier les deux entrées autour du même inventaire et de la vraie API.
    alice.radio(key="search_mode").set_value("Guidé").run()
    alice.selectbox[1].set_value("document")
    button(alice, "Afficher les fichiers ciblés").click().run()
    guided = alice.session_state["file_selection"][1]
    assert [item["path"] for item in guided["items"]] == ["notes.TXT"]
    alice.radio(key="search_mode").set_value("Demande libre").run()
    alice.text_area[0].set_value("Trouve mes documents")
    button(alice, "Afficher les fichiers ciblés").click().run()
    natural = alice.session_state["file_selection"][1]
    assert natural["criteria"]["operation"] == "search"
    assert natural["items"] == guided["items"]
    button(alice, "Doublons").click().run()
    assert "file_selection" not in alice.session_state
    assert alice.text_area[0].value == "Trouve les doublons"
    alice.text_area[0].set_value("Renomme mes documents")
    button(alice, "Afficher les fichiers ciblés").click().run()
    next(m for m in alice.multiselect if m.label == "Fichiers à inclure").select("notes.TXT").run()
    next(t for t in alice.text_input if t.label.startswith("Nouveau nom")).set_value("Cours").run()
    button(alice, "Vérifier l’opération").click().run()
    original = Path(app.config["ALLOWED_ROOTS"][0]) / "alice/notes.TXT"
    assert original.exists()
    next(c for c in alice.checkbox if c.label.startswith("J’ai vérifié")).check()
    button(alice, "Confirmer le renommage").click().run()
    assert not alice.exception and original.with_name("Cours.TXT").read_bytes() == b"abc"
    alice.radio(key="studio_view").set_value("Historique").run()
    next(c for c in alice.checkbox if c.label.startswith("Rétablir")).check()
    button(alice, "Restaurer les fichiers").click().run()
    assert not alice.exception and original.read_bytes() == b"abc"
    # Une autre session n'hérite ni du jeton, ni du rapport d'Alice.
    bob = AppTest.from_file(path, default_timeout=60).run()
    assert "token" not in bob.session_state
    bob.text_input[0].set_value("bob")
    bob.text_input[1].set_value(PASSWORD)
    button(bob, "Se connecter").click().run()
    assert not bob.exception and len(bob.dataframe) == 0
    assert bob.selectbox[0].options == ["bob"]
    # Une révocation externe doit également effacer les données de l'interface.
    app.test_client().post(
        "/api/v1/auth/logout",
        json={},
        headers={"Authorization": "Bearer " + bob.session_state["token"]},
    )
    bob.run()
    assert "token" not in bob.session_state and len(bob.dataframe) == 0
    button(alice, "Se déconnecter").click().run()
    assert not alice.exception
    assert "token" not in alice.session_state and "result_id" not in alice.session_state
    assert len(alice.dataframe) == 0


def test_streamlit_api_unavailable_clearly_reported(monkeypatch):
    monkeypatch.setenv("SMARTFILES_API_URL", "http://127.0.0.1:1")
    # Le premier rendu charge pandas/Altair : laisser finir ces imports sur Windows.
    path = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
    at = AppTest.from_file(path, default_timeout=60).run()
    at.text_input[0].set_value("alice")
    at.text_input[1].set_value(PASSWORD)
    button(at, "Se connecter").click().run()
    assert not at.exception and "injoignable" in at.error[0].value
    assert "token" not in at.session_state
