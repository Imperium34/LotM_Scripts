"""Koku incelemesini ayıklar: kuşkulular işaretsiz, güvenliler ön işaretli, gereksizler dışarıda.

  python3 koku_ele.py koku-1-13        -> Reports/okuma/koku-1-13-kisa/inceleme.md + atilanlar.md

Önce koku_cila.py öneriyi son kez okur (--cila-yok atlar); değiştirdiği ve düşürdüğü yerler burada işlenir.
Bölümlere ve kaynak incelemeye dokunmaz, hiçbir şey uygulamaz. K numaraları aynı kalır.
Kaynak incelemede kullanıcının koyduğu işaret elemeden üstündür. İstem: Tools/Prompts/lotm_koku_eleme.md.
Kural (1 Oca): AT dışarıda; karakter sesine ya da şakaya dokunan (SES), adımların anlamda ayrıştığı (ANLAM),
✓'si tek başına iyi olmayan (CUMLE) ve bozuk maddeler işaretsiz; gerisi ön işaretli kabul.
"""

import argparse
import json
import re
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import inceleme_sunucu
import koku
import koku_cila
import lotm
import motorlar
import okuma as O
import sonra as S

ISTEM = "lotm_koku_eleme.md"
KARARLAR = ("AT", "KESIN", "SOR")
TAKIL = ("SES", "ANLAM", "CUMLE", "YOK")
PARTI = 23
# Okuyucu codex, Çince denetçisi antigravity: ayıklayan üçüncü bir göz.
MODEL = motorlar.MODELLER["claude"]["orta"]


def _duz(x: str) -> str:
    return " ".join(x.split())


def baglam(bolum_metni: str, eski: str) -> str:
    """Eski metnin geçtiği paragraf(lar)."""
    i = bolum_metni.find(eski)
    if i < 0 or bolum_metni.find(eski, i + 1) >= 0:
        raise ValueError(f"metinde tek kez geçmiyor: «{eski[:80]}»")
    son = bolum_metni.find("\n", i + len(eski))
    return bolum_metni[bolum_metni.rfind("\n", 0, i) + 1:son if son >= 0 else None].strip()


def girdi_kur(maddeler: list) -> str:
    """maddeler: [{"id", "eski", "yeni", "neden", "baglam"}]"""
    out = [(S.ISTEMLER / ISTEM).read_text(encoding="utf-8").rstrip(), "\n---"]
    for d in maddeler:
        out.append(f"\n### {d['id']}\n✗ {S.tek_satir(d['eski'])}\n✓ {S.tek_satir(d['yeni'])}\n"
                   f"Bağlam: {S.tek_satir(d['baglam'])}\nGerekçe: {S.tek_satir(d['neden'])}")
    return "\n".join(out) + "\n"


def ayristir(cevap: str, idler: list) -> dict:
    """{id: {"karar", "takil", "bozuk", "not"}}; eksik, fazla ya da geçersiz kayıtta ValueError."""
    m = re.search(r"\{.*\}", cevap, re.S)
    if not m:
        raise ValueError("JSON yok")
    liste = json.loads(m.group(0))["eleme"]
    out = {}
    for d in liste:
        karar = str(d.get("karar", "")).upper().replace("İ", "I")
        takil = str(d.get("takil", "")).upper().replace("İ", "I").replace("Ü", "U")
        if karar not in KARARLAR or takil not in TAKIL or d.get("id") in out or not isinstance(d.get("bozuk"), bool):
            raise ValueError(f"geçersiz kayıt: {d}")
        if karar == "KESIN" and (d["bozuk"] or takil != "YOK"):
            karar = "SOR"
        out[d["id"]] = {"karar": karar, "takil": takil, "bozuk": d["bozuk"], "not": str(d.get("not", ""))}
    if set(out) != set(idler):
        raise ValueError(f"madde kümesi tutmuyor: eksik {sorted(set(idler) - set(out))}, fazla {sorted(set(out) - set(idler))}")
    return out


