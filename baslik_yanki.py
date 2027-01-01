"""Bölüm başlığının yankısı: Çince başlığın sözleri bölümün içinde ve öteki başlıklarda nerede geçiyor?

  python3 baslik_yanki.py bul N            şablon girdisindeki blok (sablon.py aynı bloğu kurar)
  python3 baslik_yanki.py denetle --bolum N | --hepsi
      başlığın sözü metinde aynen geçiyor ya da şablon bir yankı satırı adlandırıyorsa, Türkçe başlıkla
      o satır aynı sözcükleri taşıyor mu? Yalnız rapor verir, hiçbir şeyi durdurmaz (çıkış hep 0).

Arama mekaniktir: aday gösterir, yankı olup olmadığına şablonu yazan ve kullanıcı karar verir.
"""

import argparse
import re
import sys
from functools import lru_cache

import lotm
import yanki

YAYGIN = 0.15  # bölümlerin bundan fazlasında geçen parça tanıtıcı değildir (adlar, 情况 ...)
ALAN = re.compile(r"^\*\*Başlık yankısı:\*\*[ \t]*(.+)$", re.M)
ONEMSIZ = set("bir bu şu o ve ile de da ki mi mı mu mü en çok daha için gibi her ne".split())


def sade(zh: str) -> str:
    return re.sub(r"[^\u3400-\u9fffA-Za-z0-9]", "", zh)


@lru_cache(maxsize=1)
def _zh() -> dict:
    return lotm.bolum_sozlugu(lotm.bolumler_zh())


@lru_cache(maxsize=1)
def _govdeler() -> dict:
    """{no: gövde}: başlık satırı hariç, yalnız harf ve rakam"""
    return {n: sade(b.metin.strip().split("\n", 1)[-1]) for n, b in _zh().items()}


@lru_cache(maxsize=1)
def basliklar() -> dict:
    """{no: (Çince başlık, Türkçe başlık ya da "")}"""
    import bolum
    tr = {n: re.sub(r"^Bölüm\s+\d+\s*:\s*", "", b.baslik or "") for n, b in bolum.kaynagi_getir("tr").items()}
    return {n: (re.sub(r"^\s*第\S+?章\s*", "", b.baslik or "").strip(), tr.get(n, "")) for n, b in _zh().items()}


def yayginlik(parca: str) -> float:
    g = _govdeler()
    return sum(parca in m for m in g.values()) / max(len(g), 1)


def parcalar(baslik: str, metin: str) -> list:
    """Başlığın metinde geçen en uzun, tanıtıcı parçaları (tam başlık hariç, en az iki karakter)."""
    out = []
    for boy in range(len(baslik) - 1, 1, -1):
        for i in range(len(baslik) - boy + 1):
            p = baslik[i:i + boy]
            if p in metin and not any(p in x for x in out) and yayginlik(p) <= YAYGIN:
                out.append(p)
    return out


def satirlar(parca: str, gruplar: dict, alan: str = "ZH") -> list:
    return [k for k, g in gruplar.items() if parca in sade(g.get(alan) or "")]


def _kirp(metin: str, parca: str, pay: int = 45) -> str:
    """Parçanın geçtiği yer, çevresiyle (noktalama araya girse de bulur)."""
    m = re.search(r"[^\u3400-\u9fffA-Za-z0-9]*".join(map(re.escape, parca)), metin)
    a, b = (max(0, m.start() - pay), m.end() + pay) if m else (0, 2 * pay)
    return ("…" if a else "") + re.sub(r"\s+", " ", metin[a:b]) + ("…" if b < len(metin) else "")


def bul(no: int) -> dict:
    """{"zh", "ic": [(parça, tam mı, [¶])], "baslik": [(parça, no, zh, tr)], "govde": [(no, ¶, satır)]}"""
    zh, _ = basliklar()[no]
    t, gr = sade(zh), _gruplar(no, "en")
    metin = "\n".join(sade(g["ZH"]) for g in gr.values())
    ic = [(t, True, satirlar(t, gr))] if t in metin else [(p, False, satirlar(p, gr)) for p in parcalar(t, metin)]
    diger = []
    for n, (z, tr) in basliklar().items():
        s = sade(z)
        if n == no or not s or not n:
            continue
        ortak = t if t in s else s if len(s) > 1 and s in t else next(iter(parcalar(t, s)), "")
        # Bir başlığın tamamı ötekinin içindeyse söz yaygın olsa da bağ gerçektir (202 确认情况 ← 2 情况).
        if len(ortak) > 1 and (ortak in (s, t) or yayginlik(ortak) <= YAYGIN):
            diger.append((ortak, n, z, tr))
    diger.sort(key=lambda x: (-len(x[0]), abs(x[1] - no)))
    govde = []  # başlığın tamamı ya da tırnaklı sözü; önce yakın ve çevrilmiş bölümler
    for p in dict.fromkeys([t, *(sade(x) for x in re.findall(r"[“‘]([^”’]+)[”’]", zh))]):
        if len(p) > 1 and yayginlik(p) <= 0.03:
            n_ = sorted((n for n, m in _govdeler().items() if n != no and p in m), key=lambda n: (n > no, abs(n - no)))
            if n_:
                govde.append((p, n_[:5]))
    return {"zh": zh, "ic": ic, "baslik": diger[:6], "govde": govde, "gruplar": gr}


def _gruplar(no: int, ikinci: str) -> dict:
    from gruplar import gruplar  # yanki harita/ klasörünü yola ekler
    return gruplar(no, ikinci) or {}


