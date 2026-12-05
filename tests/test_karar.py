"""Karar katmanı — fon türüne göre yatırım görüşü (ağ yok)."""

from karar import (
    ESIK_SKOR_ALT,
    _alfa,
    _alfa_beta,
    _donus_kosulu,
    _fonlari_isle,
    fon_sinif,
    fon_sinyal,
    kapanis_getiri,
    ozet_grupla,
    rozet_gecisleri,
)

ESIK = {"tek_hisse_agirligi": 20, "kume_agirligi": 40, "drawdown_yuzde": 15}
BENCH = {"gunluk": 1.0, "haftalik": 2.0, "aylik": 5.0}


def test_kapanis_getiri():
    g = kapanis_getiri([100, 102, 101, 105, 108, 110])
    assert g["fiyat"] == 110
    assert g["gunluk"] == round((110 - 108) / 108 * 100, 2)
    assert g["haftalik"] is not None
    assert kapanis_getiri([])["gunluk"] is None
    assert kapanis_getiri([10])["fiyat"] == 10


def test_alfa():
    assert _alfa(5.0, 1.5) == 3.5
    assert _alfa(None, 1.0) is None
    assert _alfa(2.0, None) is None
    # %60 hisse, BİST −4 → beklenen ≈ −2,4; fon +6,6 ise düzeltilmiş +9,0
    assert _alfa_beta(6.6, -4.3, 58.63) == 9.12
    assert _alfa_beta(6.6, -4.3, None) is None


def test_fon_sinif():
    assert fon_sinif({"ad": "Tera Portföy Para Piyasası (TL)"}) == "para_piyasasi"
    assert fon_sinif({"kategori": "Para Piyasası Fonları"}) == "para_piyasasi"
    assert fon_sinif({"ad": "Tera Portföy Birinci Serbest"}) == "serbest"
    assert fon_sinif({"ad": "Tera Portföy Dördüncü Hisse Senedi Serbest (TL)"}) == "serbest"
    assert fon_sinif({"ad": "Tera Portföy Algoritmik Stratejiler"}) == "serbest"
    assert fon_sinif({"ad": "Tera Portföy Hisse Senedi (TL)"}) == "hisse"
    assert fon_sinif({"kategori": "Hisse Senedi Fonları"}) == "hisse"
    assert fon_sinif({"ad": "Yapı Kredi Portföy BIST 30 Endeksi Hisse"}) == "endeks"
    assert fon_sinif({"ad": "İş Portföy BIST 30 Endeksi Hisse (TL)"}) == "endeks"


def test_fon_sinyal_yapilabilir():
    fon = {
        "kod": "DOH",
        "ad": "Tera Portföy Dördüncü Hisse Senedi Serbest (TL)",
        "gunluk": 2.0,
        "haftalik": 5.0,
        "aylik": 10.0,
        "giren_para": 500_000_000,
        "drawdown": -3.0,
        "kume_agirligi": 20.0,
        "pozisyonlar": [{"ticker": "X", "agirlik": 8.0}],
        "varlik_dagilimi": [{"kod": "a", "ad": "Hisse", "yuzde": 80.0}],
        "grafik": [{"f": 100 + i} for i in range(20)],
    }
    s = fon_sinyal(fon, BENCH, ESIK)
    assert s["sinyal"] == "yapilabilir"
    assert s["baslik"] == "Eşik üstü"
    assert s["sinif"] == "serbest"
    assert s["alfa"]["haftalik"] == 3.0
    assert s["hisse_agirligi"] == 80.0
    assert "düşüş" in s["neden"] or "kazanç" in s["neden"] or "toplam para" in s["neden"]


def test_fon_sinyal_yogunlasma():
    fon = {
        "kod": "TLY",
        "ad": "Tera Portföy Birinci Serbest",
        "gunluk": 1.0,
        "haftalik": 3.0,
        "aylik": 18.0,
        "giren_para": -100_000_000,
        "drawdown": -5.0,
        "kume_agirligi": 72.0,
        "pozisyonlar": [{"ticker": "OZATD", "agirlik": 34.0}],
    }
    s = fon_sinyal(fon, {"gunluk": 0.5, "haftalik": 1.0, "aylik": 4.0}, ESIK)
    assert s["sinyal"] == "uygun_degil"
    assert any("tek hisse" in u for u in s["uyarilar"])
    assert any("çekirdek" in u for u in s["uyarilar"])


