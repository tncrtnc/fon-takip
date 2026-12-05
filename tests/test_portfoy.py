"""KAP portföy dağılım raporu parser ve look-through hesapları."""

from portfoy import Rapor, metinden_ayristir, pozisyon_farki, varlik_ayristir
from kurallar import maruziyet_hesapla

# Parser'ın beklediği biçim: ticker satırı, üç yüzde (GRUP/FPD/FTD), sonra ISIN.
ORNEK = """
III-FON PORTFÖY DEĞERİ TABLOSU

OZATD OZATA DENİZCİLİK
1.000,00 50.000,00 100.000,00
34,27 34,27 34,27
TREOZAT00023
DSTKF DESTEK FİNANS
500,00 20.000,00 40.000,00
12,02 12,02 12,02
TRADSTKF91A1
TEHOL TERA HOLDİNG
200,00 10.000,00 30.000,00
9,22 9,22 9,22
TRATEHOL91B2
PEKGY PEKER GYO
100,00 8.000,00 25.000,00
8,76 8,76 8,76
TRAPEKGYX1C3
TERA TERA YATIRIM
50,00 5.000,00 12.000,00
4,11 4,11 4,11
TRATERA00012
TRHOL TERA HOLDING
40,00 4.000,00 11.000,00
4,01 4,01 4,01
TRATRHOLX1D4

D-)Toplam Değer 278.600.000.000,00
"""

KUME = ["OZATD", "DSTKF", "PEKGY", "TERA", "TEHOL", "TRHOL"]


def test_parser_ftd_agirligini_alir():
    r = metinden_ayristir(ORNEK, fon="TLY", donem="2026-07")
    assert r.pozisyonlar["OZATD"] == 34.27
    assert r.pozisyonlar["TEHOL"] == 9.22
    assert r.toplam_deger == 278_600_000_000.00


def test_parser_ayni_hisseyi_toplar():
    metin = """
OZATD OZATA A
10,00 10,00 20,00
TREOZAT00023
OZATD OZATA B
5,00 5,00 14,27
TREOZAT00023
"""
    r = metinden_ayristir(metin, fon="TLY", donem="2026-07")
    assert r.pozisyonlar["OZATD"] == 34.27


def test_hisse_toplami_ve_kume_agirligi():
    r = metinden_ayristir(ORNEK, fon="TLY", donem="2026-07")
    assert r.hisse_toplami == 72.39
    assert r.kume_agirligi(KUME) == 72.39
    assert r.en_buyukler(1)[0].ticker == "OZATD"


def test_maruziyet_lookthrough():
    tly = Rapor("TLY", "2026-07", None, {"OZATD": 34.27, "TEHOL": 9.22})
    tmv = Rapor("TMV", "2026-07", None, {"OZATD": 17.45, "TEHOL": 10.54})
    m = maruziyet_hesapla({"TLY": 12.0, "TMV": 8.0}, {"TLY": tly, "TMV": tmv})
    # 12*34.27/100 + 8*17.45/100 = 4.1124 + 1.396 = 5.5084
    assert m.fon_toplami == 20.0
    assert round(m.hisse["OZATD"], 2) == 5.51
    assert m.sirali()[0][0] == "OZATD"


def test_pozisyon_farki_giren_cikan_delta():
    eski = Rapor("TLY", "2026-06", None, {"OZATD": 30.0, "ASELS": 4.0, "REPO": 8.0})
    yeni = Rapor("TLY", "2026-07", None, {"OZATD": 34.27, "SELEC": 2.1, "REPO": 5.0})
    f = pozisyon_farki(eski, yeni)
    assert f["onceki_donem"] == "2026-06"
    assert f["giren"][0]["ticker"] == "SELEC"
    assert f["cikan"][0]["ticker"] == "ASELS"
    assert f["artan"][0]["ticker"] == "OZATD"
    assert f["artan"][0]["delta"] == 4.27
    assert all(p["ticker"] != "REPO" for p in f["giren"] + f["cikan"])


def test_parser_dfi_satir_yuzdesi():
    metin = """
3- FON PORTFÖY DEĞERİ TABLOSU
IEYHO IŞIKLAR ENERJİ VE YAPI HOLDİNG A.Ş. 81.775.746,00 13.697.437.455,00 41,32%
ISKPL IŞIK PLASTİK SANAYİ VE DIŞ TİCARET 136.662.351,00 1.087.832.313,96 3,28%
LIDER LDR Turizm A.Ş 635.000,00 61.817.250,00 0,19%
ABG ATLAS PORTFÖY YÖNETİMİ A.Ş. 72.408.860,00 7.611.838.400,00 22,96%
PSE ATLAS PORTFÖY YÖNETİMİ A.Ş. 959.897.611,00 1.752.747.120,45 5,29%
BAC ATLAS PORTFÖY YÖNETİMİ A.Ş. 70.942.157,00 354.519.595,89 1,07%
KVR ATLAS PORTFÖY YÖNETİMİ A.Ş. 32.759.666,00 41.460.960,89 0,13%
PFS ATLAS PORTFÖY YÖNETİMİ A.Ş. 3.826.596,00 10.735.966,62 0,03%
"""
    r = metinden_ayristir(metin, fon="DFI", donem="2026-07")
    assert r.pozisyonlar["IEYHO"] == 41.32
    assert r.pozisyonlar["ISKPL"] == 3.28
    assert r.pozisyonlar["LIDER"] == 0.19
    assert r.pozisyonlar["ABG"] == 22.96
    assert r.pozisyonlar["PSE"] == 5.29
    assert r.pozisyonlar["BAC"] == 1.07
    assert abs(r.hisse_toplami - 74.27) < 0.02

