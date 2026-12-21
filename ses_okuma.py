#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ses_okuma.py -- karakter sesi okuması: bir karakterin repliklerini aralık boyunca
toplar, ses haritasının aşamalarına böler (kavis modu). Model çağırmaz; çıktı
bir okuyucu modele verilecek demettir.

UST DUZEY SORU: "Bu karakterin sesi bir aşama içinde kayıyor mu, aşama
geçişleri yumuşak mı?" (21 Ara, Sherlock ses testinden genelleştirildi.)

Kullanim (Scripts/ icinden):
    python3 ses_okuma.py kavis "Audrey" 1-147        demet: Reports/ses_okuma/kavis_<ad>_<aralik>/demet.md
    python3 ses_okuma.py kavis "Audrey" 1-147 --tavan 4 --butce 60
    python3 ses_okuma.py kavis "Audrey" 1-147 --calistir [--motor claude|codex|antigravity] [--model M]
                                                     okuyucu: Tools/Prompts/lotm_ses_okuma.md + demet -> cikti.md

Atif sezgisi: yayımlanmış TR'de aynı kişinin hareketi ile repliği tek paragraftadır
(cekirdek 2.3). Paragrafın ilk tırnağından önceki anlatıda geçen son haritalı ad
(yoksa tırnaktan sonraki ilk ad) konuşmacı sayılır. Yanlış atıf olabilir: okuyucu
modele "atıf şüpheliyse atla" denir. Klein için Klein.md maskeleri ayrı iş (sonra).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BETIKLER = Path(__file__).resolve().parent
sys.path.insert(0, str(BETIKLER)); sys.path.insert(0, str(BETIKLER / "harita"))
import lotm  # noqa: E402
import ses_haritasi as H  # noqa: E402
from gruplar import gruplar  # noqa: E402

RAPOR = BETIKLER / "Reports" / "ses_okuma"
ISTEM = BETIKLER.parent / "Tools" / "Prompts" / "lotm_ses_okuma.md"
TIRNAK = re.compile(r'"[^"]*"?')


def karakter_bul(ad: str) -> tuple:
    """Side_Character_Maps.md'de basliginda ad gecen ilk giris: (baslik, govde, anahtarlar)."""
    metin = H.YAN.read_text(encoding="utf-8")
    hepsi = H.bolumle(metin, "###")
    adaylar = ([(b, g) for b, g in hepsi if b.lower().startswith(ad.lower())]
               or [(b, g) for b, g in hepsi if ad.lower() in b.split("`")[0].lower()])
    if not adaylar:
        sys.exit(f"HATA: '{ad}' Side_Character_Maps.md basliklarinda yok")
    if len(adaylar) > 1:
        print("UYARI: birden cok eslesme, ilki alindi: " + " | ".join(b.split('`')[0].strip() for b, _ in adaylar))
    baslik, gov = adaylar[0]
    bas_gov = re.split(r"^## |^#{4,5} ", gov, maxsplit=1, flags=re.M)[0]
    eslesme = re.search(r"^\*\*Eşleşme:\*\* (.+)$", bas_gov, re.M)
    anahtar = ([a.strip() for a in eslesme.group(1).split("/") if a.strip()] if eslesme
               else H.anahtarlar(baslik))
    return baslik.split("`")[0].strip(), gov.split("\n## ", 1)[0], anahtar


_TUM = None
# Yönelme/belirtme/bulunma/ayrılma/vasıta ekli ad özne değildir; ilgi eki (Audrey'nin) özne sayılır.
UNVAN = re.compile(r"(?:\s+(?:Hanımefendi|Beyefendi|Hanım|Bey|Efendi))+(?=['\s,.!?…]|$)")
# yan cümle sonu (görünce, verirken, dinledikten sonra): özne bundan sonra gelir
YAN_CUMLE = re.compile(r"\b\w+(?:ken|[ıiuü]nce|[ea]nce|[ıa]nca|dikten sonra|dıktan sonra|tikten sonra|tıktan sonra)\b[,]?|\b\w+[aeıiuü]r \w+m[ae]z\b[,]?")
ILGI_EKI = re.compile(r"'(?:n?[ıiuü]n|n[ıiuü]n)\b")
VE_NESNE = re.compile(r"\s+(?:ile|ve)\s+[^\s.]+(?:\s+[^\s.]+)?'(?:y?[eaıiuü]|[dt][ea]n?)\b")
NESNE_EKI = re.compile(r"'(?:y?[eaıiuü]|[dt][ea]n?|y?l[ea]|n?[dt][ea]n|n[ae])\b|\s+ile\s+[^\s.]+'(?:y?[eaıiuü]|[dt][ea]n?)\b")


