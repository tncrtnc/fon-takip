#!/usr/bin/env python3
"""Fon takip paneli — HL/Poly ile aynı LAN paneli."""

from __future__ import annotations

import datetime as dt
import os
import threading
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import secrets

from flask import Flask, jsonify, make_response, redirect, render_template, request

import snapshot

IST = ZoneInfo("Europe/Istanbul")

KOK = Path(__file__).parent
app = Flask(
    __name__,
    template_folder=str(KOK / "templates"),
    static_folder=str(KOK / "static"),
)
app.config["TEMPLATES_AUTO_RELOAD"] = True

_yenile_kilit = threading.Lock()
_yenile_durum = {"calisiyor": False, "hata": None}
_yorum_durum = {"calisiyor": False, "hata": None, "baslangic": 0.0}
_kap_kilit = threading.Lock()
_kap_durum = {"calisiyor": False, "hata": None}
_YORUM_AZAMI_SN = 90
_ANAHTAR_CEREZ = "fon_key"


def _yorum_aski() -> bool:
    """Takılı thread 90 sn sonra UI'yi kilitlemesin."""
    if not _yorum_durum.get("calisiyor"):
        return False
    bas = float(_yorum_durum.get("baslangic") or 0)
    if bas and (time.time() - bas) > _YORUM_AZAMI_SN:
        return False
    return True


def _kap_saati_mi(now: dt.datetime | None = None) -> bool:
    """Hafta içi 08:00–21:00 — KAP bildirimleri bu pencerede düşer."""
    now = now or dt.datetime.now(IST)
    return now.weekday() < 5 and 8 <= now.hour < 21


def _yenile_arkaplan(hizli: bool = True) -> None:
    global _yenile_durum
    with _yenile_kilit:
        if _yenile_durum["calisiyor"]:
            return
        _yenile_durum = {"calisiyor": True, "hata": None}

    def _is():
        global _yenile_durum
        try:
            snapshot.kaydet(hizli=hizli)
            _yenile_durum = {"calisiyor": False, "hata": None}
        except Exception as e:  # noqa: BLE001
            _yenile_durum = {"calisiyor": False, "hata": str(e)}

    threading.Thread(target=_is, daemon=True).start()


def _tefas_bekleme_sn() -> int:
    """MKK dosyası sabah TEFAS'a düşünce yakalamak için 07–13 TSİ daha sık bak."""
    now = dt.datetime.now(IST)
    if now.weekday() < 5 and 7 <= now.hour < 13:
        return 12 * 60
    return 30 * 60


def _periyodik_gunluk() -> None:
    """TEFAS resmi kaydını yakalamak için periyodik hızlı yenile."""
    time.sleep(90)
    while True:
        try:
            _yenile_arkaplan(hizli=True)
        except Exception:
            pass
        time.sleep(_tefas_bekleme_sn())


def _kap_arkaplan() -> None:
    global _kap_durum
    with _kap_kilit:
        if _kap_durum["calisiyor"]:
            return
        _kap_durum = {"calisiyor": True, "hata": None}
    try:
        snapshot.kap_yenile()
        _kap_durum = {"calisiyor": False, "hata": None}
    except Exception as e:  # noqa: BLE001
        _kap_durum = {"calisiyor": False, "hata": str(e)}


def _periyodik_kap() -> None:
    """KAP Pay Alım Satım — TEFAS turunu beklemeden bakar."""
    time.sleep(60)
    while True:
        try:
            if _kap_saati_mi():
                _kap_arkaplan()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(15 * 60)


def _anahtar() -> str:
    return (os.getenv("PANEL_API_KEY") or "").strip()


def _anahtar_ok(verilen: str | None) -> bool:
    beklenen = _anahtar()
    if not beklenen:
        return True
    verilen = (verilen or "").strip()
    if len(verilen) != len(beklenen):
        return False
    return secrets.compare_digest(verilen, beklenen)


def _istek_anahtari() -> str:
    h = (request.headers.get("X-Fon-Key") or "").strip()
    if h:
        return h
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    q = (request.args.get("key") or "").strip()
    if q:
        return q
    return (request.cookies.get(_ANAHTAR_CEREZ) or "").strip()


