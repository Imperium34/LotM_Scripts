"""Koku önerilerinin son okuması: Çince denetiminden sonra, ayıklamadan önce (koku_ele.py çağırır).

  python3 koku_cila.py koku-15-27      -> Reports/okuma/koku-15-27/cila.json

Bölüm başına bir çağrı (codex yüksek): Türkçe bölüm + bölümün bütün Çincesi + öneriler.
Her öneri KAL, DEGISTIR ya da DUSUR alır. İncelemeye ve bölümlere dokunmaz; koku_ele.py
sonucu kısa incelemeye işler. Biten bölümler saklanır, yarım kalan koşu kaldığı yerden sürer.
İstem: Tools/Prompts/lotm_koku_cila.md.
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

import koku
import lotm
import motorlar
import okuma as O
import sonra as S

ISTEM = "lotm_koku_cila.md"
KARARLAR = ("KAL", "DEGISTIR", "DUSUR")
MODEL = motorlar.MODELLER["codex"]["yuksek"]


def girdi_kur(no: int, bolum_metni: str, maddeler: list, zh: dict, koru: list, ek: str = "") -> str:
    """maddeler: S.inceleme_oku kayıtları (k, eski, yeni)."""
    out = [(S.ISTEMLER / ISTEM).read_text(encoding="utf-8").rstrip(), "\n---\n", ek.strip()]
    if koru:
        out.append("Korunan yerler:\n" + "\n".join(f"- {x}" for x in koru))
    out.append(f"<turkce>\n{S.front_matter_ayir(bolum_metni).strip()}\n</turkce>")
    out.append("<cince>\n" + "\n".join(f"¶{k}: {zh[k]}" for k in sorted(zh)) + "\n</cince>")
    out.append("<oneriler>\n" + "\n\n".join(
        f"### E{d['k']}\n✗ {S.tek_satir(d['eski'])}\n✓ {S.tek_satir(d['yeni'])}\n"
        f"Uygulanınca: {S.tek_satir(koku.cumle(bolum_metni, d['eski'], d['yeni']))}" for d in maddeler) + "\n</oneriler>")
    return "\n\n".join(x for x in out if x) + "\n"


def ayristir(cevap: str, maddeler: list, koru: list) -> dict:
    """{k: {"karar", "once", "yeni", "not"}}; eksik, fazla ya da geçersiz kayıtta ValueError."""
    m = re.search(r"\{.*\}", cevap, re.S)
    if not m:
        raise ValueError("JSON yok")
    asil, out = {f"E{d['k']}": d for d in maddeler}, {}
    for c in json.loads(m.group(0))["cila"]:
        d, karar = asil.get(c.get("id")), str(c.get("karar", "")).upper().translate(str.maketrans("İĞŞÜ", "IGSU"))
        if d is None or karar not in KARARLAR or d["k"] in out:
            raise ValueError(f"geçersiz kayıt: {c}")
        yeni, not_ = d["yeni"], S.tek_satir(str(c.get("not") or ""))
        if karar == "DEGISTIR":
            yeni = str(c.get("yeni") or "").strip().replace(" ⏎ ⏎ ", "\n\n")
            if not yeni:
                raise ValueError(f"yeni metin yok: {c}")
            if "\n" in yeni or "⏎" in yeni or "\n" in d["eski"]:
                karar, yeni, not_ = "KAL", d["yeni"], "çok paragraflı madde, cila uygulanmadı"
            elif yeni == d["eski"]:
                karar, yeni = "DUSUR", d["yeni"]
            elif yeni == d["yeni"]:
                karar = "KAL"
            elif koku.korunuyor(d["eski"], yeni, koru):
                karar, yeni, not_ = "DUSUR", d["yeni"], "korunan yere dokunuyor"
        out[d["k"]] = {"karar": karar, "once": d["yeni"], "yeni": yeni, "not": not_}
    if set(out) != {d["k"] for d in maddeler}:
        raise ValueError(f"eksik madde: {sorted({d['k'] for d in maddeler} - set(out))}")
    return out


SONRA_NOTU = "Bu koşuda Çince denetimi senden sonra gelir: önerileri Çinceyle ilk sen karşılaştırıyorsun."


def sonra_cilala(no: int, ham: Path, klasor: Path) -> Path:
    """`sonra` içindeki koku çıktısını cilalar; sadakat ve birleştirme bu dosyayı okur.
    Aynı biçim (✗ ✓ G P), düşenler çıkarılır: soru sayısı artmaz."""
    metin = (S.BOLUMLER / f"{no:04d}.md").read_text(encoding="utf-8")
    bulgular = koku.ayristir(ham.read_text(encoding="utf-8"), metin, no)[0]
    maddeler = [{**d, "k": k} for k, d in enumerate(bulgular, 1)]
    karar = bolum_cila(no, maddeler, klasor / "koku_cila", not_=SONRA_NOTU) if maddeler else {}
    out = []
    for d in maddeler:
        c = karar[d["k"]]
        if c["karar"] != "DUSUR":
            ek = f" — Cila: {c['not']} (önceki öneri: «{S.tek_satir(c['once'])}»)" if c["karar"] == "DEGISTIR" else ""
            out.append(f"✗ {d['eski']}\n✓ {c['yeni']}\nG: {d['neden']}{ek}\nP: {d['puan']}")
    hedef = klasor / "1d_koku_cila.md"
    lotm.atomik_yaz(hedef, "\n\n".join(out) + "\n" if out else "Bulgu yok.\n")
    lotm.atomik_yaz(klasor / "1d_koku_cila.json", json.dumps(
        [{**karar[d["k"]], "eski": d["eski"]} for d in maddeler], ensure_ascii=False, indent=1))
    return hedef


def bolum_cila(no: int, maddeler: list, klasor: Path, sure: int = 1800, not_: str = "") -> dict:
    metin = (S.BOLUMLER / f"{no:04d}.md").read_text(encoding="utf-8")
    zh, koru = O._zh_gruplari(no), koku.korunanlar(no)
    if not zh:
        raise RuntimeError(f"bölüm {no}: Çince bulunamadı")
    girdi = girdi_kur(no, metin, maddeler, zh, koru,
                      "\n\n".join(x for x in (not_, O.yanki_blogu_akilli(no), S.ses_blogu(no, metin)) if x))
    iz = hashlib.sha256((MODEL + girdi).encode()).hexdigest()[:12]
    cikti = klasor / f"cila_{no}_{iz}.md"
    if cikti.exists():
        return ayristir(cikti.read_text(encoding="utf-8"), maddeler, koru)
    klasor.mkdir(parents=True, exist_ok=True)
    (klasor / f"cila_{no}_girdi.md").write_text(girdi, encoding="utf-8")
    hata = None
    for _ in range(2):
        with tempfile.TemporaryDirectory(prefix="koku-cila-") as gecici:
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


def cilala(secimler: list, klasor: Path, paralel: int = 4) -> dict:
    """{k: kayıt}. Kullanıcının işaretlediği maddeler atlanır."""
    klasor.mkdir(parents=True, exist_ok=True)
    gruplar = {}
    for s in secimler:
        if not (s["kabul"] or s["ret"] or s["hep"]):
            gruplar.setdefault(s["bolum"], []).append(s)
    out, hatalar = {}, []

    def kos(is_):
        try:
            return bolum_cila(*is_, klasor)
        except Exception as e:  # öteki bölümler bitsin, biten iş saklanıyor
            return e

    with ThreadPoolExecutor(max_workers=paralel) as h:
        for r in h.map(kos, gruplar.items()):
            if isinstance(r, Exception):
                hatalar.append(str(r))
            else:
                out.update(r)
    if hatalar:
        raise RuntimeError("; ".join(hatalar))
    return out


def calistir(etiket: str, paralel: int = 4) -> dict:
    kaynak = O.RAPOR / etiket / "inceleme.md"
    out = cilala(S.inceleme_oku(kaynak.read_text(encoding="utf-8")), kaynak.parent / "cila", paralel)
    lotm.atomik_yaz(kaynak.parent / "cila.json", json.dumps(out, ensure_ascii=False, indent=1))
    print(f"cila: {len(out)} madde, {dict(Counter(e['karar'] for e in out.values()))}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("etiket")
    ap.add_argument("--paralel", type=int, default=4)
    a = ap.parse_args(argv)
    calistir(a.etiket, a.paralel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
