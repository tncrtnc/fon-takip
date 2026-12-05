"""
TEFAS tarihsel veri istemcisi.

Fon buyuklugu ve pay fiyatindan cok, TEDAVULDEKI PAY SAYISI onemli:
fiyat dusse bile buyukluk artabilir, ama pay sayisi dususu net cikis demektir.
Kacisi erken yakalamanin en temiz sinyali budur.

TEFAS 2026'da Next.js'e gecti; eski BindHistoryInfo kapatildi.
Yeni endpoint: /api/funds/fonGnlBlgSiraliGetir (JSON, tarih YYYYMMDD).
Tek istekte ~28 gun, dakikada ~6 istek limiti var.
"""

from __future__ import annotations

import datetime as dt
import time
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import requests

IST = ZoneInfo("Europe/Istanbul")

URL = "https://www.tefas.gov.tr/api/funds/fonGnlBlgSiraliGetir"
MAX_GUN = 28

BASLIKLAR = {
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Origin": "https://www.tefas.gov.tr",
    "Referer": "https://www.tefas.gov.tr/tr/fon-verileri",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
}


@dataclass
class GunlukVeri:
    tarih: dt.date
    fiyat: float
    pay_sayisi: float
    kisi_sayisi: int
    buyukluk: float


class TefasHatasi(RuntimeError):
    pass


def _tarih(ham) -> dt.date:
    """TEFAS tarih alani YYYYMMDD, YYYY-MM-DD, dd.mm.yyyy veya epoch-ms olabilir."""
    if isinstance(ham, (int, float)) or (isinstance(ham, str) and ham.isdigit() and len(ham) > 8):
        return dt.datetime.fromtimestamp(int(ham) / 1000, dt.UTC).date()
    s = str(ham).strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s[:10] if fmt != "%Y%m%d" else s[:8], fmt).date()
        except ValueError:
            continue
    raise ValueError(f"tarih anlaşılamadı: {ham!r}")


def _govde(fon: str | None, bas: dt.date, bit: dt.date) -> dict:
    return {
        "fonTipi": "YAT",
        "fonKodu": fon.upper() if fon else None,
        "aramaMetni": None,
        "fonTurKod": None,
        "fonGrubu": None,
        "sfonTurKod": None,
        "fonTurAciklama": None,
        "kurucuKod": None,
        "basTarih": bas.strftime("%Y%m%d"),
        "bitTarih": bit.strftime("%Y%m%d"),
        "basSira": 1,
        "bitSira": 100000,
        "dil": "TR",
        "sFonTurKod": "",
        "fonKod": "",
        "fonGrup": "",
        "fonUnvanTip": "",
    }


def _kayit(k: dict) -> GunlukVeri | None:
    try:
        fiyat = float(k["fiyat"])
        pay_sayisi = float(k.get("tedPaySayisi") or 0)
        # TEFAS bazen henüz oluşmamış gün için fiyat/pay 0 satırı basıyor
        # (PHE/PBR 20.08.2026). Sıfır pay, çıkış sinyalinde −100 yazar.
        if fiyat <= 0 or pay_sayisi <= 0:
            return None
        return GunlukVeri(
            tarih=_tarih(k["tarih"]),
            fiyat=fiyat,
            pay_sayisi=pay_sayisi,
            kisi_sayisi=int(float(k.get("kisiSayisi") or 0)),
            buyukluk=float(k.get("portfoyBuyukluk") or 0),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _istek(fon: str | None, bas: dt.date, bit: dt.date, zaman_asimi: int) -> list[dict]:
    etiket = fon or "YAT"
    son_hata = None
    for deneme in range(5):
        try:
            c = requests.post(URL, json=_govde(fon, bas, bit), headers=BASLIKLAR, timeout=zaman_asimi)
            if c.status_code == 429:
                time.sleep(12 * (deneme + 1))
                continue
            c.raise_for_status()
            data = c.json()
        except Exception as e:  # noqa: BLE001
            son_hata = e
            time.sleep(2 * (deneme + 1))
            continue

        err = data.get("errorMessage")
        if err and "out of bounds" not in err.lower() and "veri bulunamadı" not in err.lower():
            raise TefasHatasi(f"{etiket}: TEFAS API hatası ({err})")
        return data.get("resultList") or []

    raise TefasHatasi(f"{etiket}: TEFAS sorgusu başarısız ({son_hata})")


def bugun() -> dt.date:
    """TEFAS takvimi İstanbul gününe göre kesilir (Acer UTC olsa da)."""
    return dt.datetime.now(IST).date()


def gecmis(fon: str, gun: int = 60, zaman_asimi: int = 20) -> list[GunlukVeri]:
    """Son `gun` gunluk TEFAS verisini tarihe gore artan sirada dondurur."""
    bitis = bugun()
    baslangic = bitis - dt.timedelta(days=gun)

    ham: list[dict] = []
    cur = baslangic
    ilk = True
    while cur <= bitis:
        chunk_bit = min(cur + dt.timedelta(days=MAX_GUN - 1), bitis)
        if not ilk:
            time.sleep(11)  # TEFAS dakikada ~6 istek
        ilk = False
        ham.extend(_istek(fon, cur, chunk_bit, zaman_asimi))
        cur = chunk_bit + dt.timedelta(days=1)

    kayitlar = [g for k in ham if (g := _kayit(k))]
    tekil = {g.tarih: g for g in kayitlar}
    return sorted(tekil.values(), key=lambda x: x.tarih)


def gecmis_cok(fonlar: list[str], gun: int = 60, zaman_asimi: int = 40) -> dict[str, list[GunlukVeri]]:
    """Birden fazla fonu tek TEFAS turunda çeker (28 günlük parçalar)."""
    bitis = bugun()
    baslangic = bitis - dt.timedelta(days=gun)
    istenen = {f.upper() for f in fonlar}

    ham: list[dict] = []
    cur = baslangic
    ilk = True
    while cur <= bitis:
        chunk_bit = min(cur + dt.timedelta(days=MAX_GUN - 1), bitis)
        if not ilk:
            time.sleep(11)
        ilk = False
        ham.extend(_istek(None, cur, chunk_bit, zaman_asimi))
        cur = chunk_bit + dt.timedelta(days=1)

    kova: dict[str, dict[dt.date, GunlukVeri]] = {f: {} for f in istenen}
    for k in ham:
        kod = str(k.get("fonKodu") or "").upper()
        if kod not in kova:
            continue
        g = _kayit(k)
        if g:
            kova[kod][g.tarih] = g

    return {f: sorted(kova[f].values(), key=lambda x: x.tarih) for f in istenen}
