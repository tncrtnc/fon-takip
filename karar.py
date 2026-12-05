"""Karar destek katmanı — fon türüne göre yatırım görüşü.

Para piyasası istikrar ile, serbest/hisse BİST göreli güç + yoğunlaşma ile
ölçülür. Aynı cetvel kullanılmaz. Yatırım tavsiyesi değildir.
"""

from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yaml

from fon_takip import KOK, ONBELLEK
from piyasa import BASLIKLAR, _sayi, endeks_degisim
from risk import fiyat_bosluk_notu, risk_metrikleri

ONIZLEME = ONBELLEK / "karar.json"
TTL_SN = 300
_YAHOO = "https://query1.finance.yahoo.com/v8/finance/spark"
IST = ZoneInfo("Europe/Istanbul")


def _ayar() -> dict:
    try:
        return yaml.safe_load((KOK / "config.yaml").read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def kapanis_getiri(kapanislar: list) -> dict:
    """Günlük seri → gün / ~1 hafta / ~1 ay yüzde getirisi."""
    xs = [_sayi(x) for x in (kapanislar or [])]
    xs = [x for x in xs if x is not None and x > 0]
    bos = {"gunluk": None, "haftalik": None, "aylik": None, "fiyat": None}
    if len(xs) < 2:
        if xs:
            bos["fiyat"] = round(xs[-1], 4)
        return bos
    son = xs[-1]
    onceki = xs[-2]
    i5 = max(0, len(xs) - 6)
    i22 = max(0, len(xs) - 23)
    return {
        "fiyat": round(son, 4),
        "gunluk": round(endeks_degisim(son, onceki) or 0, 2) if onceki else None,
        "haftalik": round(endeks_degisim(son, xs[i5]) or 0, 2) if xs[i5] else None,
        "aylik": round(endeks_degisim(son, xs[i22]) or 0, 2) if xs[i22] else None,
    }


def _spark(semboller: list[str]) -> dict:
    if not semboller:
        return {}
    with requests.Session() as oturum:
        r = oturum.get(
            _YAHOO,
            params={
                "symbols": ",".join(semboller),
                "range": "1mo",
                "interval": "1d",
            },
            headers=BASLIKLAR,
            timeout=12,
        )
        r.raise_for_status()
        veri = r.json()
    return veri if isinstance(veri, dict) else {}


def _alfa(fon_v, bench_v) -> float | None:
    if fon_v is None or bench_v is None:
        return None
    return round(float(fon_v) - float(bench_v), 2)


def _hisse_payi(fon: dict) -> float | None:
    """KAP varlık dağılımı 'Hisse Senedi'; yoksa parser hisse toplamı."""
    for k in fon.get("varlik_dagilimi") or []:
        if k.get("kod") == "a":
            try:
                return float(k.get("yuzde"))
            except (TypeError, ValueError):
                return None
    v = fon.get("hisse_toplami")
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _alfa_beta(fon_v, bench_v, hisse_pct) -> float | None:
    """Ham alfa = fon − BİST. Düzeltme: beklenen ≈ hisse_payı × BİST."""
    if fon_v is None or bench_v is None or hisse_pct is None:
        return None
    try:
        beta = max(0.0, min(float(hisse_pct) / 100.0, 1.5))
    except (TypeError, ValueError):
        return None
    return round(float(fon_v) - beta * float(bench_v), 2)


SINIF_AD = {
    "para_piyasasi": "Para piyasası",
    "borclanma": "Borçlanma",
    "hisse": "Hisse senedi fonu",
    "serbest": "Serbest fon",
    "endeks": "Endeks fonu",
    "diger": "Diğer",
}

GORUS_AD = {
    "yapilabilir": "Eşik üstü",
    "bekle": "Bekle",
    "uygun_degil": "Uygun değil",
}

LIKIT_GORUS_AD = {
    "yapilabilir": "Likidite uygun",
    "bekle": "İzle",
    "uygun_degil": "Uygun değil",
}

LIKIT_SINIF = ("para_piyasasi", "borclanma")

# Rozet eşikleri — seçilmiş varsayım, geriye dönük test yok.
ESIK_SKOR_ALT = -2  # bunun altı / eşit: uygun değil
ESIK_SKOR_UST = 2  # bunun üstü / eşit: eşik üstü
ESIK_KAYNAK = "seçilmiş eşik, geriye dönük test yok"

ROZET_DURUM = ONBELLEK / "rozet_durum.json"
ROZET_LOG = ONBELLEK / "rozet_log.json"


def likit_mi(fon: dict) -> bool:
    return (fon.get("sinif") or fon_sinif(fon)) in LIKIT_SINIF


def fon_sinif(fon: dict) -> str:
    """TEFAS kategori + fon adından tür. Para piyasası hisse cetveline girmez."""
    kat = (fon.get("kategori") or "").lower()
    ad = (fon.get("ad") or "").lower()
    metin = f"{kat} {ad}"
    if "para piyas" in metin:
        return "para_piyasasi"
    if "borçlanma" in metin or "borclanma" in metin or "tahvil" in metin:
        return "borclanma"
    if "endeks" in metin or "bist 30" in metin or "bist30" in metin or "xu030" in metin:
        return "endeks"
    if "serbest" in metin or "algoritmik" in metin:
        return "serbest"
    if "hisse" in metin:
        return "hisse"
    return "diger"


def _top1(fon: dict) -> float:
    """En ağır hisse. Repo/nakit/fon payı (HAREKET_ATLA) tek hisse sayılmaz."""
    from portfoy import HAREKET_ATLA

    poz = fon.get("pozisyonlar") or []
    for p in poz:
        ticker = str(p.get("ticker") or "")
        if ticker in HAREKET_ATLA:
            continue
        try:
            return float(p.get("agirlik") or 0)
        except (TypeError, ValueError):
            continue
    return 0.0


def _gorus(skor: int, yogun: bool = False) -> str:
    if yogun or skor <= ESIK_SKOR_ALT:
        return "uygun_degil"
    if skor >= ESIK_SKOR_UST:
        return "yapilabilir"
    return "bekle"


def _donus_kosulu(bilesen: dict | None, tez: dict | None, esikler: dict) -> str | None:
    """Uygun değil / bekle satırında: bu skorun dönmesi için ne değişmeli."""
    if not bilesen:
        return None
    parca: list[str] = []
    if (bilesen.get("yogunlasma") or 0) < 0:
        e = float(esikler.get("tek_hisse_agirligi") or 20)
        parca.append(f"en ağır hisse %{e:.0f} altına inerse")
    if (bilesen.get("aum") or 0) < 0:
        parca.append("haftalık yeni para %20 altına inerse")
    if (bilesen.get("tez") or 0) < 0 and tez and tez.get("ticker"):
        parca.append(f"{tez['ticker']} kayması 8 puanın altına inerse")
    if (bilesen.get("risk") or 0) <= -1:
        parca.append("üç aylık kazanç kalitesi 0,50 üstüne çıkarsa")
    return " veya ".join(parca) if parca else None


def rozet_gecisleri(
    fonlar: list[dict],
    durum_yol: Path | None = None,
    log_yol: Path | None = None,
    bugun: str | None = None,
) -> list[dict]:
    """Rozet değişimini tarih + sebep ile tut. İlk görülen fon log'a yazılmaz."""
    durum_yol = durum_yol or ROZET_DURUM
    log_yol = log_yol or ROZET_LOG
    gun = bugun or dt.datetime.now(IST).date().isoformat()
    eski: dict = {}
    if durum_yol.exists():
        try:
            eski = json.loads(durum_yol.read_text(encoding="utf-8")) or {}
        except (OSError, json.JSONDecodeError):
            eski = {}
    log: list = []
    if log_yol.exists():
        try:
            ham = json.loads(log_yol.read_text(encoding="utf-8")) or []
            log = ham if isinstance(ham, list) else []
        except (OSError, json.JSONDecodeError):
            log = []
    yeni_durum: dict = {}
    for f in fonlar:
        kod = (f.get("kod") or "").upper()
        if not kod:
            continue
        sinyal = f.get("sinyal")
        skor = (f.get("bilesen") or {}).get("toplam")
        once = (eski.get(kod) or {}).get("sinyal")
        if once and once != sinyal:
            log.append({
                "tarih": gun,
                "kod": kod,
                "once": once,
                "sonra": sinyal,
                "sebep": f.get("neden") or "",
                "skor": skor,
            })
        yeni_durum[kod] = {"sinyal": sinyal, "skor": skor}
    log = log[-80:]
    try:
        durum_yol.parent.mkdir(parents=True, exist_ok=True)
        durum_yol.write_text(json.dumps(yeni_durum, ensure_ascii=False), encoding="utf-8")
        log_yol.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return list(reversed(log[-12:]))


def _tez_kaymasi(fon: dict) -> dict | None:
    """KAP dönemler arası en büyük ağırlık Δ — tez hâlâ duruyor mu."""
    en = None
    for p in fon.get("pozisyonlar") or []:
        d = p.get("delta")
        if d is None:
            continue
        try:
            d = float(d)
        except (TypeError, ValueError):
            continue
        if en is None or abs(d) > abs(en["delta"]):
            en = {"ticker": p.get("ticker"), "delta": round(d, 2), "agirlik": p.get("agirlik")}
    return en


def _fon_kosul(kod: str | None) -> dict:
    """config.yaml fon_kosul — ücret/valör. Yoksa skorlanmaz."""
    if not kod:
        return {}
    ham = (_ayar().get("fon_kosul") or {}).get(str(kod).upper()) or {}
    return ham if isinstance(ham, dict) else {}


def _risk_bilesen(risk: dict, esikler: dict) -> tuple[int, list[str], dict]:
    """Sortino için 3 ay; drawdown için 3 ay ile tam serinin kötüsü.

    Tek bir ralli çeyreği, serideki max DD'yi gizlemesin.
    """
    del esikler
    p3 = risk.get("uc_ay") if isinstance(risk.get("uc_ay"), dict) else None
    sortino_kaynak = p3 if p3 and (p3.get("ornek_gun") or 0) >= 30 else risk
    sortino = sortino_kaynak.get("sortino_benzeri")
    sinirsiz = bool(sortino_kaynak.get("sortino_sinirsiz"))
    adaylar = []
    for blok in (p3, risk):
        if not blok:
            continue
        v = blok.get("max_drawdown")
        if v is not None:
            adaylar.append(float(v))
    max_dd = min(adaylar) if adaylar else None
    skor = 0
    notlar: list[str] = []
    if sinirsiz:
        skor += 2
    elif sortino is not None:
        if sortino >= 1.5:
            skor += 2
        elif sortino >= 0.8:
            skor += 1
        elif sortino < 0.35:
            skor -= 2
            notlar.append(f"kazanç kalitesi zayıf ({sortino})")
        elif sortino < 0.50:
            skor -= 1
            notlar.append(f"kazanç kalitesi düşük ({sortino})")
    if max_dd is not None:
        if max_dd <= -18:
            skor -= 2
            notlar.append(f"en derin düşüş %{max_dd:.1f}")
        elif max_dd <= -10:
            skor -= 1
            notlar.append(f"en derin düşüş %{max_dd:.1f}")
        elif max_dd > -6:
            skor += 1
    ozet = {
        "sortino": sortino,
        "sortino_sinirsiz": sinirsiz,
        "max_drawdown": max_dd,
        "pencere": "3a" if sortino_kaynak is p3 else "seri",
    }
    return skor, notlar, ozet


def _aum_bilesen(fon: dict, top1: float, kume: float, sinif: str | None = None) -> tuple[int, list[str], float | None]:
    """Hızlı AUM büyümesi seyrelme, hızlı küçülme itfa — getiri sinyali değil.

    Endeks fonunda gelen para kıstas oranında dağılır; giriş cezası uygulanmaz.
    """
    bg = fon.get("buyukluk_gecmis") or {}
    aum_h = bg.get("delta_hafta")
    try:
        aum_h = float(aum_h) if aum_h is not None else None
    except (TypeError, ValueError):
        aum_h = None
    if aum_h is None:
        return 0, [], aum_h
    if sinif == "endeks":
        return 0, [], aum_h
    yogun = top1 >= 15 or kume >= 40
    # Hisse fonunda bir haftada +%20 AUM, isim yoğun olmasa da kapasite riski.
    if aum_h >= 20:
        return -2, [f"toplam para 1h %{aum_h:.0f} (yeni giriş, kazanç değil)"], aum_h
    if yogun and aum_h >= 10:
        return -1, [f"toplam para 1h %{aum_h:.0f} (yeni giriş, kazanç değil)"], aum_h
    if yogun and aum_h <= -10:
        return -2, [f"toplam para 1h %{aum_h:.0f} (çıkış, kazanç değil)"], aum_h
    if yogun and aum_h <= -5:
        return -1, [f"toplam para 1h %{aum_h:.0f} (çıkış, kazanç değil)"], aum_h
    return 0, [], aum_h


def _tez_bilesen(fon: dict) -> tuple[int, list[str], dict | None]:
    tez = _tez_kaymasi(fon)
    if tez is None:
        return 0, [], None
    d = abs(tez["delta"])
    if d >= 15:
        return -2, [f"{tez['ticker']} Δ{tez['delta']:+.1f} pp"], tez
    if d >= 8:
        return -1, [f"{tez['ticker']} Δ{tez['delta']:+.1f} pp"], tez
    return 0, [], tez


def _sinyal_para_piyasasi(fon: dict) -> tuple[str, list[str], list[str]]:
    """Likidite fonu: pozitif küçük getiri, sığ drawdown, nakit akışı. BİST yok."""
    uyarilar: list[str] = []
    neden: list[str] = ["Para piyasası", "BİST kıyaslanmadı"]
    skor = 0
    hafta = fon.get("haftalik")
    ay = fon.get("aylik")
    dd = fon.get("drawdown")
    giren = float(fon.get("giren_para") or 0)

    if hafta is not None:
        neden.append(f"1h %{hafta:+.1f}")
        if hafta >= 0.25:
            skor += 2
        elif hafta >= 0:
            skor += 1
        else:
            uyarilar.append("haftalık eksi (para piyasasında olağan değil)")
            skor -= 4
    if ay is not None:
        if ay >= 1.0:
            skor += 1
        elif ay < 0:
            uyarilar.append("aylık eksi")
            skor -= 2
    if dd is not None:
        if dd > -0.3:
            skor += 2
        elif dd <= -1.0:
            uyarilar.append(f"drawdown %{dd:.1f}")
            skor -= 2
    if giren > 0:
        skor += 1
        neden.append("nakit +")
    elif giren < -50_000_000:
        skor -= 1
        neden.append("nakit −")
        uyarilar.append("net çıkış")

    return _gorus(skor), uyarilar, neden


def _sinyal_hisse(fon: dict, bench: dict, esikler: dict, sinif: str) -> tuple:
    """Karar skoru: rolling risk + yoğunlaşma + AUM kapasitesi + tez kayması.

    Haftalık alfa ve 'nakit +' getiri sinyali değildir. Hızlı AUM artışı
    yoğun fonda seyrelme, hızlı çıkış itfa baskısıdır.
    """
    del bench  # alfa rozete girmez
    tek_esik = float(esikler.get("tek_hisse_agirligi") or 20)
    kume_esik = float(esikler.get("kume_agirligi") or 40)
    top1 = _top1(fon)
    kume = float(fon.get("kume_agirligi") or 0)
    hisse_pct = _hisse_payi(fon)
    risk = risk_metrikleri(fon) or {}

    r_skor, r_not, r_ozet = _risk_bilesen(risk, esikler)
    y_skor = 0
    y_not: list[str] = []
    if top1 >= 35:
        y_skor -= 2
        y_not.append(f"tek hisse %{top1:.0f}")
    elif top1 >= tek_esik:
        y_skor -= 1
        y_not.append(f"tek hisse %{top1:.0f}")
    if kume >= 70:
        y_skor -= 2
        y_not.append(f"çekirdek küme %{kume:.0f}")
    elif kume >= kume_esik:
        y_skor -= 1
        y_not.append(f"çekirdek küme %{kume:.0f}")

    a_skor, a_not, aum_h = _aum_bilesen(fon, top1, kume, sinif=sinif)
    t_skor, t_not, tez = _tez_bilesen(fon)

    skor = r_skor + y_skor + a_skor + t_skor
    uyarilar = r_not + y_not + a_not + t_not

    kosul = _fon_kosul(fon.get("kod"))
    eksikler = []
    if not kosul.get("yonetim_yillik") and kosul.get("performans") is None:
        eksikler.append("ücret")
    if kosul.get("valor_cikis") is None:
        eksikler.append("valör")
    eksikler.append("işlem hacmi")

    sortino = r_ozet.get("sortino")
    max_dd = r_ozet.get("max_drawdown")
    if max_dd is None:
        max_dd = risk.get("max_drawdown")
        if max_dd is None:
            max_dd = fon.get("drawdown")

    yogun = top1 >= tek_esik and kume >= kume_esik
    zayif_risk = r_skor <= -1
    veto = yogun and zayif_risk

    neden: list[str] = []
    risk_parca = []
    if r_ozet.get("sortino_sinirsiz"):
        risk_parca.append("düşüşsüz kazanç")
    elif sortino is not None:
        risk_parca.append(f"kazanç kalitesi {sortino}")
    if max_dd is not None:
        risk_parca.append(f"en derin düşüş %{max_dd:.1f}")
    if risk_parca:
        neden.append(" · ".join(risk_parca))
    if aum_h is not None:
        if aum_h >= 20 or (aum_h > 5 and (top1 >= 15 or kume >= 40)):
            neden.append(f"toplam para 1h %{aum_h:+.1f} (yeni giriş, kazanç değil)")
        elif aum_h < -5 and (top1 >= 15 or kume >= 40):
            neden.append(f"toplam para 1h %{aum_h:+.1f} (çıkış, kazanç değil)")
        else:
            neden.append(f"toplam para 1h %{aum_h:+.1f} (kazanç değil)")
    kap = fon.get("donem")
    kap_ek = f" · KAP {kap}" if kap else ""
    if tez and abs(tez.get("delta") or 0) >= 8:
        neden.append(f"tez {tez['ticker']} Δ{tez['delta']:+.1f} pp{kap_ek}")
    if y_not:
        neden.append("; ".join(y_not[:2]) + kap_ek)
    if eksikler:
        neden.append("bilinmeyen: " + ", ".join(
            "çıkış süresi" if e == "valör" else e for e in eksikler
        ))
    if not neden:
        neden.append(SINIF_AD.get(sinif, "Fon"))

    bilesen = {
        "risk": r_skor,
        "yogunlasma": y_skor,
        "aum": a_skor,
        "tez": t_skor,
        "toplam": skor,
    }
    return _gorus(skor, yogun=veto), uyarilar, neden, top1, kume, {
        "sortino": sortino,
        "max_dd": max_dd,
        "aum_delta_hafta": aum_h,
        "tez": tez,
        "eksikler": eksikler,
        "bilesen": bilesen,
        "hisse_pct": hisse_pct,
        "risk": risk,
        "yonetim_yillik": kosul.get("yonetim_yillik"),
        "valor_cikis": kosul.get("valor_cikis"),
    }


def fon_sinyal(fon: dict, bench: dict, esikler: dict, bench30: dict | None = None) -> dict:
    """Tek fon için türe göre yatırım görüşü."""
    sinif = fon_sinif(fon)
    kosul = _fon_kosul(fon.get("kod"))
    gun = fon.get("gunluk")
    hafta = fon.get("haftalik")
    kistas = bench30 if sinif == "endeks" and bench30 else bench
    alfa = {
        "gunluk": _alfa(gun, kistas.get("gunluk")),
        "haftalik": _alfa(hafta, kistas.get("haftalik")),
        "aylik": _alfa(fon.get("aylik"), kistas.get("aylik")),
    }

    hisse_pct = None if sinif in LIKIT_SINIF else _hisse_payi(fon)
    risk = {} if sinif in LIKIT_SINIF else (risk_metrikleri(fon) or {})
    alfa_duzeltilmis = {
        "gunluk": _alfa_beta(gun, kistas.get("gunluk"), hisse_pct),
        "haftalik": _alfa_beta(hafta, kistas.get("haftalik"), hisse_pct),
        "aylik": _alfa_beta(fon.get("aylik"), kistas.get("aylik"), hisse_pct),
    }

    extra: dict = {}
    if sinif in ("para_piyasasi", "borclanma"):
        sinyal, uyarilar, neden_parca = _sinyal_para_piyasasi(fon)
        top1 = 0.0
        kume = float(fon.get("kume_agirligi") or 0)
        siralama = float(hafta) if hafta is not None else -999.0
    else:
        sinyal, uyarilar, neden_parca, top1, kume, extra = _sinyal_hisse(fon, bench, esikler, sinif)
        b = extra.get("bilesen") or {}
        siralama = float(b.get("toplam") if b.get("toplam") is not None else 0)

    p3 = (extra.get("risk") or risk).get("uc_ay") if isinstance((extra.get("risk") or risk).get("uc_ay"), dict) else None
    p6 = (extra.get("risk") or risk).get("alti_ay") if isinstance((extra.get("risk") or risk).get("alti_ay"), dict) else None

    neden = " · ".join(neden_parca) or "net görüş yok"
    return {
        "kod": fon.get("kod"),
        "sinyal": sinyal,
        "baslik": (LIKIT_GORUS_AD if sinif in LIKIT_SINIF else GORUS_AD)[sinyal],
        "neden": neden,
        "sinif": sinif,
        "sinif_ad": SINIF_AD[sinif],
        "kategori": fon.get("kategori"),
        "alfa": alfa,
        "alfa_duzeltilmis": alfa_duzeltilmis,
        "hisse_agirligi": None if hisse_pct is None else round(hisse_pct, 2),
        "sortino": extra.get("sortino", risk.get("sortino_benzeri")),
        "max_drawdown": extra.get("max_dd", risk.get("max_drawdown")),
        "sortino_uc_ay": (p3 or {}).get("sortino_benzeri") if p3 else None,
        "max_drawdown_uc_ay": (p3 or {}).get("max_drawdown") if p3 else None,
        "sortino_alti_ay": (p6 or {}).get("sortino_benzeri") if p6 else None,
        "max_drawdown_alti_ay": (p6 or {}).get("max_drawdown") if p6 else None,
        "aum_delta_hafta": extra.get("aum_delta_hafta"),
        "tez": extra.get("tez"),
        "eksikler": extra.get("eksikler") or [],
        "bilesen": extra.get("bilesen"),
        "haftalik": fon.get("haftalik"),
        "aylik": fon.get("aylik"),
        "siralama": siralama,
        "uyarilar": uyarilar,
        "top1": round(top1, 2),
        "kume": round(kume, 2) if fon.get("kume_agirligi") is not None else None,
        "drawdown": fon.get("drawdown"),
        "yonetim_yillik": kosul.get("yonetim_yillik"),
        "valor_cikis": kosul.get("valor_cikis"),
        "kistas_ad": None if sinif in LIKIT_SINIF else (kistas.get("ad") or "BİST 100"),
        "skor": None if not extra.get("bilesen") else extra["bilesen"].get("toplam"),
        "esik_alt": ESIK_SKOR_ALT,
        "esik_ust": ESIK_SKOR_UST,
        "esik_kaynak": ESIK_KAYNAK,
        "sahip": float(fon.get("sahip") or 0),
        "kap_donem": fon.get("donem"),
        "tefas_tarih": fon.get("tarih"),
        "donus": None if sinyal == "yapilabilir" else _donus_kosulu(
            extra.get("bilesen"), extra.get("tez"), esikler
        ),
    }


def _cek(kume: list[str]) -> dict:
    sembol_map = {t: f"{t}.IS" for t in kume}
    semboller = ["XU100.IS", "XU030.IS"] + list(sembol_map.values())
    paket = _spark(semboller)

    xu = paket.get("XU100.IS") or {}
    bench = {"kod": "XU100", "ad": "BİST 100", **kapanis_getiri(xu.get("close") or [])}
    xu30 = paket.get("XU030.IS") or {}
    bench30 = {"kod": "XU030", "ad": "BİST 30", **kapanis_getiri(xu30.get("close") or [])}

    hisseler = []
    for ticker, sembol in sembol_map.items():
        kapanis = (paket.get(sembol) or {}).get("close") or []
        g = kapanis_getiri(kapanis)
        notu = fiyat_bosluk_notu(kapanis)
        if notu:
            g["fiyat_notu"] = notu
        hisseler.append({"ticker": ticker, **g})

    return {
        "benchmark": bench,
        "benchmark_30": bench30,
        "cekirdek": hisseler,
    }


def _fonlari_isle(veri: dict | None, ham: dict, esikler: dict) -> list[dict]:
    bench = ham.get("benchmark") or {}
    bench30 = ham.get("benchmark_30") or None
    if isinstance(bench30, dict) and all(
        bench30.get(k) is None for k in ("gunluk", "haftalik", "aylik")
    ):
        bench30 = None
    out = []
    for f in (veri or {}).get("fonlar") or []:
        out.append(fon_sinyal(f, bench, esikler, bench30=bench30))
    sira = {"yapilabilir": 0, "bekle": 1, "uygun_degil": 2}
    out.sort(key=lambda x: (
        1 if x.get("sinif") in LIKIT_SINIF else 0,
        sira.get(x["sinyal"], 9),
        -(x.get("siralama") if x.get("siralama") is not None else -999),
    ))
    return out


def ozet_grupla(fonlar: list[dict]) -> dict:
    """Hisse/serbest ile para piyasasını ayrı kovalar."""
    hisse = [x for x in fonlar if x.get("sinif") not in LIKIT_SINIF]
    likit = [x for x in fonlar if x.get("sinif") in LIKIT_SINIF]

    def kova(liste: list[dict]) -> dict:
        return {
            "yapilabilir": [x["kod"] for x in liste if x["sinyal"] == "yapilabilir"],
            "bekle": [x["kod"] for x in liste if x["sinyal"] == "bekle"],
            "uygun_degil": [x["kod"] for x in liste if x["sinyal"] == "uygun_degil"],
        }

    h, p = kova(hisse), kova(likit)
    return {
        "hisse": h,
        "para_piyasasi": p,
        "yapilabilir": h["yapilabilir"],
        "bekle": h["bekle"],
        "uygun_degil": h["uygun_degil"],
        "guclu": h["yapilabilir"],
        "zayif": h["bekle"],
        "riskli": h["uygun_degil"],
        "para_uygun": p["yapilabilir"],
    }


def ozetle(veri: dict | None = None, zorla: bool = False) -> dict:
    """Panel ve yorum için karar özeti. Kısa önbellek; ağ yoksa eski/kısmi."""
    ayar = _ayar()
    kume = list(ayar.get("cekirdek_kume") or [])
    esikler = dict(ayar.get("esikler") or {})
    ONBELLEK.mkdir(exist_ok=True)

    ham: dict | None = None
    if not zorla and ONIZLEME.exists():
        yas = time.time() - ONIZLEME.stat().st_mtime
        if yas < TTL_SN:
            try:
                ham = json.loads(ONIZLEME.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                ham = None

    if ham is None or not (ham.get("benchmark") or {}).get("fiyat"):
        try:
            cekilen = _cek(kume)
            ham = {
                "guncelleme": dt.datetime.now(IST).isoformat(timespec="seconds"),
                **cekilen,
            }
            ONIZLEME.write_text(json.dumps(ham, ensure_ascii=False), encoding="utf-8")
        except Exception:  # noqa: BLE001
            if ONIZLEME.exists():
                try:
                    ham = json.loads(ONIZLEME.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    ham = {"guncelleme": None, "benchmark": {}, "benchmark_30": {}, "cekirdek": []}
            else:
                ham = {"guncelleme": None, "benchmark": {}, "benchmark_30": {}, "cekirdek": []}

    fonlar = _fonlari_isle(veri, ham, esikler)
    gecis = rozet_gecisleri(fonlar)
    return {
        "guncelleme": ham.get("guncelleme"),
        "benchmark": ham.get("benchmark") or {},
        "benchmark_30": ham.get("benchmark_30") or {},
        "cekirdek": ham.get("cekirdek") or [],
        "fonlar": fonlar,
        "ozet": ozet_grupla(fonlar),
        "gecis": gecis,
        "esik": {
            "alt": ESIK_SKOR_ALT,
            "ust": ESIK_SKOR_UST,
            "kaynak": ESIK_KAYNAK,
        },
    }


def oku(veri: dict | None = None, zorla: bool = False) -> dict:
    return ozetle(veri=veri, zorla=zorla)
