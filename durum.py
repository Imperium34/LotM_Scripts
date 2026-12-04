"""Bir bölümün durumunu veya işlem bekleyen ilk bölümü gösterir."""

from __future__ import annotations

import argparse
import os
import re
from collections import Counter
from pathlib import Path

import cevir
import inceleme_sunucu
import lotm
import once
import sonra
import takvim_denetle
from karar_yazimi import otomatik_gunluk


def _oku(yol: Path) -> str:
    try:
        return yol.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def _rapor_durumu(yol: Path, iz: dict) -> str:
    if not yol.is_file():
        return "eksik"
    return "güncel" if once.guncel_mi(yol, iz) else "eskimiş"


def hazirlik(no: int) -> tuple[str, str, str | None]:
    dokum = once.HAZIRLIK / f"Ch_{no}_terimler.md"
    dizin = once.HAZIRLIK / "ayrilmis_dizin.md"
    dokum_izi, dizin_izi = once.hazirlik_izleri()
    dokum_durumu = _rapor_durumu(dokum, dokum_izi)
    dizin_durumu = _rapor_durumu(dizin, dizin_izi)
    h = f"terim dökümü {dokum_durumu} · ayrılmış dizin {dizin_durumu}"
    sonraki = None if dokum_durumu == dizin_durumu == "güncel" else f"once {no}"

    sablon = once.SABLONLAR / f"Ch_{no}.md"
    denetim = once.RAPOR / f"Ch_{no}" / "sablon_denetimi.md"
    if not sablon.is_file():
        return h, "dosya eksik", sonraki or f"sablon {no}"
    s = f"{sablon.name} var"
    denetim_durumu = _rapor_durumu(denetim, once.sablon_izi(no, sablon))
    if denetim_durumu != "güncel":
        return h, f"{s} · denetim raporu {denetim_durumu}", f"once {no}"
    hata, uyari = once.ozet(_oku(denetim))
    if hata is None:
        return h, f"{s} · denetim raporunun özeti okunamadı", f"once {no} --yeniden"
    s += f" · denetim güncel ({hata} hata, {uyari} uyarı)"
    if hata:
        return h, f"{s} ({denetim})", f"once {no} --yeniden"
    return h, s, sonraki


def _isaretli_karar_sayisi(metin: str) -> int:
    return (sum(s["kabul"] or s["ret"] for s in sonra.inceleme_oku(metin))
            + sum(bool(u["geri"]) for u in sonra.uygulanan_oku(metin))
            + len(sonra.terimler_oku(metin)))


def inceleme(bolum: sonra.Bolum) -> tuple[str, str | None]:
    no = bolum.no
    yol = bolum.klasor / "5_inceleme.md"
    devam = f"sonra {no} --otomatik"
    if otomatik_gunluk(yol.resolve()).is_file():
        return "otomatik yazım yarım kaldı", devam
    dosya_var = yol.is_file()
    metin = _oku(yol) if dosya_var else ""
    if metin.strip():
        if inceleme_sunucu.Kip("sonra").islenmis(no):
            return "tamamlandı · kararlar işlendi", None
        acik = inceleme_sunucu.isaretsiz(metin)
        maddeler, _, _ = inceleme_sunucu.maddeler(metin)
        onay = sum(bool(m["on"]) and not m["onay"] for m in maddeler)
        celiskili = sum(m["kabul"] and m["ret"] for m in maddeler)
        bekleyenler = [f"{sayi} {etiket}" for sayi, etiket in (
            (acik, "işaretsiz madde"),
            (onay, "ön işaretli madde onay bekliyor"),
            (celiskili, "çelişkili karar"),
        ) if sayi]
        if bekleyenler:
            return "rapor hazır · " + ", ".join(bekleyenler), f"incele {no}"
        isaretli = _isaretli_karar_sayisi(metin)
        durum = (f"{isaretli} işaretli karar işlenmeyi bekliyor" if isaretli
                 else "karar gerektiren madde yok, kapanış bekliyor")
        return f"rapor hazır · {durum}", f"sonra {no} --kararlar"

    dosya = "inceleme dosyası boş" if dosya_var else "inceleme dosyası eksik"
    if (bolum.klasor / sonra.UYGULANDI).is_file():
        return f"{dosya} · önceki uygulama kaydı var", f"sonra {no} --bastan --otomatik"
    kayit = _oku(bolum.klasor / "DURUM.md")
    etiketler = {"TAMAM": "tamam", "BEKLIYOR": "çıktı bekliyor", "ESKIMIS": "eskimiş", "HATA": "hata"}
    durumlar = Counter(re.findall(r"^(TAMAM|BEKLIYOR|ESKIMIS|HATA) +", kayit, re.M))
    ozet = ", ".join(f"{durumlar[kod]} {etiket}" for kod, etiket in etiketler.items() if durumlar[kod])
    kayit = f"son model koşusu ({ozet})" if ozet else "model koşusu kaydı yok"
    return f"{dosya} · {kayit}", devam


