"""KAP Pay Alım Satım Bildirimi ayrıştırıcı — ağ yok."""

from kap_islem import KONU, _ilgili_mi, _kayit, _kodlar, _tr_sayi, govde_ayristir

HTML = """
<div class="gwt-Label multi-language-content content-tr">İlgili Şirketler</div>
<div class="gwt-Label">[TATEN]</div>
<div class="gwt-Label multi-language-content content-tr">İlgili Fonlar</div>
<div class="gwt-Label">[THF]</div>
<div class="taxonomy-label-field align-right-important">17/08/2026</div>
<div class="taxonomy-label-field align-right-important">66.000.000</div>
<div class="taxonomy-label-field align-right-important">5.752.311</div>
<div class="taxonomy-label-field align-right-important">60.247.689</div>
<div class="taxonomy-label-field align-right-important">0</div>
<div class="taxonomy-label-field align-right-important">60.247.689</div>
<div class="taxonomy-label-field align-right-important">% 0</div>
<div class="taxonomy-label-field align-right-important">% 0</div>
<div class="taxonomy-label-field align-right-important">% 5,369669</div>
<div class="taxonomy-label-field align-right-important">% 5,369669</div>
"""

GRUP = """
<div class="gwt-Label multi-language-content content-tr">İlgili Şirketler</div>
<div class="gwt-Label">[BIGEN]</div>
<div class="gwt-Label multi-language-content content-tr">İlgili Fonlar</div>
<div class="gwt-Label">[DOH, T3B, TLY, TMV, THF]</div>
<div class="taxonomy-label-field align-right-important">17/08/2026</div>
<div class="taxonomy-label-field align-right-important">15.989.091</div>
<div class="taxonomy-label-field align-right-important">259.133</div>
<div class="taxonomy-label-field align-right-important">15.729.958</div>
<div class="taxonomy-label-field align-right-important">45.955.416</div>
<div class="taxonomy-label-field align-right-important">61.685.374</div>
<div class="taxonomy-label-field align-right-important">% 7,964544</div>
<div class="taxonomy-label-field align-right-important">% 7,964544</div>
<div class="taxonomy-label-field align-right-important">% 10,690706</div>
<div class="taxonomy-label-field align-right-important">% 10,690706</div>
"""


def test_kodlar():
    assert _kodlar("[DOH, T3B, TLY]") == ["DOH", "T3B", "TLY"]
    assert _kodlar("TATEN, THF") == ["TATEN", "THF"]


def test_tr_sayi():
    assert _tr_sayi("% 5,369669") == 5.369669
    assert _tr_sayi("66.000.000") == 66_000_000.0
    assert _tr_sayi("0") == 0.0


def test_govde_taten():
    g = govde_ayristir(HTML)
    assert g["hisse"] == "TATEN"
    assert g["fonlar"] == ["THF"]
    assert g["islem_tarihi"] == "2026-08-17"
    assert g["alim"] == 66_000_000.0
    assert g["onceki"] == 0.0
    assert round(g["sonraki"], 2) == 5.37
    assert round(g["delta"], 2) == 5.37


def test_govde_grup():
    g = govde_ayristir(GRUP)
    assert g["hisse"] == "BIGEN"
    assert g["fonlar"] == ["DOH", "T3B", "TLY", "TMV", "THF"]
    assert round(g["onceki"], 2) == 7.96
    assert round(g["sonraki"], 2) == 10.69


def test_ilgili_mi_sadece_pay_alim_ve_izlenen_fon():
    izlenen = {"TLY", "TMV", "THF", "DOH"}
    assert _ilgili_mi({
        "subject": KONU,
        "disclosureClass": "ODA",
        "relatedStocks": "TATEN, THF",
    }, izlenen)
    assert not _ilgili_mi({
        "subject": KONU,
        "disclosureClass": "ODA",
        "relatedStocks": "KARTN",
    }, izlenen)
    assert not _ilgili_mi({
        "subject": "Özel Durum Açıklaması (Genel)",
        "disclosureClass": "ODA",
        "relatedStocks": "TLY",
    }, izlenen)
    assert not _ilgili_mi({
        "subject": KONU,
        "disclosureClass": "DKB",
        "relatedStocks": "TLY, BIGEN",
    }, izlenen)


def test_kayit_izlenen_fonlari_sizer():
    item = {
        "disclosureIndex": 1652403,
        "publishDate": "18.08.2026 23:49:27",
        "kapTitle": "TERA PORTFÖY YÖNETİMİ A.Ş.",
        "relatedStocks": "BIGEN, DOH, T3B, THF, TLY, TMV",
        "subject": KONU,
    }
    k = _kayit(item, govde_ayristir(GRUP), {"TLY", "TMV", "THF", "DOH", "KHA"})
    assert k["hisse"] == "BIGEN"
    assert k["fonlar"] == ["DOH", "TLY", "TMV", "THF"]
    assert k["url"].endswith("/1652403")
    assert k["yayin"] == "2026-08-18T23:49:27"
    assert round(k["delta"], 2) == 2.73
    assert "alınmış" in k["ozet"]
    assert k["hisse"] in k["ozet"]


def test_ozet_satim_ve_alim():
    from kap_islem import ozet_yaz, _ablatif, _datif
    assert _ablatif("MANAS") == "MANAS'tan"
    assert _datif("MANAS") == "MANAS'a"
    assert _ablatif("ANELE") == "ANELE'den"
    assert ozet_yaz({"hisse": "MANAS", "alim": 0, "satim": 100, "delta": -0.07}) == "MANAS'tan hisse satılmış"
    assert ozet_yaz({"hisse": "PEKGY", "alim": 50, "satim": 10, "delta": 0.32}) == "PEKGY'ye hisse alınmış"
    assert ozet_yaz({"hisse": "ISVEA", "delta": -1.31}) == "ISVEA'dan hisse satılmış"