def ele(maddeler: list, klasor: Path, paralel: int = 5, sure: int = 900) -> dict:
    """Maddeleri partiler hâlinde modele verir. Boş dizinde koşar ki proje dosyalarını okumasın."""
    klasor.mkdir(parents=True, exist_ok=True)
    partiler = [maddeler[i:i + PARTI] for i in range(0, len(maddeler), PARTI)]

    def kos(is_):
        n, parti = is_
        girdi, cikti = girdi_kur(parti), klasor / f"eleme_{n:02d}_cikti.md"
        (klasor / f"eleme_{n:02d}_girdi.md").write_text(girdi, encoding="utf-8")
        hata = None
        for _ in range(2):
            with tempfile.TemporaryDirectory(prefix="koku-eleme-") as bos:
                s = motorlar.calistir(girdi, "claude", MODEL, sure, cwd=Path(bos), gecici=Path(bos) / "x",
                                      ek_argumanlar=["--tools", ""])
            if not s.ok:
                hata = s.hata
                if s.kota:
                    break
                continue
            cikti.write_text(s.metin, encoding="utf-8")
            try:
                return ayristir(s.metin, [d["id"] for d in parti])
            except (ValueError, KeyError, TypeError) as e:
                hata = e
        raise RuntimeError(f"parti {n}: {hata}")

    out = {}
    with ThreadPoolExecutor(max_workers=paralel) as h:
        for r in h.map(kos, enumerate(partiler, 1)):
            out.update(r)
    return out


def yer(e: dict) -> str:
    """'at' | 'on' (ön işaretli kabul) | 'sor' (işaretsiz)"""
    if e["karar"] == "AT":
        return "at"
    return "sor" if e["bozuk"] or e["takil"] != "YOK" else "on"


def puanlar(bolum: int, cikti: str) -> dict:
    return {(bolum, _duz(m["x"])): int(m["p"]) for m in koku.BULGU.finditer(cikti)}


def kisa_kur(kaynak: str, elemeler: dict, puan: dict, etiket: str) -> tuple:
    """(inceleme metni, atılanlar metni, {k: yer}). elemeler ve puan K numarasıyla."""
    bloklar = {}
    for bolum in re.split(r"\n(?=## )", kaynak):
        for blok in re.split(r"\n(?=### K\d+ )", bolum)[1:]:
            bloklar[int(re.match(r"### K(\d+)", blok)[1])] = blok.rstrip()
    secim = {s["k"]: s for s in S.inceleme_oku_bolum("\n" + "\n".join(bloklar.values()))}
    if set(secim) != set(bloklar) or set(elemeler) != set(bloklar):
        raise ValueError("inceleme ile eleme maddeleri tutmuyor")
    grup, yerler = {"sor": [], "on": [], "at": []}, {}
    sirali = sorted(bloklar, key=lambda k: (secim[k]["bolum"], k))
    for k in sirali:
        s, e, blok = secim[k], elemeler[k], bloklar[k]
        if s["kabul"] or s["ret"] or s["hep"]:
            y = "sor"  # kullanıcının işareti olduğu gibi taşınır
        else:
            y = yer(e)
            if y == "on":
                blok, n = re.subn(r"(?m)^\[ \] kabul", f"Ön: kabul (P{puan[k]}, eleme {e['karar']})\n[x] kabul", blok)
                if n != 1:
                    raise ValueError(f"K{k}: kutu bulunamadı")
            elif y == "sor" and e["not"]:
                blok = re.sub(r"(?m)^(Neden: .*)$", lambda m: f"{m[1]} — Eleme ({e['takil']}): {S.tek_satir(e['not'])}", blok, count=1)
        yerler[k] = y
        grup[y].append(blok if y != "at" else
                       f"- K{k} · Ch_{s['bolum']} · ¶{s['p']} · P{puan[k]}\n  ✗ {S.tek_satir(s['eski'])}\n"
                       f"  ✓ {S.tek_satir(s['yeni'])}\n  Eleme: {S.tek_satir(e['not'])}")
    metin = (f"# {etiket} — inceleme\n\n"
             f"İlk bölüm işaretsiz: karar bekliyor. İkinci bölüm ön işaretli kabul: göz gezdirin, "
             f"beğenmediğinizi ret yapın. Dışarıda kalan {len(grup['at'])} öneri atilanlar.md dosyasında.\n"
             f"`./calistir.sh okuma {etiket} --kararlar`\n\n"
             f"## 1. Karar bekleyenler ({len(grup['sor'])})\n\n" + "\n\n".join(grup["sor"])
             + f"\n\n## 2. Ön işaretli kabul ({len(grup['on'])})\n\n" + "\n\n".join(grup["on"]) + "\n")
    at = f"# {etiket} — elemede atılanlar ({len(grup['at'])})\n\n" + "\n\n".join(grup["at"]) + "\n"
    return metin, at, yerler


