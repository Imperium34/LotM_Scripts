#!/usr/bin/env python3
"""Elle okunan bölümlerin kaydı ve yayıma yaklaşan okunmamış bölümler.

Kayıt Tools/okundu.json içinde ({"bolumler": {"N": "YYYY-AA-GG"}}). Telefon
okuru ve durum komutu aynı kaydı kullanır.

  ./calistir.sh okundu                 kaldığın yer ve yaklaşan okunmamışlar
  ./calistir.sh okundu 1-99 105        bölümleri okundu işaretle
  ./calistir.sh okundu 105 --geri      işareti kaldır
"""

from __future__ import annotations

import argparse
import json
import os
import re
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import lotm
import takvim_denetle

YOL = Path(os.environ.get("LOTM_OKUNDU") or lotm.KOK / "Tools" / "okundu.json")
UYARI_GUNU = 10
_KILIT = threading.Lock()


def oku(yol: Path | None = None) -> dict[int, str]:
    yol = yol or YOL
    try:
        veri = json.loads(Path(yol).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    bolumler = veri.get("bolumler") if isinstance(veri, dict) else None
    if not isinstance(bolumler, dict):
        raise ValueError(f"Okuma kaydı okunamadı: {yol}")
    return {int(no): str(t) for no, t in bolumler.items() if str(no).isdigit()}


def _yaz(yol: Path, kayit: dict[int, str]) -> None:
    veri = {"bolumler": {str(no): kayit[no] for no in sorted(kayit)}}
    Path(yol).parent.mkdir(parents=True, exist_ok=True)
    lotm.atomik_yaz(yol, json.dumps(veri, ensure_ascii=False, indent=1) + "\n")


def isaretle(nolar, okundu: bool = True, *, yol: Path | None = None, gun: date | None = None) -> dict[int, str]:
    """Bölümleri işaretler veya işaretlerini kaldırır; güncel kaydı döndürür."""
    yol = yol or YOL
    with _KILIT:
        kayit = oku(yol)
        damga = (gun or date.today()).isoformat()
        for no in nolar:
            if okundu:
                kayit.setdefault(int(no), damga)
            else:
                kayit.pop(int(no), None)
        _yaz(yol, kayit)
        return kayit


def okuma_yeri(kayit: dict[int, str], mevcut) -> int | None:
    """Mevcut bölümler arasında okunmamış ilk bölüm (kaldığın yer)."""
    return next((no for no in sorted(mevcut) if no not in kayit), None)


def mevcut_bolumler(klasor: Path | None = None) -> list[int]:
    klasor = klasor or lotm.BOLUMLER_TR
    return sorted(int(p.stem) for p in Path(klasor).glob("[0-9][0-9][0-9][0-9].md") if int(p.stem) > 0)


def yayim_tarihi(no: int, klasor: Path | None = None) -> datetime | None:
    yol = Path(klasor or lotm.BOLUMLER_TR) / f"{no:04d}.md"
    try:
        metin = yol.read_text(encoding="utf-8").lstrip("﻿")
    except (FileNotFoundError, UnicodeError):
        return None
    t = takvim_denetle.tarih_oku(takvim_denetle.on_madde(metin).get("date"))
    if t is not None and t.tzinfo is None:
        t = t.replace(tzinfo=timezone(timedelta(hours=3)))
    return t


def yaklasan_okunmamislar(gun: int = UYARI_GUNU, *, simdi: datetime | None = None,
                          yol: Path | None = None, klasor: Path | None = None) -> list[tuple[int, datetime]]:
    """Yayımı `gun` gün içinde olan (ya da geçmiş) okunmamış bölümler."""
    simdi = simdi or datetime.now(timezone.utc)
    sinir = simdi + timedelta(days=gun)
    kayit = oku(yol)
    sonuc = []
    for no in mevcut_bolumler(klasor):
        if no in kayit:
            continue
        t = yayim_tarihi(no, klasor)
        if t is not None and t <= sinir:
            sonuc.append((no, t))
    return sonuc


def ozet_satirlari(gun: int = UYARI_GUNU, *, simdi: datetime | None = None,
                   yol: Path | None = None, klasor: Path | None = None) -> list[str]:
    try:
        kayit = oku(yol)
    except ValueError as hata:
        return [f"Elle okuma: {hata}"]
    if not kayit:
        return []
    simdi = simdi or datetime.now(timezone.utc)
    yer = okuma_yeri(kayit, mevcut_bolumler(klasor))
    satirlar = [f"Elle okuma: kaldığın yer {yer}" if yer else "Elle okuma: bütün bölümler okundu"]
    yakin = yaklasan_okunmamislar(gun, simdi=simdi, yol=yol, klasor=klasor)
    if yakin:
        parca = ", ".join(
            f"{no} ({'yayımlandı' if t <= simdi else t.strftime('%d.%m')})" for no, t in yakin[:12]
        ) + (f" … +{len(yakin) - 12}" if len(yakin) > 12 else "")
        satirlar.append(f"UYARI: yayımına {gun} günden az kalan okunmamış bölüm: {parca}")
    return satirlar


def bolum_satiri(no: int, *, yol: Path | None = None, klasor: Path | None = None) -> str:
    try:
        kayit = oku(yol)
    except ValueError as hata:
        return str(hata)
    t = yayim_tarihi(no, klasor)
    yayim = f"yayım {t:%d.%m.%Y}" if t else "yayım tarihi yok"
    return f"okundu ({kayit[no]})" if no in kayit else f"okunmadı · {yayim}"


def _araliklar(degerler) -> list[int]:
    nolar = []
    for d in degerler:
        for parca in str(d).split(","):
            m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", parca)
            if not m:
                raise argparse.ArgumentTypeError(f"geçersiz bölüm: {parca}")
            bas, son = int(m[1]), int(m[2] or m[1])
            if not 1 <= bas <= son <= lotm.SON_BOLUM:
                raise argparse.ArgumentTypeError(f"geçersiz aralık: {parca}")
            nolar.extend(range(bas, son + 1))
    return nolar


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bolumler", nargs="*", help="N, A-B veya virgüllü liste")
    ap.add_argument("--geri", action="store_true", help="okundu işaretini kaldır")
    ap.add_argument("--gun", type=int, default=UYARI_GUNU, help=f"uyarı eşiği, gün (varsayılan {UYARI_GUNU})")
    a = ap.parse_args(argv)
    if a.bolumler:
        try:
            nolar = _araliklar(a.bolumler)
        except argparse.ArgumentTypeError as hata:
            ap.error(str(hata))
        kayit = isaretle(nolar, not a.geri)
        print(f"{len(nolar)} bölüm {'işaretten çıkarıldı' if a.geri else 'okundu işaretlendi'} "
              f"({len(kayit)} okunmuş) · {YOL}")
    elif a.geri:
        ap.error("--geri için bölüm numarası gerekli")
    satirlar = ozet_satirlari(a.gun)
    print("\n".join(satirlar) if satirlar else "Henüz okundu işareti yok.")
    return 1 if any(s.startswith("UYARI") for s in satirlar) else 0


if __name__ == "__main__":
    raise SystemExit(main())
