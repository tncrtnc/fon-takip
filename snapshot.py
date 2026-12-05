"""Panel için KAP + TEFAS özetini JSON önbelleğe yazar."""

from __future__ import annotations

import calendar
import datetime as dt
import json
import threading
from pathlib import Path
from zoneinfo import ZoneInfo

import dagilim
import kap_islem
import kurallar
import tefas
from fon_takip import ONBELLEK, ayarlari_yukle, rapor_al, raporlari_topla
from portfoy import donem_geri, pozisyon_farki
from tefas import GunlukVeri

IST = ZoneInfo("Europe/Istanbul")

ONIZLEME = ONBELLEK / "panel.json"
TEFAS_ONBELLEK = ONBELLEK / "tefas.json"
TEFAS_TAM = ONBELLEK / "tefas_tam.json"
# TEFAS tek istekte 28 gün veriyor. 28 istenirse aralık 29 güne çıkıp ikinci
# bir istek daha atılıyor (tek gün için ~20 sn). 27 gün tek turda biter.
HIZLI_GUN = 27
# Hızlı yenileme ~28 gün çeker. Bundan kısa seri = yeni fon, tam geçmiş eksik.
KISA_SERI_GUN = 40
# Dönem getirisi: baz tarih hedeften en fazla bu kadar önce olabilir (hafta sonu/tatil).
GETIRI_BOSLUK_GUN = 7
# 6 ay / 1 yıl büyüklük için TEFAS AUM serisi bu kadar kısa kalırsa tam çekilir.
BUYUKLUK_MIN_GUN = 330
_YAZ_KILIT = threading.Lock()


def _panel_yaz(veri: dict) -> None:
    ONBELLEK.mkdir(exist_ok=True)
    tmp = ONIZLEME.with_suffix(".tmp")
    tmp.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ONIZLEME)


def _g_to_d(g: GunlukVeri) -> dict:
    return {
        "tarih": g.tarih.isoformat(),
        "fiyat": g.fiyat,
        "pay_sayisi": g.pay_sayisi,
        "kisi_sayisi": g.kisi_sayisi,
        "buyukluk": g.buyukluk,
    }


def _d_to_g(d: dict) -> GunlukVeri:
    return GunlukVeri(
        tarih=dt.date.fromisoformat(d["tarih"]),
        fiyat=float(d["fiyat"]),
        pay_sayisi=float(d.get("pay_sayisi") or 0),
        kisi_sayisi=int(d.get("kisi_sayisi") or 0),
        buyukluk=float(d.get("buyukluk") or 0),
    )


def seri_birlestir(eski: list[GunlukVeri], yeni: list[GunlukVeri]) -> list[GunlukVeri]:
    """Aynı tarihte yenisi kazanır — sıfır fiyatlı TEFAS satırı eski iyiyi ezmez."""
    d = {g.tarih: g for g in eski if g.fiyat and g.fiyat > 0}
    for g in yeni:
        if not g.fiyat or g.fiyat <= 0:
            continue
        d[g.tarih] = g
    return sorted(d.values(), key=lambda x: x.tarih)


def _tefas_oku() -> dict[str, list[GunlukVeri]]:
    if not TEFAS_ONBELLEK.exists():
        return {}
    ham = json.loads(TEFAS_ONBELLEK.read_text(encoding="utf-8"))
    return {
        k: [_d_to_g(x) for x in v if float(x.get("fiyat") or 0) > 0]
        for k, v in ham.items()
    }


def _tefas_yaz(seriler: dict[str, list[GunlukVeri]]) -> None:
    ONBELLEK.mkdir(exist_ok=True)
    ham = {k: [_g_to_d(g) for g in v] for k, v in seriler.items()}
    TEFAS_ONBELLEK.write_text(json.dumps(ham, ensure_ascii=False), encoding="utf-8")


