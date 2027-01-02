#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sonra.py -- ceviri bittikten SONRA, yayindan once: bir bolumun butun
denetimlerini tek komutla yurutur.

UST DUZEY SORU: "Bu bolum icin hangi denetim yapildi, hangisi bekliyor?"

Betik denetimleri zaten 'calistir.sh bolum N' zincirindeydi. Elle kalan,
model gecislerinin girdisini toplamakti: okuma gecisi icin bolum + sablon,
sadakat icin hizali ZH/TR partileri + sablon + okumanin SADAKAT? satirlari,
duzeltme icin bolum, triyaj icin zincir ciktisi. Bu betik hepsini
Reports/sonra/Ch_N/ altinda hazir dosya olarak uretir ve her calistirmada
nerede kalindigini gosterir.

ADIMLAR (sira bagimliliktan gelir)
    zincir     calistir.sh bolum N  ->  zincir.txt (renksiz) + ozet
    okuma      1_okuma_girdi.md     ->  1_okuma_cikti.md
    sadakat    2_sadakat_girdi_KK.md -> 2_sadakat_cikti_KK.md
               okuma ciktisi varsa SADAKAT? satirlari ilgili partiye girer;
               okuma sonradan biterse girdiler yeniden yazilir ve eski
               sadakat ciktilari ESKIMIS gorunur.
               Yanki Defteri'nden (Tools/Voice_Maps/Echo_Notes.md) bu bolumu
               ilgilendiren girisler <yanki_defteri> olarak girer (secim
               yanki.bolum_secimi: sablon ve okuma ile ayni); baska girisler
               --yanki N,N ile eklenir.
    duzeltme   3_duzeltme_girdi.md  ->  3_duzeltme_cikti.md
               ciktidaki tam metin bolumle karsilastirilir: 3_duzeltme_fark.diff
               (gecis bolum dosyasina yazmaz; degisiklikler birlestirmeye gider)
    triyaj     4_triyaj_girdi.md    ->  4_triyaj_cikti.md
               (otomatik kipte yalniz okuyan denetci komutlarini calistirabilir)
    birlestir  5_birlestir_girdi.md ->  5_birlestir_cikti.md (JSON)
               dort gecisin bulgulari tek listede: KESIN / KARAR / SABLON.
    son adim   KESIN duzeltmeler bolume birebir eslesmeyle uygulanir (once
               yedek: LotM/yedek/<tarih>/sonra-Ch_N-<saat>/, fark: 5_uygulanan.diff); geri
               kalanlar 5_inceleme.md'de kutucuklu liste olur. Isaretleyip
               '--kararlar' ile calistirinca kabul edilenler uygulanir, 'hep'
               denenler karar defterine (Tools/kararlar.md) yazilir. Defter her
               gecise verilir: verilmis bir karar bir daha sorulmaz.
               Sablonun A.2'de verdigi, bolumde kullanilan ama veride olmayan
               terimler de listelenir; isaretlenenler words.md'ye eklenir.

Iki kip:
    elle (varsayilan)  girdileri hazirlar; ciktiyi siz taze bir oturumda
                       uretip *_cikti*.md olarak kaydedersiniz.
    --otomatik         eksik ya da eskimis her ciktiyi 'claude -p' ile
                       uretir; her gecis ayri, taze bir oturumdur.
                       Komut LOTM_CLAUDE ile degistirilebilir.

DURUM: bir cikti, girdisinden yeniyse TAMAM, eskiyse ESKIMIS, yoksa
BEKLIYOR. Girdi dosyasi yalnizca icerigi degistiginde yeniden yazilir;
yani ayni komutu tekrar calistirmak tamamlanmis isi bozmaz.

Kullanim:
    sonra.py 61                        hazirla + durum
    sonra.py 61 --otomatik             eksik gecisleri claude -p ile yurut
    sonra.py 61 --otomatik okuma       yalniz okuma gecisini yurut
    sonra.py 61 --kararlar             5_inceleme.md'deki isaretli kararlari uygula
    sonra.py 61 --kuru                 bolume ve deftere yazmadan dene
    sonra.py 61 --istatistik           61'in kararlarini istatistige kat, aile ozetini bas
    sonra.py 61 --bastan               uygulamadan sonra hatti bastan kur
    sonra.py 61 --zincir-yeniden       betik zincirini zorla yeniden calistir
    sonra.py 61 --parti-boyu 9000      sadakat partisi (ZH+TR karakter, varsayilan 6000)
    sonra.py 61 --yanki 14,22          sadakat'e bolum eslesmesinin disinda Yanki girisleri ekle
    sonra.py 62-65 --otomatik          coklu kip (61,63,70-72 de olur); birden cok bolumde
                                       ayni anda kac bolum kosacagi kendiliginden secilir
                                       (--paralel oto, en cok LOTM_PARALEL_UST=3; hiz sinirina
                                       takilinca duser). --paralel 1: sirayla. Biri duserse
                                       digerleri yurur, ozet Reports/sonra/COKLU.md
    sonra.py 61 --otomatik --donem-yok donem uyumu gecisini atla (7 Kas'tan beri varsayilan
                                       acik; LOTM_DONEM=0 ayni): 1b_donem_girdi.md ->
                                       1b_donem_cikti.md, aday listesi donem_denetle.py'den;
    sonra.py 61 --otomatik --koku-yok  ceviri kokusu okumasini atla (varsayilan acik;
                                       LOTM_KOKU=0 ayni; koku.py): 1d_koku_*.md
                                       bulgular birlestirmede KARAR
"""

from __future__ import annotations

import argparse
import copy
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BETIKLER = Path(__file__).resolve().parent
sys.path.insert(0, str(BETIKLER))
KOK = Path(os.environ.get("LOTM_KOK") or BETIKLER.parent)
import lotm  # noqa: E402  (ortak: yedek_klasoru, bolum_listesi, cekirdek_istem)
from karar_yazimi import karar_yazimi, madde_anahtari, degistir, otomatik_yaz  # noqa: E402
import koku  # noqa: E402  (ceviri kokusu gecisi)
import motorlar  # noqa: E402
import okuma_onerisi  # noqa: E402  (sadakat okuma onerilerini tartar)
import yanki  # noqa: E402  (Yanki Defteri: ayristirma + secim tek yerde)
from motorlar import (VARSAYILAN_MODEL, VARSAYILAN_EFOR, claude_komutu, claude_calistir,  # noqa: E402,F401
                      MOTORLAR, MOTOR_KOMUTU, AGY_EFOR, AGY_MODEL, CODEX_EFOR, CODEX_MODEL,
                      VARSAYILAN_MOTOR, ikinci_motor, cikti_motoru, motor_sec, codex_komutu,
                      agy_komutu, DOSYA_ARAMA_NOTU, KOTA, HIZ_SINIRI, KOTA_DOLU)

SITE = KOK / "Imperium34.github.io"
BOLUMLER = SITE / "_chapters"
ISTEMLER = lotm.ISTEMLER
SABLONLAR = Path(os.environ.get("LOTM_SABLONLAR") or KOK / "Tools" / "Schemas")
RAPOR = Path(os.environ.get("LOTM_SONRA_RAPOR") or BETIKLER / "Reports" / "sonra")
# cevir.py'nin ciktilari (DURUM NOTU); yoksa okuma onsuz calisir.
CEVIRI = Path(os.environ.get("LOTM_CEVIRI_RAPOR") or BETIKLER / "Reports" / "ceviri")
# Karar defteri: kullanicinin "hep boyle" dedigi kabul/ret kararlari. Bir
# rapor degil bir karar, o yuzden Reports/'ta degil Tools/'da ve surum
# denetiminde. Her gecise ve birlestirmeye verilir; ayni soru tekrar sorulmaz.
KARARLAR = Path(os.environ.get("LOTM_KARARLAR") or KOK / "Tools" / "kararlar.md")
# Yanki Defteri: bolumler arasi geriye isleyen kurulum/odeme bagimliliklari.
# Sadakat gecisine yalniz o bolumu ilgilendiren girisler verilir.
YANKI = Path(os.environ.get("LOTM_YANKI") or KOK / "Tools" / "Voice_Maps" / "Echo_Notes.md")

ISTEM = {
    "okuma": "lotm_chapter_read_pass.md",
    "sadakat": "LotM_QA_Sadakat.md",
    "duzeltme": "lotm_fixing_prompt.md",
    "triyaj": "zincir-okuma-istemi.md",
    "birlestir": "lotm_birlestirme.md",
    "donem": "lotm_donem_denetimi.md",
    "koku": koku.ISTEM,
}
MODEL_ADIMLARI = ("okuma", "sadakat", "duzeltme", "triyaj", "birlestir")
# Donem uyumu (4 Kas; 7 Kas'tan beri varsayilan acik): cagdas sozcukler
# Viktorya/gotik dokuda. Okumadan sonra ayri bir gecis olarak girer;
# --donem-yok ya da LOTM_DONEM=0 modeli ve birleştirmedeki dönem bloğunu kapatır.
DONEM = os.environ.get("LOTM_DONEM", "1") not in ("", "0")
# Ceviri kokusu (28 Ara, koku.py): Turkceyi kaynaksiz okuyan kucuk gecis. Onerilerini
# sadakat Cinceye gore tartar. --koku-yok ya da LOTM_KOKU=0 kapatir.
KOKU = os.environ.get("LOTM_KOKU", "1") not in ("", "0")
KOKU_CILA = os.environ.get("LOTM_KOKU_CILA", "1") not in ("", "0")  # onerilerin son okumasi (koku_cila.py)
# Son bakis (son_bakis.py): yazilan degisiklikleri isaretten once bir kez daha okur. 201-203
# denemesinde elle geri alinanlarin ~%60'ini buldu, iyi degisiklikleri de geri aldi: KAPALI.
SON_BAKIS = os.environ.get("LOTM_SON_BAKIS", "0") not in ("", "0")
# Incelemeyi modele isaretletir (isaretle.py); varsayilan acik, kapatmak: LOTM_ISARETLE=0.
ISARETLE = os.environ.get("LOTM_ISARETLE", "1") not in ("", "0")
# Sicil ayari (ses_ayari.py: donem tabani + gotik doruklar). Kendi kendini
# kapilar: donem hedefin ustundeyse ve doruk butcesi harcanmissa sifir cagri,
# 5_birlestir'e hicbir sey girmez. --ses-ayari-yok ya da LOTM_SES_AYARI=0 kapatir.
SES_AYARI = os.environ.get("LOTM_SES_AYARI", "1") not in ("", "0")
# Triyaj ayrinti komutlarini kendisi calistirabilsin: yalniz okuyan denetciler.
TRIYAJ_ARACLARI = ["Read", "Bash(python3 toplu_denetle.py:*)", "Bash(python3 bicim_denetle.py:*)",
                   "Bash(python3 ceviri_denetle.py:*)", "Bash(python3 bolum.py:*)",
                   "Bash(python3 sozluk_ara.py:*)"]
UYGULANDI = "5_uygulandi.json"
# --kararlar bir kez islenince (kuru degilse): ne zaman, kac karar. Engel
# degildir; inceleme sayfasi (incele) islenmis bolumu kuyrukta atlamak icin bakar.
KARARLAR_ISLENDI = "5_kararlar.json"
KELIMELER = Path(os.environ["LOTM_KELIMELER"]) if os.environ.get("LOTM_KELIMELER") else lotm.KELIMELER
YERLESTIRILECEK = "# Yerleştirilecek (sonra.py)"
# Karar istatistigi: her islenen inceleme maddesi bir satir (bolum, K, aile,
# on-isaret, karar). Kural ailelerinin kabul oranini olcer; on-isarete ya da
# otomatige terfi bu sayilara dayanir. Karar defteri gibi Tools/'ta durur.
ISTATISTIK = Path(os.environ.get("LOTM_ISTATISTIK") or KOK / "Tools" / "karar_istatistik.tsv")
# Otomatik aileler (7 Kas): kabul orani olculmus, artik incelemeye gelmez,
# KESIN gibi birebir eslesmeyle uygulanir (5_uygulanan.diff, Uygulananlar
# listesinde "otomatik" etiketiyle; yedekten geri alinir). Yalniz okumadan
# gelen, gerekcesi tereddutsuz (OKLUK) ve onerisi saglam maddeler; boyut
# siniri (KESIN_ORAN) da gecerli. okuma 1.6: 69 karar, %93 kabul.
# Eskiden bunlar 'kabul' on-isaretli geliyordu; tusla incelemede on-isaret
# bir tus kazandiriyordu, maddeyi listeden cikarmiyordu, kaldirildi.
OTOMATIK: set[str] = set()
# Otomatige terfi esigi: --istatistik "otomatiğe hazır" der; OTOMATIK'e
# eklemek elle.
TERFI_EN_AZ, TERFI_ORAN = 40, 0.90
# Birlestirmenin gerekcesinde bu sozler varsa gecis kendisi tereddut ediyor:
# 63'teki iki ret de "noktali virgul is goruyor olabilir" diyen maddelerdi.
OKLUK = re.compile(r"olabilir|bilinçli|kasıtlı|emin değil|çevirmen seç|keser|bozar|"
                   r"ritim|ritm|tek nefes|tek soluk", re.I)

ANSI = re.compile(r"\x1b\[[0-9;]*m")
# Zincirde dikkat isteyen satirlar: kirmizi uyarilar, atlanan adimlar,
# coken betikler. Bicim raporunun basligi ve sifir ozeti degil.
DIKKAT = re.compile(r"HATA|ATLANDI|✗|YOK:|Traceback|Error")
SESSIZ = re.compile(r"=== HATA ===|HATA toplam: 0\b")


# ------------------------------------------------------------------ yardimci

# Sablonla sozluk/words.md celisirse (sablon eski, karar sonradan degismis)
# gecisler eski terimi geri getirmesin (7 Kas; Ch_45 "kira arabasi" vs sozluk
# "kira faytonu", Ch_30 "Noterligi" vs "Katibiadilligi").
SABLON_USTUNLUK = ("> Not (betik): Bu şablonun bir satırı sözlük (`sozluk.yml`) ya da words.md ile "
                   "çelişirse sözlük ve words.md esastır; şablondaki eski biçimi önerme.")
YAYIMLANMIS_NOTU = ("> Not (betik): Bu bölüm yayımlanmış; şablonu eski. A.1 ve A.2 terim tabloları "
                    "çıkarıldı: terimlerde yalnız sözlük ve words.md esastır, şablondaki bir terimi "
                    "geri getirme ya da bulgu yapma. Şablon geri bildirimi (SABLON / Ş) yazma: bu "
                    "şablon bir daha kullanılmayacak. Ses, hitap, dondurulmuş satır ve tuzak "
                    "bölümleri geçerlidir.")


def yayim_tarihi_gecti(metin: str, simdi=None) -> bool:
    """Front matter'daki 'date:' (2026-07-07 20:00:00 +0300) simdiden onceyse True."""
    from datetime import datetime, timezone
    m = re.search(r"\A---\n.*?^date:\s*(\S+)(?:\s+(\d{1,2}:\d{2}(?::\d{2})?))?(?:\s*([+-]\d{2}:?\d{2}))?",
                  metin, re.S | re.M)
    if not m:
        return False
    gun, saat, dilim = m.group(1), m.group(2) or "00:00:00", (m.group(3) or "+0300").replace(":", "")
    if saat.count(":") == 1:
        saat += ":00"
    try:
        tarih = datetime.strptime(f"{gun} {saat} {dilim}", "%Y-%m-%d %H:%M:%S %z")
    except ValueError:
        return False
    return tarih <= (simdi or datetime.now(timezone.utc))


def terim_tablolarini_at(sablon: str) -> str:
    """'### A.1' ve '### A.2' bolumlerini (bir sonraki ### ya da ## basligina kadar) cikarir."""
    return re.sub(r"^### A\.[12]\b.*?(?=^#{2,3} |\Z)", "", sablon, flags=re.M | re.S)


def yedek_al(etiket: str, *dosyalar: Path) -> Path | None:
    """Dosyalarin kopyasi LotM/yedek/<tarih>/<etiket>-<saat>/'a (lotm.yedek_klasoru)."""
    var = [d for d in dosyalar if d.exists()]
    if not var:
        return None
    hedef = lotm.yedek_klasoru(etiket)
    hedef.mkdir(parents=True, exist_ok=True)
    for d in var:
        shutil.copy2(d, hedef / d.name)
    return hedef


def paralel_sayisi(deger, bolum_sayisi: int) -> tuple:
    """--paralel degeri -> (ayni anda kac bolum, otomatik mi). ValueError: bozuk deger."""
    if str(deger).strip().lower() in ("oto", "auto", ""):
        ust = max(1, int(os.environ.get("LOTM_PARALEL_UST") or 3))
        return max(1, min(bolum_sayisi, ust)), True
    return max(1, int(deger)), False


# Bolum ici paralellik (27 Kas): birbirinin ciktisini okumayan model cagrilari
# ayni anda kosar. Bagimlilik: sadakat girdisi okumanin (iki okuyucunun da)
# SADAKAT? satirlarini tasir, birlestir hepsini okur; donem, ses_ayari doruk,
# duzeltme ve triyaj hicbir gecisin ciktisini okumaz. Yani iki dalga:
#   1) okuma (+ikinci okuyucu), koku, donem, ses_ayari, duzeltme, triyaj
#   2) okuma ve koku bitince sadakat partileri (+ikinci okuyucu); 1'in kalanlari surer
# sonra birlestir. Girdi/cikti dosyalari ve birlestirme aynidir; yalniz cagri
# sirasi ve gunlukteki satir sirasi degisir. 'oto': tek bolumde 4, coklu
# paralel kipin alt surecinde 2 (3 bolum x 2 = en cok 6 cagri). 1 = eskisi gibi
# sirayla. Hiz siniri gorulunce kalan cagrilar sirayla kosar.
IC_PARALEL_OTO, IC_PARALEL_COCUK = 4, 2


def ic_paralel_sayisi(deger, cocuk: bool = False) -> int:
    """--ic-paralel degeri -> bolum icinde ayni anda kac model cagrisi. ValueError: bozuk deger."""
    if str(deger).strip().lower() in ("oto", "auto", ""):
        return IC_PARALEL_COCUK if cocuk else IC_PARALEL_OTO
    n = int(deger)
    if n < 1:
        raise ValueError(deger)
    return n


# yurut bir cagrinin gecici hiz sinirina takildigini gorunce isaretler.
HIZ_GORULDU = threading.Event()


class Cagrilar:
    """Bolum ici model cagrilari. sinir 1 (ya da hiz siniri goruldukten sonra):
    her cagri eklendigi anda, sirayla kosar. bekle(adimlar): o adimlarin
    cagrilari bitene kadar durur, basarisiz ciktilari dondurur."""

    def __init__(self, sinir: int):
        self.sinir = sinir
        self.havuz = ThreadPoolExecutor(max_workers=sinir) if sinir > 1 else None
        self.isler = []  # (adim, cikti, Future | bool)

    def ekle(self, adim: str, cikti: Path, is_) -> None:
        if self.havuz is None or HIZ_GORULDU.is_set():
            if self.havuz is not None:
                self.bekle()  # hiz siniri: kosanlar bitsin, gerisi sirayla
            self.isler.append((adim, cikti, bool(is_())))
        else:
            self.isler.append((adim, cikti, self.havuz.submit(is_)))

    def bekle(self, adimlar=None) -> set:
        basarisiz = set()
        for adim, cikti, f in self.isler:
            if adimlar is not None and adim not in adimlar:
                continue
            ok = f if isinstance(f, bool) else f.result()
            if not ok:
                basarisiz.add(cikti)
        return basarisiz

    def kapat(self) -> None:
        if self.havuz is not None:
            self.havuz.shutdown(wait=True)


# Iki ayri durum (7 Kas, 20-25 kosusundan: "You've hit your session limit ·
# resets 6:30am"):
#   KOTA       oturum/kullanim kotasi doldu. Saatlerce gecmez; ayni anda kosan
#              bolum sayisini dusurmek ise yaramaz. O motorun kalan cagrilari
#              hemen atlanir (BEKLIYOR kalir), oteki motor yurumeye devam eder;
#              sifirlaninca ayni komut kalanlari tamamlar.
#   HIZ_SINIRI gecici hiz siniri / asiri yuk. Otomatik paralel kipte ayni anda
#              kosan bolum sayisi bir dusurulur, bolum bir kez yeniden denenir.
# KOTA / HIZ_SINIRI / KOTA_DOLU motorlar.py'de; KOTA_DOLU ayni sozluk (asagidaki import).


def yaz_degisirse(yol: Path, metin: str) -> bool:
    """Icerik ayniysa dokunmaz: mtime korunur, cikti ESKIMIS gorunmez."""
    if yol.exists() and yol.read_text(encoding="utf-8") == metin:
        return False
    yol.parent.mkdir(parents=True, exist_ok=True)
    lotm.atomik_yaz(yol, metin)
    return True


DEFTER_BLOGU = re.compile(r"<onceki_kararlar>\n.*?</onceki_kararlar>\n\n", re.S)


def yaz_defter_haric(yol: Path, metin: str, cikti: Path) -> bool:
    """yaz_degisirse gibi; ama girdi yalnizca karar defteri blogunda degistiyse ve
    cikti hazirsa dokunmaz (8 Kas). Bir bolumun kararlarini islemek (hep) defteri
    degistirir; yoksa beklemedeki her bolumun okuma/donem/sadakat gecisleri ESKIMIS
    olup bastan kosardi. Yeni defter yine birlestirmeye gider, o da defterdeki
    ret/kabul orunturlerini uygular. LOTM_DEFTER_ESKITIR=1 eski davranis."""
    if (os.environ.get("LOTM_DEFTER_ESKITIR") != "1" and yol.exists()
            and durum(yol, cikti) == "TAMAM"
            and DEFTER_BLOGU.sub("", yol.read_text(encoding="utf-8")) == DEFTER_BLOGU.sub("", metin)):
        return False
    return yaz_degisirse(yol, metin)


