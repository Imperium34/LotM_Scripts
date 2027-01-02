"""Çeviri kokusu geçişi (28 Ara): Türkçe bölümü kaynaksız okuyan editörün bulguları.

`sonra` içinde ayrı bir adımdır (`koku`, varsayılan codex/orta): önerileri sadakat
Çinceye göre tartar, birleştirme listeye alır. Yayımlanmış bölümler için
`okuma A-B --koku`: bu okuma + Çince denetimi (lotm_koku_zh.md), tek inceleme.md.
Denetim öneriyi düzelttiyse incelemeye düzeltilmiş hâl girer, reddettiyse yer "KORU" notu olur.
Kullanıcının koruduğu yerler (Tools/koku_koru.tsv + eski koku incelemelerindeki ret'ler) yeniden sorulmaz.
İstem: Tools/Prompts/lotm_ceviri_kokusu.md. Deneme: Reports/ceviri_kokusu/motor_denemesi/.
"""

import os
import re
from pathlib import Path

ISTEM = "lotm_ceviri_kokusu.md"
ZH_ISTEM = "lotm_koku_zh.md"
KURAL = "koku çeviri kokusu"
BULGU = re.compile(r"^✗[ \t]*(?P<x>.+?)\n\s*✓[ \t]*(?P<v>.+?)\n\s*G:[ \t]*(?P<g>.*?)\n\s*P:[ \t]*(?P<p>[123])\b",
                   re.S | re.M)
YOK = re.compile(r"^[\s*_`-]*bulgu yok[.!]?[\s*_`]*$", re.I | re.M)


def gecerli(cikti: str) -> bool:
    """Her ✗ okunabilen tam bir bulgu mu, ya da açıkça 'Bulgu yok' mu?"""
    n = len(BULGU.findall(cikti))
    return n == len(re.findall(r"(?m)^✗", cikti)) if n else bool(YOK.search(cikti))


def korunanlar(no: int) -> list[str]:
    """Bu bölümde kullanıcının kalsın dediği metinler."""
    import okuma
    import sonra as S
    out = []
    tablo = S.ISTEMLER.parent / "koku_koru.tsv"
    if tablo.exists():
        for satir in tablo.read_text(encoding="utf-8").splitlines():
            alan = satir.split("\t")
            if len(alan) > 1 and alan[0] == str(no):
                out.append(alan[1])
    for yol in sorted(okuma.RAPOR.glob("koku-*/inceleme.md")):
        for blok in re.split(r"\n(?=### )", yol.read_text(encoding="utf-8")):
            if re.match(rf"### \S+ · Ch_{no} · ", blok) and re.search(r"\[[xX]\] ret\b", blok):
                out += re.findall(r"(?m)^✗[ \t]*(.+)$", blok)[:1]
    return [" ".join(x.split()) for x in out]


def korunuyor(eski: str, yeni: str, koru: list[str]) -> bool:
    """Öneri korunan bir metnin içinde kalıyor ya da onu değiştiriyor mu?"""
    e, y = " ".join(eski.split()), " ".join(yeni.split())
    return any(e in k or (k in e and k not in y) for k in koru)


def cumle(bolum_metni: str, eski: str, yeni: str) -> str:
    """Öneri yerine konunca ortaya çıkan bütün cümle(ler)."""
    i = bolum_metni.find(eski)
    if i < 0:
        return yeni
    son = i + len(eski)
    pb = bolum_metni.rfind("\n", 0, i) + 1
    ps = bolum_metni.find("\n", son)
    ps = len(bolum_metni) if ps < 0 else ps
    bas = pb + max((m.end() for m in re.finditer(r"[.!?…][\"'”’_)]*\s+", bolum_metni[pb:i])), default=0)
    m = None if re.search(r"[.!?…][\"'”’_)]*$", eski) else re.search(r"[.!?…]+[\"'”’_)]*(?=\s|$)", bolum_metni[son:ps])
    bit = son if re.search(r"[.!?…][\"'”’_)]*$", eski) else son + m.end() if m else ps
    return bolum_metni[bas:i] + yeni + bolum_metni[son:bit]