def tum_anahtarlar() -> list:
    """Bütün haritalı karakterlerin adları + Klein: (anahtar, baslik)."""
    global _TUM
    if _TUM is None:
        _TUM = [(k, "Klein") for k in ("Klein", "Zhou Mingrui", "Soytarı", "Sherlock", "Moriarty")]
        for b, _g in H.bolumle(H.YAN.read_text(encoding="utf-8"), "###"):
            bas = b.split("`")[0].strip()
            _TUM += [(k, bas) for k in H.anahtarlar(b)]
    return _TUM


def _adlar(metin: str) -> list:
    """[(konum, -uzunluk, baslik, ek)] ek: '' yalın, 'ilgi' (Audrey'nin), 'nesne' (Adalet'e)."""
    bulunan = []
    for k, bas in tum_anahtarlar():
        for x in re.finditer(H._desen(k), metin):
            son = x.end()
            u = UNVAN.match(metin, son)
            if u:
                son = u.end()
            if NESNE_EKI.match(metin, son) or VE_NESNE.match(metin, son):
                ek = "nesne"
            elif ILGI_EKI.match(metin, son):
                ek = "ilgi"
            else:
                ek = ""
            bulunan.append((x.start(), -len(k), bas, ek))
    # ayni konumda en uzun anahtar (Soytarı Efendi > Soytarı); ic ice kisa eslesmeleri at
    bulunan.sort()
    out, son_bitis = [], -1
    for t in bulunan:
        if t[0] < son_bitis:
            continue
        out.append(t); son_bitis = t[0] - t[1]
    return out


def konusmaci(tr: str) -> str | None:
    """Paragrafın ilk repliğini kim söylüyor? Türkçe özne cümle başındadır: tırnaktan
    önceki son iki cümlede (sondan başa) İLK yalın ad; cümle başındaki ilgi ekli ad
    (Audrey'nin ağzı...) da sayılır, cümle içindeki sayılmaz (Klein, Audrey'nin
    kaydettiklerini...). Önce ad yoksa tırnaktan sonraki ilk yalın ad. Yoksa None."""
    m = re.search(r'"', tr)
    if not m:
        return None
    once, sonra = tr[:m.start()], TIRNAK.sub(" ", tr[m.start():])
    cumleler = [c for c in re.split(r"(?<=[.!?…])\s+|(?<=[.!?…]_)\s+", once.strip()) if c.strip()]
    for c in reversed(cumleler[-2:]):
        yan = list(YAN_CUMLE.finditer(c))
        if yan:
            ana = c[yan[-1].end():]
            yalin = [t for t in _adlar(ana) if t[3] == ""]
            if yalin:
                return yalin[0][2]
            # ortak özne: "Audrey böyle düşünürken bakışlarını çevirdi"
            bas = [t for t in _adlar(c[:yan[-1].end()]) if t[3] == "" and t[0] <= 2]
            if bas:
                return bas[0][2]
            if c is cumleler[-1]:
                return None  # özne düşmüş (görünce devam etti): kimin konuştuğu belirsiz
            continue
        adlar = _adlar(c)
        yalin = [t for t in adlar if t[3] == ""]
        if yalin:
            return yalin[0][2]
        bas = [t for t in adlar if t[3] == "ilgi" and t[0] <= 2]
        if bas:
            return bas[0][2]
    yalin = [t for t in _adlar(sonra) if t[3] == ""]
    return yalin[0][2] if yalin else None


def konusuyor(tr: str, baslik: str) -> bool:
    return '"' in tr and konusmaci(tr) == baslik


def secim(liste: list, tavan: int) -> list:
    if len(liste) <= tavan:
        return liste
    adim = len(liste) / tavan
    return [liste[int(i * adim)] for i in range(tavan)]


def asamalar(girisler: list, bolumler: list) -> list:
    """Uygulanan (bolume ozgu) giris kumesi degistikce yeni asama: [(ilk, son, kodlar)]."""
    out = []
    for no in bolumler:
        kume = tuple(g["kod"] or g["baslik"] for g in girisler if H.kapsar(g["kapsam"], no) is True)
        if out and out[-1][2] == kume:
            out[-1][1] = no
        else:
            out.append([no, no, kume])
    return [tuple(a) for a in out]


