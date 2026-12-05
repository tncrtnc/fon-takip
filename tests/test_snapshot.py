"""Panel getiri hesapları."""

import datetime as dt

from snapshot import getiri, seri_birlestir
from tefas import GunlukVeri


def _g(n, fiyat):
    return GunlukVeri(
        tarih=dt.date(2026, 8, n), fiyat=fiyat, pay_sayisi=1, kisi_sayisi=1, buyukluk=fiyat
    )


def test_getiri_ytd():
    from snapshot import getiri_ytd
    seri = [
        GunlukVeri(dt.date(2025, 12, 31), 100, 1, 1, 100),
        GunlukVeri(dt.date(2026, 8, 14), 193.2, 1, 1, 193),
    ]
    assert getiri_ytd(seri) == 93.2


def test_pozisyon_satirlari_onceki_donem_farki(monkeypatch):
    from portfoy import Rapor
    from snapshot import _pozisyon_satirlari

    yeni = Rapor("TLY", "2026-08", None, {"DSTKF": 21.05, "OZATD": 19.43})
    eski = Rapor("TLY", "2026-07", None, {"DSTKF": 12.02, "OZATD": 34.27})
    monkeypatch.setattr("snapshot.rapor_al", lambda fon, yil, ay: eski)
    satir = {s["ticker"]: s for s in _pozisyon_satirlari(yeni, ["OZATD", "DSTKF"])}
    assert satir["DSTKF"]["onceki"] == 12.02
    assert satir["DSTKF"]["delta"] == 9.03
    assert satir["OZATD"]["delta"] == -14.84
    assert satir["DSTKF"]["cekirdek"] is True
    from snapshot import hisse_ortusme
    fonlar = [
        {"kod": "TLY", "pozisyonlar": [{"ticker": "OZATD", "agirlik": 34.0}, {"ticker": "DSTKF", "agirlik": 12.0}]},
        {"kod": "TMV", "pozisyonlar": [{"ticker": "OZATD", "agirlik": 17.0}]},
        {"kod": "THF", "pozisyonlar": [{"ticker": "PEKGY", "agirlik": 8.0}]},
    ]
    rows = hisse_ortusme(fonlar, ["OZATD"])
    assert len(rows) == 1
    assert rows[0]["ticker"] == "OZATD"
    assert rows[0]["fon_sayisi"] == 2
    assert rows[0]["cekirdek"] is True


def test_getiri_son_iki_gun():
    seri = [_g(10, 100), _g(11, 103)]
    assert getiri(seri) == 3.0


def test_getiri_haftalik():
    seri = [_g(1, 100), _g(8, 110), _g(15, 121)]
    assert getiri(seri, 7) == 10.0


def test_getiri_ytd_yil_yoksa_yok():
    from snapshot import getiri_ytd
    seri = [
        GunlukVeri(dt.date(2026, 7, 21), 2.0, 1, 1, 2),
        GunlukVeri(dt.date(2026, 8, 19), 2.01, 1, 1, 2),
    ]
    assert getiri_ytd(seri) is None


def test_getiri_ay_takvim_fvt():
    """1 ay / 3 ay takvim; tatilde sonraki seans (DOH 19.08.2026)."""
    from snapshot import getiri_ay
    seri = [
        GunlukVeri(dt.date(2026, 5, 18), 2.164123, 1, 1, 1),
        GunlukVeri(dt.date(2026, 5, 20), 2.124999, 1, 1, 1),
        GunlukVeri(dt.date(2026, 7, 17), 2.018944, 1, 1, 1),
        GunlukVeri(dt.date(2026, 7, 20), 1.997423, 1, 1, 1),
        GunlukVeri(dt.date(2026, 8, 19), 2.009638, 1, 1, 1),
    ]
    assert getiri_ay(seri, 1) == 0.61
    assert getiri_ay(seri, 3) == -5.43


def test_getiri_kisa_seri_uzun_donem_uydurmaz():
    """DOH gibi yalnızca ~1 aylık TEFAS önbelleği 3 ay/1 yıl yazmasın."""
    seri = [
        GunlukVeri(dt.date(2026, 7, 21), 2.017557, 1, 1, 1),
        GunlukVeri(dt.date(2026, 8, 12), 1.77, 1, 1, 1),
        GunlukVeri(dt.date(2026, 8, 19), 2.009638, 1, 1, 1),
    ]
    assert getiri(seri, 7) == round((2.009638 - 1.77) / 1.77 * 100, 2)
    assert getiri(seri, 30) is None
    assert getiri(seri, 90) is None
    assert getiri(seri, 365) is None


