"""Güvenlik kamerası ekran tasarımı (HUD): REC göstergesi, saat, çerçeve, alarm efekti, yan panel."""
import time
from datetime import datetime

import cv2
import numpy as np

YAZI = cv2.FONT_HERSHEY_SIMPLEX
KIRMIZI, SARI, YESIL, GRI, BEYAZ = (40, 40, 230), (0, 210, 255), (80, 200, 80), (150, 150, 150), (240, 240, 240)
PANEL_GENISLIK = 270


def yazi(img, metin, xy, boy=0.5, renk=BEYAZ, kalin=1, golge=True):
    """Kamera görüntüsü üstünde okunaklı olsun diye siyah gölgeli yazı."""
    if golge:
        cv2.putText(img, metin, xy, YAZI, boy, (0, 0, 0), kalin + 3, cv2.LINE_AA)
    cv2.putText(img, metin, xy, YAZI, boy, renk, kalin, cv2.LINE_AA)


def kose_cerceve(img, renk, uzunluk=30, kalin=2, bosluk=12):
    h, w = img.shape[:2]
    for (x, y, dx, dy) in [(bosluk, bosluk, 1, 1), (w - bosluk, bosluk, -1, 1),
                           (bosluk, h - bosluk, 1, -1), (w - bosluk, h - bosluk, -1, -1)]:
        cv2.line(img, (x, y), (x + dx * uzunluk, y), renk, kalin)
        cv2.line(img, (x, y), (x, y + dy * uzunluk), renk, kalin)


