"""İncelemeyi editörün yerine işaretler: kabul, ret, açık; gerekirse ✓'yi yeniden yazar.

  ./calistir.sh isaretle 214                        sonra incelemesi (Reports/sonra/Ch_214/5_inceleme.md)
  ./calistir.sh isaretle --okuma koku-98-106-ritim  koku incelemesi, bölüm başına bir çağrı
  … --kuru                                          dosyaya yazmaz, sonucu basar
  … --motor codex                                   varsayılan claude (opus)

Yalnız inceleme dosyasını değiştirir, bölüme yazmaz. Kullanıcının işaretlediği maddeye dokunmaz.
Model önceki bölümlere ve kararlara bakabilir (son_bakis.kutuphane_kur). Önceki hâl yedeklenir.
İstem: Tools/Prompts/lotm_isaretle.md, beğeni: lotm_editor_olcutu.md. sonra.py ve koku_ritim.py
incelemeyi yazınca bunu çağırır; LOTM_ISARETLE=0 kapatır. İşaretleyicinin hâli ayrıca *.isaretleyici.md'de kalır.
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import inceleme_sunucu
import koku
import lotm
import motorlar
import okuma as O
import son_bakis as B
import sonra as S
from koku_ritim import uygulanmis

ISTEM = "lotm_isaretle.md"
KARARLAR = ("kabul", "ret", "acik")
EN_COK_EK = 6
BLOK = r"(?ms)^### K(\d+) · .*?(?=^### K\d+ |^## |\Z)"


def bloklar(inceleme: str) -> dict:
    return {int(m[1]): m[0] for m in re.finditer(BLOK, inceleme)}


def kullanicinin(s: dict, blok: str) -> bool:
    """Kutuyu kullanıcı mı işaretledi? Geçişlerin ön işaretinde 'Ön: <karar>' ile kutu aynıdır."""
    if s["hep"]:
        return True
    if not (s["kabul"] or s["ret"]):
        return False
    on = re.search(r"(?m)^Ön: (kabul|ret)\b(.*)$", blok)
    return not on or "onaylandı" in on[2] or on[1] != ("kabul" if s["kabul"] else "ret")


def bekleyenler(inceleme: str, no: int | None = None) -> list:
    b = bloklar(inceleme)
    return [s for s in S.inceleme_oku(inceleme)
            if (no is None or s["bolum"] in (None, no)) and not kullanicinin(s, b[s["k"]])]


def kilitliler(inceleme: str, no: int | None = None) -> list:
    acik = {s["k"] for s in bekleyenler(inceleme, no)}
    return [s for s in S.inceleme_oku(inceleme) if (no is None or s["bolum"] in (None, no)) and s["k"] not in acik]


def girdi_kur(no: int, metin: str, inceleme: str, zh: dict, koku_mu: bool) -> str:
    oku = lambda ad: (S.ISTEMLER / ad).read_text(encoding="utf-8").strip()  # noqa: E731
    paragraf = S.front_matter_ayir(metin).strip().split("\n\n")
    b = bloklar(inceleme)

    def neden(k):
        m = re.search(r"(?m)^Neden: (.*)$", b[k])
        return m[1] if m else ""
    k = [f"### K{d['k']} · ¶{d['p']} · {d['kural']}\n✗ {S.tek_satir(d['eski'])}\n✓ {S.tek_satir(d['yeni'])}\nNeden: {neden(d['k'])}"
         for d in bekleyenler(inceleme, no)]
    kilit = [f"- K{d['k']}: {'kabul' if d['kabul'] else 'ret'} ✗ {S.tek_satir(d['eski'])} ✓ {S.tek_satir(d['yeni'])}"
             for d in kilitliler(inceleme, no)]
    u = [] if koku_mu else [f"### U{d['i']} · ¶{d['p']} · {d['kural']}\n✗ {S.tek_satir(d['eski'])}\n✓ {S.tek_satir(d['yeni'])}"
                            for d in S.uygulanan_oku(inceleme) if not d["geri"]]
    return "\n\n".join(x for x in (
        oku(ISTEM), "---", f"<olcut>\n{oku(B.OLCUT)}\n</olcut>", O.yanki_blogu_akilli(no).strip(), S.ses_blogu(no, metin),
        "<bolum>\n" + "\n".join(f"¶{i}\nZH {S.tek_satir(str(zh.get(i, '')))}\nTR {S.tek_satir(p)}"
                                for i, p in enumerate(paragraf, 1)) + "\n</bolum>",
        "<yazilanlar>\n" + "\n\n".join(u) + "\n</yazilanlar>" if u else "",
        "<editorun_isaretledikleri>\nBunlar kapalı; yerlerine dokunma.\n" + "\n".join(kilit) + "\n</editorun_isaretledikleri>" if kilit else "",
        "<maddeler>\n" + "\n\n".join(k) + "\n</maddeler>") if x) + "\n"


def parca_kusuru(metin: str, eski: str, onceki: str, yeni: str) -> str | None:
    """Yeni ✓ yalnız ✗'nin yerini mi tutuyor?"""
    if not yeni.strip():
        return "boş"
    bozuk = S.bozuk_oneri(eski, yeni)
    if bozuk:
        return bozuk
    if yeni.count("\n") != eski.count("\n") and yeni.count("\n") != onceki.count("\n"):
        return "paragraf sayısı değişmiş"
    i = metin.find(eski)
    sol, sag = metin[:i].rsplit("\n", 1)[-1], metin[i + len(eski):].split("\n", 1)[0]
    for yan, var in ((sol.strip()[-25:], yeni), (sag.strip()[:25], yeni)):
        if len(yan) >= 12 and yan in var and yan not in eski:
            return f"✗'nin dışındaki metni yineliyor: «{yan}»"
    if len(eski) > 60 and len(yeni) < 0.5 * min(len(eski), len(onceki)):
        return "✗'nin bir bölümü düşmüş"
    return None