def test_parser_grup_toplami_ve_unvan_kirigi():
    """TÜPRAŞ satır kırığı 'ERI A.Ş.' ve GRUP TOPLAMI %93 ticker olmamalı."""
    metin = """
TUPRS TUPRAS
RAFINERIL
ERI A.Ş.
6,31 5,58 5,87
TRATUPRS91E8
48.595.323,00 GRUP TOPLAMI
93,13 100,00 93,13
TRAAAAAAAA01
PASEU PASIFIK
12,33 12,33 11,64
TREPASF00024
"""
    r = metinden_ayristir(metin, fon="PUK", donem="2026-07")
    assert "ERI" not in r.pozisyonlar
    assert r.pozisyonlar["TUPRS"] == 5.87
    assert r.pozisyonlar["PASEU"] == 11.64
    assert r.hisse_toplami < 20


def test_parser_tek_satir_unvan_kirigi():
    """Ağustos 2026: yüzde satırı ile ISIN arasında unvan kırığı (ANELE)."""
    metin = """
SANAYİ
TİCARET
A.Ş.
ANELE TL ANEL 26.999.000,00 87,608830 21/08/26 80100511 190,500000 5.143.309.500,00 15,01 11,25 12,17
ELEKTRİK
PROJE
TAAHHÜT TREAEPT00017
VE
TİCARET
A.Ş.
"""
    r = metinden_ayristir(metin, fon="TMV", donem="2026-08")
    assert r.pozisyonlar["ANELE"] == 12.17


def test_parser_anele_net_lot():
    """TLY'de ANELE uzun/kısa iki lot; FTD toplanır."""
    metin = """
ANELE TL ANEL 62.939.511,00 98,548235 31/08/26 80100511 190,500000 11.989.976.845,50 5,88 4,62 4,46
ELEKTRİK
TAAHHÜT TREAEPT00017
ANELE TL ANEL -20.342.797,00 98,973537 31/08/26 80100511 190,500000 -3.875.302.828,50 -1,90 -1,49 -1,44
ELEKTRİK
TAAHHÜT TREAEPT00017
"""
    r = metinden_ayristir(metin, fon="TLY", donem="2026-08")
    assert r.pozisyonlar["ANELE"] == 3.02


def test_parser_isin_yuzdeye_yapistirilmis():
    """Ağustos 2026: FTD ile ISIN aynı tokende (AKBNK)."""
    metin = """
AKBNK AKBANK
T.A.Ş.
3.639.400,00 66,953631 14/08/26 71,850000 261.490.890,00 0,13 0,10TL 80100511 0,10TRAAKBNK91N6
AKSEN AKSA
ENERJİ
A.Ş.
663.400,00 81,636110 20/08/26 79,400000 52.673.960,00 0,03 0,02TL 80100511 0,02
TREAKSN00011
"""
    r = metinden_ayristir(metin, fon="TLY", donem="2026-08")
    assert r.pozisyonlar["AKBNK"] == 0.10
    assert r.pozisyonlar["AKSEN"] == 0.02


def test_parser_ticker_isin_ayni_satir():
    """pdfplumber: AKBNK satırında ISIN yüzdeleden önce."""
    metin = """
AKBNK TL AKBANK TRAAKBNK91N6 21.784.382,00 71,298323 31/08/26 80100511 71,850000 1.565.207.846,70 2,14 1,87 2,09
T.A.Ş.
AKBNK TL AKBANK TRAAKBNK91N6 447.715,00 71,446108 31/08/26 80100511 71,850000 32.168.322,75 0,04 0,04 0,04
T.A.Ş.
AKSEN TL AKSA 3.197.038,00 84,022847 26/08/26 80100511 79,400000 253.844.817,20 0,35 0,30 0,34
ENERJİ
TREAKSN00011
"""
    r = metinden_ayristir(metin, fon="THF", donem="2026-08")
    assert r.pozisyonlar["AKBNK"] == 2.13
    assert r.pozisyonlar["AKSEN"] == 0.34


