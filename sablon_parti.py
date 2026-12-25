#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sablon_parti.py -- birden cok bolumun sablonunu tek komutla, SIRAYLA uretir.

    sablon.py 166-167 --motor claude    sirayla uret, sonunda terim karsilastirmasi
    sablon.py 166-167 --kontrol         model yok: yalniz terim karsilastirmasi
    sablon.py 166-167 --kuru            model yok: plan (basliklar, Tarot sayimi, var olanlar)

Bolumler kosut degil art arda uretilir: her sablon bir oncekinin kurulu sablonunu
(<previous_template>) ve bekleyen onerilerini (bekleyen_teklifler.md) okur. Eksik
kalan tek sey onceki bolumun yayimlanmis cevirisidir. Bir bolum basarisiz olursa
parti durur; ayni komut yeniden verilince var olan sablonlar atlanir.

bekleyen_teklifler.md (tekli calistirmada da yazilir): son 20 bolumun words.md'ye
henuz islenmemis F / H / A.2 kararlarindan Cincesi bu bolumde gecenler ve G
girislerinden odemesi bu bolumde olanlar.

Karsilastirma -> Reports/sablon/parti_A-B.md: ayni Cinceye baska Turkce veren
sablonlar ve partinin yeni terimleri yan yana. Bulgular adaydir: ayni Cince
sozcuk iki anlamda geciyorsa fark dogru olabilir.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

BETIKLER = Path(__file__).resolve().parent
sys.path.insert(0, str(BETIKLER))

import lotm  # noqa: E402

ARALIK = re.compile(r"(\d+)-(\d+)")
GERI = 20  # sablon_denetle.GECMIS_ARALIGI ile ayni
EN_COK = 6
BEKLEYEN = "bekleyen_teklifler.md"


@dataclass
class Karar:
    no: int
    yer: str  # F | H | A.1 | A.2 | B
    zh: frozenset
    tr: tuple
    en: tuple
    satir: str
    yeni: bool


def _f_karari(no: int, yer: str, satir: str, degisir: bool) -> Karar | None:
    import sablon_denetle as SD
    import sablon_oneri as O
    m = O.F_SATIRI.match(satir)
    if not m:
        return None
    zh = frozenset(SD.zh_hucre(m.group(3).split(";")[0]))
    tr = tuple(t.strip().rstrip("-") for t in m.group(1).split(" / ") if t.strip())
    return Karar(no, yer, zh, tr, (m.group(2).strip(),), satir, not degisir) if zh and tr else None


def kararlar(no: int) -> list[Karar]:
    """Kurulu sablonun tablo satirlari ve sohbet.md'nin F / H onerileri."""
    import sablon as SB
    import sablon_denetle as SD
    import sablon_oneri as O
    yol = SB.SABLONLAR / f"Ch_{no}.md"
    if not yol.is_file():
        return []
    out = []
    for s in SD.sablon_satirlari(lotm.metin_oku(yol), SD.zh_yan_oku(SD.zh_yan_yolu(yol))):
        if s.zh and s.tr:
            out.append(Karar(no, s.bolum, frozenset(s.zh), tuple(s.tr), tuple(s.en), "", s.bolum == "A.2"))
    b = O.bolumler(SB._oku_metin(SB.RAPOR / f"Ch_{no}" / "sohbet.md"))
    for yer, satirlar in (("F", O.f_satirlari(O.kod_ve_not(b.get("F", ""))[0])),
                          ("H", O.h_secenekleri(b.get("H", ""))[::2])):  # H: ilk secenek sablonunki
        for _baslik, satir, degisir, _neden in satirlar:
            if k := _f_karari(no, yer, satir, degisir):
                out.append(k)
    return out


def bekleyen_bolumler(no: int) -> list[int]:
    """Sablonu kurulu, onerileri henuz words.md'ye islenmemis onceki bolumler."""
    import sablon as SB
    import sablon_oneri as O
    return [n for n in range(max(1, no - GERI), no)
            if (SB.SABLONLAR / f"Ch_{n}.md").is_file()
            and (SB.RAPOR / f"Ch_{n}" / "sohbet.md").is_file()
            and not (SB.RAPOR / f"Ch_{n}" / O.ISARET).exists()]