def test_fon_sinyal_para_piyasasi_yapilabilir():
    """Para piyasası BİST ve repo yoğunluğu ile cezalandırılmaz."""
    fon = {
        "kod": "TP2",
        "ad": "Tera Portföy Para Piyasası (TL)",
        "kategori": "Para Piyasası Fonları",
        "gunluk": 0.1,
        "haftalik": 0.4,
        "aylik": 1.8,
        "giren_para": 50_000_000,
        "drawdown": 0.0,
        "kume_agirligi": 0.0,
        "pozisyonlar": [
            {"ticker": "REPO", "agirlik": 55.0},
            {"ticker": "OZATD", "agirlik": 0.5},
        ],
    }
    s = fon_sinyal(fon, BENCH, ESIK)
    assert s["sinif"] == "para_piyasasi"
    assert s["sinyal"] == "yapilabilir"
    assert s["baslik"] == "Likidite uygun"
    assert not any("tek hisse" in u for u in s["uyarilar"])
    assert "BİST kıyaslanmadı" in s["neden"]
    assert "vs BİST" not in s["neden"]


def test_fon_sinyal_para_piyasasi_negatif():
    fon = {
        "kod": "PRY",
        "ad": "Pusula Portföy Para Piyasası (TL)",
        "haftalik": -0.2,
        "aylik": -0.5,
        "giren_para": -80_000_000,
        "drawdown": -1.4,
        "pozisyonlar": [{"ticker": "REPO", "agirlik": 70.0}],
    }
    s = fon_sinyal(fon, BENCH, ESIK)
    assert s["sinyal"] == "uygun_degil"
    assert s["sinif"] == "para_piyasasi"


def test_fon_sinyal_repo_tek_hisse_degil():
    """Para piyasası fonunda REPO ağırlığı hisse yoğunlaşması sayılmaz."""
    fon = {
        "kod": "TP2",
        "ad": "Tera Portföy Para Piyasası (TL)",
        "gunluk": 0.1,
        "haftalik": 0.4,
        "aylik": 1.8,
        "giren_para": 50_000_000,
        "drawdown": 0.0,
        "kume_agirligi": 0.0,
        "pozisyonlar": [
            {"ticker": "REPO", "agirlik": 55.0},
            {"ticker": "OZATD", "agirlik": 0.5},
        ],
    }
    s = fon_sinyal(fon, BENCH, ESIK)
    assert s["top1"] == 0.0
    assert not any("tek hisse" in u for u in s["uyarilar"])


def test_fonlari_isle_ozet_sirasi():
    veri = {
        "fonlar": [
            {
                "kod": "TLY",
                "ad": "Tera Portföy Birinci Serbest",
                "haftalik": 3.0,
                "aylik": 10.0,
                "giren_para": 0,
                "kume_agirligi": 72.0,
                "pozisyonlar": [{"ticker": "OZATD", "agirlik": 34.0}],
            },
            {
                "kod": "DOH",
                "ad": "Tera Portföy Dördüncü Hisse Senedi Serbest (TL)",
                "haftalik": 5.0,
                "aylik": 10.0,
                "giren_para": 500_000_000,
                "kume_agirligi": 15.0,
                "pozisyonlar": [{"ticker": "X", "agirlik": 8.0}],
            },
            {
                "kod": "PNU",
                "ad": "Pusula Portföy İkinci Para Piyasası (TL)",
                "haftalik": 0.35,
                "aylik": 1.6,
                "giren_para": 10_000_000,
                "drawdown": 0.0,
                "pozisyonlar": [{"ticker": "REPO", "agirlik": 60.0}],
            },
        ]
    }
    out = _fonlari_isle(veri, {"benchmark": BENCH}, ESIK)
    kodlar = [x["kod"] for x in out]
    assert kodlar[0] == "DOH"
    assert kodlar[-1] == "PNU" or "PNU" in kodlar
    by = {x["kod"]: x for x in out}
    assert by["DOH"]["sinyal"] == "bekle"  # risk serisi yok; yalnız nakit+alfa yetmez
    assert by["PNU"]["sinyal"] == "yapilabilir"
    assert by["TLY"]["sinyal"] == "uygun_degil"
    o = ozet_grupla(out)
    assert "PNU" not in o["yapilabilir"]
    assert o["para_piyasasi"]["yapilabilir"] == ["PNU"]
    assert o["para_uygun"] == ["PNU"]


def _grafik_yukselen():
    return [{"f": 100 + i * 0.9} for i in range(24)]


def _grafik_max_dd(dip_oran: float):
    """Yavaş yükseliş + derin çöküş + toparlanma; Sortino düşük kalsın."""
    xs = [100.0]
    for _ in range(40):
        xs.append(xs[-1] * 1.004)
    peak = xs[-1]
    dip = peak * dip_oran
    for i in range(1, 16):
        xs.append(peak - (peak - dip) * i / 15)
    for i in range(1, 16):
        xs.append(dip + (peak - dip) * i / 15)
    return [{"f": x} for x in xs]


