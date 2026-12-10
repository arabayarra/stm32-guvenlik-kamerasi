"""Veri tabanındaki olayları okuyup özet rapor yazar.

Kullanım:
  python app/rapor.py                 # genel özet + son 10 olay
  python app/rapor.py --tarih 2026-12-10
"""
import argparse
from collections import Counter

from veritabani import OlayKaydi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tarih", help="YYYY-AA-GG biçiminde gün filtresi")
    ap.add_argument("--adet", type=int, default=10)
    args = ap.parse_args()

    kayit = OlayKaydi()
    print("\n=== Olay türü sayıları ===")
    for tur, sayi in sorted(kayit.tur_sayilari().items()):
        print(f"  {tur:<12} {sayi}")

    hareketler = kayit.hareketler(args.tarih)
    print(f"\n=== Hareketler{' (' + args.tarih + ')' if args.tarih else ''}: {len(hareketler)} adet ===")
    saatler = Counter(h["zaman"][11:13] for h in hareketler)
    for saat, sayi in sorted(saatler.items()):
        print(f"  {saat}:00  {'#' * sayi} {sayi}")

    print(f"\n=== Son {args.adet} olay ===")
    for d in kayit.son_olaylar(args.adet):
        ek = f" oran={d.get('alan_orani')} kare={d.get('kare')}" if d["tur"] == "hareket" else ""
        print(f"  {d['zaman']}  {d['tur']}{ek}")


if __name__ == "__main__":
    main()
