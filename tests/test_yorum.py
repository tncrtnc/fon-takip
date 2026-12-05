"""Haftalık yorum: kural özeti ve JSON şeması."""

from yorum import (
    _durum_kural,
    _normalize_durum,
    _risk_metrikleri,
    _toparlanma,
    bu_gun,
    kural_uret,
    ozet_kur,
)


def _fon(kod, **kw):
    taban = {
        "kod": kod,
        "ad": kod,
        "sahip": 0,
        "donem": "2026-07",
        "hisse_toplami": 80,
        "kume_agirligi": 10,
        "haftalik": 1.0,
        "aylik": 2.0,
        "uc_aylik": 5.0,
        "ytd": 20.0,
        "yillik": 30.0,
        "drawdown": -3.0,
        "giren_para": 1_000_000,
        "kisi_delta": 10,
        "buyukluk": 1e9,
        "pozisyonlar": [{"ticker": "OZATD", "agirlik": 12.0, "cekirdek": True}],
        "hareket": {"giren": [], "cikan": []},
    }
    taban.update(kw)
    return taban


def test_ozet_kur_sahip_gondermez():
    veri = {
        "kume": ["OZATD"],
        "pozisyonlar": {"TLY": 12},
        "fonlar": [_fon(
            "TLY",
            sahip=12,
            varlik_dagilimi=[
                {"kod": "a", "ad": "Hisse", "yuzde": 78.8},
                {"kod": "r", "ad": "Repo", "yuzde": 5.8},
            ],
            pozisyonlar=[{
                "ticker": "OZATD", "agirlik": 19.4, "onceki": 34.3,
                "delta": -14.9, "cekirdek": True,
            }],
            hareket={
                "giren": [{"ticker": "NEW", "agirlik": 2.0, "cekirdek": False}],
                "cikan": [],
                "artan": [],
                "azalan": [{"ticker": "OZATD", "delta": -14.9, "agirlik": 19.4}],
            },
            buyukluk_gecmis={"delta_dun": -1.2, "delta_hafta": 3.0},
        )],
        "karar": {
            "cekirdek": [{"ticker": "OZATD", "gunluk": -1.5, "haftalik": -4.0, "aylik": 2.0}],
        },
        "ortusme": [{
            "ticker": "OZATD", "fon_sayisi": 2, "cekirdek": True, "toplam": 40.0,
            "fonlar": [{"fon": "TLY", "agirlik": 19.4}],
        }],
    }
    o = ozet_kur(veri)
    f0 = o["fonlar"][0]
    assert f0["kod"] == "TLY"
    assert "sahip_pct" not in f0
    assert "portfoy" not in o
    assert "maruziyet" not in o
    assert f0["en_buyukler"][0]["ticker"] == "OZATD"
    assert f0["en_buyukler"][0]["delta"] == -14.9
    assert f0["en_buyukler"][0]["fiyat_haftalik"] == -4.0
    assert f0["varlik"][0]["ad"] == "Hisse"
    assert f0["nakit"]["nakit_aum_pct"] is not None
    assert f0["nakit"]["buyukluk_delta_dun"] == -1.2
    assert f0["artan"] == []
    assert f0["azalan"][0]["ticker"] == "OZATD"
    assert o["ortusme"][0]["fiyat"]["haftalik"] == -4.0
    assert "analiz_rehberi" in o
    assert f0["getiri"]["risk"]["max_drawdown"] == -3.0
    assert f0["getiri"]["risk"]["toparlanma_gerekli"] == 3.1


def test_toparlanma_ve_risk_grafik():
    assert _toparlanma(-20) == 25.0
    assert _toparlanma(-50) == 100.0
    # 10 fiyat → 9 getiri; yükselen trend, düşük downside
    fiyatlar = [{"f": 100 + i} for i in range(12)]
    r = _risk_metrikleri({"grafik": fiyatlar, "drawdown": -5.0})
    assert r is not None
    assert r["max_drawdown"] == -5.0
    assert r["ornek_gun"] == 11
    assert "sortino_benzeri" in r
    assert "degisim_katsayisi" in r