def bolum_denetimi(bolum: sonra.Bolum) -> tuple[str, bool]:
    """Kayıtlı en son denetim ve yeniden denetim gerekip gerekmediği."""
    rapor = Path(os.environ.get("LOTM_BOLUM_RAPOR") or lotm.BETIK_KOK / "Reports" / "bolum")
    yollar = (rapor / f"Ch_{bolum.no}.txt", bolum.zincir)
    yol = max((p for p in yollar if p.is_file()), key=lambda p: p.stat().st_mtime_ns, default=None)
    if yol is None:
        return "rapor eksik", True
    kaynaklar = [bolum.dosya, bolum.sablon, lotm.SOZLUK_YOLU, lotm.KELIMELER, lotm.KAYNAK_ZH,
                  *lotm.KAYNAK_EN.glob("*.txt"), takvim_denetle.varsayilan_takvim_yolu(bolum.dosya.parent)]
    eskimis = once.bayat_mi(yol, kaynaklar)
    metin = _oku(yol)
    if not metin.strip():
        return f"rapor boş ({yol})", True
    sonuc = re.search(r"^\[bolum cikis=(\d+)\]$", metin, re.M)
    kod = int(sonuc.group(1)) if sonuc else None
    if kod is not None and kod > 1:
        durum = f"son denetim başarısız (çıkış {kod})"
        if eskimis:
            durum = f"rapor eskimiş · {durum}"
        return f"{durum} ({yol})", True
    if eskimis:
        return f"rapor eskimiş ({yol})", True
    dikkat = sum(1 for s in metin.splitlines() if sonra.DIKKAT.search(s) and not sonra.SESSIZ.search(s))
    if kod is None:
        return f"çıkış kodu kaydedilmemiş · {dikkat} dikkat satırı ({yol})", True
    durum = "bulgu var" if kod else "tamamlandı"
    return f"güncel · {durum} (çıkış {kod}, {dikkat} dikkat satırı) ({yol})", False


def ilk_bekleyen() -> sonra.Bolum | None:
    """Yayımlanmış bölümlerde açık veya uygulanmamış inceleme kararlarına bakılır."""
    kip = inceleme_sunucu.Kip("sonra")
    for no in range(1, lotm.SON_BOLUM + 1):
        b = sonra.Bolum(no, parti_boyu=6000)
        if not b.dosya.is_file():
            return b
        if kip.islenmis(no):
            continue
        inceleme = _oku(kip.yol(no))
        if (not sonra.yayim_tarihi_gecti(_oku(b.dosya))
                or inceleme_sunucu.isaretsiz(inceleme)
                or _isaretli_karar_sayisi(inceleme)):
            return b
    return None


def durumu_yaz(b: sonra.Bolum, *, denetim: bool) -> None:
    no = b.no
    h, s, komut = hazirlik(no)
    ceviri_var = b.dosya.is_file()
    if ceviri_var:
        tarih = takvim_denetle.tarih_oku(takvim_denetle.on_madde(_oku(b.dosya)).get("date"))
        ceviri = f"tamamlandı ({b.dosya.name})"
        if tarih:
            ceviri += f" · yayın tarihi {tarih:%Y-%m-%d %H:%M %z}"
        inceleme_durumu, komut = inceleme(b)
    else:
        klasor = cevir.RAPOR / f"Ch_{no}"
        ceviri = "bölüm dosyası eksik"
        if _oku(klasor / "cikti_ham.md").strip():
            ceviri += " · ham çıktı kayıtlı"
        elif _oku(klasor / "girdi.md").strip():
            ceviri += " · girdi kayıtlı"
        inceleme_durumu = "çeviriden sonra"
        komut = komut or f"cevir {no}"

    satirlar = [("Hazırlık", h), ("Şablon", s), ("Çeviri", ceviri), ("İnceleme", inceleme_durumu)]
    denetim_yenile = False
    if denetim:
        metin, denetim_yenile = bolum_denetimi(b) if ceviri_var else ("çeviriden sonra", False)
        satirlar.append(("Bölüm denetimi", metin))

    print(f"# Bölüm {no}\n")
    for ad, metin in satirlar:
        print(f"{ad:14}  {metin}")
    if komut or denetim_yenile:
        print()
    if komut:
        print(f"{'Sıradaki':14}  ./calistir.sh {komut}")
    if denetim_yenile:
        print(f"{'Denetim komutu':14}  ./calistir.sh bolum {no}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("no", type=int, nargs="?", metavar="BOLUM",
                    help="numara verilirse bölüm denetimi de gösterilir")
    no = ap.parse_args(argv).no
    if no is None:
        b = ilk_bekleyen()
        if b is None:
            print("İşlem bekleyen bölüm yok.")
            return 0
        durumu_yaz(b, denetim=False)
    else:
        if not 1 <= no <= lotm.SON_BOLUM:
            ap.error(f"bölüm numarası 1–{lotm.SON_BOLUM} arasında olmalı")
        durumu_yaz(sonra.Bolum(no, parti_boyu=6000), denetim=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