def durum(girdi: Path, cikti: Path) -> str:
    if not cikti.exists() or not cikti.read_text(encoding="utf-8").strip():
        return "BEKLIYOR"
    ayar = motorlar.ayar_oku(cikti)
    if ayar is not None:
        if not ayar.get("girdi"):
            return "ESKIMIS"
        if not girdi.is_file() or ayar["girdi"] != motorlar.icerik_izi(girdi.read_text(encoding="utf-8")):
            return "ESKIMIS"
        return "TAMAM"
    if girdi.exists() and girdi.stat().st_mtime > cikti.stat().st_mtime:
        return "ESKIMIS"
    return "TAMAM"


def agy_arac_izinleri(araclar: list) -> list:
    """Claude arac listesinin agy karsiligi (--settings, yalniz bu oturum; bkz. sablon.agy_izinleri).
    Basliksiz agy izin soramaz: listede olmayan komut cagriyi dusurur."""
    izinler = [f"read_file({KOK.resolve()})"]
    for arac in araclar:
        m = re.fullmatch(r"Bash\(python3 (\w+\.py):\*\)", arac)
        if m:
            izinler += [f"command({py} {yol})" for py in ("python3", "python")
                        for yol in (m[1], f"./{m[1]}", (BETIKLER / m[1]).resolve())]
    return izinler + [f"command({k})" for k in ("grep", "rg", "cat", "head", "tail", "wc", "ls")]


def model_girdisi(girdi: str, araclar=None, motor: str = "claude") -> str:
    if araclar and motor == "antigravity":
        komutlar = [i[8:-1] for i in agy_arac_izinleri(araclar) if i.startswith("command(")]
        return girdi + ("\n\n---\nNot: Yalnız şu komut ön ekleri izinlidir (ardından argüman verilebilir): "
                        + "; ".join(f"`{k}`" for k in komutlar)
                        + ". Her komut tek başına çalışır: boru, `;`, `&&`, `||`, `$(...)`, yönlendirme ya da "
                        "başka bir program kullanma; izin verilmiyor ve çağrının tamamını düşürüyor. "
                        "Emin değilsen dosya okuma aracını kullan.\n")
    if not araclar and os.environ.get("LOTM_DOSYA_NOTU", "1") != "0":
        return girdi + DOSYA_ARAMA_NOTU
    return girdi


def model_guncel(girdi: Path, cikti: Path, motor: str, model: str | None,
                 araclar=None, *, acik_motor=False, adim: str | None = None) -> bool:
    if not girdi.is_file() or durum(girdi, cikti) != "TAMAM":
        return False
    metin = girdi.read_text(encoding="utf-8")
    beklenen = motorlar.cevap_ayari(
        metin, model_girdisi(metin, araclar, motor), motor, model,
        araclar=None if motor == "antigravity" else araclar, adim=adim
    )
    ayar = motorlar.ayar_oku(cikti)
    if ayar is not None:
        return ayar == beklenen
    etkin = beklenen["motor"]
    ortam = {"claude": ("LOTM_MODEL", "LOTM_EFOR"), "codex": ("LOTM_CODEX_MODEL", "LOTM_CODEX_EFOR"),
             "antigravity": ("LOTM_AGY_MODEL", "LOTM_AGY_EFOR")}
    return (not (model and etkin == "claude") and not any(k in os.environ for k in ortam[etkin])
            and (not acik_motor or motorlar.etiket_oku(cikti) == etkin))


