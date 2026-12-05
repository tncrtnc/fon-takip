"""
KAP aylik portfoy dagilim raporlarindan hisse bazli agirliklari cikarir.

Rapor PDF'inin III-FON PORTFOY DEGERI TABLOSU bolumunde her hisse satiri
su sekilde biter:

    ... <TOPLAM DEGER> <GRUP %> <FPD %> <FTD %>
    <ISIN KODU>

Bizi ilgilendiren SON yuzde, yani FTD (Fon Toplam Degeri'ne gore) orani.
TEFAS/Fintables ve fon bultenlerinde gosterilen agirlik budur.

Ayni hisse birden fazla satirda gorunebilir (farkli alis tarihleri,
duzeltme satirlari, negatif satirlar). Bu yuzden ticker bazinda toplanir.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# ISIN: TR + 10 alfanumerik (TREOZAT00023, TRAASELS91H2 ...)
# KAP PDF bazen yüzde ile ISIN'i yapıştırır: "0,10TRAAKBNK91N6"
ISIN = re.compile(r"(?:\b|(?<=\d))TR[A-Z0-9]{10}\b")

# Satir sonundaki uc yuzde: GRUP, FPD, FTD.
# Bazı satırlarda FPD ile FTD arasına "TL 80100511" girer: "0,13 0,10 TL 80100511 0,10"
UC_YUZDE = re.compile(
    r"(-?\d{1,3}(?:\.\d{3})*,\d{2})\s+"
    r"(-?\d{1,3}(?:\.\d{3})*,\d{2})"
    r"(?:\s+TL(?:\s+\d+)?\s+|\s+)"
    r"(-?\d{1,3}(?:\.\d{3})*,\d{2})\s*$"
)

# Atlas/DFI tarzi ozet satir: "IEYHO ... 41,32%" / "ABG ... 22,96%" (3-6 harf)
SATIR_FTD = re.compile(
    r"^([A-Z][A-Z0-9]{2,5})\s+.+\s(-?\d{1,3}(?:\.\d{3})*,\d{2})%\s*$"
)

# pdfplumber: ticker, ISIN ve FTD aynı satırda. ISIN-split yüzdeleri koparır.
# Hisse: "AKBNK TL AKBANK TRAAKBNK91N6 … 0,13 0,10 0,10"
# Fon/talep ISIN'i TRY… ile başlar; repo satırı "TPKGY - (BORSA" — ikisi de dışarıda.
KAP_AYNI_SATIR = re.compile(
    r"^([A-Z][A-Z0-9]{2,5})\s+TL\s+.+\bTR(?!Y)[A-Z0-9]{10}\b.+"
    r"(-?\d{1,3}(?:\.\d{3})*,\d{2})\s+"
    r"(-?\d{1,3}(?:\.\d{3})*,\d{2})\s+"
    r"(-?\d{1,3}(?:\.\d{3})*,\d{2})\s*$"
)

# Yapı Kredi: "AEFES TRAAEFES91A9 Anadolu Efes 660,360.54 11,780,832.03 0.59"
YAPIKREDI_SATIR = re.compile(
    r"^([A-Z][A-Z0-9]{2,5})\s+TR[A-Z0-9]{10}\s+.+\s(\d+\.\d{2})\s*$"
)

# İş Portföy: "a-)Hisse Senedi : 94.96" (nokta ondalık)
VARLIK_NOKTA = re.compile(
    r"^([a-z])-\)\s*(.+?)\s*:\s*(-?\d+\.\d{2})\s*$"
)

# Yapı Kredi özet: "Hisse Senedi 92.61%"
VARLIK_YUZDE_NOKTA = re.compile(
    r"^([A-Za-zÇĞİÖŞÜçğıöşü ]+?)\s+(-?\d+\.\d{2})%\s*$"
)

# Satir basindaki hisse kodu: "OZATD OZATA" / "ASELS ASELSAN".
# En az 4 karakter: "ERI A.Ş." (TÜPRAŞ unvan kırığı) ticker değildir.
TICKER_SATIRI = re.compile(r"^\s*([A-Z][A-Z0-9]{2,5})\s+[A-ZÇĞİÖŞÜ]")

# Tablo basliklarinda ve dipnotlarda gecen, ticker sanilabilecek kelimeler
TICKER_DEGIL = {
    "TL", "USD", "EUR", "ISIN", "KODU", "GRUP", "TOPLAM", "FPD", "FTD",
    "GORE", "REPO", "VIOP", "TUREV", "NET", "VADE", "BORSA", "TARIH",
    "SAYISI", "ORANI", "DEGER", "TUTARI", "CINSI", "KURUM", "NOMINAL",
    "FAIZ", "ODEME", "GUNLUK", "BRDEGER", "SATIN", "ALIS", "BIRIM",
    "FIYATI", "TEMINAT", "DONUS", "MENKUL", "KIYMET", "IHRACCI",
    "SOZLESM", "ISKONTO", "KALAN", "GUN", "HISSE", "SENETLERI", "AS",
    "ERI", "LERI", "RAFINERIL", "HIZMETLE", "TOPLAMI", "SERTIFIKA",
    # "KISA VADELİ" / "VADEYE KADAR ELDE TUTULACAK" — mevduat satiri, hisse degil
    "KISA", "VADEYE", "VADELI",
    "SWAP", "BYF", "FON", "FONLAR",
}

TOPLAM_DEGER = re.compile(
    r"D-\)Toplam De[gğ]er.*?(\d{1,3}(?:\.\d{3})*,\d{2})", re.S
)

# KAP I-FON BİLGİLERİ: "a-) Hisse Senedi : 78,83"
VARLIK_SATIRI = re.compile(
    r"^([a-z])-\)\s*(.+?)\s*:\s*(-?\d{1,3}(?:\.\d{3})*,\d{2})\s*$"
)

# Atlas/DFI: "Hisse Senedi : 53,91%" — harf kodu yok.
VARLIK_ATLAS = re.compile(
    r"^(.+?)\s*:\s*(-?\d{1,3}(?:\.\d{3})*,\d{2})%\s*$"
)

ATLAS_MAP = {
    "hisse senedi": ("a", "Hisse"),
    "varant": ("i", "Varant"),
    "devlet tahvili": ("c", "Devlet tahvili"),
    "ozel sektor tahvili": ("d", "Özel sektör tahvili"),
    "finansman bonosu": ("f", "Finansman bonosu"),
    "finansman bonusu": ("f", "Finansman bonosu"),
    "banka bonosu": ("f", "Finansman bonosu"),
    "hazine bonosu": ("b", "Hazine bonosu"),
    "devlet tahvili repo": ("r", "Repo"),
    "hazine bonosu repo": ("r", "Repo"),
    "kuponlar repo": ("r", "Repo"),
    "repo": ("r", "Repo"),
    "kira sertifikalari": ("e", "Kira sertifikası"),
    "katilma hesabi": ("l", "Katılım hesabı"),
    "katilma belgesi": ("o", "Yatırım fonu"),
    "yatirim fonu katilma payi": ("o", "Yatırım fonu"),
    "yatirim fonu": ("o", "Yatırım fonu"),
    "takasbank para piyasasi": ("g", "Takasbank PP"),
    "kiymetli madenler": ("j", "Değerli maden"),
    "viop nakit teminat islemleri": ("n", "Teminat"),
    "viop": ("h", "Opsiyon"),
    "opsiyon": ("h", "Opsiyon"),
    "vadeli mevduat tl": ("k", "Mevduat"),
    "vadeli mevduat doviz": ("k", "Mevduat"),
    "yabanci hisse senetleri": ("a", "Hisse"),
}


def _norm_ad(s: str) -> str:
    # İ.casefold() → i + combining dot (U+0307); strip before matching.
    s = (s or "").replace("İ", "i").replace("I", "i").strip().casefold()
    s = s.replace("\u0307", "")
    for a, b in (
        ("ı", "i"), ("î", "i"), ("â", "a"), ("ş", "s"), ("ğ", "g"),
        ("ü", "u"), ("ö", "o"), ("ç", "c"),
    ):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s)

VARLIK_AD = {
    "Hisse Senedi": "Hisse",
    "Hazine Bonosu": "Hazine bonosu",
    "Devlet Tahvili": "Devlet tahvili",
    "Özel Sektör Tahvili": "Özel sektör tahvili",
    "Kira Sertifikaları": "Kira sertifikası",
    "Finansman Bonusu": "Finansman bonosu",
    "TPP-TPP Borçlanma": "Takasbank PP",
    "Opsiyon": "Opsiyon",
    "Varant": "Varant",
    "Değerli Maden": "Değerli maden",
    "Mevduat": "Mevduat",
    "Katilim Hesabı": "Katılım hesabı",
    "Katılım Hesabı": "Katılım hesabı",
    "Diğer": "Diğer",
    "Teminat": "Teminat",
    "Yatırım Fonu": "Yatırım fonu",
    "Borsa Yatırım Fonu": "BYF",
    "Repo-Trepo": "Repo",
    "Taahhütlü Alış-Satış İşlemleri": "Taahhütlü işlem",
}


@dataclass(frozen=True)
class Pozisyon:
    ticker: str
    agirlik: float  # fon toplam degerine gore %


@dataclass
class Rapor:
    fon: str
    donem: str  # "2026-07"
    toplam_deger: float | None
    pozisyonlar: dict[str, float]
    dagilim: list[dict] | None = None

    @property
    def hisse_toplami(self) -> float:
        return round(sum(self.pozisyonlar.values()), 2)

    def en_buyukler(self, n: int | None = 10) -> list[Pozisyon]:
        sirali = sorted(self.pozisyonlar.items(), key=lambda kv: -kv[1])
        if n is not None:
            sirali = sirali[:n]
        return [Pozisyon(t, a) for t, a in sirali]

    def kume_agirligi(self, tickerlar: list[str]) -> float:
        return round(sum(self.pozisyonlar.get(t, 0.0) for t in tickerlar), 2)

    def hisse_payi(self) -> float | None:
        """KAP a-) Hisse Senedi. Parser sapmasını (repo teminatı ticker) ayıklar."""
        for k in self.dagilim or []:
            if k.get("kod") == "a":
                try:
                    return float(k.get("yuzde") or 0)
                except (TypeError, ValueError):
                    return None
        return None


def _sayi(s: str) -> float:
    """'1.234,56' -> 1234.56"""
    return float(s.replace(".", "").replace(",", "."))


def varlik_ayristir(metin: str) -> list[dict]:
    """KAP varlık sınıfı özeti (hisse / repo / tahvil / mevduat)."""
    return (
        _varlik_harf(metin)
        or _varlik_harf_nokta(metin)
        or _varlik_atlas(metin)
        or _varlik_yuzde_nokta(metin)
    )


def _varlik_harf(metin: str) -> list[dict]:
    """TEFAS/KAP standart: a-) Hisse Senedi : 78,83 — ilk blok."""
    gorulen: set[str] = set()
    out: list[dict] = []
    for satir in (metin or "").splitlines():
        m = VARLIK_SATIRI.match(satir.strip())
        if not m:
            continue
        harf = m.group(1)
        if harf in gorulen:
            continue
        gorulen.add(harf)
        ham_ad = re.sub(r"\s+", " ", m.group(2)).strip()
        out.append({
            "kod": harf,
            "ad": VARLIK_AD.get(ham_ad, ham_ad),
            "yuzde": round(_sayi(m.group(3)), 2),
        })
    return out


def _varlik_harf_nokta(metin: str) -> list[dict]:
    """İş Portföy: a-)Hisse Senedi : 94.96"""
    gorulen: set[str] = set()
    out: list[dict] = []
    for satir in (metin or "").splitlines():
        m = VARLIK_NOKTA.match(satir.strip())
        if not m:
            continue
        harf = m.group(1)
        if harf in gorulen:
            continue
        gorulen.add(harf)
        ham_ad = re.sub(r"\s+", " ", m.group(2)).strip()
        out.append({
            "kod": harf,
            "ad": VARLIK_AD.get(ham_ad, ham_ad),
            "yuzde": round(float(m.group(3)), 2),
        })
    return out


def _varlik_yuzde_nokta(metin: str) -> list[dict]:
    """Yapı Kredi: 'Hisse Senedi 92.61%' — harf kodu ve iki nokta yok."""
    toplanan: dict[str, dict] = {}
    for satir in (metin or "").splitlines():
        m = VARLIK_YUZDE_NOKTA.match(satir.strip())
        if not m:
            continue
        mapped = ATLAS_MAP.get(_norm_ad(m.group(1)))
        if not mapped:
            continue
        kod, ad = mapped
        yuzde = round(float(m.group(2)), 2)
        if kod in toplanan:
            toplanan[kod]["yuzde"] = round(toplanan[kod]["yuzde"] + yuzde, 2)
        else:
            toplanan[kod] = {"kod": kod, "ad": ad, "yuzde": yuzde}
    return list(toplanan.values())


def _varlik_atlas(metin: str) -> list[dict]:
    """Atlas bülteni: 'Hisse Senedi : 53,91%' aylık ortalama menkul kıymet yüzdesi."""
    toplanan: dict[str, dict] = {}
    basla = False
    for satir in (metin or "").splitlines():
        u = satir.strip()
        if "aylik ortalama portfoydeki menkul" in _norm_ad(u):
            basla = True
            continue
        if not basla:
            continue
        if re.match(r"^[GHI]\.\s", u) or u.startswith("3- "):
            break
        m = VARLIK_ATLAS.match(u)
        if not m:
            continue
        mapped = ATLAS_MAP.get(_norm_ad(m.group(1)))
        if not mapped:
            continue
        kod, ad = mapped
        yuzde = round(_sayi(m.group(2)), 2)
        if kod in toplanan:
            toplanan[kod]["yuzde"] = round(toplanan[kod]["yuzde"] + yuzde, 2)
        else:
            toplanan[kod] = {"kod": kod, "ad": ad, "yuzde": yuzde}
    return list(toplanan.values())


def _ticker_bul(satirlar: list[str], sayi_satiri: int) -> str | None:
    """
    Yuzdeleri iceren satirdan geriye dogru tarayarak hisse kodunu bulur.

    Ileriye degil geriye tarariz: bir blogun basinda sayfa basligi
    ("Temmuz-2026", "THF-TERA PORTFOY ...") veya tablo basligi olabilir ve
    bunlar yanlislikla ticker sanilir. Sayi satirina en yakin ticker
    satiri her zaman dogru olandir.
    """
    for i in range(sayi_satiri, -1, -1):
        m = TICKER_SATIRI.match(satirlar[i])
        if not m:
            continue
        aday = m.group(1)
        if aday in TICKER_DEGIL:
            continue
        # "ERI A.Ş." — unvan satır kırığı, hisse kodu değil.
        gerisi = satirlar[i][len(aday):].strip()
        if re.match(r"^A\.Ş", gerisi, re.I):
            continue
        return aday
    return None


def _kap_metin_duzelt(metin: str) -> str:
    """PDF yapıştırmalarını ayır: '4,51TL' ve '0,10TRAAKBNK91N6'."""
    metin = re.sub(r"(,\d{2})TL\b", r"\1 TL", metin)
    return re.sub(r"(?<=\d)(TR[A-Z0-9]{10})\b", r" \1", metin)


def metinden_ayristir(metin: str, fon: str, donem: str) -> Rapor:
    """
    Duz metne cevrilmis KAP raporundan pozisyonlari cikarir.

    Yaklasim: metni ISIN kodlarindan bolerek "kayit" bloklarina ayiririz.
    Her blok bir portfoy satirina karsilik gelir ve blogun sonunda
    GRUP/FPD/FTD yuzdeleri yer alir.
    """
    pozisyonlar: dict[str, float] = {}
    metin = _kap_metin_duzelt(metin)

    parcalar = ISIN.split(metin)
    # Son parca ISIN ile bitmiyor, onu atiyoruz.
    for blok in parcalar[:-1]:
        blok = blok.strip()
        if not blok:
            continue

        # Blogun son satirinda yuzdeler olmali
        satirlar = [s.strip() for s in blok.splitlines() if s.strip()]
        if not satirlar:
            continue
        # Onceki kaydın GRUP TOPLAMI özeti aynı ISIN bloğuna sızabiliyor (HMV).
        kes = 0
        for i, s in enumerate(satirlar):
            if "GRUP TOPLAMI" in s.upper().replace("İ", "I"):
                kes = i + 1
        if kes:
            satirlar = satirlar[kes:]
            if not satirlar:
                continue

        m = None
        sayi_satiri = -1
        for i in range(len(satirlar) - 1, -1, -1):
            m = UC_YUZDE.search(satirlar[i])
            if m:
                sayi_satiri = i
                break
        if not m:
            continue

        ftd = _sayi(m.group(3))

        ticker = _ticker_bul(satirlar, sayi_satiri)
        if not ticker:
            continue

        pozisyonlar[ticker] = round(pozisyonlar.get(ticker, 0.0) + ftd, 4)

    ayni: dict[str, float] = {}
    for satir in metin.splitlines():
        m = KAP_AYNI_SATIR.match(satir.strip())
        if not m:
            continue
        ticker = m.group(1)
        if ticker in TICKER_DEGIL or ticker in pozisyonlar:
            continue
        ayni[ticker] = round(ayni.get(ticker, 0.0) + _sayi(m.group(4)), 4)
    pozisyonlar.update(ayni)

    yk: dict[str, float] = {}
    for satir in metin.splitlines():
        m = YAPIKREDI_SATIR.match(satir.strip())
        if not m:
            continue
        ticker = m.group(1)
        if ticker in TICKER_DEGIL or ticker in pozisyonlar:
            continue
        ag = float(m.group(2))
        if ag < 0.005 or ag > 40:
            continue
        yk[ticker] = round(yk.get(ticker, 0.0) + ag, 4)
    pozisyonlar.update(yk)

    for satir in metin.splitlines():
        m = SATIR_FTD.match(satir.strip())
        if not m:
            continue
        ticker = m.group(1)
        if ticker in TICKER_DEGIL or ticker in pozisyonlar:
            continue
        pozisyonlar[ticker] = round(_sayi(m.group(2)), 4)

    # Sifira yuvarlanan (tamamen kapatilmis) pozisyonlari at
    pozisyonlar = {t: round(a, 2) for t, a in pozisyonlar.items() if abs(a) >= 0.005}

    td = TOPLAM_DEGER.search(metin)
    toplam = _sayi(td.group(1)) if td else None

    return Rapor(
        fon=fon,
        donem=donem,
        toplam_deger=toplam,
        pozisyonlar=pozisyonlar,
        dagilim=varlik_ayristir(metin),
    )


def pdf_metni(yol: Path) -> str:
    """PDF -> duz metin. pdfplumber varsa onu, yoksa pypdf'i kullanir.

    Her sayfadan sonra sayfa onbellegi bosaltilir: DFI raporu 457 sayfa ve
    bosaltilmazsa tek ayristirma islemi ~2,6 GB RSS tutuyor.
    """
    try:
        import pdfplumber
    except ImportError:
        from pypdf import PdfReader

        return "\n".join((s.extract_text() or "") for s in PdfReader(yol).pages)

    parcalar = []
    with pdfplumber.open(yol) as pdf:
        for sayfa in pdf.pages:
            parcalar.append(sayfa.extract_text() or "")
            sayfa.flush_cache()
            try:
                sayfa.get_textmap.cache_clear()
            except AttributeError:
                pass
    return "\n".join(parcalar)


def pdften_ayristir(yol: Path, fon: str, donem: str) -> Rapor:
    return metinden_ayristir(pdf_metni(yol), fon=fon, donem=donem)


# Nakit / repo / fon-içi kalemler hisse hareketi sayılmaz.
HAREKET_ATLA = {
    "REPO", "VIOP", "NAKIT", "MEVDUAT", "USD", "EUR", "TL", "BYF", "FON",
    "HMV", "PKV", "VADEYE",
}


def donem_geri(donem: str, ay_sayisi: int = 1) -> tuple[int, int]:
    yil, ay = map(int, donem.split("-"))
    ay -= ay_sayisi
    while ay <= 0:
        ay += 12
        yil -= 1
    return yil, ay


def pozisyon_farki(
    eski: Rapor | None,
    yeni: Rapor,
    min_agirlik: float = 0.2,
    min_delta: float = 0.4,
) -> dict:
    """İki KAP dönemi arasındaki giren / çıkan / ağırlığı değişen hisseler."""
    bos = {
        "onceki_donem": eski.donem if eski else None,
        "donem": yeni.donem,
        "giren": [],
        "cikan": [],
        "artan": [],
        "azalan": [],
    }
    if eski is None:
        return bos
    eski_p = {t: a for t, a in eski.pozisyonlar.items() if t not in HAREKET_ATLA}
    yeni_p = {t: a for t, a in yeni.pozisyonlar.items() if t not in HAREKET_ATLA}

    giren = [
        {"ticker": t, "agirlik": a}
        for t, a in yeni_p.items()
        if t not in eski_p and a >= min_agirlik
    ]
    cikan = [
        {"ticker": t, "agirlik": a}
        for t, a in eski_p.items()
        if t not in yeni_p and a >= min_agirlik
    ]
    degisen = []
    for t, a in yeni_p.items():
        if t not in eski_p:
            continue
        delta = round(a - eski_p[t], 2)
        if abs(delta) >= min_delta:
            degisen.append({"ticker": t, "eski": eski_p[t], "yeni": a, "delta": delta})

    giren.sort(key=lambda x: -x["agirlik"])
    cikan.sort(key=lambda x: -x["agirlik"])
    degisen.sort(key=lambda x: -abs(x["delta"]))
    return {
        "onceki_donem": eski.donem if eski else None,
        "donem": yeni.donem,
        "giren": giren[:12],
        "cikan": cikan[:12],
        "artan": [x for x in degisen if x["delta"] > 0][:8],
        "azalan": [x for x in degisen if x["delta"] < 0][:8],
    }
