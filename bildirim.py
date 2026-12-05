"""Telegram bildirimi. Kapalıysa veya token yoksa konsola düşer."""

from __future__ import annotations

import html
import os
from pathlib import Path

import requests
import yaml

from kurallar import IKON, Alarm

API = "https://api.telegram.org/bot{token}/sendMessage"


def _telegram_acik() -> bool:
    yol = Path(__file__).parent / "config.yaml"
    try:
        ayar = yaml.safe_load(yol.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return False
    return bool(ayar.get("telegram", False))


def _mesaj(alarm: Alarm) -> str:
    ikon = IKON.get(alarm.seviye, "•")
    return (
        f"{ikon} <b>{html.escape(alarm.baslik)}</b>\n"
        f"{html.escape(alarm.detay)}"
    )


def gonder(alarmlar: list[Alarm], token: str | None = None, chat_id: str | None = None) -> None:
    if not alarmlar:
        return

    if not _telegram_acik():
        print("\n[telegram kapalı — konsola yazılıyor]")
        for a in alarmlar:
            print(f"{IKON.get(a.seviye, '•')} {a.baslik}\n   {a.detay}\n")
        return

    token = token or os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        print("\n[telegram yapılandırılmadı — konsola yazılıyor]")
        for a in alarmlar:
            print(f"{IKON.get(a.seviye, '•')} {a.baslik}\n   {a.detay}\n")
        return

    for a in alarmlar:
        try:
            c = requests.post(
                API.format(token=token),
                json={
                    "chat_id": chat_id,
                    "text": _mesaj(a),
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
                timeout=15,
            )
            c.raise_for_status()
        except Exception as e:  # noqa: BLE001
            print(f"[telegram hatası] {a.anahtar}: {e}")