def test_kural_varlik_ve_hisse_fiyat():
    veri = {
        "kume": ["OZATD"],
        "fonlar": [_fon(
            "TLY",
            kume_agirligi=45,
            varlik_dagilimi=[{"kod": "a", "ad": "Hisse", "yuzde": 78.8}],
            pozisyonlar=[{
                "ticker": "OZATD", "agirlik": 34.0, "delta": -5.0, "cekirdek": True,
            }],
            buyukluk_gecmis={"delta_dun": -2.0},
        )],
        "karar": {
            "cekirdek": [{"ticker": "OZATD", "haftalik": -5.0}],
        },
    }
    k = kural_uret(veri)
    g = k["fonlar"][0]["gerekce"]
    assert "İçinde" in g
    assert "Hisse" in g
    assert "toplam para" in g
    assert "OZATD" in k["fonlar"][0]["hisseler"]
    assert "hisse 1h" in k["fonlar"][0]["hisseler"]
    assert "kazanç değil" in g or "pay kazancı değil" in g or "pay getirisi değil" in g


def test_durum_yogunlasma_bekle():
    f = _fon("DFI", haftalik=0.2, giren_para=0, kume_agirligi=10,
             pozisyonlar=[{"ticker": "IEYHO", "agirlik": 41.3, "cekirdek": False}])
    assert _durum_kural(f) == "bekle"


def test_durum_cikis_alma():
    f = _fon(
        "X",
        ad="X Serbest",
        haftalik=-4.0,
        giren_para=-5e6,
        drawdown=-20.0,
        kume_agirligi=45,
        buyukluk_gecmis={"delta_hafta": -12.0},
        pozisyonlar=[{"ticker": "AAA", "agirlik": 22.0, "cekirdek": False}],
    )
    assert _durum_kural(f) == "alma"


def test_kural_uret_sema():
    veri = {
        "kume": ["OZATD"],
        "pozisyonlar": {"TLY": 12},
        "fonlar": [
            _fon("TLY", sahip=12, kume_agirligi=45,
                 pozisyonlar=[{"ticker": "OZATD", "agirlik": 34.0, "cekirdek": True}]),
            _fon("TMV", haftalik=3.0, giren_para=8e6),
        ],
    }
    k = kural_uret(veri)
    assert k["gun"] == bu_gun()
    assert k["kaynak"] == "kural"
    assert {f["kod"] for f in k["fonlar"]} == {"TLY", "TMV"}
    assert all(f["durum"] in ("alinabilir", "bekle", "alma") for f in k["fonlar"])
    assert "Taşınan" not in k["fikir"]
    assert "OZATD" in k["fonlar"][0]["hisseler"]
    assert k["fonlar"][0]["gerekce"]
    assert k["fonlar"][0]["gerekce"].startswith("Bekle") or "TEFAS" in k["fonlar"][0]["gerekce"]


def test_durum_para_piyasasi():
    f = _fon(
        "TP2",
        ad="Tera Portföy Para Piyasası (TL)",
        haftalik=0.4,
        giren_para=50_000_000,
        drawdown=0.0,
        pozisyonlar=[{"ticker": "REPO", "agirlik": 55.0, "cekirdek": False}],
    )
    assert _durum_kural(f) == "alinabilir"


def test_normalize_durum():
    assert _normalize_durum("Alınabilir") == "alinabilir"
    assert _normalize_durum("artır") == "alinabilir"
    assert _normalize_durum("TUT") == "bekle"
    assert _normalize_durum("bekle") == "bekle"
    assert _normalize_durum("alma") == "alma"


def test_auto_openrouter_secer(monkeypatch):
    from yorum import _model_cagir

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    cagrildi = {}

    def sahte(brief, model):
        cagrildi["model"] = model
        return {"ozet": "x", "tema": "t", "fikir": "f", "fonlar": []}

    monkeypatch.setattr("yorum._openrouter", sahte)
    ham, kaynak, model = _model_cagir({"fonlar": []}, {"saglayici": "auto"})
    assert kaynak == "openrouter"
    assert model == "anthropic/claude-opus-4.8"
    assert cagrildi["model"] == model
