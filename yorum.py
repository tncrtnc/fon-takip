"""Günlük fon değerlendirmesi.

KAP varlık/hisse + TEFAS getiri/nakit/büyüklük + çekirdek hisse fiyatı + karar
ile izlenen fonları birbirine göre yorumlar.
OpenRouter (Claude Opus 4.8) varsa günlük dille yazar; yoksa sade sayısal özet.
Telegram'a gitmez.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yaml

from fon_takip import KOK, ONBELLEK
from risk import risk_metrikleri as _risk_metrikleri, toparlanma as _toparlanma

YOL = ONBELLEK / "yorum.json"
DURUMLAR = ("alinabilir", "bekle", "alma")
IST = ZoneInfo("Europe/Istanbul")
OPENROUTER_MODEL = "anthropic/claude-opus-4.8"

SISTEM = """Sen bu panelin günlük fon muhabirisin. Gazete ekonomi sayfası gibi yaz: kısa, net, günlük Türkçe.
DİL: Yalnız Türkiye Türkçesi. Çince/İngilizce cümle yok.
Fon ve hisse kodları (TLY, OZATD) olduğu gibi kalır.

YASAK KELİMELER (metinde geçmesin): Sortino, drawdown, downside, AUM, CV, alfa, PSR, varyans, asimetri, tail, valör, beta.
Bunların yerine:
- Sortino → "düştüğü günlere göre kazanç ne kadar temiz"
- max drawdown → "zirveden en derin düşüş"
- toparlanma → "o çukurdan çıkmak için gereken kazanç"
- AUM / büyüklük delta → "fondaki toplam para (yeni yatırımcı; senin payının kazancı değil)"
- alfa → "borsadan ne kadar iyi/kötü"
- tek hisse / küme → "paranın kaçı tek isimde / aynı grupta"

İKİ BÜYÜMEYİ KARIŞTIRMA:
1) Pay kazancı = 100 liralık payın kaç lira ettiği (getiri.haftalik / aylik).
2) Fondaki toplam para = içeri giren veya çıkan yatırımcı parası. Bu kâr değildir.
Örnek: "THF payı bir haftada %3,7 kazandı. Aynı hafta fona o kadar yeni para girdi ki fondaki toplam para %40,9 şişti — bu senin kârın değil. Yönetici aynı hisseleri daha pahalı almak zorunda kalabilir."

Her fon kartında anlat: (1) payın ne kazandığı, (2) en kötü düşüş ve toparlanması, (3) para tek hissede mi yığılmış, (4) fona para giriyor mu çıkıyor mu ve bunun anlamı, (5) yöneticinin ana bahsi değişmiş mi.
Sayı uydurma. Brief'te yoksa yazma. Brief'teki yüzde/puan dışına yeni nicel iddia ekleme.
Hashtag yok. Yatırım tavsiyesi değildir.

ozet: 4-6 cümle, bugünün hikâyesi. Hangi fon temiz kazanmış, hangisine para dolmuş, hangisinden para çıkmış.
tema: tek düz cümle, jargon yok.
fikir: 4-6 cümle — okuyan neye dikkat etsin.
ekonomi: borsa, dolar, altın; sokak dili 2-4 cümle.
akis: kim fona para koydu, kim çekti; KAP varsa sade anlat 2-4 cümle.
durum: karar.fon_sinyal ile aynı (yapilabilir→alinabilir, uygun_degil→alma).
alinabilir eşiği geçti demektir, al tavsiyesi değildir. "Alınabilir" yazma; "eşik üstü" de.
gerekce: 4-7 düz cümle; en az üç sayı; jargonsuz.
baglam: 1-2 cümle, "peki bu ne anlama geliyor?"
hisseler: en büyük 1-3 hisse, yüzde, bu hafta ne olmuş.