def bosluk(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def front_matter_ayir(metin: str) -> str:
    """Front matter haric govde."""
    baslik = re.match(r"\A\ufeff?---[ \t]*\n(?:.*\n)*?---[ \t]*(?:\n|\Z)", metin)
    return metin[baslik.end():] if baslik else metin


def tr_bloklari(metin: str) -> list:
    """Okuma gecisinin ¶ duzeni: front matter haric, bos satirla ayrilan bloklar."""
    govde = front_matter_ayir(metin)
    return [b.strip() for b in re.split(r"\n\s*\n", govde) if b.strip()]


def istem(ad: str) -> str:
    return (ISTEMLER / ISTEM[ad]).read_text(encoding="utf-8").rstrip()


DEFTER_SATIRI = re.compile(r"^- (kabul|ret) · (.+?) — örnek: «(.*?)» → «(.*?)»\s*(\(.*\))?\s*$")


def defter_ailesi(kural: str) -> str:
    """'okuma 1.6 aynı cümlede…' -> 'okuma 1.6'; 'sadakat A anlam kayması' -> 'sadakat A'."""
    p = kural.split()
    return " ".join(p[:2]) if len(p) >= 2 else kural


def defter_ozeti(metin: str) -> str:
    """Karar defterinin gecislere giden kisa hali (8 Kas). Defter dosyasi tam kayit
    olarak kalir; gecisler her ret'i (tekrarsiz) ve her ailenin kabul sayisini +
    en kisa ornegini gorur. Sadakat kabulleri tek seferlik anlam duzeltmeleridir,
    oruntu degildir: yalnizca sayilir. Donem kabullerinde sozcuk ciftleri kalir,
    cunku her cift ayri bir karardir. Okunamayan satirlar oldugu gibi gecer."""
    retler, kabul, diger, gorulen = {}, {}, [], set()
    for satir in metin.splitlines():
        if not satir.startswith("- "):
            continue
        m = DEFTER_SATIRI.match(satir)
        if not m:
            diger.append(satir)
            continue
        karar, kural, eski, yeni, _ = m.groups()
        anahtar = (karar, eski, yeni)
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        aile = defter_ailesi(kural)
        if karar == "ret":
            retler.setdefault(aile, []).append(f"  - {kural}: «{eski}» → «{yeni}»")
        else:
            kabul.setdefault(aile, []).append((kural, eski, yeni))
    out = ["Ret (çevirmen bu değişiklikleri istemedi; aynısını ya da aynı sözcük değişikliğini başka yerde de önerme):"]
    for aile in sorted(retler):
        out += retler[aile]
    out += ["", "Kabul (aile · kaç kez · örnek):"]
    for aile in sorted(kabul):
        ornekler = kabul[aile]
        if aile.startswith("sadakat"):
            out.append(f"  - {aile} · {len(ornekler)} · tek tek anlam düzeltmeleri; örüntü değil, "
                       "ölçüt yine kaynakla karşılaştırma")
        elif aile.startswith(("dönem", "ses_ayari")):
            ciftler = sorted({f"{e} → {y}" for _, e, y in ornekler if len(e) <= 40})
            out.append(f"  - {aile} · {len(ornekler)} · " + "; ".join(ciftler))
        else:
            kural, e, y = min(ornekler, key=lambda o: len(o[1]) + len(o[2]))
            out.append(f"  - {aile} · {len(ornekler)} · {kural}: «{e}» → «{y}»")
    if diger:
        out += ["", "Diğer:"] + diger
    return "\n".join(out)


def kararlar_blogu() -> str:
    """Karar defteri, gecislere verilecek bicimde; defter yoksa bos dize.
    Varsayilan kisa ozet (defter_ozeti); LOTM_DEFTER_TAM=1 tam defteri verir."""
    if not KARARLAR.exists() or not KARARLAR.read_text(encoding="utf-8").strip():
        return ""
    ham = KARARLAR.read_text(encoding="utf-8").strip()
    govde = ham if os.environ.get("LOTM_DEFTER_TAM") == "1" else defter_ozeti(ham)
    return (
        "<onceki_kararlar>\n"
        "Çevirmenin daha önce verdiği kalıcı kararlar. 'ret' satırındaki örüntüyü bulgu olarak "
        "yazma; 'kabul' satırındaki örüntü zaten onaylı bir düzeltmedir.\n\n"
        f"{govde}\n"
        "</onceki_kararlar>\n\n"
    )


# ------------------------------------------------------------------ yanki defteri

def yanki_blogu(no: int, ek: tuple = (), not_: str = "") -> str:
    """<yanki_defteri> (sadakat, okuma); defter yoksa ya da giris yoksa bos dize.
    Ayristirma ve secim yanki.py'de (sablonla ayni: yanki.bolum_secimi) + elle ekler (--yanki)."""
    if not YANKI.exists():
        return ""
    return yanki.defter_blogu(yanki.girisler(YANKI.read_text(encoding="utf-8")), no, ek, not_)


def ses_blogu(no: int, tr: str) -> str:
    """Sadakat partisine <ses_kararlari>: sabit ses/hitap kararlari + partide
    gecen karakterlerin bu bolumdeki asamasi (ses_haritasi.py --kisa). Harita
    okunamazsa bos dize; sadakat onsuz da calisir."""
    try:
        import ses_haritasi
        metin = ses_haritasi.kisa(no, tr)
    except Exception:  # yardimci blok, hat durmasin
        return ""
    return f"<ses_kararlari>\n{metin}\n</ses_kararlari>" if metin.strip() else ""


# ------------------------------------------------------------------ duzeltme farki

def duzeltilmis_bolum(cikti: str) -> str | None:
    """
    Duzeltme gecisinin (1) parcasi: front matter'dan baslayan tam metin.
    Cogu zaman ```markdown cercevesinde gelir; cerceve yoksa ilk '---'dan
    (2) basligina kadar alinir.
    """
    m = re.search(r"```(?:markdown|md)?\n(---\n.*?)\n```", cikti, re.S)
    if m:
        metin = m.group(1).strip()
    else:
        i = cikti.find("---\n")
        if i == -1:
            return None
        j = re.search(r"\n[ \t]*(?:#{1,4}[ \t]+)?\**\(2\)", cikti[i:])
        metin = cikti[i:i + j.start() if j else None].strip()
    if not re.match(r"\A---\n.*?\n---[ \t]*\n\s*\S", metin, re.S):
        return None
    return metin + "\n"


def fark_metni(asil: str, yeni: str, ad: str) -> str:
    import difflib
    satirlar = difflib.unified_diff(asil.strip().splitlines(), yeni.strip().splitlines(),
                                    f"{ad} (simdiki)", f"{ad} (duzeltme)", lineterm="", n=0)
    return "".join(s + "\n" for s in satirlar)


def fark_yaz(asil: str, yeni: str, yol: Path, ad: str) -> int:
    metin = fark_metni(asil, yeni, ad)
    lotm.atomik_yaz(yol, metin)
    return sum(1 for s in metin.splitlines() if s.startswith("-") and not s.startswith("---"))


# ------------------------------------------------------------------ birlestirme

def json_ayikla(cikti: str):
    """Birlestirme ciktisindaki JSON: ```json cercevesi ya da ilk { ... son }."""
    import json
    m = re.search(r"```json\s*\n(.*?)\n```", cikti, re.S)
    ham = m.group(1) if m else cikti[cikti.find("{"):cikti.rfind("}") + 1]

    def yinelenmeyen_alanlar(ciftler):
        nesne = dict(ciftler)
        if len(nesne) != len(ciftler):
            raise ValueError("yinelenen JSON alanı")
        return nesne

    return json.loads(ham, object_pairs_hook=yinelenmeyen_alanlar)


def birlestirme_dogrula(veri):
    if not isinstance(veri, dict):
        raise ValueError(f"JSON nesne degil: {type(veri).__name__}")
    for alan in ("duzeltmeler", "bilgi"):
        if not isinstance(veri.get(alan), list):
            raise ValueError(f"{alan} listesi eksik veya biçimsiz")

    def metin_listesi(deger):
        return isinstance(deger, list) and all(isinstance(k, str) for k in deger)

    for i, madde in enumerate(veri["duzeltmeler"], 1):
        if (not isinstance(madde, dict)
                or madde.get("sinif") not in ("KESIN", "KARAR", "SABLON", "ELE")
                or "eski" not in madde or "yeni" not in madde
                or any(madde[k] is not None and not isinstance(madde[k], str) for k in ("eski", "yeni"))
                or any(not isinstance(madde.get(k, ""), str) for k in ("kural", "neden"))
                or not metin_listesi(madde.get("kaynak", []))
                or any(not isinstance(madde[k], str) and not metin_listesi(madde[k])
                       for k in ("okuma_motor", "sadakat_motor") if madde.get(k) is not None)):
            raise ValueError(f"duzeltmeler[{i}] biçimsiz")
        if madde["sinif"] != "SABLON" and (
                not (madde["eski"] or "").strip() or madde["yeni"] is None):
            raise ValueError(f"duzeltmeler[{i}] eski/yeni metni eksik")
    for i, madde in enumerate(veri["bilgi"], 1):
        if not isinstance(madde, dict) or not isinstance(madde.get("not"), str):
            raise ValueError(f"bilgi[{i}] biçimsiz")


def alanlari_tamamla(d: dict) -> dict:
    """Modelin bos biraktigi alanlari doldurur. 66: SABLON maddesinde
    "yeni": null = metin degismez, oneri 'neden'de. eski null -> "",
    yeni null -> eski (kabul edilse de metne dokunmaz)."""
    eski = d.get("eski") or ""
    yeni = d.get("yeni")
    return dict(d, eski=eski, yeni=eski if yeni is None else yeni)


# KESIN de olsa cumlenin buyuk kismini degistiren duzeltme insana gider
# (5 Kas: 5-10'da uygulanan 246 maddenin 134'u cumlenin dortte birinden
# fazlasini yeniden yaziyordu). Oran: eski/yeni karakter benzerligi (sozcuk
# duzeyi "geldi; kapıyı" -> "geldi. Kapıyı" gibi noktalama duzeltmesini de
# buyuk sayardi). 0.85'te 5-10'un 246 maddesinden 142'si karara duser.
KESIN_ORAN = float(os.environ.get("LOTM_KESIN_ORAN") or 0.85)
KESIN_YOK = os.environ.get("LOTM_KESIN_YOK", "") not in ("", "0")
# Varsayilan kabul (varsayilan.py): bolum basina en az bu kadar madde sorulur, gerisi
# geri alinabilir bicimde uygulanir. Cakisan ve cok riskli maddeler sayiyi asabilir:
# 113-148'de 16 -> ortalama 20,5 soru (16-31). 0 = kapali, her madde sorulur.
SORU_HEDEFI = int(os.environ.get("LOTM_SORU_HEDEFI") or 16)


def benzerlik(eski: str, yeni: str) -> float:
    """Karakter benzerligi; buyuk-kucuk harf ve noktalama sayilmaz (noktali
    virgulu noktaya cevirmek buyuk degisiklik degildir)."""
    import difflib
    from turkce import tr_kucult

    def sade(s):
        return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", tr_kucult(s))).strip()
    return difflib.SequenceMatcher(None, sade(eski), sade(yeni), autojunk=False).ratio()


def uygula(metin: str, duzeltmeler: list, oran: float = KESIN_ORAN, kesin_yok: bool = False) -> tuple:
    """
    KESIN duzeltmeleri birebir eslesmeyle uygular: 'eski' metinde tam bir kez
    gecmeli (yayimlanmis bolum duzeltmelerindeki kural). Gecmeyen ya da
    birden fazla gecen KARAR'a duser; sebebi 'not'a yazilir. Cumleyi 'oran'dan
    fazla degistiren (benzerlik < oran) ve kesin_yok iken hepsi de KARAR'a duser.
    """
    govde = front_matter_ayir(metin)
    ust = metin[:len(metin) - len(govde)]
    uygulanan, karar = [], []
    for d in map(alanlari_tamamla, duzeltmeler):
        if d.get("sinif") != "KESIN":
            karar.append(d)
            continue
        eski = d["eski"]
        ilk = govde.find(eski) if eski else -1
        n = 0 if ilk < 0 else 1 if govde.find(eski, ilk + 1) < 0 else 2
        if n != 1 or d["eski"] == d.get("yeni"):
            d = dict(d, sinif="KARAR",
                     neden=(d.get("neden", "") + f" [otomatik uygulanmadı: metinde {n} kez]").strip())
            karar.append(d)
            continue
        if kesin_yok or (not d.get("varsayilan") and benzerlik(d["eski"], d["yeni"]) < oran):
            neden = ("otomatik uygulama kapalı (--kesin-yok)" if kesin_yok
                     else f"büyük değişiklik, benzerlik {benzerlik(d['eski'], d['yeni']):.2f} < {oran}")
            karar.append(dict(d, sinif="KARAR", neden=(d.get("neden", "") + f" [{neden}]").strip()))
            continue
        govde = govde.replace(d["eski"], d["yeni"], 1)
        uygulanan.append(d)
    return ust + govde, uygulanan, karar


def kesin_duzeltme_kaniti(d: dict, asil: str, duzeltilmis: str, supheli=()) -> bool:
    """Yalnız düzeltme geçişindeki, sözcükleri koruyan birebir dizgi değişiklikleri."""
    if set(d.get("kaynak", [])) != {"duzeltme"} or OKLUK.search(d.get("neden", "")):
        return False
    eski, yeni = d["eski"], d["yeni"]
    if not yeni or bozuk_oneri(eski, yeni) or re.search(r"\[BELİRSİZ|\[DURUM NOTU\]|^#{1,6} ", yeni, re.M):
        return False
    # Sayı ve kelimelerin içindeki kesme, tire ve ondalık ayırıcılar korunur.
    token = r"\w+(?:[.'’,-]\w+)*"
    if re.findall(token, eski.lower()) != re.findall(token, yeni.lower()):
        return False
    paragraflar = [(i, p) for i, p in enumerate(tr_bloklari(asil), 1) if eski in p]
    if len(paragraflar) != 1:
        return False
    no, paragraf = paragraflar[0]
    return no not in supheli and paragraf.replace(eski, yeni, 1) in tr_bloklari(duzeltilmis)


# 9 Ara: birlestirme taslagin dokusuna dokunan, anlami degistirmeyen oneriyi ELE
# sinifiyla sormadan ayirir (Opus bolumleri, 126'da 22/45 ret). Metin degismez;
# madde incelemenin sonunda "Elenenler"de durur, kabul edilirse uygulanir.
# 9 Ara kuru deneme (122/124/125/126): 31 elemenin 16'si kullanicinin kabul ettigi
# maddeydi -> varsayilan KAPALI. LOTM_ELE=1 deneme icin acar (istem eki + betik).
ELE_ACIK = os.environ.get("LOTM_ELE", "0") not in ("", "0")
ELE_ISTEM = "lotm_birlestirme_ele.md"  # LOTM_ELE=1 iken birlestirme istemine eklenir (deneme)


def ele_engeli(d: dict) -> str | None:
    """ELE maddesi yine de sorulsun mu? Sebep ya da None (istemdeki 'ELE olamaz', betikte)."""
    if not ELE_ACIK:
        return "LOTM_ELE=0"
    if len(set(d.get("kaynak") or [])) > 1:
        return "iki geçiş buldu"
    for alan in ("sadakat_motor", "okuma_motor"):
        m = d.get(alan)
        if isinstance(m, list) and len(set(m)) > 1:
            return "iki okuyucu buldu"
    if set(d.get("kaynak") or []) <= {"duzeltme"}:
        return "düzeltme geçişi"
    if re.search(r"terim|sözlük|words\.md|defter", d.get("kural", ""), re.I):
        return "terim/defter maddesi"
    return None


ELE_EMSAL_BOLUM = int(os.environ.get("LOTM_ELE_EMSAL_BOLUM") or 6)


def ele_emsal_blogu(no: int, bolum_sayisi: int = ELE_EMSAL_BOLUM, kes: int = 70) -> str:
    """ELE v2: cevirmenin son bolumlerdeki elle verdigi kabul/ret'leri emsal olarak.
    Butun ret'ler; kabul'ler yalniz ret'i de olan ailelerden (karsilastirma icin).
    Toplu ret, ELE maddeleri ve bu bolum alinmaz."""
    adaylar = sorted((int(m.group(1)), k) for k in RAPOR.glob("Ch_*")
                     if (m := re.fullmatch(r"Ch_(\d+)", k.name)) and int(m.group(1)) != no
                     and (k / "5_kararlar.json").exists() and (k / "5_inceleme.md").exists())
    secilen = [x for x in adaylar if x[0] < no][-bolum_sayisi:] or adaylar[-bolum_sayisi:]
    satirlar = []
    for b, k in secilen:
        for s in inceleme_oku((k / "5_inceleme.md").read_text(encoding="utf-8")):
            if s.get("toplu") or s["sinif"] == "ELE" or s["kabul"] == s["ret"] or s["eski"] == s["yeni"]:
                continue
            satirlar.append((("ret" if s["ret"] else "kabul"), b, s))
    ret_aile = {a for h, _, s in satirlar if h == "ret" for a in aileler(s["kural"])}
    out = [f"- {h} · {b} K{s['k']} · {s['kural']} · «{tek_satir(s['eski'])[:kes]}» → «{tek_satir(s['yeni'])[:kes]}»"
           for h, b, s in satirlar if h == "ret" or aileler(s["kural"]) & ret_aile]
    if not out:
        return ""
    return ("<ele_emsal>\nÇevirmenin son bölümlerde elle verdiği kararlar (ELE ekinin 2. durumu için). "
            "Bölüm · madde · kural · eski → yeni.\n" + "\n".join(out) + "\n</ele_emsal>\n\n")


def tek_satir(s: str) -> str:
    return s.replace("\n", " ⏎ ")


def aileler(kural: str, sinif: str = "KARAR") -> set:
    """'okuma 1.1 noktalı virgül + 1.6 tekrar' -> {'okuma 1.1', 'okuma 1.6'}.

    Alt madde harfleri (1.7ii) atilir. SABLON maddeleri ayri aile sayilir:
    sablon geri bildirimi metin kararindan baska bir sorudur.
    """
    out = {f"okuma {m}" for m in re.findall(r"(?:okuma |\+ )(\d+\.\d+|\d+\.M)", kural)}
    out |= {f"sadakat {m}" for m in re.findall(r"sadakat ([A-DŞ])\b", kural)}
    out |= {"düzeltme" for _ in re.findall(r"düzeltme", kural)}
    out |= {f"dönem {m}" for m in re.findall(r"dönem (D\.\d)", kural)}
    out = out or {kural.split(" ")[0] if kural else "?"}
    return {(sinif + " " + a) if sinif in ("SABLON", "ELE") else a for a in out}


def bozuk_oneri(eski: str, yeni: str) -> str | None:
    """Uygulanirsa metni bozacak bir oneri mi? Sebep ya da None.

    63 K10: '; sırtım' -> '; Sırtım' (noktali virgul kalmis, harf buyumus).
    """
    eski, yeni = eski or "", yeni or ""
    for m in re.finditer(r"; (\w)", yeni):
        if m.group(1).isupper() and re.search(r"; " + re.escape(m.group(1).lower()), eski):
            return f"noktalı virgülden sonra büyük harf ('; {m.group(1)}…')"
    virgullu = r',"(?= (?:de|diye |diyor)\w*)'  # "Gel," dedi: ev biçimi "Gel." dedi (B03)
    if len(re.findall(virgullu, yeni)) > len(re.findall(virgullu, eski)):
        return "replik virgülle kapanıyor (ev biçimi: nokta)"
    if yeni.strip() == eski.strip():
        return "öneri metni değiştirmiyor"
    return None


def otomatige_uygun(d: dict) -> bool:
    """KARAR madde kendiliginden uygulansin mi: butun aileleri OTOMATIK'te,
    yalniz okumadan, gerekce tereddutsuz, oneri saglam."""
    if d.get("sinif", "KARAR") != "KARAR":
        return False
    al = aileler(d.get("kural", ""))
    if not al or not al <= OTOMATIK:
        return False
    if set(d.get("kaynak", [])) != {"okuma"}:
        return False
    if OKLUK.search(d.get("neden", "")):
        return False
    return bozuk_oneri(d.get("eski", ""), d.get("yeni", "")) is None


def degisim_imzasi(eski: str, yeni: str):
    """Sozcuk duzeyinde ne degisti: ((silinen, eklenen), ...). Ekler farkli olsa da
    ayni degisiklik ayni imzayi alsin diye sozcukler ilk bes harfine (kok) iner;
    yalniz ek/kesme degisiyorsa ham sozcukler kullanilir. Degisiklik yoksa None."""
    import difflib

    def parca(kok: bool):
        temiz = lambda w: re.sub(r"[^\w]", "", w.lower())  # noqa: E731
        a = [temiz(w)[:5] if kok else w.lower() for w in eski.split()]
        b = [temiz(w)[:5] if kok else w.lower() for w in yeni.split()]
        out = []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op != "equal":
                out.append((" ".join(a[i1:i2]), " ".join(b[j1:j2])))
        return tuple(x for x in out if x[0] != x[1])

    imza = parca(True) or parca(False)
    return imza or None


def ayni_degisiklik(maddeler: list) -> dict:
    """{izleyen sira: onder sira}. Ayni aileden, ayni sozcuk degisikligini oneren
    KARAR maddeleri (ayni terim uc paragrafta) tek soru olsun: ilki onder."""
    onder, out = {}, {}
    for i, d in enumerate(maddeler):
        if d.get("sinif", "KARAR") != "KARAR":
            continue
        imza = degisim_imzasi(d.get("eski", ""), d.get("yeni", ""))
        if not imza:
            continue
        anahtar = (frozenset(aileler(d.get("kural", ""))), imza)
        if anahtar in onder:
            out[i] = onder[anahtar]
        else:
            onder[anahtar] = i
    return out


ELENENLER = "Elenenler"


def inceleme_yaz(no: int | str, uygulanan: list, karar: list, bilgi: list, kuru: bool,
                 terimler: list | None = None, *, onizleme: bool = False) -> str:
    baslik_no = f"{no}. bölüm" if isinstance(no, int) else str(no)
    out = [f"# {baslik_no} — inceleme", ""]
    if kuru:
        out += ["_Kuru çalıştırma: bölüm dosyasına hiçbir şey yazılmadı._", ""]
    baslik = "Simüle edilen otomatik düzenlemeler" if onizleme else "Uygulananlar"
    out += [f"## {baslik} ({len(uygulanan)})", ""]
    if uygulanan and not onizleme:
        out += ["Bunlar bölüme yazıldı. Birini geri almak için kutusunu [x] yapın; --kararlar",
                "✓'yi ✗'ye döndürür (inceleme sayfasında: g).", ""]
    for d in uygulanan:
        b_on = f"Ch_{d['bolum']} · " if d.get("bolum") is not None else ""
        out += [f"- {b_on}¶{d.get('p') or '?'} · {d.get('kural', '')} ({', '.join(d.get('kaynak', []))})"
                + (" · varsayılan" if d.get("varsayilan") else " · otomatik" if d.get("otomatik") else ""),
                f"  ✗ {tek_satir(d['eski'])}", f"  ✓ {tek_satir(d['yeni'])}"]
        if not onizleme:
            out.append(f"  {GERI_KUTU}")
    out += ["", f"## Kararınızı bekleyenler ({sum(d.get('sinif') not in ('SABLON', 'ELE') for d in karar)})", ""]
    if not onizleme:
        out += ["Her maddede bir kutuyu [x] yapın; ✓ satırını isterseniz değiştirin. 'hep' kararı",
            "karar defterine yazar, aynı örüntü bir daha sorulmaz. Sonra:",
            f"`./calistir.sh sonra {no} --kararlar`", ""]
    # SABLON maddeleri ayri bolumde: metin icin degil sablon icin geri bildirim.
    # Numaralar iki bolumde de K1'den devam eder; --kararlar hepsini ayni okur.
    metin_k = [d for d in karar if d.get("sinif") not in ("SABLON", "ELE")]
    sablon_k = [d for d in karar if d.get("sinif") == "SABLON"]
    ele_k = [d for d in karar if d.get("sinif") == "ELE"]
    izleyen = ayni_degisiklik(metin_k + sablon_k + ele_k)
    izleyenler = {}
    for i, o in izleyen.items():
        izleyenler.setdefault(o, []).append(i)
    for i, d in enumerate(metin_k + sablon_k + ele_k, 1):
        if ele_k and i == len(metin_k) + len(sablon_k) + 1:
            out += [f"## {ELENENLER} ({len(ele_k)})", "",
                    "Birleştirme bunları sormaya değer bulmadı (anlamı değiştirmeyen üslup önerisi); metin",
                    "değişmedi. Birini istiyorsanız kabul edin. Boş kalanlar istatistiğe 'ele' diye yazılır,",
                    "deftere gitmez; kabul ettikleriniz yanlış elemeyi ölçer.", ""]
        if sablon_k and i == len(metin_k) + 1:
            out += [f"## Şablon geri bildirimi ({len(sablon_k)})", "",
                    "Dondurulmuş ya da öngörülmüş satırlar. Kabul, yalnız bu bölümün metnini değiştirir;",
                    "kalıp başka bölümlerde de geçiyorsa şablona/sözlüğe ayrıca işlenmeli.", ""]
        bozuk = bozuk_oneri(d.get("eski", ""), d.get("yeni", ""))
        b_on = f"Ch_{d['bolum']} · " if d.get("bolum") is not None else ""
        out += [f"### K{i} · {b_on}¶{d.get('p') or '?'} · {d.get('sinif', 'KARAR')} · {d.get('kural', '')}",
                f"✗ {tek_satir(d.get('eski', ''))}",
                f"✓ {tek_satir(d.get('yeni', ''))}",
                f"Neden: {d.get('neden', '')}",
                f"Kaynak: {', '.join(d.get('kaynak', []))}"]
        sm = d.get("sadakat_motor")
        if sm:
            sm = [sm] if isinstance(sm, str) else sorted(set(sm))
            out.append(f"Sadakat: {'ikisi' if len(sm) > 1 else sm[0]}")
        om = d.get("okuma_motor")
        if om:
            om = [om] if isinstance(om, str) else sorted(set(om))
            out.append(f"Okuma: {'ikisi' if len(om) > 1 else om[0]}")
        if bozuk:
            out.append(f"Dikkat: {bozuk}; ✓ satırını düzeltmeden kabul etmeyin.")
        if d.get("dikkat"):
            out.append(f"Dikkat: {d['dikkat']}")
        if not onizleme:
            if i - 1 in izleyen:
                out.append(f"Grup: K{izleyen[i - 1] + 1} ile aynı değişiklik; kutusu boş kalırsa onun kabul/ret kararını alır.")
            elif i - 1 in izleyenler:
                out.append("Aynı değişiklik: " + ", ".join(f"K{j + 1}" for j in izleyenler[i - 1])
                           + " (kabul/ret kararınız, boş bıraktıklarınıza da geçer).")
            out.append("[ ] kabul   [ ] ret   [ ] hep")
        out.append("")
    out += terimler_yaz(terimler or [], onizleme=onizleme)
    if bilgi:
        out += [f"## Bilgi ({len(bilgi)})", ""]
        out += [f"- {('Ch_' + str(x['bolum']) + ' · ') if x.get('bolum') is not None else ''}¶{x.get('p') or '-'}: {x.get('not', '')}"
                for x in bilgi]
    return "\n".join(out).rstrip() + "\n"


def terimler_yaz(terimler: list, *, onizleme: bool = False) -> list:
    """Sablonun A.2'de verdigi, bolumde kullanilan, veride olmayan terimler."""
    if not terimler:
        return []
    out = [f"## Veriye eklenecek terimler ({len(terimler)})", "",
           "Şablonun bu bölüm için verdiği yeni karşılıklar; metinde geçiyor ama sözlükte ya da words.md'de yok."]
    if not onizleme:
        out += ["İşaretlenen words.md'nin sonundaki 'Yerleştirilecek' bölümüne yazılır;",
                "Türkçe ya da İngilizceyi işaretlemeden önce düzeltebilirsiniz. Çincesini sonra ekleyin."]
    out.append("")
    for i, t in enumerate(terimler, 1):
        etiket = " · ".join(e for e in ("GEÇİCİ" if t.get("gecici") else "",
                                        "TEREDDÜT" if t.get("tereddut") else "") if e)
        out.append(f"### T{i} · {t['tr']} ← {t['en']}" + (f" · {etiket}" if etiket else ""))
        if not onizleme:
            out.append("[ ] words.md'ye ekle")
        out.append("")
    return out


def terimler_oku(metin: str) -> list:
    """Isaretlenmis terimler: [{"tr", "en"}]."""
    out = []
    for blok in re.split(r"\n(?=### T\d+ )", metin)[1:]:
        m = re.match(r"### T\d+ · (.+?) ← (.+?)(?: · (?:GEÇİCİ|TEREDDÜT).*)?$", blok.splitlines()[0])
        k = re.search(r"\[(.)\] words\.md'ye ekle", blok)
        if m and k and k.group(1).strip().lower() in ("x", "✓", "✔"):
            out.append({"tr": m.group(1).strip(), "en": m.group(2).strip()})
    return out


def kelimelere_ekle(yol: Path, terimler: list, no: int) -> int:
    """words.md'nin sonundaki 'Yerleştirilecek' bolumune ekler (yoksa acar).
    Ayni terim (tr + en) zaten varsa tekrar eklemez; eklenen sayiyi dondurur."""
    metin = yol.read_text(encoding="utf-8") if yol.exists() else ""
    var = {(m.group(1).strip(), m.group(2).strip())
           for m in re.finditer(r"^- \*\*(.+?)\*\* — ([^;\n]+)", metin, re.M)}
    yeni = []
    for t in terimler:
        anahtar = (t["tr"].strip(), t["en"].strip())
        if anahtar not in var:
            var.add(anahtar)
            yeni.append(t)
    if not yeni:
        return 0
    if YERLESTIRILECEK not in metin:
        metin = metin.rstrip() + (
            f"\n\n{YERLESTIRILECEK}\n\n"
            "sonra.py'nin inceleme adımında eklenen terimler. Yükleyici bölüme bakmaz; "
            "yerine taşıyın ve Çincesini parantezle ekleyin.\n")
    satirlar = [f"- **{t['tr']}** — {t['en']}; {no}. bölümün şablonundan (Çincesi eklenmeli) _{no}_"
                for t in yeni]
    yol.parent.mkdir(parents=True, exist_ok=True)
    lotm.atomik_yaz(yol, metin.rstrip() + "\n" + "\n".join(satirlar) + "\n")
    return len(yeni)


# ------------------------------------------------------------------ inceleme katmanlari
# 5 Kas: eski bolumlerde bolum basina 30-75 karar. Maddeler is turune gore
# katmanlanir; uzun maddelere degisen sozcukleri gosteren 'Fark:' satiri eklenir;
# dusuk oncelikli katmanin tek kutusu isaretsiz maddelerin hepsini reddeder.

KATMANLAR = [("anlam", "1. Anlam: kaynağa göre düzeltmeler",
              "Önce bunlar. Çincede olan bir şey düşmüş, eklenmiş ya da kaymış."),
             ("hizli", "2. Hızlı: küçük değişiklikler",
              "Cümlenin çoğu aynı kalıyor; Fark satırına bakmak yeter."),
             ("terim", "3. Terim ve tutarlılık kararları",
              "Bölümler arası bir karar. Bütün bölümlerdekiler bir arada: "
              "Reports/sonra/TERIM_SORULARI.md (sonra.py A-B --terim-listesi). Bir kez 'hep' ile verin."),
             ("dusuk", "4. Düşük öncelik",
              "Karakter tavrı (B), tutarlılık (C), emin olunmayan, yalnız triyajın önerdiği ve "
              "yalnız bir pekiştireci ya da dönem/gotik sözcüğü atan 'eklenmiş' maddeler.")]
TOPLU_RET = "[ ] Bu bölümdeki işaretsiz maddelerin hepsi: ret"
TERIM_DESEN = re.compile(r"terim kararı|sözlük|words\.md|bölüm boyunca|bölümler arası|"
                         r"birlikte değişmeli|yerleşik karşılık|yerleşik yerelleştirme", re.I)


def kelime_farki(eski: str, yeni: str, baglam: int = 3) -> str:
    """'… sabit [-eski-] {+yeni+} sabit …': yalniz degisen sozcukler, az baglamla."""
    import difflib
    a, b = eski.split(), yeni.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            ayni = a[i1:i2]
            if len(ayni) > 2 * baglam + 1:
                bas = ayni[:baglam] if out else []
                son = ayni[-baglam:] if i2 < len(a) else []
                out += bas + ["…"] + son
            else:
                out += ayni
            continue
        if i2 > i1:
            out.append("[-" + " ".join(a[i1:i2]) + "-]")
        if j2 > j1:
            out.append("{+" + " ".join(b[j1:j2]) + "+}")
    while out and out[-1] == "…":
        out.pop()
    return " ".join(out)


LINT_KURALLARI = Path(os.environ.get("LOTM_LINT_KURALLARI") or BETIKLER / "lint" / "lint-kurallari.yml")
SAPKASIZ = str.maketrans("âîûÂÎÛ", "aiuAIU")
_SUS = None


def sus_sozcukleri() -> list:
    """lint-kurallari.yml > eklenmis_sus + register (donem, gotik): sapkasiz, kucuk harf."""
    global _SUS
    if _SUS is None:
        try:
            k = lotm.yaml_yukle(LINT_KURALLARI.read_text(encoding="utf-8")) or {}  # C yukleyici
        except Exception:  # kural dosyasi yoksa ozellik sessizce kapali
            k = {}
        es, reg = k.get("eklenmis_sus") or {}, k.get("register") or {}
        ham = " ".join(str(x or "") for x in (es.get("pekistirec"), es.get("atmosfer"),
                                               reg.get("donem"), reg.get("gotik")))
        _SUS = sorted({w.replace("_", " ").translate(SAPKASIZ).lower() for w in ham.split()})
    return _SUS


def eklenen_sus(eski: str, yeni: str, en_cok: int = 3) -> str | None:
    """✗'den ✓'ye dusen sozcukler (en cok `en_cok`) bir pekistirec ya da
    donem/gotik sozcuk iceriyorsa o sozcuk; yoksa None."""
    import difflib
    a = re.findall(r"[^\W\d_]+", eski.translate(SAPKASIZ).lower())
    b = re.findall(r"[^\W\d_]+", yeni.translate(SAPKASIZ).lower())
    dusen = []
    for op, i1, i2, _, _ in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("delete", "replace"):
            dusen += a[i1:i2]
    if not dusen or len(dusen) > en_cok:
        return None
    metin = " ".join(dusen)
    for w in sus_sozcukleri():
        desen = rf"(?<![^\W\d_]){re.escape(w)}" + (r"" if len(w) >= 5 else r"(?![^\W\d_])")
        if re.search(desen, metin):
            return w
    return None


def madde_katmani(blok: str) -> str:
    bas = re.match(r"### K\d+ · (?:Ch_\d+ · )?¶\S+ · \S+ · (.*)", blok)
    kural = bas.group(1) if bas else ""
    neden = (re.search(r"^Neden: (.*)$", blok, re.M) or [None, ""])[1]
    kaynak = (re.search(r"^Kaynak: (.*)$", blok, re.M) or [None, ""])[1]
    x = (re.search(r"^✗ (.*)$", blok, re.M) or [None, ""])[1]
    v = (re.search(r"^✓ (.*)$", blok, re.M) or [None, ""])[1]
    if re.search(r"^Dikkat: ZH kontrol ret", blok, re.M):
        return "dusuk"
    if TERIM_DESEN.search(neden) or re.search(r"terim (?:kayması|karşılığı|daralması)|unvan", kural, re.I):
        return "terim"
    if (re.search(r"sadakat [BC]\b", kural) and not re.search(r"sadakat [AD]\b", kural)) \
            or re.search(r"emin değil|yerelleştirme\?", neden) or kaynak.strip() == "triyaj":
        return "dusuk"
    # 7 Kas: yalniz bir pekistirec/donem-gotik sozcugu atan "eklenmis" maddesi
    # cevirmenin atmosfer tercihi; cogunlukla ret (lint-kurallari.yml > eklenmis_sus).
    if re.search(r"sadakat A\b[^+]*(?:eklen|abart|pekiştir)", kural) and eklenen_sus(x, v):
        return "dusuk"
    if benzerlik(x, v) >= KESIN_ORAN:
        return "hizli"
    return "anlam"


def fark_ekle(blok: str) -> str:
    """Uzun maddeye ✓ satirinin ardina 'Fark:' satiri (yoksa)."""
    if re.search(r"^Fark: ", blok, re.M):
        return blok
    x = re.search(r"^✗ (.*)$", blok, re.M)
    v = re.search(r"^✓ (.*)$", blok, re.M)
    if not (x and v) or len(x.group(1)) < 50 or x.group(1) == v.group(1):
        return blok
    return blok[:v.end()] + "\nFark: " + kelime_farki(x.group(1), v.group(1)) + blok[v.end():]


def inceleme_katmanla(metin: str) -> str:
    """5_inceleme.md'nin karar maddelerini katmanlara dizer. Isaretler, ✓
    duzeltmeleri ve toplu ret kutusu korunur; tekrar uygulanabilir."""
    bolumler = re.split(r"\n(?=## )", metin)
    bas, karar_giris, maddeler, sablon, son, toplu = [], None, [], [], [], False
    for b in bolumler:
        baslik = b.split("\n", 1)[0]
        parcalar = re.split(r"\n(?=### K\d+ )", b)
        if baslik.startswith("## Şablon geri bildirimi"):
            sablon.append(b)
        elif baslik.startswith("## Kararınızı bekleyenler"):
            karar_giris = parcalar[0]
            maddeler += [m.rstrip() for m in parcalar[1:]]
        elif any(baslik.startswith("## " + ad.split(":")[0]) for _, ad, _ in KATMANLAR):
            toplu |= bool(re.search(r"\[[xX✓✔]\] Bu bölümdeki işaretsiz", parcalar[0]))
            maddeler += [m.rstrip() for m in parcalar[1:]]
        elif karar_giris is None:
            bas.append(b)
        else:
            son.append(b)
    if karar_giris is None:
        return metin
    gruplar = {k: [] for k, _, _ in KATMANLAR}
    for m in maddeler:
        gruplar[madde_katmani(m)].append(fark_ekle(m))
    not_ = "\n\nMaddeler dört katmanda"
    karar_giris = karar_giris.split(not_)[0]
    out = bas + [karar_giris.rstrip() + "\n\nMaddeler dört katmanda; numaralar değişmez, sırayla gitmek "
                 "gerekmez. 4. katmandaki tek kutu, orada işaretsiz kalan her maddeyi reddeder."]
    for k, ad, aciklama in KATMANLAR:
        if not gruplar[k]:
            continue
        g = [f"## {ad} ({len(gruplar[k])})", "", aciklama]
        if k == "dusuk":
            g.append(TOPLU_RET.replace("[ ]", "[x]") if toplu else TOPLU_RET)
        out.append("\n".join(g) + "\n\n" + "\n\n".join(gruplar[k]))
    out += [s.rstrip() for s in sablon + son]
    return "\n\n".join(x.rstrip() for x in out) + "\n"


def terim_listesi(nolar: list) -> str:
    """Bolumlerin 3. katmanini (terim kararlari) tek dosyada toplar, kurala gore."""
    gruplar = {}
    for no in nolar:
        inc = RAPOR / f"Ch_{no}" / "5_inceleme.md"
        if not inc.exists():
            continue
        for b in re.split(r"\n(?=## )", inc.read_text(encoding="utf-8")):
            if not b.startswith("## " + KATMANLAR[2][1]):
                continue
            for m in re.split(r"\n(?=### K\d+ )", b)[1:]:
                bas = re.match(r"### (K\d+) · (¶\S+) · \S+ · (.*)", m)
                if not bas:
                    continue
                kural = re.sub(r"\s+", " ", bas.group(3)).strip()
                # Ayni Cince terim farkli kural adlariyla gelir: once Nedendeki ZH'ye gore grupla.
                zh = re.search(r"ZH\s+([\u4e00-\u9fff]+)", m)
                anahtar = (f"ZH {zh.group(1)}" if zh else
                           re.sub(r"^(sadakat [A-DŞ]|okuma [\d.]+\w*|dönem D\.\d)\s*", "", kural) or kural)
                gruplar.setdefault(anahtar, []).append(
                    f"- {no}. bölüm {bas.group(2)} {bas.group(1)}\n" + "\n".join(
                        "  " + s for s in m.splitlines()[1:] if s.startswith(("✗", "✓", "Neden", "["))))
    satirlar = [f"# Terim ve tutarlılık soruları ({time.strftime('%Y-%m-%d')})", "",
                "Her bölümün 5_inceleme.md'sindeki 3. katman, kurala göre bir arada. Kararı bölüm "
                "dosyasında işaretleyin; bir kez 'hep' denen karar sonraki bölümlerde sorulmaz.", ""]
    for anahtar, ms in sorted(gruplar.items(), key=lambda kv: -len(kv[1])):
        satirlar += [f"## {anahtar} ({len(ms)})", ""] + ms + [""]
    yol = RAPOR / "TERIM_SORULARI.md"
    yol.write_text("\n".join(satirlar), encoding="utf-8")
    return f"{sum(len(v) for v in gruplar.values())} madde, {len(gruplar)} kural -> {yol}"


GERI_KUTU = "[ ] geri al"
UYG_BASI = re.compile(r"^- (?:Ch_(\d+) · )?¶(\S+) · (.*?) \(([^()]*)\)( · otomatik| · varsayılan)?$")


def uygulanan_oku(metin: str) -> list:
    """'## Uygulananlar' maddeleri: [{"i", "bolum", "p", "kural", "kaynak", "otomatik", "eski", "yeni",
    "geri"}]. 'geri' kutusu olmayan (7 Kas oncesi) dosyalarda geri None."""
    m = re.search(r"^## Uygulananlar.*?$(.*?)(?=^## |\Z)", metin, re.M | re.S)
    if not m:
        return []
    out, d = [], None
    for satir in m.group(1).splitlines():
        b = UYG_BASI.match(satir)
        if b:
            d = {"i": len(out) + 1, "bolum": int(b.group(1)) if b.group(1) else None,
                 "p": b.group(2), "kural": b.group(3), "kaynak": b.group(4),
                 "otomatik": b.group(5) == " · otomatik", "varsayilan": b.group(5) == " · varsayılan", "eski": "", "yeni": "", "geri": None}
            out.append(d)
        elif d is not None:
            t = satir.strip()
            if t.startswith("✗ "):
                d["eski"] = t[2:].replace(" ⏎ ", "\n")
            elif t.startswith("✓ "):
                d["yeni"] = t[2:].replace(" ⏎ ", "\n")
            elif re.match(r"\[.\] geri al$", t):
                d["geri"] = t[1] in ("x", "X", "✓", "✔")
    return out


def geri_yaz(metin: str, i: int, geri: bool) -> str:
    """Uygulananlar'daki i. maddenin geri al kutusunu degistirir."""
    m = re.search(r"^## Uygulananlar.*?$(.*?)(?=^## |\Z)", metin, re.M | re.S)
    if not m:
        raise KeyError("Uygulananlar yok")
    parca, say, satirlar = m.group(1), 0, []
    bulundu = False
    for satir in parca.split("\n"):
        if UYG_BASI.match(satir):
            say += 1
        if say == i and re.match(r"\s*\[.\] geri al$", satir):
            satir = satir.replace(satir.strip(), f"[{'x' if geri else ' '}] geri al")
            bulundu = True
        satirlar.append(satir)
    if not bulundu:
        raise KeyError(f"geri al kutusu yok: {i}")
    return metin[:m.start(1)] + "\n".join(satirlar) + metin[m.end(1):]


def inceleme_oku(metin: str) -> list:
    """Isaretlenmis kararlar: [{"k", "p", "kural", "eski", "yeni", "kabul", "ret", "hep"}].
    Toplu ret kutusu isaretli bolumde, kutusu bos maddeler ret sayilir."""
    out, toplu_k = [], set()
    for bolum in re.split(r"\n(?=## )", metin):
        toplu = bool(re.search(r"\[[xX✓✔]\] Bu bölümdeki işaretsiz", bolum.split("\n### ", 1)[0]))
        for s in inceleme_oku_bolum(bolum):
            if toplu:
                toplu_k.add(s["k"])
            out.append(s)
    # Grup izleyeni bos birakildiysa onderin kabul/ret'ini alir (hep almaz: deftere bir kez yazilsin).
    # Toplu ret'ten once: onderi kabul edilen izleyen 4. katmanda kalsa da kabul edilir.
    karar = {s["k"]: s for s in out}
    for s in out:
        o = karar.get(s.get("grup"))
        if o and not (s["kabul"] or s["ret"]) and (o["kabul"] or o["ret"]):
            s["kabul"], s["ret"] = o["kabul"], o["ret"]
    for s in out:
        if s["k"] in toplu_k and not (s["kabul"] or s["ret"]):
            s["ret"] = s["toplu"] = True
    return out


def inceleme_oku_bolum(metin: str) -> list:
    out = []
    for blok in re.split(r"\n(?=### K\d+ )", metin)[1:]:
        bas = re.match(r"### K(\d+) · (?:Ch_(\d+) · )?¶(\S+) · (\S+) · (.*)", blok)
        x = re.search(r"^✗ (.*)$", blok, re.M)
        v = re.search(r"^✓ (.*)$", blok, re.M)
        kutu = re.search(r"\[(.)\] kabul\s+\[(.)\] ret\s+\[(.)\] hep", blok)
        if not (bas and x and v and kutu):
            continue
        isaret = [c.strip().lower() in ("x", "✓", "✔") for c in kutu.groups()]
        out.append({"k": int(bas.group(1)), "bolum": int(bas.group(2)) if bas.group(2) else None,
                    "p": bas.group(3), "sinif": bas.group(4),
                    "kural": bas.group(5).strip(),
                    "on": bool(re.search(r"^Ön: ", blok, re.M)),
                    "smotor": (re.search(r"^Sadakat: (\S+)", blok, re.M) or [None, None])[1],
                    "omotor": (re.search(r"^Okuma: (\S+)", blok, re.M) or [None, None])[1],
                    "eski": x.group(1).replace(" ⏎ ", "\n"), "yeni": v.group(1).replace(" ⏎ ", "\n"),
                    "kabul": isaret[0], "ret": isaret[1], "hep": isaret[2],
                    "grup": int(g.group(1)) if (g := re.search(r"^Grup: K(\d+)", blok, re.M)) else None})
    return out


# ------------------------------------------------------------------ istatistik

INCELEME_ONIZLEME = "inceleme_onizleme.md"
IST_BASLIK = "bolum\tk\taile\ton\tkarar\tworkflow\treview"


def istatistik_satirlari(yol: Path, alan_sayisi: int) -> list:
    if not yol.exists():
        return []
    satirlar = []
    for satir in yol.read_text(encoding="utf-8").splitlines()[1:]:
        alanlar = satir.split("\t")
        if alan_sayisi - 2 <= len(alanlar) < alan_sayisi:
            alanlar.extend([""] * (alan_sayisi - len(alanlar)))
        if len(alanlar) == alan_sayisi and alanlar[0].isdigit():
            if alanlar[-1] == "-":
                alanlar[-1] = ""
            satirlar.append(alanlar)
    return satirlar


def _istatistik_anahtari(alanlar: list, motor: bool) -> tuple:
    if motor:
        return alanlar[0], "okuma" if alanlar[4].startswith("okuma:") else "sadakat"
    return (alanlar[0],)


def guncel_istatistik(yol: Path, motor: bool = False) -> list:
    satirlar = istatistik_satirlari(yol, 8 if motor else 7)
    guncel = {_istatistik_anahtari(p, motor) for p in satirlar if p[-2] and not p[-1]}
    return [p for p in satirlar if p[-2] or _istatistik_anahtari(p, motor) not in guncel]


def _istatistik_yaz(yol: Path, baslik: str, no: int | None, akis: str, inceleme: str,
                    yeni: list, *, motor: bool = False) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    with yol.with_name(yol.name + ".lock").open("a") as kilit:
        fcntl.flock(kilit, fcntl.LOCK_EX)
        eski = istatistik_satirlari(yol, len(baslik.split("\t")))
        yeni_anahtarlar = {_istatistik_anahtari(s.split("\t"), motor) for s in yeni}
        kalan = ["\t".join([*p[:-1], p[-1] or "-"]) for p in eski
                 if ((p[-2], p[-1]) != (akis, inceleme) or (no is not None and p[0] != str(no)))
                 and (inceleme or p[-2] or _istatistik_anahtari(p, motor) not in yeni_anahtarlar)]
        lotm.atomik_yaz(yol, "\n".join([baslik, *kalan, *yeni]) + "\n")


def otomatik_secimler(metin: str) -> list:
    """Uygulananlar'daki otomatik aileleri istatistik secimine cevirir."""
    return [{"k": f"O{u['i']}", "kural": u["kural"], "sinif": "KARAR",
             "kabul": not u["geri"], "ret": bool(u["geri"])}
            for u in uygulanan_oku(metin) if u["otomatik"] and u["geri"] is not None]


def istatistik_satirlari_kur(no, secimler, akis, inceleme):
    yeni = []
    for s in secimler:
        if s["kabul"] and s["ret"]:
            continue
        karar = ("kabul" if s["kabul"] else "ret" if s["ret"]
                 else "ele" if s.get("sinif") == "ELE" else "bos")
        for a in sorted(aileler(s["kural"], s.get("sinif", "KARAR"))):
            yeni.append(f"{no}\t{s['k']}\t{a}\t{int(s.get('on', False))}\t{karar}\t{akis}\t{inceleme or '-'}")
    return yeni


def istatistik_kaydet(yol: Path, no: int, secimler: list, akis: str = "sonra",
                     *, inceleme: str = "") -> int:
    """Bölümün bu iş akışı ve incelemedeki satırlarını yeniler."""
    yeni = istatistik_satirlari_kur(no, secimler, akis, inceleme)
    _istatistik_yaz(yol, IST_BASLIK, no, akis, inceleme, yeni)
    return len(yeni)


MOTOR_BASLIK = "bolum\tk\tsinif\tkural\tsadakat\tkarar\tworkflow\treview"


def motor_satirlari_kur(no, secimler, akis, inceleme):
    satir = []
    for s in secimler:
        if s["kabul"] and s["ret"]:
            continue
        if s.get("smotor"):
            satir.append(s)
        if s.get("omotor"):  # cift okuma: ayni dosyada 'okuma:<motor>'
            satir.append(dict(s, smotor="okuma:" + s["omotor"]))
    return [f"{no}\t{s['k']}\t{s.get('sinif', 'KARAR')}\t{s['kural']}\t{s['smotor']}\t"
            f"{'kabul' if s['kabul'] else 'ret' if s['ret'] else 'ele' if s.get('sinif') == 'ELE' else 'bos'}"
            f"\t{akis}\t{inceleme or '-'}" for s in satir]


def motor_kaydet(yol: Path, no: int, secimler: list, akis: str = "sonra",
                *, inceleme: str = "") -> int:
    """Çift okuyucu kararlarının bölüm satırlarını yeniler."""
    yeni = motor_satirlari_kur(no, secimler, akis, inceleme)
    if yeni or yol.exists():
        _istatistik_yaz(yol, MOTOR_BASLIK, no, akis, inceleme, yeni, motor=True)
    return len(yeni)


def okuma_istatistik_kaydet(inceleme: str, secimler: dict, otomatik: dict) -> None:
    aileler, motorlar = [], []
    for no in sorted(secimler.keys() | otomatik.keys()):
        sec = secimler.get(no, [])
        aileler.extend(istatistik_satirlari_kur(no, sec + otomatik.get(no, []), "okuma", inceleme))
        motorlar.extend(motor_satirlari_kur(no, sec, "okuma", inceleme))
    _istatistik_yaz(ISTATISTIK, IST_BASLIK, None, "okuma", inceleme, aileler)
    if motorlar or MOTOR_IST.exists():
        _istatistik_yaz(MOTOR_IST, MOTOR_BASLIK, None, "okuma", inceleme, motorlar, motor=True)


def motor_ozeti(yol: Path) -> str:
    """Bolum basina: ikisi / yalniz biri bulgularinin kabul sayisi; cift sadakat ve
    cift okuma ('okuma:<motor>' satirlari) ayri tablo."""
    if not yol.exists():
        return ""
    tablolar = {}  # ad -> (say, bolumler)
    for p in guncel_istatistik(yol, motor=True):
        ad, _, motor = p[4].rpartition(":")
        say, bolumler = tablolar.setdefault("okuma" if ad == "okuma" else "sadakat", ({}, set()))
        bolumler.add(p[0])
        x = say.setdefault(motor, {"kabul": 0, "ret": 0, "bos": 0, "ele": 0})
        x[p[5]] += 1
    parcalar = []
    for ad in ("sadakat", "okuma"):
        if ad not in tablolar:
            continue
        say, bolumler = tablolar[ad]
        n = len(bolumler) or 1
        satirlar = [f"Çift {ad} ({len(bolumler)} bölüm: {', '.join(sorted(bolumler, key=int))})",
                    f"{'kim buldu':12} kabul  ret  boş  bölüm başına kabul"]
        for m in ("ikisi",) + tuple(sorted(set(MOTORLAR) | (set(say) - {"ikisi"}))):
            x = say.get(m, {"kabul": 0, "ret": 0, "bos": 0})
            satirlar.append(f"{m:12} {x['kabul']:5} {x['ret']:4} {x['bos']:4}  {x['kabul'] / n:.1f}")
        parcalar.append("\n".join(satirlar))
    return "\n\n".join(parcalar)


def istatistik_ozeti(yol: Path) -> str:
    """Aile basina kabul/ret/bos, on-isareti kaldirilan ve terfi durumu."""
    if not yol.exists():
        return f"YOK: {yol}"
    say = {}
    for p in guncel_istatistik(yol):
        x = say.setdefault(p[2], {"kabul": 0, "ret": 0, "bos": 0, "ele": 0, "kaldirilan": 0, "bolum": set()})
        x[p[4]] += 1
        x["bolum"].add(p[0])
        if p[3] == "1" and p[4] != "kabul":
            x["kaldirilan"] += 1
    satirlar = [f"{'aile':22} kabul  ret  boş  oran  ön-kaldırılan  bölüm  durum"]
    for a, x in sorted(say.items(), key=lambda kv: -(kv[1]["kabul"] + kv[1]["ret"])):
        karar = x["kabul"] + x["ret"]
        oran = x["kabul"] / karar if karar else 0
        durum = ("otomatiğe hazır" if karar >= TERFI_EN_AZ and oran >= TERFI_ORAN
                 else "") if a not in OTOMATIK else "otomatik"
        satirlar.append(f"{a:22} {x['kabul']:5} {x['ret']:4} {x['bos']:4}  {oran:4.0%}  "
                        f"{x['kaldirilan']:13} {len(x['bolum']):6}  {durum}")
    return "\n".join(satirlar)


# ------------------------------------------------------------------ SADAKAT?

def sadakat_sorulari(okuma: str) -> list:
    """
    Okuma ciktisindaki SADAKAT? bulgulari: [{"no": ¶, "x": ✗ metni, "ham": blok}].
    Blok, '¶N  SADAKAT?' satirindan bir sonraki ¶ satirina ya da bos satira kadar.
    Codex basligi kalin yazar ('**¶4 · 1.9 · SADAKAT?**') ve ✗ satirindan once bos
    satir birakir; orada blok bir sonraki ¶ ya da # basligina kadardir (23 Ara: eskiden
    bu sorular hic gorulmuyordu).
    """
    satirlar = okuma.splitlines()
    out = []
    i = 0
    while i < len(satirlar):
        m = re.match(r"\s*¶(\d+)\s+SADAKAT\?", satirlar[i])
        if not m:
            m = re.match(r"[\s*#>-]*¶(\d+)[^|]*\bSADAKAT\?", satirlar[i])
            if m:
                blok = [satirlar[i].strip(" *#>-")]
                i += 1
                while i < len(satirlar) and not re.match(r"[\s*#>-]*¶\d+\s|\s*#|\s*---", satirlar[i]):
                    blok.append(re.sub(r"^[\s>]*(?:[-*+]\s+)?", "", satirlar[i]).rstrip())
                    i += 1
                x = [t.lstrip("*✗ ").strip() for t in blok[1:] if t.lstrip("*").startswith("✗")]
                out.append({"no": int(m.group(1)), "x": bosluk(" ".join(x)),
                            "ham": "\n".join(t for t in blok if t)})
                continue
            i += 1
            continue
        blok = [satirlar[i]]
        i += 1
        while i < len(satirlar) and satirlar[i].strip() and not re.match(r"\s*¶\d+\s", satirlar[i]):
            blok.append(satirlar[i])
            i += 1
        x = []
        icinde = False
        for s in blok[1:]:
            t = s.strip()
            if t.startswith("✗"):
                icinde = True
                x.append(t[1:].strip())
            elif t.startswith(("Gerekçe", "✓")):
                icinde = False
            elif icinde:
                x.append(t)
        out.append({"no": int(m.group(1)), "x": bosluk(" ".join(x)), "ham": "\n".join(blok)})
    return out


def grup_bul(soru: dict, gruplar: dict, bloklar: list) -> int | None:
    """
    Okuma ¶'si TR blok numarasidir, sadakat ¶'si hizalama grubu; ikisi
    ayni degil. Once ✗ metniyle, olmazsa ¶'nin TR blogunun basiyla aranir.
    """
    trler = {k: bosluk(g["TR"]) for k, g in gruplar.items()}
    adaylar = []
    if soru["x"]:
        adaylar.append(soru["x"].rstrip("…").strip()[:60])
    if 1 <= soru["no"] <= len(bloklar):
        adaylar.append(bosluk(bloklar[soru["no"] - 1])[:60])
    for aday in adaylar:
        if len(aday) < 12:
            continue
        for k, tr in trler.items():
            if aday in tr:
                return k
    return None


# ------------------------------------------------------------------ partiler

def partile(gruplar: dict, boy: int) -> list:
    """Grup sinirinda boler; son parti cok kucukse oncekine katilir."""
    partiler, simdiki, uzunluk = [], [], 0
    for k, g in gruplar.items():
        n = len(g["ZH"]) + len(g["TR"])
        if simdiki and uzunluk + n > boy:
            partiler.append(simdiki)
            simdiki, uzunluk = [], 0
        simdiki.append(k)
        uzunluk += n
    if simdiki:
        if partiler and uzunluk < boy * 0.3:
            partiler[-1].extend(simdiki)
        else:
            partiler.append(simdiki)
    return partiler


def hizali_metin(gruplar: dict, nolar: list) -> str:
    return "\n\n".join(f"¶{k}\nZH: {gruplar[k]['ZH']}\nTR: {gruplar[k]['TR']}" for k in nolar)


# ------------------------------------------------------------------ adimlar

class Bolum:
    def __init__(self, no: int, parti_boyu: int, yanki_ek: tuple = ()):
        self.no = no
        self.yanki_ek = tuple(yanki_ek)
        self.klasor = RAPOR / f"Ch_{no}"
        self.dosya = BOLUMLER / f"{no:04d}.md"
        self.sablon = SABLONLAR / f"Ch_{no}.md"
        self.parti_boyu = parti_boyu
        self.zincir = self.klasor / "zincir.txt"
        self.yenilenen_gecisler = set()
        self.okuma_onerisi = False  # bolum_isle acar (varsayilan); okuma_onerisi.py

    def gecis_girdisi_yaz(self, adim: str, girdi: Path, metin: str, cikti: Path):
        if adim in self.yenilenen_gecisler:
            yaz_degisirse(girdi, metin)
        else:
            yaz_defter_haric(girdi, metin, cikti)

    def yayimlandi(self) -> bool:
        """Bolum yayimlanmis mi (front matter 'date:' simdiden once). Eski bolumun
        sablonu eski terimleri tasir; bkz. sablon_blogu. LOTM_SABLON_TAM=1 kapatir."""
        if os.environ.get("LOTM_SABLON_TAM", "") not in ("", "0") or not self.dosya.exists():
            return False
        return yayim_tarihi_gecti(self.dosya.read_text(encoding="utf-8"))

    def sablon_blogu(self, etiket: str) -> str:
        if not self.sablon.exists():
            return f"<{etiket}>\n(şablon yok: {self.sablon.name})\n</{etiket}>"
        metin = self.sablon.read_text(encoding="utf-8").rstrip()
        if self.yayimlandi():
            metin = YAYIMLANMIS_NOTU + "\n\n" + terim_tablolarini_at(metin)
        else:
            metin = SABLON_USTUNLUK + "\n\n" + metin
        return f"<{etiket}>\n{metin}\n</{etiket}>"

    # -- zincir
    def zincir_izi(self):
        from once import girdi_izi
        from takvim_denetle import varsayilan_takvim_yolu

        lint = BETIKLER / "lint"
        return girdi_izi([
            self.dosya, self.sablon, lotm.KAYNAK_ZH, *lotm.KAYNAK_EN.glob("*.txt"),
            *self.dosya.parent.glob("*.md"), varsayilan_takvim_yolu(self.dosya.parent),
            lotm.SOZLUK_YOLU, lotm.SALAHIYET_YOLU, lotm.KABILIYET_YOLU, KELIMELER, LINT_KURALLARI, lint / "lint-kurallari.yml",
            Path(os.environ.get("LOTM_BICIM_TABAN") or lint / "bicim-taban.tsv"),
            Path(os.environ.get("LOTM_SAPKA_TABAN") or lint / "sapka-taban.tsv"),
            BETIKLER / "calistir.sh", BETIKLER / "capa-sozlugu.yml",
            *BETIKLER.glob("*.py"), *lint.glob("*.py"), *(BETIKLER / "harita").glob("*.py"),
        ])

    def kesin_duzelt(self) -> bool:
        """Model gecislerinden ONCE deterministik kesin duzeltmeleri (sapka,
        lint, bicim) bolume yazar: duzelt.py --bolum N --uygula --evet (yedekli).
        Boylece okuma/duzeltme/triyaj kesme, sapka ve dizgi duzeltmelerine
        sure harcamaz (24 Ara). Kapatmak: --duzelt-yok ya da LOTM_SONRA_DUZELT=0.
        Basarisizlik hatti durdurmaz; cikti 0_duzelt.txt'e yazilir."""
        self.klasor.mkdir(parents=True, exist_ok=True)
        p = subprocess.run(
            [sys.executable, str(BETIKLER / "duzelt.py"), "sapka", "lint", "bicim",
             "--bolum", str(self.no), "--uygula", "--evet"],
            capture_output=True, text=True, cwd=BETIKLER,
        )
        cikti = ANSI.sub("", p.stdout + (("\n" + p.stderr) if p.stderr.strip() else ""))
        lotm.atomik_yaz(self.klasor / "0_duzelt.txt", cikti)
        m = re.search(r"(\d+) dosya yazıldı", cikti)
        if p.returncode != 0:
            print(f"duzelt: UYARI, calismadi (cikis {p.returncode}) -> {self.klasor / '0_duzelt.txt'}")
            return False
        if m:
            say = sum(int(x) for x in re.findall(r"^\s+\w+\s+(\d+) değişiklik", cikti, re.M))
            print(f"duzelt: {say} kesin düzeltme yazıldı (yedekli) -> {self.klasor / '0_duzelt.txt'}")
        else:
            print("duzelt: kesin düzeltme yok")
        return True

    def zincir_calistir(self, zorla: bool) -> bool:
        from once import guncel_mi, iz_yaz, iz_yolu

        iz = self.zincir_izi()
        if not zorla and iz_yolu(self.zincir).exists() and guncel_mi(self.zincir, iz):
            print("zincir: önceki denetim güncel (--zincir-yeniden ile zorlanır)")
            return True
        print(f"zincir: calistir.sh bolum {self.no} ...")
        self.klasor.mkdir(parents=True, exist_ok=True)
        iz_yaz(self.zincir, {})
        p = subprocess.run(
            ["bash", str(BETIKLER / "calistir.sh"), "bolum", str(self.no)],
            capture_output=True, text=True, cwd=BETIKLER,
        )
        cikti = ANSI.sub("", p.stdout + (("\n" + p.stderr) if p.stderr.strip() else ""))
        if (p.returncode not in (0, 1) or f"[bolum cikis={p.returncode}]" not in cikti.splitlines()
                or self.zincir_izi() != iz):
            hata = self.klasor / "zincir_hata.txt"
            lotm.atomik_yaz(hata, cikti + f"\nDenetim tamamlanamadı veya girdileri değişti (çıkış {p.returncode}).\n")
            print(f"HATA: bölüm denetimi tamamlanamadı: {hata}")
            return False
        lotm.atomik_yaz(self.zincir, cikti)
        iz_yaz(self.zincir, iz)
        (self.klasor / "zincir_hata.txt").unlink(missing_ok=True)
        return True

    def zincir_ozeti(self) -> list:
        if not self.zincir.exists():
            return ["(zincir ciktisi yok)"]
        return [s.rstrip() for s in self.zincir.read_text(encoding="utf-8").splitlines()
                if DIKKAT.search(s) and not SESSIZ.search(s)]

    # -- okuma
    def okuma(self) -> list:
        girdi = self.klasor / "1_okuma_girdi.md"
        metin = (
            f"{istem('okuma')}\n\n---\n\n"
            f"{kararlar_blogu()}"
            f"{self.sablon_blogu('bolum_sablonu')}\n\n"
            f"{self.o_blogu()}"
            f"{self.durum_blogu()}"
            f"<bolum>\n{self.dosya.read_text(encoding='utf-8').rstrip()}\n</bolum>\n"
        )
        cikti = self.klasor / "1_okuma_cikti.md"
        self.gecis_girdisi_yaz("okuma", girdi, metin, cikti)
        return [(girdi, cikti)]

    def o_blogu(self) -> str:
        """o_denetle.py'nin bulgulari okuma gecisine: betik yalniz yer gosterir,
        duzeltmeyi (ya da atlamayi) model verir. Bulgu yoksa ya da hizalama
        kurulamazsa bos dize; okuma onsuz da calisir."""
        try:
            import o_denetle
            bulgular = o_denetle.bulgular(self.no)
        except Exception:  # hizalama yok / ZH yok: yardimci adim, hat durmasin
            return ""
        if not bulgular:
            return ""
        satirlar = [f"- hizalama ¶{p}: {parca}" for p, parca in bulgular]
        return ("<o_bulgulari>\n"
                "Betik (o_denetle.py): Çincede 那 olmayan yerde \"o + sözcük\". ¶ numarası\n"
                "hizalama grubudur, okuma ¶'si değil; yeri parçadan bulun. \"o\" İngilizce\n"
                "\"the\" gibi tanımlık olarak kullanılmışsa `1.9 tanımlık o` adıyla düzeltme\n"
                "önerin (çoğu zaman \"o\" düşer); gerçekten geri gösteriyorsa yazmayın.\n"
                + "\n".join(satirlar) + "\n</o_bulgulari>\n\n")

    def durum_blogu(self) -> str:
        """Cevirmenin DURUM NOTU'su (cevir.py) okumaya: kendi bildirdigi gotik
        harcama, etiketler ve yeni tik. Elle cevrilmis bolumde dosya yoktur."""
        yol = CEVIRI / f"Ch_{self.no}" / "durum_notu.md"
        if not yol.exists() or not yol.read_text(encoding="utf-8").strip():
            return ""
        return ("<cevirmen_durum_notu>\n"
                "Çevirmenin kendi raporu, kanıt değil. Kullanımı: (1) \"harcanan gotik\n"
                "sözcükler\" listesini metinle karşılaştırın; listede olmayan ya da\n"
                "bütçeyi (gerçek doruk başına 3–5) aşan gotik sözcükler okuma 1.x bulgusudur.\n"
                "(2) \"Yeni tik\" satırındaki kalıbı bölümün geri kalanında arayın; başka\n"
                "yerlerde de varsa her birini ayrı bulgu olarak verin. (3) Etiket sayısı\n"
                "metindeki [BELİRSİZ]/[ÖNERİ] sayısıyla uyuşmuyorsa bunu Bilgi olarak yazın.\n"
                + yol.read_text(encoding="utf-8").strip() + "\n</cevirmen_durum_notu>\n\n")

    # -- koku (ceviri kokusu; istege bagli)
    def koku(self) -> list:
        """Yalniz Turkce bolum: sablon, defter ve kaynak verilmez, okur gibi okusun."""
        girdi, cikti = self.klasor / "1d_koku_girdi.md", self.klasor / "1d_koku_cikti.md"
        govde = front_matter_ayir(self.dosya.read_text(encoding="utf-8")).strip()
        if cikti.exists() and not koku.gecerli(cikti.read_text(encoding="utf-8")):
            cikti.unlink()  # bicimsiz cevap: yeniden kosulsun
        yaz_degisirse(girdi, f"{istem('koku')}\n\n---\n\n<bolum>\n{govde}\n</bolum>\n")
        return [(girdi, cikti)]

    def koku_cila(self, ham: Path) -> Path:
        """Onerilerin son okumasi (koku_cila.py): yayimlanmis bolum taramasindaki adimin aynisi."""
        import koku_cila
        return koku_cila.sonra_cilala(self.no, ham, self.klasor)

    # -- donem (istege bagli)
    def donem(self) -> list:
        """Donem uyumu gecisi: bolum + sablon + betik adaylari (donem_denetle.py)."""
        import donem_denetle
        girdi = self.klasor / "1b_donem_girdi.md"
        metin = self.dosya.read_text(encoding="utf-8")
        self.gecis_girdisi_yaz("donem", girdi, (
            f"{istem('donem')}\n\n---\n\n"
            f"{kararlar_blogu()}"
            f"{self.sablon_blogu('bolum_sablonu')}\n\n"
            f"{ses_blogu(self.no, metin)}\n\n"
            f"{donem_denetle.blok(self.no, metin)}\n\n"
            f"<bolum>\n{metin.rstrip()}\n</bolum>\n"), self.klasor / "1b_donem_cikti.md")
        return [(girdi, self.klasor / "1b_donem_cikti.md")]

    # -- ses_ayari (kendi kendini kapilayan sicil ayari: donem tabani + gotik doruklar)
    def ses_ayari(self) -> tuple:
        """Taban adaylarini 1c_ses_taban.md'ye, harcanmamis gotik doruk varsa
        1c_ses_doruk_girdi.md'yi kurar. Ihtiyac yoksa ciftler bos (0 model cagrisi)."""
        import ses_ayari as SA
        metin = self.dosya.read_text(encoding="utf-8")
        sablon = self.sablon.read_text(encoding="utf-8") if self.sablon.exists() else ""
        secilen, taban_not = SA.taban(self.no, metin, sablon, SA.HEDEF)
        taban_dosya = self.klasor / "1c_ses_taban.md"
        if secilen:
            satirlar = [f"Dönem tabanı ({taban_not}):", ""]
            for s in secilen:
                satirlar += [
                    f"- ¶{s['p']} `ses_ayari dönem tabanı {s['cagdas']}→{s['donem']}` "
                    f"(anlatı; «{s['sozcuk']}» → «{s['yeni_sozcuk']}»)",
                    f"  ✗ {tek_satir(s['eski'])}",
                    f"  ✓ {tek_satir(s['yeni'])}",
                ]
            yaz_degisirse(taban_dosya, "\n".join(satirlar) + "\n")
        else:
            taban_dosya.unlink(missing_ok=True)

        girdi = self.klasor / "1c_ses_doruk_girdi.md"
        cikti = self.klasor / "1c_ses_doruk_cikti.md"
        if not sablon:
            girdi_metni, doruk_not = None, "şablon yok"
        elif not SA.ISTEM.exists():
            girdi_metni, doruk_not = None, "doruk istemi yok"
        else:
            girdi_metni, doruk_not = SA.doruk_girdisi(self.no, sablon)
        if girdi_metni:
            self.gecis_girdisi_yaz("ses_ayari", girdi, girdi_metni, cikti)
            ciftler = [(girdi, cikti)]
        else:
            girdi.unlink(missing_ok=True)
            cikti.unlink(missing_ok=True)
            cikti.with_name(cikti.name + ".motor").unlink(missing_ok=True)
            motorlar.ayar_yolu(cikti).unlink(missing_ok=True)
            ciftler = []
        return ciftler, f"taban: {taban_not}; doruk: {doruk_not}"

    # -- sadakat
    def sadakat(self, okuma_dosyalari: list[Path], koku_cikti: Path | None = None) -> tuple:
        sys.path.insert(0, str(BETIKLER / "harita"))
        from gruplar import gruplar as _gruplar  # bolum.py'nin ¶ duzeni

        gruplar = _gruplar(self.no, "tr")
        if not gruplar:
            raise SystemExit(f"sadakat: {self.no}. bolum hizalanamadi (ZH ya da TR yok)")
        sorular = [s for p in okuma_dosyalari
                   for s in sadakat_sorulari(p.read_text(encoding="utf-8"))] if okuma_dosyalari else None
        bloklar = tr_bloklari(self.dosya.read_text(encoding="utf-8"))
        yerli, yersiz = {}, []
        for s in sorular or []:
            k = grup_bul(s, gruplar, bloklar)
            if k is None:
                yersiz.append(s)
            else:
                yerli.setdefault(k, []).append(s)

        oneriler, oneri_yeri = [], {}
        if self.okuma_onerisi and (okuma_dosyalari or koku_cikti):
            oneriler = okuma_onerisi.oneriler(okuma_dosyalari, self.dosya.read_text(encoding="utf-8"), self.no,
                                              koku_cikti)
            oneri_yeri = {o["id"]: grup_bul(o, gruplar, bloklar) for o in oneriler}

        partiler = partile(gruplar, self.parti_boyu)
        yanki_blok = yanki_blogu(self.no, self.yanki_ek)
        ciftler = []
        for i, nolar in enumerate(partiler, 1):
            parcalar = [istem("sadakat")
                        + (f"\n\n{(ISTEMLER / okuma_onerisi.SADAKAT_EKI).read_text(encoding='utf-8').rstrip()}"
                           if oneriler else ""), "---", f"Parti {i}/{len(partiler)}: ¶{nolar[0]}–¶{nolar[-1]}",
                        f"<aligned>\n{hizali_metin(gruplar, nolar)}\n</aligned>",
                        self.sablon_blogu("chapter_template")]
            if kararlar_blogu():
                parcalar.append(kararlar_blogu().rstrip())
            if yanki_blok:
                parcalar.append(yanki_blok)
            ses = ses_blogu(self.no, " ".join(gruplar[k]["TR"] for k in nolar))
            if ses:
                parcalar.append(ses)
            if sorular is None:
                parcalar.append("<okuma_bulgulari>\n(okuma geçişi henüz yapılmadı)\n</okuma_bulgulari>")
            else:
                satirlar = [f"(okuma ¶{s['no']} → hizalama ¶{k})\n{s['ham']}"
                            for k in nolar for s in yerli.get(k, [])]
                if yersiz:
                    satirlar.append(
                        "Yeri bulunamayanlar: yalnızca cümle bu partideyse cevaplayın.\n"
                        + "\n\n".join(s["ham"] for s in yersiz))
                parcalar.append("<okuma_bulgulari>\n"
                                + ("\n\n".join(satirlar) or "Bu partide SADAKAT? yok.")
                                + "\n</okuma_bulgulari>")
            if oneriler:
                parcalar.append(okuma_onerisi.blok(
                    [okuma_onerisi.satir(o, k) for k in nolar for o in oneriler if oneri_yeri[o["id"]] == k]
                    + [okuma_onerisi.satir(o) for o in oneriler if oneri_yeri[o["id"]] is None]))
            girdi = self.klasor / f"2_sadakat_girdi_{i:02d}.md"
            cikti = self.klasor / f"2_sadakat_cikti_{i:02d}.md"
            self.gecis_girdisi_yaz("sadakat", girdi, "\n\n".join(parcalar) + "\n", cikti)
            ciftler.append((girdi, cikti))
        # Parti sayisi azaldiysa artakalan eski girdi ve ciktilar birlestirmeye sizmasin.
        gecerli_girdi = {g for g, _ in ciftler}
        for eski in self.klasor.glob("2_sadakat_girdi_*.md"):
            if eski not in gecerli_girdi:
                eski.unlink()
        for eski in self.klasor.glob("2_sadakat_cikti_*.md"):
            m = re.match(r"2_sadakat_cikti_(\d+)(?:\.[a-z]+)?\.md$", eski.name)
            if m and int(m.group(1)) > len(partiler):
                eski.unlink()
                eski.with_name(eski.name + ".motor").unlink(missing_ok=True)
                motorlar.ayar_yolu(eski).unlink(missing_ok=True)
        not_ = None
        if sorular is not None:
            not_ = f"{len(sorular)} SADAKAT? ({len(yersiz)} tanesinin yeri bulunamadi)"
        if oneriler:
            not_ = (not_ + "; " if not_ else "") + f"{len(oneriler)} okuma onerisi tartildi"
        if yanki_blok:
            n = yanki.giris_sayisi(yanki_blok)
            not_ = (not_ + "; " if not_ else "") + f"{n} yanki girisi"
        return ciftler, not_

    # -- duzeltme
    def duzeltme(self) -> list:
        girdi = self.klasor / "3_duzeltme_girdi.md"
        metin = f"{istem('duzeltme')}\n\n---\n\n{self.dosya.read_text(encoding='utf-8').rstrip()}\n"
        yaz_degisirse(girdi, metin)
        return [(girdi, self.klasor / "3_duzeltme_cikti.md")]

    def duzeltme_farki(self) -> str | None:
        """Duzeltme ciktisindaki tam metni bolumle karsilastirir -> 3_duzeltme_fark.diff."""
        cikti = self.klasor / "3_duzeltme_cikti.md"
        fark = self.klasor / "3_duzeltme_fark.diff"
        if durum(self.klasor / "3_duzeltme_girdi.md", cikti) != "TAMAM":
            fark.unlink(missing_ok=True)
            return None
        yeni = duzeltilmis_bolum(cikti.read_text(encoding="utf-8"))
        if yeni is None:
            fark.unlink(missing_ok=True)
            return "HATA: düzeltilmiş metin çıktıda bulunamadı"
        n = fark_yaz(self.dosya.read_text(encoding="utf-8"), yeni,
                     fark, self.dosya.name)
        return f"{n} paragraf degisti -> 3_duzeltme_fark.diff" if n else "metin degismedi"

    # -- birlestir
    def birlestir(self, sadakat_ciktilari: list[Path] | None = None,
                  okuma_dosyalari: list[Path] | None = None, *, donem=True, ses_ayari=True,
                  koku_cikti: Path | None = None) -> list:
        """Butun gecislerin bulgulari tek listeye: KESIN / KARAR / SABLON / ELE + bilgi."""
        k = self.klasor

        def oku(ad):
            p = k / ad
            return p.read_text(encoding="utf-8").strip() if p.exists() else "(yok)"

        def motoru(p):
            return cikti_motoru(p, "") or motorlar.etiket_oku(p)

        if sadakat_ciktilari is not None:
            sadakat_dosyalari = [p for p in sadakat_ciktilari if p.exists()]
        else:
            sadakat_dosyalari = sorted(k.glob("2_sadakat_cikti_*.md"))
        motorlar_set = {motoru(p) for p in sadakat_dosyalari}
        sadakat = "\n\n".join(f"<!-- {p.name} · motor: {motoru(p)} -->\n{p.read_text(encoding='utf-8').strip()}"
                              for p in sadakat_dosyalari) or "(yok)"
        if len(motorlar_set) > 1:
            sadakat = (
                "ÇİFT SADAKAT: aynı partiler iki ayrı model tarafından, birbirinden habersiz "
                f"okundu ({', '.join(sorted(motorlar_set))}; her bloğun başındaki `motor:` etiketi). "
                "Her sadakat bulgusuna `sadakat_motor` alanı ekle: aynı yer ve aynı sorun için "
                "ikisi de bulgu verdiyse tek maddede birleştir ve iki motoru da yaz "
                f'(`"sadakat_motor": {json.dumps(sorted(motorlar_set))}`); biri verdiyse yalnız onu. Aynı yerde '
                "farklı sorunlar ayrı maddedir. `yeni` için iki öneri farklıysa birini harfi "
                "harfine al, ötekini `neden`'e yaz. Bu modda sadakat kaynaklı madde KESIN "
                + ("olamaz; KARAR ya da ELE olur.\n\n" if ELE_ACIK else "olamaz, KARAR'dır.\n\n") + sadakat)
        if okuma_dosyalari is None:
            okuma_dosyalari = [k / "1_okuma_cikti.md"]
        if len(okuma_dosyalari) > 1:
            okuma = (
                "ÇİFT OKUMA: bölüm iki ayrı model tarafından, birbirinden habersiz okundu ("
                + ", ".join(motoru(p) or motorlar.etiket_oku(p) for p in okuma_dosyalari)
                + "; her bloğun başındaki `motor:` etiketi). Her okuma bulgusuna `okuma_motor` alanı "
                "ekle: aynı yer ve aynı sorun için ikisi de bulgu verdiyse tek maddede birleştir ve iki "
                f'motoru da yaz (`"okuma_motor": {json.dumps(sorted({motoru(p) for p in okuma_dosyalari}))}`); biri verdiyse yalnız onu. '
                "`yeni` için iki öneri farklıysa birini harfi harfine al, ötekini `neden`'e yaz. "
                "Okuma maddelerinin KESIN/KARAR ayrımı değişmez.\n\n"
                + "\n\n".join(f"<!-- {p.name} · motor: {motoru(p) or motorlar.etiket_oku(p)} -->\n"
                                f"{p.read_text(encoding='utf-8').strip()}" for p in okuma_dosyalari))
        else:
            okuma = oku(okuma_dosyalari[0].name) if okuma_dosyalari else "(yok)"
        duz = oku("3_duzeltme_cikti.md")
        # Tam metin tekrar verilmez: cerceveli (1) blogundan sonra gelen (2) basligindan itibaren al.
        cerceve = re.search(r"```(?:markdown|md)?\n---\n.*?\n```", duz, re.S)
        arama_bas = cerceve.end() if cerceve else 0
        m2 = re.search(r"(?:^|\n)[ \t]*(?:#{1,4}[ \t]+)?\*{0,2}\(2\)", duz[arama_bas:])
        dokum = duz[arama_bas + m2.start():].lstrip() if m2 else duz
        oneriler = (okuma_onerisi.oneriler([p for p in okuma_dosyalari if p.exists()],
                                           self.dosya.read_text(encoding="utf-8"), self.no, koku_cikti)
                    if self.okuma_onerisi else [])
        metin = (
            f"{istem('birlestir')}\n\n---\n\n"
            + (f"{(ISTEMLER / okuma_onerisi.BIRLESTIR_EKI).read_text(encoding='utf-8').rstrip()}\n\n---\n\n"
               if oneriler else "")
            + (f"{(ISTEMLER / ELE_ISTEM).read_text(encoding='utf-8').rstrip()}\n\n---\n\n"
               f"{ele_emsal_blogu(self.no)}" if ELE_ACIK else "")
            + f"{kararlar_blogu()}"
            f"{self.sablon_blogu('bolum_sablonu')}\n\n"
            f"<bolum>\n{self.dosya.read_text(encoding='utf-8').rstrip()}\n</bolum>\n\n"
            f"<okuma>\n{okuma}\n</okuma>\n\n"
            + (okuma_onerisi.blok([okuma_onerisi.satir(o) for o in oneriler]) + "\n\n" if oneriler else "")
            + f"<sadakat>\n{sadakat}\n</sadakat>\n\n"
            f"<duzeltme_fark>\n{oku('3_duzeltme_fark.diff')}\n</duzeltme_fark>\n\n"
            f"<duzeltme_dokum>\n{dokum}\n</duzeltme_dokum>\n\n"
            f"<triyaj>\n{oku('4_triyaj_cikti.md')}\n</triyaj>\n"
        )
        if koku_cikti is not None and koku_cikti.exists():
            metin += (
                "\n<koku>\n"
                "Çeviri kokusu geçişi: bölümü kaynaksız, yalnız Türkçe okuyan editörün bulguları "
                "(✗ / ✓ / G: gerekçe / P: 3 en ağır). Üslup bulgularıdır: deftere açıkça uymadıkça KARAR, "
                f"`kaynak` [\"koku\"], `kural` `{koku.KURAL}`. Okumayla aynı yeri aynı biçimde düzeltiyorsa tek "
                "madde olur, `kaynak` [\"okuma\", \"koku\"]. `<okuma_onerileri>`'nde `koku` kurallı olanların "
                "sadakat hükmü de geçerlidir: ORTAK ve AYKIRI okuma maddelerindeki gibi işlenir, yalnız "
                "`kaynak`'ta `okuma` yerine `koku` yazılır.\n\n"
                f"{koku_cikti.read_text(encoding='utf-8').strip()}\n</koku>\n")
        if donem and (k / "1b_donem_cikti.md").exists():
            metin += (
                "\n<donem>\n"
                "Dönem uyumu geçişi (çağdaş sözcükler). Bulguları okuma üslup bulguları gibidir: "
                "deftere açıkça uymadıkça KARAR, `kaynak` [\"donem\"], `kural` "
                "`dönem D.N <sözcük>` (örnek: `dönem D.1 detay`, `dönem D.2 falan`; ek yok, "
                "sözcüğün yalın hâli). Aynı cümleye başka bir geçiş de dokunuyorsa ALANLAR'daki gibi ayrı madde yazılır. "
                "ŞÜPHELİ, DÖNEM? ve (3) Bırakılan adaylar satırları `bilgi`'ye tek satır.\n\n"
                f"{oku('1b_donem_cikti.md')}\n</donem>\n")
        taban_dosya, doruk_dosya = k / "1c_ses_taban.md", k / "1c_ses_doruk_cikti.md"
        if ses_ayari and (taban_dosya.exists() or doruk_dosya.exists()):
            sa_parca = []
            if taban_dosya.exists():
                sa_parca.append(oku("1c_ses_taban.md"))
            if doruk_dosya.exists():
                sa_parca.append("Gotik doruk önerileri:\n" + oku("1c_ses_doruk_cikti.md"))
            metin += (
                "\n<ses_ayari>\n"
                "Sicil ayarı (dönem tabanı + gotik doruklar). Bulguları okuma/dönem üslup bulguları gibidir: "
                "deftere açıkça uymadıkça KARAR, `kaynak` [\"ses_ayari\"], `kural` "
                "`ses_ayari dönem tabanı <çağdaş>→<dönem>` ya da `ses_ayari gotik doruk ¶A–¶B`. "
                "Aynı cümleye başka bir geçiş (okuma, dönem, sadakat) de dokunuyorsa çakışmayı çöz ya da "
                "ALANLAR'daki gibi ayrı madde yaz. Uyumsuzluk ve bilgi notları `bilgi`'ye tek satır.\n\n"
                + "\n\n".join(sa_parca) + "\n</ses_ayari>\n")
        girdi = k / "5_birlestir_girdi.md"
        yaz_degisirse(girdi, metin)
        return [(girdi, k / "5_birlestir_cikti.md")]

    # -- sablonun yeni terimleri
    def yeni_terimler(self) -> list:
        """
        Sablonun A.2 satirlari (yeni karar) arasindan: Turkcesi bolumde gecen,
        ne Turkcesi ne Ingilizcesi sozlukte/words.md'de olanlar. Bunlar veriye
        girmezse bir sonraki sablon ayni karari yeniden verir.
        """
        if not self.sablon.exists():
            return []
        import sablon_denetle as SD
        kay = SD.yukle(self.no)
        bolum = SD.tr_kucult(self.dosya.read_text(encoding="utf-8"))
        # Sozluk alanlarinin hepsi terim dizinine girmiyor (Mertebe merdiveninin
        # 'bolgesel' adlari gibi); karar verilmis her bicim ham metinde de aranir.
        veri = [m for ad, m in kay._metin_kucuk.items() if "words" in str(ad) or "sozluk" in str(ad)]
        out, gorulen = [], set()
        for st in SD.sablon_satirlari(self.sablon.read_text(encoding="utf-8")):
            if st.bolum != "A.2" or not st.tr or not st.en:
                continue
            trler = [SD.tr_norm(t) for t in st.tr if SD.tr_norm(t) not in ("", "aynen")]
            if not trler or any(t in kay.tr_dizin for t in trler):
                continue
            if any(t in m for t in trler for m in veri):
                continue
            if any(SD.en_norm(e) in kay.en_dizin for e in st.en):
                continue
            # Gecme denetimi govdeyle: ekli bicimler de sayilsin (Levha -> Levhası).
            if not any(re.search(r"(?<!\w)" + re.escape(t[:max(4, len(t) - 2)]), bolum) for t in trler):
                continue
            tr = re.sub(r"\s*\[[^\]]*\]", "", st.tr[0]).strip()
            # Ozel adlar: A.2'deki kucuk harfli sozcuk tercihleri (fikir, yontem)
            # bolume ozgu uslup kararidir, veriye tasinmaz.
            if not tr[:1].isupper():
                continue
            if tr.lower() in gorulen:
                continue
            gorulen.add(tr.lower())
            out.append({"tr": tr, "en": st.en[0], "gecici": SD.gecici_mi(st), "tereddut": st.tereddut})
        return out

    def yeniden_dagitma_engeli(self) -> str | None:
        """Inceleme yeniden kurulursa bir karar ya da uygulanmis duzeltme kaybolur mu?"""
        inceleme = self.klasor / "5_inceleme.md"
        if not inceleme.exists() or not (self.klasor / "5_birlestir_cikti.md").exists():
            return "yeniden dağıtılacak inceleme yok"
        if (self.klasor / KARARLAR_ISLENDI).exists():
            return "kararlar zaten işlenmiş"
        metin = inceleme.read_text(encoding="utf-8")
        if uygulanan_oku(metin):
            return "bölüme yazılmış düzeltmeler var"
        if any(s["kabul"] or s["ret"] or s["hep"] for s in inceleme_oku(metin)) or terimler_oku(metin):
            return "incelemede işaretli madde var"
        return None

    # -- son adim: uygula
    def son_adim(self, kuru: bool, kesin_yok: bool = False, *, anlik: bytes | None = None,
                 soru_hedefi: int | None = None) -> str:
        import json
        cikti = self.klasor / "5_birlestir_cikti.md"
        try:
            veri = json_ayikla(cikti.read_text(encoding="utf-8"))
            birlestirme_dogrula(veri)
        except (ValueError, KeyError) as e:
            return f"HATA: 5_birlestir_cikti.md JSON olarak okunamadi ({e})"
        if anlik is None:
            anlik = self.dosya.read_bytes()
        asil = anlik.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        duzeltme = self.klasor / "3_duzeltme_cikti.md"
        ham_duzeltme = duzeltme.read_text(encoding="utf-8") if duzeltme.is_file() else ""
        kanit = duzeltilmis_bolum(ham_duzeltme)
        supheli = {int(no) for no in re.findall(r"^\s*(?:[-*] +)?¶(\d+)\b[^\n]*ŞÜPHELİ", ham_duzeltme, re.M)}
        for d in veri["duzeltmeler"]:
            d.pop("otomatik", None)
            if d["sinif"] == "KESIN" and (
                    not kanit or not kesin_duzeltme_kaniti(d, asil, kanit, supheli)):
                d["sinif"] = "KARAR"
                d["neden"] = (d.get("neden", "") + " [otomatik dizgi düzeltmesi doğrulanamadı]").strip()
            if d["sinif"] == "ELE" and (engel := ele_engeli(d)):
                d["sinif"] = "KARAR"
                if engel != "LOTM_ELE=0":
                    d["neden"] = (d.get("neden", "") + f" [elenmedi: {engel}]").strip()
        yayimli = self.yayimlandi()
        if yayimli:
            # Eski sablona geri bildirim: o sablon bir daha kullanilmaz.
            atilan = [d for d in veri.get("duzeltmeler", []) if d.get("sinif") == "SABLON"]
            veri["duzeltmeler"] = [d for d in veri.get("duzeltmeler", []) if d.get("sinif") != "SABLON"]
            if atilan:
                veri.setdefault("bilgi", []).append(
                    {"p": None, "not": f"yayımlanmış bölüm: {len(atilan)} şablon geri bildirimi gösterilmedi"})
        for d in veri.get("duzeltmeler", []):
            if otomatige_uygun(d):
                d["sinif"], d["otomatik"] = "KESIN", True
        hedef = SORU_HEDEFI if soru_hedefi is None else soru_hedefi
        if hedef > 0 and not kesin_yok:
            import varsayilan
            duz = [alanlari_tamamla(d) for d in veri.get("duzeltmeler", [])]
            # Hattan sonra elle ya da lintle zaten yapilmis degisiklik sorulmaz.
            yapilmis = [d for d in duz if degistir(front_matter_ayir(asil), d["eski"], d["yeni"])[1] == "uygulanmis"
                        and d["eski"] not in asil]
            for d in yapilmis:
                veri.setdefault("bilgi", []).append(
                    {"p": d.get("p"), "not": f"metinde zaten yapılmış: {d.get('kural', '')} «{tek_satir(d['yeni'])}»"})
            duz = veri["duzeltmeler"] = [d for d in duz if d not in yapilmis]
            for i in varsayilan.sec(front_matter_ayir(asil), duz, hedef):
                duz[i].update(sinif="KESIN", varsayilan=True)
        yeni, uygulanan, karar = uygula(asil, veri.get("duzeltmeler", []), kesin_yok=kesin_yok)
        for d in karar:  # boyut/sayi yuzunden uygulanamadiysa yine elle sorulur
            d.pop("otomatik", None)
            d.pop("varsayilan", None)
        inceleme = self.klasor / (INCELEME_ONIZLEME if kuru else "5_inceleme.md")
        try:
            # Yayimlanmis bolumde sablonun A.2'si eski olabilir: veriye eklenecek terim onerilmez.
            terimler = [] if yayimli else self.yeni_terimler()
        except Exception as e:  # terim listesi yardimci; hat onun yuzunden durmasin
            terimler = []
            veri.setdefault("bilgi", []).append({"p": None, "not": f"yeni terim listesi kurulamadı: {e}"})
        metin = inceleme_yaz(self.no, uygulanan, karar, veri.get("bilgi", []),
                             kuru, terimler, onizleme=kuru)
        if kuru:
            lotm.atomik_yaz(inceleme, metin)
            elenen = sum(d.get("sinif") == "ELE" for d in karar)
            return f"kuru: {len(uygulanan)} uygulanirdi, {len(karar) - elenen} karar, {elenen} elenen -> {inceleme.name}"
        metin = inceleme_katmanla(metin)
        raporlar = {inceleme: metin,
                    self.klasor / "5_uygulanan.diff": fark_metni(asil, yeni, self.dosya.name),
                    self.klasor / UYGULANDI: json.dumps(
                        {"zaman": time.strftime("%Y-%m-%d %H:%M"), "uygulanan": len(uygulanan),
                         "karar": sum(d.get("sinif") != "ELE" for d in karar),
                         "elenen": sum(d.get("sinif") == "ELE" for d in karar)}, ensure_ascii=False)}
        try:
            otomatik_yaz(inceleme, self.dosya.parent, {self.dosya: anlik},
                         {self.dosya: yeni} if uygulanan else {}, raporlar,
                         etiket=f"sonra-Ch_{self.no}")
        except (OSError, ValueError) as e:
            return f"HATA: {e}"
        elenen = sum(d.get("sinif") == "ELE" for d in karar)
        sorulmayan = sum(bool(d.get("varsayilan")) for d in uygulanan)
        return (f"{len(uygulanan) - sorulmayan} kesin duzeltme"
                + (f" ve {sorulmayan} varsayılan kabul" if sorulmayan else "") + f" uygulandi, {len(karar) - elenen} karar bekliyor"
                + (f", {elenen} elendi" if elenen else "") + " -> 5_inceleme.md")

    def son_bakis(self, anlik: bytes) -> str:
        """Uygulananlari ve metni bir kez daha okur (son_bakis.py). `anlik`: son adimdan onceki bolum."""
        import json

        import son_bakis
        inceleme = self.klasor / "5_inceleme.md"
        simdi, eski_inc = self.dosya.read_bytes(), inceleme.read_text(encoding="utf-8")
        metin = simdi.decode("utf-8")
        yeni, yeni_inc, gunluk = son_bakis.bolum(self.no, metin, eski_inc)
        if gunluk is None:
            return "son bakış: madde yok"
        if inceleme.read_text(encoding="utf-8") != eski_inc:
            raise ValueError("inceleme son bakış sırasında değişti")
        otomatik_yaz(inceleme, self.dosya.parent, {self.dosya: simdi}, {self.dosya: yeni} if yeni != metin else {},
                     {inceleme: yeni_inc, self.klasor / son_bakis.CIKTI: json.dumps(gunluk, ensure_ascii=False, indent=1),
                      self.klasor / "5_uygulanan.diff": fark_metni(anlik.decode("utf-8"), yeni, self.dosya.name)},
                     etiket=f"son-bakis-Ch_{self.no}")
        return son_bakis.ozet(gunluk)

    def kararlari_isle(self, kuru: bool) -> str:
        """5_inceleme.md'de isaretlenenleri uygular; 'hep' olanlari karar defterine yazar."""
        inceleme = self.klasor / "5_inceleme.md"
        if not inceleme.exists():
            return "YOK: 5_inceleme.md (once hattin sonuna kadar calistirin)"
        try:
            with karar_yazimi(inceleme, kuru) as yazim:
                return self._kararlari_isle(kuru, yazim)
        except (OSError, ValueError, KeyError) as e:
            return f"HATA: {e}"

    def _kararlari_isle(self, kuru, yazim) -> str:
        inc_metin = yazim.metin
        secimler = inceleme_oku(inc_metin)
        anlik = self.dosya.read_bytes()
        asil = anlik.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        metin = asil
        uygulanan, bulunamayan, celiskili, defter = [], [], [], []
        maddeler = []
        # Otomatik/kesin uygulananlardan geri alinanlar: ✓ metinde tek ise ✗'ye doner.
        geri_alinan, geri_yok = [], []
        onceki = uygulanan_oku(inc_metin)
        for u in onceki:
            if not u["geri"]:
                continue
            anahtar = madde_anahtari(self.no, u, geri=True)
            if anahtar in yazim.uygulanan:
                continue
            metin, durum = degistir(metin, u["yeni"], u["eski"])
            if durum == "uygulandi":
                geri_alinan.append(u["i"])
                maddeler.append(anahtar)
            elif durum == "bulunamadi" or not u["yeni"]:
                geri_yok.append(u["i"])
        # Otomatik aileler istatistikte izlensin: geri alinmayan kabul, alinan ret.
        # (Kesinler sayilmaz: oranlari incelemeden gecmis maddelerin olsun.)
        oto_secim = otomatik_secimler(inc_metin)
        for s in secimler:
            if s["kabul"] and s["ret"]:
                celiskili.append(s["k"])
                continue
            if s["kabul"]:
                anahtar = madde_anahtari(self.no, s)
                if anahtar not in yazim.uygulanan:
                    metin, durum = degistir(metin, s["eski"], s["yeni"])
                    if durum == "uygulandi":
                        uygulanan.append(s["k"])
                        maddeler.append(anahtar)
                    elif durum == "bulunamadi":
                        bulunamayan.append(s["k"])
            # Elle verilen donem reddi 'hep' olmadan da deftere gider (12 Kas; toplu ret gitmez): donem kurali sozcuge
            # ozgudur ("dönem D.1 içerik"), defter ozeti ret'i "ayni sozcuk degisikligini
            # onerme" diye verir; yoksa her yeniden kosuda ayni karsilik yine sorulur.
            donem_ret = s["ret"] and not s.get("toplu") and s["kural"].startswith("dönem ")
            if (s["hep"] and (s["kabul"] or s["ret"])) or donem_ret:
                hukum = "kabul" if s["kabul"] else "ret"
                defter.append(f"- {hukum} · {s['kural']} — örnek: «{tek_satir(s['eski'])}» → "
                              f"«{tek_satir(s['yeni'])}» ({self.no}. bölüm ¶{s['p']})")
        terimler = terimler_oku(inc_metin)
        eklenen_terim = len(terimler)
        if bulunamayan or celiskili or geri_yok:
            liste = [*(f"K{k} bulunamadı" for k in bulunamayan),
                     ("çelişkili (kabul+ret): " + ", ".join(f"K{k}" for k in celiskili)
                      if celiskili else ""),
                     *(f"U{i} geri alınamadı" for i in geri_yok)]
            return "HATA: 0 karar uygulandi; " + ", ".join(filter(None, liste))
        if not kuru:
            try:
                kelimeler = lotm.dosya_anlik(KELIMELER) if terimler else None
                yazim.yaz(self.dosya.parent, {self.dosya: anlik},
                          {self.dosya: metin} if metin != asil else {}, {self.dosya: maddeler},
                          etiket=f"sonra-kararlar-Ch_{self.no}",
                          ek_yedek={KELIMELER.name: kelimeler} if kelimeler is not None else {})
            except OSError as e:
                return f"HATA: {e}"
            istatistik_kaydet(ISTATISTIK, self.no, secimler + oto_secim)
            motor_kaydet(MOTOR_IST, self.no, secimler)
            eklenen_terim = kelimelere_ekle(KELIMELER, terimler, self.no) if terimler else 0
            if defter:
                # Ayni karar (hukum, eski, yeni) zaten defterdeyse yeniden yazilmaz:
                # --kararlar'in ikinci kez kosulmasi defterde cift satir birakiyordu.
                eski_defter = KARARLAR.read_text(encoding="utf-8") if KARARLAR.exists() else ""
                var = {(m.group(1), m.group(3), m.group(4)) for m in
                       map(DEFTER_SATIRI.match, eski_defter.splitlines()) if m}
                defter = [d for d in defter if not ((m := DEFTER_SATIRI.match(d))
                                                    and (m.group(1), m.group(3), m.group(4)) in var)]
            if defter:
                KARARLAR.parent.mkdir(parents=True, exist_ok=True)
                bas = "" if KARARLAR.exists() else (
                    "# Karar defteri\n\nsonra.py'nin inceleme adımında 'hep' denen kararlar. "
                    "Her geçişe verilir; elle düzenlenebilir.\n\n")
                with KARARLAR.open("a", encoding="utf-8") as f:
                    f.write(bas + "\n".join(defter) + "\n")
        if not kuru:
            import json
            lotm.atomik_yaz(self.klasor / KARARLAR_ISLENDI, json.dumps(
                {"zaman": time.strftime("%Y-%m-%d %H:%M"), "uygulanan": len(uygulanan),
                 "defter": len(defter), "bulunamayan": bulunamayan, "celiskili": celiskili,
                 "geri_alinan": geri_alinan, "geri_alinamayan": geri_yok}, ensure_ascii=False))
        sonuc = (f"{len(uygulanan)} karar uygulandi, {len(defter)} kalici karar deftere yazildi, "
                 f"{eklenen_terim} terim words.md'ye eklendi"
                 + (f", {len(geri_alinan)} uygulanan geri alindi" if geri_alinan else ""))
        return ("kuru: " if kuru else "") + sonuc

    # -- triyaj
    def triyaj(self) -> list:
        girdi = self.klasor / "4_triyaj_girdi.md"
        zincir = self.zincir.read_text(encoding="utf-8") if self.zincir.exists() else "(yok)"
        metin = (
            f"{istem('triyaj')}\n\n---\n\n"
            f"Not: aşağıdaki çıktı tam zincir (hepsi) değil, `./calistir.sh bolum {self.no}` "
            f"zinciridir. Üzerinde çalışılan bölüm {self.no}. Haftalık "
            f"girdiler (`<uygulanan_duzeltmeler>`, `<bilinen>`, `<tikler>`, testler) bu kipte "
            f"verilmez: eksik oldukları raporlanmaz, Uygulananlar ve Tikler bölümleri atlanır.\n\n"
            f"<calistir_ciktisi>\n{zincir.rstrip()}\n</calistir_ciktisi>\n"
        )
        yaz_degisirse(girdi, metin)
        return [(girdi, self.klasor / "4_triyaj_cikti.md")]


# ------------------------------------------------------------------ otomatik

# Cift sadakat (3 Kas): ayni girdiyi iki motor birbirinden habersiz okur;
# ikincinin ciktisi 2_sadakat_cikti_KK.<motor>.md. birlestir her bulguya
# sadakat_motor yazar, inceleme "Sadakat: ikisi|claude|codex" satiri tasir,
# kararlar Tools/karar_motor.tsv'ye gider. Adil olsun diye sadakat kaynakli
# hicbir madde KESIN uygulanmaz: hepsi kararla sayilir.
# 27 Kas: iki cift de --otomatik kosularda varsayilan (82-97 verisi: codex'in tek
# basina buldugu kabul sadakatte 7.4, okumada 7.4/bolum). Kapatmak: --tek-sadakat /
# --tek-okuma ya da LOTM_CIFT_SADAKAT=0 / LOTM_CIFT_OKUMA=0. Elle kipte (otomatik
# yok) yalniz bayrak ya da ortam =1 acar; yoksa ikinci cikti beklenip birlestir kurulmazdi.
def _cift_ortam(ad: str):
    """'' -> None (varsayilan), '0' -> False, baska -> True."""
    v = os.environ.get(ad, "")
    return None if v == "" else v != "0"


CIFT = _cift_ortam("LOTM_CIFT_SADAKAT")
# Cift okuma (22 Kas): ayni okuma girdisi ikinci motorla (varsayilan codex);
# cikti 1_okuma_cikti.<motor>.md. SADAKAT? sorulari ikisinden toplanir, birlestir
# her okuma bulgusuna okuma_motor yazar ("Okuma: ikisi|claude|codex"), kararlar
# karar_motor.tsv'ye 'okuma:<motor>' olarak gider. KESIN okuma maddeleri (1.6)
# olagan yolundan uygulanir; istatistik yalniz KARAR'lari sayar.
CIFT_OKUMA = _cift_ortam("LOTM_CIFT_OKUMA")
MOTOR_IST = Path(os.environ.get("LOTM_MOTOR_IST") or KOK / "Tools" / "karar_motor.tsv")


def yurut(girdi: Path, cikti: Path, model: str | None, sure: int,
          araclar: list | None = None, motor: str = "claude",
          *, adim: str | None = None) -> bool:
    """Taze bir oturum: girdi dosyasi modele, cevap ciktiya. Hata olursa cikti yazilmaz."""
    print(f"  {motor}: {girdi.name} -> {cikti.name} ...", flush=True)
    girdi_metni = girdi.read_text(encoding="utf-8")
    metin_girdi = model_girdisi(girdi_metni, araclar, motor)
    agy = {}
    if araclar and motor == "antigravity":
        agy = dict(agy_dosya_okur=True, agy_ayarlar={"permissions": {"allow": agy_arac_izinleri(araclar)}})
        araclar = None  # arac izni agy_ayarlar'da; araclar verilirse calistir claude'a duser
    ayar = motorlar.cevap_ayari(girdi_metni, metin_girdi, motor, model, araclar=araclar, adim=adim)
    cikti.parent.mkdir(parents=True, exist_ok=True)
    motorlar.ayar_yaz(cikti, {})
    # kota=KOTA_DOLU: sonra'nin adi uzerinden (testler S.KOTA_DOLU'yu degistirebilir)
    bas = time.time()
    s = motorlar.calistir(metin_girdi, motor, model, sure, araclar, cwd=BETIKLER,
                          gecici=cikti, kota=KOTA_DOLU, adim=adim, **agy)
    sure_dk = f"{(time.time() - bas) / 60:.1f} dk"
    if not s.ok:
        if not s.kota and HIZ_SINIRI.search(s.hata or ""):
            HIZ_GORULDU.set()
        print(f"  BITMEDI {motor}: {cikti.name} ({sure_dk})", flush=True)
        return False
    if girdi.read_text(encoding="utf-8") != girdi_metni:
        print(f"  HATA: model çalışırken girdi değişti: {girdi.name}", flush=True)
        return False
    lotm.atomik_yaz(cikti, s.metin)
    motorlar.motor_etiketi_yaz(cikti, s.motor)
    try:
        if cikti.name == "3_duzeltme_cikti.md" and duzeltilmis_bolum(s.metin) is None:
            raise ValueError("düzeltilmiş bölüm bulunamadı")
        if cikti.name == "5_birlestir_cikti.md":
            birlestirme_dogrula(json_ayikla(s.metin))
    except ValueError as e:
        print(f"  HATA: {cikti.name}: {e}", flush=True)
        return False
    motorlar.ayar_yaz(cikti, ayar)
    print(f"  bitti {motor}: {cikti.name} ({sure_dk})", flush=True)
    return True


# ------------------------------------------------------------------ ana

bolum_listesi = lotm.bolum_listesi  # eski adiyla da cagrilabilsin (ses_ayari, testler)


def duzelt_acik(a) -> bool:
    """Model gecislerinden once duzelt.py calissin mi? Kuru kosuda hayir."""
    if getattr(a, "kuru", False) or getattr(a, "duzelt_yok", False):
        return False
    return os.environ.get("LOTM_SONRA_DUZELT", "1") != "0"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Bolum sonrasi denetim hatti.")
    ap.add_argument("no", metavar="BOLUM",
                    help="bolum numarasi, aralik ya da liste: 61, 61-64, 61,63,70-72")
    ap.add_argument("--otomatik", nargs="*", choices=MODEL_ADIMLARI + ("koku", "donem", "ses_ayari"), metavar="ADIM",
                    help="eksik/eskimis ciktilari claude -p ile uret; adim verilmezse hepsi")
    ap.add_argument("--kararlar", action="store_true",
                    help="5_inceleme.md'de isaretlenen kararlari uygula, 'hep'leri deftere yaz")
    ap.add_argument("--kuru", action="store_true", help="bolum dosyasina ve deftere yazma")
    ap.add_argument("--istatistik", action="store_true",
                    help="kural ailelerinin kabul/ret sayilari (Tools/karar_istatistik.tsv); "
                         "no verilirse once o bolumun 5_inceleme.md'si kaydedilir")
    ap.add_argument("--bastan", action="store_true",
                    help="uygulama yapilmis olsa da hatti bastan kur (gecisler yeniden)")
    ap.add_argument("--zincir-yeniden", action="store_true")
    ap.add_argument("--duzelt-yok", action="store_true",
                    help="model gecislerinden once kesin duzeltmeleri (duzelt.py sapka lint bicim) "
                         "yazma (LOTM_SONRA_DUZELT=0 ayni)")
    # 6000 ZH+TR karakter: yaklasik 20-25 grup, bir bolum 2-4 parti.
    ap.add_argument("--parti-boyu", type=int, default=6000)
    ap.add_argument("--yanki", default="", metavar="N,N",
                    help="bolum eslesmesine ek olarak sadakat gecisine verilecek Yanki Defteri "
                         "giris numaralari (odemesi 'ileride' olanlar icin; tek bolumde)")
    ap.add_argument("--model")
    ap.add_argument("--cift-sadakat", action="store_true",
                    help="sadakati iki motorla ayri ayri calistir, bulgulari kaynagiyla etiketle "
                         "(LOTM_CIFT_SADAKAT=1 ayni)")
    ap.add_argument("--cift-okuma", action="store_true",
                    help="okumayi ikinci bir motorla da (varsayilan codex; --motor okuma2=...) ayri "
                         "calistir, bulgulari kaynagiyla etiketle (LOTM_CIFT_OKUMA=1 ayni)")
    ap.add_argument("--tek-sadakat", action="store_true",
                    help="cift sadakati kapat (--otomatik'te varsayilan acik; LOTM_CIFT_SADAKAT=0 ayni)")
    ap.add_argument("--tek-okuma", action="store_true",
                    help="cift okumayi kapat (--otomatik'te varsayilan acik; LOTM_CIFT_OKUMA=0 ayni)")
    ap.add_argument("--okuma-onerisi", action="store_true",
                    help="sadakat okumanin onerilerini de Cinceye bakarak tartsin "
                         "(varsayilan zaten acik; LOTM_OKUMA_ONERISI=0 iken acar)")
    ap.add_argument("--okuma-onerisi-yok", action="store_true",
                    help="sadakate okumanin onerilerini verme (LOTM_OKUMA_ONERISI=0 ayni)")
    ap.add_argument("--okuma-onerisi-kiyas", action="store_true",
                    help="--okuma-onerisi + ayni bolumde onerileri gormeyen sadakat ve birlestirme; "
                         "fark Ch_N/kiyas/KIYAS.md'de (LOTM_OKUMA_ONERISI=kiyas)")
    ap.add_argument("--koku-yok", action="store_true",
                    help="ceviri kokusu okumasini atla (LOTM_KOKU=0 ayni)")
    ap.add_argument("--donem", action="store_true",
                    help="donem uyumu gecisini ekle (varsayilan zaten acik; LOTM_DONEM=0 iken acar)")
    ap.add_argument("--donem-yok", action="store_true",
                    help="donem uyumu gecisini atla (LOTM_DONEM=0 ayni)")
    ap.add_argument("--ses-ayari", action="store_true",
                    help="sicil ayari (donem tabani + gotik doruklar) gecisini ekle (varsayilan acik; LOTM_SES_AYARI=0 iken acar)")
    ap.add_argument("--ses-ayari-yok", action="store_true",
                    help="sicil ayari gecisini atla (LOTM_SES_AYARI=0 ayni)")
    ap.add_argument("--motor", action="append", default=[], metavar="ADIM=MOTOR",
                    help="gecis basina motor, ornek: --motor sadakat=codex (claude|codex|antigravity); "
                         "cift sadakat / okumada ikinci okuyucu: --motor sadakat2=antigravity, okuma2=claude")
    ap.add_argument("--sure", type=int, default=1800, help="gecis basina zaman asimi (sn)")
    ap.add_argument("--kesin-yok", action="store_true",
                    help="hicbir duzeltmeyi otomatik uygulama, hepsi 5_inceleme.md'ye (LOTM_KESIN_YOK=1); "
                         "eski bolum taramasi icin")
    ap.add_argument("--soru-hedefi", type=int, default=None, metavar="N",
                    help="en az N madde sor, gerisini geri alinabilir bicimde uygula; cakisan maddeler "
                         "N'yi asabilir (varsayilan 16 = ortalama 20 soru; LOTM_SORU_HEDEFI; 0 = hepsini sor)")
    ap.add_argument("--yeniden-dagit", action="store_true",
                    help="hic isaretlenmemis 5_inceleme.md'yi model cagirmadan, --soru-hedefi ile yeniden kur")
    ap.add_argument("--inceleme-yenile", action="store_true",
                    help="var olan 5_inceleme.md'leri katmanlara dizip Fark satirlari ekle "
                         "(isaretler korunur, once yedek)")
    ap.add_argument("--terim-listesi", action="store_true",
                    help="verilen bolumlerin terim kararlarini Reports/sonra/TERIM_SORULARI.md'de topla")
    ap.add_argument("--paralel", default=os.environ.get("LOTM_PARALEL") or "oto", metavar="N|oto",
                    help="coklu kipte ayni anda N bolum (ayri surecler; LOTM_PARALEL). 'oto' "
                         "(varsayilan): min(bolum sayisi, LOTM_PARALEL_UST=3), hiz sinirina "
                         "takilinca birer dusurur. 1 = sirayla. Betik zinciri once sirayla "
                         "kosar; --kararlar her zaman sirayla.")
    ap.add_argument("--ic-paralel", default=os.environ.get("LOTM_IC_PARALEL") or "oto", metavar="N|oto",
                    help="bir bolumun icinde ayni anda en cok N model cagrisi (LOTM_IC_PARALEL). "
                         f"'oto' (varsayilan): tek bolumde {IC_PARALEL_OTO}, coklu paralel kipte bolum "
                         f"basina {IC_PARALEL_COCUK}. 1 = sirayla (eski davranis). okuma bitmeden "
                         "sadakat, hepsi bitmeden birlestir baslamaz.")
    a = ap.parse_args(argv)
    if a.kuru and a.inceleme_yenile:
        ap.error("--kuru ile --inceleme-yenile birlikte kullanılamaz")
    try:
        nolar = bolum_listesi(a.no)
    except ValueError as e:
        ap.error(str(e))
    try:
        a.paralel, a.paralel_oto = paralel_sayisi(a.paralel, len(nolar))
    except ValueError:
        ap.error(f"--paralel {a.paralel}: bir sayi ya da 'oto' olmali")
    try:
        a.ic_paralel = ic_paralel_sayisi(a.ic_paralel, bool(os.environ.get("LOTM_SONRA_COCUK")))
    except ValueError:
        ap.error(f"--ic-paralel {a.ic_paralel}: 1 ya da daha buyuk bir sayi ya da 'oto' olmali")
    if a.yanki and len(nolar) > 1:
        ap.error("--yanki giris numaralari bolume ozgudur; tek bolumle verin")
    motor_secimleri = {}
    for m in a.motor:
        adim, _, mt = m.partition("=")
        if adim not in MODEL_ADIMLARI + ("koku", "donem", "ses_ayari", "sadakat2", "okuma2") or mt not in MOTORLAR:
            ap.error(f"--motor {m}: adim {MODEL_ADIMLARI + ('koku', 'donem', 'ses_ayari', 'sadakat2', 'okuma2')}, motor {MOTORLAR}")
        motor_secimleri[adim] = mt

    if a.inceleme_yenile:
        yedek = lotm.yedek_klasoru("inceleme")
        for no in nolar:
            inc = RAPOR / f"Ch_{no}" / "5_inceleme.md"
            if not inc.exists():
                continue
            eski = inc.read_text(encoding="utf-8")
            yeni = inceleme_katmanla(eski)
            once, sonra_ = inceleme_oku(eski), inceleme_oku(yeni)
            if sorted((s["k"], s["kabul"], s["ret"], s["hep"], s["yeni"]) for s in once) != \
                    sorted((s["k"], s["kabul"], s["ret"], s["hep"], s["yeni"]) for s in sonra_):
                print(f"{no:4}  ATLANDI: yeniden dizince isaretler degisiyordu")
                continue
            if yeni != eski:
                (yedek / f"Ch_{no}").mkdir(parents=True, exist_ok=True)
                shutil.copy2(inc, yedek / f"Ch_{no}" / inc.name)
                inc.write_text(yeni, encoding="utf-8")
            sayi = {ad: len(re.findall(r"\n### K", b)) for b in re.split(r"\n(?=## )", yeni)
                    for _, ad, _ in KATMANLAR if b.startswith("## " + ad)}
            print(f"{no:4}  " + ", ".join(f"{ad.split(':')[0]} {n}" for ad, n in sayi.items()))
        return 0
    if a.terim_listesi:
        print(terim_listesi(nolar))
        return 0
    if a.istatistik:
        for no in nolar:
            inceleme = RAPOR / f"Ch_{no}" / "5_inceleme.md"
            if inceleme.exists() and not a.kuru:
                inc_metin = inceleme.read_text(encoding="utf-8")
                secimler = inceleme_oku(inc_metin)
                istatistik_kaydet(ISTATISTIK, no, secimler + otomatik_secimler(inc_metin))
                motor_kaydet(MOTOR_IST, no, secimler)
        print(istatistik_ozeti(ISTATISTIK))
        mo = motor_ozeti(MOTOR_IST)
        if mo:
            print("\n" + mo)
        return 0

    otomatik = None if a.otomatik is None else (a.otomatik or list(MODEL_ADIMLARI) + ["koku", "donem", "ses_ayari"])
    a.sadece_girdi = False
    cift = cift_acik(a.cift_sadakat, a.tek_sadakat, otomatik, CIFT)
    cift_okuma = cift_acik(a.cift_okuma, a.tek_okuma, otomatik, CIFT_OKUMA)
    donem_etkin = donem_acik(a.donem, a.donem_yok, a.otomatik)
    koku_etkin = not a.koku_yok and (KOKU or "koku" in (a.otomatik or []))
    ses_ayari_etkin = ses_ayari_acik(a.ses_ayari, a.ses_ayari_yok, a.otomatik)
    # Sadakat motoru bir kez secilir: codex/agy yoksa uyari her bolumde tekrarlanmasin.
    if (otomatik or cift) and "sadakat" not in motor_secimleri:
        motor_secimleri["sadakat"] = motor_sec("sadakat")
    if otomatik and not a.kararlar:
        gereken_adimlar = [ad for ad in otomatik
                           if (ad != "donem" or donem_etkin) and (ad != "ses_ayari" or ses_ayari_etkin)
                           and (ad != "koku" or koku_etkin)]
        gereken_motorlar = {motor_sec(ad, motor_secimleri) for ad in gereken_adimlar}
        if "sadakat" in gereken_adimlar and cift:
            gereken_motorlar.add(ikinci_motor(motor_sec("sadakat", motor_secimleri), motor_secimleri))
        if "okuma" in gereken_adimlar and cift_okuma:
            gereken_motorlar.add(ikinci_motor(motor_sec("okuma", motor_secimleri), motor_secimleri, "okuma"))
        if "claude" in gereken_motorlar and not shutil.which(claude_komutu(None)[0]):
            print(f"YOK: '{claude_komutu(None)[0]}' komutu. Claude Code kurulu degil ya da PATH'te degil:")
            print("  curl -fsSL https://claude.ai/install.sh | bash   (sonra bir kez 'claude' ile giris)")
            print("  fish: fish_add_path ~/.local/bin")
            print("  ya da LOTM_CLAUDE ile baska bir komut verin. Simdilik yalniz girdiler hazirlaniyor.")
            otomatik = None
            a.sadece_girdi = True
            cift = cift_acik(a.cift_sadakat, a.tek_sadakat, otomatik, CIFT)
            cift_okuma = cift_acik(a.cift_okuma, a.tek_okuma, otomatik, CIFT_OKUMA)
    ayar = dict(otomatik=otomatik, motor_secimleri=motor_secimleri,
                cift=cift, donem=donem_etkin, ses_ayari=ses_ayari_etkin, cift_okuma=cift_okuma,
                koku_acik=koku_etkin)

    if len(nolar) == 1:
        k, kisa = bolum_isle(nolar[0], a, **ayar)
        if os.environ.get("LOTM_SONRA_COCUK"):  # paralel kipin alt sureci: ozet ebeveyne
            (RAPOR / f"Ch_{nolar[0]}" / "OZET.txt").write_text(f"{k}\t{kisa}\n", encoding="utf-8")
        return k
    if a.paralel > 1 and not a.kararlar:
        return paralel_kos(nolar, a, argv if argv is not None else sys.argv[1:])

    # Coklu kip: bolumler sirayla; biri dusse de digerleri yurur.
    print(f"Coklu kip: {len(nolar)} bolum ({nolar[0]}…{nolar[-1]})"
          + (f", sadakat motoru: {motor_secimleri['sadakat']}" if "sadakat" in motor_secimleri else "")
          + (" + ikincisi (cift)" if cift else "") + (", cift okuma" if cift_okuma else ""))
    ozetler, kod = [], 0
    for no in nolar:
        print(f"\n{'=' * 24} {no}. bolum {'=' * 24}", flush=True)
        try:
            k, ozet = bolum_isle(no, a, **ayar)
        except SystemExit as e:  # sadakat hizalanamadi vb.
            k, ozet = 1, f"HATA: {e}"
            print(ozet)
        except Exception as e:  # noqa: BLE001 -- bir bolum digerlerini durdurmasin
            import traceback
            traceback.print_exc()
            k, ozet = 1, f"HATA: {type(e).__name__}: {e}"
        kod = max(kod, k)
        ozetler.append(f"{no:4}  {ozet}")
    rapor = (f"# Coklu sonra ({time.strftime('%Y-%m-%d %H:%M')})\n\n"
             f"Komut: sonra.py {' '.join(argv if argv is not None else sys.argv[1:])}\n\n"
             + "\n".join(ozetler) + "\n" + kota_notu(KOTA_DOLU))
    RAPOR.mkdir(parents=True, exist_ok=True)
    (RAPOR / "COKLU.md").write_text(rapor, encoding="utf-8")
    print(f"\n{'=' * 60}\n{rapor}-> {RAPOR / 'COKLU.md'}")
    return kod


def cift_acik(bayrak: bool, tek: bool, otomatik, ortam) -> bool:
    """Ikinci okuyucu bu kosuda var mi. --tek-* her seyi ezer; sonra --cift-*;
    sonra ortam (0/1); yoksa yalniz --otomatik kosularda acik."""
    if tek:
        return False
    if bayrak:
        return True
    if ortam is not None:
        return ortam
    return bool(otomatik)


def donem_acik(donem: bool, donem_yok: bool, otomatik_adimlar, ortam: bool | None = None) -> bool:
    """Donem gecisi bu kosuda kurulsun mu. --donem-yok her seyi ezer; sonra
    --donem, acikca istenen '--otomatik donem', en son LOTM_DONEM (varsayilan acik)."""
    if donem_yok:
        return False
    if donem or "donem" in (otomatik_adimlar or []):
        return True
    return DONEM if ortam is None else ortam


def ses_ayari_acik(ses_ayari: bool, ses_ayari_yok: bool, otomatik_adimlar, ortam: bool | None = None) -> bool:
    """Sicil ayari bu kosuda kurulsun mu. --ses-ayari-yok her seyi ezer; sonra
    --ses-ayari, acikca istenen '--otomatik ses_ayari', en son LOTM_SES_AYARI (varsayilan acik)."""
    if ses_ayari_yok:
        return False
    if ses_ayari or "ses_ayari" in (otomatik_adimlar or []):
        return True
    return SES_AYARI if ortam is None else ortam


def gunluk_sorunu(gunluk: Path) -> tuple:
    """Alt surecin gunlugu: ({motor: kota metni}, gecici hiz sinirina takildi mi)."""
    try:
        metin = gunluk.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}, False
    kota = dict(re.findall(r"^\s*KOTA (\w+): (.*)$", metin, re.M))
    hiz = any(HIZ_SINIRI.search(s) and not KOTA.search(s)
              for s in metin.splitlines() if "HATA" in s)
    return kota, hiz


