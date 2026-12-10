"""Akıllı Güvenlik Kamerası - ana program.

Kamera görüntüsünde hareket algılanır. Sistem STM32 kartındaki mavi USER butonu ile
kurulur / devre dışı bırakılır. Sistem kuruluyken hareket görülürse:
  * STM32'ye ALARM komutu gider -> karttaki yeşil LED (LD2) hızlı yanıp söner,
  * hareketin fotoğrafı ./veri/kareler klasörüne kaydedilir,
  * olay MongoDB'ye (NoSQL) doküman olarak yazılır.

Kullanım:
  python app/main.py            # gerçek kart (otomatik COM port bulur)
  python app/main.py --sim      # kart takılı değilken simülasyon
  python app/main.py --port COM5 --kamera 1

Tuşlar:  a = sistemi kur/çöz (PC'den)   b = buton simülasyonu (--sim)   q = çıkış
"""
import argparse
import os
import time
from datetime import datetime

import cv2

from stm32_baglanti import SimSTM32, STM32Baglanti
from veritabani import OlayKaydi

KARE_KLASORU = os.path.join(os.path.dirname(__file__), "..", "veri", "kareler")


class HareketAlgilayici:
    """Arka plan çıkarma (MOG2) ile hareket eden bölgeleri bulur."""

    def __init__(self, esik_orani=0.02):
        self.arka_plan = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=40, detectShadows=False)
        self.esik_orani = esik_orani  # görüntünün yüzde kaçı hareket ederse "hareket" sayılsın
        self.cekirdek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

    def isle(self, kare):
        gri = cv2.GaussianBlur(cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY), (21, 21), 0)
        maske = self.arka_plan.apply(gri)
        maske = cv2.morphologyEx(maske, cv2.MORPH_OPEN, self.cekirdek)
        maske = cv2.dilate(maske, self.cekirdek, iterations=2)

        oran = cv2.countNonZero(maske) / maske.size
        kutular = []
        konturlar, _ = cv2.findContours(maske, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for k in konturlar:
            if cv2.contourArea(k) > 800:
                kutular.append(cv2.boundingRect(k))
        return oran >= self.esik_orani, oran, kutular, maske


def main():
    ap = argparse.ArgumentParser(description="STM32 destekli hareket algılayan güvenlik kamerası")
    ap.add_argument("--sim", action="store_true", help="STM32 olmadan simülasyon modunda çalış")
    ap.add_argument("--port", help="STM32 COM portu (örn. COM5). Verilmezse otomatik bulunur")
    ap.add_argument("--kamera", type=int, default=0, help="kamera numarası")
    ap.add_argument("--esik", type=float, default=0.02, help="hareket eşiği (0-1 arası oran)")
    ap.add_argument("--bekleme", type=float, default=5.0, help="iki alarm arası en az saniye")
    args = ap.parse_args()

    os.makedirs(KARE_KLASORU, exist_ok=True)
    kart = SimSTM32() if args.sim else STM32Baglanti(args.port)
    print(f"[STM32] Bağlantı: {kart.port}")
    kayit = OlayKaydi()

    kamera = cv2.VideoCapture(args.kamera, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(args.kamera)
    if not kamera.isOpened():
        raise SystemExit("Kamera açılamadı. --kamera 1 gibi başka bir numara deneyin.")

    algilayici = HareketAlgilayici(args.esik)
    kurulu = False
    son_alarm = 0.0
    ardisik = 0  # gürültüyü elemek için art arda hareketli kare sayısı
    baslangic = time.time()

    while True:
        ok, kare = kamera.read()
        if not ok:
            print("Kameradan görüntü alınamadı.")
            break

        # --- STM32'den gelen mesajları işle ---
        for mesaj in kart.mesajlar():
            print(f"[STM32] {mesaj}")
            if mesaj == "STATE:ARMED" and not kurulu:
                kurulu = True
                kayit.ekle("kuruldu", kaynak="stm32")
            elif mesaj == "STATE:DISARMED" and kurulu:
                kurulu = False
                kayit.ekle("devre_disi", kaynak="stm32")

        # --- Görüntü işleme ---
        hareket, oran, kutular, maske = algilayici.isle(kare)
        isinma = time.time() - baslangic < 2  # ilk 2 sn arka plan modeli öğreniyor
        ardisik = ardisik + 1 if (hareket and not isinma) else 0

        for (x, y, w, h) in kutular:
            cv2.rectangle(kare, (x, y), (x + w, y + h), (0, 0, 255) if kurulu else (0, 200, 255), 2)

        if kurulu and ardisik >= 3 and time.time() - son_alarm > args.bekleme:
            son_alarm = time.time()
            dosya = datetime.now().strftime("hareket_%Y%m%d_%H%M%S.jpg")
            cv2.imwrite(os.path.join(KARE_KLASORU, dosya), kare)
            kart.gonder("ALARM")
            kayit.ekle("hareket", alan_orani=round(oran, 4), nesne_sayisi=len(kutular), kare=dosya)
            print(f"[ALARM] Hareket! oran={oran:.3f} -> {dosya}")

        # --- Ekran bilgileri ---
        durum = "KURULU" if kurulu else "DEVRE DISI"
        renk = (0, 0, 255) if kurulu else (0, 200, 0)
        cv2.putText(kare, f"Sistem: {durum}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, renk, 2)
        cv2.putText(kare, f"Hareket orani: {oran*100:.1f}%", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.putText(kare, f"VT: {kayit.motor}  Port: {kart.port}", (10, kare.shape[0] - 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)
        if time.time() - son_alarm < 1.5:
            cv2.putText(kare, "ALARM!", (kare.shape[1] - 160, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)

        cv2.imshow("Guvenlik Kamerasi", kare)
        cv2.imshow("Hareket Maskesi", cv2.resize(maske, (320, 240)))

        tus = cv2.waitKey(1) & 0xFF
        if tus == ord("q"):
            break
        elif tus == ord("a"):
            kart.gonder("DISARM" if kurulu else "ARM")
        elif tus == ord("b") and isinstance(kart, SimSTM32):
            kart.buton_bas()

    kamera.release()
    cv2.destroyAllWindows()
    kart.kapat()


if __name__ == "__main__":
    main()