def test_buyukluk_gecmis_dun_hafta_ay():
    from snapshot import buyukluk_gecmis
    seri = [
        GunlukVeri(dt.date(2025, 8, 25), 1, 1, 1, 40e9),
        GunlukVeri(dt.date(2026, 2, 25), 1, 1, 1, 80e9),
        GunlukVeri(dt.date(2026, 7, 25), 1, 1, 1, 198e9),
        GunlukVeri(dt.date(2026, 8, 18), 1, 1, 1, 270e9),
        GunlukVeri(dt.date(2026, 8, 21), 1, 1, 1, 0),
        GunlukVeri(dt.date(2026, 8, 24), 1, 1, 1, 280e9),
        GunlukVeri(dt.date(2026, 8, 25), 1, 1, 1, 271.1e9),
    ]
    g = buyukluk_gecmis(seri)
    assert g["son"]["v"] == 271.1e9
    assert g["son"]["t"] == "2026-08-25"
    assert g["dun"]["v"] == 280e9
    assert g["dun"]["t"] == "2026-08-24"
    assert g["hafta"]["v"] == 270e9
    assert g["hafta"]["t"] == "2026-08-18"
    assert g["ay"]["v"] == 198e9
    assert g["alti_ay"]["v"] == 80e9
    assert g["alti_ay"]["t"] == "2026-02-25"
    assert g["yil"]["v"] == 40e9
    assert g["yil"]["t"] == "2025-08-25"
    assert g["delta_dun"] == round((271.1e9 - 280e9) / 280e9 * 100, 2)


def test_buyukluk_gecmis_sifir_tohum_atlanir():
    from snapshot import buyukluk_gecmis
    seri = [
        GunlukVeri(dt.date(2026, 8, 1), 1, 1, 1, 0),
        GunlukVeri(dt.date(2026, 8, 24), 1, 1, 1, 100e9),
        GunlukVeri(dt.date(2026, 8, 25), 1, 1, 1, 110e9),
    ]
    g = buyukluk_gecmis(seri)
    assert g["dun"]["v"] == 100e9
    assert g.get("ay") is None
    assert g.get("alti_ay") is None
    assert g.get("yil") is None
    assert g["delta_dun"] == 10.0


def test_seri_kisa():
    from snapshot import _seri_kisa
    kisa = [
        GunlukVeri(dt.date(2026, 7, 21), 2.0, 1, 1, 1),
        GunlukVeri(dt.date(2026, 8, 19), 2.0, 1, 1, 1),
    ]
    uzun = [
        GunlukVeri(dt.date(2025, 8, 11), 1.0, 1, 1, 1),
        GunlukVeri(dt.date(2026, 8, 19), 2.0, 1, 1, 1),
    ]
    assert _seri_kisa(kisa) is True
    assert _seri_kisa(uzun) is False
    assert _seri_kisa([]) is True


def test_getiri_uc_ay_ve_yil():
    seri = [
        GunlukVeri(dt.date(2025, 8, 16), 100, 1, 1, 100),
        GunlukVeri(dt.date(2026, 5, 16), 140, 1, 1, 140),
        GunlukVeri(dt.date(2026, 8, 16), 154, 1, 1, 154),
    ]
    assert getiri(seri, 90) == 10.0   # 140 → 154
    assert getiri(seri, 365) == 54.0  # 100 → 154


def test_nakit_akisi():
    from snapshot import nakit_akisi
    seri = [
        GunlukVeri(dt.date(2026, 8, 14), 2.0, 1_000_000, 1000, 2_000_000),
        GunlukVeri(dt.date(2026, 8, 15), 2.1, 1_100_000, 1050, 2_310_000),
    ]
    giren, kisi = nakit_akisi(seri)
    assert giren == 210_000.0  # 100_000 pay × 2.1
    assert kisi == 50


def test_seri_birlestir_yeni_tarih_kazanir():
    eski = [_g(10, 100), _g(11, 101)]
    yeni = [
        GunlukVeri(dt.date(2026, 8, 11), 102, 2, 2, 204),
        GunlukVeri(dt.date(2026, 8, 12), 103, 2, 2, 206),
    ]
    m = seri_birlestir(eski, yeni)
    assert [g.tarih.day for g in m] == [10, 11, 12]
    assert m[1].fiyat == 102


