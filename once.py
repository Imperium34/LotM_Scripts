#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
once.py -- ceviriden ONCE: hazirlik ve sablon denetimi tek komutla.

UST DUZEY SORU: "Bu bolumun sablonu ceviriye hazir mi?"

sonra.py'nin ikizi. Iki adim, sirasi bagimliliktan gelir:

    hazirlik   calistir.sh hazirla N -> Reports/hazirlik/Ch_N_terimler.md
               + ayrilmis_dizin.md. Dokum yoksa ya da sozluk.yml / words.md
               ondan yeniyse yeniden uretilir: sablon ureticisi en son
               karari gormeli.
    sablon     Tools/Schemas/Ch_N.md kaydedilince sablon_denetle.py
               -> Reports/once/Ch_N/sablon_denetimi.md. Sablon yeniden
               yazilinca denetim yeniden calisir. HATA, sablonun verilmis
               bir karari degistirdigi demektir: ceviriden once duzeltilir.

Sablonun kendisi model isidir (lotm-chapter-template becerisi); bu betik
ona verilecek dosyalari hazirlar ve dondugunde denetler.

Kullanim:
    once.py 61                 durum: hazirlik, sablon bekleniyor mu, denetim
    once.py 61 --yeniden       hazirligi ve denetimi zorla yeniden uret
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

BETIKLER = Path(__file__).resolve().parent
sys.path.insert(0, str(BETIKLER))

import lotm  # noqa: E402

KOK = Path(os.environ.get("LOTM_KOK") or BETIKLER.parent)
SITE = KOK / "Imperium34.github.io"
SABLONLAR = Path(os.environ.get("LOTM_SABLONLAR") or KOK / "Tools" / "Schemas")
HAZIRLIK = BETIKLER / "Reports" / "hazirlik"
RAPOR = Path(os.environ.get("LOTM_ONCE_RAPOR") or BETIKLER / "Reports" / "once")
# Döküm, dizin ve denetimin ortak verileri.
VERILER = [lotm.SOZLUK_YOLU, lotm.SALAHIYET_YOLU, lotm.KABILIYET_YOLU, lotm.KELIMELER]


def bayat_mi(cikti: Path, kaynaklar: list) -> bool:
    if not cikti.exists():
        return True
    zaman = cikti.stat().st_mtime_ns
    return any(k.exists() and k.stat().st_mtime_ns > zaman for k in kaynaklar)


def girdi_izi(yollar) -> dict:
    """Girdi kümesi ve değişiklik zamanı; silinen veya eklenen dosya da izde görünür."""
    iz = {}
    for yol in sorted(set(yollar)):
        try:
            bilgi = yol.stat()
            iz[str(yol)] = [bilgi.st_mtime_ns, bilgi.st_ctime_ns, bilgi.st_size]
        except FileNotFoundError:
            iz[str(yol)] = None
    return iz


def iz_yolu(cikti: Path) -> Path:
    return cikti.with_suffix(".girdi.json")


def guncel_mi(cikti: Path, iz: dict) -> bool:
    if not cikti.is_file():
        return False
    try:
        return iz == json.loads(iz_yolu(cikti).read_text(encoding="utf-8"))
    except FileNotFoundError:
        # İlk geçişte eski raporlara da bakılır; yeni betik/eski rapor
        # ve o tarihten sonra değişmiş girdiler bu yoldan yenilenir.
        return not bayat_mi(cikti, [Path(yol) for yol in iz])
    except (ValueError, OSError):
        return False


def iz_yaz(cikti: Path, iz: dict) -> None:
    lotm.atomik_yaz(iz_yolu(cikti), json.dumps(iz, ensure_ascii=False) + "\n")


def ortak_kaynaklar() -> list:
    return [*VERILER, BETIKLER / "once.py", BETIKLER / "lotm.py", BETIKLER / "turkce.py"]


def hazirlik_izleri() -> tuple[dict, dict]:
    ortak = ortak_kaynaklar()
    bolumler = [*lotm.BOLUMLER_TR.glob("*.md"), lotm.KAYNAK_ZH, *lotm.KAYNAK_EN.glob("*.txt")]
    dokum = [*ortak, *bolumler, BETIKLER / "hazirla.py",
             BETIKLER / "capa.py", BETIKLER / "capa-sozlugu.yml"]
    return girdi_izi(dokum), girdi_izi([*ortak, BETIKLER / "ayrilmis.py"])


def sablon_izi(no: int, sablon: Path) -> dict:
    import sablon_denetle as SD

    sablonlar = [sablon, *(yol for _, yol in SD.onceki_sablonlar(no, sablon.parent))]
    return girdi_izi([
        *ortak_kaynaklar(), *sablonlar, *(SD.zh_yan_yolu(yol) for yol in sablonlar),
        lotm.KAYNAK_ZH, *lotm.BOLUMLER_TR.glob("*.md"), *SD.SES_HARITALARI.glob("*.md"),
        BETIKLER / "sablon_denetle.py", BETIKLER / "ayrilmis.py", BETIKLER / "kapanis_denetle.py",
    ])