def test_parser_talep_satirini_atlar():
    """TPKGY talep/repo satırı hisse sanılmamalı."""
    metin = """
TPKGY - (BORSA TL TERA 01/09/26 0 TRYTALP00036 43,00 38.945.827.397,26 43,000000 31/08/26 78.115,74 38.945.827.397,26 43,000000 38.945.827.397,26 100,00 14,99 14,49
AKBNK TL AKBANK TRAAKBNK91N6 3.639.400,00 66,953631 14/08/26 80100511 71,850000 261.490.890,00 0,13 0,10 0,10
"""
    r = metinden_ayristir(metin, fon="TLY", donem="2026-08")
    assert "TPKGY" not in r.pozisyonlar
    assert r.pozisyonlar["AKBNK"] == 0.10


def test_parser_hmv_grup_toplami_sonrasi():
    """HMV, önceki grubun GRUP TOPLAMI satırından sonra gelir."""
    metin = """
388.088.815,89 388.088.815,89 0,15100,00GRUP TOPLAMI
DİĞER
Y.Fonu Türk
HMV Hedef
Portföy
Yönetimi
A.Ş.
794.386.429,00 14,598409 30/07/26 14,761319 11.726.191.487,74 99,71 4,51TL 4,36
TRYHDFP00276
"""
    r = metinden_ayristir(metin, fon="TLY", donem="2026-08")
    assert r.pozisyonlar["HMV"] == 4.36


def test_pozisyon_farki_onceki_rapor_yoksa_bos():
    yeni = Rapor("PHE", "2026-07", None, {"PASEU": 11.9, "KTLEV": 8.0})
    f = pozisyon_farki(None, yeni)
    assert f["giren"] == []
    assert f["cikan"] == []
    assert f["onceki_donem"] is None


def test_varlik_ayristir_ilk_blok():
    metin = """
A-)Ay Sonu Pay Fiyatı (TL) : 2,201198
a-)Hisse Senedi : 78,83
b-) Hazine Bonosu : 0,00
c-) Devlet Tahvili : 0,00
r-)Repo-Trepo : 5,81
g-) TPP-TPP Borçlanma : 16,37
k-)Mevduat : 1,96
a-)Hisse Senedi : 0,00
"""
    d = varlik_ayristir(metin)
    by = {x["kod"]: x for x in d}
    assert by["a"]["ad"] == "Hisse"
    assert by["a"]["yuzde"] == 78.83
    assert by["r"]["ad"] == "Repo"
    assert by["r"]["yuzde"] == 5.81
    assert by["g"]["ad"] == "Takasbank PP"
    assert by["k"]["yuzde"] == 1.96
    r = metinden_ayristir(metin + "\nOZATD OZATA\n10,00 10,00 10,00\nTREOZAT00023\n", "TLY", "2026-08")
    assert r.hisse_payi() == 78.83
    assert r.pozisyonlar["OZATD"] == 10.0


def test_varlik_ayristir_atlas_dfi():
    metin = """
F. AYLIK ORTALAMA PORTFÖYDEKİ MENKUL KIYMETLER YÜZDESİ
Hisse Senedi : 53,91%
Varant : 0,00%
Katılma Belgesi : 29,85%
Vadeli Mevduat TL : 16,24%
Repo : 0,00%
G. AYLIK ORTALAMA TEDAVÜL ORANI : 10,46%
Hisse Senedi : 0,02%
"""
    d = varlik_ayristir(metin)
    by = {x["kod"]: x for x in d}
    assert by["a"]["yuzde"] == 53.91
    assert by["o"]["ad"] == "Yatırım fonu"
    assert by["o"]["yuzde"] == 29.85
    assert by["k"]["yuzde"] == 16.24
    assert by["a"]["yuzde"] != 0.02


def test_yapikredi_ayni_satir_ve_varlik():
    metin = """
AEFES TRAAEFES91A9 Anadolu Efes 660,360.54 11,780,832.03 0.59
AKBNK TRAAKBNK91N6 Akbank 1,680,149.94 120,718,773.40 6.06
AKENR TRAAKENR91L9 Ak Enerji 0.98 10.28 0.00
Hisse Senedi 92.61%
Takasbank Para Piyasası 4.05%
Yatırım Fonu Katılma Payı 3.34%
"""
    r = metinden_ayristir(metin, fon="YEF", donem="2026-08")
    assert r.pozisyonlar["AEFES"] == 0.59
    assert r.pozisyonlar["AKBNK"] == 6.06
    assert "AKENR" not in r.pozisyonlar
    assert r.hisse_payi() == 92.61


def test_is_portfoy_noktali_varlik():
    metin = """
a-)Hisse Senedi : 94.96
n-)Teminat : 0.03
o-)Yatırım Fonu : 0.40
r-)Repo-Trepo : 4.61
"""
    d = varlik_ayristir(metin)
    by = {x["kod"]: x for x in d}
    assert by["a"]["yuzde"] == 94.96
    assert by["r"]["yuzde"] == 4.61

