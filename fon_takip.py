#!/usr/bin/env python3
"""
Fon yogunlasma ve cikis takibi.

Kullanim:
    python fon_takip.py rapor          # tek seferlik durum ozeti (ekrana)
    python fon_takip.py kontrol        # kurallari calistir, yeni alarmlari Telegram'a at
    python fon_takip.py yenile         # 1 yıllık TEFAS'ı baştan çek (yavaş)
    python fon_takip.py gunluk         # son 28 gün + hisse fiyatı (hızlı)
    python fon_takip.py yorum          # günlük KAP/TEFAS değerlendirmesi
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

import requests
import yaml

import bildirim
import kurallar
import spk as spk_modul
import tefas
from portfoy import Rapor, donem_geri, metinden_ayristir, pdf_metni, pozisyon_farki

KOK = Path(__file__).parent
AYAR_YOLU = KOK / "config.yaml"
ONBELLEK = KOK / ".onbellek"
DURUM_YOLU = KOK / ".durum.json"

# KAP portfoy dagilim raporu. Fintables ayna; yoksa KAP.org ek PDF.
RAPOR_URL = "https://storage.fintables.com/media/uploads/kap-attachments/{fon}_{yil}.{ay:02d}.pdf"
KAP_BILDIRIM = "https://www.kap.org.tr/tr/Bildirim/{oid}"
KAP_DOSYA = "https://www.kap.org.tr/tr/api/file/download/{fid}"
DAGILIM_GECMIS = "https://api.dagilimraporu.com/history/{yil}/{ay:02d}?v=2"
BASLIKLAR = {"User-Agent": "Mozilla/5.0"}


# ---------------------------------------------------------------- yardimcilar

def ayarlari_yukle() -> dict:
    if not AYAR_YOLU.exists():
        sys.exit(f"config.yaml bulunamadı: {AYAR_YOLU}")
    return yaml.safe_load(AYAR_YOLU.read_text(encoding="utf-8"))


def durumu_yukle() -> dict:
    if DURUM_YOLU.exists():
        return json.loads(DURUM_YOLU.read_text(encoding="utf-8"))
    return {"gonderilen": {}}


def durumu_kaydet(durum: dict) -> None:
    DURUM_YOLU.write_text(json.dumps(durum, ensure_ascii=False, indent=2), encoding="utf-8")


def _pdf_bayt(ham: bytes) -> bytes | None:
    bas = ham.find(b"%PDF")
    if bas < 0:
        return None
    ham = ham[bas:]
    son = ham.rfind(b"%%EOF")
    if son >= 0:
        ham = ham[: son + 5]
    return ham


def _kap_dosya(oid: int) -> bytes | None:
    try:
        sayfa = requests.get(KAP_BILDIRIM.format(oid=oid), headers=BASLIKLAR, timeout=25)
        if sayfa.status_code != 200:
            return None
        m = re.search(r"/tr/api/file/download/([a-f0-9]+)", sayfa.text)
        if not m:
            return None
        c = requests.get(KAP_DOSYA.format(fid=m.group(1)), headers=BASLIKLAR, timeout=40)
        if c.status_code != 200:
            return None
        return _pdf_bayt(c.content)
    except Exception:  # noqa: BLE001
        return None


def _kap_pdf(fon: str, yil: int, ay: int) -> bytes | None:
    """Fintables'ta yoksa KAP.org ekini dene (yayın ayı dönemden 1 ay sonra olabilir)."""
    adaylar = [(yil, ay)]
    adaylar.append((yil + 1, 1) if ay == 12 else (yil, ay + 1))
    for hy, ha in adaylar:
        try:
            r = requests.get(
                DAGILIM_GECMIS.format(yil=hy, ay=ha),
                headers={**BASLIKLAR, "Accept": "application/json"},
                timeout=20,
            )
            hist = r.json() if r.status_code == 200 else []
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(hist, list):
            continue
        for kayit in hist:
            if str(kayit.get("fundCode") or "").upper() != fon.upper():
                continue
            try:
                if int(kayit.get("period") or 0) != ay:
                    continue
            except (TypeError, ValueError):
                continue
            oid = kayit.get("disclosureIndex")
            if oid:
                ham = _kap_dosya(int(oid))
                if ham:
                    return ham
    return None


