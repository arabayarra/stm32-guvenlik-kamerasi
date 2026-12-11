"""Web paneli (Flask): tarayıcıdan canlı görüntü, istatistik, alarm fotoğrafları ve uzaktan kontrol.

Kamera döngüsü (main.py) ile web sunucusu aynı programda, iki ayrı iş parçacığında (thread)
çalışır. Aralarındaki veri alışverişi Paylasim nesnesi üzerinden yapılır:
  kamera döngüsü -> son görüntü (JPEG) + durum bilgisi -> web
  web (Kur/Kapat butonu) -> komut kuyruğu -> kamera döngüsü -> STM32
"""
import logging
import os
import queue
import threading
import time
from datetime import datetime

from flask import Flask, Response, jsonify, render_template, request, send_from_directory


class Paylasim:
    def __init__(self):
        self.kilit = threading.Lock()
        self.jpeg = None
        self.durum = {}
        self.komutlar = queue.Queue()

    def guncelle(self, jpeg, durum):
        with self.kilit:
            self.jpeg = jpeg
            self.durum = durum

    def oku(self):
        with self.kilit:
            return self.jpeg, dict(self.durum)


def uygulama_olustur(paylasim, kayit, kare_klasoru):
    app = Flask(__name__, template_folder=os.path.join(os.path.dirname(__file__), "templates"))
    logging.getLogger("werkzeug").setLevel(logging.ERROR)  # konsolu istek loglarıyla doldurmasın

    @app.route("/")
    def panel():
        return render_template("panel.html")

    @app.route("/video")
    def video():
        """MJPEG akışı: tarayıcı bunu canlı video gibi gösterir."""
        def akis():
            while True:
                jpeg, _ = paylasim.oku()
                if jpeg is not None:
                    yield b"--kare\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                time.sleep(0.07)
        return Response(akis(), mimetype="multipart/x-mixed-replace; boundary=kare")

    @app.route("/api/durum")
    def durum():
        _, d = paylasim.oku()
        return jsonify({k: d.get(k) for k in ("kurulu", "port", "kart_bagli", "vt", "bugun_alarm",
                                              "bugun_hareket", "son_alarm", "oran", "alarm_aktif",
                                              "insan_var", "fps")})

    @app.route("/api/olaylar")
    def olaylar():
        return jsonify(kayit.son_olaylar(int(request.args.get("adet", 15))))

    @app.route("/api/fotograflar")
    def fotograflar():
        olaylar_ = [o for o in kayit.son_olaylar(40) if o.get("kare")]
        return jsonify([o for o in olaylar_ if os.path.exists(os.path.join(kare_klasoru, o["kare"]))][:12])

    @app.route("/api/saatlik")
    def saatlik():
        tarih = request.args.get("tarih", datetime.now().strftime("%Y-%m-%d"))
        return jsonify({"tarih": tarih, "saatler": kayit.saatlik(tarih), "turler": kayit.tur_sayilari()})

    @app.route("/api/komut", methods=["POST"])
    def komut():
        k = (request.get_json(silent=True) or {}).get("komut", "")
        if k not in ("ARM", "DISARM"):
            return jsonify({"hata": "gecersiz komut"}), 400
        paylasim.komutlar.put(k)
        return jsonify({"tamam": True, "komut": k})

    @app.route("/kareler/<path:dosya>")
    def kare(dosya):
        return send_from_directory(os.path.abspath(kare_klasoru), dosya)

    return app


def baslat(paylasim, kayit, kare_klasoru, port=5000, herkese_acik=False):
    app = uygulama_olustur(paylasim, kayit, kare_klasoru)
    host = "0.0.0.0" if herkese_acik else "127.0.0.1"
    t = threading.Thread(target=lambda: app.run(host=host, port=port, threaded=True, use_reloader=False),
                         daemon=True)
    t.start()
    return f"http://localhost:{port}"
