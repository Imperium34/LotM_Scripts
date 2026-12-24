"""Okuma önerilerini sadakatin Çinceye bakarak tartması (23 Ara; varsayılan açık).

`sonra` sadakat girdisine okumanın ✓ önerilerini de koyar;
sadakat her birine UYGUN / ORTAK / AYKIRI der, birleştirme ORTAK'ı tek maddeye indirir.
`--okuma-onerisi-yok` ya da LOTM_OKUMA_ONERISI=0 kapatır.
`--okuma-onerisi-kiyas` aynı bölümde önerileri görmeyen sadakati ve onun birleştirmesini de
koşar (Ch_N/kiyas/) ve ikisini KIYAS.md'de karşılaştırır. İncelemeye yalnız denenen kol girer.
"""

import re
from pathlib import Path

SADAKAT_EKI = "LotM_QA_Sadakat_okuma_onerisi.md"
BIRLESTIR_EKI = "lotm_birlestirme_okuma_onerisi.md"
HUKUM = re.compile(r"(?m)^[\s*#>\-]*(O\d+)[\s*]*[—–:-]+[\s*]*(UYGUN|ORTAK|AYKIRI|bu partide değil)", re.I)


def _gerekce_ayir(metin: str) -> str:
    """Kalın başlıklı (Codex) çıktıda ✓ tek satırdır, hemen altındaki satır gerekçedir ama
    etiketi yok ya da '**Gerekçe.**' gibidir; okuma.py onu önerinin devamı sayar."""
    if not re.search(r"(?m)^[ >#-]*\*\*¶\d", metin):
        return metin
    out, onceki = [], ""
    for s in metin.splitlines():
        t = s.strip(" >")
        if re.match(r"(?:[-*+] )?\*{0,2}✓", onceki) and t and not re.match(r"(?:[-*+] )?\*{0,2}[✗✓¶#]", t):
            s = "Gerekçe: " + re.sub(r"^(?:[-+] )?\**Gerekçe\b[.:\s*—–-]*", "", t)
        out.append(s)
        onceki = t
    return "\n".join(out)


def oneriler(okuma_dosyalari: list, bolum_metni: str, no: int) -> list:
    """Okuma çıktılarındaki uygulanabilir öneriler; iki okuyucunun aynı önerisi bir kez."""
    import okuma
    out, gorulen = [], {}
    for yol in okuma_dosyalari:
        for b in okuma.okuma_ayristir(_gerekce_ayir(yol.read_text(encoding="utf-8")), bolum_metni, no)[0]:
            anahtar = (b["eski"], b["yeni"])
            if anahtar in gorulen:
                continue
            gorulen[anahtar] = True
            out.append({"no": b["p"], "x": " ".join(b["eski"].split()), "eski": b["eski"], "yeni": b["yeni"],
                        "kural": b.get("kural", ""), "neden": b.get("neden", "")})
    out.sort(key=lambda o: o["no"])
    for i, o in enumerate(out, 1):
        o["id"] = f"O{i}"
    return out


def satir(o: dict, grup=None) -> str:
    yer = f"okuma ¶{o['no']}" + (f" → hizalama ¶{grup}" if grup is not None else ", hizalamada yeri bulunamadı")
    return (f"{o['id']} ({yer}) · {o['kural']}\n✗ {o['eski']}\n✓ {o['yeni']}"
            + (f"\nGerekçe: {o['neden']}" if o["neden"] else ""))


def blok(satirlar: list) -> str:
    return "<okuma_onerileri>\n" + ("\n\n".join(satirlar) or "Bu partide öneri yok.") + "\n</okuma_onerileri>"


# ------------------------------------------------------------------ kıyas

def _yer(govde: str, d: dict):
    i = govde.find(d["eski"]) if d["eski"] else -1
    return None if i < 0 else (i, i + len(d["eski"]))


def _cakisir(a, b) -> bool:
    return bool(a and b and a[0] < b[1] and b[0] < a[1])


def rakip_gruplar(govde: str, maddeler: list) -> list:
    """Aynı sözcüklere dokunan KARAR maddelerinin grupları (sıra numaraları)."""
    yerler = [_yer(govde, d) for d in maddeler]
    gruplar = []
    for i, d in enumerate(maddeler):
        if d.get("sinif") != "KARAR" or yerler[i] is None:
            continue
        degen = [g for g in gruplar if any(_cakisir(yerler[i], yerler[j]) for j in g)]
        for g in degen:
            gruplar.remove(g)
        gruplar.append(sorted({i}.union(*degen)))
    return [g for g in gruplar if len(g) > 1]


