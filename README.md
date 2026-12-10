# Akıllı Güvenlik Kamerası (STM32 + OpenCV + MongoDB)

Kamera görüntüsünde **hareket algılayan** bir güvenlik sistemi. Sistem, **NUCLEO-G491RE** kartındaki
mavi USER butonu ile kurulur/çözülür. Sistem kuruluyken hareket görülürse kartın LED'i alarm verir,
fotoğraf kaydedilir ve olay **MongoDB**'ye yazılır.

| Bileşen | Projede nasıl kullanıldı |
|---|---|
| **Kamera** | OpenCV ile görüntü alma, MOG2 arka plan çıkarma, morfolojik işlem, kontur ile hareketli bölge tespiti |
| **STM32** | Seri port (pyserial) ile iki yönlü haberleşme: kart → PC buton olayları/durum, PC → kart ALARM komutu, LED kontrolü |
| **NoSQL** | MongoDB (`guvenlik_kamerasi.olaylar` koleksiyonu). Sunucu yoksa aynı API'li gömülü **MontyDB** |
| **venv** | `venv/` sanal ortamı |
| **requirements.txt** | Kütüphaneler sürümleriyle |

## Klasör yapısı
```
app/main.py             ana program (kamera + hareket algılama + alarm)
app/stm32_baglanti.py   seri port haberleşmesi + simülasyon
app/veritabani.py       MongoDB / MontyDB katmanı
app/rapor.py            veri tabanından rapor okuma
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
python app/main.py          # kart takılıyken (COM port otomatik bulunur)
python app/main.py --sim    # kart yokken simülasyon (b tuşu = karttaki buton)
python app/rapor.py         # kayıtlı olayların raporu
```
Tuşlar: `a` = PC'den sistemi kur/çöz, `q` = çıkış.

**Demo:** mavi butona bas → LED nabız gibi yanıp sönmeye başlar (KURULU) → kameranın önünde el salla →
LED hızlı yanıp söner, ekranda ALARM yazar, `veri/kareler/` içine fotoğraf düşer → `python app/rapor.py`.

## Haberleşme protokolü (115200 baud)
| Yön | Mesaj | Anlamı |
|---|---|---|
| PC → STM32 | `ARM` / `DISARM` | sistemi kur / çöz |
| PC → STM32 | `ALARM` | 3 sn alarm (LED hızlı yanıp söner) |
| PC → STM32 | `PING`, `STATUS` | bağlantı testi, durum sorgu |
| STM32 → PC | `BTN` | mavi butona basıldı |
| STM32 → PC | `STATE:ARMED` / `STATE:DISARMED` | güncel durum |

## Örnek MongoDB dokümanı
```json
{ "zaman": "2026-12-10T14:32:05", "tur": "hareket", "alan_orani": 0.0812, "nesne_sayisi": 2, "kare": "hareket_20261210_143205.jpg" }
```
Gerçek MongoDB kullanmak için: MongoDB Community Server kurun (varsayılan `localhost:27017`) ya da
`$env:MONGO_URI="mongodb+srv://..."` ile Atlas adresi verin.
