"""Ritim okuması: bütün öneriler birlikte uygulanınca nesir hâlâ akıyor mu? (koku_ele.py'den sonra)

  python3 koku_ritim.py koku-15-27-kisa     -> Reports/okuma/koku-15-27-ritim/inceleme.md
  python3 koku_ritim.py koku-1-13-kisa --rapor --once KLASOR
      uygulanmış inceleme için yalnız rapor; KLASOR uygulamadan önceki bölümler

Bölüm başına bir çağrı (codex yüksek): önerilerin hepsi uygulanmış bölüm (yerler işaretli) + Çince.
Her madde BIRAK, YENIDEN ya da ESKI alır. Bölümlere ve kaynak incelemeye dokunmaz, hiçbir şey uygulamaz.
Kullanıcının karar verdiği maddenin metni ve işareti değişmez, ritim notu yalnız eklenir.
Yalnız doğranmayı gideren YENIDEN işlenir (öneri ✗'yi bölmüş, yenisi birleştiriyor); işaret durumu değişmez.
Öteki YENIDEN ve ESKI kayıtları ritim.json'da kalır: karar yükünü artırmasın. İstem: lotm_koku_ritim.md.
"""

import argparse
import hashlib
import json
import re
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import inceleme_sunucu
import koku
import lotm
import motorlar
import okuma as O
import sonra as S

ISTEM = "lotm_koku_ritim.md"
KARARLAR = ("BIRAK", "YENIDEN", "ESKI")
MODEL = motorlar.MODELLER["codex"]["yuksek"]


def uygulanmis(metin: str, maddeler: list, isaretli: bool = False) -> str:
    """Bütün maddeler uygulanmış metin. Konumlar eski metinde bulunur: öneriler birbirini etkilemez."""
    yerler = []
    for d in maddeler:
        if metin.count(d["eski"]) != 1:
            raise ValueError(f"K{d['k']}: metinde tek kez geçmiyor")
        yerler.append((metin.index(d["eski"]), d))
    yerler.sort(key=lambda x: x[0])
    out, son = [], 0
    for i, d in yerler:
        if i < son:
            raise ValueError(f"K{d['k']}: önceki maddeyle çakışıyor")
        out += [metin[son:i], f"〔E{d['k']}: {d['yeni']}〕" if isaretli else d["yeni"]]
        son = i + len(d["eski"])
    return "".join(out) + metin[son:]


def girdi_kur(metin: str, maddeler: list, zh: dict, koru: list, ek: str = "") -> str:
    out = [(S.ISTEMLER / ISTEM).read_text(encoding="utf-8").rstrip(), "\n---\n", ek.strip()]
    if koru:
        out.append("Korunan yerler:\n" + "\n".join(f"- {x}" for x in koru))
    out.append(f"<yeni>\n{S.front_matter_ayir(uygulanmis(metin, maddeler, True)).strip()}\n</yeni>")
    out.append("<cince>\n" + "\n".join(f"¶{k}: {zh[k]}" for k in sorted(zh)) + "\n</cince>")
    out.append("<maddeler>\n" + "\n\n".join(
        f"### E{d['k']}\n✗ {S.tek_satir(d['eski'])}\n✓ {S.tek_satir(d['yeni'])}" for d in maddeler) + "\n</maddeler>")
    return "\n\n".join(x for x in out if x) + "\n"


def ayristir(cevap: str, maddeler: list, koru: list) -> dict:
    """{k: {"karar", "once", "yeni", "not"}}; eksik, fazla ya da geçersiz kayıtta ValueError."""
    m = re.search(r"\{.*\}", cevap, re.S)
    if not m:
        raise ValueError("JSON yok")
    asil, out = {f"E{d['k']}": d for d in maddeler}, {}
    for c in json.loads(m.group(0))["ritim"]:
        d, karar = asil.get(c.get("id")), str(c.get("karar", "")).upper().translate(str.maketrans("İI", "II"))
        if d is None or karar not in KARARLAR or d["k"] in out:
            raise ValueError(f"geçersiz kayıt: {c}")
        yeni, not_ = d["yeni"], S.tek_satir(str(c.get("not") or ""))
        if karar == "YENIDEN":
            yeni = str(c.get("yeni") or "").strip().replace(" ⏎ ⏎ ", "\n\n")
            if not yeni or "〔" in yeni or "〕" in yeni:
                raise ValueError(f"yeni metin geçersiz: {c}")
            if yeni == d["eski"]:
                karar, yeni = "ESKI", d["yeni"]
            elif yeni == d["yeni"]:
                karar = "BIRAK"
            elif "\n" in yeni or "⏎" in yeni or "\n" in d["eski"]:
                karar, yeni, not_ = "BIRAK", d["yeni"], "çok paragraflı madde, ritim uygulanmadı"
            elif koku.korunuyor(d["eski"], yeni, koru):
                karar, yeni, not_ = "BIRAK", d["yeni"], "korunan yere dokunuyor, ritim uygulanmadı"
        out[d["k"]] = {"karar": karar, "once": d["yeni"], "yeni": yeni, "not": not_}
    if set(out) != {d["k"] for d in maddeler}:
        raise ValueError(f"eksik madde: {sorted({d['k'] for d in maddeler} - set(out))}")
    return out