def kota_notu(kota: dict) -> str:
    return "".join(f"\nKOTA DOLU — {m}: {s}\n  {m} geçişleri BEKLIYOR kaldı; kota sıfırlanınca aynı komutu "
                   f"yeniden çalıştırın, biten geçişler TAMAM kalır.\n" for m, s in kota.items())


def paralel_kos(nolar: list, a, argv: list) -> int:
    """Coklu kip, ayni anda a.paralel bolum: her bolum kendi sonra.py surecinde.

    Ortak dosyalar yarismasin diye: betik zinciri (toplu_denetle onbellegi,
    duzelt'in son.diff'i) once burada sirayla kosar, alt surecler onu taze
    bulup atlar. Alt surecler yalniz kendi Ch_N/ klasorune yazar; karar
    defteri, istatistik ve words.md'ye yazan --kararlar/--istatistik bu
    yoldan gecmez. Her surecin ciktisi Ch_N/kosu.log'da."""
    # Alt surecin argumanlari: bolum yerine tek numara, zincir zorlamasi ve
    # paralel bayragi atilir (zincir burada kostu).
    temel, atla = [], False
    for x in argv:
        if atla:
            atla = False
            continue
        if x == "--paralel":
            atla = True
            continue
        if x.startswith("--paralel=") or x == "--zincir-yeniden":
            continue
        temel.append(x)
    i = temel.index(a.no)
    temel = temel[:i] + temel[i + 1:]

    print(f"Paralel kip: {len(nolar)} bolum, ayni anda {a.paralel}"
          + (" (oto: hiz sinirinda duser)" if getattr(a, "paralel_oto", False) else "")
          + ". Once betik zincirleri (sirayla):", flush=True)
    calisacak, sonuc = [], {}
    for no in nolar:
        b = Bolum(no, a.parti_boyu)
        if not b.dosya.exists():
            print(f"  {no}: YOK {b.dosya.name}")
            sonuc[no] = (1, f"YOK: {b.dosya.name}")
            continue
        if not a.kuru and b.klasor.exists():
            try:
                if otomatik_yaz(b.klasor / "5_inceleme.md", b.dosya.parent, etiket=f"sonra-Ch_{no}"):
                    sonuc[no] = (0, "yarım kalan otomatik yazım tamamlandı")
                    continue
            except (OSError, ValueError) as e:
                sonuc[no] = (1, f"HATA: {e}")
                continue
        if (b.klasor / UYGULANDI).exists() and not (a.bastan or a.kuru):
            print(f"  {no}: donuk (kesin duzeltmeler uygulanmis), atlandi")
            sonuc[no] = (0, "donuk: kesin duzeltmeler uygulanmis, kararlar bekliyor (5_inceleme.md)")
            continue
        b.klasor.mkdir(parents=True, exist_ok=True)
        if duzelt_acik(a):
            b.kesin_duzelt()
        if b.zincir_calistir(a.zincir_yeniden) is False:
            sonuc[no] = (1, "HATA: bölüm denetimi tamamlanamadı (zincir_hata.txt)")
            continue
        calisacak.append(no)

    ortam = dict(os.environ, LOTM_SONRA_COCUK="1")
    bekleyen, kosan = list(calisacak), {}
    sinir, yeniden, kota = a.paralel, set(), dict(KOTA_DOLU)
    print(f"\nModel gecisleri: {len(calisacak)} bolum, gunlukler Ch_N/kosu.log", flush=True)
    try:
        while bekleyen or kosan:
            while bekleyen and len(kosan) < sinir:
                no = bekleyen.pop(0)
                klasor = RAPOR / f"Ch_{no}"
                (klasor / "OZET.txt").unlink(missing_ok=True)
                gunluk = (klasor / "kosu.log").open("w", encoding="utf-8")
                p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), str(no)] + temel,
                                     stdout=gunluk, stderr=subprocess.STDOUT, cwd=BETIKLER, env=ortam)
                kosan[no] = (p, gunluk, time.time())
                print(f"  {time.strftime('%H:%M:%S')} basladi {no}", flush=True)
            time.sleep(2)
            for no, (p, gunluk, bas) in list(kosan.items()):
                if p.poll() is None:
                    continue
                gunluk.close()
                del kosan[no]
                oz = RAPOR / f"Ch_{no}" / "OZET.txt"
                kisa = (oz.read_text(encoding="utf-8").strip().split("\t", 1)[-1] if oz.exists()
                        else f"HATA: cikis {p.returncode}, bkz. Ch_{no}/kosu.log")
                yeni_kota, hiz = gunluk_sorunu(RAPOR / f"Ch_{no}" / "kosu.log")
                if yeni_kota.keys() - kota.keys():
                    kota.update(yeni_kota)
                    # Sonra baslayan bolumler o motoru hic denemesin (kalan
                    # gecisleri hemen BEKLIYOR); oteki motor yurur.
                    ortam["LOTM_KOTA_DOLU"] = ",".join(kota)
                    print(f"  {time.strftime('%H:%M:%S')} KOTA DOLU: "
                          + "; ".join(f"{m}: {s}" for m, s in yeni_kota.items()), flush=True)
                if getattr(a, "paralel_oto", False) and no not in yeniden and hiz:
                    sinir = max(1, sinir - 1)
                    yeniden.add(no)
                    bekleyen.append(no)
                    print(f"  {time.strftime('%H:%M:%S')} hiz siniri {no}: ayni anda artik {sinir}, "
                          f"bolum kuyrugun sonunda yeniden denenecek", flush=True)
                    if sinir == 1 and len(kosan) == 0:
                        time.sleep(60)
                    continue
                sonuc[no] = (p.returncode if p.returncode >= 0 else 128 - p.returncode, kisa)
                print(f"  {time.strftime('%H:%M:%S')} bitti   {no} ({(time.time() - bas) / 60:.0f} dk): {kisa}",
                      flush=True)
    except KeyboardInterrupt:
        for p, gunluk, _ in kosan.values():
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
            gunluk.close()
        print("\nDurduruldu; yarim kalan gecisler bir sonraki calistirmada BEKLIYOR gorunur.")
        return 130
    ozetler = [f"{no:4}  {sonuc[no][1]}" for no in nolar if no in sonuc]
    rapor = (f"# Coklu sonra, paralel {a.paralel}"
             + (f" (oto, sonda {sinir})" if getattr(a, "paralel_oto", False) else "")
             + f" ({time.strftime('%Y-%m-%d %H:%M')})\n\n"
             f"Komut: sonra.py {' '.join(argv)}\n\n" + "\n".join(ozetler) + "\n" + kota_notu(kota))
    RAPOR.mkdir(parents=True, exist_ok=True)
    (RAPOR / "COKLU.md").write_text(rapor, encoding="utf-8")
    print(f"\n{'=' * 60}\n{rapor}-> {RAPOR / 'COKLU.md'}")
    return max([0] + [k for k, _ in sonuc.values()])


