"""KAP Pay Alım Satım Bildirimi — şirket sermayesindeki pay.

Aylık portföy dağılım PDF'inden ayrıdır. Oranlar fon NAV ağırlığı değil,
ilgili şirketin sermayesindeki (çoğu zaman kurucuya ait fonların toplam)
paydır. https://www.kap.org.tr/tr
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path

import requests

from fon_takip import ONBELLEK

LISTE = "https://www.kap.org.tr/tr/api/disclosure/members/byCriteria"
DETAY = "https://www.kap.org.tr/tr/api/notification/attachment-detail/{oid}"
URL = "https://www.kap.org.tr/tr/Bildirim/{oid}"
KONU = "Pay Alım Satım Bildirimi"
GUN = 14
AZAMI_SN = 20 * 60
ONIZLEME = ONBELLEK / "kap_islem.json"
BASLIKLAR = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Origin": "https://www.kap.org.tr",
    "Referer": "https://www.kap.org.tr/tr/",
}


def _kodlar(ham: str | None) -> list[str]:
    if not ham:
        return []
    ham = ham.strip()
    if ham.startswith("[") and ham.endswith("]"):
        ham = ham[1:-1]
    out = []
    for p in ham.replace(";", ",").split(","):
        k = p.strip().upper()
        if k:
            out.append(k)
    return out


def _tr_sayi(ham: str | None) -> float | None:
    s = (ham or "").strip().replace("%", "").replace("\xa0", " ").replace(" ", "")
    if not s or s == "-":
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        parca = s.split(".")
        if len(parca) > 1 and all(len(p) == 3 for p in parca[1:]):
            s = "".join(parca)
    try:
        return float(s)
    except ValueError:
        return None


def _tarih(ham: str | None) -> str | None:
    if not ham:
        return None
    ham = ham.strip()
    for fmt, n in (("%d.%m.%Y %H:%M:%S", 19), ("%Y.%m.%d %H:%M:%S", 19),
                   ("%d/%m/%Y", 10), ("%d.%m.%Y", 10), ("%Y-%m-%d", 10)):
        try:
            d = dt.datetime.strptime(ham[:n], fmt)
        except ValueError:
            continue
        if "%H" in fmt:
            return d.isoformat(timespec="seconds")
        return d.date().isoformat()
    return None


_KALIN = "aıouAIOU"
_INCE = "eiöüEİÖÜi"
_SERT = "çkptfsşhÇKPTFSŞH"


def _kalin_mi(ad: str) -> bool:
    for ch in reversed(ad or ""):
        if ch in _KALIN:
            return True
        if ch in _INCE or ch in "Iİ":
            return False
    return True


def _ablatif(ad: str) -> str:
    """MANAS'tan, ANELE'den."""
    kalin = _kalin_mi(ad)
    sert = bool(ad) and ad[-1] in _SERT
    ek = ("tan" if kalin else "ten") if sert else ("dan" if kalin else "den")
    return f"{ad}'{ek}"


def _datif(ad: str) -> str:
    """MANAS'a, ANELE'ye, PEKGY'ye."""
    kalin = _kalin_mi(ad)
    if ad[-1:] in "yY":
        return f"{ad}'{'ya' if kalin else 'ye'}"
    unlu = bool(ad) and ad[-1] in (_KALIN + _INCE + "Iİ")
    if unlu:
        ek = "ya" if kalin else "ye"
    else:
        ek = "a" if kalin else "e"
    return f"{ad}'{ek}"


def ozet_yaz(b: dict) -> str:
    """Kısa Türkçe özet: 'MANAS'tan hisse satılmış'."""
    hisse = (b.get("hisse") or "Hisse").strip()
    alim = b.get("alim") or 0
    satim = b.get("satim") or 0
    delta = b.get("delta")
    yon = None
    if alim or satim:
        if satim > alim:
            yon = "satim"
        elif alim > satim:
            yon = "alim"
    if yon is None and delta is not None:
        if delta < 0:
            yon = "satim"
        elif delta > 0:
            yon = "alim"
    if yon == "satim":
        return f"{_ablatif(hisse)} hisse satılmış"
    if yon == "alim":
        return f"{_datif(hisse)} hisse alınmış"
    return f"{hisse} pay alım satım bildirimi"


def _ozetle(bildirimler: list) -> list:
    out = []
    for b in bildirimler:
        if not isinstance(b, dict):
            continue
        if not b.get("ozet"):
            b = {**b, "ozet": ozet_yaz(b)}
        out.append(b)
    return out


def _parantez(html: str, baslik: str) -> list[str]:
    m = re.search(
        rf"{re.escape(baslik)}.*?<div class=\"gwt-Label\">\[([^\]]+)\]",
        html,
        re.S,
    )
    return _kodlar(m.group(1)) if m else []


def govde_ayristir(html: str) -> dict:
    """KAP bildirim gövdesindeki işlem tablosunu okur."""
    hisseler = _parantez(html, "İlgili Şirketler")
    fonlar = _parantez(html, "İlgili Fonlar")
    alanlar = re.findall(r'align-right-important">([^<]+)', html)
    parca = alanlar[:10]
    tarih = _tarih(parca[0]) if parca else None
    alim = _tr_sayi(parca[1]) if len(parca) > 1 else None
    satim = _tr_sayi(parca[2]) if len(parca) > 2 else None
    net = _tr_sayi(parca[3]) if len(parca) > 3 else None
    onceki = _tr_sayi(parca[6]) if len(parca) > 6 else None
    sonraki = _tr_sayi(parca[8]) if len(parca) > 8 else None
    delta = None
    if onceki is not None and sonraki is not None:
        delta = round(sonraki - onceki, 6)
    return {
        "hisse": hisseler[0] if hisseler else None,
        "fonlar": fonlar,
        "islem_tarihi": tarih,
        "alim": alim,
        "satim": satim,
        "net": net,
        "onceki": onceki,
        "sonraki": sonraki,
        "delta": delta,
    }