def bolum_ritim(no: int, metin: str, maddeler: list, klasor: Path, sure: int = 1800) -> dict:
    zh, koru = O._zh_gruplari(no), koku.korunanlar(no)
    if not zh:
        raise RuntimeError(f"bölüm {no}: Çince bulunamadı")
    girdi = girdi_kur(metin, maddeler, zh, koru,
                      "\n\n".join(x for x in (O.yanki_blogu_akilli(no), S.ses_blogu(no, metin)) if x))
    cikti = klasor / f"ritim_{no}_{hashlib.sha256((MODEL + girdi).encode()).hexdigest()[:12]}.md"
    if cikti.exists():
        return ayristir(cikti.read_text(encoding="utf-8"), maddeler, koru)
    (klasor / f"ritim_{no}_girdi.md").write_text(girdi, encoding="utf-8")
    hata = None
    for _ in range(2):
        with tempfile.TemporaryDirectory(prefix="koku-ritim-") as gecici:
            s = motorlar.calistir(girdi, "codex", sure=sure, motor_model=MODEL, gecici=Path(gecici) / "x")
        if not s.ok:
            hata = s.hata
            if s.kota:
                break
            continue
        try:
            out = ayristir(s.metin, maddeler, koru)
        except (ValueError, KeyError, TypeError) as e:
            hata = e
            continue
        lotm.atomik_yaz(cikti, s.metin)
        print(f"  bölüm {no}: {dict(Counter(e['karar'] for e in out.values()))}", flush=True)
        return out
    raise RuntimeError(f"bölüm {no}: {hata}")


def oku(secimler: list, kaynak: Path, klasor: Path, paralel: int = 4) -> dict:
    """{k: kayıt}. Reddedilmiş madde uygulanmış sayılmaz ve sorulmaz."""
    klasor.mkdir(parents=True, exist_ok=True)
    gruplar = {}
    for s in secimler:
        if not s["ret"]:
            gruplar.setdefault(s["bolum"], []).append(s)

    def kos(is_):
        try:
            return bolum_ritim(is_[0], (kaynak / f"{is_[0]:04d}.md").read_text(encoding="utf-8"), is_[1], klasor)
        except Exception as e:  # öteki bölümler bitsin, biten iş saklanıyor
            return e

    out, hatalar = {}, []
    with ThreadPoolExecutor(max_workers=paralel) as h:
        for r in h.map(kos, gruplar.items()):
            if isinstance(r, Exception):
                hatalar.append(str(r))
            else:
                out |= r
    if hatalar:
        raise RuntimeError("; ".join(hatalar))
    return out


def cumle_sayisi(x: str) -> int:
    return len([c for c in re.split(r"(?<=[.!?…])[\"'”’_)]*\s+", x.strip()) if re.search(r"\w", c)])


def birlestiriyor(eski: str, once: str, yeni: str) -> bool:
    """Öneri ✗'yi bölmüş, ritim bunu geri topluyor."""
    return cumle_sayisi(once) > cumle_sayisi(eski) and cumle_sayisi(yeni) < cumle_sayisi(once)


def isaretli(s: dict) -> bool:
    """Kullanıcının karar verdiği madde (makinenin ön işareti sayılmaz)."""
    return s["ret"] or s["hep"] or (s["kabul"] and not s["on"])