def sonuclandir(bulgular: list, bolum_metni: str) -> tuple:
    """Çince denetiminden sonra: (incelemeye girecekler, KORU notları)."""
    kalan, notlar = [], []
    for d in bulgular:
        karar, zh_not, zh_yeni = d.get("zh_karar"), d.get("zh_not") or "", d.get("zh_yeni") or ""
        if karar == "RET" or (karar == "UYARI" and zh_yeni == d["eski"]):
            notlar.append({"bolum": d["bolum"], "p": d.get("p"),
                           "not": f"KORU: «{d['eski']}» — {zh_not or 'denetim eski hâli korudu'} (öneri: «{d['yeni']}»)"})
            continue
        if karar == "UYARI" and zh_yeni:
            d["neden"] = (f"{d['neden'].split(' — ZH uyarı')[0]} — Çince denetimi: {zh_not} "
                          f"(okuyucunun önerisi: «{d['yeni']}»)")
            d["yeni"] = zh_yeni
            d.pop("dikkat", None)
        tam = cumle(bolum_metni, d["eski"], d["yeni"])
        if " ".join(tam.split()) != " ".join(d["yeni"].split()):
            d["neden"] += f" — Bütün cümle: «{' '.join(tam.split())}»"
        kalan.append(d)
    return kalan, notlar


def ayristir(cikti: str, bolum_metni: str, no: int, motor: str | None = None) -> tuple:
    """(bulgular, [], bilgi): okuma.okuma_ayristir ile aynı biçim. LOTM_KOKU_HAFIF=1: yalnız P3."""
    import okuma
    import sonra as S
    bloklar = S.tr_bloklari(bolum_metni)
    bulgular, bilgi, koru = [], [], korunanlar(no)
    for m in BULGU.finditer(cikti):
        eski, n = okuma.metinde_bul(bolum_metni, m["x"])
        yeni = m["v"].strip()
        p = okuma._paragraf_dogrula(bloklar, 0, eski.split("\n")[0] if n == 1 else "") or None
        if n != 1 or eski == yeni:
            sebep = "öneri metni değiştirmiyor" if eski == yeni else f"metinde {n} kez geçti"
            bilgi.append({"bolum": no, "p": p,
                          "not": f"koku alınmadı ({sebep}): «{eski[:80]}» → «{yeni[:80]}»"})
            continue
        if os.environ.get("LOTM_KOKU_HAFIF") == "1" and m["p"] != "3":
            bilgi.append({"bolum": no, "p": p, "not": f"hafif tarama, sorulmadı (P{m['p']}): «{eski}»"})
            continue
        if korunuyor(eski, yeni, koru):
            bilgi.append({"bolum": no, "p": p, "not": f"KORU (kullanıcının koruduğu yere dokunuyor): «{eski}» (öneri: «{yeni}»)"})
            continue
        madde = {"bolum": no, "p": p, "sinif": "KARAR", "kaynak": ["koku"], "kural": KURAL,
                 "eski": eski, "yeni": yeni, "neden": S.bosluk(m["g"]) or KURAL, "puan": int(m["p"])}
        if motor:
            madde["okuma_motor"] = [motor]
        bulgular.append(madde)
    return bulgular, [], bilgi


def oneriler(yol: Path, bolum_metni: str, no: int) -> list:
    """okuma_onerisi.oneriler biçiminde (kimliksiz)."""
    if not yol.exists():
        return []
    return [{"no": d["p"], "x": " ".join(d["eski"].split()), "eski": d["eski"], "yeni": d["yeni"],
             "kural": f"{KURAL} P{d['puan']}", "neden": d["neden"]}
            for d in ayristir(yol.read_text(encoding="utf-8"), bolum_metni, no)[0]]
