"""Panel API anahtarı — ağ yok."""

import panel


def test_anahtar_yokken_acik(monkeypatch):
    monkeypatch.delenv("PANEL_API_KEY", raising=False)
    c = panel.app.test_client()
    r = c.get("/api/durum")
    assert r.status_code == 200


def test_api_anahtar_gerekli(monkeypatch):
    monkeypatch.setenv("PANEL_API_KEY", "gizli-test-anahtar")
    c = panel.app.test_client()
    assert c.get("/api/durum").status_code == 401
    assert c.get("/api/durum", headers={"X-Fon-Key": "yanlis"}).status_code == 401
    r = c.get("/api/durum", headers={"X-Fon-Key": "gizli-test-anahtar"})
    assert r.status_code == 200


def test_bearer_ve_cerez(monkeypatch):
    monkeypatch.setenv("PANEL_API_KEY", "gizli-test-anahtar")
    c = panel.app.test_client()
    r = c.get("/api/durum", headers={"Authorization": "Bearer gizli-test-anahtar"})
    assert r.status_code == 200
    c.set_cookie("fon_key", "gizli-test-anahtar")
    assert c.get("/api/durum").status_code == 200


def test_html_girise_yonlenir(monkeypatch):
    monkeypatch.setenv("PANEL_API_KEY", "gizli-test-anahtar")
    c = panel.app.test_client()
    r = c.get("/", follow_redirects=False)
    assert r.status_code in (302, 308)
    assert "/giris" in (r.headers.get("Location") or "")
    assert c.get("/giris").status_code == 200