Yalnız JSON:
{
  "ozet": "...",
  "tema": "...",
  "fikir": "...",
  "ekonomi": "...",
  "akis": "...",
  "fonlar": [
    {
      "kod": "TLY",
      "durum": "bekle",
      "baslik": "...",
      "gerekce": "...",
      "baglam": "...",
      "hisseler": "..."
    }
  ]
}
Her izlenen fon için bir kayıt."""


def bu_gun(gun: dt.date | None = None) -> str:
    g = gun or dt.datetime.now(IST).date()
    return g.isoformat()


def bu_hafta(gun: dt.date | None = None) -> str:
    """Eski testler için ISO hafta; günlük önbellek bu_gun kullanır."""
    g = gun or dt.datetime.now(IST).date()
    yil, hafta, _ = g.isocalendar()
    return f"{yil}-W{hafta:02d}"


def yukle() -> dict | None:
    if not YOL.exists():
        return None
    try:
        return json.loads(YOL.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def kaydet(kayit: dict) -> Path:
    ONBELLEK.mkdir(exist_ok=True)
    YOL.write_text(json.dumps(kayit, ensure_ascii=False, indent=2), encoding="utf-8")
    return YOL


def _ayar() -> dict:
    try:
        ham = yaml.safe_load((KOK / "config.yaml").read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        ham = {}
    return dict(ham.get("yorum") or {})


def ozet_kur(veri: dict) -> dict:
    """Modele gidecek sıkıştırılmış sayı seti — getiri + risk + varlık + hisse + nakit/takas."""
    hisse_fiyat = _hisse_fiyat_harita(veri)
    fonlar = []
    for f in veri.get("fonlar") or []:
        poz = f.get("pozisyonlar") or []
        hareket = f.get("hareket") or {}
        bg = f.get("buyukluk_gecmis") or {}
        giren = f.get("giren_para")
        buyuk = f.get("buyukluk")
        nakit_pay = None
        if giren is not None and buyuk and buyuk > 0:
            nakit_pay = round(giren / buyuk * 100, 3)
        risk = _risk_metrikleri(f)
        getiri = {
            "gunluk": f.get("gunluk"),
            "haftalik": f.get("haftalik"),
            "aylik": f.get("aylik"),
            "uc_aylik": f.get("uc_aylik"),
            "ytd": f.get("ytd"),
            "yillik": f.get("yillik"),
            "drawdown": f.get("drawdown"),
        }
        if risk:
            getiri["risk"] = risk
        fonlar.append({
            "kod": f.get("kod"),
            "ad": f.get("ad"),
            "kategori": f.get("kategori"),
            "kap_donem": f.get("donem"),
            "hisse_toplami": f.get("hisse_toplami"),
            "kume_agirligi": f.get("kume_agirligi"),
            "varlik_sayisi": f.get("varlik_sayisi"),
            "varlik": _varlik_ozet(f),
            "getiri": getiri,
            "nakit": {
                "giren_para": giren,
                "kisi_delta": f.get("kisi_delta"),
                "kisi": f.get("kisi"),
                "buyukluk": buyuk,
                "nakit_aum_pct": nakit_pay,
                "buyukluk_delta_dun": bg.get("delta_dun"),
                "buyukluk_delta_hafta": bg.get("delta_hafta"),
            },
            "en_buyukler": [
                _pozisyon_ozet(p, hisse_fiyat) for p in poz[:6]
            ],
            "giren": [
                {"ticker": x.get("ticker"), "agirlik": x.get("agirlik"), "cekirdek": bool(x.get("cekirdek"))}
                for x in (hareket.get("giren") or [])[:5]
            ],
            "cikan": [
                {"ticker": x.get("ticker"), "agirlik": x.get("agirlik"), "cekirdek": bool(x.get("cekirdek"))}
                for x in (hareket.get("cikan") or [])[:5]
            ],
            "artan": [
                {"ticker": x.get("ticker"), "delta": x.get("delta"), "agirlik": x.get("agirlik")}
                for x in (hareket.get("artan") or [])[:4]
            ],
            "azalan": [
                {"ticker": x.get("ticker"), "delta": x.get("delta"), "agirlik": x.get("agirlik")}
                for x in (hareket.get("azalan") or [])[:4]
            ],
        })
    karar = veri.get("karar") or {}
    piyasa = veri.get("piyasa") or {}
    kap = veri.get("kap_islem") or {}
    bildirimler = []
    for b in (kap.get("bildirimler") or [])[:10]:
        bildirimler.append({
            "hisse": b.get("hisse"),
            "fonlar": b.get("fonlar"),
            "islem_tarihi": b.get("islem_tarihi"),
            "yayin": b.get("yayin"),
            "delta": b.get("delta"),
            "onceki": b.get("onceki"),
            "sonraki": b.get("sonraki"),
            "ozet": b.get("ozet"),
        })
    ortusme = []
    for x in (veri.get("ortusme") or [])[:10]:
        ortusme.append({
            "ticker": x.get("ticker"),
            "fon_sayisi": x.get("fon_sayisi"),
            "cekirdek": bool(x.get("cekirdek")),
            "toplam": x.get("toplam"),
            "fonlar": [
                {"fon": f.get("fon"), "agirlik": f.get("agirlik")}
                for f in (x.get("fonlar") or [])[:6]
            ],
            "fiyat": hisse_fiyat.get((x.get("ticker") or "").upper()),
        })
    return {
        "gun": bu_gun(),
        "tefas": veri.get("tefas_durum"),
        "cekirdek_kume": list(veri.get("kume") or []),
        "analiz_rehberi": (
            "getiri.haftalik/aylik = PAY FİYATI kazancı. nakit.buyukluk_delta_* = FONDAKİ TOPLAM PARA "
            "(giren/çıkan yatırımcı); kazanç değildir. İkisini ayrı cümlede yaz, 'büyüdü' dersen hangisi "
            "olduğunu söyle. (1) risk, (2) varlık, (3) hisse Δ, (4) büyüklük vs getiri, (5) KAP, (6) BİST."
        ),
        "fonlar": fonlar,
        "ortusme": ortusme,
        "piyasa": {
            "guncelleme": piyasa.get("guncelleme"),
            "kalemler": [
                {"kod": k.get("kod"), "ad": k.get("ad"), "fiyat": k.get("fiyat"), "degisim": k.get("degisim")}
                for k in (piyasa.get("kalemler") or [])
            ],
        },
        "kap_akis": {
            "guncelleme": kap.get("guncelleme"),
            "bildirimler": bildirimler,
        },
        "karar": {
            "benchmark": karar.get("benchmark") or {},
            "cekirdek": [
                {
                    "ticker": x.get("ticker"),
                    "fiyat": x.get("fiyat"),
                    "gunluk": x.get("gunluk"),
                    "haftalik": x.get("haftalik"),
                    "aylik": x.get("aylik"),
                    "fiyat_notu": x.get("fiyat_notu"),
                }
                for x in (karar.get("cekirdek") or [])[:10]
            ],
            "fon_sinyal": [
                {
                    "kod": x.get("kod"),
                    "sinyal": x.get("sinyal"),
                    "sinif": x.get("sinif"),
                    "sinif_ad": x.get("sinif_ad"),
                    "alfa_haftalik": (x.get("alfa") or {}).get("haftalik"),
                    "alfa_aylik": (x.get("alfa") or {}).get("aylik"),
                    "top1": x.get("top1"),
                    "kume": x.get("kume"),
                    "hisse_agirligi": x.get("hisse_agirligi"),
                    "sortino": x.get("sortino"),
                    "max_drawdown": x.get("max_drawdown"),
                    "sortino_uc_ay": x.get("sortino_uc_ay"),
                    "aum_delta_hafta": x.get("aum_delta_hafta"),
                    "tez": x.get("tez"),
                    "eksikler": x.get("eksikler") or [],
                    "bilesen": x.get("bilesen"),
                    "uyarilar": x.get("uyarilar") or [],
                    "neden": x.get("neden"),
                }
                for x in (karar.get("fonlar") or [])
            ],
            "ozet": karar.get("ozet") or {},
        },
    }


def _hisse_fiyat_harita(veri: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for x in ((veri.get("karar") or {}).get("cekirdek") or []):
        t = (x.get("ticker") or "").upper()
        if not t:
            continue
        out[t] = {
            "fiyat": x.get("fiyat"),
            "gunluk": x.get("gunluk"),
            "haftalik": x.get("haftalik"),
            "aylik": x.get("aylik"),
        }
    return out


def _varlik_ozet(f: dict) -> list[dict]:
    out = []
    for x in f.get("varlik_dagilimi") or []:
        y = x.get("yuzde")
        if y is None or abs(float(y)) < 0.5:
            continue
        out.append({"kod": x.get("kod"), "ad": x.get("ad"), "yuzde": y})
    out.sort(key=lambda r: -abs(float(r.get("yuzde") or 0)))
    return out[:8]


def _pozisyon_ozet(p: dict, hisse_fiyat: dict[str, dict]) -> dict:
    t = (p.get("ticker") or "").upper()
    satir = {
        "ticker": t,
        "agirlik": p.get("agirlik"),
        "cekirdek": bool(p.get("cekirdek")),
    }
    if p.get("onceki") is not None:
        satir["onceki"] = p.get("onceki")
    if p.get("delta") is not None:
        satir["delta"] = p.get("delta")
    fx = hisse_fiyat.get(t)
    if fx:
        satir["fiyat_gunluk"] = fx.get("gunluk")
        satir["fiyat_haftalik"] = fx.get("haftalik")
        satir["fiyat_aylik"] = fx.get("aylik")
    return satir


def _pct_yazi(v, basamak: int = 1) -> str:
    if v is None:
        return "yok"
    isaret = "+" if v > 0 else ""
    return f"%{isaret}{v:.{basamak}f}"


def _tl_yazi(n) -> str:
    if n is None:
        return "yok"
    absn = abs(n)
    if absn >= 1e9:
        s = f"{absn / 1e9:.1f} milyar ₺"
    elif absn >= 1e6:
        s = f"{absn / 1e6:.0f} milyon ₺"
    else:
        s = f"{absn:,.0f} ₺".replace(",", ".")
    if n > 0:
        return "+" + s
    if n < 0:
        return "−" + s
    return s


_KARAR_DURUM = {"yapilabilir": "alinabilir", "bekle": "bekle", "uygun_degil": "alma"}


def _durum_kural(f: dict, bench: dict | None = None) -> str:
    """Rozet ile aynı skor — yorum kartı karar kartını tersine çevirmez."""
    from karar import _ayar, fon_sinyal

    esik = dict((_ayar().get("esikler") or {}))
    s = fon_sinyal(f, bench or {}, esik)
    return _KARAR_DURUM.get(s.get("sinyal") or "", "bekle")


def _kural_fon(f: dict, hisse_fiyat: dict[str, dict] | None = None) -> dict:
    from karar import fon_sinif, SINIF_AD

    hisse_fiyat = hisse_fiyat or {}
    poz = f.get("pozisyonlar") or []
    top = poz[:3]
    hisse_parca = []
    for p in top:
        t = (p.get("ticker") or "").upper()
        parca = f"{t} %{p.get('agirlik')}"
        if p.get("cekirdek"):
            parca += " (çekirdek)"
        if p.get("delta") is not None:
            parca += f" Δ{_pct_yazi(p.get('delta'))}"
        fx = hisse_fiyat.get(t) or {}
        if fx.get("haftalik") is not None:
            parca += f" hisse 1h {_pct_yazi(fx.get('haftalik'))}"
        hisse_parca.append(parca)
    hisse_txt = ", ".join(hisse_parca) or "KAP hisse satırı yok"
    durum = _durum_kural(f)
    sinif = fon_sinif(f)
    tur = SINIF_AD[sinif]
    if sinif in ("para_piyasasi", "borclanma"):
        basliklar = {
            "alinabilir": f"{tur}: likidite uygun",
            "bekle": f"{tur}: bekle",
            "alma": f"{tur}: uygun değil",
        }
        neden = {
            "alinabilir": "Likidite uygun: faiz/mevduat tarafı düzenli; para piyasasında sürpriz yok.",
            "bekle": "Bekle: para piyasasında net bir yön yok.",
            "alma": "Alma: para piyasasında eksi getiri veya belirgin para çıkışı var.",
        }[durum]
    else:
        basliklar = {
            "alinabilir": f"{tur}: eşik üstü",
            "bekle": f"{tur}: bekle",
            "alma": f"{tur}: uygun değil",
        }
        neden = {
            "alinabilir": "Eşik üstü: kazanç düzgün gelmiş, para tek hissede yığılmamış.",
            "bekle": "Bekle: kazanç ile fondaki para hareketi aynı yöne bakmıyor.",
            "alma": "Alma: ya düşüş derin, ya para tek isimde, ya da fona/fondan para akışı bozuyor.",
        }[durum]

    varlik = _varlik_ozet(f)
    varlik_txt = ", ".join(f"{x['ad']} %{x['yuzde']}" for x in varlik[:4]) if varlik else ""
    giren = f.get("giren_para")
    buyuk = f.get("buyukluk")
    nakit_pay = None
    if giren is not None and buyuk and buyuk > 0:
        nakit_pay = giren / buyuk * 100
    bg = f.get("buyukluk_gecmis") or {}

    parcalar = [
        neden,
        f"Payın kazancı: bugün {_pct_yazi(f.get('gunluk'), 2)}, 1 hafta {_pct_yazi(f.get('haftalik'))}, 1 ay {_pct_yazi(f.get('aylik'))}.",
    ]
    risk = _risk_metrikleri(f)
    if risk and risk.get("max_drawdown") is not None:
        satir = f"Zirveden en derin düşüş {_pct_yazi(risk.get('max_drawdown'))}"
        topar = risk.get("toparlanma_gerekli")
        if topar:
            satir += f"; oradan başa dönmek için yaklaşık {_pct_yazi(topar)} kazanç gerekir"
        so = risk.get("sortino_benzeri")
        if so is not None:
            if so >= 1.5:
                kalite = "kazanç, düştüğü günlere göre temiz"
            elif so >= 0.7:
                kalite = "kazanç orta kalitede"
            else:
                kalite = "kazanç, ara ara yenen kayıplarla gelmiş"
            satir += f" ({kalite})"
        parcalar.append(satir + ".")
    if varlik_txt:
        parcalar.append(f"İçinde ne var: {varlik_txt}.")
    if giren is not None:
        if giren > 0:
            yon = "fona para girdi"
        elif giren < 0:
            yon = "fondan para çıktı"
        else:
            yon = "para hareketi yok"
        nakit_satir = f"Bugün {yon}: {_tl_yazi(giren)} — bu senin kârın değil, yatırımcı girişi/çıkışı"
        if nakit_pay is not None:
            nakit_satir += f" (toplam paranın {_pct_yazi(nakit_pay, 2)}’si)"
        kisi = f.get("kisi_delta") or 0
        if kisi:
            nakit_satir += f", yatırımcı sayısı {kisi:+d}"
        parcalar.append(nakit_satir.replace("+−", "−") + ".")
    if bg.get("delta_hafta") is not None:
        parcalar.append(
            f"Fondaki toplam para 1 haftada {_pct_yazi(bg.get('delta_hafta'))} "
            f"(pay kazancı değil; içeri giren veya çıkan para)."
        )
    elif bg.get("delta_dun") is not None:
        parcalar.append(
            f"Fondaki toplam para dün {_pct_yazi(bg.get('delta_dun'))} (pay kazancı değil)."
        )
    if top and sinif not in ("para_piyasasi", "borclanma"):
        parcalar.append(f"En büyük hisseler: {hisse_txt}.")
    kume = f.get("kume_agirligi")
    if sinif not in ("para_piyasasi", "borclanma") and kume:
        parcalar.append(f"Aynı grup hisselerde paranın %{kume:.0f}’i duruyor.")
    hareket = f.get("hareket") or {}
    giren_h = hareket.get("giren") or []
    cikan_h = hareket.get("cikan") or []
    if giren_h or cikan_h:
        g_txt = ", ".join(x.get("ticker") for x in giren_h[:3])
        c_txt = ", ".join(x.get("ticker") for x in cikan_h[:3])
        if g_txt or c_txt:
            parcalar.append(
                f"Yönetici bu dönemde {('almış: ' + g_txt) if g_txt else 'yeni hisse almamış'}"
                f"{(', satmış: ' + c_txt) if c_txt else ''}."
            )
    gerekce = " ".join(parcalar)
    baglam = ""
    if sinif in ("para_piyasasi", "borclanma"):
        baglam = "Bu fon hisse fonu değil; borsanın günlük sallantısıyla kıyaslanmaz. Asıl işi nakit ve faizi düzgün taşımaktır."
    elif kume and kume >= 40:
        baglam = (
            f"Paranın yaklaşık %{kume:.0f}’i birbirine bağlı birkaç hissede. "
            "O isimler düşünce fon da birlikte düşer."
        )
    elif (giren or 0) < 0 and (f.get("haftalik") or 0) > 2:
        baglam = "Pay yükselmiş olsa da yatırımcı fondan çıkıyor. Kazanç kâğıt üstünde; içeride para azalıyor."
    else:
        dusen = [
            p for p in top
            if (hisse_fiyat.get((p.get("ticker") or "").upper()) or {}).get("haftalik") is not None
            and (hisse_fiyat.get((p.get("ticker") or "").upper()) or {}).get("haftalik") < -3
        ]
        if dusen:
            baglam = (
                "En büyük hisseler bu hafta düşmüş; fonun kazancını onlar çekiyor: "
                + ", ".join((p.get("ticker") or "") for p in dusen[:2]) + "."
            )
    return {
        "kod": f.get("kod"),
        "durum": durum,
        "baslik": basliklar[durum],
        "gerekce": gerekce,
        "yorum": gerekce,
        "baglam": baglam,
        "hisseler": hisse_txt,
    }


def _kural_ekonomi(veri: dict) -> str:
    kalemler = ((veri.get("piyasa") or {}).get("kalemler") or [])
    if not kalemler:
        bench = ((veri.get("karar") or {}).get("benchmark") or {})
        if bench.get("gunluk") is not None:
            return (
                f"BİST 100 gün {_pct_yazi(bench.get('gunluk'))}, "
                f"1 hafta {_pct_yazi(bench.get('haftalik'))}. "
                "Kur/altın satırı yok; yalnız endeks bağlamı kullanıldı."
            )
        return "Piyasa özeti yok; ekonomi bağlamı sınırlı."
    parca = []
    for k in kalemler:
        if k.get("degisim") is None:
            continue
        parca.append(f"{k.get('ad') or k.get('kod')} {_pct_yazi(k.get('degisim'))}")
    cek = ((veri.get("karar") or {}).get("cekirdek") or [])
    hisse_parca = []
    for h in cek[:4]:
        if h.get("haftalik") is None:
            continue
        hisse_parca.append(f"{h.get('ticker')} 1h {_pct_yazi(h.get('haftalik'))}")
    metin = "Bugün piyasada: " + "; ".join(parca[:6]) + "."
    if hisse_parca:
        metin += " Takip edilen hisseler (1 hafta): " + "; ".join(hisse_parca) + "."
    return metin


def _kural_akis(veri: dict) -> str:
    kap = veri.get("kap_islem") or {}
    bildirimler = kap.get("bildirimler") or []
    fonlar = veri.get("fonlar") or []
    giren = sorted(fonlar, key=lambda f: -(f.get("giren_para") or 0))
    cikan = sorted(fonlar, key=lambda f: (f.get("giren_para") or 0))
    parca = []
    if giren and (giren[0].get("giren_para") or 0) > 0:
        g0 = giren[0]
        pay = ""
        if g0.get("buyukluk"):
            pay = f", fondaki paranın {_pct_yazi((g0.get('giren_para') or 0) / g0['buyukluk'] * 100, 2)}’si"
        parca.append(f"En çok para {g0.get('kod')}’ye girdi ({_tl_yazi(g0.get('giren_para'))}{pay}).")
    if cikan and (cikan[0].get("giren_para") or 0) < 0:
        c0 = cikan[0]
        pay = ""
        if c0.get("buyukluk"):
            pay = f", fondaki paranın {_pct_yazi((c0.get('giren_para') or 0) / c0['buyukluk'] * 100, 2)}’si"
        parca.append(f"En çok para {c0.get('kod')}’den çıktı ({_tl_yazi(c0.get('giren_para'))}{pay}).")
    buyuk_deg = [
        f for f in fonlar
        if ((f.get("buyukluk_gecmis") or {}).get("delta_dun") or 0) != 0
    ]
    if buyuk_deg:
        buyuk_deg.sort(key=lambda f: abs((f.get("buyukluk_gecmis") or {}).get("delta_dun") or 0), reverse=True)
        b0 = buyuk_deg[0]
        parca.append(
            f"Dün fondaki toplam para en çok {b0.get('kod')}’de değişti: "
            f"{_pct_yazi((b0.get('buyukluk_gecmis') or {}).get('delta_dun'))} (kazanç değil)."
        )
    if bildirimler:
        ornek = []
        for b in bildirimler[:4]:
            hisse = b.get("hisse") or "?"
            delta = b.get("delta")
            fonlar_b = ",".join(b.get("fonlar") or []) or "—"
            ornek.append(f"{hisse} Δ{_pct_yazi(delta)} ({fonlar_b})")
        parca.append("Kurucunun şirket payı (fonun hisse ağırlığı değil): " + "; ".join(ornek) + ".")
    else:
        parca.append("Bu pencerede taze alım-satım bildirimi yok.")
    return " ".join(parca)


def kural_uret(veri: dict) -> dict:
    """API yokken aynı şemada sayısal özet."""
    hisse_fiyat = _hisse_fiyat_harita(veri)
    fon_yorum = [_kural_fon(f, hisse_fiyat) for f in (veri.get("fonlar") or [])]
    sirali = sorted(fon_yorum, key=lambda x: DURUMLAR.index(x["durum"]))
    alinabilir = [x["kod"] for x in sirali if x["durum"] == "alinabilir"]
    beklenen = [x["kod"] for x in sirali if x["durum"] == "bekle"]
    alinan = [x["kod"] for x in sirali if x["durum"] == "alma"]
    ozet = (
        "Bugün payın kazancı ile fondaki toplam parayı ayrı tut. "
        "Pay yükselse bile fona yeni para dolması veya fondan para çıkması, "
        "yarın aynı kazancın gelmeyeceğini söyleyebilir. "
        "Tek hisseye yığılmış fonu ‘çeşitli sepet’ gibi okuma."
    )
    fikir_parca = []
    if alinabilir:
        fikir_parca.append("Eşik üstü: " + ", ".join(alinabilir) + ".")
    if beklenen:
        fikir_parca.append("Beklemek mantıklı görünenler: " + ", ".join(beklenen) + ".")
    if alinan:
        fikir_parca.append("Şu an zorlayanlar: " + ", ".join(alinan) + ".")
    if not fikir_parca:
        fikir_parca.append("Fonlar birbirine yakın; aceleye gerek yok.")
    return {
        "gun": bu_gun(),
        "hafta": bu_hafta(),
        "tarih": dt.datetime.now(IST).isoformat(timespec="seconds"),
        "kaynak": "kural",
        "model": None,
        "ozet": ozet,
        "tema": "Payın kazancı ayrı, fona giren para ayrı",
        "fikir": " ".join(fikir_parca),
        "ekonomi": _kural_ekonomi(veri),
        "akis": _kural_akis(veri),
        "uyari": "Yatırım tavsiyesi değildir. İzlenen fonlar içindeki göreli okumadır.",
        "fonlar": fon_yorum,
    }


def _json_cek(metin: str) -> dict:
    metin = (metin or "").strip()
    metin = re.sub(r"<think>.*?</think>", "", metin, flags=re.S)
    if metin.startswith("```"):
        metin = re.sub(r"^```(?:json)?\s*", "", metin)
        metin = re.sub(r"\s*```$", "", metin)
    try:
        return json.loads(metin)
    except json.JSONDecodeError:
        a, b = metin.find("{"), metin.rfind("}")
        if a >= 0 and b > a:
            return json.loads(metin[a : b + 1])
        raise


def _normalize_durum(s: str) -> str:
    s = (s or "").strip().lower().replace("ı", "i").replace("ş", "s")
    s = s.replace("alınabilir", "alinabilir").replace("artır", "artir")
    if s in DURUMLAR:
        return s
    harita = {
        "artir": "alinabilir", "al": "alinabilir", "ekle": "alinabilir",
        "tut": "bekle", "izle": "bekle", "koru": "bekle", "notr": "bekle",
        "azalt": "alma", "sat": "alma", "cik": "alma",
    }
    return harita.get(s, "bekle")


def _doldur(model_sonuc: dict, veri: dict, kaynak: str, model: str | None) -> dict:
    by = {(f.get("kod") or "").upper(): f for f in (model_sonuc.get("fonlar") or [])}
    hisse_fiyat = _hisse_fiyat_harita(veri)
    fonlar = []
    for f in veri.get("fonlar") or []:
        kod = (f.get("kod") or "").upper()
        aday = by.get(kod) or _kural_fon(f, hisse_fiyat)
        yedek = _kural_fon(f, hisse_fiyat)
        gerekce = (aday.get("gerekce") or aday.get("yorum") or "").strip() or yedek["gerekce"]
        baglam = (aday.get("baglam") or "").strip() or (yedek.get("baglam") or "")
        bench = ((veri.get("karar") or {}).get("benchmark") or {})
        fonlar.append({
            "kod": kod,
            "durum": _durum_kural(f, bench),
            "baslik": (aday.get("baslik") or "").strip() or yedek["baslik"],
            "gerekce": gerekce,
            "yorum": gerekce,
            "baglam": baglam,
            "hisseler": (aday.get("hisseler") or "").strip() or yedek["hisseler"],
        })
    yedek_tam = kural_uret(veri)
    return {
        "gun": bu_gun(),
        "hafta": bu_hafta(),
        "tarih": dt.datetime.now(IST).isoformat(timespec="seconds"),
        "kaynak": kaynak,
        "model": model,
        "ozet": (model_sonuc.get("ozet") or "").strip() or yedek_tam["ozet"],
        "tema": (model_sonuc.get("tema") or "").strip() or yedek_tam["tema"],
        "fikir": (model_sonuc.get("fikir") or "").strip() or yedek_tam["fikir"],
        "ekonomi": (model_sonuc.get("ekonomi") or "").strip() or yedek_tam["ekonomi"],
        "akis": (model_sonuc.get("akis") or "").strip() or yedek_tam["akis"],
        "uyari": "Yatırım tavsiyesi değildir. Yalnız bu panelin KAP/TEFAS/piyasa verisine dayanır.",
        "fonlar": fonlar,
    }


def _dotenv() -> None:
    """Panel restart olmadan .env'deki yeni anahtarı okur. Değeri yazdırmaz."""
    yol = KOK / ".env"
    if not yol.exists():
        return
    try:
        for satir in yol.read_text(encoding="utf-8").splitlines():
            s = satir.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, _, v = s.partition("=")
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and v and not (os.environ.get(k) or "").strip():
                os.environ[k] = v
    except Exception:  # noqa: BLE001
        return


