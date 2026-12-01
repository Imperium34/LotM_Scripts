#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
harita/replik.py -- bir karakterin repliklerini ¶ numarasiyla toplar.

Adi (regex) ve bir tirnak (“) iceren gruplari basar. Adin gectigi grubun
ardindaki k grupta bulunan replikleri de alir.
Desen konusmaciyi degil adi yakalar; atfi elle dogrula (yanlis konusmaciyi
da toplar).

Kullanim:
    harita/replik.py "阿里安娜" 992,1024,1029 [k=1] [tr|en]
    harita/replik.py "尼姆|大祭司" 1210-1215

Bolumler virgulle ya da araligla (1210-1215) verilir. Her bolumun basinda
"=== N" yazilir; alintiyi deftere gecirirken bolum numarasini buradan al
(toplu ciktida en sik hata alintinin yanlis bolume yazilmasidir).
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import lotm  # noqa: E402
from gruplar import gruplar  # noqa: E402


bolum_listesi = lotm.bolum_listesi


def replikler(ad: str, bolumler, k: int = 1, ikinci: str = "en") -> dict:
    """{bolum: [(¶, ZH)]}"""
    if k < 0:
        raise ValueError("k negatif olamaz")
    desen = re.compile(ad)
    out = {}
    for no in bolumler:
        g = gruplar(no, ikinci)
        sira = sorted(g)
        secili = set()
        for i, p in enumerate(sira):
            if desen.search(g[p]["ZH"]):
                for q in sira[i : i + 1 + k]:
                    if "“" in g[q]["ZH"]:
                        secili.add(q)
        out[no] = [(p, g[p]["ZH"]) for p in sorted(secili)]
    return out


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    ad, bolumler = sys.argv[1], bolum_listesi(sys.argv[2])
    k = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    if k < 0:
        sys.exit("HATA: k negatif olamaz")
    ikinci = sys.argv[4] if len(sys.argv) > 4 else "en"
    for no, satirlar in replikler(ad, bolumler, k, ikinci).items():
        print(f"=== {no}")
        for p, zh in satirlar:
            print(f"¶{p} {zh}")


if __name__ == "__main__":
    main()
