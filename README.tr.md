# fon-takip

[English README](README.md)

TLY / TMV / THF / KHA fonlarının yoğunlaşmasını, gerçek hisse maruziyetini ve
çıkış sinyallerini takip eder; eşik aşımında Telegram'a bildirim atar.

Bu bir yatırım tavsiyesi aracı değil — sadece kendi koyduğun eşiklere göre
sana haber veren bir gözcü.

---

## Ne yapıyor

**1. Yoğunlaşma takibi.** KAP aylık portföy dağılım raporlarını (PDF) indirip
her hissenin fon içindeki ağırlığını çıkarır. Tek hisse veya çekirdek küme
eşiği aşarsa uyarır.

**2. Gerçek maruziyet (look-through).** Asıl değerli kısım burası. Fon
ağırlıklarını kendi pozisyon büyüklüklerinle çarpar ve "toplam sermayemin
yüzde kaçı OZATD'de?" sorusunu cevaplar. Dört fonun da aynı hisseleri
taşıdığı bir yapıda, portföyünde kaç satır göründüğünün bir anlamı yok —
önemli olan bu tablo.

**3. Çıkış sinyali.** TEFAS'tan tedavüldeki pay sayısını çeker. Fiyat düşse
bile fon büyüklüğü artabilir; ama **pay sayısı düşüşü net çıkış demektir.**
Düşük likiditeli hisselerde yoğunlaşmış bir fonda kaçışı erken görmenin en
temiz yolu bu.

**4. SPK bülten taraması.** Haftalık bültenleri indirip takip listendeki
hisse/kurum adlarını arar; "geçici işlem yasağı", "idari para cezası",
"yoğunlaşma", "ilişkili taraf" gibi ifadeler geçerse kritik işaretler.

**5. Senaryo modelleme.** "THF'ye sermayemin %5'ini koysam maruziyetim ne
olur?" sorusunu para koymadan önce cevaplar.

---

## Kurulum

```bash
cd fon-takip
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m pytest tests/ -q      # 8 test geçmeli
```

**Kontrol noktası 1:** testler geçtiyse parser çalışıyor demektir.

### Telegram

Zaten bir botun var, aynısını kullanabilirsin. Yoksa: BotFather → `/newbot` →
token. Chat ID için bota bir mesaj at, sonra:
`https://api.telegram.org/bot<TOKEN>/getUpdates`

```bash
export TELEGRAM_BOT_TOKEN="..."
export TELEGRAM_CHAT_ID="..."
```

Token yoksa alarmlar konsola yazılır — önce böyle deneyebilirsin.

### Pozisyonlarını gir

`config.yaml` içinde:

```yaml
portfoy:
  pozisyonlar:
    THF: 10.0    # toplam sermayenin yüzdesi
    YEF: 5.0
```

Bunları güncel tutmazsan maruziyet hesabı anlamsızlaşır.

---

## Komutlar

```bash
python fon_takip.py rapor              # durum özeti, ekrana
python fon_takip.py senaryo THF=5       # ekleme öncesi simülasyon
python fon_takip.py senaryo THF=3 KHA=2
python fon_takip.py kontrol             # kuralları çalıştır, yeni alarmları gönder
python fon_takip.py spk                 # sadece SPK bültenleri
```

**Kontrol noktası 2:** `rapor` komutu dört fon için de pozisyon listesi
basıyorsa veri akışı sağlam demektir.

---

## Eşikler

`config.yaml` → `esikler`. Varsayılanlar başlangıç noktası, kendine göre ayarla:

| Eşik | Varsayılan | Ne demek |
|---|---|---|
| `tek_hisse_agirligi` | %20 | Bir fon tek hisseye bu kadarını verirse |
| `kume_agirligi` | %40 | Çekirdek kümenin fon içindeki toplamı |
| `tek_hisse_maruziyeti` | %4 | **Tek hissenin toplam sermayendeki payı** |
| `cikis_gun` / `cikis_yuzde` | 3 gün / %1,5 | Pay sayısı düşüşü |
| `drawdown_yuzde` | %15 | Fon fiyatının zirveden geri çekilmesi |

En önemlisi `tek_hisse_maruziyeti`. Diğerleri fonun ne yaptığını, bu senin ne
kadar risk taşıdığını ölçüyor.

Aynı alarm her çalışmada tekrar gelmez — `.durum.json` gönderilenleri tutar,
sadece değer anlamlı ölçüde değişirse yeniden bildirir.

---

## Zamanlama (macOS)

`com.fontakip.plist` içindeki `KULLANICI` ve token alanlarını doldur:

```bash
cp com.fontakip.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.fontakip.plist
```

Hafta içi 18:45'te çalışır (seans kapanışı sonrası). KAP portföy dağılım
raporları ayın ilk iş günlerinde yayımlanır, o yüzden günlük çalışması yeterli.

---

## Bilinmesi gerekenler

**Portföy raporu kaynağı.** PDF'ler Fintables'ın KAP eki aynasından çekiliyor
(`storage.fintables.com/.../KOD_YYYY.MM.pdf`). KAP'ın kendi arayüzünden
çekmekten çok daha stabil bir URL şeması, ama üçüncü taraf — bir gün
değişebilir. Değişirse `fon_takip.py` içindeki `RAPOR_URL` sabitini
güncellemek yeterli, parser aynı kalır.

**Ağırlık tanımı.** Rapordaki üç yüzdeden sonuncusu (FTD — Fon Toplam
Değeri'ne göre) alınıyor. TEFAS ve fon bültenlerinin gösterdiği ağırlık bu.
Aynı hisse birden fazla satırda görünebiliyor (farklı alış tarihleri, negatif
düzeltme satırları); ticker bazında toplanıyor.

**Doğrulama.** Parser THF Temmuz-2026 raporuyla test edildi: çıkan hisse
toplamı raporun kendi `GRUP TOPLAMI` satırıyla (%91,40) ve tek tek ağırlıklar
TEFAS'ın yayımladığı değerlerle birebir tutuyor.

**TMV TEFAS'a kapalı.** TEFAS sorgusu boş dönebilir; portföy raporu tarafı
yine çalışır. Kod bunu sessizce geçiyor.

**Veri gecikmesi.** Portföy dağılım raporları aylık ve geriye dönük. Yani
yoğunlaşma alarmı en fazla bir ay gecikmeli gelir. Anlık sinyal için TEFAS
tarafı (pay sayısı, drawdown) daha hızlı — kaçış başlarsa oradan görürsün.
SPK'nın gündemdeki taslak rehberi kabul edilirse serbest fon raporlama
sıklığı iki haftaya çıkacak; o zaman bu gecikme yarıya iner.
