"""NoSQL veri tabanı katmanı (MongoDB).

Önce gerçek bir MongoDB sunucusuna bağlanmayı dener (varsayılan: mongodb://localhost:27017).
Sunucu yoksa MontyDB'ye geçer: MontyDB, MongoDB ile aynı API'yi kullanan, sunucu
gerektirmeyen gömülü bir doküman veri tabanıdır. Veriler ./veri/montydb klasöründe saklanır.
Böylece proje hem MongoDB kurulu bilgisayarda hem de lab bilgisayarında çalışır.
"""
import os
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
    """Olayları (hareket, kurma, devre dışı bırakma) dokümanlar halinde saklar."""

    def __init__(self, uri=None):
        self.kol, self.motor = baglan(uri)

    def ekle(self, tur, **alanlar):
        dokuman = {"zaman": datetime.now().isoformat(timespec="seconds"), "tur": tur, **alanlar}
        self.kol.insert_one(dokuman)
        return dokuman

    def son_olaylar(self, adet=10):
        belgeler = list(self.kol.find({}, {"_id": 0}))
        belgeler.sort(key=lambda d: d["zaman"], reverse=True)
        return belgeler[:adet]

    def tur_sayilari(self):
        sayac = {}
        for d in self.kol.find({}, {"tur": 1}):
            sayac[d["tur"]] = sayac.get(d["tur"], 0) + 1
        return sayac

    def hareketler(self, tarih=None):
        """tarih='2026-12-10' verilirse sadece o güne ait hareket olaylarını getirir."""
        sorgu = {"tur": "hareket"}
        belgeler = list(self.kol.find(sorgu, {"_id": 0}))
        if tarih:
            belgeler = [b for b in belgeler if b["zaman"].startswith(tarih)]
        return belgeler
