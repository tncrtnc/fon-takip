# Otomatik kurulum — Acer (önerilen) veya GitHub Actions

Amaç: Mac kapalı olsa da her gün 10:00 ve 20:00'de kontrol edilsin,
sadece eşik aşıldığında Telegram'a bildirim gelsin.

---

## Acer / Ubuntu (HL ve Poly ile aynı akış)

Mac'ten Acer'a kopyala, systemd timer kur:

```bash
# 1) Mac'te
cd ~/Desktop/fon
bash deploy/push-to-acer.sh                 # varsayılan 192.168.1.113

# 2) Acer'da — tek seferlik
ssh tunc@192.168.1.113
cd ~/fon-takip && bash deploy/setup-ubuntu.sh
```

Kurulum Telegram token'ını varsa `~/HL/.env`'den alır. Yoksa alarmlar
`~/fon-takip/fon_takip.log` dosyasına yazılır.

```bash
# Acer'da durum / log
systemctl list-timers fon-takip.timer
sudo systemctl start fon-takip.service      # şimdi bir kez çalıştır
tail -f ~/fon-takip/fon_takip.log
```

Timer: her gün **07:00 ve 17:00 UTC = 10:00 ve 20:00 TSİ** (Acer saati UTC).

---

## En kısa yol: Claude Code'a yaptır

Claude Code kuruluysa, proje klasöründe `claude` başlat ve şunu yapıştır:

> Bu klasörü GitHub'a private repo olarak yükle (gh CLI kullan, repo adı
> fon-takip). .github/workflows/takip.yml zaten hazır. Yükledikten sonra bana
> hangi secret'ları nereye eklemem gerektiğini söyle.

Sana sadece Telegram token'ını ve chat ID'yi eklemek kalır. Gerisi bu kadar.

---

## Elle yapmak istersen: 4 adım

### 1. Telegram bot bilgisi

Zaten bir botun varsa onu kullan, yeni token almana gerek yok. Yoksa:

- Telegram'da **@BotFather** → `/newbot` → sana bir token verir
- Bota bir mesaj at, sonra tarayıcıda aç:
  `https://api.telegram.org/bot<TOKEN>/getUpdates`
- Dönen JSON'da `"chat":{"id":123456789}` → chat ID bu

### 2. Repoya yükle

GitHub'da yeni bir **private** repo aç (`fon-takip`), sonra:

```bash
cd fon-takip
git init
git add .
git commit -m "ilk"
git branch -M main
git remote add origin https://github.com/KULLANICI_ADIN/fon-takip.git
git push -u origin main
```

### 3. Secret'ları ekle

Repo sayfasında: **Settings → Secrets and variables → Actions →
New repository secret**. İki tane ekle:

| İsim | Değer |
|---|---|
| `TELEGRAM_BOT_TOKEN` | BotFather'ın verdiği token |
| `TELEGRAM_CHAT_ID` | Yukarıda bulduğun ID |

Secret'lar şifrelenir, log'larda görünmez, sen bile bir daha okuyamazsın.

### 4. Bir kere elle çalıştır

Repo → **Actions** sekmesi → sol menüden **Fon takip** → sağdaki
**Run workflow** butonu.

Yeşil tik gelirse iş bitti. Bir daha hiçbir şey yapmana gerek yok.

---

## Sonrasında

**Bildirim gelmezse iyi haber.** Sistem sadece eşik aşıldığında yazar.
Sessizlik "her şey belirlediğin sınırların içinde" demektir.

**Ayarları değiştirmek** istersen `config.yaml`'ı GitHub'ın web arayüzünden
düzenleyip kaydetmen yeter — bilgisayara inmene gerek yok. Örneğin
pozisyonların değişince:

```yaml
portfoy:
  pozisyonlar:
    THF: 10.0
    YEF: 5.0
    IDI: 5.0    # ekledin diyelim
```

**Aylık bakış** için ayda bir Actions sekmesine girip son çalışmanın log'una
göz atmak iyi olur — orada `rapor` çıktısı yoksa da hata olup olmadığını
görürsün.

---

## Neyin otomatikleşmediği

Dürüst olmak gerekirse iki şey elle kalıyor:

1. **Pozisyon oranlarını güncel tutmak.** Alım/satım yaptığında
   `config.yaml`'ı düzeltmezsen maruziyet hesabı yanlış çıkar. Sistem senin
   ne kadar aldığını bilemez.

2. **Alarm geldiğinde ne yapacağın.** Sistem sana "OZATD sermayenin %5,8'i
   oldu" der; bunun karar karşılığını önceden yazmadıysan, o an panikle karar
   verirsin. Eşikleri koyarken yanına ne yapacağını da not et.

Otomasyon bilgiyi getirir, kararı getirmez.

---

## iPhone — ev dışı (Cloudflare Tunnel)

Panel Acer’da kalır; Cloudflare tüneli HTTPS adres verir. Telefonda VPN yok.

1. Mac’ten kodu kopyala: `bash deploy/push-to-acer.sh`
2. Acer’da API anahtarı (yoksa üretilir) ve tünel binary:
   `cd ~/fon-takip && bash deploy/setup-ubuntu.sh && bash deploy/setup-tunnel.sh`
3. [Cloudflare Zero Trust](https://one.dash.cloudflare.com) → Networks → Tunnels → Create (Cloudflared).
   Token’ı `~/fon-takip/.env` içine `CLOUDFLARE_TUNNEL_TOKEN=...` olarak yaz.
   Public hostname: `https://fon.ALANADINIZ.com` → `http://127.0.0.1:5052`
4. `bash deploy/setup-tunnel.sh` tekrar.
5. iPhone uygulamada **Ayar**: tünel HTTPS adresi + `PANEL_API_KEY`.

Kalıcı adres için Cloudflare hesabına bağlı bir alan adı gerekir (ücretsiz plan yeter).
Safari’den tünel adresine girince anahtar sorulur; uygulama `X-Fon-Key` gönderir.

