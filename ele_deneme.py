#!/usr/bin/env python3
"""ELE kuru denemesi (9 Ara): kararı verilmiş bölümlerde birleştirmeyi yeni istemle
yeniden çalıştırır (bölüme ve 5_inceleme.md'ye dokunmaz), ELE listesini kullanıcının
işaretleriyle karşılaştırır.

  python3 ele_deneme.py 126 125 124 122          # model çağrısı + rapor
  python3 ele_deneme.py --rapor 126 125 124 122  # yalnız rapor (çıktılar varsa)

Çıktılar: Reports/sonra/ele-deneme/Ch_N/ ve Reports/sonra/ele-deneme/RAPOR.md
"""
import re
import sys
import threading
from pathlib import Path

import sonra as S

KOK = Path(__file__).resolve().parent
ESKI_ISTEM = KOK.parent / "yedek" / "2026-12-09" / "birlestir-ele" / "lotm_birlestirme.md"
DENEME = S.RAPOR / "ele-deneme"
ESKI_CIFT = "Bu modda sadakat kaynaklı madde KESIN olamaz, KARAR'dır."
YENI_CIFT = "Bu modda sadakat kaynaklı madde KESIN olamaz; KARAR ya da ELE olur."


def girdi_kur(no: int) -> Path:
    eski = (S.RAPOR / f"Ch_{no}" / "5_birlestir_girdi.md").read_text(encoding="utf-8")
    onek = ESKI_ISTEM.read_text(encoding="utf-8").rstrip()
    if not eski.startswith(onek):
        raise SystemExit(f"Ch_{no}: girdi eski istemle başlamıyor")
    yeni = S.istem("birlestir") + eski[len(onek):]
    yeni = yeni.replace(ESKI_CIFT, YENI_CIFT)
    hedef = DENEME / f"Ch_{no}" / "5_birlestir_girdi.md"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(yeni, encoding="utf-8")
    return hedef


def sade(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace(" ⏎ ", " ")).strip()


def esle(d: dict, isaretler: list):
    e = sade(d.get("eski"))
    adaylar = [s for s in isaretler if e and (e == sade(s["eski"]) or e in sade(s["eski"]) or sade(s["eski"]) in e)]
    ayni_p = [s for s in adaylar if str(s["p"]) == str(d.get("p"))]
    return (ayni_p or adaylar or [None])[0]


def rapor(nolar: list) -> str:
    out = ["# ELE kuru denemesi", "",
           "Sütunlar: ELE = birleştirmenin eleyip betiğin de elemede bıraktığı; ret/kabul = bu maddeler için sizin "
           "8 Ara'ya kadarki işaretiniz; kaçan ret = sizin reddettiğiniz ama hâlâ sorulan.", "",
           "| Bölüm | Madde | ELE | ELE∩ret | ELE∩kabul | eşleşmeyen ELE | sizin ret | kaçan ret |",
           "|---|---|---|---|---|---|---|---|"]
    ayrinti = []
    toplam = [0] * 7
    for no in nolar:
        cikti = DENEME / f"Ch_{no}" / "5_birlestir_cikti.md"
        if not cikti.exists():
            out.append(f"| {no} | çıktı yok | | | | | | |")
            continue
        veri = S.json_ayikla(cikti.read_text(encoding="utf-8"))
        S.birlestirme_dogrula(veri)
        isaret = S.inceleme_oku((S.RAPOR / f"Ch_{no}" / "5_inceleme.md").read_text(encoding="utf-8"))
        rets = {s["k"] for s in isaret if s["ret"] and not s["kabul"]}
        ele, engel = [], []
        for d in veri["duzeltmeler"]:
            if d["sinif"] == "ELE":
                (engel if S.ele_engeli(d) else ele).append(d)
        e_ret, e_kabul, e_yok, yakalanan = [], [], [], set()
        for d in ele:
            s = esle(d, isaret)
            if s is None:
                e_yok.append(d)
            elif s["kabul"]:
                e_kabul.append((d, s))
            else:
                e_ret.append((d, s))
                yakalanan.add(s["k"])
        kacan = [s for s in isaret if s["k"] in rets - yakalanan]
        sat = [len(veri["duzeltmeler"]), len(ele), len(e_ret), len(e_kabul), len(e_yok), len(rets), len(kacan)]
        toplam = [a + b for a, b in zip(toplam, sat)]
        out.append(f"| {no} | " + " | ".join(map(str, sat)) + " |")
        ayrinti += [f"", f"## Ch {no}", ""]
        if engel:
            ayrinti.append(f"Betiğin geri çevirdiği ELE: {len(engel)} ("
                           + "; ".join(f"¶{d.get('p')} {S.ele_engeli(d)}" for d in engel) + ")")
        for baslik, liste in (("ELE, siz kabul etmiştiniz (yanlış eleme)", e_kabul),
                              ("ELE, siz reddetmiştiniz (doğru eleme)", e_ret)):
            ayrinti += ["", f"### {baslik} ({len(liste)})"]
            ayrinti += [f"- K{s['k']} ¶{d.get('p')} · {d.get('kural')}: «{sade(d['eski'])[:70]}» → «{sade(d['yeni'])[:70]}»"
                        f"\n  {sade(d.get('neden'))[:300]}" for d, s in liste]
        ayrinti += ["", f"### Eşleşmeyen ELE ({len(e_yok)})"]
        ayrinti += [f"- ¶{d.get('p')} · {d.get('kural')}: «{sade(d['eski'])[:70]}» → «{sade(d['yeni'])[:70]}»"
                    f"\n  {sade(d.get('neden'))[:300]}" for d in e_yok]
        ayrinti += ["", f"### Kaçan ret, hâlâ sorulurdu ({len(kacan)})"]
        ayrinti += [f"- K{s['k']} ¶{s['p']} · {s['kural']}: «{sade(s['eski'])[:70]}» → «{sade(s['yeni'])[:70]}»"
                    for s in kacan]
    out.append("| Toplam | " + " | ".join(map(str, toplam)) + " |")
    return "\n".join(out + ayrinti) + "\n"


def main(argv):
    sadece_rapor = "--rapor" in argv
    nolar = [int(a) for a in argv if a.isdigit()]
    if not sadece_rapor:
        isler = []
        for no in nolar:
            g = girdi_kur(no)
            c = g.with_name("5_birlestir_cikti.md")
            t = threading.Thread(target=S.yurut, args=(g, c, None, 1800, None, "claude"))
            t.start()
            isler.append(t)
        for t in isler:
            t.join()
    metin = rapor(nolar)
    (DENEME / "RAPOR.md").write_text(metin, encoding="utf-8")
    print(metin.split("\n## ")[0])


if __name__ == "__main__":
    main(sys.argv[1:])
