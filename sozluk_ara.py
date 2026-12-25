#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sozluk_ara.py -- sozlukte terim arar (Turkce / Ingilizce / Cince).

UST DUZEY SORU: "Bu terim icin NE KARAR VERDIM?"

Dort "denetim/arama" betigi var ve dorderi de farkli seye bakiyor --
karistirilmasinlar:
    sozluk_ara.py       sozluk.yml'e bakar               -- ne karar verdim?
    kapi_denetle.py      KAYNAK (EN) metne bakar          -- nerede ilk geciyor?
    ceviri_denetle.py    YAYIMLANMIS metne bakar (hizali) -- ne yayimladim, tutarli mi?
    yayim_denetle.py     YAYIMLANMIS (TR) metne bakar     -- yayimlanan GUVENLI mi?

Artik YAML'i kendisi ayristirmiyor; lotm.sozluk_yukle() kullaniyor. Bu
sayede 'mertebeler' icindeki "Turkce (English)" gomulu ciftler, arama_adi,
cevirmen_notu ve yeni 'cince' alani otomatik olarak gelir.

words.md artik lotm.kelimeler_yukle ile okunur; ayni maddeler
ceviri_denetle ve toplu_denetle'ye de girer.

Kullanim:
    sozluk_ara.py <sorgu>
    sozluk_ara.py --notes <sorgu>    # cevirmen notlarini da yaz
    sozluk_ara.py --eksik <sorgu>    # yalnizca Cincesi girilmemisler
"""

import argparse
import sys
from pathlib import Path

import lotm
from turkce import tr_kucult


def kelimeler_yukle(yol=None):
    """words.md maddeleri -- artik lotm.kelimeler_yukle (tek ayristirici;
    Cince ve Ingilizce alanlari da cikarir, butun denetleyiciler ayni
    okumayi kullanir)."""
    yol = yol or lotm.KELIMELER
    if not Path(yol).exists():
        print(f"uyari: madde listesi yok: {yol}", file=sys.stderr)
        return []
    return lotm.kelimeler_yukle(yol)


def yaz(t, notlar=False):
    satir = f"  {t.tr}  →  {t.en or '-'}"
    if t.zh:
        satir += f"  ({t.zh})"
    satir += f"   [{t.yer}]"
    print(satir)
    if t.eski_karsiliklar:
        print(f"    eski karsiliklar: {', '.join(t.eski_karsiliklar)}")
    if t.bolum_siniri is not None:
        print(f"    bolum siniri: {t.bolum_siniri}")
    if notlar and t.cevirmen_notu:
        print(f"    not: {t.cevirmen_notu}")


def kabiliyet_ara(sorgu):
    """kabiliyetler.yml'in adli kabiliyetleri: Turkce, Ingilizce ya da Cince adda gecenler."""
    s = tr_kucult(sorgu)
    return [k for k in lotm.kabiliyetler_yukle()
            if s in tr_kucult(k["turkce"]) or sorgu in k["cince"]
            or sorgu.lower() in str(k["ingilizce"] or "").lower()]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sözlükte Türkçe, İngilizce veya Çince terim ara.",
                                 allow_abbrev=False)
    ap.add_argument("--notes", action="store_true", help="çevirmen notlarını da göster")
    ap.add_argument("--eksik", action="store_true", help="Çincesi eksik maddeleri göster")
    ap.add_argument("sorgu", nargs="+")
    a = ap.parse_intermixed_args(argv)
    sorgu = " ".join(a.sorgu).strip()
    if not sorgu:
        ap.error("sorgu boş olamaz")

    sozluk = lotm.sozluk_yukle()
    sozluk.terimler.extend(kelimeler_yukle())

    sonuc = sozluk.ara(sorgu)
    if a.eksik:
        sonuc = [t for t in sonuc if not t.zh]

    kabiliyetler = [] if a.eksik else kabiliyet_ara(sorgu)

    if not sonuc and not kabiliyetler:
        print(f"'{sorgu}' icin eslesme yok.")
        return

    print(f"'{sorgu}' icin {len(sonuc)} eslesme:\n")
    for t in sonuc:
        yaz(t, a.notes)
        print()
    if kabiliyetler:
        print(f"Kabiliyet Fihristi (kabiliyetler.yml), {len(kabiliyetler)} eslesme:\n")
        for k in kabiliyetler:
            en = f" — {k['ingilizce']}" if k["ingilizce"] else ""
            print(f"  {k['turkce']}{en}  ({k['cince']})   [{k['yol']} {k['mertebe']}]")


if __name__ == "__main__":
    main()
