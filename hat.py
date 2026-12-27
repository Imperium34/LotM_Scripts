#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hat.py -- bir bölümün model adımları tek komutta: şablon, çeviri, sonra.

    ./calistir.sh hat 181

Biten adımları atlar: kota ya da ağ hatasından sonra aynı komut kaldığı yerden
sürer. İlk hatada durur. Karar uygulamaz: sonunda sıradaki komutu yazar
(genellikle 'incele N --tek'; o da şablon önerilerini ardından açar).

Tarot uyarısı şablon adımının başında sorulur. Baştan geçmek için --tarot-tamam,
başka motor için --sablon-motor claude ya da codex.

Motorlar ön ayardan gelir (./calistir.sh motor). Koşu başladığı ön ayarla biter:
arada değiştirilen ön ayar bir sonraki koşuda geçerli olur.

LOTM_NTFY_TOPIC ayarlıysa adım başına değil, sonda tek bildirim gider.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import bildirim
import durum
import lotm
import motorlar as M
import sonra

BETIKLER = Path(__file__).resolve().parent


def adimlar(b: sonra.Bolum, a: argparse.Namespace) -> list[tuple[str, list[str]]]:
    """Kalan adımlar. Çevrilmiş bölüme şablon üretilmez."""
    no = str(b.no)
    kalan = []
    if not b.dosya.is_file():
        if not b.sablon.is_file():
            ek = (["--tarot-tamam"] if a.tarot_tamam else []) + (
                ["--motor", a.sablon_motor] if a.sablon_motor else [])
            kalan.append(("sablon", [no, *ek]))
        kalan.append(("cevir", [no]))
    if not b.dosya.is_file() or durum.inceleme(b)[1] == f"sonra {no} --otomatik":
        kalan.append(("sonra", [no, "--otomatik"]))
    return kalan


def bildir(no: int, kod: int, ozet: str, saniye: float) -> None:
    if kod == 0 and saniye < 30:
        return
    baslik = f"✓ hat {no}: incelemeye hazır" if kod == 0 else (
        f"■ hat {no} durduruldu" if kod == 130 else f"✗ hat {no} durdu")
    bildirim.gonder(baslik, f"{ozet}\nSüre: {bildirim.sure_yazi(int(saniye))}",
                    3 if kod in (0, 130) else 4)


def kos(b: sonra.Bolum, kalan: list[tuple[str, list[str]]]) -> tuple[int, str]:
    """(çıkış kodu, özet)."""
    devam = f"Sürdürmek için: ./calistir.sh hat {b.no}"
    for i, (ad, arg) in enumerate(kalan, 1):
        print(f"\n=== {i}/{len(kalan)} · ./calistir.sh {ad} {' '.join(arg)}", flush=True)
        t0 = time.monotonic()
        try:
            kod = subprocess.run([sys.executable, str(BETIKLER / f"{ad}.py"), *arg], cwd=BETIKLER).returncode
        except KeyboardInterrupt:
            return 130, f"{ad} adımında durduruldu. {devam}"
        if kod:
            return (kod if kod > 0 else 1), f"{ad} adımı başarısız (çıkış {kod}). {devam}"
        print(f"=== {ad} bitti ({bildirim.sure_yazi(int(time.monotonic() - t0))})", flush=True)

    # sonra, eksik geçişle de 0 dönebilir: inceleme gerçekten kuruldu mu?
    metin, komut = durum.inceleme(b)
    if komut and komut.startswith("sonra ") and "--otomatik" in komut:
        return 1, f"inceleme hazır değil: {metin}. Sıradaki: ./calistir.sh {komut}"
    if komut is None:  # kararlar işlenmiş: şablon önerileri kalmış olabilir
        komut = durum.bolum_adimi(b)[1]
    elif komut == f"incele {b.no}":
        komut += " --tek"
    return 0, metin + (f"\nSıradaki: ./calistir.sh {komut}" if komut else "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="hat", description="Şablon, çeviri ve sonra --otomatik. Biten adımlar atlanır, ilk hatada durur.")
    ap.add_argument("no", type=int, metavar="BOLUM")
    ap.add_argument("--tarot-tamam", action="store_true", help="Tarot uyarısını sormadan geç")
    ap.add_argument("--sablon-motor", choices=M.MOTORLAR,
                    help="şablon adımının motoru (Tarot bölümünde claude düşünülebilir)")
    ap.add_argument("--kuru", action="store_true", help="yalnız kalan adımları yaz")
    a = ap.parse_args(argv)
    if not 1 <= a.no <= lotm.SON_BOLUM:
        ap.error(f"bölüm numarası 1–{lotm.SON_BOLUM} arasında olmalı")

    b = sonra.Bolum(a.no, parti_boyu=6000)
    kalan = adimlar(b, a)
    onayar = M.onayar()
    print(f"hat {a.no}: " + (" → ".join(ad for ad, _ in kalan) or "model adımı kalmadı"), flush=True)
    print(f"motor ön ayarı: {onayar}", flush=True)
    if a.kuru:
        return 0
    os.environ["LOTM_ONAYAR"] = onayar
    t0 = time.monotonic()
    kod, ozet = kos(b, kalan)
    print(f"\n{'HATA: ' if kod not in (0, 130) else ''}{ozet}")
    bildir(a.no, kod, ozet, time.monotonic() - t0)
    return kod


if __name__ == "__main__":
    sys.exit(main())