def test_rozet_risk_tly_doh_ters():
    """Max DD + Sortino rozete girince TLY yükselir, DOH düşer."""
    tly = {
        "kod": "TLY",
        "ad": "Tera Portföy Birinci Serbest",
        "haftalik": 3.29,
        "aylik": 18.9,
        "giren_para": -4_000_000_000,
        "drawdown": 0.0,
        "kume_agirligi": 67.0,
        "hisse_toplami": 78.8,
        "varlik_dagilimi": [{"kod": "a", "yuzde": 78.83}],
        "pozisyonlar": [{"ticker": "DSTKF", "agirlik": 21.05}],
        "grafik": _grafik_yukselen(),
    }
    doh = {
        "kod": "DOH",
        "ad": "Tera Portföy Dördüncü Hisse Senedi Serbest (TL)",
        "haftalik": 4.02,
        "aylik": 34.08,
        "giren_para": 2_000_000_000,
        "drawdown": 0.0,
        "kume_agirligi": 31.0,
        "hisse_toplami": 82.0,
        "varlik_dagilimi": [{"kod": "a", "yuzde": 82.15}],
        "pozisyonlar": [{"ticker": "TERA", "agirlik": 10.43}],
        "grafik": _grafik_max_dd(0.80),
    }
    st = fon_sinyal(tly, BENCH, ESIK)
    sd = fon_sinyal(doh, BENCH, ESIK)
    assert st["sinyal"] in ("yapilabilir", "bekle")
    assert sd["sinyal"] == "uygun_degil"
    assert st["max_drawdown"] is not None and st["max_drawdown"] > -6
    assert sd["max_drawdown"] is not None and sd["max_drawdown"] <= -18


def test_fiyat_bosluk_notu():
    from risk import fiyat_bosluk_notu

    assert fiyat_bosluk_notu([16.2, 16.5, 15.7, 14.1, 10.5]) is None
    assert fiyat_bosluk_notu([20.0, 10.0, 10.2])  # −50% tek gün


def test_aum_seyrelme_yogun_fonda_ceza():
    """Hızlı AUM artışı yoğun fonda artı değil, seyrelme."""
    fon = {
        "kod": "DOH",
        "ad": "Tera Portföy Dördüncü Hisse Senedi Serbest (TL)",
        "haftalik": 4.0,
        "aylik": 20.0,
        "giren_para": 2_000_000_000,
        "kume_agirligi": 45.0,
        "pozisyonlar": [{"ticker": "TERA", "agirlik": 18.0}],
        "varlik_dagilimi": [{"kod": "a", "yuzde": 80.0}],
        "buyukluk_gecmis": {"delta_hafta": 75.7},
        "grafik": _grafik_yukselen(),
    }
    s = fon_sinyal(fon, BENCH, ESIK)
    assert s["aum_delta_hafta"] == 75.7
    assert any("yeni giriş" in u or "seyrelme" in u for u in s["uyarilar"])
    assert (s.get("bilesen") or {}).get("aum", 0) <= -2


def test_tez_kaymasi_ozatd():
    fon = {
        "kod": "TLY",
        "ad": "Tera Portföy Birinci Serbest",
        "haftalik": 3.0,
        "aylik": 18.0,
        "kume_agirligi": 20.0,
        "pozisyonlar": [{"ticker": "OZATD", "agirlik": 19.4, "delta": -14.9}],
        "grafik": _grafik_yukselen(),
    }
    s = fon_sinyal(fon, BENCH, ESIK)
    assert s["tez"]["ticker"] == "OZATD"
    assert any("OZATD" in u for u in s["uyarilar"])
    assert (s.get("bilesen") or {}).get("tez", 0) == -1


def test_risk_pencere_uc_ay():
    from risk import risk_metrikleri

    fiyatlar = [{"f": 100 + i * 0.3} for i in range(80)]
    # son 20 günde çöküş
    for i in range(20):
        fiyatlar.append({"f": 124 - i * 1.2})
    r = risk_metrikleri({"grafik": fiyatlar})
    assert r is not None
    assert r["uc_ay"]["max_drawdown"] < -10
    assert r["alti_ay"]["ornek_gun"] >= 50


def _fon_aum(kod, ad, delta, top1=8.0, kume=10.0):
    return {
        "kod": kod,
        "ad": ad,
        "haftalik": 4.0,
        "aylik": 10.0,
        "kume_agirligi": kume,
        "pozisyonlar": [{"ticker": "THYAO", "agirlik": top1}],
        "varlik_dagilimi": [{"kod": "a", "yuzde": 95.0}],
        "buyukluk_gecmis": {"delta_hafta": delta},
        "grafik": _grafik_yukselen(),
    }