def test_seri_birlestir_sifir_fiyat_eskiyi_ezmez():
    """TEFAS PHE/PBR gibi 0 fiyat satırı −100 getiri üretmesin."""
    eski = [_g(19, 3.999486)]
    yeni = [GunlukVeri(dt.date(2026, 8, 20), 0.0, 0, 127029, 0.0)]
    m = seri_birlestir(eski, yeni)
    assert len(m) == 1
    assert m[0].tarih.day == 19
    assert m[0].fiyat == 3.999486


def test_tefas_kayit_sifir_fiyati_atar():
    from tefas import _kayit
    assert _kayit({"tarih": "20260820", "fiyat": 0, "tedPaySayisi": 0,
                   "kisiSayisi": 1, "portfoyBuyukluk": 0}) is None
    g = _kayit({"tarih": "20260819", "fiyat": 3.99, "tedPaySayisi": 1,
                "kisiSayisi": 1, "portfoyBuyukluk": 100})
    assert g is not None and g.fiyat == 3.99


def test_tefas_kayit_sifir_pay_atar():
    from tefas import _kayit
    assert _kayit({"tarih": "20260820", "fiyat": 3.99, "tedPaySayisi": 0,
                   "kisiSayisi": 1, "portfoyBuyukluk": 100}) is None
    assert _kayit({"tarih": "20260820", "fiyat": 3.99, "tedPaySayisi": None,
                   "kisiSayisi": 1, "portfoyBuyukluk": 100}) is None


def test_tefas_durum_gecikmeli():
    from snapshot import tefas_durum
    from zoneinfo import ZoneInfo
    d = tefas_durum(
        [{"tarih": "2026-08-14"}, {"tarih": "2026-08-13"}],
        simdi=dt.datetime(2026, 8, 16, 18, 40, tzinfo=ZoneInfo("Europe/Istanbul")),
    )
    assert d["kaynak"] == "TEFAS"
    assert d["son_tarih"] == "2026-08-14"
    assert d["bugun"] == "2026-08-16"
    assert d["gecikmeli"] is True


def test_tefas_durum_ayni_gun():
    from snapshot import tefas_durum
    from zoneinfo import ZoneInfo
    d = tefas_durum(
        [{"tarih": "2026-08-14"}],
        simdi=dt.datetime(2026, 8, 14, 21, 0, tzinfo=ZoneInfo("Europe/Istanbul")),
    )
    assert d["gecikmeli"] is False


def test_kap_yenile_paneli_yazar(tmp_path, monkeypatch):
    import json
    import snapshot
    panel = tmp_path / "panel.json"
    panel.write_text(json.dumps({"fonlar": [], "kap_islem": {"bildirimler": []}}), encoding="utf-8")
    monkeypatch.setattr(snapshot, "ONIZLEME", panel)
    monkeypatch.setattr(snapshot, "ONBELLEK", tmp_path)
    monkeypatch.setattr(snapshot, "ayarlari_yukle", lambda: {"izlenen_fonlar": ["TLY"]})
    kap = {"guncelleme": "2026-08-27T12:00:00", "gun": 14, "bildirimler": [{"hisse": "TEHOL"}]}
    monkeypatch.setattr(snapshot.kap_islem, "oku", lambda *a, **k: kap)
    out = snapshot.kap_yenile()
    assert out["bildirimler"][0]["hisse"] == "TEHOL"
    ham = json.loads(panel.read_text(encoding="utf-8"))
    assert ham["kap_islem"]["guncelleme"] == "2026-08-27T12:00:00"


def test_kap_saati_hafta_ici_disi():
    from panel import _kap_saati_mi
    from zoneinfo import ZoneInfo
    ist = ZoneInfo("Europe/Istanbul")
    assert _kap_saati_mi(dt.datetime(2026, 8, 26, 10, 0, tzinfo=ist)) is True
    assert _kap_saati_mi(dt.datetime(2026, 8, 26, 20, 15, tzinfo=ist)) is True
    assert _kap_saati_mi(dt.datetime(2026, 8, 26, 7, 0, tzinfo=ist)) is False
    assert _kap_saati_mi(dt.datetime(2026, 8, 23, 10, 0, tzinfo=ist)) is False