def bolum_isle(no: int, a, otomatik, motor_secimleri: dict, cift: bool, donem: bool,
               ses_ayari: bool = False, cift_okuma: bool = False, koku_acik: bool = False) -> tuple:
    """Tek bolumun hatti. (cikis kodu, coklu kip icin tek satir ozet)."""
    b = Bolum(no, a.parti_boyu,
              tuple(int(x) for x in re.findall(r"\d+", a.yanki)))
    if not b.dosya.exists():
        print(f"YOK: {b.dosya}")
        return 1, f"YOK: {b.dosya.name}"
    b.klasor.mkdir(parents=True, exist_ok=True)
    oneri_ortam = os.environ.get("LOTM_OKUMA_ONERISI", "")
    kiyas = bool(otomatik) and (getattr(a, "okuma_onerisi_kiyas", False) or oneri_ortam == "kiyas")
    # 23 Ara: varsayilan acik (159'da ORTAK maddelerin 9'u da kabul edildi).
    b.okuma_onerisi = (getattr(a, "okuma_onerisi_kiyas", False) or getattr(a, "okuma_onerisi", False)
                       or (oneri_ortam != "0" and not getattr(a, "okuma_onerisi_yok", False)))
    kor, kor_sadakat, kor_birlestir = None, [], []
    isaret = b.klasor / UYGULANDI

    if a.kararlar:
        sonuc = b.kararlari_isle(a.kuru)
        print(sonuc)
        return int(sonuc.startswith(("YOK:", "HATA:"))), sonuc
    if not a.kuru:
        try:
            if otomatik_yaz(b.klasor / "5_inceleme.md", b.dosya.parent, etiket=f"sonra-Ch_{no}"):
                sonuc = "yarım kalan otomatik yazım tamamlandı"
                print(sonuc)
                return 0, sonuc
        except (OSError, ValueError) as e:
            print(f"HATA: {e}")
            return 1, f"HATA: {e}"
    if getattr(a, "yeniden_dagit", False):
        engel = b.yeniden_dagitma_engeli()
        son = f"HATA: {engel}" if engel else b.son_adim(a.kuru, a.kesin_yok or KESIN_YOK, soru_hedefi=getattr(a, "soru_hedefi", None))
        print(son)
        return int(son.startswith("HATA:")), son
    # Kesin duzeltmeler uygulandiktan sonra bolum degisir; hat yeniden
    # kurulsa her gecis ESKIMIS gorunur ve bastan calisirdi. Isaret varken
    # hat donuktur: yalniz kararlar kalir.
    if isaret.exists() and not (a.bastan or a.kuru):
        print(f"{no}. bolumde kesin duzeltmeler uygulanmis ({isaret.read_text(encoding='utf-8')}).")
        print(f"  kalan kararlar: {b.klasor / '5_inceleme.md'}")
        print(f"  isledikten sonra: ./calistir.sh sonra {no} --kararlar")
        print(f"  hatti bastan kurmak icin: ./calistir.sh sonra {no} --bastan")
        return 0, "donuk: kesin duzeltmeler uygulanmis, kararlar bekliyor (5_inceleme.md)"
    sadece_girdi = getattr(a, "sadece_girdi", False)
    if (a.kuru and not a.bastan and not otomatik and not sadece_girdi and isaret.exists()
            and (b.klasor / "5_birlestir_cikti.md").exists()):
        son = b.son_adim(True, a.kesin_yok or KESIN_YOK, soru_hedefi=getattr(a, "soru_hedefi", None))
        print(son)
        return int(son.startswith("HATA:")), son

    if duzelt_acik(a) and not sadece_girdi and not os.environ.get("LOTM_SONRA_COCUK"):
        b.kesin_duzelt()  # paralel kipte ana surec zincirden once kosturdu
    anlik = b.dosya.read_bytes()
    if b.zincir_calistir(a.zincir_yeniden) is False:
        return 1, "HATA: bölüm denetimi tamamlanamadı (zincir_hata.txt)"
    if a.bastan and otomatik:
        b.yenilenen_gecisler = set(otomatik)
    kiyas = kiyas and "sadakat" in otomatik and "birlestir" in otomatik
    if kiyas:
        kor = copy.copy(b)
        kor.klasor, kor.okuma_onerisi = b.klasor / "kiyas", False

    # Yalnız bu koşuda etkin isteğe bağlı geçişler birleştirmeye girer.
    adimlar = list(MODEL_ADIMLARI)
    if donem:
        adimlar.insert(1, "donem")
    if koku_acik:
        adimlar.insert(1, "koku")
    if ses_ayari:
        adimlar.insert(adimlar.index("sadakat"), "ses_ayari")
    sonuc, notlar, hata_var = {}, {}, False
    basarisiz_ciktilar = set()
    acik_motor = {m.partition("=")[0] for m in getattr(a, "motor", [])}
    # Kurulus/cagri sirasi: ciktisi baska gecise girmeyenler once (ayni anda
    # kosabilsinler), sadakat okumayi, birlestir hepsini bekler. Rapor yine
    # 'adimlar' sirasiyla yazilir.
    sira = [ad for ad in adimlar if ad not in ("sadakat", "birlestir")] + ["sadakat", "birlestir"]
    cagrilar = Cagrilar(getattr(a, "ic_paralel", 1) if otomatik else 1)

    def kiyas_ekle(adim, ciftler):
        """Kiyas kolunun cagrilari. Basarisizligi asil hatti etkilemez."""
        motor = motor_sec(adim, motor_secimleri)
        for girdi, cikti in ciftler:
            m = cikti_motoru(cikti, motor)
            ad = adim if cikti_motoru(cikti, "") == "" else adim + "2"
            if a.bastan or not model_guncel(girdi, cikti, m, a.model, adim=ad):
                cagrilar.ekle("kiyas", cikti,
                              lambda g=girdi, c=cikti, mt=m, ad_=ad: yurut(
                                  g, c, a.model, a.sure, None, mt, adim=ad_))
    try:
        for adim in sira:
            if adim == "sadakat":
                basarisiz_ciktilar |= cagrilar.bekle({"okuma", "koku"})
                hazir_okumalar = [c for g, c in sonuc["okuma"]
                                  if c not in basarisiz_ciktilar and durum(g, c) == "TAMAM"]
                koku_arg = {}
                if koku_acik:
                    g, c = sonuc["koku"][0]
                    koku_metni = c.read_text(encoding="utf-8") if c.exists() else ""
                    if c not in basarisiz_ciktilar and durum(g, c) == "TAMAM" and not koku.gecerli(koku_metni):
                        notlar["koku"] = "HATA: cikti bicimi okunamadi; ayni komut bu gecisi yeniden kosar"
                        basarisiz_ciktilar.add(c)
                    if c not in basarisiz_ciktilar and durum(g, c) == "TAMAM":
                        koku_arg = {"koku_cikti": c}
                        if otomatik and "koku" in otomatik and KOKU_CILA:
                            try:
                                koku_arg = {"koku_cikti": b.koku_cila(c)}
                            except (RuntimeError, OSError) as e:
                                notlar["koku"] = f"UYARI: cila yapilamadi, ham oneriler kullanildi ({e})"
                        elif KOKU_CILA:
                            cila = c.with_name("1d_koku_cila.md")
                            if cila.exists() and cila.stat().st_mtime >= c.stat().st_mtime:
                                koku_arg = {"koku_cikti": cila}
                ciftler, notlar["sadakat"] = b.sadakat(hazir_okumalar, **koku_arg)
            elif adim == "ses_ayari":
                ciftler, notlar["ses_ayari"] = b.ses_ayari()
            elif adim == "birlestir":
                basarisiz_ciktilar |= cagrilar.bekle(set(adimlar))
                if b.dosya.read_bytes() != anlik:
                    return 1, "HATA: bölüm inceleme sırasında değişti"
                if "duzeltme" in sonuc:
                    notlar["duzeltme"] = b.duzeltme_farki()
                onceki = [(g, c) for ad in adimlar[:-1] for g, c in sonuc[ad]]
                if (not all(c not in basarisiz_ciktilar and durum(g, c) == "TAMAM" for g, c in onceki)
                        or (notlar.get("duzeltme") or "").startswith("HATA:")):
                    sonuc[adim] = []
                    notlar[adim] = "onceki gecisler bitince (ve guncel olunca) kurulur"
                    continue
                ciftler = b.birlestir([c for _, c in sonuc["sadakat"]], [c for _, c in sonuc["okuma"]],
                                      donem=donem, ses_ayari=ses_ayari, **koku_arg)
            else:
                ciftler = getattr(b, adim)()
            if adim == "sadakat" and cift:
                ikinci = ikinci_motor(motor_sec("sadakat", motor_secimleri), motor_secimleri)
                ciftler = ciftler + [(g, c.with_name(f"{c.stem}.{ikinci}.md")) for g, c in ciftler]
            else:
                ikinci = None
            if adim == "okuma" and cift_okuma:
                ikinci = ikinci_motor(motor_sec("okuma", motor_secimleri), motor_secimleri, "okuma")
                ciftler = ciftler + [(g, c.with_name(f"{c.stem}.{ikinci}.md")) for g, c in ciftler]
            if otomatik and adim in otomatik:
                araclar = TRIYAJ_ARACLARI if adim == "triyaj" else None
                motor = motor_sec(adim, motor_secimleri)
                for girdi, cikti in ciftler:
                    hedef_motor = cikti_motoru(cikti, motor)
                    ad = adim if cikti_motoru(cikti, "") == "" else adim + "2"
                    model_acik = ad in acik_motor or bool(os.environ.get(f"LOTM_MOTOR_{ad.upper()}"))
                    if a.bastan or not model_guncel(girdi, cikti, hedef_motor, a.model,
                                                    araclar, acik_motor=model_acik, adim=ad):
                        cagrilar.ekle(adim, cikti,
                                      lambda g=girdi, c=cikti, m=hedef_motor, ar=araclar, ad_=ad:
                                      yurut(g, c, a.model, a.sure, ar, m, adim=ad_))
            if kor and adim == "sadakat":
                kor_sadakat, _ = kor.sadakat(hazir_okumalar)
                if cift:
                    kor_sadakat = kor_sadakat + [(g, c.with_name(f"{c.stem}.{ikinci}.md")) for g, c in kor_sadakat]
                kiyas_ekle("sadakat", kor_sadakat)
            if kor and adim == "birlestir":
                kotu = cagrilar.bekle({"kiyas"})
                if all(c not in kotu and durum(g, c) == "TAMAM" for g, c in kor_sadakat):
                    okuma_onerisi.kiyas_klasoru_kur(b.klasor, kor.klasor)
                    kor_birlestir = kor.birlestir(
                        [c for _, c in kor_sadakat], [kor.klasor / c.name for _, c in sonuc["okuma"]],
                        donem=donem, ses_ayari=ses_ayari,
                        **({"koku_cikti": kor.klasor / koku_arg["koku_cikti"].name} if koku_arg else {}))
                    kiyas_ekle("birlestir", kor_birlestir)
            if adim == "birlestir":
                basarisiz_ciktilar |= cagrilar.bekle({"birlestir"})
            if adim == "donem":
                notlar[adim] = "istege bagli; ciktisi birlestirmeye girer"
            sonuc[adim] = ciftler
    finally:
        cagrilar.kapat()
    hata_var = (bool(basarisiz_ciktilar) or sadece_girdi
                or (notlar.get("duzeltme") or "").startswith("HATA:"))
    if "duzeltme" in sonuc and "duzeltme" not in notlar:
        notlar["duzeltme"] = b.duzeltme_farki()

    kiyas_eksik = False
    if kor and sonuc["birlestir"] and not basarisiz_ciktilar:
        # Son adim bolumu degistirir, sonra kiyas kurulamaz: eksikse once o tamamlanir.
        kotu = cagrilar.bekle({"kiyas"})
        kiyas_eksik = not kor_birlestir or any(c in kotu or durum(g, c) != "TAMAM" for g, c in kor_birlestir)
        if kiyas_eksik:
            notlar["birlestir"] = ("kiyas bitmedi, son adim bekletildi: ayni komutla tamamlayin ya da "
                                   "kiyas bayragi olmadan surdurun")
            hata_var = True
        elif durum(*sonuc["birlestir"][0]) == "TAMAM":
            try:
                veriler = [json_ayikla(p[0][1].read_text(encoding="utf-8"))
                           for p in (sonuc["birlestir"], kor_birlestir)]
                hedef = getattr(a, "soru_hedefi", None)
                lotm.atomik_yaz(kor.klasor / "KIYAS.md", okuma_onerisi.rapor(
                    no, anlik.decode("utf-8"), *veriler, [c for _, c in sonuc["sadakat"]],
                    SORU_HEDEFI if hedef is None else hedef))
                notlar["birlestir"] = "kiyas: kiyas/KIYAS.md"
            except Exception as e:  # noqa: BLE001 -- rapor hatasi asil hatti durdurmasin
                notlar["birlestir"] = f"kiyas raporu yazilamadi: {e}"

    son = None
    if sonuc["birlestir"] and not sadece_girdi and not kiyas_eksik:
        girdi, cikti = sonuc["birlestir"][0]
        if cikti not in basarisiz_ciktilar and durum(girdi, cikti) == "TAMAM":
            son = b.son_adim(a.kuru, a.kesin_yok or KESIN_YOK, anlik=anlik, soru_hedefi=getattr(a, "soru_hedefi", None))
            if son.startswith("HATA:"):
                hata_var = True
            elif SON_BAKIS and otomatik and not a.kuru:
                try:
                    son += "\n" + b.son_bakis(anlik)
                except (RuntimeError, OSError, ValueError, KeyError) as e:
                    son += f"\nUYARI: son bakış yapılamadı, inceleme olduğu gibi kaldı ({e})"

            if ISARETLE and otomatik and not a.kuru and not son.startswith("HATA:"):
                try:
                    import isaretle
                    print("işaretleme: açık, model incelemeyi işaretliyor (LOTM_ISARETLE=0 kapatır)", flush=True)
                    son += "\n\n" + isaretle.calistir(b.klasor / "5_inceleme.md", [no], False)
                except (RuntimeError, OSError, ValueError, KeyError) as e:
                    son += f"\nUYARI: işaretleme yapılamadı, inceleme olduğu gibi kaldı ({e})"

    # --- rapor
    ozet = b.zincir_ozeti()
    satirlar = [f"# {no}. bölüm — yayın sonrası hattı", "",
                f"Klasör: {b.klasor}", "", "## Betik zinciri",
                f"zincir.txt — {'temiz' if not ozet else f'{len(ozet)} dikkat satırı'}"]
    satirlar += [f"    {s}" for s in ozet]
    satirlar += ["", "## Model geçişleri"]
    sayac = {}
    for adim in adimlar:
        for girdi, cikti in sonuc[adim]:
            mt = motorlar.etiket_oku(cikti)
            ek = f"  ({mt})" if mt != "claude" else ""
            d = "HATA" if cikti in basarisiz_ciktilar else durum(girdi, cikti)
            sayac[d] = sayac.get(d, 0) + 1
            satirlar.append(f"{d:9} {adim:9} {girdi.name}  ->  {cikti.name}{ek}")
        if notlar.get(adim):
            satirlar.append(f"{'':9} {adim if not sonuc[adim] else '':9} {notlar[adim]}")
    if son:
        satirlar += ["", "## Son adım", son]
    if not (b.klasor / "1_okuma_cikti.md").exists():
        satirlar += ["", "Not: sadakat girdileri okuma çıktısı olmadan kuruldu; "
                         "1_okuma_cikti.md kaydedildikten sonra yeniden çalıştırın."]
    if not otomatik and not son:
        satirlar += ["", "Elle: her *_girdi*.md dosyasını taze bir oturuma verin, cevabı aynı "
                         "numaralı *_cikti*.md olarak kaydedin, sonra bu komutu yeniden çalıştırın.",
                     f"Otomatik: ./calistir.sh sonra {no} --otomatik [adım...]"]
    rapor = "\n".join(satirlar) + "\n"
    (b.klasor / "DURUM.md").write_text(rapor, encoding="utf-8")
    print()
    print(rapor)
    kisa = son or ", ".join(f"{v} {k}" for k, v in sorted(sayac.items()))
    return (1 if hata_var else 0), kisa + (f" · zincir: {len(ozet)} dikkat" if ozet else "")


if __name__ == "__main__":
    sys.exit(main())