def ozet(rapor: str) -> tuple:
    """sablon_denetle raporunun ozet satirindan (HATA, UYARI)."""
    m = re.search(r"(\d+) HATA, (\d+) UYARI", rapor)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Ceviri oncesi hat.")
    ap.add_argument("no", type=int)
    ap.add_argument("--yeniden", action="store_true")
    ap.add_argument("--sadece-hazirlik", action="store_true",
                    help="yalniz hazirlik ve ses haritasi; sablon denetimi yok")
    a = ap.parse_args(argv)
    no = a.no

    dokum = HAZIRLIK / f"Ch_{no}_terimler.md"
    dizin = HAZIRLIK / "ayrilmis_dizin.md"
    sablon = SABLONLAR / f"Ch_{no}.md"
    onceki = SABLONLAR / f"Ch_{no - 1}.md"
    klasor = RAPOR / f"Ch_{no}"
    denetim = klasor / "sablon_denetimi.md"
    satirlar = [f"# {no}. bölüm — çeviri öncesi hattı", ""]

    # 1. hazirlik
    dokum_izi, dizin_izi = hazirlik_izleri()
    if a.yeniden or not guncel_mi(dokum, dokum_izi) or not guncel_mi(dizin, dizin_izi):
        print(f"hazirlik: calistir.sh hazirla {no} ...", flush=True)
        HAZIRLIK.mkdir(parents=True, exist_ok=True)
        iz_yaz(dokum, {})
        iz_yaz(dizin, {})
        p = subprocess.run(["bash", str(BETIKLER / "calistir.sh"), "hazirla", str(no)],
                           capture_output=True, text=True, cwd=BETIKLER)
        if p.returncode != 0 or not dokum.exists() or not dizin.exists():
            print(p.stdout[-2000:], p.stderr[-2000:], sep="\n")
            print("HATA: hazirlik uretilemedi")
            return 1
        if (dokum_izi, dizin_izi) != hazirlik_izleri():
            print("HATA: hazırlık sırasında girdiler değişti. Komutu yeniden çalıştırın.")
            return 1
        iz_yaz(dokum, dokum_izi)
        iz_yaz(dizin, dizin_izi)
    # Ses haritasi ozeti: bolumde gecen karakterlerin bu bolumdeki asamasi ve
    # girisleri (Ingilizce kaynaktan; ses_haritasi.py). Haritalar degisince yenilenir.
    ses = klasor / "ses_haritasi.md"
    try:
        import ses_haritasi as SH
        iz = girdi_izi([SH.YAN, SH.KLEIN, SH.KUYRUK, *lotm.KAYNAK_EN.glob("*.txt"),
                        BETIKLER / "ses_haritasi.py", BETIKLER / "lotm.py"])
        if a.yeniden or not guncel_mi(ses, iz):
            metin = SH.kaynak_metni(no, tr=False)
            if metin:
                klasor.mkdir(parents=True, exist_ok=True)
                lotm.atomik_yaz(ses, SH.tam(no, metin))
                iz_yaz(ses, iz)
    except Exception as e:  # yardimci cikti; hazirlik onsuz da yurur
        print(f"  UYARI: ses haritasi ozeti kurulamadi ({e})")
    satirlar += ["## Hazırlık", "Şablon üreticisine verilecekler:",
                 f"- {dokum}", f"- {dizin}"] + ([f"- {ses}"] if ses.exists() else []) + [
                 f"- {onceki}" if onceki.exists() else f"- (önceki şablon yok: {onceki.name})", ""]
    if a.sadece_hazirlik:
        print("\n".join(satirlar))
        return 0

    # 2. sablon
    satirlar.append("## Şablon")
    kod = 0
    if not sablon.exists():
        satirlar.append(f"BEKLIYOR  {sablon} — kaydedince bu komutu yeniden çalıştırın.")
    else:
        iz = sablon_izi(no, sablon)
        if a.yeniden or not guncel_mi(denetim, iz):
            print(f"sablon: sablon_denetle.py {sablon.name} ...", flush=True)
            klasor.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=klasor, prefix=".denetim-") as tmp:
                gecici = Path(tmp) / denetim.name
                p = subprocess.run([sys.executable, str(BETIKLER / "sablon_denetle.py"), str(sablon),
                                    "--sablonlar", str(SABLONLAR), "--cikti", str(gecici)],
                                   capture_output=True, text=True, cwd=BETIKLER)
                if p.returncode not in (0, 1) or not gecici.exists():
                    print(p.stdout[-2000:], p.stderr[-2000:], sep="\n")
                    print("HATA: sablon denetimi calismadi")
                    return 1
                if iz != sablon_izi(no, sablon):
                    print("HATA: şablon denetimi sırasında girdiler değişti. Komutu yeniden çalıştırın.")
                    return 1
                iz_yaz(denetim, {})
                os.replace(gecici, denetim)
                iz_yaz(denetim, iz)
        hata, uyari = ozet(denetim.read_text(encoding="utf-8"))
        if hata is None:
            satirlar.append(f"HATA      {denetim.name} — özet satırı okunamadı")
            kod = 1
        elif hata:
            durum, kod = "HATA", 1
            satirlar.append(f"{durum:9} {denetim.name} — {hata} HATA, {uyari} UYARI")
            satirlar.append("  Şablon verilmiş bir kararı değiştiriyor: çeviriden önce düzeltin.")
        else:
            durum = "UYARI" if uyari else "TEMIZ"
            satirlar.append(f"{durum:9} {denetim.name} — {hata} HATA, {uyari} UYARI")
            if uyari:
                satirlar.append("  Uyarılar karar değil aday: A.2'deki satır zaten sözlükte olabilir.")
            satirlar += ["", f"Çeviriden sonra: ./calistir.sh sonra {no} --otomatik"]

    rapor = "\n".join(satirlar) + "\n"
    if sablon.exists():
        lotm.atomik_yaz(klasor / "DURUM.md", rapor)
    print()
    print(rapor)
    return kod


if __name__ == "__main__":
    sys.exit(main())
