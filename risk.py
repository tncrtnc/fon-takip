"""TEFAS fiyat serisinden risk özeti — rozet ve yorum aynı sayıları kullanır."""

from __future__ import annotations


def toparlanma(dd: float | None) -> float | None:
    """Drawdown % (negatif) sonrası başabaş için gereken getiri %."""
    if dd is None:
        return None
    try:
        x = float(dd)
    except (TypeError, ValueError):
        return None
    if x >= 0:
        return 0.0
    oran = 1.0 + x / 100.0
    if oran <= 0:
        return None
    return round((1.0 / oran - 1.0) * 100.0, 1)


def _fiyatlar(f: dict) -> list[float]:
    fiyatlar: list[float] = []
    for nokta in f.get("grafik") or []:
        if isinstance(nokta, dict):
            v = nokta.get("f")
        else:
            v = nokta
        try:
            x = float(v)
        except (TypeError, ValueError):
            continue
        if x > 0:
            fiyatlar.append(x)
    return fiyatlar


def metrik_seri(fiyatlar: list[float]) -> dict | None:
    """Ham fiyat listesinden günlük risk özeti."""
    if len(fiyatlar) < 8:
        return None
    getiriler = []
    for a, b in zip(fiyatlar, fiyatlar[1:]):
        if a > 0:
            getiriler.append((b - a) / a * 100.0)
    if len(getiriler) < 5:
        return None

    n = len(getiriler)
    ortalama = sum(getiriler) / n
    varyans = sum((g - ortalama) ** 2 for g in getiriler) / n
    std = varyans ** 0.5
    negatif = [g for g in getiriler if g < 0]
    if negatif:
        downside = (sum(g * g for g in negatif) / n) ** 0.5
    else:
        downside = 0.0
    sortino_sinirsiz = downside <= 1e-9 and ortalama > 0
    sortino = None if sortino_sinirsiz or downside <= 1e-9 else round(ortalama / downside, 2)
    cv = round(std / abs(ortalama), 2) if abs(ortalama) > 1e-9 else None

    zirve = fiyatlar[0]
    max_dd = 0.0
    for p in fiyatlar:
        if p > zirve:
            zirve = p
        if zirve > 0:
            max_dd = min(max_dd, (p - zirve) / zirve * 100.0)

    return {
        "ornek_gun": n,
        "gunluk_ortalama": round(ortalama, 3),
        "std_gunluk": round(std, 3),
        "downside_gunluk": round(downside, 3),
        "sortino_benzeri": sortino,
        "sortino_sinirsiz": sortino_sinirsiz,
        "degisim_katsayisi": cv,
        "max_drawdown": round(max_dd, 2),
        "toparlanma_gerekli": toparlanma(max_dd),
    }


def _pencere_ozet(m: dict | None) -> dict | None:
    if not m:
        return None
    return {
        "ornek_gun": m.get("ornek_gun"),
        "sortino_benzeri": m.get("sortino_benzeri"),
        "sortino_sinirsiz": bool(m.get("sortino_sinirsiz")),
        "max_drawdown": m.get("max_drawdown"),
        "downside_gunluk": m.get("downside_gunluk"),
        "toparlanma_gerekli": m.get("toparlanma_gerekli"),
    }


def risk_metrikleri(f: dict) -> dict | None:
    """Tam seri + son ~3 ay / ~6 ay pencereleri (iş günü)."""
    fiyatlar = _fiyatlar(f)
    if len(fiyatlar) < 8:
        dd = f.get("drawdown")
        return {"max_drawdown": dd, "toparlanma_gerekli": toparlanma(dd)} if dd is not None else None

    tam = metrik_seri(fiyatlar)
    if tam is None:
        return None
    dd = f.get("drawdown")
    if dd is not None:
        try:
            panel_dd = float(dd)
            if panel_dd < (tam.get("max_drawdown") or 0):
                tam["max_drawdown"] = round(panel_dd, 2)
                tam["toparlanma_gerekli"] = toparlanma(panel_dd)
        except (TypeError, ValueError):
            pass

    # ~21 iş günü / ay
    uc = metrik_seri(fiyatlar[-64:]) if len(fiyatlar) >= 20 else tam
    alti = metrik_seri(fiyatlar[-127:]) if len(fiyatlar) >= 40 else tam
    tam["uc_ay"] = _pencere_ozet(uc)
    tam["alti_ay"] = _pencere_ozet(alti)
    return tam


def fiyat_bosluk_notu(kapanislar: list) -> str | None:
    """Tek günde bölünme/bedelli boşluğuna benzeyen sıçrama."""
    xs: list[float] = []
    for v in kapanislar or []:
        try:
            x = float(v)
        except (TypeError, ValueError):
            continue
        if x > 0:
            xs.append(x)
    if len(xs) < 3:
        return None
    for a, b in zip(xs, xs[1:]):
        if a <= 0:
            continue
        gun = (b - a) / a * 100.0
        if gun <= -30 or gun >= 80:
            return "kurumsal işlem şüphesi (tek günde büyük boşluk)"
    return None