def kamera_katmani(kare, d):
    """Kamera görüntüsünün üstüne güvenlik kamerası öğelerini çizer. d: durum sözlüğü."""
    img = kare
    h, w = img.shape[:2]
    simdi = time.time()
    yanip_sonen = int(simdi * 2) % 2 == 0

    # Hareket kutuları (sarı) ve yüzler (kırmızı)
    for (x, y, bw, bh) in d["kutular"]:
        cv2.rectangle(img, (x, y), (x + bw, y + bh), SARI if not d["insan_var"] else (0, 140, 255), 1)
    for (x, y, bw, bh, g) in d["yuzler"]:
        cv2.rectangle(img, (x, y), (x + bw, y + bh), KIRMIZI, 2)
        cv2.line(img, (x + bw // 2, y - 6), (x + bw // 2, y + bh + 6), KIRMIZI, 1)
        cv2.line(img, (x - 6, y + bh // 2), (x + bw + 6, y + bh // 2), KIRMIZI, 1)
        yazi(img, f"INSAN %{int(g * 100)}", (x, max(15, y - 8)), 0.5, KIRMIZI, 1)

    kose_cerceve(img, BEYAZ if not d["kurulu"] else KIRMIZI)

    # Sol üst: REC / BEKLEMEDE
    if d["kurulu"]:
        if yanip_sonen:
            cv2.circle(img, (34, 38), 8, KIRMIZI, -1)
        yazi(img, "REC  IZLENIYOR", (50, 44), 0.6, KIRMIZI, 2)
    else:
        cv2.circle(img, (34, 38), 8, GRI, 2)
        yazi(img, "BEKLEMEDE", (50, 44), 0.6, GRI, 2)
    yazi(img, "CAM-01", (28, 68), 0.45, BEYAZ)

    # Sağ üst: tarih ve saat
    zaman = datetime.now().strftime("%d.%m.%Y  %H:%M:%S")
    (tw, _), _ = cv2.getTextSize(zaman, YAZI, 0.55, 1)
    yazi(img, zaman, (w - tw - 28, 44), 0.55, BEYAZ)

    # Alarm efekti: yanıp sönen kırmızı kenar + bant
    if d["alarm_aktif"]:
        if yanip_sonen:
            cv2.rectangle(img, (0, 0), (w - 1, h - 1), KIRMIZI, 14)
        bant = img.copy()
        cv2.rectangle(bant, (0, h // 2 - 32), (w, h // 2 + 32), (0, 0, 170), -1)
        cv2.addWeighted(bant, 0.65, img, 0.35, 0, img)
        metin = "!! ALARM - INSAN ALGILANDI !!"
        (tw, _), _ = cv2.getTextSize(metin, YAZI, 0.9, 2)
        yazi(img, metin, ((w - tw) // 2, h // 2 + 10), 0.9, BEYAZ, 2)
    elif d["sadece_hareket"]:
        metin = "HAREKET VAR - insan yok, alarm verilmedi"
        (tw, _), _ = cv2.getTextSize(metin, YAZI, 0.5, 1)
        cv2.rectangle(img, ((w - tw) // 2 - 10, h - 58), ((w + tw) // 2 + 10, h - 32), (0, 120, 160), -1)
        yazi(img, metin, ((w - tw) // 2, h - 40), 0.5, BEYAZ)
    return img


def satir(panel, y, etiket, deger, renk=BEYAZ):
    yazi(panel, etiket, (16, y), 0.42, GRI, golge=False)
    yazi(panel, deger, (130, y), 0.48, renk, 1, golge=False)


def yan_panel(yukseklik, d):
    panel = np.full((yukseklik, PANEL_GENISLIK, 3), (28, 24, 22), dtype=np.uint8)
    cv2.rectangle(panel, (0, 0), (PANEL_GENISLIK, 54), (45, 38, 35), -1)
    yazi(panel, "GUVENLIK SISTEMI", (16, 24), 0.6, BEYAZ, 2, golge=False)
    yazi(panel, "STM32 + OpenCV + MongoDB", (16, 44), 0.38, GRI, golge=False)

    # Sistem durumu kutusu
    renk = KIRMIZI if d["kurulu"] else YESIL
    cv2.rectangle(panel, (14, 68), (PANEL_GENISLIK - 14, 104), renk, -1)
    metin = "SISTEM KURULU" if d["kurulu"] else "SISTEM KAPALI"
    (tw, _), _ = cv2.getTextSize(metin, YAZI, 0.6, 2)
    cv2.putText(panel, metin, ((PANEL_GENISLIK - tw) // 2, 93), YAZI, 0.6, BEYAZ, 2, cv2.LINE_AA)

    y = 132
    satir(panel, y, "STM32", d["port"], YESIL if d["kart_bagli"] else KIRMIZI); y += 26
    satir(panel, y, "Veritabani", d["vt"]); y += 26
    satir(panel, y, "Insan algilama", "acik" if d["insan_algilama"] else "kapali",
          YESIL if d["insan_algilama"] else GRI); y += 26
    satir(panel, y, "Bugun alarm", str(d["bugun_alarm"]), KIRMIZI if d["bugun_alarm"] else BEYAZ); y += 26
    satir(panel, y, "Bugun hareket", str(d["bugun_hareket"])); y += 26
    satir(panel, y, "Son alarm", d["son_alarm"] or "-"); y += 30

    # Hareket oranı çubuğu
    yazi(panel, "Hareket orani", (16, y), 0.42, GRI, golge=False)
    y += 10
    cv2.rectangle(panel, (16, y), (PANEL_GENISLIK - 16, y + 12), (70, 70, 70), 1)
    dolu = int((PANEL_GENISLIK - 34) * min(1.0, d["oran"] / 0.2))
    cv2.rectangle(panel, (17, y + 1), (17 + dolu, y + 11), SARI if d["oran"] < 0.02 else (0, 140, 255), -1)
    y += 34

    yazi(panel, f"Web paneli: {d['web']}", (16, y), 0.4, (255, 200, 120)); y += 20
    yazi(panel, f"FPS: {d['fps']:.0f}", (16, y), 0.4, GRI, golge=False)

    # Tuşlar
    alt = yukseklik - 70
    cv2.line(panel, (14, alt - 14), (PANEL_GENISLIK - 14, alt - 14), (70, 70, 70), 1)
    for i, t in enumerate(["a / mavi buton : kur - kapat", "h : isi haritasi ac/kapa", "q : cikis"]):
        yazi(panel, t, (16, alt + i * 20), 0.4, GRI, golge=False)
    return panel


def birlestir(kare, d):
    """Kamera görüntüsü + yan panel = tek ekran."""
    sol = kamera_katmani(kare, d)
    return np.hstack([sol, yan_panel(sol.shape[0], d)])