def _kaynakli(d: dict, ad: str) -> bool:
    return ad in (d.get("kaynak") or [])


def _madde(d: dict) -> list:
    return [f"  - {d.get('kural', '')}", f"    ✗ {d['eski']}", f"    ✓ {d['yeni']}"]


def rapor(no: int, metin: str, yeni: dict, kor: dict, sadakat_ciktilari: list, hedef: int) -> str:
    """İki kolun aynı ham bölüme göre karşılaştırması. yeni: önerileri gören, kor: görmeyen."""
    import sonra as S
    import varsayilan as V
    govde = S.front_matter_ayir(metin)
    y, k = ([S.alanlari_tamamla(d) for d in v["duzeltmeler"]] for v in (yeni, kor))

    def say(m):
        karar = [i for i, d in enumerate(m) if d["sinif"] == "KARAR"]
        gr = rakip_gruplar(govde, m)
        # Hakemli maddeler denemede hep sorulur; kıyasta bu zorunluluk sayılmaz.
        yalin = [{a: b for a, b in d.items() if a != "hakem"} for d in m]
        return [len(karar), len(gr), sum(map(len, gr)), len(karar) - len(V.sec(govde, yalin, hedef)),
                sum(_kaynakli(d, "sadakat") for d in m)]

    adlar = ["Karar maddesi", "Rakip öneri olan yer", "Bu yerlerdeki madde", f"Sorulacak (hedef {hedef})",
             "Sadakat kaynaklı madde"]
    ky, kk = say(y), say(k)
    out = [f"# {no}. bölüm: okuma önerilerini gören ve görmeyen sadakat", "",
           "| | Görmeyen | Gören |", "|---|---:|---:|"]
    out += [f"| {ad} | {a} | {b} |" for ad, a, b in zip(adlar, kk, ky)]
    out += ["", "Aynı girdiyle iki koşu da birbirinden farklı çıkar; tek bölümdeki küçük farklar tesadüf olabilir.", ""]

    out.append("Sadakatin hükümleri (okuyucu başına):")
    for yol in sadakat_ciktilari:
        hukumler = [h.upper() for _, h in HUKUM.findall(yol.read_text(encoding="utf-8"))]
        out.append(f"- {yol.name}: " + ", ".join(f"{ad} {hukumler.count(ad)}" for ad in ("UYGUN", "ORTAK", "AYKIRI")))

    y_yer, k_yer = [_yer(govde, d) for d in y], [_yer(govde, d) for d in k]
    out += ["", "## Rakip yerler: görmeyen kol → gören kol"]
    for g in rakip_gruplar(govde, k):
        alan = (min(k_yer[i][0] for i in g), max(k_yer[i][1] for i in g))
        karsi = [d for d, z in zip(y, y_yer) if _cakisir(alan, z)]
        out += ["", f"### ¶{k[g[0]].get('p')}: {len(g)} madde → {len(karsi)}", "Görmeyen:"]
        for i in g:
            out += _madde(k[i])
        out.append("Gören:" if karsi else "Gören: madde yok")
        for d in karsi:
            out += _madde(d)
    for baslik, a, ayer, byer in (("Yalnız görmeyen kolun sadakat bulguları (gören kaçırmış olabilir)", k, k_yer, y_yer),
                                  ("Yalnız gören kolun sadakat bulguları", y, y_yer, k_yer)):
        tek = [d for d, z in zip(a, ayer) if _kaynakli(d, "sadakat") and not any(_cakisir(z, t) for t in byer)]
        out += ["", f"## {baslik}: {len(tek)}"]
        for d in tek:
            out += ["", f"¶{d.get('p')}"] + _madde(d) + [f"    {d.get('neden', '')}"]
    return "\n".join(out) + "\n"


KIYASA_KOPYA = ("1_okuma_cikti*.md", "1b_donem_cikti.md", "1c_ses_taban.md", "1c_ses_doruk_cikti.md",
                "3_duzeltme_cikti.md", "3_duzeltme_fark.diff", "4_triyaj_cikti.md")


def kiyas_klasoru_kur(asil: Path, hedef: Path) -> None:
    """Ortak geçişlerin çıktıları iki kolda aynı kalsın; motor etiketleri de taşınır."""
    import shutil
    hedef.mkdir(parents=True, exist_ok=True)
    for desen in KIYASA_KOPYA:
        for eski in hedef.glob(desen):
            if not (asil / eski.name).exists():
                eski.unlink()
        for p in asil.glob(desen):
            for q in (p, p.with_name(p.name + ".motor"), p.with_name(p.name + ".ayar.json")):
                if q.exists():
                    shutil.copy2(q, hedef / q.name)