def ayristir(cevap: str, metin: str, inceleme: str, no: int, koku_mu: bool) -> tuple:
    """(sonuç, hatalar). Hatalar modele geri verilir."""
    m = re.search(r"\{.*\}", cevap, re.S)
    if not m:
        return None, ["JSON yok"]
    try:
        d = json.loads(m[0])
        kararlar = {x["id"]: x for x in d["maddeler"]}
        u_kararlar = {x["id"]: x for x in d.get("yazilanlar") or []}
        ekler, bak = list(d.get("ekle") or []), [str(x) for x in d.get("bak") or []]
        yinelenen = len(kararlar) != len(d["maddeler"]) or len(u_kararlar) != len(d.get("yazilanlar") or [])
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        return None, [f"JSON okunamadı: {e}"]
    hata = ["aynı id iki kez"] if yinelenen else []
    k = {f"K{s['k']}": s for s in bekleyenler(inceleme, no)}
    u = {} if koku_mu else {f"U{x['i']}": x for x in S.uygulanan_oku(inceleme) if not x["geri"]}
    for ad, beklenen, gelen in (("maddeler", k, kararlar), ("yazilanlar", u, u_kararlar)):
        if set(beklenen) != set(gelen):
            hata.append(f"{ad}: eksik {sorted(set(beklenen) - set(gelen))}, fazla {sorted(set(gelen) - set(beklenen))}")
    hata += [f"{i}: hüküm kal ya da geri olmalı" for i, x in u_kararlar.items() if x.get("hukum") not in ("kal", "geri")]
    kabul = []
    for i, x in kararlar.items():
        if i not in k:
            continue
        s = k[i]
        if x.get("karar") not in KARARLAR:
            hata.append(f"{i}: geçersiz karar {x.get('karar')}")
            continue
        yeni = x.get("yeni")
        x["yeni"] = yeni = str(yeni).replace(" ⏎ ", "\n").strip("\n") if yeni and x["karar"] != "ret" else None
        if yeni == s["yeni"]:
            x["yeni"] = yeni = None
        if yeni and (kusur := parca_kusuru(metin, s["eski"], s["yeni"], yeni)):
            hata.append(f"{i}: yeni: {kusur}")
        if x["karar"] == "kabul":
            kabul.append({**s, "yeni": yeni or s["yeni"]})
    for s in kilitliler(inceleme, no):
        if s["kabul"]:
            kabul.append(s)
    koru, temiz = koku.korunanlar(no), []
    for n, x in enumerate(ekler[:EN_COK_EK]):
        eski, yeni = str(x.get("eski") or ""), str(x.get("yeni") or "")
        kusur = ("bölümde tam bir kez geçmiyor" if not eski or metin.count(eski) != 1 else "çok paragraflı" if "\n" in eski + yeni
                 else parca_kusuru(metin, eski, yeni, yeni) or ("editörün koruduğu metin" if koku.korunuyor(eski, yeni, koru) else None))
        if kusur:
            hata.append(f"ekle {n + 1} «{eski[:50]}»: {kusur}")
        else:
            temiz.append({"eski": eski, "yeni": yeni, "neden": str(x.get("neden") or "")})
    # Çakışma: önce kabul edilenler, sonra ekler; biri ötekinin yerine dokunamaz.
    yerler = []
    for ad, eski in [(f"K{s['k']}", s["eski"]) for s in kabul] + [(f"ekle «{x['eski'][:50]}»", x["eski"]) for x in temiz]:
        if metin.count(eski) != 1:
            hata.append(f"{ad}: ✗ metinde {metin.count(eski)} kez")
            continue
        a, z = metin.index(eski), metin.index(eski) + len(eski)
        hata += [f"{ad} ile {o} aynı yere dokunuyor; birini ret yap" for o, a2, z2 in yerler if a < z2 and a2 < z]
        yerler.append((ad, a, z))
    return {"maddeler": kararlar, "yazilanlar": u_kararlar, "ekle": temiz, "bak": [x for x in bak if x in k][:5]}, hata


