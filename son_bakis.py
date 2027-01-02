"""Son bakış: sorulmadan uygulanan değişiklikleri işaretlemeden önce bir kez daha okur (sonra.py çağırır).

  python3 son_bakis.py N --kuru [--arama]   bölüme ve incelemeye yazmadan sonucu basar
  python3 son_bakis.py N --sakla            deneme: aramasız ve aramalı koşar, sonucu BASMADAN saklar

Bölüm başına bir çağrı (Claude opus: cila Codex'te, sadakat Gemini'de olduğu için üçüncü göz).
Kötüleştiren değişikliği geri alır, en çok beş açık sürçmeyi düzeltir, bekleyen en çok beş maddeye
görüş yazar. Soru eklemez. Yazdıkları "Uygulananlar"da durur, inceleme sayfasında `g` ile döner.
İstem: Tools/Prompts/lotm_son_bakis.md, beğeni: lotm_editor_olcutu.md. LOTM_SON_BAKIS=0 kapatır, =1 açar.
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import koku
import motorlar
import okuma as O
import sonra as S

ISTEM, OLCUT, ARAMA_ISTEMI = "lotm_son_bakis.md", "lotm_editor_olcutu.md", "lotm_son_bakis_arama.md"
ARAMA_ARACLARI = ["Read", "Grep"]
EN_COK = 5
CIKTI = "6_son_bakis.json"
ARAMA_EK = ["--tools", ",".join(ARAMA_ARACLARI), "--allowedTools", ",".join(ARAMA_ARACLARI), "--strict-mcp-config"]


def kutuphane_kur(hedef: Path, son: int) -> Path:
    """Aramalı kipin okuyabildiği tek klasör: yalnız `son` ve öncesi. Sınır istemde değil dosyalardadır;
    denetlenen bölümün incelemesi, yedekler ve devir notları buraya hiç girmez."""
    (hedef / "bolumler").mkdir(parents=True)
    (hedef / "sesler").mkdir()
    for n in range(1, son + 1):
        yol = S.BOLUMLER / f"{n:04d}.md"
        if yol.exists():
            zh = O._zh_gruplari(n) or {}
            tr = S.front_matter_ayir(yol.read_text(encoding="utf-8")).strip().split("\n\n")
            (hedef / "bolumler" / yol.with_suffix(".tsv").name).write_text("".join(
                f"¶{i}\t{S.tek_satir(str(zh.get(i, '')))}\t{S.tek_satir(p)}\n" for i, p in enumerate(tr, 1)), encoding="utf-8")
    satirlar = ["bölüm\tkarar\tkural\teski\tönerilen\n"]
    for yol in sorted(S.RAPOR.glob("Ch_*/5_inceleme.md"), key=lambda y: int(re.sub(r"\D", "", y.parent.name) or 0)):
        m = re.fullmatch(r"Ch_(\d+)", yol.parent.name)
        if not m or int(m[1]) > son:
            continue
        for k in S.inceleme_oku(yol.read_text(encoding="utf-8")):
            if bool(k["kabul"]) != bool(k["ret"]):
                satirlar.append("\t".join((m[1], "kabul" if k["kabul"] else "ret", k["kural"],
                                          S.tek_satir(k["eski"]), S.tek_satir(k["yeni"]))) + "\n")
    (hedef / "gecmis_kararlar.tsv").write_text("".join(satirlar), encoding="utf-8")
    araclar = S.KOK / "Tools"

    def suz(metin, bol):  # sonraki bölümlerden söz eden parçalar girmez
        sayi = re.compile(r"(?<![\d#.])(\d{3,4})(?![\d.])")
        return "".join(b for b in re.split(bol, metin) if not any(son < int(x) < 1500 for x in sayi.findall(b)))
    (hedef / "kararlar.md").write_text(suz((araclar / "kararlar.md").read_text(encoding="utf-8"), r"(?m)^(?=- )"), encoding="utf-8")
    kilit = araclar / "handoffs" / "30_kararlar.md"
    if kilit.exists():
        (hedef / "kilitli_kararlar.md").write_text(suz(kilit.read_text(encoding="utf-8"), r"(?m)^(?=- )"), encoding="utf-8")
    (hedef / "words.md").write_text(suz(S.KELIMELER.read_text(encoding="utf-8"), r"(?m)^(?=- )"), encoding="utf-8")
    (hedef / "Echo_Notes.md").write_text(suz((araclar / "Voice_Maps" / "Echo_Notes.md").read_text(encoding="utf-8"),
                                             r"(?m)^(?=### #)"), encoding="utf-8")
    shutil.copy(S.lotm.SOZLUK_YOLU, hedef / "sozluk.yml")
    for ad in ("Klein.md", "Side_Character_Maps.md", "Divan_Rule.md"):
        shutil.copy(araclar / "Voice_Maps" / ad, hedef / "sesler" / ad)
    return hedef


def girdi_kur(metin: str, inceleme: str, zh: dict, ek: str = "", arama: bool = False) -> str:
    def madde(on, d, kim):
        return (f"### {on}{d['i' if on == 'U' else 'k']} · {d['kural']}{kim}\n"
                f"✗ {S.tek_satir(d['eski'])}\n✓ {S.tek_satir(d['yeni'])}")
    u = [madde("U", d, f" ({d['kaynak']})") for d in S.uygulanan_oku(inceleme)]
    k = [madde("K", d, "") for d in S.inceleme_oku(inceleme)]
    return "\n\n".join(x for x in (
        (S.ISTEMLER / ISTEM).read_text(encoding="utf-8").rstrip(),
        (S.ISTEMLER / ARAMA_ISTEMI).read_text(encoding="utf-8").rstrip() if arama else "", "---",
        "<olcut>\n" + (S.ISTEMLER / OLCUT).read_text(encoding="utf-8").strip() + "\n</olcut>", ek.strip(),
        f"<turkce>\n{S.front_matter_ayir(metin).strip()}\n</turkce>",
        "<cince>\n" + "\n".join(f"¶{n}: {zh[n]}" for n in sorted(zh)) + "\n</cince>",
        "<yazilanlar>\n" + "\n\n".join(u) + "\n</yazilanlar>",
        "<bekleyenler>\n" + "\n\n".join(k) + "\n</bekleyenler>") if x) + "\n"


def ayristir(cevap: str, yazilan=None) -> dict:
    m = re.search(r"\{.*\}", cevap, re.S)
    if not m:
        raise ValueError("JSON yok")
    d = json.loads(m.group(0))
    out = {ad: d.get(ad) or [] for ad in ("yazilanlar", "duzelt", "bak")}
    if not all(isinstance(x, dict) for liste in out.values() for x in liste):
        raise ValueError("liste öğesi nesne değil")
    hukumler = out.pop("yazilanlar")
    if any(x.get("hukum") not in ("kal", "geri") for x in hukumler):
        raise ValueError("geçersiz hüküm")
    if yazilan is not None and {x.get("id") for x in hukumler} != set(yazilan):
        raise ValueError("her U maddesine bir hüküm verilmemiş")
    return {"geri_al": [x for x in hukumler if x["hukum"] == "geri"], **out}


def _neden(x: dict) -> str:
    """Uygulananlar başlığına sığan gerekçe: ayırıcı (· ve parantez) içermez."""
    dayanak = f" [{x['dayanak']}]" if x.get("dayanak") else ""
    return re.sub(r"\s+", " ", re.sub(r"[()·]", " ", str(x.get("neden") or "") + dayanak)).strip() or "gerekçe yok"


def uygula(metin: str, inceleme: str, cevap: dict, koru: list = ()) -> tuple:
    """(yeni metin, yeni inceleme, günlük). Bekleyen ya da yazılmış bir maddenin eşleşmesini
    bozan değişiklik atlanır ve günlüğe yazılır."""
    gunluk = {"geri_al": [], "duzelt": [], "bak": [], "atlanan": []}
    uyg = {f"U{d['i']}": d for d in S.uygulanan_oku(inceleme)}
    kar = {f"K{d['k']}": d for d in S.inceleme_oku(inceleme)}
    bekleyen = [d["eski"] for d in kar.values() if metin.count(d["eski"]) == 1]
    yazilan = {k: d["yeni"] for k, d in uyg.items() if metin.count(d["yeni"]) == 1}

    def dene(ad, eski, yeni, haric=None):
        nonlocal metin
        neden = None
        if not eski or metin.count(eski) != 1:
            neden = f"metinde {metin.count(eski) if eski else 0} kez"
        else:
            aday = metin.replace(eski, yeni, 1)
            if any(aday.count(b) != 1 for b in bekleyen):
                neden = "bekleyen maddenin eşleşmesi bozulur"
            elif any(aday.count(y) != 1 for k, y in yazilan.items() if k != haric):
                neden = "yazılmış maddenin eşleşmesi bozulur"
        if neden:
            gunluk["atlanan"].append(f"{ad}: {neden} «{S.tek_satir(eski)[:80]}»")
            return False
        metin = aday
        return True

    gorulen = set()
    for x in cevap["geri_al"]:
        ad, d = x.get("id"), uyg.get(x.get("id"))
        if d is None or ad in gorulen:
            gunluk["atlanan"].append(f"geri_al: geçersiz id {ad}")
            continue
        gorulen.add(ad)
        if not dene(ad, d["yeni"], d["eski"], haric=ad):
            continue
        yazilan[ad] = d["eski"]
        eski_blok = re.compile(rf"^- ¶{re.escape(d['p'])} · {re.escape(d['kural'])} \([^\n]*\n  ✗ "
                               rf"{re.escape(S.tek_satir(d['eski']))}\n  ✓ {re.escape(S.tek_satir(d['yeni']))}$", re.M)
        yeni_blok = (f"- ¶{d['p']} · son bakış, geri alındı: {_neden(x)} (son bakış)\n"
                     f"  ✗ {S.tek_satir(d['yeni'])}\n  ✓ {S.tek_satir(d['eski'])}")
        inceleme, n = eski_blok.subn(lambda _: yeni_blok, inceleme, count=1)
        if n != 1:
            raise ValueError(f"incelemede {ad} bulunamadı")
        gunluk["geri_al"].append({"id": ad, "kural": d["kural"], "kaynak": d["kaynak"], "eski": d["yeni"],
                                  "yeni": d["eski"], "neden": _neden(x)})
    ekle = []
    for x in cevap["duzelt"][:EN_COK]:
        eski, yeni = str(x.get("eski") or ""), str(x.get("yeni") or "")
        engel = ("yeni metin yok" if not yeni.strip() else "çok paragraflı" if "\n" in eski + yeni
                 else S.bozuk_oneri(eski, yeni) or ("korunan yere dokunuyor" if koku.korunuyor(eski, yeni, koru) else None))
        if engel:
            gunluk["atlanan"].append(f"duzelt: {engel} «{eski[:80]}»")
            continue
        # Yazılmış bir ✓'nin içini düzeltiyorsa o maddenin ✓'si de yeni hâli alır (undo çalışsın).
        sahip = [k for k, y in yazilan.items() if eski in y]
        if len(sahip) == 1:
            k = sahip[0]
            tam, yeni_tam = yazilan[k], yazilan[k].replace(eski, yeni, 1)
            if metin.count(eski) != 1 or not dene("duzelt", tam, yeni_tam, haric=k):
                continue
            if inceleme.count(f"  ✓ {S.tek_satir(tam)}\n") != 1:
                raise ValueError(f"incelemede {k} ✓'si bulunamadı")
            inceleme = inceleme.replace(f"  ✓ {S.tek_satir(tam)}\n", f"  ✓ {S.tek_satir(yeni_tam)}\n", 1)
            yazilan[k] = yeni_tam
        elif dene("duzelt", eski, yeni):
            p = next(i for i, b in enumerate(S.front_matter_ayir(metin).strip().split("\n\n"), 1) if yeni in b)
            ekle.append(f"- ¶{p} · son bakış, düzeltme: {_neden(x)} (son bakış)\n  ✗ {eski}\n  ✓ {yeni}\n  {S.GERI_KUTU}")
            yazilan[f"D{len(ekle)}"] = yeni
        else:
            continue
        gunluk["duzelt"].append({"eski": eski, "yeni": yeni, "neden": _neden(x), "madde": sahip[0] if len(sahip) == 1 else None})
    if ekle:
        m = re.search(r"^## Uygulananlar \((\d+)\)", inceleme, re.M)
        son = re.search(r"\n+(?=^## )", inceleme[m.end():], re.M)
        yer = m.end() + son.start()
        inceleme = (inceleme[:m.start()] + f"## Uygulananlar ({int(m[1]) + len(ekle)})" + inceleme[m.end():yer]
                    + "\n" + "\n".join(ekle) + inceleme[yer:])
    for x in cevap["bak"][:EN_COK]:
        ad, gorus = x.get("id"), x.get("gorus")
        oneri = S.tek_satir(str(x.get("yeni") or ""))
        if ad not in kar or gorus not in ("kabul", "ret", "kendi") or (gorus == "kendi" and not oneri):
            gunluk["atlanan"].append(f"bak: geçersiz kayıt {ad}")
            continue
        satir = "Son bakış: " + (f"«{oneri}»" if gorus == "kendi" else gorus) + f" — {S.tek_satir(str(x.get('neden') or ''))}"
        inceleme, n = re.subn(rf"(^### {ad} · .*?)(?=^\[.\] kabul)", lambda m: m.group(1) + satir + "\n",  # noqa: B023
                              inceleme, count=1, flags=re.M | re.S)
        if n:
            gunluk["bak"].append({"id": ad, "gorus": gorus, "yeni": oneri or None, "neden": x.get("neden")})
    return metin, inceleme, gunluk


def cagir(girdi: str, yazilan=None, sure: int = 1800, **ek) -> dict:
    ek.setdefault("ek_argumanlar", ["--tools", ""])  # yalnız verilen metni okur
    hata = None
    for _ in range(2):
        s = motorlar.calistir(girdi, "claude", motorlar.MODELLER["claude"]["yuksek"], sure, **ek)
        if not s.ok:
            hata = s.hata
            if s.kota:
                break
            continue
        try:
            return ayristir(s.metin, yazilan)
        except (ValueError, TypeError) as e:
            hata = e
    raise RuntimeError(f"son bakış: {hata}")


def cagir_aramali(no: int, girdi: str, yazilan=None, **ek) -> dict:
    with tempfile.TemporaryDirectory(prefix="son-bakis-") as g:
        return cagir(girdi, yazilan, cwd=kutuphane_kur(Path(g) / "k", no - 1), ek_argumanlar=ARAMA_EK, **ek)


def bolum(no: int, metin: str, inceleme: str, cagri=None, arama: bool = False) -> tuple:
    if not S.uygulanan_oku(inceleme) and not S.inceleme_oku(inceleme):
        return metin, inceleme, None
    zh = O._zh_gruplari(no)
    if not zh:
        raise RuntimeError(f"bölüm {no}: Çince bulunamadı")
    if cagri is None:
        cagri = (lambda *a: cagir_aramali(no, *a)) if arama else cagir
    return uygula(metin, inceleme, cagri(
        girdi_kur(metin, inceleme, zh, O.yanki_blogu_akilli(no), arama),
        [f"U{d['i']}" for d in S.uygulanan_oku(inceleme)]), koku.korunanlar(no))


def ozet(g: dict) -> str:
    return (f"son bakış: {len(g['geri_al'])} geri alındı, {len(g['duzelt'])} düzeltme, {len(g['bak'])} görüş"
            + (f", {len(g['atlanan'])} atlandı" if g["atlanan"] else ""))


def sakla(no: int, metin: str, inceleme: str, klasor: Path) -> int:
    """Görülmemiş bölüm denemesi: elle denetimden önceki hâli ve iki kipin sonucunu saklar, içeriği basmaz."""
    if klasor.exists():
        print(f"HATA: {klasor} zaten var, üstüne yazılmaz")
        return 1
    klasor.mkdir(parents=True)
    (klasor / f"{no:04d}.md").write_text(metin, encoding="utf-8")
    (klasor / "5_inceleme.md").write_text(inceleme, encoding="utf-8")
    sablon = S.KOK / "Tools" / "Schemas" / f"Ch_{no}.md"
    if sablon.exists():
        shutil.copy(sablon, klasor / sablon.name)

    def kos(arama):
        ad = "son_bakis_aramali.json" if arama else "son_bakis.json"
        try:
            g = bolum(no, metin, inceleme, arama=arama)[2]
        except (RuntimeError, OSError, ValueError, KeyError) as e:
            return f"HATA {ad}: {e}"
        (klasor / ad).write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
        return f"saklandı: {ad}"
    with ThreadPoolExecutor(2) as h:
        sonuc = list(h.map(kos, (False, True)))
    print("\n".join([f"{klasor}: elle denetim bitmeden açılmaz"] + sonuc))
    return int(any(s.startswith("HATA") for s in sonuc))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("no", type=int)
    kip = ap.add_mutually_exclusive_group(required=True)
    kip.add_argument("--kuru", action="store_true", help="yalnız bas (yazan yol sonra.py'dir)")
    kip.add_argument("--sakla", action="store_true", help="iki kipi koş, önceki hâlle birlikte yedeğe koy, sonucu gösterme")
    ap.add_argument("--arama", action="store_true", help="önceki bölümlere ve kararlara bakabilsin")
    a = ap.parse_args(argv)
    yol = S.RAPOR / f"Ch_{a.no}" / "5_inceleme.md"
    dosya = S.BOLUMLER / f"{a.no:04d}.md"
    metin, inceleme = dosya.read_text(encoding="utf-8"), yol.read_text(encoding="utf-8")
    if a.sakla:
        return sakla(a.no, metin, inceleme, S.KOK / "yedek" / date.today().isoformat() / f"hat-{a.no}" / "once-duzeltme")
    _, _, g = bolum(a.no, metin, inceleme, arama=a.arama)
    print(json.dumps(g, ensure_ascii=False, indent=1) if g else "madde yok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