def bekleyen_metni(no: int, zh_metin: str) -> str:
    """bekleyen_teklifler.md; bu bolume dusen bir sey yoksa ''."""
    import sablon as SB
    import sablon_oneri as O
    terim, yanki = [], []
    for n in bekleyen_bolumler(no):
        hazir, metin = O.bolum_durumu(n)
        gorulen: set = set()
        # Once F / H (notlu satir), sonra yalniz A.2'de kalanlar.
        for k in sorted((k for k in kararlar(n) if k.yer in ("F", "H", "A.2")),
                        key=lambda k: "FHA".index(k.yer[0])):
            if not any(z in zh_metin for z in k.zh) or k.zh & gorulen:
                continue
            gorulen |= k.zh
            satir = k.satir or f"- **{' / '.join(k.tr)}** — {' / '.join(k.en)} ({'/'.join(sorted(k.zh))})"
            if hazir and not O.metinde_mi(satir, metin):
                continue  # ceviri ya da sonra karsiligi degistirmis
            terim.append(f"{satir}  [{n}, {k.yer}]")
        g = O.bolumler(SB._oku_metin(SB.RAPOR / f"Ch_{n}" / "sohbet.md")).get("G", "")
        for _baslik, blok in O.g_girisleri(O.kod_ve_not(g)[0]):
            if any(re.search(rf"(?<!\d){no} ¶", s) for s in blok.splitlines() if "**Ödeme:**" in s):
                yanki.append(f"[{n}]\n{blok}")
    if not terim and not yanki:
        return ""
    bol = [f"# Bekleyen teklifler — Bölüm {no}",
           "Önceki şablonların words.md'ye ve Yankı Defteri'ne henüz işlenmemiş kararları; köşeli ayraçta "
           "bölüm ve yer. Yayımlanmış bir bölümün metni bunlardan ayrılıyorsa yayımlanmış metin geçerlidir."]
    if terim:
        bol += ["## Terimler",
                "Aynı kavram bu bölümde geçiyorsa karşılığı aynen A.1'e yaz; F'de ya da H'de yeniden önerme. "
                "Çince sözcük burada başka bir anlamdaysa ya da kaynak karşılığı yanlış gösteriyorsa farklı "
                "karar ver ve gerekçesini tarama makbuzunda bölüm numarasıyla yaz.",
                "\n".join(terim)]
    if yanki:
        bol += ["## Ödemesi bu bölümde olan yankılar",
                "Donmuş dizeleri B'ye al; aynı girişi G'de yeniden önerme.", "\n\n".join(yanki)]
    return "\n\n".join(bol) + "\n"


def bekleyen_yaz(no: int, klasor: Path, kaynak: str) -> None:
    zh = "\n".join(s[4:] for s in kaynak.splitlines() if s.startswith("ZH: "))
    metin = bekleyen_metni(no, zh)
    if metin:
        lotm.atomik_yaz(klasor / BEKLEYEN, metin)
    else:
        (klasor / BEKLEYEN).unlink(missing_ok=True)


def celiskiler(liste: list[Karar], bolumler: set, kay) -> list[tuple]:
    """[(ortak Cince, onceki, sonraki)]: ayri bolumlerde ayni Cinceye baska Turkce.
    En az bir taraf yeni karar, en az bir taraf partidedir; ayni cift bir kez."""
    import sablon_denetle as SD
    out, gorulen = [], set()
    bicim = {id(k): SD._aynen_ac(k.tr, k.en) for k in liste}
    sirali = sorted(liste, key=lambda k: k.no)
    for i, a in enumerate(sirali):
        for b in sirali[i + 1:]:
            ortak = a.zh & b.zh
            if a.no == b.no or not ortak or not (a.yeni or b.yeni) or not {a.no, b.no} & bolumler:
                continue
            if SD.ayni_karar(bicim[id(a)], bicim[id(b)], kay):
                continue
            iz = (a.no, b.no, tuple(sorted(ortak)))
            if iz not in gorulen:
                gorulen.add(iz)
                out.append((sorted(ortak), a, b))
    return out