def isaretle(inceleme: str, sonuc: dict, anlik: str, no: int, metin: str, koku_mu: bool) -> tuple:
    """(yeni inceleme, atlananlar). `anlik`: modele verilen hâl; o sırada değişen madde atlanır."""
    eski_b, atlanan = bloklar(anlik), []
    duz = lambda b: re.sub(r"(?m)^(### K\d+ .*|Ön: .*)$\n?", "", b).strip()  # noqa: E731
    for i, x in sonuc["maddeler"].items():
        k = int(i[1:])
        simdi = bloklar(inceleme).get(k, "")
        if duz(simdi) != duz(eski_b[k]):
            atlanan.append(f"{i}: bu sırada değişmiş")
            continue
        karar, yeni, blok = x["karar"], x["yeni"], simdi
        if "\nDikkat: " in blok and karar == "kabul" and not yeni:
            karar, x["karar"], x["neden"] = "acik", "acik", "Maddede 'Dikkat' uyarısı var."
        onceki = (re.search(r"(?m)^✓ (.*)$", blok) or ["", ""])[1]
        blok = re.sub(r"(?m)^Ön: .*\n", "", blok)
        blok = inceleme_sunucu.madde_yaz(blok, k, karar == "kabul", karar == "ret", False, yeni)
        neden = S.tek_satir(str(x.get("neden") or ""))
        ek = (f" (önceki öneri: «{onceki}»)" if yeni else "")
        if neden or ek:
            etiket = {"kabul": "İşaret", "ret": "İşaret: ret", "acik": "İşaret: size kaldı, önerim ✓"}[karar]
            blok = re.sub(r"(?m)^Neden: (.*)$", lambda m: f"Neden: {etiket}. {neden}{ek} — "
                          + (re.sub(r" — Bütün cümle: «[^\n]*?»(?= — |$)", "", m[1]) if yeni else m[1]), blok, count=1)
        if karar != "acik":
            blok = re.sub(r"(?m)^(\[.\] kabul )", lambda m: f"Ön: {karar} (işaretleyici, Çinceyle okudu)\n{m[1]}", blok, count=1)
        inceleme = inceleme.replace(simdi, blok, 1)
    if not koku_mu:
        for d in S.uygulanan_oku(inceleme):
            x = sonuc["yazilanlar"].get(f"U{d['i']}")
            if x and x["hukum"] == "geri":
                desen = f"  ✗ {S.tek_satir(d['eski'])}\n  ✓ {S.tek_satir(d['yeni'])}\n  [ ] geri al"
                if inceleme.count(desen) == 1:
                    inceleme = inceleme.replace(desen, desen.replace("[ ]", "[x]"))
                else:
                    atlanan.append(f"U{d['i']}: kutusu bulunamadı")
    if sonuc["ekle"]:
        k = max(bloklar(inceleme), default=0)
        paragraf, yeni_b = S.front_matter_ayir(metin).strip().split("\n\n"), []
        for x in sonuc["ekle"]:
            k += 1
            x["k"] = k
            p = next(i for i, t in enumerate(paragraf, 1) if x["eski"] in t)
            yeni_b.append(f"### K{k} · {f'Ch_{no} · ' if koku_mu else ''}¶{p} · KARAR · işaret yeni bulgu\n✗ {x['eski']}\n✓ {x['yeni']}\n"
                          f"Neden: {S.tek_satir(x['neden'])}\nKaynak: isaretle\nÖn: kabul (işaretleyici, Çinceyle okudu)\n"
                          "[x] kabul   [ ] ret   [ ] hep\n\n")
        m = re.search(r"(?m)^### K\d+ ", inceleme)
        inceleme = inceleme[:m.start()] + "".join(yeni_b) + inceleme[m.start():]
    return inceleme, atlanan


