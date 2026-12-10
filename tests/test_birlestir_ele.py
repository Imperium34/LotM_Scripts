# -*- coding: utf-8 -*-
"""9 Ara: birlestirmenin ELE sinifi -- dogrulama, betik engelleri, Elenenler bolumu, istatistik."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import inceleme_sunucu as I  # noqa: E402
import sonra as S  # noqa: E402


def madde(sinif="KARAR", p=1, kural="sadakat A sözcük kayması", kaynak=("sadakat",), eski="a", yeni="b", **ek):
    return dict(p=p, sinif=sinif, kural=kural, kaynak=list(kaynak), eski=eski, yeni=yeni, neden="n", **ek)


KARAR = [madde(p=1, eski="Kapı açıldı.", yeni="Kapı gıcırdayarak açıldı.", kural="sadakat A düşmüş ayrıntı"),
         madde("SABLON", p=2, eski="'Kâhin'", yeni="Kâhin", kural="triyaj tırnak", kaynak=("triyaj",)),
         madde("ELE", p=3, eski="bavul almamıştı", yeni="bagaj almamıştı", sadakat_motor=["codex"])]


def test_dogrulama_ele_kabul_eder():
    S.birlestirme_dogrula({"duzeltmeler": [madde("ELE")], "bilgi": []})


def test_ele_varsayilan_kapali():
    assert S.ELE_ACIK is False or __import__("os").environ.get("LOTM_ELE") not in (None, "", "0")


def test_ele_engeli(monkeypatch):
    monkeypatch.setattr(S, "ELE_ACIK", True)
    assert S.ele_engeli(madde("ELE")) is None
    assert S.ele_engeli(madde("ELE", kaynak=("okuma", "sadakat"))) == "iki geçiş buldu"
    assert S.ele_engeli(madde("ELE", sadakat_motor=["claude", "codex"])) == "iki okuyucu buldu"
    assert S.ele_engeli(madde("ELE", okuma_motor=["antigravity", "codex"])) == "iki okuyucu buldu"
    assert S.ele_engeli(madde("ELE", kaynak=("duzeltme",))) == "düzeltme geçişi"
    assert S.ele_engeli(madde("ELE", kural="triyaj terim geçişi", kaynak=("triyaj",))) == "terim/defter maddesi"


def test_ele_kapali(monkeypatch):
    monkeypatch.setattr(S, "ELE_ACIK", False)
    assert S.ele_engeli(madde("ELE")) == "LOTM_ELE=0"


def test_elenenler_bolumu_ve_sayilar():
    md = S.inceleme_katmanla(S.inceleme_yaz(7, [], KARAR, [], kuru=False))
    assert "## Kararınızı bekleyenler (1)" in md
    assert md.index("## Şablon geri bildirimi") < md.index("## Elenenler (1)")
    assert "### K3 · ¶3 · ELE · sadakat A sözcük kayması" in md
    # Elenenler katmanlara karismaz, 1. katmanda yalniz K1 var
    katman1 = md.split("## 1. ")[1].split("\n## ")[0]
    assert "### K1 " in katman1 and "### K3 " not in katman1


def test_ele_okunur_ve_istatistige_ele_yazilir():
    md = S.inceleme_katmanla(S.inceleme_yaz(7, [], KARAR, [], kuru=False))
    sec = S.inceleme_oku(md)
    ele = [s for s in sec if s["sinif"] == "ELE"]
    assert len(ele) == 1 and not (ele[0]["kabul"] or ele[0]["ret"])
    satir = S.istatistik_satirlari_kur(7, ele, "sonra", "")
    assert satir == ["7\t3\tELE sadakat A\t0\tele\tsonra\t-"]
    motor = S.motor_satirlari_kur(7, [dict(ele[0], smotor="codex")], "sonra", "")
    assert motor[0].split("\t")[5] == "ele"


def test_ele_kabul_edilirse_uygulanir_gibi_okunur():
    md = S.inceleme_katmanla(S.inceleme_yaz(7, [], KARAR, [], kuru=False))
    md = md.replace("### K3 · ¶3 · ELE · sadakat A sözcük kayması", "### K3 · ¶3 · ELE · sadakat A sözcük kayması", 1)
    blok = md.split("### K3 ")[1]
    md = md.replace(blok, blok.replace("[ ] kabul", "[x] kabul", 1), 1)
    s = [s for s in S.inceleme_oku(md) if s["k"] == 3][0]
    assert s["kabul"] and s["eski"] == "bavul almamıştı" and s["yeni"] == "bagaj almamıştı"


def test_sunucu_elenenleri_isaretsiz_saymaz():
    md = S.inceleme_katmanla(S.inceleme_yaz(7, [], KARAR, [], kuru=False))
    ms, _, _ = I.maddeler(md)
    assert {m["k"]: m["katman"] for m in ms}[3] == "Elenenler"
    assert I.isaretsiz(md) == 2  # K1 + SABLON K2; ELE K3 sayilmaz


def test_emsal_blogu(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "RAPOR", tmp_path)
    md = S.inceleme_katmanla(S.inceleme_yaz(5, [], KARAR, [], kuru=False))
    k1 = md.split("### K1 ")[1]
    md = md.replace(k1, k1.replace("[ ] ret", "[x] ret", 1), 1)
    for no in (5, 9):
        (tmp_path / f"Ch_{no}").mkdir()
        (tmp_path / f"Ch_{no}" / "5_inceleme.md").write_text(md, encoding="utf-8")
    (tmp_path / "Ch_5" / "5_kararlar.json").write_text("{}", encoding="utf-8")
    b = S.ele_emsal_blogu(7)
    assert b.startswith("<ele_emsal>") and "- ret · 5 K1 · sadakat A düşmüş ayrıntı" in b
    assert "Ch_9" not in b and " 9 K" not in b  # kararlari uygulanmamis bolum alinmaz
    assert S.ele_emsal_blogu(5) == ""  # kendi bolumu alinmaz