def rapor_indir(fon: str, yil: int, ay: int) -> str | None:
    """PDF'i indirip metnini dondurur. Indirilenler diske onbelleklenir."""
    ONBELLEK.mkdir(exist_ok=True)
    pdf = ONBELLEK / f"{fon}_{yil}.{ay:02d}.pdf"

    if not pdf.exists():
        ham = None
        try:
            c = requests.get(
                RAPOR_URL.format(fon=fon, yil=yil, ay=ay),
                timeout=40,
                headers=BASLIKLAR,
            )
            if c.status_code == 200:
                ham = _pdf_bayt(c.content)
        except Exception:  # noqa: BLE001
            ham = None
        if not ham:
            ham = _kap_pdf(fon, yil, ay)
        if not ham:
            return None
        pdf.write_bytes(ham)

    try:
        return pdf_metni(pdf)
    except Exception:  # noqa: BLE001
        return None


RAPOR_ONBELLEK = ONBELLEK / "rapor"
# Ayristirici degisince onbellekteki raporlar gecersiz olsun.
AYRISTIRICI_SURUM = 6


def _rapor_imza(fon: str, yil: int, ay: int) -> str | None:
    pdf = ONBELLEK / f"{fon}_{yil}.{ay:02d}.pdf"
    if not pdf.exists():
        return None
    st = pdf.stat()
    return f"v{AYRISTIRICI_SURUM}-{st.st_size}-{int(st.st_mtime)}"


