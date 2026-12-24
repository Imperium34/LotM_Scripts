"""Okuma önerilerinin sadakatte tartılması (deneme) ve kıyas kolu; model çağrısı yok."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import okuma_onerisi as O  # noqa: E402
import sonra as S  # noqa: E402
import varsayilan as V  # noqa: E402

METIN = "---\ntitle: x\n---\n\nAli kapıyı yavaşça açtı ve içeri girdi.\n\nVeli masaya oturup uzun uzun düşündü.\n"
DUZ = """### (2) Bulgular

    ¶1  1.9  (a)  zorlanmış imge
         ✗ Ali kapıyı yavaşça açtı ve içeri girdi.
         ✓ Ali kapıyı usulca açıp içeri girdi.
    ¶2  1.6  ŞÜPHELİ  uzun
         ✗ Veli masaya oturup uzun uzun düşündü.
"""
KALIN = """## 2. Bulgular

**¶1 · 1.9 · SADAKAT? · Kapı**

> ✗ Ali kapıyı yavaşça açtı ve içeri girdi.

Kapıyı kimin açtığı belirsiz.

**¶2 · 1.6 · (c) · uzun**

✗ Veli masaya oturup uzun uzun düşündü.
✓ Veli masaya oturup uzunca düşündü.
Tekrar.
"""


def test_kalin_sadakat_sorusu_da_okunur():
    s, = S.sadakat_sorulari(KALIN)
    assert s["no"] == 1 and s["x"] == "Ali kapıyı yavaşça açtı ve içeri girdi."
    assert "kimin açtığı" in s["ham"] and "uzunca" not in s["ham"]
    assert S.sadakat_sorulari("| 1.9 | SADAKAT? | ¶3 |\n¶4–¶6 metin\n") == []


def test_oneriler_iki_bicimden_toplanir_ve_yinelenmez(tmp_path):
    a, b, c = (tmp_path / f"{i}.md" for i in "abc")
    a.write_text(DUZ, encoding="utf-8"), b.write_text(KALIN, encoding="utf-8"), c.write_text(DUZ, encoding="utf-8")
    o = O.oneriler([b, a, c], METIN, 157)
    assert [(x["id"], x["no"], x["yeni"]) for x in o] == [
        ("O1", 1, "Ali kapıyı usulca açıp içeri girdi."), ("O2", 2, "Veli masaya oturup uzunca düşündü.")]
    assert o[1]["neden"].startswith("Tekrar.")


@pytest.fixture
def hat(tmp_path, monkeypatch):
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    (bolumler / "0157.md").write_text(METIN, encoding="utf-8")
    for ad, yol in (("BOLUMLER", bolumler), ("RAPOR", tmp_path / "sonra"), ("KARARLAR", tmp_path / "k.md"),
                    ("ISTATISTIK", tmp_path / "i.tsv"), ("MOTOR_IST", tmp_path / "m.tsv")):
        monkeypatch.setattr(S, ad, yol)
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    monkeypatch.delenv("LOTM_OKUMA_ONERISI", raising=False)
    import types
    g = types.ModuleType("gruplar")
    g.gruplar = lambda no, dil: {1: {"ZH": "甲", "TR": "Ali kapıyı yavaşça açtı ve içeri girdi."},
                                 2: {"ZH": "乙", "TR": "Veli masaya oturup uzun uzun düşündü."}}
    monkeypatch.setitem(sys.modules, "gruplar", g)
    B = S.Bolum
    monkeypatch.setattr(B, "zincir_calistir", lambda self, z: None)
    monkeypatch.setattr(B, "zincir_ozeti", lambda self: [])
    monkeypatch.setattr(B, "yeni_terimler", lambda self: [])
    monkeypatch.setattr(S, "yanki_blogu", lambda *a, **k: "")
    for ad in ("okuma", "duzeltme", "triyaj"):
        def gecis(self, ad=ad):
            i = {"okuma": 1, "duzeltme": 3, "triyaj": 4}[ad]
            p = self.klasor / f"{i}_{ad}_girdi.md"
            S.yaz_degisirse(p, ad)
            return [(p, self.klasor / f"{i}_{ad}_cikti.md")]
        monkeypatch.setattr(B, ad, gecis)
    monkeypatch.setattr(B, "duzeltme_farki", lambda self: None)
    monkeypatch.setattr(S, "motor_sec", lambda adim, sec=None: "claude")
    cagri, bozuk = [], set()

    def yurut(girdi, cikti, model, sure, araclar=None, motor="claude", *, adim=None):
        kol = "kor" if cikti.parent.name == "kiyas" else "asil"
        cagri.append((kol, cikti.name))
        if (kol, cikti.name) in bozuk:
            return False
        if "okuma" in cikti.name:
            metin = DUZ
        elif "birlestir" in cikti.name:
            eski, ortak = "Ali kapıyı yavaşça açtı ve içeri girdi.", dict(p=1, sinif="KARAR", neden="x")
            m = [dict(ortak, eski=eski, yeni="Ali kapıyı usulca açıp içeri girdi.", kaynak=["okuma"], kural="okuma 1.9 imge")]
            if kol == "kor":
                m.append(dict(ortak, eski=eski, yeni="Ali kapıyı iterek açtı ve içeri girdi.", kaynak=["sadakat"], kural="sadakat A"))
            else:
                m = [dict(m[0], kaynak=["okuma", "sadakat"], yeni="Ali kapıyı usulca itip içeri girdi.", hakem="ortak")]
            metin = json.dumps({"duzeltmeler": m, "bilgi": []}, ensure_ascii=False)
        else:
            metin = "O1 — ORTAK (¶1): x\nOrtak: y\n"
        cikti.write_text(metin, encoding="utf-8")
        S.motorlar.ayar_yaz(cikti, S.motorlar.cevap_ayari(
            girdi.read_text(encoding="utf-8"), S.model_girdisi(girdi.read_text(encoding="utf-8"), araclar),
            motor, model, araclar=araclar, adim=adim))
        return True
    monkeypatch.setattr(S, "yurut", yurut)

    def kos(**ek):
        a = SimpleNamespace(parti_boyu=6000, yanki="", kararlar=False, bastan=False, kuru=False, kesin_yok=False,
                            zincir_yeniden=False, motor=[], model=None, sure=30, ic_paralel=1, **ek)
        cagri.clear()
        k, _ = S.bolum_isle(157, a, list(S.MODEL_ADIMLARI), {}, cift=False, donem=False)
        return k, list(cagri)
    return SimpleNamespace(kos=kos, bozuk=bozuk, klasor=tmp_path / "sonra" / "Ch_157", bolum=bolumler / "0157.md")


def test_varsayilan_acik_kiyas_istemez(hat):
    k, cagri = hat.kos()
    assert k == 0 and not any(kol == "kor" for kol, _ in cagri)
    assert "O1 (okuma ¶1" in (hat.klasor / "2_sadakat_girdi_01.md").read_text(encoding="utf-8")
    assert "HÜKMÜ" in (hat.klasor / "5_birlestir_girdi.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("ortam", [False, True])
def test_kapatilabilir(hat, monkeypatch, ortam):
    if ortam:
        monkeypatch.setenv("LOTM_OKUMA_ONERISI", "0")
    k, cagri = hat.kos(okuma_onerisi_yok=not ortam)
    assert k == 0 and not any(kol == "kor" for kol, _ in cagri)
    for ad in ("2_sadakat_girdi_01.md", "5_birlestir_girdi.md"):
        metin = (hat.klasor / ad).read_text(encoding="utf-8")
        assert "okuma_onerileri" not in metin and "UYGUN" not in metin


def test_kiyas_iki_kolu_ayri_tutar(hat):
    k, cagri = hat.kos(okuma_onerisi_kiyas=True)
    assert k == 0
    assert [ad for kol, ad in cagri if kol == "kor"] == ["2_sadakat_cikti_01.md", "5_birlestir_cikti.md"]
    asil, kor = ((d / "2_sadakat_girdi_01.md").read_text(encoding="utf-8") for d in (hat.klasor, hat.klasor / "kiyas"))
    assert "### 6. Okuma önerileri" in asil and "O1 (okuma ¶1 → hizalama ¶1)" in asil
    assert "okuma_onerileri" not in kor and "### 6." not in kor
    assert asil.startswith(S.istem("sadakat"))
    assert "HÜKMÜ" not in (hat.klasor / "kiyas/5_birlestir_girdi.md").read_text(encoding="utf-8")
    rapor = (hat.klasor / "kiyas/KIYAS.md").read_text(encoding="utf-8")
    assert "| Rakip öneri olan yer | 1 | 0 |" in rapor and "2 madde → 1" in rapor and "ORTAK 1" in rapor
    inceleme = (hat.klasor / "5_inceleme.md").read_text(encoding="utf-8")
    assert "usulca itip" in inceleme and "iterek" not in inceleme


def test_kiyas_bitmeden_bolum_degismez_ayni_komut_tamamlar(hat):
    once = hat.bolum.read_text(encoding="utf-8")
    hat.bozuk.add(("kor", "2_sadakat_cikti_01.md"))
    assert hat.kos(okuma_onerisi_kiyas=True)[0] == 1
    assert not (hat.klasor / "5_inceleme.md").exists() and hat.bolum.read_text(encoding="utf-8") == once
    hat.bozuk.clear()
    k, cagri = hat.kos(okuma_onerisi_kiyas=True)
    assert k == 0 and {kol for kol, _ in cagri} == {"kor"}
    assert (hat.klasor / "5_inceleme.md").exists()


def test_kiyassiz_surdurmek_yeni_cagri_istemez(hat):
    hat.bozuk.add(("kor", "5_birlestir_cikti.md"))
    assert hat.kos(okuma_onerisi_kiyas=True)[0] == 1
    assert hat.kos() == (0, [])


def test_hakemli_madde_hep_sorulur():
    d = dict(p=1, sinif="KARAR", kaynak=["okuma", "sadakat"], kural="sadakat Ş", neden="x",
             eski="yavaşça açtı", yeni="usulca açtı")
    govde = S.front_matter_ayir(METIN)
    assert V.sec(govde, [d], 0) == [0]
    assert V.sec(govde, [dict(d, hakem="ortak")], 0) == []