def _ilgili_mi(item: dict, izlenen: set[str]) -> bool:
    if (item.get("subject") or "") != KONU:
        return False
    if (item.get("disclosureClass") or "") == "DKB":
        return False
    ilgili = set(_kodlar(item.get("relatedStocks")))
    return bool(ilgili & izlenen)


def _kayit(item: dict, govde: dict, izlenen: set[str]) -> dict | None:
    oid = item.get("disclosureIndex")
    ilgili = set(_kodlar(item.get("relatedStocks")))
    fonlar = [f for f in (govde.get("fonlar") or []) if f in izlenen] or sorted(ilgili & izlenen)
    hisse = govde.get("hisse") or next((k for k in sorted(ilgili) if k not in izlenen), None)
    if not oid or not fonlar:
        return None
    delta = govde.get("delta")
    onceki, sonraki = govde.get("onceki"), govde.get("sonraki")
    if delta is None and onceki is not None and sonraki is not None:
        delta = round(sonraki - onceki, 6)
    yayin = _tarih(item.get("publishDate"))
    kayit = {
        "oid": oid,
        "url": URL.format(oid=oid),
        "yayin": yayin,
        "islem_tarihi": govde.get("islem_tarihi"),
        "unvan": item.get("kapTitle") or "",
        "hisse": hisse,
        "fonlar": fonlar,
        "alim": govde.get("alim"),
        "satim": govde.get("satim"),
        "net": govde.get("net"),
        "onceki": onceki,
        "sonraki": sonraki,
        "delta": delta,
    }
    kayit["ozet"] = ozet_yaz(kayit)
    return kayit


def _liste(gun: int = GUN) -> list[dict]:
    bitis = dt.date.today()
    bas = bitis - dt.timedelta(days=gun)
    r = requests.post(
        LISTE,
        headers=BASLIKLAR,
        json={"fromDate": bas.isoformat(), "toDate": bitis.isoformat(),
              "mkkMemberOidList": [], "subjectList": []},
        timeout=30,
    )
    r.raise_for_status()
    js = r.json()
    return js if isinstance(js, list) else []


def _detay(oid: int) -> dict:
    r = requests.get(DETAY.format(oid=oid), headers=BASLIKLAR, timeout=25)
    r.raise_for_status()
    js = r.json()
    item = js[0] if isinstance(js, list) and js else js
    if not isinstance(item, dict):
        return {}
    govde = item.get("disclosureBody") or []
    html = govde[0] if isinstance(govde, list) and govde else (govde if isinstance(govde, str) else "")
    return govde_ayristir(html or "")


def _eski_detay() -> dict[str, dict]:
    if not ONIZLEME.exists():
        return {}
    try:
        ham = json.loads(ONIZLEME.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    d = ham.get("detaylar") if isinstance(ham, dict) else None
    return d if isinstance(d, dict) else {}


def _detay_eksik(d: dict | None) -> bool:
    """Boş veya oranları eksik önbellek kaydını yeniden çek."""
    if not d:
        return True
    return d.get("sonraki") is None and d.get("onceki") is None and d.get("net") is None


def cek(izlenen: list[str], gun: int = GUN) -> dict:
    istenen = {f.upper() for f in izlenen}
    detaylar = dict(_eski_detay())
    adaylar = [x for x in _liste(gun) if _ilgili_mi(x, istenen)]
    bildirimler = []
    for item in adaylar:
        oid = item.get("disclosureIndex")
        if oid is None:
            continue
        anahtar = str(oid)
        if _detay_eksik(detaylar.get(anahtar)):
            try:
                detaylar[anahtar] = _detay(int(oid))
            except Exception:  # noqa: BLE001
                detaylar[anahtar] = detaylar.get(anahtar) or {}
        kayit = _kayit(item, detaylar.get(anahtar) or {}, istenen)
        if kayit:
            bildirimler.append(kayit)
    bildirimler.sort(key=lambda x: x.get("yayin") or "", reverse=True)
    return {
        "guncelleme": dt.datetime.now().isoformat(timespec="seconds"),
        "gun": gun,
        "bildirimler": bildirimler,
        "detaylar": detaylar,
    }


def oku(izlenen: list[str], zorla: bool = False, gun: int = GUN) -> dict:
    ONBELLEK.mkdir(exist_ok=True)
    if not zorla and ONIZLEME.exists() and time.time() - ONIZLEME.stat().st_mtime < AZAMI_SN:
        ham = json.loads(ONIZLEME.read_text(encoding="utf-8"))
        if isinstance(ham, dict) and ham.get("bildirimler") is not None:
            return {"guncelleme": ham.get("guncelleme"), "gun": ham.get("gun", gun),
                    "bildirimler": _ozetle(ham.get("bildirimler") or [])}
    try:
        veri = cek(izlenen, gun=gun)
    except Exception:  # noqa: BLE001
        if ONIZLEME.exists():
            ham = json.loads(ONIZLEME.read_text(encoding="utf-8"))
            return {"guncelleme": ham.get("guncelleme"), "gun": ham.get("gun", gun),
                    "bildirimler": _ozetle((ham.get("bildirimler") if isinstance(ham, dict) else []) or [])}
        return {"guncelleme": None, "gun": gun, "bildirimler": []}
    ONIZLEME.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    return {"guncelleme": veri.get("guncelleme"), "gun": veri.get("gun", gun),
            "bildirimler": _ozetle(veri.get("bildirimler") or [])}
