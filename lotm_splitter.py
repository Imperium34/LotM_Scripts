#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lotm_splitter.py -- EPUB'i cilt .txt dosyalarina boler.

Cilt tablosu artik lotm.CILTLER'den geliyor. Eskiden burada ayri bir
VOLUME_RANGES vardi ve ikisi kaymisti:

    cilt 6:  Light_Seeker              vs  Lightseeker
    cilt 7:  The_Hanged_Man            vs  Hanged_Man
    cilt 8:  Ordinary_Persons_Daily_Life (1354-9999) vs Fool (1354-1394)

lotm.py "bu tablo lotm_splitter.py ile ayni olmali" diyordu; degildi.
Artik tek tablo var.

Ana hikaye 1394'te biter. 1395+ bolumler (yan hikayeler) CILTLER'de
karsiliksizdir; bir cilde atanmadiklari icin acik olan son cilde
eklenirler -- eski 9999 ust siniriyla ayni sonuc, ama sinir uydurmadan.

Kullanim:
    python3 lotm_splitter.py                          varsayilan yollar
    python3 lotm_splitter.py --epub X.epub --cikti Out/
"""

import argparse
import html
import os
import posixpath
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

import lotm

# Ciltlerin yanindaki EPUB. Eskiden cwd'ye gore goreli bir addi; Scripts/
# icinden calistirinca "bulunamadi" diyordu.
VARSAYILAN_EPUB = str(lotm.KOK / "Source" / "Lord_of_the_Mysteries.epub")


def clean_html(html_content):
    """HTML etiketlerini atar, duz metin dondurur."""
    html_content = re.sub(r"<script.*?>.*?</script>", "", html_content, flags=re.DOTALL)
    html_content = re.sub(r"<style.*?>.*?</style>", "", html_content, flags=re.DOTALL)
    html_content = re.sub(r"</(?:p|div|h[1-6])>|<br\s*/?>|<h[1-6]\b[^>]*>", "\n",
                          html_content, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", html_content)
    # html.unescape hem adli hem sayisal varliklari cozer. Elle yazilmis
    # alti varlik listesi &#8220; gibi sayisal olanlari kaciriyordu ve
    # EPUB'larda tirnak isaretleri cogunlukla sayisal gelir.
    return html.unescape(text)


def _bolum_satirlari(ham):
    # EPUB'daki <title> ve gövde başlığı aynı bölümü iki kez saydırabilir.
    # Gövde başlığı yoksa eski biçimlerde paket başlığı kullanılabilir.
    baslik = None
    head = re.search(r"<head\b[^>]*>(.*?)</head\s*>", ham, re.IGNORECASE | re.DOTALL)
    if head:
        baslik = re.search(r"<title\b[^>]*>(.*?)</title\s*>", head.group(1),
                           re.IGNORECASE | re.DOTALL)
        ham = ham[:head.start()] + ham[head.end():]
    satirlar = clean_html(ham).strip().splitlines()
    if baslik and not any(lotm.EN_BASLIK.match(s.lstrip()) for s in satirlar):
        aday = clean_html(baslik.group(1)).strip()
        if lotm.EN_BASLIK.match(aday):
            return [aday, "", *satirlar]
    return satirlar


def _dogal_anahtar(ad):
    """
    Dosya adlarini SAYISAL siraya koyar.

    Duz siralama sozluk sirasidir: chapter_10 < chapter_2. EPUB'da bolum
    dosyalari cogunlukla sifirsiz numaralidir, yani duz siralama okuma
    sirasini bozar. OPF dizini bulunmadığında bu sıra kullanılır.
    """
    return [int(p) if p.isdigit() else p.lower()
            for p in re.split(r"(\d+)", ad)]


def cilt_bul(bolum_no):
    return lotm.cilt_bul(bolum_no)


def _okuma_sirasi(arsiv):
    try:
        container = arsiv.read("META-INF/container.xml")
    except KeyError:
        return sorted(arsiv.namelist(), key=_dogal_anahtar)
    kok = ElementTree.fromstring(container).find("./{*}rootfiles/{*}rootfile")
    if kok is None:
        raise ValueError("EPUB paket dosyası belirtilmemiş.")
    opf = kok.attrib["full-path"]
    paket = ElementTree.fromstring(arsiv.read(opf))
    manifest = {oge.attrib["id"]: oge for oge in paket.findall("./{*}manifest/{*}item")}
    yollar = []
    for ref in paket.findall("./{*}spine/{*}itemref"):
        oge = manifest[ref.attrib["idref"]]
        if "nav" not in oge.get("properties", "").split():
            yol = unquote(oge.attrib["href"])
            yollar.append(posixpath.normpath(posixpath.join(posixpath.dirname(opf), yol)))
    return yollar


def _cilt_dosyalari(klasor):
    hedefler = {}
    for no, ad, _bas, _son in lotm.CILTLER:
        mevcut = sorted(klasor.glob(f"Volume_{no}_*.txt"))
        if len(mevcut) > 1:
            adlar = ", ".join(p.name for p in mevcut)
            raise ValueError(f"Ciltler yazılmadı. Cilt {no} için birden fazla dosya var ({adlar}).")
        # Eski İngilizce adla bir dosya varsa ikinci kopyayı oluşturmadan onu güncelle.
        hedefler[no] = mevcut[0] if mevcut else klasor / f"Volume_{no}_{ad}.txt"
    return hedefler


def split_epub_by_chapters(epub_path, output_folder):
    if not os.path.exists(epub_path):
        sys.exit(f"HATA: '{epub_path}' bulunamadi.")

    print(f"Okunuyor: {epub_path}")

    cilt_metinleri = {c[0]: [] for c in lotm.CILTLER}
    aktif_cilt = lotm.CILTLER[0][0]
    nolar = []

    with zipfile.ZipFile(epub_path, "r") as arsiv:
        for dosya in _okuma_sirasi(arsiv):
            if not dosya.lower().endswith((".html", ".xhtml")):
                continue
            bayt = arsiv.read(dosya)
            try:
                ham = bayt.decode("utf-8")
            except UnicodeDecodeError:
                # Eskiden errors="ignore" ile cozuluyordu: bozuk baytlar
                # SESSIZCE dusuyor, terim metinde "yok" gorunebiliyordu.
                ham = bayt.decode("utf-8", errors="replace")
                print(f"UYARI: {dosya} UTF-8 degil; bozuk baytlar "
                      f"U+FFFD ile degistirildi", file=sys.stderr)
            satirlar = []
            for satir in _bolum_satirlari(ham):
                baslik = satir.lstrip()
                eslesen = lotm.EN_BASLIK.match(baslik)
                if eslesen:
                    if satirlar:
                        cilt_metinleri[aktif_cilt].append("\n".join(satirlar))
                    no = int(eslesen.group(1))
                    nolar.append(no)
                    cilt = cilt_bul(no)
                    aktif_cilt = cilt[0] if cilt else lotm.CILTLER[-1][0]
                    satirlar = [baslik]
                else:
                    satirlar.append(satir)
            if satirlar:
                cilt_metinleri[aktif_cilt].append("\n".join(satirlar))

    beklenen = set(range(1, lotm.SON_BOLUM + 1))
    bulunan = set(nolar)
    eksik = sorted(beklenen - bulunan - lotm.BILINEN_EKSIK.get("EN", {}).keys())
    fazladan = sorted(bulunan - beklenen)
    sorunlar = []
    if eksik:
        sorunlar.append(f"{len(eksik)} eksik bölüm ({', '.join(map(str, eksik[:12]))})")
    if fazladan:
        sorunlar.append(f"beklenmeyen bölümler ({', '.join(map(str, fazladan[:12]))})")
    if nolar != sorted(bulunan):
        sorunlar.append("tekrarlanan veya sıra dışı bölüm numarası")
    if sorunlar:
        raise ValueError("Ciltler yazılmadı. " + ", ".join(sorunlar))

    klasor = Path(output_folder)
    hedefler = _cilt_dosyalari(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    print("\nCilt dosyalari yaziliyor...")
    for no, dosya in hedefler.items():
        icerik = "\n\n".join(cilt_metinleri[no]).strip()
        if not icerik:
            print(f"UYARI: cilt {no} icin icerik yok")
            continue
        lotm.atomik_yaz(dosya, icerik)
        print(f"Yazildi: {dosya.name}")

    print(f"\nBitti. '{output_folder}' klasorune bakin.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epub", default=VARSAYILAN_EPUB)
    ap.add_argument("--cikti", default=str(lotm.KAYNAK_EN))
    a = ap.parse_args()
    try:
        split_epub_by_chapters(a.epub, a.cikti)
    except (OSError, ValueError, KeyError, ElementTree.ParseError, zipfile.BadZipFile) as e:
        ap.exit(1, f"HATA: {e}\n")


if __name__ == "__main__":
    main()
