# Fon Takip — iPhone uygulaması

Kişisel kullanım. **App Store’a gönderilmez.** Acer’daki Flask panel (`http://192.168.1.113:5052`) aynı kalır; uygulama yalnızca API’yi okur.

## Safari / Ana Ekrana Ekle (hemen)

1. iPhone ve Acer aynı Wi‑Fi’de olsun.
2. Safari’de `http://192.168.1.113:5052` aç.
3. Paylaş → **Ana Ekrana Ekle**.
4. Panel telefon genişliğine göre tek sütun ve yatay kaydırmalı tablolar kullanır.

## Xcode ile native (TestFlight / kablo)

1. Mac’te `ios/FonTakip.xcodeproj` dosyasını Xcode ile aç.
2. Signing: kendi Apple ID / Team seç (Personal Team yeter).
3. iPhone 17 Pro’yu USB ile bağla, cihazı hedef seç, Run.
4. İlk açılışta yerel ağ izni ver.
5. **Ayar** sekmesinde panel adresi ve API anahtarı (Acer `~/fon-takip/.env` içindeki `PANEL_API_KEY`).
   Ev Wi‑Fi: `http://192.168.1.113:5052`. Ev dışı: Cloudflare tünel HTTPS adresi.

Ev dışı: Acer’da `bash deploy/setup-tunnel.sh` — ayrıntı `KURULUM.md`.

