"""Akıllı Güvenlik Kamerası - ana program.

Kamera görüntüsünde hareket algılanır, hareket olduğunda yüz algılama ile "insan mı?" diye
bakılır. Sistem STM32 kartındaki mavi USER butonu (veya web paneli / 'a' tuşu) ile kurulur.

Sistem kuruluyken:
  * İNSAN algılanırsa  -> STM32'ye ALARM komutu (LED hızlı yanıp söner), fotoğraf, MongoDB'ye "insan"
  * Sadece HAREKET varsa (perde, ışık...) -> alarm YOK, fotoğraf + MongoDB'ye "hareket"
Ayrıca tarayıcıda http://localhost:5000 adresinde canlı web paneli açılır.

Kullanım:
  python app/main.py                 # gerçek kart (COM port otomatik bulunur)
  python app/main.py --sim           # kart takılı değilken simülasyon ('b' = karttaki buton)
  python app/main.py --her-harekette-alarm   # insan algılamadan, her harekette alarm
  python app/main.py --web-yok       # web paneli açılmasın

Tuşlar:  a = sistemi kur/kapat   h = ısı haritası aç/kapa   b = buton (sim)   q = çıkış
"""
import argparse
import os
import time
import webbrowser
from datetime import datetime

import cv2

import hud
import web
from algilama import HareketAlgilayici, InsanAlgilayici, IsiHaritasi, KameraOkuyucu
from stm32_baglanti import SimSTM32, STM32Baglanti
from veritabani import OlayKaydi

KARE_KLASORU = os.path.join(os.path.dirname(__file__), "..", "veri", "kareler")
PENCERE = "Guvenlik Kamerasi"


