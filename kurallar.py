"""
Alarm kurallari.

Her kural bir Alarm listesi dondurur. Alarmlarin sabit bir `anahtar`i vardir;
main bu anahtari state dosyasinda tutarak ayni alarmin her calismada
tekrar tekrar gonderilmesini engeller.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from portfoy import Rapor
from tefas import GunlukVeri


@dataclass
class Alarm:
    anahtar: str  # tekrarı önlemek için
    seviye: str  # "bilgi" | "uyari" | "kritik"
    baslik: str
    detay: str
    # Ayni alarm degeri bu kadar degisirse yeniden gonder
    yeniden_gonder_esigi: float = 0.0
    deger: float | None = None


IKON = {"bilgi": "ℹ️", "uyari": "⚠️", "kritik": "🚨"}


# --------------------------------------------------------------------------
# 1) Portfoy yogunlasmasi (KAP aylik raporundan)
# --------------------------------------------------------------------------

def yogunlasma(rapor: Rapor, tek_hisse_esik: float, kume: list[str], kume_esik: float) -> list[Alarm]:
    alarmlar: list[Alarm] = []

    for p in rapor.en_buyukler(30):
        if p.agirlik >= tek_hisse_esik:
            alarmlar.append(
                Alarm(
                    anahtar=f"yogunlasma:{rapor.fon}:{p.ticker}",
                    seviye="kritik" if p.agirlik >= tek_hisse_esik * 1.5 else "uyari",
                    baslik=f"{rapor.fon}: {p.ticker} ağırlığı %{p.agirlik:.2f}",
                    detay=(
                        f"{rapor.donem} portföy dağılım raporunda {p.ticker} "
                        f"fon toplam değerinin %{p.agirlik:.2f}'sini oluşturuyor "
                        f"(eşik: %{tek_hisse_esik:.1f})."
                    ),
                    deger=p.agirlik,
                    yeniden_gonder_esigi=2.0,
                )
            )

    k = rapor.kume_agirligi(kume)
    if k >= kume_esik:
        alarmlar.append(
            Alarm(
                anahtar=f"kume:{rapor.fon}",
                seviye="kritik" if k >= kume_esik * 1.4 else "uyari",
                baslik=f"{rapor.fon}: çekirdek küme ağırlığı %{k:.2f}",
                detay=(
                    f"{', '.join(kume)} toplamı fonun %{k:.2f}'si "
                    f"(eşik: %{kume_esik:.1f})."
                ),
                deger=k,
                yeniden_gonder_esigi=3.0,
            )
        )

    return alarmlar


# --------------------------------------------------------------------------
# 2) Look-through: kendi sermayeme göre gerçek hisse maruziyeti
# --------------------------------------------------------------------------

@dataclass
class Maruziyet:
    hisse: dict[str, float] = field(default_factory=dict)  # sermayenin %'si
    fon_toplami: float = 0.0

    def sirali(self) -> list[tuple[str, float]]:
        return sorted(self.hisse.items(), key=lambda kv: -kv[1])


def maruziyet_hesapla(pozisyonlar: dict[str, float], raporlar: dict[str, Rapor]) -> Maruziyet:
    """
    pozisyonlar: {"TLY": 12.0, "TMV": 8.0}  -> toplam sermayenin yüzdesi
    Sonuc: her hissenin toplam sermaye icindeki gercek agirligi.
    """
    m = Maruziyet(fon_toplami=round(sum(pozisyonlar.values()), 2))
    for fon, agirlik in pozisyonlar.items():
        rapor = raporlar.get(fon)
        if not rapor:
            continue
        for ticker, hisse_agirligi in rapor.pozisyonlar.items():
            katki = agirlik * hisse_agirligi / 100.0
            m.hisse[ticker] = round(m.hisse.get(ticker, 0.0) + katki, 4)
    return m


def maruziyet_alarmi(m: Maruziyet, esik: float) -> list[Alarm]:
    alarmlar = []
    for hisse, oran in m.sirali():
        if oran >= esik:
            alarmlar.append(
                Alarm(
                    anahtar=f"maruziyet:{hisse}",
                    seviye="kritik" if oran >= esik * 1.5 else "uyari",
                    baslik=f"Tek hisse maruziyeti: {hisse} = sermayenin %{oran:.2f}'si",
                    detay=(
                        f"Fonların içinden bakıldığında toplam sermayenin %{oran:.2f}'si "
                        f"tek bir hissede ({hisse}). Eşik: %{esik:.1f}."
                    ),
                    deger=oran,
                    yeniden_gonder_esigi=0.75,
                )
            )
    return alarmlar


# --------------------------------------------------------------------------
# 3) KAP ay-ay hisse girişi / çıkışı
# --------------------------------------------------------------------------

def hareket_alarmi(fon: str, fark: dict, esik: float = 2.0) -> list[Alarm]:
    """Yeni giren veya tamamen çıkan, eşiğin üzerindeki hisseler."""
    donem = fark.get("donem") or ""
    onceki = fark.get("onceki_donem") or "önceki ay"
    alarmlar = []
    for g in fark.get("giren") or []:
        if g["agirlik"] < esik:
            continue
        alarmlar.append(
            Alarm(
                anahtar=f"giren:{fon}:{g['ticker']}:{donem}",
                seviye="uyari" if g["agirlik"] < esik * 2 else "kritik",
                baslik=f"{fon}: {g['ticker']} portföye girdi (%{g['agirlik']:.2f})",
                detay=f"{onceki} → {donem} KAP raporunda yeni pozisyon.",
                deger=g["agirlik"],
            )
        )
    for c in fark.get("cikan") or []:
        if c["agirlik"] < esik:
            continue
        alarmlar.append(
            Alarm(
                anahtar=f"cikan:{fon}:{c['ticker']}:{donem}",
                seviye="uyari",
                baslik=f"{fon}: {c['ticker']} portföyden çıktı (önce %{c['agirlik']:.2f})",
                detay=f"{onceki} raporunda vardı, {donem} raporunda yok.",
                deger=c["agirlik"],
            )
        )
    return alarmlar


# --------------------------------------------------------------------------
# 4) Net cikis / kacis sinyali (TEFAS)
# --------------------------------------------------------------------------

def cikis_sinyali(fon: str, seri: list[GunlukVeri], ust_uste_gun: int, esik_yuzde: float) -> list[Alarm]:
    """Tedavuldeki pay sayisi ust uste dususe gecerse alarm."""
    if len(seri) < ust_uste_gun + 1:
        return []

    son = seri[-(ust_uste_gun + 1):]
    if any(g.pay_sayisi <= 0 for g in son):
        return []
    dusus_gunleri = sum(1 for a, b in zip(son, son[1:]) if b.pay_sayisi < a.pay_sayisi)

    bas, bit = son[0].pay_sayisi, son[-1].pay_sayisi
    if bas <= 0:
        return []
    degisim = (bit - bas) / bas * 100

    if dusus_gunleri >= ust_uste_gun and degisim <= -esik_yuzde:
        return [
            Alarm(
                anahtar=f"cikis:{fon}",
                seviye="kritik",
                baslik=f"{fon}: net çıkış başladı",
                detay=(
                    f"Tedavüldeki pay sayısı son {ust_uste_gun} günün "
                    f"{dusus_gunleri}'inde düştü, toplam %{degisim:.2f}. "
                    f"Yatırımcı sayısı: {son[0].kisi_sayisi:,} → {son[-1].kisi_sayisi:,}."
                ).replace(",", "."),
                deger=degisim,
                yeniden_gonder_esigi=2.0,
            )
        ]
    return []


# --------------------------------------------------------------------------
# 5) Zirveden geri cekilme
# --------------------------------------------------------------------------

def drawdown(fon: str, seri: list[GunlukVeri], esik_yuzde: float) -> list[Alarm]:
    if len(seri) < 5:
        return []
    zirve = max(g.fiyat for g in seri)
    son = seri[-1].fiyat
    if zirve <= 0:
        return []
    dd = (son - zirve) / zirve * 100
    if dd <= -esik_yuzde:
        return [
            Alarm(
                anahtar=f"drawdown:{fon}",
                seviye="uyari" if dd > -esik_yuzde * 1.5 else "kritik",
                baslik=f"{fon}: zirveden %{abs(dd):.1f} geri çekildi",
                detay=f"Dönem zirvesi {zirve:,.4f} → son {son:,.4f}.".replace(",", "."),
                deger=dd,
                yeniden_gonder_esigi=5.0,
            )
        ]
    return []