def cagir(no: int, metin: str, inceleme: str, koku_mu: bool, motor: str = "claude", sure: int = 2400) -> dict:
    zh = O._zh_gruplari(no)
    if not zh:
        raise RuntimeError(f"bölüm {no}: Çince bulunamadı")
    girdi = girdi_kur(no, metin, inceleme, zh, koku_mu)
    ek, t0, hata = "", time.time(), ["cevap yok"]
    for tur in range(3):
        with tempfile.TemporaryDirectory(prefix="isaretle-") as g:
            s = motorlar.calistir(girdi + ek, motor, sure=sure, cwd=B.kutuphane_kur(Path(g) / "k", no - 1),
                                  motor_model=motorlar.MODELLER[motor]["yuksek"], gecici=Path(g) / "x",
                                  ek_argumanlar=B.ARAMA_EK if motor == "claude" else None,
                                  agy_dosya_okur=motor == "antigravity")
        if not s.ok:
            hata = [s.hata]
            if s.kota:
                break
            continue
        sonuc, hata = ayristir(s.metin, metin, inceleme, no, koku_mu)
        if not hata:
            return {**sonuc, "sure": round(time.time() - t0), "tur": tur + 1}
        ek = (f"\n<onceki_cevap>\n{s.metin}\n</onceki_cevap>\n\nÖnceki cevabın geçmedi. Yalnız şunları düzelt, "
              "gerisini koruyarak bütün JSON'u yeniden yaz:\n- " + "\n- ".join(hata) + "\n")
    raise RuntimeError(f"bölüm {no}: " + "; ".join(str(h) for h in hata)[:600])


def bicim_farki(no: int, metin: str, inceleme: str) -> list:
    """Ön kabuller (ve geri alınanlar) uygulanırsa biçim denetiminde yeni HATA çıkar mı?"""
    import subprocess
    sonra = uygulanmis(metin, [s for s in S.inceleme_oku(inceleme) if s["bolum"] in (None, no) and s["kabul"]])
    for d in S.uygulanan_oku(inceleme):
        if d["geri"] and sonra.count(d["yeni"]) == 1:
            sonra = sonra.replace(d["yeni"], d["eski"])
    cikti = []
    for t in (metin, sonra):
        with tempfile.TemporaryDirectory(prefix="isaretle-bicim-") as g:
            (Path(g) / f"{no:04d}.md").write_text(t, encoding="utf-8")
            p = subprocess.run([sys.executable, str(Path(__file__).with_name("bicim_denetle.py")), "--bolum", str(no), "--bolumler", g],
                               capture_output=True, text=True)
            cikti.append([x.strip() for x in p.stdout.splitlines() if "HATA" in x and "toplam" not in x])
    return [x for x in cikti[1] if x not in cikti[0]]


def rapor(no: int, sonuc: dict, inceleme: str, yeni_hata: list, atlanan: list) -> str:
    k = {f"K{s['k']}": s for s in S.inceleme_oku(inceleme)}
    say = {c: sum(x["karar"] == c for x in sonuc["maddeler"].values()) for c in KARARLAR}
    yeniden = [i for i, x in sonuc["maddeler"].items() if x["karar"] == "kabul" and x["yeni"]]
    geri = [i for i, x in sonuc["yazilanlar"].items() if x["hukum"] == "geri"]
    out = [f"## Bölüm {no}", f"{say['kabul']} kabul ({len(yeniden)} tanesi yeniden yazıldı), {say['ret']} ret, {say['acik']} size kaldı; "
           f"{len(geri)} otomatik değişiklik geri alınacak, {len(sonuc['ekle'])} yeni madde."]

    def satir(i):
        return f"- {i} ¶{k[i]['p']}: {S.tek_satir(str(sonuc['maddeler'][i].get('neden') or ''))}\n  ✗ {S.tek_satir(k[i]['eski'])}\n  ✓ {S.tek_satir(k[i]['yeni'])}"
    acik = [i for i, x in sonuc["maddeler"].items() if x["karar"] == "acik"]
    if acik:
        out.append("Seçim sizin (önerim ✓, istediğinizi `e` ile yapıştırın):\n" + "\n".join(map(satir, acik)))
    bak = [i for i in sonuc["bak"] if i not in acik]
    if bak:
        out.append("Bakmaya değer:\n" + "\n".join(map(satir, bak)))
    if sonuc["ekle"]:
        out.append("Yeni maddeler:\n" + "\n".join(f"- K{x['k']}: {x['neden']}\n  ✗ {x['eski']}\n  ✓ {x['yeni']}" for x in sonuc["ekle"]))
    if geri:
        u = {f"U{d['i']}": d for d in S.uygulanan_oku(inceleme)}
        out.append("Geri alınacaklar:\n" + "\n".join(f"- {i}: {sonuc['yazilanlar'][i].get('neden') or ''}\n  ✗ {S.tek_satir(u[i]['yeni'])}\n  ✓ {S.tek_satir(u[i]['eski'])}" for i in geri))
    if yeni_hata:
        out.append("DİKKAT, uygulanırsa biçim hatası:\n" + "\n".join(f"- {x}" for x in yeni_hata))
    if atlanan:
        out.append("Atlandı:\n" + "\n".join(f"- {x}" for x in atlanan))
    return "\n\n".join(out)


