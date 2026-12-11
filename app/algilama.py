"""Görüntü işleme: hareket algılama, hareket ısı haritası ve insan (yüz) algılama."""
import os
import threading

import cv2
import numpy as np

MODEL_YOLU = os.path.join(os.path.dirname(__file__), "..", "models", "face_detection_yunet_2023mar.onnx")


class KameraOkuyucu:
    """Kamerayı ayrı bir iş parçacığında okur. Ana döngü kameranın yeni kareyi göndermesini
    beklemez, her zaman en son kareyi alır; böylece görüntü işleme ile okuma aynı anda yürür."""

    def __init__(self, kaynak):
        self.cap = cv2.VideoCapture(kaynak, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(kaynak)
        self.kare, self.no, self.calisiyor = None, 0, self.cap.isOpened()
        self.kilit = threading.Lock()
        if self.calisiyor:
            threading.Thread(target=self._dongu, daemon=True).start()

    def acik_mi(self):
        return self.calisiyor

    def _dongu(self):
        while self.calisiyor:
            ok, kare = self.cap.read()
            if not ok:
                self.calisiyor = False
                break
            with self.kilit:
                self.kare, self.no = kare, self.no + 1

    def oku(self, son_no=0):
        """(kare, no) döndürür; yeni kare gelene kadar çok kısa bekler."""
        for _ in range(200):
            with self.kilit:
                if self.kare is not None and self.no != son_no:
                    return self.kare.copy(), self.no
            if not self.calisiyor:
                return None, son_no
            threading.Event().wait(0.002)
        return None, son_no

    def kapat(self):
        self.calisiyor = False
        self.cap.release()


class HareketAlgilayici:
    """Arka plan çıkarma (MOG2) ile hareket eden bölgeleri bulur.

    MOG2, her pikselin "normal" (arka plan) halini zamanla öğrenir; o halden farklı olan
    pikseller ön plan, yani hareket sayılır.
    """

    def __init__(self, esik_orani=0.02):
        self.arka_plan = cv2.createBackgroundSubtractorMOG2(history=300, varThreshold=40, detectShadows=False)
        self.esik_orani = esik_orani  # görüntünün yüzde kaçı değişirse "hareket" sayılsın
        self.cekirdek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

    def isle(self, kare):
        gri = cv2.GaussianBlur(cv2.cvtColor(kare, cv2.COLOR_BGR2GRAY), (21, 21), 0)
        maske = self.arka_plan.apply(gri)
        maske = cv2.morphologyEx(maske, cv2.MORPH_OPEN, self.cekirdek)   # tek tük gürültüyü sil
        maske = cv2.dilate(maske, self.cekirdek, iterations=2)           # parçaları birleştir

        oran = cv2.countNonZero(maske) / maske.size
        kutular = []
        konturlar, _ = cv2.findContours(maske, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for k in konturlar:
            if cv2.contourArea(k) > 800:
                kutular.append(cv2.boundingRect(k))
        return oran >= self.esik_orani, oran, kutular, maske


class IsiHaritasi:
    """Hareket maskelerini zamanla biriktirir: odada en çok hareket olan yerler 'ısınır'.
    Hız için 1/4 çözünürlükte hesaplanır, çizerken büyütülür."""

    def __init__(self, sonum=0.985, olcek=4):
        self.harita = None
        self.sonum = sonum  # her karede eski hareket biraz unutulur
        self.olcek = olcek

    def ekle(self, maske):
        kucuk = cv2.resize(maske, (maske.shape[1] // self.olcek, maske.shape[0] // self.olcek),
                           interpolation=cv2.INTER_AREA)
        if self.harita is None:
            self.harita = np.zeros(kucuk.shape, dtype=np.float32)
        self.harita = self.harita * self.sonum + (kucuk.astype(np.float32) / 255.0) * (1 - self.sonum) * 6

    def ciz(self, kare, saydamlik=0.4):
        if self.harita is None:
            return kare.copy()
        # Renklendirme küçük haritada yapılır (16 kat az piksel), sonra büyütülür
        normal = cv2.convertScaleAbs(self.harita, alpha=255)
        renkli = cv2.applyColorMap(normal, cv2.COLORMAP_JET)
        _, maske = cv2.threshold(normal, 25, 255, cv2.THRESH_BINARY)  # hareketsiz yerler boyanmasın
        boyut = (kare.shape[1], kare.shape[0])
        renkli = cv2.resize(renkli, boyut, interpolation=cv2.INTER_LINEAR)
        maske = cv2.resize(maske, boyut, interpolation=cv2.INTER_NEAREST)
        sonuc = kare.copy()
        cv2.copyTo(cv2.addWeighted(kare, 1 - saydamlik, renkli, saydamlik, 0), maske, sonuc)
        return sonuc


class InsanAlgilayici:
    """YuNet derin öğrenme modeli ile yüz algılama (OpenCV FaceDetectorYN).

    Hareket olduğunda "bu bir insan mı?" sorusunu cevaplar. Perde, ışık değişimi, kedi gibi
    insan olmayan hareketler alarm vermez; böylece yanlış alarmlar azalır.
    """

    def __init__(self, guven=0.75):
        self.aktif = os.path.exists(MODEL_YOLU)
        self.boyut = None
        self.guven = guven
        if self.aktif:
            self.model = cv2.FaceDetectorYN.create(MODEL_YOLU, "", (320, 240), guven, 0.3, 50)

    def bul(self, kare):
        """Karedeki yüzleri [(x, y, w, h, guven), ...] olarak döndürür."""
        if not self.aktif:
            return []
        h, w = kare.shape[:2]
        kucuk = cv2.resize(kare, (w // 2, h // 2))  # hız için yarı boyutta ara, sonra 2 ile çarp
        if self.boyut != kucuk.shape[:2]:
            self.model.setInputSize((kucuk.shape[1], kucuk.shape[0]))
            self.boyut = kucuk.shape[:2]
        _, yuzler = self.model.detect(kucuk)
        if yuzler is None:
            return []
        return [(int(y[0] * 2), int(y[1] * 2), int(y[2] * 2), int(y[3] * 2), float(y[-1])) for y in yuzler]