def _http_json(r: requests.Response, ad: str) -> dict:
    if r.status_code >= 400:
        raise RuntimeError(f"{ad} HTTP {r.status_code}: {(r.text or '')[:120]}")
    return r.json()


def _anthropic(brief: dict, model: str) -> dict:
    key = os.getenv("ANTHROPIC_API_KEY") or ""
    if not key.strip():
        raise RuntimeError("ANTHROPIC_API_KEY yok")
    kullanici = (
        "Aşağıdaki JSON veriyi Türkçe analiz et. "
        "Yanıttaki tüm metin alanları Türkiye Türkçesi olmalı; Çince yazma.\n\n"
        + json.dumps(brief, ensure_ascii=False)
    )
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": key.strip(),
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": 2500,
            "system": SISTEM,
            "messages": [{"role": "user", "content": kullanici}],
        },
        timeout=90,
    )
    parcalar = _http_json(r, "anthropic").get("content") or []
    metin = "".join(p.get("text") or "" for p in parcalar if p.get("type") == "text")
    return _json_cek(metin)


def _openai_uyumlu(
    brief: dict,
    model: str,
    key: str,
    url: str,
    ad: str,
    extra_headers: dict | None = None,
    json_nesne: bool = True,
    extra_govde: dict | None = None,
) -> dict:
    if not key.strip():
        raise RuntimeError(f"{ad} anahtarı yok")
    baslik = {
        "Authorization": f"Bearer {key.strip()}",
        "content-type": "application/json",
    }
    if extra_headers:
        baslik.update(extra_headers)
    kullanici = (
        "Aşağıdaki JSON veriyi Türkçe analiz et. "
        "Yanıttaki tüm metin alanları Türkiye Türkçesi olmalı; Çince yazma.\n\n"
        + json.dumps(brief, ensure_ascii=False)
    )
    govde: dict = {
        "model": model,
        "temperature": 0.3,
        "max_tokens": 8192,
        "messages": [
            {"role": "system", "content": SISTEM},
            {"role": "user", "content": kullanici},
        ],
    }
    if json_nesne:
        govde["response_format"] = {"type": "json_object"}
    if extra_govde:
        govde.update(extra_govde)
    r = requests.post(url, headers=baslik, json=govde, timeout=(10, 120))
    ham = _http_json(r, ad)
    secim = (ham.get("choices") or [{}])[0]
    mesaj = secim.get("message") or {}
    metin = mesaj.get("content")
    if isinstance(metin, list):
        metin = "".join(
            (p.get("text") or "") if isinstance(p, dict) else str(p) for p in metin
        )
    if not (metin or "").strip():
        metin = mesaj.get("reasoning") or mesaj.get("reasoning_content") or ""
    if not (metin or "").strip():
        usage = ham.get("usage") or {}
        details = usage.get("completion_tokens_details") or {}
        raise RuntimeError(
            f"{ad} boş içerik (finish={secim.get('finish_reason')}, "
            f"completion={usage.get('completion_tokens')}, "
            f"reasoning={details.get('reasoning_tokens')})"
        )
    return _json_cek(metin)


