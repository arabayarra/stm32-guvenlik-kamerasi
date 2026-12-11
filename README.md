# Akıllı Güvenlik Kamerası (STM32 + OpenCV + MongoDB)

Kamera görüntüsünde **hareket** algılayan ve hareket olunca **insan olup olmadığını** (yapay zeka ile
yüz algılama) kontrol eden bir güvenlik sistemi. Sistem **NUCLEO-G491RE** kartındaki mavi USER butonu,
klavye veya **web paneli** ile kurulur/kapatılır.

Sistem kuruluyken:
* **İnsan** algılanırsa → kartın LED'i alarm verir, fotoğraf çekilir, olay MongoDB'ye `insan` olarak yazılır.
* Sadece **hareket** varsa (perde, ışık değişimi…) → alarm verilmez, olay `hareket` olarak kaydedilir.
* Tarayıcıda **http://localhost:5000** adresinde canlı **kontrol paneli** açılır: canlı görüntü, istatistik,
  saatlik grafik, alarm fotoğrafları ve "Sistemi Kur / Kapat" butonları (komut web → Python → STM32 gider).

Ekran gerçek bir güvenlik kamerası gibidir: REC göstergesi, saat, alarmda yanıp sönen kırmızı çerçeve,
odadaki hareketi gösteren **ısı haritası** ve STM32 durum paneli.

| Bileşen | Projede nasıl kullanıldı |
|---|---|
| **Kamera** | OpenCV ile görüntü alma, MOG2 arka plan çıkarma ile hareket, **YuNet derin öğrenme modeli ile yüz (insan) algılama**, hareket ısı haritası |
| **STM32** | Seri port (pyserial) ile iki yönlü haberleşme: kart → PC buton olayları/durum, PC → kart ALARM komutu, LED kontrolü |
| **NoSQL** | MongoDB (`guvenlik_kamerasi.olaylar` koleksiyonu). Sunucu yoksa aynı API'li gömülü **MontyDB** |
| **venv** | `venv/` sanal ortamı |
| **requirements.txt** | Kütüphaneler sürümleriyle |

## Klasör yapısı
```
app/main.py             ana program: kamera döngüsü, alarm kararı
app/algilama.py         hareket algılama, ısı haritası, insan (yüz) algılama, kamera okuyucu
app/hud.py              güvenlik kamerası ekran tasarımı
app/web.py              web paneli (Flask) + templates/panel.html
app/stm32_baglanti.py   seri port haberleşmesi + simülasyon
app/veritabani.py       MongoDB / MontyDB katmanı
app/rapor.py            veri tabanından rapor okuma
models/                 YuNet yüz algılama modeli (OpenCV Zoo, MIT lisans)
firmware/GuvenlikAlarm/                      STM32CubeIDE projesi (HAL, C)
   GuvenlikAlarm.ioc                         CubeMX pin/saat ayarları
   Core/Src/main.c                           kart programı (USER CODE bölümleri)
firmware/GuvenlikAlarm.bin                   hazır derlenmiş dosya
```

## Hızlı başlatma (tek tık)
`calistir.bat` dosyasına çift tıklayın. Sırasıyla: Python yoksa kurar (winget / python.org, yönetici izni gerekmez),
`venv` + `requirements.txt` kurar, STM32 kartı programlar (ST-LINK ya da NOD_G491RE diskine kopyalayarak),
`app/main.py`'yi açar ve program kapanınca `app/rapor.py` ile raporu gösterir.

## Kurulum
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
(`Activate.ps1` hata verirse: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`)

## STM32'yi programlama (STM32CubeIDE)
Kart yazılımı **STM32CubeIDE** ile, ST'nin **HAL** kütüphanesi kullanılarak C dilinde yazıldı.
- **LPUART1** (PA2/PA3, 115200 baud): ST-LINK üzerinden bilgisayarla haberleşme, alma işlemi kesme (interrupt) ile
- **GPIO**: LD2 LED (PA5) çıkış, B1 butonu (PC13) giriş
- Saat: HSI 16 MHz → PLL → 170 MHz

**CubeIDE ile açma (STM32CubeIDE 2.x):** `File > STM32 Project Create/Import > Import STM32 Project > STM32 CMake Project` →
Project name: `GuvenlikAlarm`, Source directory: `firmware/GuvenlikAlarm` → Next → MCU: **STM32G491RETx** → Finish.
Sonra `Project > Build All` (0 error, 0 warning) ve **Run** (yeşil ok) ile karta yüklenir.
`GuvenlikAlarm.ioc` dosyası pin/saat ayarlarının CubeMX karşılığıdır (STM32CubeMX ile açılabilir).

**Hızlı yol (CubeIDE açmadan):** kartı tak → bilgisayarda **NOD_G491RE** sürücüsü görünür →
`firmware/GuvenlikAlarm.bin` dosyasını içine sürükle. Kart açılınca LED 3 kez yanıp söner → hazır.

## Çalıştırma
```powershell
python app/main.py                        # kart takılıyken (COM port otomatik bulunur)
python app/main.py --sim                  # kart yokken simülasyon (b tuşu = karttaki buton)
python app/main.py --her-harekette-alarm  # insan algılama kapalı, her harekette alarm
python app/main.py --web-yok              # web paneli olmadan
python app/rapor.py                       # kayıtlı olayların raporu
```
Tuşlar: `a` = sistemi kur/kapat, `h` = ısı haritası aç/kapa, `q` = çıkış.
Web paneli program açılınca tarayıcıda kendiliğinden açılır: http://localhost:5000

**Demo:** mavi butona bas (ya da web panelinde "Sistemi Kur") → LED nabız gibi yanıp söner (KURULU) →
kameranın önünde yüzünü göster → ekranda **ALARM - INSAN ALGILANDI**, LED hızlı yanıp söner, fotoğraf çekilir,
web panelinde sayaç/grafik/galeri güncellenir. Yüzünü kapatıp sadece elini salla → "HAREKET VAR - insan yok",
alarm verilmez. Çıkınca `app/rapor.py`.

## Haberleşme protokolü (115200 baud)
| Yön | Mesaj | Anlamı |
|---|---|---|
| PC → STM32 | `ARM` / `DISARM` | sistemi kur / çöz |
| PC → STM32 | `ALARM` | 3 sn alarm (LED hızlı yanıp söner) |
| PC → STM32 | `PING`, `STATUS` | bağlantı testi, durum sorgu |
| STM32 → PC | `BTN` | mavi butona basıldı |
| STM32 → PC | `STATE:ARMED` / `STATE:DISARMED` | güncel durum |

## Örnek MongoDB dokümanları
```json
{ "zaman": "2026-12-11T08:44:54", "tur": "insan", "insan_sayisi": 1, "guven": 0.92, "alan_orani": 0.161, "kare": "insan_20261211_084454.jpg" }
{ "zaman": "2026-12-11T08:33:42", "tur": "hareket", "alan_orani": 0.0732, "nesne_sayisi": 2, "kare": "hareket_20261211_083342.jpg" }
{ "zaman": "2026-12-11T08:44:52", "tur": "kuruldu", "kaynak": "stm32" }
```
Gerçek MongoDB kullanmak için: MongoDB Community Server kurun (varsayılan `localhost:27017`) ya da
`$env:MONGO_URI="mongodb+srv://..."` ile Atlas adresi verin.
