"""STM32 (NUCLEO-G491RE) ile seri port üzerinden haberleşme.

Protokol (115200 baud, satır sonu '\n'):
  PC  -> STM32 : PING | ARM | DISARM | ALARM | STATUS
  STM32 -> PC  : READY | PONG | STATE:ARMED | STATE:DISARMED | BTN | ALARM:OK
"""
import queue
import threading
import time

import serial
from serial.tools import list_ports

ST_VID = 0x0483  # STMicroelectronics USB vendor id (ST-LINK sanal COM portu)


def stm32_portu_bul():
    """Bilgisayara bağlı ST-LINK sanal COM portunu otomatik bulur."""
    for port in list_ports.comports():
        if port.vid == ST_VID or "STLink" in (port.description or "") or "STMicro" in (port.manufacturer or ""):
            return port.device
    return None


class STM32Baglanti:
    """Gerçek kart ile haberleşme. Gelen satırlar arka planda bir kuyruğa alınır."""

    def __init__(self, port=None, baud=115200):
        port = port or stm32_portu_bul()
        if port is None:
            raise RuntimeError("STM32 bulunamadı. Kartı USB ile bağlayın ya da --sim ile çalıştırın.")
        self.port = port
        try:
            self.ser = serial.Serial(port, baud, timeout=0.1)
        except serial.SerialException:
            raise SystemExit(f"\n[HATA] {port} portu açılamadı: programın başka bir kopyası açık olabilir.\n"
                             "       Açık olan kamera penceresini q ile kapatıp tekrar deneyin.")
        self.gelen = queue.Queue()
        self._calisiyor = True
        threading.Thread(target=self._oku, daemon=True).start()
        time.sleep(0.3)
        self.gonder("STATUS")

    def _oku(self):
        tampon = b""
        while self._calisiyor:
            try:
                veri = self.ser.read(64)
            except (serial.SerialException, TypeError, AttributeError, OSError):
                break  # port kapatıldı
            if not veri:
                continue
            tampon += veri
            while b"\n" in tampon:
                satir, tampon = tampon.split(b"\n", 1)
                metin = satir.decode(errors="ignore").strip()
                if metin:
                    self.gelen.put(metin)

    def gonder(self, komut):
        self.ser.write((komut + "\n").encode())

    def mesajlar(self):
        """Kuyruktaki tüm yeni mesajları döndürür (bloklamaz)."""
        sonuc = []
        while not self.gelen.empty():
            sonuc.append(self.gelen.get_nowait())
        return sonuc

    def kapat(self):
        self._calisiyor = False
        self.ser.close()


class SimSTM32:
    """Kart takılı değilken firmware'i taklit eder. 'b' tuşu = kart üzerindeki mavi buton."""

    def __init__(self):
        self.port = "SIMULASYON"
        self.kurulu = False
        self.gelen = queue.Queue()
        self.gelen.put("READY")

    def gonder(self, komut):
        if komut == "PING":
            self.gelen.put("PONG")
        elif komut == "ARM":
            self.kurulu = True
            self.gelen.put("STATE:ARMED")
        elif komut == "DISARM":
            self.kurulu = False
            self.gelen.put("STATE:DISARMED")
        elif komut == "ALARM":
            self.gelen.put("ALARM:OK")
        elif komut == "STATUS":
            self.gelen.put("STATE:ARMED" if self.kurulu else "STATE:DISARMED")

    def buton_bas(self):
        self.kurulu = not self.kurulu
        self.gelen.put("BTN")
        self.gelen.put("STATE:ARMED" if self.kurulu else "STATE:DISARMED")

    def mesajlar(self):
        sonuc = []
        while not self.gelen.empty():
            sonuc.append(self.gelen.get_nowait())
        return sonuc

    def kapat(self):
        pass