def kavis(a) -> Path:
    baslik, gov, anahtar = karakter_bul(a.ad)
    gl = H.girisler(gov)
    tarz = (re.search(r"^\*\*Tarz:\*\*\s*(.*)$", gov, re.M) or [None, ""])[1]
    satirlar, toplam = {}, 0
    for no in lotm.bolum_listesi(a.aralik):
        try:
            g = gruplar(no, "tr")  # yayımlanmamış bölümde boş
        except Exception:
            continue
        bul = [(p, v["ZH"], v["TR"]) for p, v in sorted(g.items()) if konusuyor(v.get("TR", ""), baslik)]
        if bul:
            satirlar[no] = (len(bul), secim(bul, a.tavan))
    bolumler = sorted(satirlar)
    if not bolumler:
        sys.exit(f"'{baslik}' icin {a.aralik} araliginda replik bulunamadi (anahtarlar: {anahtar})")
    parca = [f"# Ses kavisi: {baslik} ({a.aralik})", "",
             f"Anahtarlar: {', '.join(anahtar)} · replik bulunan bölüm: {len(bolumler)} · "
             f"toplam atfedilen paragraf: {sum(n for n, _ in satirlar.values())} (bölüm başına en çok {a.tavan} örnek)", "",
             "## Harita", "", f"**Tarz:** {tarz}", ""]
    for gi in gl:
        parca += [f"- **{gi['baslik']}** (Kapsam: {gi['kapsam'] or 'genel'})", f"  Yap: {gi['yap']}"]
        parca += [f"  Yapma: {gi['yapma']}"] if gi["yapma"] else []
    parca.append("")
    butce = a.butce * 1000
    for ilk, son, kodlar in asamalar(gl, bolumler):
        parca += [f"## Aşama {ilk}–{son} · bölüme özgü girişler: {', '.join(kodlar) or 'yalnız genel'}", ""]
        for no in [b for b in bolumler if ilk <= b <= son]:
            n, ornek = satirlar[no]
            parca.append(f"### {no} ({n} paragraf, {len(ornek)} örnek)")
            for p, zh, tr in ornek:
                s = f"- ¶{p}\n  ZH: {zh.strip()}\n  TR: {tr.strip()}"
                if toplam + len(s) > butce:
                    parca.append("- (bütçe doldu, kalan örnekler kesildi)")
                    break
                toplam += len(s); parca.append(s)
            parca.append("")
    ad = re.sub(r"\W+", "_", a.ad.lower()).strip("_")
    klasor = RAPOR / f"kavis_{ad}_{a.aralik}"
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / "demet.md"
    yol.write_text("\n".join(parca) + "\n", encoding="utf-8")
    print(f"{yol} ({yol.stat().st_size // 1000} KB, {len(bolumler)} bölüm, "
          f"{len(asamalar(gl, bolumler))} aşama)")
    return yol


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    alt = ap.add_subparsers(dest="komut", required=True)
    k = alt.add_parser("kavis", help="bir karakterin aralık boyunca sesi")
    k.add_argument("ad"); k.add_argument("aralik")
    k.add_argument("--tavan", type=int, default=6, help="bölüm başına örnek (varsayılan 6)")
    k.add_argument("--butce", type=int, default=80, help="örnek bütçesi, KB (varsayılan 80)")
    k.add_argument("--calistir", action="store_true", help="okuyucu modeli çalıştır (demet + istem)")
    k.add_argument("--motor", default=None, help="claude (varsayılan, LOTM_MOTOR_SES_OKUMA) | codex | antigravity")
    k.add_argument("--model", default=None)
    k.add_argument("--sure", type=int, default=1800)
    a = ap.parse_args(argv)
    demet = kavis(a)
    if a.calistir:
        return okut(demet, a)
    return 0


def okut(demet: Path, a) -> int:
    import os
    import motorlar as M
    motor = a.motor or os.environ.get("LOTM_MOTOR_SES_OKUMA", "claude")
    girdi = ISTEM.read_text(encoding="utf-8").rstrip() + "\n\n---\n\n" + demet.read_text(encoding="utf-8")
    (demet.parent / "girdi.md").write_text(girdi, encoding="utf-8")
    cikti = demet.parent / "cikti.md"
    print(f"okuyucu: {motor} ({len(girdi) // 1000} KB) -> {cikti}", flush=True)
    s = M.calistir(girdi, motor, a.model, a.sure, cwd=BETIKLER, gecici=demet.parent / "cikti")
    if not s.ok:
        print(f"HATA: {s.hata}")
        return 1
    cikti.write_text(s.metin, encoding="utf-8")
    M.motor_etiketi_yaz(cikti, s.motor)
    print(f"tamam: {cikti}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