def cila_isle(kaynak: str, cila: dict, metinler: dict) -> tuple:
    """(✓'leri cilalanmış inceleme metni, {k: not} düşürülenler). Kullanıcının işaretlediği madde değişmez."""
    dusen = {}
    for s in S.inceleme_oku(kaynak):
        c = cila.get(s["k"])
        if not c or s["kabul"] or s["ret"] or s["hep"] or c["once"] != s["yeni"]:
            continue
        if c["karar"] == "DUSUR":
            dusen[s["k"]] = c["not"]
        elif c["karar"] == "DEGISTIR":
            kaynak = inceleme_sunucu.madde_yaz(kaynak, s["k"], False, False, False, c["yeni"])
            tam = _duz(koku.cumle(metinler[s["bolum"]], s["eski"], c["yeni"]))
            ek = f" — Cila: {c['not']} (önceki öneri: «{S.tek_satir(c['once'])}»)"
            if tam != _duz(c["yeni"]):
                ek += f" — Bütün cümle: «{tam}»"
            kaynak = re.sub(rf"(?ms)(^### K{s['k']} ·.*?^Neden: )([^\n]*)",
                            lambda m: m[1] + m[2].split(" — Bütün cümle: «")[0] + ek, kaynak, count=1)
    return kaynak, dusen


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("etiket", help="koku incelemesinin klasör adı (ör. koku-1-13)")
    ap.add_argument("--paralel", type=int, default=5)
    ap.add_argument("--cila-yok", action="store_true", help="koku_cila.py adımını atla")
    a = ap.parse_args(argv)
    kaynak_yol, hedef = O.RAPOR / a.etiket / "inceleme.md", O.RAPOR / f"{a.etiket}-kisa"
    if (hedef / "inceleme.md").exists():
        print(f"HATA: {hedef / 'inceleme.md'} var; üstüne yazılmaz")
        return 1
    cila = {} if a.cila_yok else koku_cila.calistir(a.etiket)
    kaynak = kaynak_yol.read_text(encoding="utf-8")
    bolumler = {s["bolum"] for s in S.inceleme_oku(kaynak)}
    asil = {no: (S.BOLUMLER / f"{no:04d}.md").read_text(encoding="utf-8") for no in bolumler}
    kaynak, dusen = cila_isle(kaynak, cila, asil)
    secimler = S.inceleme_oku(kaynak)
    puan, metinler, maddeler = {}, {}, []
    for s in secimler:
        no = s["bolum"]
        if no not in metinler:
            metinler[no] = asil[no]
            puan |= puanlar(no, (O.RAPOR / f"Koku_{no}" / "cikti.md").read_text(encoding="utf-8"))
        if s["k"] in dusen:
            continue
        neden = re.search(rf"(?ms)^### K{s['k']} ·.*?^Neden: (.*?)$", kaynak)[1]
        maddeler.append({"id": f"E{s['k']}", "eski": s["eski"], "yeni": s["yeni"], "neden": neden,
                         "baglam": baglam(metinler[no], s["eski"])})
    kpuan = {s["k"]: puan[(s["bolum"], _duz(s["eski"]))] for s in secimler}
    elemeler = {int(i[1:]): e for i, e in ele(maddeler, hedef / "eleme", a.paralel).items()}
    elemeler |= {k: {"karar": "AT", "takil": "YOK", "bozuk": False, "not": f"Cila düşürdü: {n}"} for k, n in dusen.items()}
    # Kullanıcı bu arada işaret koymuş olabilir: kaynağı yeniden oku.
    metin, at, yerler = kisa_kur(cila_isle(kaynak_yol.read_text(encoding="utf-8"), cila, asil)[0], elemeler, kpuan, hedef.name)
    lotm.atomik_yaz(hedef / "atilanlar.md", at)
    lotm.atomik_yaz(hedef / "inceleme.md", metin)
    lotm.atomik_yaz(hedef / "eleme.json", json.dumps(
        {k: {**elemeler[k], "p": kpuan[k], "yer": yerler[k], **({"cila": cila[k]["karar"]} if k in cila else {})} for k in sorted(yerler)}, ensure_ascii=False, indent=1))
    c = Counter(yerler.values())
    print(f"{len(yerler)} madde: {c['sor']} karar bekliyor, {c['on']} ön işaretli, {c['at']} atıldı -> {hedef / 'inceleme.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
