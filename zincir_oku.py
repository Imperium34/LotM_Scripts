#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
zincir_oku.py -- 'calistir.sh hepsi --otomatik'in ikinci yarisi: zincir
ciktisini bir modele okutur, kesin duzeltmeleri betiklerle uygular.

UST DUZEY SORU: "Bu haftaki tam zincirde yeni ne var, ne duzeltildi?"

Iki is, bu sirayla:
    duzeltme   YALNIZ deterministik duzelticiler, duzelt.py ile (sapka,
               lint, bicim, belgeler, ciltler; takvim haric): her biri yalniz
               KESIN duzeltmeyi yazar, ELLE'ye dokunmaz. Yazmadan once
               LotM/yedek/<tarih>/duzelt-<saat>/'e yedek alinir. Model metin
               yazmaz. Her sey commit'siz kalir: 'git diff' ile okuyup siz
               commit'lersiniz.
    okuma      Tools/Prompts/zincir-okuma-istemi.md + Tools/bilinen.md +
               uygulanan duzeltmeler + zincir ciktisi -> claude -p ->
               Reports/haftalik/<tarih>.md. Model yalniz okuyan denetcileri
               calistirabilir (sonra.py triyajiyla ayni izinler).

Bilinen defteri (Tools/bilinen.md): "bu bulgu bilinen / yanlis pozitif"
dediginiz maddeler. Elle yazilir; rapor her seferinde yalniz deftere ve
fark.py'nin "yeni"lerine gore konusur. Eskiden istemin icindeki elle
tutulan anlik goruntu bu isi yapiyordu ve bir ayda bayatladi.

Kullanim:
    zincir_oku.py Reports/haftalik/2026-10-26_zincir.txt
    zincir_oku.py <cikti> --kuru       duzelticileri calistirma, yalniz oku
    zincir_oku.py <cikti> --model opus