def ritim_kur(kaynak: str, ritim: dict, metinler: dict, etiket: str) -> str:
    """Yeni inceleme. Sıra: karar bekleyenler, sonra ön işaretliler."""
    secim = {s["k"]: s for s in S.inceleme_oku(kaynak)}
    bloklar = {}
    for bolum in re.split(r"\n(?=## )", kaynak):
        for blok in re.split(r"\n(?=### K\d+ )", bolum)[1:]:
            bloklar[int(re.match(r"### K(\d+)", blok)[1])] = blok.rstrip()
    if set(secim) != set(bloklar):
        raise ValueError("inceleme maddeleri tutmuyor")
    grup = {"sor": [], "on": []}
    for k in sorted(bloklar, key=lambda k: (secim[k]["bolum"], k)):
        s, blok, r = secim[k], bloklar[k], ritim.get(k)
        r = r if (r and r["karar"] == "YENIDEN" and r["once"] == s["yeni"]
                  and birlestiriyor(s["eski"], r["once"], r["yeni"])) else None
        if r:
            if isaretli(s):
                ek = f" — Ritim (işaretiniz duruyor): «{S.tek_satir(r['yeni'])}» {r['not']}"
            else:
                blok = inceleme_sunucu.madde_yaz(blok, k, s["kabul"], False, False, r["yeni"])
                ek = f" — Ritim: {r['not']} (önceki öneri: «{S.tek_satir(s['yeni'])}»)"
                tam = " ".join(koku.cumle(metinler[s["bolum"]], s["eski"], r["yeni"]).split())
                if tam != " ".join(r["yeni"].split()):
                    ek += f" — Bütün cümle: «{tam}»"
            blok = re.sub(r"(?m)^Neden: (.*)$", lambda m: f"Neden: {m[1].split(' — Bütün cümle: «')[0] if 'Bütün cümle' in ek else m[1]}{ek}", blok, count=1)
        grup["on" if re.search(r"(?m)^Ön: ", blok) else "sor"].append(blok)
    metin = (f"# {etiket} — inceleme\n\nİlk bölüm karar bekliyor. "
             f"İkinci bölüm ön işaretli kabul: göz gezdirin, beğenmediğinizi ret yapın.\n`./calistir.sh okuma {etiket} --kararlar`\n\n"
             f"## 1. Karar bekleyenler ({len(grup['sor'])})\n\n" + "\n\n".join(grup["sor"])
             + f"\n\n## 2. Ön işaretli kabul ({len(grup['on'])})\n\n" + "\n\n".join(grup["on"]) + "\n")
    return metin


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("etiket", help="kısa inceleme (ör. koku-15-27-kisa)")
    ap.add_argument("--rapor", action="store_true", help="uygulanmış inceleme: yalnız ritim.json yaz")
    ap.add_argument("--once", type=Path, help="--rapor ile: uygulamadan önceki bölümlerin klasörü")
    ap.add_argument("--paralel", type=int, default=4)
    a = ap.parse_args(argv)
    kaynak_yol = O.RAPOR / a.etiket / "inceleme.md"
    hedef = O.RAPOR / (a.etiket.removesuffix("-kisa") + "-ritim")
    if (hedef / "inceleme.md").exists() and not a.rapor:
        print(f"HATA: {hedef / 'inceleme.md'} var; üstüne yazılmaz")
        return 1
    secimler = S.inceleme_oku(kaynak_yol.read_text(encoding="utf-8"))
    if a.rapor:
        if not a.once:
            ap.error("--rapor için --once gerekir")
        secimler = [s for s in secimler if s["kabul"]]
        for s in secimler:  # uygulamadan sonra elle düzeltilen maddeler
            s["yeni"] = simdiki(s, a.once, secimler)
    ritim = oku(secimler, a.once if a.rapor else S.BOLUMLER, hedef / "ritim", a.paralel)
    hedef.mkdir(parents=True, exist_ok=True)
    lotm.atomik_yaz(hedef / "ritim.json", json.dumps(ritim, ensure_ascii=False, indent=1))
    print(f"ritim: {len(ritim)} madde, {dict(Counter(e['karar'] for e in ritim.values()))}")
    if a.rapor:
        return 0
    # Kullanıcı bu arada işaret koymuş olabilir: kaynağı yeniden oku.
    kaynak = kaynak_yol.read_text(encoding="utf-8")
    metinler = {s["bolum"]: (S.BOLUMLER / f"{s['bolum']:04d}.md").read_text(encoding="utf-8") for s in secimler}
    metin = ritim_kur(kaynak_yol.read_text(encoding="utf-8"), ritim, metinler, hedef.name)
    lotm.atomik_yaz(hedef / "inceleme.md", metin)
    yeni = S.inceleme_oku(metin)
    print(f"{len(yeni)} madde, {sum(s['on'] for s in yeni)} ön işaretli -> {hedef / 'inceleme.md'}")
    if not S.ISARETLE:
        print("işaretleme: kapalı (LOTM_ISARETLE=0)")
        return 0
    import isaretle
    print("işaretleme: açık, model incelemeyi işaretliyor (LOTM_ISARETLE=0 kapatır)", flush=True)
    cikti = isaretle.calistir(hedef / "inceleme.md", sorted({s["bolum"] for s in yeni}), True, paralel=a.paralel)
    print(cikti)
    return int("HATA, işaretlenmedi" in cikti)


def simdiki(s: dict, once: Path, secimler: list) -> str:
    """Maddenin bölümdeki bugünkü karşılığı: önündeki ve ardındaki değişmemiş metinle bulunur."""
    ad = f"{s['bolum']:04d}.md"
    simdi, eski = ((d / ad).read_text(encoding="utf-8") for d in (S.BOLUMLER, once))
    if simdi.count(s["yeni"]) == 1:
        return s["yeni"]
    yerler = sorted((eski.index(d["eski"]), len(d["eski"])) for d in secimler if d["bolum"] == s["bolum"])
    i = eski.index(s["eski"])
    son = i + len(s["eski"])
    sol = eski[max([a + b for a, b in yerler if a < i] + [0]):i][-40:]
    sag = eski[son:min([a for a, _ in yerler if a >= son] + [len(eski)])][:40]
    m = re.findall(re.escape(sol) + r"(.{1,2000}?)" + re.escape(sag), simdi, re.S)
    if len(m) != 1:
        raise ValueError(f"K{s['k']}: bölümde bulunamadı")
    return m[0]


if __name__ == "__main__":
    sys.exit(main())