def rapor_al(fon: str, yil: int, ay: int) -> Rapor | None:
    """Ayristirilmis raporu diske onbellekler.

    PDF bir kez yayimlandiktan sonra degismiyor; her yenilemede yeniden
    metne cevirmek dakikalarca CPU ve gigabaytlarca bellek harciyordu.
    """
    donem = f"{yil}-{ay:02d}"
    yol = RAPOR_ONBELLEK / f"{fon}_{yil}.{ay:02d}.json"
    imza = _rapor_imza(fon, yil, ay)
    if imza and yol.exists():
        try:
            ham = json.loads(yol.read_text(encoding="utf-8"))
            if ham.get("imza") == imza and ham.get("dagilim"):
                return Rapor(
                    fon=fon,
                    donem=ham.get("donem") or donem,
                    toplam_deger=ham.get("toplam_deger"),
                    pozisyonlar={k: float(v) for k, v in (ham.get("pozisyonlar") or {}).items()},
                    dagilim=list(ham.get("dagilim") or []),
                )
        except (OSError, ValueError, TypeError):
            pass

    metin = rapor_indir(fon, yil, ay)
    if not metin:
        return None
    rapor = metinden_ayristir(metin, fon=fon, donem=donem)

    imza = imza or _rapor_imza(fon, yil, ay)
    if imza:
        try:
            RAPOR_ONBELLEK.mkdir(parents=True, exist_ok=True)
            yol.write_text(
                json.dumps(
                    {
                        "imza": imza,
                        "donem": rapor.donem,
                        "toplam_deger": rapor.toplam_deger,
                        "pozisyonlar": rapor.pozisyonlar,
                        "dagilim": rapor.dagilim or [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass
    return rapor


def son_rapor(fon: str, geriye_ay: int = 4) -> Rapor | None:
    """En son yayimlanmis portfoy dagilim raporunu bulur."""
    bugun = dt.date.today()
    for geri in range(geriye_ay):
        ay = bugun.month - 1 - geri
        yil = bugun.year
        while ay <= 0:
            ay += 12
            yil -= 1
        r = rapor_al(fon, yil, ay)
        if r and (r.pozisyonlar or r.dagilim):
            return r
    return None


def raporlari_topla(fonlar: list[str], sessiz: bool = False) -> dict[str, Rapor]:
    sonuc = {}
    for f in fonlar:
        r = son_rapor(f)
        if r:
            sonuc[f] = r
        elif not sessiz:
            print(f"  ! {f}: portföy dağılım raporu bulunamadı")
    return sonuc


# ---------------------------------------------------------------- komutlar

def komut_rapor(ayar: dict) -> None:
    izlenen = ayar["izlenen_fonlar"]
    kume = ayar["cekirdek_kume"]
    pozisyonlar = ayar["portfoy"]["pozisyonlar"]

    print("Portföy dağılım raporları indiriliyor...\n")
    raporlar = raporlari_topla(izlenen)

    print("=" * 62)
    print("FON BAZINDA YOĞUNLAŞMA")
    print("=" * 62)
    for fon, r in raporlar.items():
        k = r.kume_agirligi(kume)
        print(f"\n{fon}  ({r.donem})   hisse toplamı %{r.hisse_toplami:.2f}   "
              f"çekirdek küme %{k:.2f}")
        for p in r.en_buyukler(5):
            isaret = " ←" if p.ticker in kume else ""
            print(f"    {p.ticker:6s} %{p.agirlik:6.2f}{isaret}")

    sahip_raporlar = {f: r for f, r in raporlar.items() if f in pozisyonlar}
    m = kurallar.maruziyet_hesapla(pozisyonlar, sahip_raporlar)

    print("\n" + "=" * 62)
    print(f"GERÇEK MARUZİYET  (sermayenin %{m.fon_toplami:.1f}'i bu fonlarda)")
    print("=" * 62)
    kume_toplam = 0.0
    for hisse, oran in m.sirali()[:12]:
        isaret = " ←" if hisse in kume else ""
        if hisse in kume:
            kume_toplam += oran
        print(f"    {hisse:6s} sermayenin %{oran:5.2f}'si{isaret}")
    print(f"\n    Çekirdek küme toplamı: sermayenin %{kume_toplam:.2f}'si")

    print("\n" + "=" * 62)
    print("TEFAS AKIŞ VERİSİ")
    print("=" * 62)
    try:
        seriler = tefas.gecmis_cok(izlenen, gun=ayar["tefas"]["gun"])
    except tefas.TefasHatasi as e:
        print(f"    TEFAS toplu sorgu başarısız: {e}")
        seriler = {}
    for fon in izlenen:
        seri = seriler.get(fon.upper()) or seriler.get(fon) or []
        if not seri:
            print(f"    {fon:6s} — veri yok (TEFAS'a kapalı olabilir)")
            continue
        ilk, son = seri[0], seri[-1]
        pay_deg = (son.pay_sayisi - ilk.pay_sayisi) / ilk.pay_sayisi * 100 if ilk.pay_sayisi else 0
        fiyat_deg = (son.fiyat - ilk.fiyat) / ilk.fiyat * 100 if ilk.fiyat else 0
        zirve = max(g.fiyat for g in seri)
        dd = (son.fiyat - zirve) / zirve * 100 if zirve else 0
        print(f"    {fon:6s} fiyat %{fiyat_deg:+7.2f}   pay sayısı %{pay_deg:+7.2f}   "
              f"zirveden %{dd:+6.2f}   kişi {son.kisi_sayisi:,}".replace(",", "."))


def komut_senaryo(ayar: dict, eklemeler: dict[str, float]) -> None:
    kume = ayar["cekirdek_kume"]
    mevcut = dict(ayar["portfoy"]["pozisyonlar"])
    yeni = dict(mevcut)
    for fon, oran in eklemeler.items():
        yeni[fon] = yeni.get(fon, 0.0) + oran

    print("Raporlar indiriliyor...\n")
    raporlar = raporlari_topla(sorted(set(mevcut) | set(yeni)))

    m1 = kurallar.maruziyet_hesapla(mevcut, raporlar)
    m2 = kurallar.maruziyet_hesapla(yeni, raporlar)

    ek = ", ".join(f"{f} +%{o}" for f, o in eklemeler.items())
    print("=" * 68)
    print(f"SENARYO: {ek}")
    print("=" * 68)
    print(f"Fonlardaki toplam pay: %{m1.fon_toplami:.1f} → %{m2.fon_toplami:.1f}\n")

    print(f"{'Hisse':8s} {'Şimdi':>10s} {'Sonra':>10s} {'Fark':>10s}")
    print("-" * 42)
    tum = sorted(set(m1.hisse) | set(m2.hisse), key=lambda h: -m2.hisse.get(h, 0))
    for hisse in tum[:14]:
        a, b = m1.hisse.get(hisse, 0), m2.hisse.get(hisse, 0)
        isaret = " ←" if hisse in kume else ""
        print(f"{hisse:8s} {a:9.2f}% {b:9.2f}% {b - a:+9.2f}%{isaret}")

    k1 = sum(v for h, v in m1.hisse.items() if h in kume)
    k2 = sum(v for h, v in m2.hisse.items() if h in kume)
    print("-" * 42)
    print(f"{'ÇEKİRDEK':8s} {k1:9.2f}% {k2:9.2f}% {k2 - k1:+9.2f}%")
    print(f"\nÇekirdek kümenin fon-içi payı: "
          f"%{k1 / m1.fon_toplami * 100:.0f} → %{k2 / m2.fon_toplami * 100:.0f}")


def komut_kontrol(ayar: dict) -> None:
    izlenen = ayar["izlenen_fonlar"]
    kume = ayar["cekirdek_kume"]
    esik = ayar["esikler"]
    durum = durumu_yukle()
    pozisyonlar = ayar["portfoy"]["pozisyonlar"]

    alarmlar: list[kurallar.Alarm] = []

    raporlar = raporlari_topla(izlenen)
    alarmlar += _veri_eksik_kap(izlenen, raporlar, pozisyonlar)
    for fon, r in raporlar.items():
        alarmlar += kurallar.yogunlasma(
            r,
            tek_hisse_esik=esik["tek_hisse_agirligi"],
            kume=kume,
            kume_esik=esik["kume_agirligi"],
        )
        yil, ay = donem_geri(r.donem)
        onceki = rapor_al(fon, yil, ay)
        alarmlar += kurallar.hareket_alarmi(fon, pozisyon_farki(onceki, r))

    sahip = {f: r for f, r in raporlar.items() if f in pozisyonlar}
    m = kurallar.maruziyet_hesapla(pozisyonlar, sahip)
    alarmlar += kurallar.maruziyet_alarmi(m, esik["tek_hisse_maruziyeti"])

    tefas_hata = None
    try:
        seriler = tefas.gecmis_cok(izlenen, gun=ayar["tefas"]["gun"])
    except tefas.TefasHatasi as e:
        seriler = {}
        tefas_hata = str(e)
    alarmlar += _veri_eksik_tefas(izlenen, seriler, tefas_hata)
    if tefas_hata is None:
        for fon in izlenen:
            seri = seriler.get(fon.upper()) or []
            alarmlar += kurallar.cikis_sinyali(
                fon, seri,
                ust_uste_gun=esik["cikis_gun"],
                esik_yuzde=esik["cikis_yuzde"],
            )
            alarmlar += kurallar.drawdown(fon, seri, esik_yuzde=esik["drawdown_yuzde"])

    alarmlar += _spk_alarmlari(ayar)
    alarmlar += _portfoy_eski_alarmi(ayar)

    silinen = _durum_eskilt(durum)
    if silinen:
        print(f"  durum: {silinen} eski kayıt silindi.")
    alarmlar += _haftalik_ozet(alarmlar, durum)

    yeni = _tekrari_ele(alarmlar, durum)
    if yeni:
        bildirim.gonder(yeni)
        print(f"{len(yeni)} yeni alarm gönderildi.")
    else:
        print("Yeni alarm yok.")

    durumu_kaydet(durum)
    try:
        import snapshot
        snapshot.kaydet(hizli=True)
        print("Panel önbelleği güncellendi.")
    except Exception as e:  # noqa: BLE001
        print(f"  ! panel önbelleği yazılamadı: {e}")


def _spk_alarmlari(ayar: dict) -> list[kurallar.Alarm]:
    terimler = ayar["spk"]["terimler"]
    out = []
    try:
        linkler = spk_modul.son_bulten_linkleri(ayar["spk"]["bulten_adedi"])
    except Exception as e:  # noqa: BLE001
        print(f"  ! SPK bülten listesi alınamadı: {e}")
        return out

    for url in linkler:
        try:
            b = spk_modul.bulteni_tara(url, terimler)
        except Exception as e:  # noqa: BLE001
            print(f"  ! {url}: {e}")
            continue
        if not b:
            continue
        out.append(
            kurallar.Alarm(
                anahtar=f"spk:{url}",
                seviye="kritik" if b.agir_ifadeler else "bilgi",
                baslik=f"SPK bülteninde eşleşme: {', '.join(b.eslesen_terimler[:6])}",
                detay=(
                    (f"Ağır ifadeler: {', '.join(b.agir_ifadeler)}\n" if b.agir_ifadeler else "")
                    + (b.alintilar[0][:600] if b.alintilar else "")
                    + f"\n{url}"
                ),
            )
        )
    return out


def _veri_eksik_kap(
    izlenen: list[str],
    raporlar: dict,
    pozisyonlar: dict,
    gun: dt.date | None = None,
) -> list[kurallar.Alarm]:
    """Raporu gelmeyen fonu sessizce atlama — maruziyet olduğundan düşük görünür."""
    gun = gun or dt.date.today()
    alarmlar = []
    for fon in izlenen:
        if raporlar.get(fon):
            continue
        sahip = fon in pozisyonlar
        alarmlar.append(
            kurallar.Alarm(
                anahtar=f"veri_yok:kap:{fon}:{gun.isoformat()}",
                seviye="kritik" if sahip else "uyari",
                baslik=f"{fon}: KAP raporu alınamadı",
                detay=(
                    "Portföy dağılım raporu yok; maruziyet bu fon olmadan hesaplandı. "
                    "Eksik veri 'risk yok' gibi okunmasın — gerçek risk olduğundan düşük görünebilir."
                    + (f" {fon} portföyde duruyor." if sahip else "")
                ),
            )
        )
    return alarmlar


def _veri_eksik_tefas(
    izlenen: list[str],
    seriler: dict,
    tefas_hata: str | None,
    gun: dt.date | None = None,
) -> list[kurallar.Alarm]:
    """TEFAS susarsa çıkış/drawdown alarmı yok diye 'her şey yolunda' sanılmasın."""
    gun = gun or dt.date.today()
    if tefas_hata is not None:
        return [
            kurallar.Alarm(
                anahtar=f"veri_yok:tefas:{gun.isoformat()}",
                seviye="uyari",
                baslik="TEFAS verisi alınamadı",
                detay=(
                    "Çıkış ve drawdown alarmları bu çalışmada üretilmedi. "
                    f"{tefas_hata}"
                ),
            )
        ]
    alarmlar = []
    for fon in izlenen:
        if seriler.get(fon.upper()) or seriler.get(fon):
            continue
        alarmlar.append(
            kurallar.Alarm(
                anahtar=f"veri_yok:tefas:{fon}:{gun.isoformat()}",
                seviye="uyari",
                baslik=f"{fon}: TEFAS serisi boş",
                detay="Bu fon için çıkış/drawdown kontrolü yapılamadı.",
            )
        )
    return alarmlar


DURUM_OMUR_GUN = 90
PORTFOY_ESKI_GUN = 60


def _iso_tarih(ham) -> dt.datetime | None:
    if not ham:
        return None
    try:
        t = dt.datetime.fromisoformat(str(ham).replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is not None:
        t = t.replace(tzinfo=None)
    return t


def _durum_eskilt(
    durum: dict,
    simdi: dt.datetime | None = None,
    omur_gun: int = DURUM_OMUR_GUN,
) -> int:
    """90 günden eski tekrar-önleme kayıtlarını sil — aynı risk yeniden haber verir."""
    simdi = simdi or dt.datetime.now()
    gonderilen = durum.setdefault("gonderilen", {})
    silinen = 0
    for key in list(gonderilen):
        t = _iso_tarih((gonderilen.get(key) or {}).get("tarih"))
        if t is None:
            continue
        if (simdi - t).days >= omur_gun:
            del gonderilen[key]
            silinen += 1
    return silinen


def _haftalik_ozet(
    alarmlar: list[kurallar.Alarm],
    durum: dict,
    gun: dt.date | None = None,
) -> list[kurallar.Alarm]:
    """Bu çalışmada hâlâ üretilen, daha önce gönderilmiş alarmların haftalık özeti."""
    gun = gun or dt.date.today()
    yil, hafta, _ = gun.isocalendar()
    anahtar = f"ozet:haftalik:{yil}-W{hafta:02d}"
    gonderilen = durum.get("gonderilen") or {}
    if anahtar in gonderilen:
        return []
    hala = [
        a
        for a in alarmlar
        if a.anahtar in gonderilen and not a.anahtar.startswith("ozet:")
    ]
    if not hala:
        return []
    sira = {"kritik": 0, "uyari": 1, "bilgi": 2}
    hala.sort(key=lambda a: (sira.get(a.seviye, 9), a.baslik))
    satir = [f"{a.seviye}: {a.baslik}" for a in hala[:40]]
    if len(hala) > 40:
        satir.append(f"… +{len(hala) - 40} alarm daha")
    return [
        kurallar.Alarm(
            anahtar=anahtar,
            seviye="bilgi",
            baslik=f"{len(hala)} alarm hâlâ geçerli",
            detay="Riskin susması geçtiği anlamına gelmez.\n" + "\n".join(satir),
        )
    ]


def _portfoy_eski_alarmi(
    ayar: dict,
    gun: dt.date | None = None,
    esik_gun: int = PORTFOY_ESKI_GUN,
) -> list[kurallar.Alarm]:
    """Elle girilen portföy yüzdeleri eskirse maruziyet sessizce yanlış olur."""
    gun = gun or dt.date.today()
    ham = (ayar.get("portfoy") or {}).get("son_guncelleme")
    if not ham:
        return [
            kurallar.Alarm(
                anahtar=f"portfoy_eski:{gun.isoformat()}",
                seviye="uyari",
                baslik="Portföy damgası yok",
                detay=(
                    "config.yaml portfoy.son_guncelleme boş. Maruziyet elle girilen "
                    "yüzdelere dayanıyor; tarihi yazılmazsa hesabın yaşı bilinmez."
                ),
            )
        ]
    try:
        tarih = dt.date.fromisoformat(str(ham)[:10])
    except ValueError:
        return [
            kurallar.Alarm(
                anahtar=f"portfoy_eski:{gun.isoformat()}",
                seviye="uyari",
                baslik="Portföy damgası okunamadı",
                detay=f"portfoy.son_guncelleme geçersiz: {ham!r}",
            )
        ]
    yas = (gun - tarih).days
    if yas < esik_gun:
        return []
    return [
        kurallar.Alarm(
            anahtar=f"portfoy_eski:{gun.isoformat()}",
            seviye="uyari",
            baslik=f"Portföy yüzdeleri {yas} gündür güncellenmedi",
            detay=(
                f"son_guncelleme {tarih.isoformat()} (eşik {esik_gun} gün). "
                "Dağılım değiştiyse maruziyet alarmları yanlış sayı üretir."
            ),
        )
    ]


def _tekrari_ele(alarmlar: list[kurallar.Alarm], durum: dict) -> list[kurallar.Alarm]:
    """Daha once gonderilmis alarmi, degeri anlamli olcude degismedikce atlar.

    yeniden_gonder_esigi 0 ise (giren/çıkan gibi olay alarmları) anahtar
    daha önce gittiyse bir daha gönderilmez. Eşik 0'da abs(fark) < 0
    hiçbir zaman doğru olmadığı için aksi halde her çalışmada tekrar gider.
    """
    gonderilen = durum.setdefault("gonderilen", {})
    yeni = []
    for a in alarmlar:
        onceki = gonderilen.get(a.anahtar)
        if onceki is not None:
            if a.deger is None or a.yeniden_gonder_esigi <= 0:
                continue
            if abs(a.deger - onceki["deger"]) < a.yeniden_gonder_esigi:
                continue
        yeni.append(a)
        gonderilen[a.anahtar] = {
            "deger": a.deger if a.deger is not None else 0.0,
            "tarih": dt.datetime.now().isoformat(timespec="seconds"),
        }
    return yeni


# ---------------------------------------------------------------- giris

def main() -> None:
    ap = argparse.ArgumentParser(description="Fon yoğunlaşma ve çıkış takibi")
    ap.add_argument("komut", choices=["rapor", "kontrol", "senaryo", "spk", "yenile", "gunluk", "yorum"])
    ap.add_argument("eklemeler", nargs="*", help="senaryo için: THF=5 KHA=3")
    a = ap.parse_args()

    ayar = ayarlari_yukle()

    if a.komut == "rapor":
        komut_rapor(ayar)
    elif a.komut == "kontrol":
        komut_kontrol(ayar)
    elif a.komut == "yenile":
        import snapshot
        yol = snapshot.kaydet(hizli=False)
        print(f"Panel önbelleği yazıldı (tam): {yol}")
    elif a.komut == "gunluk":
        import snapshot
        yol = snapshot.kaydet(hizli=True)
        print(f"Günlük TEFAS + hisse güncellendi: {yol}")
    elif a.komut == "yorum":
        import snapshot
        import yorum
        snapshot.kaydet(hizli=True)
        k = yorum.uret(force=True, veri=snapshot.yukle())
        print(f"Günlük yorum yazıldı ({k.get('kaynak')} {k.get('gun')}): {yorum.YOL}")
        print((k.get("tema") or "") + " — " + (k.get("fikir") or "")[:240])
    elif a.komut == "spk":
        alarmlar = _spk_alarmlari(ayar)
        bildirim.gonder(alarmlar) if alarmlar else print("SPK bültenlerinde eşleşme yok.")
    elif a.komut == "senaryo":
        if not a.eklemeler:
            sys.exit("Örnek: python fon_takip.py senaryo THF=5 KHA=3")
        eklemeler = {}
        for e in a.eklemeler:
            fon, _, oran = e.partition("=")
            eklemeler[fon.upper()] = float(oran)
        komut_senaryo(ayar, eklemeler)


if __name__ == "__main__":
    main()
