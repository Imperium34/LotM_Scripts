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


def _oku(yol: Path) -> str:
    try:
        return yol.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def hazirlik(no: int) -> tuple[str, str, str]:
    dokum = once.HAZIRLIK / f"Ch_{no}_terimler.md"
    dizin = once.HAZIRLIK / "ayrilmis_dizin.md"
    hazir = all(once.guncel_mi(yol, iz) for yol, iz in zip((dokum, dizin), once.hazirlik_izleri()))
    h = "güncel" if hazir else "hazırlık eksik veya eskimiş"
    sonraki = f"once {no}" if not hazir else ""

    sablon = once.SABLONLAR / f"Ch_{no}.md"
    denetim = once.RAPOR / f"Ch_{no}" / "sablon_denetimi.md"
    if not sablon.is_file():
        return h, "şablon bekliyor", sonraki or f"sablon {no}"
    if not once.guncel_mi(denetim, once.sablon_izi(no, sablon)):
        return h, "denetim eksik veya eskimiş", f"once {no}"
    hata, uyari = once.ozet(_oku(denetim))
    if hata is None:
        return h, "denetim raporu okunamadı", f"once {no} --yeniden"
    if hata:
        return h, f"{hata} hata, {uyari} uyarı ({denetim})", f"once {no} --yeniden"
    return h, f"denetlendi, {uyari} uyarı", sonraki


def inceleme(bolum: sonra.Bolum) -> tuple[str, str | None]:
    no = bolum.no
    yol = bolum.klasor / "5_inceleme.md"
    if yol.is_file():
        if inceleme_sunucu.Kip("sonra").islenmis(no):
            return "kararlar işlendi", None
        metin = _oku(yol)
        acik = inceleme_sunucu.isaretsiz(metin)
        return f"kararlar bekliyor ({acik} işaretsiz madde)", f"incele {no}"
    satirlar = _oku(bolum.klasor / "DURUM.md").splitlines()
    durumlar = Counter(s.split()[0] for s in satirlar if re.match(r"^(TAMAM|BEKLIYOR|ESKIMIS|HATA) +", s))
    ozet = ", ".join(f"{sayi} {durum}" for durum, sayi in durumlar.items())
    metin = f"son model koşusu: {ozet}" if ozet else "model geçişleri bekliyor"
    if (bolum.klasor / sonra.UYGULANDI).exists():
        return "inceleme dosyası eksik, uygulama kaydı var", f"sonra {no} --bastan --otomatik"
    return metin, f"sonra {no} --otomatik"


def yayin(bolum: sonra.Bolum) -> str:
    rapor = Path(os.environ.get("LOTM_BOLUM_RAPOR") or lotm.BETIK_KOK / "Reports" / "bolum")
    yol = rapor / f"Ch_{bolum.no}.txt"
    if not yol.is_file():
        yol = bolum.zincir
    kaynaklar = [bolum.dosya, bolum.sablon, lotm.SOZLUK_YOLU, lotm.KELIMELER, lotm.KAYNAK_ZH,
                  *lotm.KAYNAK_EN.glob("*.txt"), takvim_denetle.varsayilan_takvim_yolu(bolum.dosya.parent)]
    if once.bayat_mi(yol, kaynaklar):
        return "denetim raporu eksik veya eskimiş"
    metin = _oku(yol)
    dikkat = sum(1 for s in metin.splitlines() if sonra.DIKKAT.search(s) and not sonra.SESSIZ.search(s))
    sonuc = re.search(r"^\[bolum cikis=(\d+)\]$", metin, re.M)
    if sonuc and sonuc.group(1) != "0":
        return f"son denetim çıkışı {sonuc.group(1)} ({yol})"
    return f"son denetim {dikkat} dikkat satırı içeriyor ({yol})"


def ilk_bekleyen() -> sonra.Bolum | None:
    """Yayımlanmış bölümlerde yalnızca işaret bekleyen inceleme maddelerine bakılır."""
    kip = inceleme_sunucu.Kip("sonra")
    for no in range(1, lotm.SON_BOLUM + 1):
        b = sonra.Bolum(no, parti_boyu=6000)
        if not b.dosya.is_file():
            return b
        if kip.islenmis(no):
            continue
        if not sonra.yayim_tarihi_gecti(_oku(b.dosya)) or inceleme_sunucu.isaretsiz(_oku(kip.yol(no))):
            return b
    return None


def durumu_yaz(b: sonra.Bolum, *, denetim: bool) -> None:
    no = b.no
    h, s, komut = hazirlik(no)
    print(f"# Bölüm {no}\n\nHazırlık  {h}\nŞablon    {s}")
    ceviri_var = b.dosya.is_file()
    if ceviri_var:
        tarih = takvim_denetle.tarih_oku(takvim_denetle.on_madde(_oku(b.dosya)).get("date"))
        print(f"Çeviri    {b.dosya.name} var" + (f", yayın {tarih:%Y-%m-%d %H:%M %z}" if tarih else ""))
        metin, komut = inceleme(b)
        print(f"İnceleme  {metin}")
    else:
        ham = cevir.RAPOR / f"Ch_{no}" / "cikti_ham.md"
        print("Çeviri    " + ("ham çıktı var, bölüm dosyası bekliyor" if _oku(ham).strip() else "bekliyor"))
        print("İnceleme  çeviriden sonra")
        komut = komut or f"cevir {no}"
    if denetim:
        print("Yayın     " + (yayin(b) if ceviri_var else "bölüm dosyası bekliyor"))
        komut = komut or f"bolum {no}"
    if komut:
        print(f"\nSıradaki  ./calistir.sh {komut}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("no", type=int, nargs="?", metavar="BOLUM",
                    help="numara verilmezse hazırlık, çeviri veya inceleme sırasına bakılır")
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
