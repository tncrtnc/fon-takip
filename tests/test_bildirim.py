from kurallar import Alarm

import bildirim


def test_telegram_kapali_istek_atmaz(monkeypatch, capsys):
    monkeypatch.setattr(bildirim, "_telegram_acik", lambda: False)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "x")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    cagrildi = []
    monkeypatch.setattr(bildirim.requests, "post", lambda *a, **k: cagrildi.append(1))
    bildirim.gonder([Alarm(anahtar="t", seviye="bilgi", baslik="B", detay="D")])
    assert cagrildi == []
    assert "telegram kapalı" in capsys.readouterr().out