def _paneldan_tohum() -> dict[str, list[GunlukVeri]]:
    """İlk hızlı yenilemede 1y fiyat serisini panel.json grafiğinden alır."""
    veri = yukle()
    if not veri:
        return {}
    out: dict[str, list[GunlukVeri]] = {}
    for f in veri.get("fonlar") or []:
        kod = (f.get("kod") or "").upper()
        grafik = f.get("grafik") or []
        if not kod or not grafik:
            continue
        out[kod] = [
            GunlukVeri(dt.date.fromisoformat(p["t"]), float(p["f"]), 0.0, 0, 0.0)
            for p in grafik
            if p.get("t") and p.get("f") is not None and float(p["f"]) > 0
        ]
    return out


def _seri_kisa(seri: list[GunlukVeri], esik: int = KISA_SERI_GUN) -> bool:
    """Yalnızca hızlı 28 günlük pencere varsa True — 1 ay/3 ay bu seriden uydurulmaz."""
    if len(seri) < 2:
        return True
    return (seri[-1].tarih - seri[0].tarih).days < esik


def _seri_buyukluk_kisa(seri: list[GunlukVeri], esik: int = BUYUKLUK_MIN_GUN) -> bool:
    """Fiyat serisi uzun olsa da AUM 0 tohumlanmışsa 6 ay/1 yıl yazılmaz."""
    dolu = [g for g in seri if g.buyukluk and g.buyukluk > 0]
    if len(dolu) < 2:
        return True
    return (dolu[-1].tarih - dolu[0].tarih).days < esik


