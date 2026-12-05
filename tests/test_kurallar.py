"""Yoğunlaşma, çıkış ve drawdown kuralları."""

import datetime as dt

from kurallar import (
    cikis_sinyali,
    drawdown,
    hareket_alarmi,
    maruziyet_alarmi,
    maruziyet_hesapla,
    yogunlasma,
)
from portfoy import Rapor
from tefas import GunlukVeri


def _gun(n: int, fiyat: float, pay: float, kisi: int = 1000) -> GunlukVeri:
    return GunlukVeri(
        tarih=dt.date(2026, 8, n),
        fiyat=fiyat,
        pay_sayisi=pay,
        kisi_sayisi=kisi,
        buyukluk=fiyat * pay,
    )


def test_yogunlasma_tek_hisse_ve_kume():
    r = Rapor("TLY", "2026-07", None, {"OZATD": 34.27, "DSTKF": 12.02, "TEHOL": 9.22})
    alarmlar = yogunlasma(r, tek_hisse_esik=20.0, kume=["OZATD", "DSTKF", "TEHOL"], kume_esik=40.0)
    anahtarlar = {a.anahtar for a in alarmlar}
    assert "yogunlasma:TLY:OZATD" in anahtarlar
    assert "kume:TLY" in anahtarlar
    ozatd = next(a for a in alarmlar if a.anahtar.endswith("OZATD"))
    assert ozatd.seviye == "kritik"  # 34.27 >= 20 * 1.5


def test_maruziyet_alarmi_esik():
    r = Rapor("TLY", "2026-07", None, {"OZATD": 34.27})
    m = maruziyet_hesapla({"TLY": 12.0}, {"TLY": r})
    # 12 * 34.27 / 100 = 4.1124 → eşik 4.0
    alarmlar = maruziyet_alarmi(m, esik=4.0)
    assert len(alarmlar) == 1
    assert alarmlar[0].anahtar == "maruziyet:OZATD"
    assert alarmlar[0].deger == 4.1124


def test_cikis_sinyali_ust_uste_dusus():
    seri = [
        _gun(10, 2.4, 1000),
        _gun(11, 2.3, 980),
        _gun(12, 2.2, 960),
        _gun(13, 2.1, 940),
    ]
    alarmlar = cikis_sinyali("THF", seri, ust_uste_gun=3, esik_yuzde=1.5)
    assert len(alarmlar) == 1
    assert alarmlar[0].anahtar == "cikis:THF"
    # 1000 → 940 = -6%
    assert alarmlar[0].deger == -6.0


def test_drawdown_zirveden_gericekilme():
    seri = [
        _gun(1, 100.0, 1),
        _gun(2, 120.0, 1),
        _gun(3, 110.0, 1),
        _gun(4, 100.0, 1),
        _gun(5, 99.0, 1),
    ]
    # zirve 120, son 99 → -17.5%
    alarmlar = drawdown("TLY", seri, esik_yuzde=15.0)
    assert len(alarmlar) == 1
    assert alarmlar[0].anahtar == "drawdown:TLY"
    assert round(alarmlar[0].deger, 1) == -17.5


def test_cikis_sinyali_ortadaki_sifir_pay_alarm_uretmez():
    seri = [
        _gun(10, 2.4, 1000),
        _gun(11, 2.3, 980),
        _gun(12, 2.2, 0),
        _gun(13, 2.1, 940),
    ]
    assert cikis_sinyali("PHE", seri, ust_uste_gun=3, esik_yuzde=1.5) == []


def test_hareket_alarmi_yeni_ve_cikan():
    fark = {
        "donem": "2026-07",
        "onceki_donem": "2026-06",
        "giren": [{"ticker": "SELEC", "agirlik": 3.2}],
        "cikan": [{"ticker": "ASELS", "agirlik": 2.5}],
    }
    alarmlar = hareket_alarmi("TLY", fark, esik=2.0)
    anahtarlar = {a.anahtar for a in alarmlar}
    assert "giren:TLY:SELEC:2026-07" in anahtarlar
    assert "cikan:TLY:ASELS:2026-07" in anahtarlar
