"""Günün özeti — BIST, kur, gram/ons altın. TEFAS'tan bağımsız.

Kaynak: Truncgil (TR piyasa) + Yahoo son işlem (BİST 30, BTC).
"""

from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from fon_takip import ONBELLEK

IST = ZoneInfo("Europe/Istanbul")
ONIZLEME = ONBELLEK / "piyasa.json"
TTL_SN = 60

_YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{sembol}"
_TRUNCGIL_V4 = "https://finans.truncgil.com/v4/today.json"
_TRUNCGIL_V3 = "https://finans.truncgil.com/v3/today.json"

BASLIKLAR = {
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0 (compatible; FonTakip/1.0)",
}


def _sayi(ham) -> float | None:
    if ham is None or ham == "":
        return None
    if isinstance(ham, (int, float)):
        return float(ham)
    try:
        return float(str(ham).strip().replace(",", "."))
    except ValueError:
        return None


def _metin_sayi(ham) -> float | None:
    """48,25 / 6.907,88 / $4.454,79 / 14641.56"""
    if ham is None or ham == "":
        return None
    if isinstance(ham, (int, float)):
        return float(ham)
    s = str(ham).strip().replace("$", "").replace("%", "").replace("+", "").replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    return _sayi(s)


def _fiyat_al(ham) -> float | None:
    v = _metin_sayi(ham)
    return None if not v else v


def _degisim_al(ham) -> float | None:
    if ham is None or ham == "":
        return None
    if isinstance(ham, (int, float)):
        return round(float(ham), 2)
    v = _metin_sayi(ham)
    return None if v is None else round(v, 2)


def _kalem(kod: str, ad: str, fiyat: float | None, degisim: float | None, basamak: int) -> dict:
    return {
        "kod": kod,
        "ad": ad,
        "fiyat": None if fiyat is None else round(fiyat, basamak),
        "degisim": None if degisim is None else round(degisim, 2),
        "basamak": basamak,
    }


def endeks_degisim(last: float | None, kapanis: float | None) -> float | None:
    if last is None or not kapanis:
        return None
    return (last - kapanis) / kapanis * 100.0


def truncgil_yukle(metin: str) -> dict:
    """Truncgil yanıtı bazen kapanış süslü parantezini düşürüyor."""
    s = (metin or "").strip()
    if not s:
        return {}
    for _ in range(4):
        try:
            veri = json.loads(s)
            return veri if isinstance(veri, dict) else {}
        except json.JSONDecodeError:
            s += "}"
    return {}


def spark_son(paket: dict, sembol: str) -> tuple[float | None, float | None]:
    """Yahoo spark: son kapanış/anlık ve önceki kapanıştan yüzde."""
    v = paket.get(sembol) if isinstance(paket, dict) else None
    if not isinstance(v, dict):
        return None, None
    kapanislar = v.get("close") or []
    last = next((x for x in reversed(kapanislar) if x is not None), None)
    last = _sayi(last)
    prev = _sayi(v.get("previousClose")) or _sayi(v.get("chartPreviousClose"))
    return last, endeks_degisim(last, prev)


def _yahoo_chart(oturum: requests.Session, sembol: str) -> tuple[float | None, float | None]:
    """Son işlem + günlük yüzde. Günlük spark kapanışından daha güncel."""
    try:
        r = oturum.get(
            _YAHOO_CHART.format(sembol=sembol),
            params={"interval": "1d", "range": "5d"},
            headers=BASLIKLAR,
            timeout=8,
        )
        r.raise_for_status()
        sonuc = ((r.json() or {}).get("chart") or {}).get("result") or []
        if not sonuc:
            return None, None
        meta = sonuc[0].get("meta") or {}
        last = _fiyat_al(meta.get("regularMarketPrice"))
        chg = _degisim_al(meta.get("regularMarketChangePercent"))
        if chg is None:
            prev = _fiyat_al(meta.get("chartPreviousClose") or meta.get("previousClose"))
            chg = None if endeks_degisim(last, prev) is None else round(endeks_degisim(last, prev), 2)
        return last, chg
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return None, None


def _json_al(oturum: requests.Session, url: str) -> dict:
    try:
        r = oturum.get(url, headers=BASLIKLAR, timeout=8)
        r.raise_for_status()
        if "v3" in url:
            veri = truncgil_yukle(r.text)
        else:
            ham = r.json()
            veri = ham if isinstance(ham, dict) else {}
        return veri
    except (requests.RequestException, ValueError):
        return {}


def _trunc_al(d: dict, kod: str) -> tuple[float | None, float | None]:
    k = d.get(kod)
    if not isinstance(k, dict):
        return None, None
    fiyat = _fiyat_al(k.get("Selling")) or _fiyat_al(k.get("Buying"))
    return fiyat, _degisim_al(k.get("Change"))


def _cek() -> dict:
    zaman = dt.datetime.now(IST)
    v4: dict = {}
    v3: dict = {}
    with requests.Session() as oturum:
        v4 = _json_al(oturum, _TRUNCGIL_V4)
        xu100, xu100_d = _trunc_al(v4, "XU100")
        xu030, xu030_d = _yahoo_chart(oturum, "XU030.IS")
        usd, usd_d = _trunc_al(v4, "USD")
        eur, eur_d = _trunc_al(v4, "EUR")
        gra, gra_d = _trunc_al(v4, "GRA")
        btc, btc_d = _yahoo_chart(oturum, "BTC-USD")
        if xu100 is None:
            xu100, xu100_d = _yahoo_chart(oturum, "XU100.IS")
        if usd is None or eur is None or gra is None:
            v3 = _json_al(oturum, _TRUNCGIL_V3)
        if usd is None:
            usd, usd_d = _trunc_al(v3, "USD")
        if eur is None:
            eur, eur_d = _trunc_al(v3, "EUR")
        if gra is None:
            gra, gra_d = _trunc_al(v3, "gram-altin")

    return {
        "guncelleme": zaman.isoformat(timespec="seconds"),
        "kalemler": [
            _kalem("XU100", "BİST 100", xu100, xu100_d, 2),
            _kalem("XU030", "BİST 30", xu030, xu030_d, 2),
            _kalem("USD", "Dolar", usd, usd_d, 4),
            _kalem("EUR", "Euro", eur, eur_d, 4),
            _kalem("GRA", "Gram altın", gra, gra_d, 2),
            _kalem("BTC", "BTC/Dolar", btc, btc_d, 0),
        ],
    }


def _dolu(veri: dict) -> bool:
    return any((k.get("fiyat") is not None) for k in (veri.get("kalemler") or []))


def oku(zorla: bool = False) -> dict:
    """Kısa ömürlü disk önbelleği. Ağ hatasında boş/eski veri döner, panel düşmez."""
    ONBELLEK.mkdir(exist_ok=True)
    if not zorla and ONIZLEME.exists():
        yas = time.time() - ONIZLEME.stat().st_mtime
        if yas < TTL_SN:
            try:
                eski = json.loads(ONIZLEME.read_text(encoding="utf-8"))
                if _dolu(eski):
                    return eski
            except (OSError, json.JSONDecodeError):
                pass
    try:
        veri = _cek()
        if _dolu(veri):
            ONIZLEME.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
        elif ONIZLEME.exists():
            try:
                eski = json.loads(ONIZLEME.read_text(encoding="utf-8"))
                if _dolu(eski):
                    return eski
            except (OSError, json.JSONDecodeError):
                pass
        return veri
    except Exception:  # noqa: BLE001
        if ONIZLEME.exists():
            try:
                return json.loads(ONIZLEME.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
        return {"guncelleme": None, "kalemler": []}