def main():
    ap = argparse.ArgumentParser(description="STM32 destekli akıllı güvenlik kamerası")
    ap.add_argument("--sim", action="store_true", help="STM32 olmadan simülasyon modunda çalış")
    ap.add_argument("--port", help="STM32 COM portu (örn. COM5). Verilmezse otomatik bulunur")
    ap.add_argument("--kamera", type=int, default=0, help="kamera numarası")
    ap.add_argument("--esik", type=float, default=0.02, help="hareket eşiği (0-1 arası oran)")
    ap.add_argument("--bekleme", type=float, default=5.0, help="iki alarm arası en az saniye")
    ap.add_argument("--her-harekette-alarm", action="store_true", help="insan algılamayı kapat")
    ap.add_argument("--web-port", type=int, default=5000)
    ap.add_argument("--web-yok", action="store_true", help="web panelini başlatma")
    ap.add_argument("--tarayici-acma", action="store_true", help="web panelini tarayıcıda otomatik açma")
    args = ap.parse_args()

    os.makedirs(KARE_KLASORU, exist_ok=True)
    kart = SimSTM32() if args.sim else STM32Baglanti(args.port)
    print(f"[STM32] Bağlantı: {kart.port}")
    kayit = OlayKaydi()

    kamera = KameraOkuyucu(args.kamera)
    if not kamera.acik_mi():
        raise SystemExit("Kamera açılamadı. --kamera 1 gibi başka bir numara deneyin.")

    hareket_alg = HareketAlgilayici(args.esik)
    insan_alg = InsanAlgilayici()
    insan_algilama = insan_alg.aktif and not args.her_harekette_alarm
    isi = IsiHaritasi()
    isi_acik = True

    paylasim = web.Paylasim()
    web_adresi = "kapali"
    if not args.web_yok:
        web_adresi = web.baslat(paylasim, kayit, KARE_KLASORU, args.web_port)
        print(f"[WEB] Kontrol paneli: {web_adresi}")
        if not args.tarayici_acma:
            webbrowser.open(web_adresi)

    # Bugünün sayıları veritabanından okunur, sonra canlı olarak artırılır
    bugun = datetime.now().strftime("%Y-%m-%d")
    sayilar = kayit.tur_sayilari(bugun)
    bugun_alarm, bugun_hareket = sayilar.get("insan", 0), sayilar.get("hareket", 0)
    son = kayit.son_olaylar(1, tur="insan")
    son_alarm_str = son[0]["zaman"][11:19] if son and son[0]["zaman"].startswith(bugun) else ""

    kurulu = False
    son_alarm = 0.0          # son alarmın zamanı (bekleme süresi için)
    alarm_bitis = 0.0        # ekrandaki alarm efekti ne zamana kadar sürsün
    son_hareket_kaydi = 0.0  # insansız hareket kaydı en fazla 10 sn'de bir
    ardisik = 0              # gürültüyü elemek için art arda hareketli kare sayısı
    yuzler, kare_no, kamera_no = [], 0, 0
    baslangic = fps_zaman = time.time()
    fps, fps_sayac = 0.0, 0

    while True:
        kare, kamera_no = kamera.oku(kamera_no)
        if kare is None:
            print("Kameradan görüntü alınamadı.")
            break
        simdi = time.time()
        kare_no += 1

        # --- STM32'den gelen mesajlar ---
        for mesaj in kart.mesajlar():
            print(f"[STM32] {mesaj}")
            if mesaj == "STATE:ARMED" and not kurulu:
                kurulu = True
                kayit.ekle("kuruldu", kaynak="stm32")
            elif mesaj == "STATE:DISARMED" and kurulu:
                kurulu = False
                kayit.ekle("devre_disi", kaynak="stm32")

        # --- Web panelinden gelen komutlar (Kur / Kapat) ---
        while not paylasim.komutlar.empty():
            komut = paylasim.komutlar.get_nowait()
            print(f"[WEB] Komut: {komut}")
            kart.gonder(komut)

        # --- Görüntü işleme ---
        hareket, oran, kutular, maske = hareket_alg.isle(kare)
        isinma = simdi - baslangic < 2  # ilk 2 sn arka plan modeli öğreniyor
        ardisik = ardisik + 1 if (hareket and not isinma) else 0
        if not isinma:
            isi.ekle(maske)
        if insan_alg.aktif and kare_no % 2 == 0:  # yüz algılama her 2 karede bir (hız için)
            yuzler = insan_alg.bul(kare)
        insan_var = len(yuzler) > 0

        # --- Alarm kararı ---
        sadece_hareket = False
        if kurulu and ardisik >= 3:
            if (insan_var or not insan_algilama) and simdi - son_alarm > args.bekleme:
                son_alarm = simdi
                alarm_bitis = simdi + 3
                kart.gonder("ALARM")
                dosya = datetime.now().strftime("insan_%Y%m%d_%H%M%S.jpg")
                cv2.imwrite(os.path.join(KARE_KLASORU, dosya), kare)
                guven = max((y[4] for y in yuzler), default=0.0)
                kayit.ekle("insan", insan_sayisi=len(yuzler), guven=round(guven, 3),
                           alan_orani=round(oran, 4), kare=dosya)
                bugun_alarm += 1
                son_alarm_str = datetime.now().strftime("%H:%M:%S")
                print(f"[ALARM] İnsan algılandı ({len(yuzler)} kişi) -> {dosya}")
            elif not insan_var and insan_algilama:
                sadece_hareket = True
                if simdi - son_hareket_kaydi > 10:
                    son_hareket_kaydi = simdi
                    dosya = datetime.now().strftime("hareket_%Y%m%d_%H%M%S.jpg")
                    cv2.imwrite(os.path.join(KARE_KLASORU, dosya), kare)
                    kayit.ekle("hareket", alan_orani=round(oran, 4), nesne_sayisi=len(kutular), kare=dosya)
                    bugun_hareket += 1
                    print(f"[HAREKET] İnsan yok, alarm verilmedi (oran={oran:.3f})")

        # --- Ekran ---
        fps_sayac += 1
        if simdi - fps_zaman >= 1:
            fps, fps_sayac, fps_zaman = fps_sayac / (simdi - fps_zaman), 0, simdi
        durum = {
            "kurulu": kurulu, "kutular": kutular, "yuzler": yuzler, "insan_var": insan_var,
            "alarm_aktif": simdi < alarm_bitis, "sadece_hareket": sadece_hareket and simdi >= alarm_bitis,
            "port": kart.port, "kart_bagli": True, "vt": kayit.motor, "insan_algilama": insan_algilama,
            "bugun_alarm": bugun_alarm, "bugun_hareket": bugun_hareket, "son_alarm": son_alarm_str,
            "oran": oran, "web": web_adresi.replace("http://", ""), "fps": fps,
        }
        goruntu = isi.ciz(kare) if isi_acik else kare.copy()  # kare değişmesin: fotoğraflar temiz kalsın
        ekran = hud.birlestir(goruntu, durum)
        cv2.imshow(PENCERE, ekran)
        if not args.web_yok and kare_no % 2 == 0:
            ok_jpg, jpg = cv2.imencode(".jpg", ekran, [cv2.IMWRITE_JPEG_QUALITY, 75])
            if ok_jpg:
                paylasim.guncelle(jpg.tobytes(), {k: v for k, v in durum.items() if k not in ("kutular", "yuzler")})

        tus = cv2.waitKey(1) & 0xFF
        if tus == ord("q"):
            break
        elif tus == ord("a"):
            kart.gonder("DISARM" if kurulu else "ARM")
        elif tus == ord("h"):
            isi_acik = not isi_acik
        elif tus == ord("b") and isinstance(kart, SimSTM32):
            kart.buton_bas()

    kamera.kapat()
    cv2.destroyAllWindows()
    kart.kapat()


if __name__ == "__main__":
    main()
