"""Çeviri kokusu geçişi (28 Ara): Türkçe bölümü kaynaksız okuyan editörün bulguları.

`sonra` içinde ayrı bir adımdır (`koku`, varsayılan codex/orta): önerileri sadakat
Çinceye göre tartar, birleştirme listeye alır. Yayımlanmış bölümler için
`okuma A-B --koku`: yalnız bu okuma + Çince kontrolü, tek inceleme.md.
İstem: Tools/Prompts/lotm_ceviri_kokusu.md. Deneme: Reports/ceviri_kokusu/motor_denemesi/.
"""

import re
from pathlib import Path

ISTEM = "lotm_ceviri_kokusu.md"
KURAL = "koku çeviri kokusu"
BULGU = re.compile(r"^✗[ \t]*(?P<x>.+?)\n\s*✓[ \t]*(?P<v>.+?)\n\s*G:[ \t]*(?P<g>.*?)\n\s*P:[ \t]*(?P<p>[123])\b",
                   re.S | re.M)
YOK = re.compile(r"^[\s*_`-]*bulgu yok[.!]?[\s*_`]*$", re.I | re.M)


def gecerli(cikti: str) -> bool:
    """Her ✗ okunabilen tam bir bulgu mu, ya da açıkça 'Bulgu yok' mu?"""
    n = len(BULGU.findall(cikti))
    return n == len(re.findall(r"(?m)^✗", cikti)) if n else bool(YOK.search(cikti))


def ayristir(cikti: str, bolum_metni: str, no: int, motor: str | None = None) -> tuple:
    """(bulgular, [], bilgi): okuma.okuma_ayristir ile aynı biçim."""
    import okuma
    import sonra as S
    bloklar = S.tr_bloklari(bolum_metni)
    bulgular, bilgi = [], []
    for m in BULGU.finditer(cikti):
        eski, n = okuma.metinde_bul(bolum_metni, m["x"])
        yeni = m["v"].strip()
        p = okuma._paragraf_dogrula(bloklar, 0, eski.split("\n")[0] if n == 1 else "") or None
        if n != 1 or eski == yeni:
            sebep = "öneri metni değiştirmiyor" if eski == yeni else f"metinde {n} kez geçti"
            bilgi.append({"bolum": no, "p": p,
                          "not": f"koku alınmadı ({sebep}): «{eski[:80]}» → «{yeni[:80]}»"})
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