def test_endeks_giris_skora_girmez():
    """Endeks fonunda +%20 AUM rozeti düşürmez; aktif hisse fonda düşürür."""
    yef = _fon_aum("YEF", "Yapı Kredi Portföy BIST 30 Endeksi Hisse", 31.0)
    idi = _fon_aum("IDI", "Azimut Portföy İnşaat Sektörü Hisse", 31.0, top1=22.0, kume=5.0)
    sy = fon_sinyal(yef, BENCH, ESIK)
    si = fon_sinyal(idi, BENCH, ESIK)
    assert sy["sinif"] == "endeks"
    assert (sy.get("bilesen") or {}).get("aum", 0) == 0
    assert not any("yeni giriş" in u for u in sy["uyarilar"])
    assert si["sinif"] == "hisse"
    assert (si.get("bilesen") or {}).get("aum", 0) <= -2


def test_endeks_alfa_bist30():
    fon = _fon_aum("TIE", "İş Portföy BIST 30 Endeksi Hisse (TL)", 2.0)
    fon["haftalik"] = 4.4
    bench30 = {"kod": "XU030", "ad": "BİST 30", "gunluk": 0.0, "haftalik": 3.0, "aylik": 4.0}
    s = fon_sinyal(fon, BENCH, ESIK, bench30=bench30)
    assert s["kistas_ad"] == "BİST 30"
    assert s["alfa"]["haftalik"] == 1.4  # 4,4 − BİST 30 %3,0
    s100 = fon_sinyal(fon, BENCH, ESIK)
    assert s100["kistas_ad"] == "BİST 100"
    assert s100["alfa"]["haftalik"] == 2.4  # 4,4 − BİST 100 %2,0


def test_ucret_configdan_gelir():
    idi = fon_sinyal({"kod": "IDI", "ad": "Azimut Portföy İnşaat Sektörü Hisse"}, BENCH, ESIK)
    tie = fon_sinyal({"kod": "TIE", "ad": "İş Portföy BIST 30 Endeksi Hisse (TL)"}, BENCH, ESIK)
    assert idi["yonetim_yillik"] == 2.95
    assert tie["yonetim_yillik"] == 1.90
    assert "ücret" not in (idi.get("eksikler") or [])


def test_skor_ve_esik_gorunur():
    fon = {
        "kod": "IDI",
        "ad": "Azimut Portföy İnşaat Sektörü Hisse",
        "donem": "2026-08",
        "sahip": 0,
        "haftalik": 3.0,
        "kume_agirligi": 5.0,
        "pozisyonlar": [{"ticker": "ASTOR", "agirlik": 22.16, "delta": 11.02}],
        "varlik_dagilimi": [{"kod": "a", "yuzde": 79.0}],
        "buyukluk_gecmis": {"delta_hafta": 31.0},
        "grafik": _grafik_yukselen(),
    }
    s = fon_sinyal(fon, BENCH, ESIK)
    assert s["esik_alt"] == ESIK_SKOR_ALT
    assert "test yok" in s["esik_kaynak"]
    assert s["kap_donem"] == "2026-08"
    assert "KAP 2026-08" in s["neden"]
    assert s["skor"] is not None
    assert (s.get("bilesen") or {}).get("aum") == -2
    assert s["donus"]
    assert "ASTOR" in s["donus"]


def test_donus_kosulu_parcalari():
    t = _donus_kosulu(
        {"risk": -3, "yogunlasma": -1, "aum": -2, "tez": -1},
        {"ticker": "ASTOR", "delta": 11.02},
        ESIK,
    )
    assert "en ağır hisse %20" in t
    assert "yeni para %20" in t
    assert "ASTOR" in t
    assert "0,50" in t


def test_rozet_gecis_ilk_gorunmez(tmp_path):
    durum = tmp_path / "durum.json"
    log = tmp_path / "log.json"
    f1 = [{"kod": "IDI", "sinyal": "bekle", "neden": "x", "bilesen": {"toplam": 0}}]
    assert rozet_gecisleri(f1, durum, log, bugun="2026-09-13") == []
    f2 = [{"kod": "IDI", "sinyal": "uygun_degil", "neden": "tez ASTOR Δ+11.0 pp", "bilesen": {"toplam": -7}}]
    g = rozet_gecisleri(f2, durum, log, bugun="2026-09-14")
    assert len(g) == 1
    assert g[0]["kod"] == "IDI"
    assert g[0]["once"] == "bekle"
    assert g[0]["sonra"] == "uygun_degil"
    assert "ASTOR" in g[0]["sebep"]