@app.before_request
def _koru():
    if not _anahtar():
        return None
    yol = request.path or "/"
    if yol.startswith("/static/") or yol in ("/giris", "/favicon.ico"):
        return None
    if _anahtar_ok(_istek_anahtari()):
        return None
    if yol.startswith("/api/"):
        return jsonify({"ok": False, "hata": "anahtar"}), 401
    return redirect("/giris")


@app.after_request
def _no_cache(response):
    if response.content_type and "text/html" in response.content_type:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/giris", methods=["GET", "POST"])
def giris():
    if not _anahtar():
        return redirect("/")
    hata = False
    if request.method == "POST":
        verilen = (request.form.get("key") or "").strip()
        if _anahtar_ok(verilen):
            yanit = make_response(redirect("/"))
            yanit.set_cookie(
                _ANAHTAR_CEREZ,
                verilen,
                max_age=180 * 24 * 3600,
                httponly=True,
                samesite="Lax",
                secure=request.headers.get("X-Forwarded-Proto") == "https",
            )
            return yanit
        hata = True
    return render_template("giris.html", hata=hata), (401 if hata else 200)


@app.route("/")
def index():
    return render_template("panel.html")


@app.route("/api/ozet")
def api_ozet():
    veri = snapshot.yukle()
    if veri is None:
        _yenile_arkaplan()
        return jsonify({"hazir": False, "yenileniyor": True, "mesaj": "İlk veri çekiliyor…"})
    import karar
    try:
        karar_veri = karar.oku(veri)
    except Exception:  # noqa: BLE001
        karar_veri = {"benchmark": {}, "cekirdek": [], "fonlar": [], "ozet": {}}
    return jsonify({**veri, "karar": karar_veri, "hazir": True,
                    "yenileniyor": _yenile_durum["calisiyor"],
                    "yorum_yenileniyor": _yorum_aski(),
                    "kap_yenileniyor": bool(_kap_durum.get("calisiyor"))})


@app.route("/api/yenile", methods=["POST"])
def api_yenile():
    _yenile_arkaplan()
    threading.Thread(target=_kap_arkaplan, daemon=True).start()
    return jsonify({"ok": True, "yenileniyor": True})


@app.route("/api/kap", methods=["POST"])
def api_kap():
    """Yalnız KAP Pay Alım Satım taraması; TEFAS yenilemez."""
    threading.Thread(target=_kap_arkaplan, daemon=True).start()
    return jsonify({"ok": True, "yenileniyor": True})


@app.route("/api/piyasa")
def api_piyasa():
    """BIST + kur + gram altın + BTC/USD. TEFAS yenilemez."""
    import piyasa
    return jsonify(piyasa.oku())


@app.route("/api/yorum", methods=["POST"])
def api_yorum():
    """Mevcut panel.json ile yorum yazar; TEFAS yenilemez."""
    global _yorum_durum
    with _yenile_kilit:
        if _yorum_aski():
            return jsonify({"ok": True, "yenileniyor": True})
        _yorum_durum = {"calisiyor": True, "hata": None, "baslangic": time.time()}

    def _is():
        global _yorum_durum
        try:
            import importlib
            import yorum
            importlib.reload(yorum)
            veri = snapshot.yukle()
            yorum.uret(force=True, veri=veri)
            _yorum_durum = {"calisiyor": False, "hata": None, "baslangic": 0.0}
        except Exception as e:  # noqa: BLE001
            _yorum_durum = {"calisiyor": False, "hata": str(e), "baslangic": 0.0}

    threading.Thread(target=_is, daemon=True).start()
    return jsonify({"ok": True, "yenileniyor": True})


@app.route("/api/durum")
def api_durum():
    return jsonify({**_yenile_durum, "yorum_calisiyor": _yorum_aski(),
                    "yorum_hata": _yorum_durum["hata"],
                    "kap_calisiyor": bool(_kap_durum.get("calisiyor")),
                    "kap_hata": _kap_durum.get("hata")})


def main() -> None:
    host = os.getenv("PANEL_HOST", "0.0.0.0")
    port = int(os.getenv("PANEL_PORT", "5052"))
    if snapshot.yukle() is None:
        _yenile_arkaplan()
    threading.Thread(target=_periyodik_gunluk, daemon=True).start()
    threading.Thread(target=_periyodik_kap, daemon=True).start()
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
