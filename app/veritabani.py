"""NoSQL veri tabanı katmanı (MongoDB).

Önce gerçek bir MongoDB sunucusuna bağlanmayı dener (varsayılan: mongodb://localhost:27017).
Sunucu yoksa MontyDB'ye geçer: MontyDB, MongoDB ile aynı API'yi kullanan, sunucu
gerektirmeyen gömülü bir doküman veri tabanıdır. Veriler ./veri/montydb klasöründe saklanır.
Böylece proje hem MongoDB kurulu bilgisayarda hem de lab bilgisayarında çalışır.

Olay türleri (dokümandaki "tur" alanı):
  insan       -> sistem kuruluyken insan algılandı, ALARM verildi
  hareket     -> hareket var ama insan yok (perde, ışık vb.), alarm verilmedi
  kuruldu     -> sistem kuruldu (buton / klavye / web paneli)
  devre_disi  -> sistem kapatıldı
"""
import os
import threading
from collections import Counter
from datetime import datetime

VT_ADI = "guvenlik_kamerasi"
KOLEKSIYON = "olaylar"


def baglan(uri=None):
    uri = uri or os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    try:
        from pymongo import MongoClient

        istemci = MongoClient(uri, serverSelectionTimeoutMS=1500)
        istemci.admin.command("ping")
        print(f"[VT] MongoDB sunucusuna bağlanıldı: {uri}")
        return istemci[VT_ADI][KOLEKSIYON], "MongoDB"
    except Exception:
        from montydb import MontyClient, set_storage

        klasor = os.path.join(os.path.dirname(__file__), "..", "veri", "montydb")
        os.makedirs(klasor, exist_ok=True)
        set_storage(klasor, storage="flatfile")
        istemci = MontyClient(klasor)
        print(f"[VT] MongoDB sunucusu yok -> gömülü MontyDB kullanılıyor ({os.path.abspath(klasor)})")
        return istemci[VT_ADI][KOLEKSIYON], "MontyDB"


class OlayKaydi:
    """Olayları dokümanlar halinde saklar. Kamera döngüsü ve web paneli aynı anda
    kullandığı için tüm işlemler bir kilit (lock) ile sıraya alınır."""

    def __init__(self, uri=None):
        self.kol, self.motor = baglan(uri)
        self.kilit = threading.Lock()

    def ekle(self, tur, **alanlar):
        dokuman = {"zaman": datetime.now().isoformat(timespec="seconds"), "tur": tur, **alanlar}
        with self.kilit:
            self.kol.insert_one(dict(dokuman))
        return dokuman

    def _hepsi(self, sorgu=None):
        with self.kilit:
            return list(self.kol.find(sorgu or {}, {"_id": 0}))

    def son_olaylar(self, adet=10, tur=None):
        belgeler = self._hepsi({"tur": tur} if tur else None)
        belgeler.sort(key=lambda d: d["zaman"], reverse=True)
        return belgeler[:adet]

    def tur_sayilari(self, tarih=None):
        sayac = Counter()
        for d in self._hepsi():
            if tarih is None or d["zaman"].startswith(tarih):
                sayac[d["tur"]] += 1
        return dict(sayac)

    def hareketler(self, tarih=None):
        """İnsan alarmları + insansız hareketler. tarih='2026-12-10' verilirse o güne ait olanlar."""
        belgeler = [d for d in self._hepsi() if d["tur"] in ("insan", "hareket")]
        if tarih:
            belgeler = [b for b in belgeler if b["zaman"].startswith(tarih)]
        return belgeler

    def saatlik(self, tarih):
        """O gün için saat saat {saat: {'insan': n, 'hareket': n}} döndürür (web grafiği için)."""
        sonuc = {f"{s:02d}": {"insan": 0, "hareket": 0} for s in range(24)}
        for d in self.hareketler(tarih):
            sonuc[d["zaman"][11:13]][d["tur"]] += 1
        return sonuc
