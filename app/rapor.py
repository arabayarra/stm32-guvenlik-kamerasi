"""Veri tabanındaki olayları okuyup özet rapor yazar.

Kullanım:
  python app/rapor.py                 # genel özet + son 10 olay
  python app/rapor.py --tarih 2026-12-10
"""
import argparse

from veritabani import OlayKaydi

ADLAR = {"insan": "İnsan alarmı", "hareket": "Hareket (insan yok)", "kuruldu": "Kuruldu", "devre_disi": "Kapatıldı"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tarih", help="YYYY-AA-GG biçiminde gün filtresi")
    ap.add_argument("--adet", type=int, default=10)
    args = ap.parse_args()

    kayit = OlayKaydi()
    print("\n=== Olay türü sayıları ===")
    for tur, sayi in sorted(kayit.tur_sayilari(args.tarih).items(), key=lambda x: -x[1]):
        print(f"  {ADLAR.get(tur, tur):<22} {sayi}")

    hareketler = kayit.hareketler(args.tarih)
    print(f"\n=== Saat saat hareketler{' (' + args.tarih + ')' if args.tarih else ''}: {len(hareketler)} adet ===")
    print("  (# = insan alarmı, . = insansız hareket)")
    saatler = {}
    for h in hareketler:
        saatler.setdefault(h["zaman"][11:13], []).append(h["tur"])
    for saat in sorted(saatler):
        turler = saatler[saat]
        print(f"  {saat}:00  {'#' * turler.count('insan')}{'.' * turler.count('hareket')}  {len(turler)}")

    print(f"\n=== Son {args.adet} olay ===")
    for d in kayit.son_olaylar(args.adet):
        if d["tur"] == "insan":
            ek = f"  {d.get('insan_sayisi', 1)} kişi, güven %{int(d.get('guven', 0) * 100)}, foto={d.get('kare')}"
        elif d["tur"] == "hareket":
            ek = f"  oran={d.get('alan_orani')}, foto={d.get('kare')}"
        else:
            ek = f"  ({d.get('kaynak', '')})"
        print(f"  {d['zaman'].replace('T', ' ')}  {ADLAR.get(d['tur'], d['tur'])}{ek}")


if __name__ == "__main__":
    main()
