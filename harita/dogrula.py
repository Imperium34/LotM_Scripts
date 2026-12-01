#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
harita/dogrula.py -- haritadaki alintilarin ¶ numaralarini dogrular.

Girdi dosyasinda her satir:  bolum|¶|ZH alt dizgisi   (# ile baslayan satir
yorumdur). Alt dizgi o grubun ZH metninde geciyorsa OK; gecmiyorsa dogru
(bolum, ¶) aranir: once ±2 bolum, bulunamazsa --genis ile butun kitap.

Toplu cikarmalarda alinti cogu zaman bir bolum kayar (bir oturumda bir
sahnenin tamami 541 yerine 510'da cikti), o yuzden her ¶ yazildiktan sonra
bu dosyadan gecirilir.

Kullanim:
    harita/dogrula.py alintilar.txt [--tr] [--genis]

--tr: yayimlanmis bolumler icin ZH/TR duzeni (varsayilan ZH/EN).
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gruplar import gruplar  # noqa: E402
from bolum import kaynagi_getir  # noqa: E402


def bul(alt: str, adaylar, ikinci: str):
    for no in adaylar:
        for p, v in gruplar(no, ikinci).items():
            if alt in v["ZH"]:
                return no, p
    return None


def genis_bul(alt: str, ikinci: str):
    adaylar = (no for no, b in kaynagi_getir("zh").items() if alt in b.metin)
    return bul(alt, adaylar, ikinci)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bölüm|¶|ZH alıntılarını doğrula.",
                                 allow_abbrev=False)
    ap.add_argument("dosya", type=Path)
    ap.add_argument("--tr", action="store_true", help="ZH/TR hizalaması")
    ap.add_argument("--genis", action="store_true", help="gerekirse bütün kitapta ara")
    a = ap.parse_args(argv)
    ikinci = "tr" if a.tr else "en"
    hata = False
    try:
        satirlar = a.dosya.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError) as e:
        ap.error(str(e))
    for satir_no, satir in enumerate(satirlar, 1):
        satir = satir.strip()
        if not satir or satir.startswith("#"):
            continue
        try:
            no, p, alt = satir.split("|", 2)
            no, p, alt = int(no), int(p), alt.strip()
            if no < 1 or p < 1 or not alt:
                raise ValueError
        except ValueError:
            print(f"HATA {a.dosya}:{satir_no}: pozitif bölüm|¶|alıntı bekleniyor", file=sys.stderr)
            hata = True
            continue
        g = gruplar(no, ikinci)
        if p in g and alt in g[p]["ZH"]:
            print(f"OK  {no} ¶{p} {alt[:30]}")
            continue
        hata = True
        r = bul(alt, [no] + [no + d for d in (-2, -1, 1, 2)], ikinci)
        if r is None and a.genis:
            r = genis_bul(alt, ikinci)
        bulunamadi = "bulunamadı" if a.genis else "bulunamadı (--genis dene)"
        yer = f"{r[0]} ¶{r[1]}" if r else bulunamadi
        print(f"FIX {no} ¶{p} -> {yer}  {alt[:30]}")
    return int(hata)


if __name__ == "__main__":
    sys.exit(main())
