"""Tekrar-önleme ve eksik-veri alarmları."""

import datetime as dt

from fon_takip import (
    _durum_eskilt,
    _haftalik_ozet,
    _portfoy_eski_alarmi,
    _tekrari_ele,
    _veri_eksik_kap,
    _veri_eksik_tefas,
)
from kurallar import Alarm
from portfoy import Rapor


def _alarm(anahtar: str, deger=None, esik: float = 0.0) -> Alarm:
    return Alarm(
        anahtar=anahtar,
        seviye="uyari",
        baslik=anahtar,
        detay="",
        deger=deger,
        yeniden_gonder_esigi=esik,
    )


def test_tekrari_ele_esik_sifir_ikinci_kez_gitmez():
    a = _alarm("giren:DFI:IEYHO:2026-07", deger=3.2, esik=0.0)
    durum = {"gonderilen": {}}
    assert [x.anahtar for x in _tekrari_ele([a], durum)] == [a.anahtar]
    assert _tekrari_ele([a], durum) == []


def test_tekrari_ele_esik_ustu_yeniden_gider():
    durum = {"gonderilen": {}}
    ilk = _alarm("yogunlasma:TLY:OZATD", deger=34.27, esik=2.0)
    assert _tekrari_ele([ilk], durum)
    ayni = _alarm("yogunlasma:TLY:OZATD", deger=35.0, esik=2.0)
    assert _tekrari_ele([ayni], durum) == []
    buyuk = _alarm("yogunlasma:TLY:OZATD", deger=37.0, esik=2.0)
    assert [x.deger for x in _tekrari_ele([buyuk], durum)] == [37.0]


def test_veri_eksik_kap_sahip_kritik_digeri_uyari():
    raporlar = {"TLY": Rapor("TLY", "2026-07", None, {"OZATD": 34.0})}
    alarmlar = _veri_eksik_kap(
        ["TLY", "TMV", "THF"],
        raporlar,
        {"TLY": 12.0, "TMV": 8.0},
        gun=dt.date(2026, 9, 11),
    )
    by_key = {a.anahtar: a for a in alarmlar}
    assert "veri_yok:kap:TLY:2026-09-11" not in by_key
    assert by_key["veri_yok:kap:TMV:2026-09-11"].seviye == "kritik"
    assert by_key["veri_yok:kap:THF:2026-09-11"].seviye == "uyari"


def test_veri_eksik_tefas_toplu_hatada_tek_alarm():
    alarmlar = _veri_eksik_tefas(
        ["TLY", "TMV"],
        {},
        "TEFAS sorgusu başarısız",
        gun=dt.date(2026, 9, 11),
    )
    assert [a.anahtar for a in alarmlar] == ["veri_yok:tefas:2026-09-11"]


def test_veri_eksik_tefas_tek_fon_bos():
    alarmlar = _veri_eksik_tefas(
        ["TLY", "TMV"],
        {"TLY": [object()]},
        None,
        gun=dt.date(2026, 9, 11),
    )
    assert [a.anahtar for a in alarmlar] == ["veri_yok:tefas:TMV:2026-09-11"]


def test_durum_eskilt_90_gunu_siler_yenisini_birakir():
    durum = {
        "gonderilen": {
            "eski": {"deger": 34.27, "tarih": "2026-06-01T10:00:00"},
            "yeni": {"deger": 34.27, "tarih": "2026-09-01T10:00:00"},
            "bozuk": {"deger": 1, "tarih": "okunamaz"},
        }
    }
    n = _durum_eskilt(durum, simdi=dt.datetime(2026, 9, 12, 12, 0, 0), omur_gun=90)
    assert n == 1
    assert "eski" not in durum["gonderilen"]
    assert "yeni" in durum["gonderilen"]
    assert "bozuk" in durum["gonderilen"]


def test_haftalik_ozet_daha_once_gidenleri_yazar():
    durum = {
        "gonderilen": {
            "yogunlasma:TLY:OZATD": {"deger": 34.27, "tarih": "2026-08-01T10:00:00"},
        }
    }
    alarmlar = [_alarm("yogunlasma:TLY:OZATD", deger=34.27, esik=2.0)]
    ozet = _haftalik_ozet(alarmlar, durum, gun=dt.date(2026, 9, 12))
    assert len(ozet) == 1
    assert ozet[0].anahtar == "ozet:haftalik:2026-W37"
    assert "OZATD" in ozet[0].detay
    durum["gonderilen"][ozet[0].anahtar] = {"deger": 0.0, "tarih": "2026-09-12T12:00:00"}
    assert _haftalik_ozet(alarmlar, durum, gun=dt.date(2026, 9, 12)) == []


def test_haftalik_ozet_sadece_yeni_alarmda_susar():
    assert _haftalik_ozet([_alarm("cikis:THF", deger=-6.0, esik=2.0)], {"gonderilen": {}}) == []


def test_portfoy_eski_damgasiz_ve_60_gun():
    gun = dt.date(2026, 9, 12)
    yok = _portfoy_eski_alarmi({"portfoy": {"pozisyonlar": {"TLY": 12}}}, gun=gun)
    assert yok and yok[0].anahtar == "portfoy_eski:2026-09-12"
    taze = _portfoy_eski_alarmi({"portfoy": {"son_guncelleme": "2026-09-06"}}, gun=gun)
    assert taze == []
    eski = _portfoy_eski_alarmi({"portfoy": {"son_guncelleme": "2026-06-01"}}, gun=gun)
    assert eski and "103 gün" in eski[0].baslik