def rapor(bolumler: list[int]) -> tuple[Path, int]:
    import sablon as SB
    import sablon_denetle as SD
    var = [n for n in bolumler if (SB.SABLONLAR / f"Ch_{n}.md").is_file()]
    eksik = [n for n in bolumler if n not in var]
    liste = [k for n in [*bekleyen_bolumler(bolumler[0]), *var] for k in kararlar(n)]
    bulgu = celiskiler(liste, set(var), SD.yukle(bolumler[-1] + 1, SB.SABLONLAR))
    md = [f"# Parti karşılaştırması — {bolumler[0]}-{bolumler[-1]}", ""]
    if eksik:
        md += [f"Şablonu olmayan bölümler karşılaştırılmadı: {', '.join(map(str, eksik))}", ""]
    md += ["## Aynı Çince, farklı Türkçe", "",
           "Aday listesi: Çince sözcük iki anlamda geçiyorsa fark doğru olabilir.", ""]
    md += [f"- {' / '.join(zh)}: **{' / '.join(a.tr)}** ({a.no} {a.yer}) ↔ **{' / '.join(b.tr)}** ({b.no} {b.yer})"
           for zh, a, b in bulgu] or ["_yok_"]
    md += ["", "## Partinin yeni terimleri", ""]
    for n in var:
        yeni = {k.zh: k for k in liste if k.no == n and k.yeni}
        md += [f"### {n}", ""]
        md += [f"- {' / '.join(sorted(k.zh))} → {' / '.join(k.tr)}  ({k.yer})" for k in yeni.values()] or ["_yok_"]
        md += [""]
    yol = SB.RAPOR / f"parti_{bolumler[0]}-{bolumler[-1]}.md"
    lotm.atomik_yaz(yol, "\n".join(md))
    print(f"\nTerim karşılaştırması: {len(bulgu)} çelişki adayı -> {yol}")
    for zh, a, b in bulgu:
        print(f"  {' / '.join(zh)}: {' / '.join(a.tr)} ({a.no}) ↔ {' / '.join(b.tr)} ({b.no})")
    return yol, len(bulgu)


def main(argv: list[str]) -> int:
    import sablon as SB
    ap = argparse.ArgumentParser(prog="sablon.py A-B", description="Birden cok sablonu sirayla uretir.")
    ap.add_argument("aralik")
    ap.add_argument("--motor", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--sure", type=int, default=None, help="bolum basina saniye")
    ap.add_argument("--uzerine-yaz", action="store_true", help="var olan sablonlari atlama, yeniden uret")
    ap.add_argument("--tarot-tamam", action="store_true", help="Tarot bolumlerinde durma")
    ap.add_argument("--kuru", action="store_true", help="yalniz plan; model yok")
    ap.add_argument("--kontrol", action="store_true", help="yalniz terim karsilastirmasi; model yok")
    a = ap.parse_args(argv)
    bas, son = map(int, ARALIK.fullmatch(a.aralik).groups())
    bolumler = list(range(bas, son + 1))
    if not 2 <= len(bolumler) <= EN_COK:
        ap.error(f"aralik 2-{EN_COK} bolum olmali")
    if a.kontrol:
        rapor(bolumler)
        return 0

    secenek = []
    for ad in ("motor", "model", "sure"):
        if (deger := getattr(a, ad)) is not None:
            secenek += [f"--{ad}", str(deger)]
    if a.uzerine_yaz:
        secenek.append("--uzerine-yaz")
    if a.tarot_tamam:
        secenek.append("--tarot-tamam")
    cozulen = SB._arguman_cozumle([str(bas), *secenek])

    print(f"Parti {bas}-{son} · {cozulen.motor} ({cozulen.model}) · sırayla")
    yapilacak, tarot = [], []
    for n in bolumler:
        try:
            metin = SB.kaynak_metni(n)
        except FileNotFoundError as e:
            print(f"HATA: {e}")
            return 1
        baslik = next((s[4:] for s in metin.splitlines() if s.startswith("EN: ")), "")[:70]
        puan = sum(SB.tarot_puani(metin).values())
        var = (SB.SABLONLAR / f"Ch_{n}.md").is_file() and not a.uzerine_yaz
        if not var:
            yapilacak.append(n)
            if puan >= SB.TAROT_ESIK:
                tarot.append(n)
        print(f"  {n}  {baslik}  [Tarot {puan}]" + ("  şablonu var, atlanır" if var else ""))
    if not (SB.SABLONLAR / f"Ch_{bas - 1}.md").is_file():
        print(f"{'UYARI' if a.kuru else 'HATA'}: {bas - 1}. bölümün şablonu henüz kurulu değil; "
              "parti onu okuyarak başlar.")
        if not a.kuru:
            return 1
    if tarot and not a.tarot_tamam:
        print(f"{'UYARI' if a.kuru else 'HATA'}: Tarot toplantısı olabilir: {', '.join(map(str, tarot))}. "
              "Tek başına üretin ya da --tarot-tamam verin.")
        if not a.kuru:
            return 1
    if a.kuru:
        return 0

    for i, n in enumerate(yapilacak, 1):
        print(f"\n=== {n} ({i}/{len(yapilacak)}) ===", flush=True)
        kod = SB.main([str(n), *secenek])
        if kod:
            print(f"HATA: parti {n}. bölümde durdu; sonrakiler üretilmedi. "
                  f"Düzeltince aynı komut kalan yerden sürer (var olanlar atlanır).")
            return kod
    rapor(bolumler)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