def _tam_oku() -> dict[str, str]:
    if not TEFAS_TAM.exists():
        return {}
    try:
        ham = json.loads(TEFAS_TAM.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return ham if isinstance(ham, dict) else {}


def _tam_yaz(tam: dict[str, str]) -> None:
    ONBELLEK.mkdir(exist_ok=True)
    TEFAS_TAM.write_text(json.dumps(tam, ensure_ascii=False), encoding="utf-8")


def _serileri_getir(izlenen: list[str], gun_tam: int, hizli: bool) -> dict[str, list[GunlukVeri]]:
    cache = _tefas_oku() or _paneldan_tohum()
    cek_gun = HIZLI_GUN if (hizli and cache) else gun_tam
    try:
        yeni = tefas.gecmis_cok(izlenen, gun=cek_gun)
    except tefas.TefasHatasi:
        yeni = {}
    merged: dict[str, list[GunlukVeri]] = {}
    for f in izlenen:
        k = f.upper()
        merged[k] = seri_birlestir(cache.get(k) or [], yeni.get(k) or [])
    if merged:
        _tefas_yaz(merged)

    tam = _tam_oku()
    eksik = [
        f.upper() for f in izlenen
        if _seri_kisa(merged.get(f.upper()) or []) and f.upper() not in tam
    ]
    if hizli and eksik:
        bugun = dt.date.today().isoformat()
        for k in eksik:
            try:
                extra = tefas.gecmis(k, gun=gun_tam)
            except tefas.TefasHatasi:
                extra = []
            if extra:
                merged[k] = seri_birlestir(merged.get(k) or [], extra)
                tam[k] = bugun
        _tam_yaz(tam)
        _tefas_yaz(merged)

    if not tam.get("_aum") and any(_seri_buyukluk_kisa(merged.get(f.upper()) or []) for f in izlenen):
        try:
            extra = tefas.gecmis_cok(izlenen, gun=gun_tam)
        except tefas.TefasHatasi:
            extra = {}
        for f in izlenen:
            k = f.upper()
            merged[k] = seri_birlestir(merged.get(k) or [], extra.get(k) or [])
        tam["_aum"] = dt.date.today().isoformat()
        _tam_yaz(tam)
        _tefas_yaz(merged)

    return merged


def _pct(eski: float, yeni: float) -> float | None:
    if not eski:
        return None
    return round((yeni - eski) / eski * 100, 2)


def _ay_geri(d: dt.date, ay: int) -> dt.date:
    y, m, gun = d.year, d.month - ay, d.day
    while m <= 0:
        m += 12
        y -= 1
    return dt.date(y, m, min(gun, calendar.monthrange(y, m)[1]))


def _baz_hedef(seri: list[GunlukVeri], hedef: dt.date) -> GunlukVeri | None:
    """Hedefte seans yoksa sonraki iş günü (en fazla GETIRI_BOSLUK_GUN)."""
    sonra = [g for g in seri if g.tarih >= hedef]
    if sonra and (sonra[0].tarih - hedef).days <= GETIRI_BOSLUK_GUN:
        return sonra[0]
    once = [g for g in seri if g.tarih <= hedef]
    if once and (hedef - once[-1].tarih).days <= GETIRI_BOSLUK_GUN:
        return once[-1]
    return None


def getiri(seri: list[GunlukVeri], gun: int | None = None) -> float | None:
    """gun=None → son iki işlem günü. Aksi halde takvim günü geriye.

    Seri dönemi kapsamıyorsa None — kısa TEFAS önbelleği 3 aylık diye yazılmaz.
    """
    if len(seri) < 2:
        return None
    son = seri[-1]
    if gun is None:
        return _pct(seri[-2].fiyat, son.fiyat)
    hedef = son.tarih - dt.timedelta(days=gun)
    adaylar = [g for g in seri if g.tarih <= hedef]
    if not adaylar:
        return None
    baz = adaylar[-1]
    if baz.tarih == son.tarih:
        return None
    if (hedef - baz.tarih).days > GETIRI_BOSLUK_GUN:
        return None
    return _pct(baz.fiyat, son.fiyat)


def getiri_ay(seri: list[GunlukVeri], ay: int) -> float | None:
    """Takvim ayı getirisi (1 ay / 3 ay / 6 ay). Hafta sonu/tatilde sonraki seans."""
    if len(seri) < 2 or ay <= 0:
        return None
    son = seri[-1]
    baz = _baz_hedef(seri, _ay_geri(son.tarih, ay))
    if baz is None or baz.tarih == son.tarih:
        return None
    return _pct(baz.fiyat, son.fiyat)


def _buyukluk_baz(seri: list[GunlukVeri], hedef: dt.date) -> GunlukVeri | None:
    """Hedefe en yakın seans; büyüklüğü 0 olan tohum satırlarını atlar."""
    dolu = [g for g in seri if g.buyukluk and g.buyukluk > 0]
    if not dolu:
        return None
    sonra = [g for g in dolu if g.tarih >= hedef]
    if sonra and (sonra[0].tarih - hedef).days <= GETIRI_BOSLUK_GUN:
        return sonra[0]
    once = [g for g in dolu if g.tarih <= hedef]
    if once and (hedef - once[-1].tarih).days <= GETIRI_BOSLUK_GUN:
        return once[-1]
    return None


def buyukluk_gecmis(seri: list[GunlukVeri]) -> dict:
    """Son, önceki seans, 1 hafta / 1 ay / 6 ay / 1 yıl portföy büyüklüğü."""
    dolu = [g for g in seri if g.buyukluk and g.buyukluk > 0]
    if not dolu:
        return {}
    son = dolu[-1]
    dun = dolu[-2] if len(dolu) >= 2 else None

    def al(hedef: dt.date) -> GunlukVeri | None:
        g = _buyukluk_baz(seri, hedef)
        return None if g is None or g is son else g

    hafta = al(son.tarih - dt.timedelta(days=7))
    ay = al(_ay_geri(son.tarih, 1))
    alti_ay = al(_ay_geri(son.tarih, 6))
    yil = al(son.tarih - dt.timedelta(days=365))

    def paket(g: GunlukVeri | None) -> dict | None:
        if g is None or not g.buyukluk:
            return None
        return {"t": g.tarih.isoformat(), "v": round(g.buyukluk, 2)}

    def delta(g: GunlukVeri | None) -> float | None:
        if g is None or not g.buyukluk:
            return None
        return _pct(g.buyukluk, son.buyukluk)

    return {
        "son": paket(son),
        "dun": paket(dun),
        "hafta": paket(hafta),
        "ay": paket(ay),
        "alti_ay": paket(alti_ay),
        "yil": paket(yil),
        "delta_dun": delta(dun),
        "delta_hafta": delta(hafta),
        "delta_ay": delta(ay),
        "delta_alti_ay": delta(alti_ay),
        "delta_yil": delta(yil),
    }


def getiri_ytd(seri: list[GunlukVeri]) -> float | None:
    """Son fiyata göre takvim yılı getirisi (önceki yılın son işlem günü)."""
    if len(seri) < 2:
        return None
    son = seri[-1]
    onceki = [g for g in seri if g.tarih.year < son.tarih.year]
    if not onceki:
        return None
    baz = onceki[-1]
    if baz.tarih == son.tarih:
        return None
    return _pct(baz.fiyat, son.fiyat)


def hisse_ortusme(fonlar: list[dict], kume: list[str], min_fon: int = 2) -> list[dict]:
    """Aynı hissenin izlenen fonların kaçında olduğunu toplar."""
    by: dict[str, list[dict]] = {}
    for f in fonlar:
        kod = f.get("kod")
        for p in f.get("pozisyonlar") or []:
            t = (p.get("ticker") or "").upper()
            if not t:
                continue
            by.setdefault(t, []).append({
                "fon": kod,
                "agirlik": float(p.get("agirlik") or 0),
            })
    kume_set = set(kume)
    out = []
    for t, tutanlar in by.items():
        if len(tutanlar) < min_fon:
            continue
        out.append({
            "ticker": t,
            "fon_sayisi": len(tutanlar),
            "cekirdek": t in kume_set,
            "toplam": round(sum(x["agirlik"] for x in tutanlar), 2),
            "fonlar": sorted(tutanlar, key=lambda x: -x["agirlik"]),
        })
    out.sort(key=lambda r: (-r["fon_sayisi"], -r["toplam"]))
    return out[:24]


def nakit_akisi(seri: list[GunlukVeri]) -> tuple[float | None, int | None]:
    """Son güne net para girişi (Δpay × NAV) ve yatırımcı değişimi."""
    if len(seri) < 2:
        return None, None
    onceki, son = seri[-2], seri[-1]
    giren = (son.pay_sayisi - onceki.pay_sayisi) * son.fiyat
    kisi_d = son.kisi_sayisi - onceki.kisi_sayisi
    return round(giren, 2), kisi_d


def tefas_durum(fonlar: list[dict], simdi: dt.datetime | None = None) -> dict:
    """Resmi TEFAS kaydının hangi güne kadar geldiğini panel etiketine koyar.

    MKK akşam dosyası kamuya açık değil. Aynı getiri ertesi sabah TEFAS'ta.
    """
    if simdi is None:
        simdi = dt.datetime.now(IST)
    elif simdi.tzinfo is None:
        simdi = simdi.replace(tzinfo=IST)
    else:
        simdi = simdi.astimezone(IST)
    bugun = simdi.date()
    tarihler: list[dt.date] = []
    for f in fonlar:
        t = f.get("tarih")
        if not t:
            continue
        tarihler.append(dt.date.fromisoformat(t) if isinstance(t, str) else t)
    son = max(tarihler) if tarihler else None
    return {
        "kaynak": "TEFAS",
        "son_tarih": son.isoformat() if son else None,
        "bugun": bugun.isoformat(),
        "gecikmeli": bool(son and son < bugun),
    }


def _tefas_son_gunler(seri: list[GunlukVeri], n: int = 4) -> list[dict]:
    out = []
    if len(seri) < 2:
        return out
    parca = seri[-(n + 1):]
    for onceki, son in zip(parca, parca[1:]):
        if not onceki.fiyat:
            continue
        out.append({
            "t": son.tarih.isoformat(),
            "g": round((son.fiyat - onceki.fiyat) / onceki.fiyat * 100, 4),
        })
    return out


def _seri_ozet(seri: list[GunlukVeri]) -> dict:
    if not seri:
        return {}
    ilk, son = seri[0], seri[-1]
    zirve = max(g.fiyat for g in seri)
    giren, kisi_d = nakit_akisi(seri)
    return {
        "fiyat": round(son.fiyat, 6),
        "tarih": son.tarih.isoformat(),
        "gunluk": getiri(seri),
        "haftalik": getiri(seri, 7),
        "aylik": getiri_ay(seri, 1),
        "uc_aylik": getiri_ay(seri, 3),
        "alti_aylik": getiri_ay(seri, 6),
        "ytd": getiri_ytd(seri),
        "yillik": getiri(seri, 365),
        "donem_getiri": _pct(ilk.fiyat, son.fiyat),
        "pay_degisim": _pct(ilk.pay_sayisi, son.pay_sayisi),
        "drawdown": _pct(zirve, son.fiyat),
        "kisi": son.kisi_sayisi,
        "kisi_delta": kisi_d,
        "giren_para": giren,
        "buyukluk": son.buyukluk,
        "buyukluk_gecmis": buyukluk_gecmis(seri),
        "tefas_gunler": _tefas_son_gunler(seri),
        "grafik": [{"t": g.tarih.isoformat(), "f": round(g.fiyat, 6)} for g in seri],
    }


def _pozisyon_satirlari(r, kume: list[str]) -> list[dict]:
    """KAP ağırlığı + bir önceki dönem farkı (FVT tarzı Δ)."""
    if r is None:
        return []
    eski_map: dict[str, float] = {}
    yil, ay = donem_geri(r.donem)
    eski = rapor_al(r.fon, yil, ay)
    if eski:
        eski_map = eski.pozisyonlar
    satirlar = []
    for p in r.en_buyukler(None):
        satir = {
            "ticker": p.ticker,
            "agirlik": p.agirlik,
            "cekirdek": p.ticker in kume,
        }
        onceki = eski_map.get(p.ticker)
        if onceki is not None:
            satir["onceki"] = onceki
            satir["delta"] = round(p.agirlik - onceki, 2)
        satirlar.append(satir)
    return satirlar


def _hareket(r, kume: list[str]) -> dict:
    yil, ay = donem_geri(r.donem)
    eski = rapor_al(r.fon, yil, ay)
    fark = pozisyon_farki(eski, r)
    for liste in ("giren", "cikan", "artan", "azalan"):
        for p in fark[liste]:
            p["cekirdek"] = p["ticker"] in kume
    return fark


def olustur(ayar: dict | None = None, hizli: bool = False) -> dict:
    ayar = ayar or ayarlari_yukle()
    izlenen = list(ayar["izlenen_fonlar"])
    kume = list(ayar["cekirdek_kume"])
    adlar = ayar.get("fon_adlari") or {}
    pozisyonlar = dict(ayar["portfoy"]["pozisyonlar"])

    raporlar = raporlari_topla(izlenen, sessiz=True)
    seriler = _serileri_getir(izlenen, gun_tam=max(int(ayar["tefas"]["gun"]), 370), hizli=hizli)
    profil = dagilim.oku(izlenen)
    kap_islemleri = kap_islem.oku(izlenen, zorla=True)

    fonlar = []
    for kod in izlenen:
        r = raporlar.get(kod)
        seri = seriler.get(kod.upper()) or []
        ozet = _seri_ozet(seri)
        hisse_toplami = r.hisse_toplami if r else None
        hisse_payi = r.hisse_payi() if r else None
        uyari = None
        if hisse_toplami is not None and hisse_toplami > 110:
            uyari = "KAP parser bu fonda sapmış olabilir (hisse toplamı %110 üzeri)."
        # Para piyasası: KAP hisse %0 iken repo teminatı ticker sanılmasın.
        hisse_anlamli = hisse_payi is None or hisse_payi >= 1
        poz = _pozisyon_satirlari(r, kume) if hisse_anlamli else []
        if not poz and hisse_payi is not None:
            hisse_toplami = hisse_payi
        kume_ag = r.kume_agirligi(kume) if r and hisse_anlamli else None
        varlik = list(r.dagilim or []) if r else []
        fonlar.append({
            "kod": kod,
            "ad": adlar.get(kod, kod),
            "donem": r.donem if r else None,
            "sahip": float(pozisyonlar.get(kod, 0) or 0),
            "hisse_toplami": hisse_payi if (hisse_payi is not None and not hisse_anlamli) else hisse_toplami,
            "kume_agirligi": kume_ag,
            "uyari": uyari,
            "varlik_sayisi": len(poz) if poz else len([x for x in varlik if abs(x.get("yuzde") or 0) >= 0.05]),
            "pozisyonlar": poz,
            "varlik_dagilimi": varlik,
            "hareket": _hareket(r, kume) if r and hisse_anlamli else None,
            "kap_pdf": (
                f"https://storage.fintables.com/media/uploads/kap-attachments/{kod}_{r.donem.replace('-', '.')}.pdf"
                if r and r.donem else None
            ),
            **ozet,
            **(profil.get(kod.upper()) or {}),
        })

    sahip = {f: raporlar[f] for f in pozisyonlar if f in raporlar}
    m = kurallar.maruziyet_hesapla(pozisyonlar, sahip)

    hareketler = {"giren": [], "cikan": [], "artan": [], "azalan": []}
    for f in fonlar:
        h = f.get("hareket") or {}
        for anahtar in hareketler:
            for p in h.get(anahtar) or []:
                hareketler[anahtar].append({"fon": f["kod"], **p})
    for anahtar, sira in (("giren", "agirlik"), ("cikan", "agirlik"), ("artan", "delta"), ("azalan", "delta")):
        hareketler[anahtar] = sorted(
            hareketler[anahtar],
            key=lambda x: -abs(x.get(sira) or 0),
        )[:16]

    return {
        "guncelleme": dt.datetime.now().isoformat(timespec="seconds"),
        "kume": kume,
        "pozisyonlar": pozisyonlar,
        "fonlar": fonlar,
        "hareketler": hareketler,
        "ortusme": hisse_ortusme(fonlar, kume),
        "hizli": hizli,
        "tefas_durum": tefas_durum(fonlar),
        "kap_islem": kap_islemleri,
        "maruziyet": {
            "fon_toplami": m.fon_toplami,
            "hisseler": [
                {"ticker": t, "oran": round(o, 2), "cekirdek": t in kume}
                for t, o in m.sirali()[:16]
            ],
        },
    }


def kaydet(veri: dict | None = None, hizli: bool = False) -> Path:
    with _YAZ_KILIT:
        ONBELLEK.mkdir(exist_ok=True)
        veri = veri or olustur(hizli=hizli)
        _panel_yaz(veri)
    return ONIZLEME


def kap_yenile() -> dict:
    """KAP Pay Alım Satım'ı TEFAS'tan bağımsız çeker, panel.json'a yazar."""
    ayar = ayarlari_yukle()
    kap = kap_islem.oku(list(ayar["izlenen_fonlar"]), zorla=True)
    with _YAZ_KILIT:
        if ONIZLEME.exists():
            veri = json.loads(ONIZLEME.read_text(encoding="utf-8"))
            veri["kap_islem"] = kap
            _panel_yaz(veri)
    return kap


def yukle() -> dict | None:
    if not ONIZLEME.exists():
        return None
    veri = json.loads(ONIZLEME.read_text(encoding="utf-8"))
    if "tefas_durum" not in veri:
        veri["tefas_durum"] = tefas_durum(veri.get("fonlar") or [])
    import yorum as yorum_mod
    import piyasa
    veri["yorum"] = yorum_mod.yukle()
    if "kap_islem" not in veri:
        veri["kap_islem"] = {"bildirimler": []}
    veri["piyasa"] = piyasa.oku()
    return veri