def _openai(brief: dict, model: str) -> dict:
    return _openai_uyumlu(
        brief, model, os.getenv("OPENAI_API_KEY") or "",
        "https://api.openai.com/v1/chat/completions", "openai",
    )


def _openrouter(brief: dict, model: str) -> dict:
    # DeepSeek V4 Flash reasoning token'ları max_tokens'tan düşer; düşük effort +
    # yüksek tavan olmadan content boş (finish=length) kalabiliyor.
    extra: dict = {"max_tokens": 8000}
    if "deepseek" in (model or "").lower():
        extra["max_tokens"] = 16000
        extra["reasoning"] = {"effort": "low", "exclude": True}
    return _openai_uyumlu(
        brief, model, os.getenv("OPENROUTER_API_KEY") or "",
        "https://openrouter.ai/api/v1/chat/completions", "openrouter",
        extra_headers={
            "HTTP-Referer": "http://192.168.1.113:5052",
            "X-Title": "Fon Takip",
        },
        json_nesne=False,
        extra_govde=extra,
    )


def _model_cagir(brief: dict, ayar: dict) -> tuple[dict, str, str]:
    _dotenv()
    sag = str(ayar.get("saglayici") or "auto").lower()
    model = (ayar.get("model") or "").strip()
    anthro = bool((os.getenv("ANTHROPIC_API_KEY") or "").strip())
    openai = bool((os.getenv("OPENAI_API_KEY") or "").strip())
    orouter = bool((os.getenv("OPENROUTER_API_KEY") or "").strip())

    if sag == "kural":
        raise RuntimeError("kural")
    if sag == "auto":
        if orouter:
            sag = "openrouter"
        elif anthro:
            sag = "anthropic"
        elif openai:
            sag = "openai"
        else:
            raise RuntimeError("anahtar yok")

    if sag == "openrouter":
        m = model or OPENROUTER_MODEL
        return _openrouter(brief, m), "openrouter", m
    if sag == "anthropic":
        m = model or "claude-sonnet-4-6"
        return _anthropic(brief, m), "anthropic", m
    if sag == "openai":
        m = model or "gpt-4.1-mini"
        return _openai(brief, m), "openai", m
    raise RuntimeError(f"bilinmeyen saglayici: {sag}")