def blok(no: int) -> str:
    """Şablon girdisi: Çince başlık ve sözlerinin geçtiği yerler."""
    b = bul(no)
    out = [f"# {no}. bölümün başlığı", "", f"Çince başlık: {b['zh']}", ""]
    for p, tam, yer in b["ic"]:
        out.append(f"- {'Başlığın tamamı' if tam else f'Başlığın «{p}» parçası'} bu bölümde {len(yer)} yerde: "
                   + "; ".join(f"¶{k} «{_kirp(b['gruplar'][k]['ZH'], p)}»" for k in yer[:4]) + ("; …" if len(yer) > 4 else ""))
    out += [f"- Ortak söz «{p}»: {n}. bölümün başlığı {z}" + (f" → {tr}" if tr else " (çevrilmedi)") for p, n, z, tr in b["baslik"]]
    out += [f"- «{p}» başka bölümlerin metninde: {', '.join(map(str, n))}" + (" (çevrilmiş olanda karşılığına bak)" if min(n) < no else "")
            for p, n in b["govde"]]
    if not (b["ic"] or b["baslik"] or b["govde"]):
        out.append("- Aynı sözler başka yerde bulunmadı. Başlık bir deyim, alıntı ya da söz oyunuysa yine de anlamına göre karar ver.")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ denetim

def sozcukler(tr: str) -> set:
    tr = lotm.tr_kucult(tr).replace("â", "a").replace("î", "i").replace("û", "u")
    return {w for w in re.findall(r"[a-zçğıöşü]+|\d+", re.sub(r"['’][a-zçğıöşü]+", " ", re.sub(r"(?<!\w)['’]", " ", tr)))
            if w not in ONEMSIZ and (len(w) > 1)}


def ortak(a: str, b: str) -> set:
    """Kökü ortak sözcükler: ilk dört harf, kısa sözcükte ilk üç (sızma / sızdı; ot / otları)."""
    def es(x, y):
        n = min(len(x), len(y))
        k = 4 if n > 5 else min(n, 3)
        return x[:k] == y[:k]
    return {x for x in sozcukler(a) for y in sozcukler(b) if es(x, y)}


def sablon_yankisi(no: int) -> list:
    """Şablonun adlandırdığı yankı satırlarının ¶ numaraları."""
    yol = lotm.KOK / "Tools" / "Schemas" / f"Ch_{no}.md"
    m = ALAN.search(yol.read_text(encoding="utf-8")) if yol.is_file() else None
    return [int(x) for x in re.findall(r"¶(\d+)", m[1])] if m else []


def denetle(no: int) -> dict | None:
    """Kopmuş yankı: {"zh", "tr", "eksik", "yer": [(¶, Çince, Türkçe)]}. Yankı yoksa ya da duruyorsa None.

    Başlık metinde aynen geçiyorsa bütün sözcükleri aranır (bölüm 21: «eski», «dost» tutuyor, «yabancı»
    tutmuyordu); şablonun adlandırdığı satırda bir ortak sözcük yeter."""
    zh, tr = basliklar().get(no, ("", ""))
    t, adli = sade(zh), sablon_yankisi(no)
    if not tr or not t or not (adli or t in _govdeler()[no]):
        return None  # hizalama pahalı: aranacak bir şey yoksa kurulmaz
    gr = _gruplar(no, "tr")
    yer = satirlar(t, gr)
    aynen = bool(yer)
    if adli:
        en = _gruplar(no, "en")
        bas = [sade(en[k]["ZH"])[:30] for k in adli if k in en]
        yer += [k for k, g in gr.items() if k not in yer and any(b and b in sade(g["ZH"] or "") for b in bas)]
    if not yer:
        return None
    sira = list(gr)

    def komsu(k):  # hizalama bir paragraf kayabilir
        i = sira.index(k)
        return "\n".join(gr[j].get("TR") or "" for j in sira[max(0, i - 1):i + 2])
    eksik = min((sozcukler(tr) - ortak(tr, komsu(k)) for k in yer), key=len)
    if not eksik or not aynen and eksik != sozcukler(tr):
        return None
    return {"zh": zh, "tr": tr, "eksik": sorted(eksik), "yer": [(k, _kirp(gr[k]["ZH"], t), re.sub(r"\s+", " ", gr[k].get("TR") or "")) for k in yer]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    alt = ap.add_subparsers(dest="eylem", required=True)
    alt.add_parser("bul").add_argument("no", type=int)
    d = alt.add_parser("denetle")
    d.add_argument("--bolum", type=int)
    d.add_argument("--hepsi", action="store_true")
    a = ap.parse_args(argv)
    if a.eylem == "bul":
        print(blok(a.no), end="")
        return 0
    nolar = [n for n, (_, tr) in sorted(basliklar().items()) if tr] if a.hepsi else [a.bolum]
    kopuk = 0
    for n in nolar:
        r = denetle(n)
        if r:
            kopuk += 1
            print(f"BAK {n}: başlık «{r['tr']}» ({r['zh']}); yankı satırında geçmeyen: {', '.join(r['eksik'])}")
            for k, z, t in r["yer"][:3]:
                print(f"    ¶{k} {z}\n       {t[:400]}")
    print(f"başlık yankısı: {len(nolar)} bölüm, {kopuk} bakılacak")
    return 0


if __name__ == "__main__":
    sys.exit(main())