def calistir(yol: Path, nolar: list, koku_mu: bool, motor: str = "claude", kuru: bool = False, paralel: int = 3) -> str:
    anlik = yol.read_text(encoding="utf-8")
    metin = {n: (S.BOLUMLER / f"{n:04d}.md").read_text(encoding="utf-8") for n in nolar}
    nolar = [n for n in nolar if bekleyenler(anlik, n)]

    def kos(n):
        try:
            return n, cagir(n, metin[n], anlik, koku_mu, motor)
        except RuntimeError as e:
            return n, str(e)
    with ThreadPoolExecutor(paralel) as h:
        sonuclar = list(h.map(kos, nolar))
    simdi, parcalar, gunluk = yol.read_text(encoding="utf-8"), [], {}
    for n, r in sonuclar:
        if isinstance(r, str):
            parcalar.append(f"## Bölüm {n}\nHATA, işaretlenmedi: {r}")
            continue
        simdi, atlanan = isaretle(simdi, r, anlik, n, metin[n], koku_mu)
        try:
            yeni_hata = bicim_farki(n, metin[n], simdi)
        except ValueError as e:
            yeni_hata = [str(e)]
        parcalar.append(rapor(n, r, simdi, yeni_hata, atlanan))
        gunluk[n] = r
    cikti = "\n\n".join(parcalar) or "İşaretlenecek madde yok."
    if gunluk and not kuru:
        yedek = S.KOK / "yedek" / datetime.now().strftime("%Y-%m-%d") / f"isaretle-{yol.parent.name}-{datetime.now():%H%M%S}"
        yedek.mkdir(parents=True)
        shutil.copy2(yol, yedek / yol.name)
        lotm.atomik_yaz(yol, simdi)
        lotm.atomik_yaz(yol.with_suffix(".isaretleyici.md"), simdi)
        lotm.atomik_yaz(yol.with_name("isaretle.json"), json.dumps(gunluk, ensure_ascii=False, indent=1))
        lotm.atomik_yaz(yol.with_name("isaretle.md"), cikti + "\n")
    return cikti


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("no", type=int, nargs="?")
    ap.add_argument("--okuma", metavar="ETİKET", help="Reports/okuma altındaki koku incelemesi")
    ap.add_argument("--bolum", type=int, nargs="+", help="--okuma ile: yalnız bu bölümler")
    ap.add_argument("--motor", choices=motorlar.MOTORLAR, default="claude")
    ap.add_argument("--paralel", type=int, default=3)
    ap.add_argument("--kuru", action="store_true")
    a = ap.parse_args(argv)
    if (a.no is None) == (a.okuma is None):
        ap.error("bölüm numarası ya da --okuma verin")
    yol = O.RAPOR / a.okuma / "inceleme.md" if a.okuma else S.RAPOR / f"Ch_{a.no}" / "5_inceleme.md"
    if not yol.exists():
        print(f"HATA: {yol} yok")
        return 1
    nolar = [a.no] if a.no else sorted({s["bolum"] for s in S.inceleme_oku(yol.read_text(encoding="utf-8"))})
    if a.bolum:
        nolar = [n for n in nolar if n in a.bolum]
    cikti = calistir(yol, nolar, bool(a.okuma), a.motor, a.kuru, a.paralel)
    print(cikti)
    return int("HATA, işaretlenmedi" in cikti)


if __name__ == "__main__":
    sys.exit(main())