def uret(veri: dict | None = None, force: bool = False) -> dict:
    """Günlük kaydı üretir. Aynı İstanbul gününde force olmadan eskisini döner."""
    ayar = _ayar()
    if ayar.get("aktif") is False:
        mevcut = yukle()
        if mevcut:
            return mevcut
        raise RuntimeError("yorum kapalı")

    mevcut = yukle()
    if mevcut and (mevcut.get("gun") or "") == bu_gun() and not force:
        return mevcut

    if veri is None:
        import snapshot
        veri = snapshot.yukle()
        if veri is None:
            snapshot.kaydet(hizli=True)
            veri = snapshot.yukle()
        if veri is None:
            raise RuntimeError("panel verisi yok")

    if not veri.get("karar"):
        try:
            import karar as karar_mod
            veri = {**veri, "karar": karar_mod.oku(veri)}
        except Exception:  # noqa: BLE001
            pass

    if not veri.get("piyasa"):
        try:
            import piyasa as piyasa_mod
            veri = {**veri, "piyasa": piyasa_mod.oku()}
        except Exception:  # noqa: BLE001
            pass

    brief = ozet_kur(veri)
    try:
        ham, kaynak, model = _model_cagir(brief, ayar)
        kayit = _doldur(ham, veri, kaynak, model)
    except Exception as e:  # noqa: BLE001
        kayit = kural_uret(veri)
        kayit["yedek_neden"] = str(e)[:180]
    kaydet(kayit)
    return kayit
