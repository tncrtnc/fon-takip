"""dagilimraporu.com yanıt ayrıştırıcı — ağ yok."""

from dagilim import _kap, _profil, _yayin_iso


def test_yayin_iso():
    assert _yayin_iso("03.08.2026 18:14:57") == "2026-08-03"
    assert _yayin_iso(None) is None


def test_profil_tefas_islem():
    p = _profil({
        "fonKategori": "Serbest Fon",
        "kategoriDerece": 14,
        "kategoriFonSay": 1340,
        "pazarPayi": 4.39,
        "riskDegeri": 7,
        "tefasDurum": "TEFAS'ta işlem görüyor",
        "minAlis": 1,
    })
    assert p["kategori"] == "Serbest Fon"
    assert p["kategori_derece"] == 14
    assert p["tefas_islem"] is True
    assert p["risk"] == 7


def test_profil_tefas_disi():
    p = _profil({"tefasDurum": "TEFAS'ta İşlem Görmüyor"})
    assert p["tefas_islem"] is False


def test_kap_bildirim():
    k = _kap({
        "publishDate": "03.08.2026 18:14:57",
        "disclosureIndex": 1642306,
        "year": 2026,
        "period": 7,
        "isLate": False,
    })
    assert k["kap_donem"] == "2026-07"
    assert k["kap_url"].endswith("/1642306")
    assert k["kap_gecikmeli"] is False
