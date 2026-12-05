#!/usr/bin/env python3
"""Zorla KAP taraması + panel.json güncelle."""

from __future__ import annotations

import json

from fon_takip import ayarlari_yukle
import kap_islem
import snapshot


def main() -> None:
    ayar = ayarlari_yukle()
    izlenen = list(ayar["izlenen_fonlar"])
    print("izlenen", izlenen)
    veri = kap_islem.oku(izlenen, zorla=True)
    print("guncelleme", veri.get("guncelleme"), "adet", len(veri.get("bildirimler") or []))
    hit = [b for b in (veri.get("bildirimler") or []) if b.get("oid") in (1653318, 1654198)]
    print("hedef", json.dumps(hit, ensure_ascii=False) if hit else "YOK")
    yol = snapshot.kaydet(hizli=True)
    print("panel", yol)
    v = snapshot.yukle()
    kap = (v or {}).get("kap_islem") or {}
    print("panel kap guncelleme", kap.get("guncelleme"), "adet", len(kap.get("bildirimler") or []))
    hit2 = [b for b in (kap.get("bildirimler") or []) if b.get("oid") in (1653318, 1654198)]
    print("panel hedef", "VAR" if hit2 else "YOK")
    for h in hit2:
        print(json.dumps(h, ensure_ascii=False))


if __name__ == "__main__":
    main()