"""

from __future__ import annotations

import argparse
import fcntl
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BETIKLER = Path(__file__).resolve().parent
sys.path.insert(0, str(BETIKLER))

import sonra  # noqa: E402  (yurut, TRIYAJ_ARACLARI, MOTORLAR, motor_sec)

KOK = Path(os.environ.get("LOTM_KOK") or BETIKLER.parent)
SITE = KOK / "Imperium34.github.io"
ISTEM = KOK / "Tools" / "Prompts" / "zincir-okuma-istemi.md"
BILINEN = Path(os.environ.get("LOTM_BILINEN") or KOK / "Tools" / "bilinen.md")
# cevir.py'nin tik defteri: DURUM NOTU'larindaki "Yeni tik" satirlari.
TIKLER = Path(os.environ.get("LOTM_TIKLER") or KOK / "Tools" / "tikler.md")
RAPOR = Path(os.environ.get("LOTM_HAFTALIK") or BETIKLER / "Reports" / "haftalik")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def calistir(komut: list, cwd: Path = BETIKLER) -> tuple[int, str]:
    try:
        p = subprocess.run(komut, capture_output=True, text=True, cwd=cwd)
    except OSError as e:
        return 1, str(e)
    cikti = ANSI.sub("", p.stdout + (("\n" + p.stderr) if p.stderr.strip() else "")).strip()
    if p.returncode != 0:
        cikti = f"{cikti}\n(çıkış kodu: {p.returncode})".strip()
    return p.returncode if p.returncode >= 0 else 128 - p.returncode, cikti


# Haftalik zincirin yazdigi adimlar. 'takvim' bilerek disarida: yayin
# tarihini degistirir, o karar elle verilir (./calistir.sh duzelt takvim).
HAFTALIK_ADIMLAR = ["sapka", "lint", "bicim", "belgeler", "ciltler"]


def duzelt() -> tuple[int, str]:
    """
    Deterministik duzelticiler, tek komutla: duzelt.py (fark + yedek +
    yazma). Ciktisi -- adim sayilari, kelime duzeyinde fark, yedek klasoru,
    elle kalanlar -- oldugu gibi modele gider; ayri ayri betik ciktisi
    toplamaya gerek kalmaz.
    """
    kod, cikti = calistir(["python3", "duzelt.py", *HAFTALIK_ADIMLAR, "--uygula", "--evet"])
    out = [cikti]
    _, fark = calistir(["git", "diff", "--stat"], cwd=SITE)
    out.append("site git diff --stat:\n" + (fark or "(değişiklik yok)"))
    _, fark = calistir(["git", "diff", "--stat", "--", "Voice_Maps", "Prompts"], cwd=KOK / "Tools")
    out.append("Tools git diff --stat (belgeler):\n" + (fark or "(değişiklik yok)"))
    return kod, "\n\n".join(out)


def girdi_baglami() -> str:
    bilinen = BILINEN.read_text(encoding="utf-8").strip() if BILINEN.exists() else "(defter yok)"
    tikler = TIKLER.read_text(encoding="utf-8").strip() if TIKLER.exists() else "(defter yok)"
    return (f"{ISTEM.read_text(encoding='utf-8').rstrip()}\n\n---\n\n"
            f"<bilinen>\n{bilinen}\n</bilinen>\n\n"
            f"<tikler>\n{tikler}\n</tikler>\n\n")


def zincir_calistir(hedef: Path, kuru: bool) -> int:
    komut = ["bash", str(BETIKLER / "calistir.sh"), "hepsi", "--kati", "--etiket-kati"]
    if kuru:
        komut.append("--kuru")
    ortam = dict(os.environ, PYTHONUNBUFFERED="1")
    with tempfile.TemporaryDirectory(dir=hedef.parent, prefix=".zincir-") as dizin:
        gecici = Path(dizin) / hedef.name
        with gecici.open("wb") as cikti:
            with subprocess.Popen(komut, env=ortam, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as surec:
                for parca in iter(lambda: surec.stdout.read1(65536), b""):
                    cikti.write(parca)
                    sys.stdout.buffer.write(parca)
                    sys.stdout.buffer.flush()
        gecici.replace(hedef)
    return surec.returncode if surec.returncode >= 0 else 128 - surec.returncode


def oku(a, zincir_metni: str, baglam: str, rapor: Path, tarih: str) -> int:
    kod, duzeltmeler = (0, "(kuru çalıştırma: düzeltici çalıştırılmadı)") if a.kuru else duzelt()
    print(duzeltmeler)
    girdi = rapor / f"{tarih}_girdi.md"
    cikti = rapor / f"{tarih}.md"
    sonra.lotm.atomik_yaz(girdi, baglam +
                         f"<uygulanan_duzeltmeler>\n{duzeltmeler}\n</uygulanan_duzeltmeler>\n\n"
                         f"<zincir_ciktisi>\n{ANSI.sub('', zincir_metni).rstrip()}\n</zincir_ciktisi>\n")
    motor = sonra.motor_sec("zincir", {"zincir": a.motor} if a.motor else None)
    if not sonra.yurut(girdi, cikti, a.model, a.sure, sonra.TRIYAJ_ARACLARI, motor=motor):
        print(f"okuma yapilamadi; girdi hazir: {girdi}")
        return kod or 1
    print(f"rapor: {cikti}")
    return kod


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Haftalık denetimi ve okumayı çalıştır", allow_abbrev=False)
    kip = ap.add_mutually_exclusive_group(required=True)
    kip.add_argument("zincir", type=Path, nargs="?", help="kaydedilmiş hepsi çıktısı")
    kip.add_argument("--otomatik", action="store_true", help="önce hepsi zincirini çalıştır")
    ap.add_argument("--kuru", action="store_true", help="kaynak dosyalarına yazmadan rapor üret")
    ap.add_argument("--model")
    ap.add_argument("--motor", choices=sonra.MOTORLAR, help="okuma motoru (varsayilan: claude / LOTM_MOTOR_ZINCIR)")
    ap.add_argument("--sure", type=int, default=1800, help="model çağrısının saniye cinsinden zaman aşımı")
    a = ap.parse_args(argv)
    if a.sure <= 0:
        ap.error("--sure pozitif olmalı")

    if a.zincir is not None and not a.zincir.is_file():
        print(f"HATA: zincir çıktısı yok: {a.zincir}")
        return 1
    if not ISTEM.is_file():
        print(f"HATA: istem yok: {ISTEM}")
        return 1
    try:
        baglam = girdi_baglami()
        tarih = time.strftime("%Y-%m-%d")
        if not a.otomatik:
            zincir_metni = a.zincir.read_text(encoding="utf-8")
            RAPOR.mkdir(parents=True, exist_ok=True)
            return oku(a, zincir_metni, baglam, RAPOR, tarih)

        rapor = RAPOR / "kuru" if a.kuru else RAPOR
        rapor.mkdir(parents=True, exist_ok=True)
        with (RAPOR / ".haftalik.lock").open("a") as kilit:
            try:
                fcntl.flock(kilit, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print(f"HATA: {RAPOR} için haftalık zincir zaten çalışıyor.", file=sys.stderr)
                return 2
            zincir_yolu = rapor / f"{tarih}_zincir.txt"
            kod = zincir_calistir(zincir_yolu, a.kuru)
            if kod:
                print(f"HATA: haftalık denetim başarısız (çıkış {kod}). Rapor: {zincir_yolu}", file=sys.stderr)
                return kod
            zincir_metni = zincir_yolu.read_text(encoding="utf-8", errors="replace")
            return oku(a, zincir_metni, baglam, rapor, tarih)
    except (OSError, UnicodeError) as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
