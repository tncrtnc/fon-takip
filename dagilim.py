"""dagilimraporu.com genel bakış — KAP yayın tarihi ve TEFAS profil özeti.

Fiyat/getiri TEFAS'tan gelir. Bu uç yalnızca kategoride sıra, risk,
TEFAS işlem durumu ve KAP bildirim linki için kullanılır; yoksa panel
yine çalışır.
"""

from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

import requests

from fon_takip import ONBELLEK
from tefas import bugun

API = "https://api.dagilimraporu.com"
KAP = "https://www.kap.org.tr/tr/Bildirim/{oid}"
ONIZLEME = ONBELLEK / "dagilim.json"
AZAMI_SN = 6 * 3600
BASLIKLAR = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}


def _get(path: str, zaman: int = 20):
    r = requests.get(API + path, headers=BASLIKLAR, timeout=zaman)
    r.raise_for_status()
    return r.json()


def _yayin_iso(ham: str | None) -> str | None:
    if not ham:
        return None
    for fmt in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y"):
        try:
            return dt.datetime.strptime(ham.strip()[:19], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _profil(item: dict) -> dict:
    derece = item.get("kategoriDerece")
    say = item.get("kategoriFonSay")
    durum = (item.get("tefasDurum") or "")
    islem = "işlem görüyor" in durum.lower()
    return {
        "kategori": item.get("fonKategori"),
        "kategori_derece": int(derece) if derece not in (None, "") else None,
        "kategori_sayi": int(say) if say not in (None, "") else None,
        "pazar_payi": item.get("pazarPayi"),
        "risk": item.get("riskDegeri"),
        "tefas_islem": islem,
        "min_alis": item.get("minAlis"),
    }


def _kap(kayit: dict) -> dict:
    oid = kayit.get("disclosureIndex")
    yil = kayit.get("year")
    ay = kayit.get("period")
    donem = f"{yil}-{int(ay):02d}" if yil and ay else None
    return {
        "kap_yayin": _yayin_iso(kayit.get("publishDate")),
        "kap_oid": oid,
        "kap_url": KAP.format(oid=oid) if oid else None,
        "kap_donem": donem,
        "kap_gecikmeli": bool(kayit.get("isLate")),
    }


def cek(izlenen: list[str]) -> dict[str, dict]:
    istenen = {f.upper() for f in izlenen}
    out = {k: {} for k in istenen}
    try:
        snap = _get("/tefas-snapshot?v=periodic-islem-v2")
        items = snap.get("items") or {}
        for kod in istenen:
            if kod in items:
                out[kod].update(_profil(items[kod]))
    except Exception:  # noqa: BLE001
        pass

    bugun_d = bugun()
    for yil, ay in ((bugun_d.year, bugun_d.month), (bugun_d.year if bugun_d.month > 1 else bugun_d.year - 1, bugun_d.month - 1 or 12)):
        try:
            hist = _get(f"/history/{yil}/{ay:02d}?v=2")
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(hist, list):
            continue
        for kayit in hist:
            kod = str(kayit.get("fundCode") or "").upper()
            if kod not in istenen:
                continue
            kap = _kap(kayit)
            eski = out[kod].get("kap_donem")
            if not eski or (kap.get("kap_donem") or "") >= eski:
                out[kod].update(kap)
    return out


def oku(izlenen: list[str], zorla: bool = False) -> dict[str, dict]:
    ONBELLEK.mkdir(exist_ok=True)
    if not zorla and ONIZLEME.exists() and time.time() - ONIZLEME.stat().st_mtime < AZAMI_SN:
        ham = json.loads(ONIZLEME.read_text(encoding="utf-8"))
        if isinstance(ham, dict) and ham:
            return ham
    veri = cek(izlenen)
    if veri:
        ONIZLEME.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    return veri
