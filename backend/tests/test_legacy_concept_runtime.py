from fastapi.testclient import TestClient


def test_legacy_concept_graph_routes_can_be_disabled(monkeypatch):
    import app.main as main_mod

    monkeypatch.setattr(main_mod.settings, "enable_legacy_concept_graph", False)

    resp = TestClient(main_mod.app).post(
        "/run",
        json={"concept": "X", "familiarity": "know_name"},
    )

    assert resp.status_code == 404
    assert "Legacy concept graph runtime is disabled" in resp.json()["detail"]
