"""
SPK haftalik bulten taraycisi.

SPK bultenleri spk.gov.tr/data/... altinda PDF olarak yayimlanir ve
bulten listesi HTML sayfasindan linklenir. Yeni bulten ciktiginda indirip
icinde takip listemizdeki kelimeler (hisse kodlari, fon kodlari, kurucu
unvanlari) geciyor mu diye bakariz.

Ilgili maddeler genelde su basliklar altinda olur:
  - gecici islem yasagi
  - idari para cezasi
  - suc duyurusu
  - Yatirim Fonlarina Iliskin Rehber degisikligi
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

import requests

BULTEN_LISTESI = "https://spk.gov.tr/bultenler/haftalik-bultenler"
PDF_LINK = re.compile(r'href="(/data/[^"]+\.pdf)"', re.I)

BASLIKLAR = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}

# Bulten icinde bu ifadelerden biri gecerse madde "onemli" sayilir
AGIR_IFADELER = [
    "geçici işlem yasağı",
    "idari para cezası",
    "suç duyurusu",
    "yapay piyasa",
    "bilgi suistimali",
    "piyasa dolandırıcılığı",
    "yatırım fonlarına ilişkin rehber",
    "yoğunlaşma",
    "ilişkili taraf",
]


@dataclass
class BultenBulgusu:
    url: str
    eslesen_terimler: list[str]
    agir_ifadeler: list[str]
    alintilar: list[str]


def son_bulten_linkleri(adet: int = 3, zaman_asimi: int = 20) -> list[str]:
    c = requests.get(BULTEN_LISTESI, headers=BASLIKLAR, timeout=zaman_asimi)
    c.raise_for_status()
    linkler, gorulen = [], set()
    for yol in PDF_LINK.findall(c.text):
        tam = "https://spk.gov.tr" + yol
        if tam not in gorulen:
            gorulen.add(tam)
            linkler.append(tam)
        if len(linkler) >= adet:
            break
    return linkler


def _pdf_metni(icerik: bytes) -> str:
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(icerik)) as pdf:
            return "\n".join((s.extract_text() or "") for s in pdf.pages)
    except ImportError:
        from pypdf import PdfReader

        return "\n".join((s.extract_text() or "") for s in PdfReader(io.BytesIO(icerik)).pages)


def bulteni_tara(url: str, terimler: list[str], zaman_asimi: int = 40) -> BultenBulgusu | None:
    """Bultende takip terimlerinden biri geciyorsa bulgu dondurur."""
    c = requests.get(url, headers=BASLIKLAR, timeout=zaman_asimi)
    c.raise_for_status()
    metin = _pdf_metni(c.content)
    kucuk = metin.lower()

    eslesenler = [t for t in terimler if re.search(rf"\b{re.escape(t)}\b", metin)]
    if not eslesenler:
        return None

    agir = [i for i in AGIR_IFADELER if i in kucuk]

    # Eslesen terimin gectigi cumleyi baglamiyla birlikte al
    alintilar = []
    for terim in eslesenler[:5]:
        for m in re.finditer(rf"\b{re.escape(terim)}\b", metin):
            bas = max(0, m.start() - 180)
            son = min(len(metin), m.end() + 180)
            alintilar.append(" ".join(metin[bas:son].split()))
            break

    return BultenBulgusu(url=url, eslesen_terimler=eslesenler, agir_ifadeler=agir, alintilar=alintilar)
