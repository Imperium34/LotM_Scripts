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
import okundu
import once
import sablon_oneri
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
    kaynaklar = [bolum.dosya, bolum.sablon, lotm.SOZLUK_YOLU, lotm.KELIMELER, lotm.KABILIYET_YOLU, lotm.KAYNAK_ZH,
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


def sablon_onerileri(b: sonra.Bolum, *, inceleme_tamam: bool) -> tuple[str, str | None]:
    kip = inceleme_sunucu.Kip("sablon")
    yol = kip.yol(b.no)
    if not yol.is_file() and not (yol.parent / "sohbet.md").is_file():
        return "", None
    if not inceleme_tamam or not (b.klasor / sonra.KARARLAR_ISLENDI).is_file():
        return "sonra kararları işlendikten sonra", None

    komut = f"sablon {b.no}"
    if not yol.is_file():
        return "öneri raporu eksik", f"{komut} oneriler"
    maddeler = [m for m in sablon_oneri.maddeleri_oku(_oku(yol)) if m["sinif"] != "BILGI"]
    if any(m["kabul"] == m["ret"] for m in maddeler):
        return "öneriler inceleme bekliyor", f"{komut} incele"
    if not maddeler:
        return "karar gerektiren öneri yok", None
    if kip.islenmis(b.no):
        return "tamamlandı · kararlar işlendi", None
    return "öneri kararları işlenmeyi bekliyor", f"{komut} --kararlar"


def ilk_bekleyen() -> sonra.Bolum | None:
    """Çeviri, inceleme veya şablon önerisi bekleyen ilk bölüm."""
    kip = inceleme_sunucu.Kip("sonra")
    for no in range(1, lotm.SON_BOLUM + 1):
        b = sonra.Bolum(no, parti_boyu=6000)
        if not b.dosya.is_file():
            return b
        if kip.islenmis(no):
            if sablon_onerileri(b, inceleme_tamam=inceleme(b)[1] is None)[1]:
                return b
            continue
        rapor = _oku(kip.yol(no))
        if (not sonra.yayim_tarihi_gecti(_oku(b.dosya))
                or inceleme_sunucu.isaretsiz(rapor)
                or _isaretli_karar_sayisi(rapor)):
            return b
    return None


def bolum_adimi(b: sonra.Bolum) -> tuple[list[tuple[str, str]], str | None, str]:
    no = b.no
    h, s, komut = hazirlik(no)
    ceviri_var = b.dosya.is_file()
    if ceviri_var:
        tarih = takvim_denetle.tarih_oku(takvim_denetle.on_madde(_oku(b.dosya)).get("date"))
        ceviri = f"tamamlandı ({b.dosya.name})"
        if tarih:
            ceviri += f" · yayın tarihi {tarih:%Y-%m-%d %H:%M %z}"
        inceleme_durumu, komut = inceleme(b)
        adim = inceleme_durumu
    else:
        klasor = cevir.RAPOR / f"Ch_{no}"
        ceviri = "bölüm dosyası eksik"
        if _oku(klasor / "cikti_ham.md").strip():
            ceviri += " · ham çıktı kayıtlı"
        elif _oku(klasor / "girdi.md").strip():
            ceviri += " · girdi kayıtlı"
        inceleme_durumu = "çeviriden sonra"
        adim = {"once": f"{h} · {s}", "sablon": s}.get((komut or "").split(" ", 1)[0], ceviri)
        komut = komut or f"cevir {no}"

    satirlar = [("Hazırlık", h), ("Şablon", s), ("Çeviri", ceviri), ("İnceleme", inceleme_durumu)]
    oneriler, oneri_komutu = sablon_onerileri(b, inceleme_tamam=ceviri_var and komut is None)
    if oneriler:
        satirlar.append(("Şablon önerisi", oneriler))
        if oneri_komutu:
            komut, adim = oneri_komutu, oneriler
    return satirlar, komut, adim


def bekleyenleri_yaz() -> None:
    """Başlanmış bölümleri ve sıradaki eksik çeviriyi numara sırasıyla göster."""
    sablon_kipi = inceleme_sunucu.Kip("sablon")
    ilk_eksik_goruldu = False
    bulundu = False
    for no in range(1, lotm.SON_BOLUM + 1):
        b = sonra.Bolum(no, parti_boyu=6000)
        if not b.dosya.is_file():
            if ilk_eksik_goruldu and not (
                b.sablon.is_file()
                or b.klasor.is_dir()
                or (cevir.RAPOR / f"Ch_{no}").is_dir()
                or (once.RAPOR / f"Ch_{no}").is_dir()
                or (once.HAZIRLIK / f"Ch_{no}_terimler.md").is_file()
                or sablon_kipi.yol(no).parent.is_dir()
            ):
                continue
            ilk_eksik_goruldu = True
        _satirlar, komut, adim = bolum_adimi(b)
        if komut:
            bulundu = True
            print(f"{no:4}  {adim}\n      ./calistir.sh {komut}")
    if not bulundu:
        print("İşlem bekleyen bölüm yok.")


def durumu_yaz(b: sonra.Bolum, *, denetim: bool) -> None:
    no = b.no
    satirlar, komut, _adim = bolum_adimi(b)
    denetim_yenile = False
    if denetim:
        metin, denetim_yenile = bolum_denetimi(b) if b.dosya.is_file() else ("çeviriden sonra", False)
        konum = 4  # Hazırlık, şablon, çeviri ve incelemeden sonra.
        satirlar.insert(konum, ("Bölüm denetimi", metin))

    if b.dosya.is_file() and okundu.YOL.is_file():
        satirlar.append(("Elle okuma", okundu.bolum_satiri(no)))

    print(f"# Bölüm {no}\n")
    for ad, metin in satirlar:
        print(f"{ad:14}  {metin}")
    if komut or denetim_yenile:
        print()
    if komut:
        print(f"{'Sıradaki':14}  ./calistir.sh {komut}")
    if denetim_yenile:
        print(f"{'Denetim komutu':14}  ./calistir.sh bolum {no}")


def _inceleme_hazir(no: int) -> bool:
    yol = inceleme_sunucu.Kip("sonra").yol(no)
    return bool(_oku(yol).strip()) and not otomatik_gunluk(yol.resolve()).is_file()


def son_asamalar() -> list[tuple[list[str], int]]:
    """Şablonu, çevirisi ve inceleme raporu hazır olan en yüksek bölümler.

    Aynı bölümde buluşan aşamalar tek satırda birleşir."""
    olcutler = (
        ("şablon", lambda no: (once.SABLONLAR / f"Ch_{no}.md").is_file()),
        ("çeviri", lambda no: sonra.Bolum(no, parti_boyu=6000).dosya.is_file()),
        ("inceleme raporu", _inceleme_hazir),
    )
    gruplar: dict[int, list[str]] = {}
    for ad, var_mi in olcutler:
        no = next((n for n in range(lotm.SON_BOLUM, 0, -1) if var_mi(n)), None)
        if no is not None:
            gruplar.setdefault(no, []).append(ad)
    return [(adlar, no) for no, adlar in gruplar.items()]


def _birlestir(adlar: list[str]) -> str:
    return adlar[0] if len(adlar) == 1 else ", ".join(adlar[:-1]) + " ve " + adlar[-1]


def son_satirlari() -> list[str]:
    return [f"Son {_birlestir(adlar)}: {no}" for adlar, no in son_asamalar()]


def okuma_ozeti(*, okuma: bool = True) -> None:
    """Son aşamaları, elle okuma kaydı varsa kaldığın yeri ve yayımı yaklaşan
    okunmamışları göster."""
    satirlar = son_satirlari() + (okundu.ozet_satirlari() if okuma else [])
    if satirlar:
        print("\n" + "\n".join(satirlar))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("no", type=int, nargs="?", metavar="BOLUM",
                    help="numara verilirse bölüm denetimi de gösterilir")
    ap.add_argument("--bekleyen", action="store_true", help="işlem bekleyen bölümleri ve komutlarını listele")
    args = ap.parse_args(argv)
    no = args.no
    if args.bekleyen:
        if no is not None:
            ap.error("--bekleyen ile bölüm numarası birlikte kullanılamaz")
        bekleyenleri_yaz()
        okuma_ozeti()
        return 0
    if no is None:
        b = ilk_bekleyen()
        if b is None:
            print("İşlem bekleyen bölüm yok.")
        else:
            durumu_yaz(b, denetim=False)
        okuma_ozeti()
    else:
        if not 1 <= no <= lotm.SON_BOLUM:
            ap.error(f"bölüm numarası 1–{lotm.SON_BOLUM} arasında olmalı")
        durumu_yaz(sonra.Bolum(no, parti_boyu=6000), denetim=True)
        okuma_ozeti(okuma=False)  # bölümün kendi elle okuma satırı zaten var
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
