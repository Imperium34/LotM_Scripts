# -*- coding: utf-8 -*-
"""sablon_parti.py -- sirali parti, bekleyen teklifler ve terim karsilastirmasi."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import motorlar as M  # noqa: E402
import sablon as SB  # noqa: E402
import sablon_denetle as SD  # noqa: E402
import sablon_oneri as O  # noqa: E402
import sablon_parti as P  # noqa: E402
from test_sablon import _ortam_kur, _tam_sohbet  # noqa: E402


def _sablon(en, tr):
    return ("## A. TERİMLER\n\n### A.1 Yerleşik terimler\n\n| İngilizce | Türkçe | Not |\n| --- | --- | --- |\n\n"
            "### A.2 Bu bölümde karara bağlanan özel adlar\n\n| İngilizce | Türkçe | Etiket | Not |\n"
            f"| --- | --- | --- | --- |\n| {en} | {tr} | `[YENİ]` | — |\n")


def _kur(d, no, tr, zh="圣物", en="Holy Artifact", g="yok"):
    (d["sablonlar"] / f"Ch_{no}.md").write_text(_sablon(en, tr), encoding="utf-8")
    (d["sablonlar"] / f"Ch_{no}_zh.tsv").write_text(f"{en}\t{zh}\n", encoding="utf-8")
    klasor = d["rapor"] / f"Ch_{no}"
    klasor.mkdir(exist_ok=True)
    f = f"```md\n## Items\n\n- **{tr}** — {en} ({zh}) _{no}_\n```"
    sohbet = _tam_sohbet().replace("## F — words.md teklifleri\nyok", f"## F — words.md teklifleri\n{f}")
    sohbet = sohbet.replace("## G — Yankı defteri teklifleri\nyok", f"## G — Yankı defteri teklifleri\n{g}")
    (klasor / "sohbet.md").write_text(sohbet, encoding="utf-8")


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    d = _ortam_kur(tmp_path, monkeypatch)
    monkeypatch.setattr(O, "bolum_durumu", lambda n: (False, ""))
    monkeypatch.setattr(SD, "yukle", lambda *a, **k: SD.Kaynaklar())
    return d


def test_celiski_yalniz_farkli_karsilikta_bulunur(ortam):
    _kur(ortam, 86, "Mukaddes Eser")
    _kur(ortam, 87, "Kutsal Emanet")
    _yol, sayi = P.rapor([86, 87])
    assert sayi == 1
    metin = (ortam["rapor"] / "parti_86-87.md").read_text(encoding="utf-8")
    assert "圣物: **Mukaddes Eser** (86" in metin and "**Kutsal Emanet** (87" in metin
    _kur(ortam, 87, "Mukaddes Eser")
    assert P.rapor([86, 87])[1] == 0
    # Baska Cince, ayni Ingilizce: baska kavram.
    _kur(ortam, 87, "Kutsal Emanet", zh="圣器")
    assert P.rapor([86, 87])[1] == 0


def test_bekleyen_onceki_onerileri_ve_yankilari_tasir(ortam, monkeypatch):
    g = "```\n### # · Yemin\n`Birebir`\n\n- **Kurulum:** 86 ¶3\n- **Ödeme:** 87 ¶4\n```"
    _kur(ortam, 86, "Mukaddes Eser", g=g)
    metin = P.bekleyen_metni(87, "他举起圣物")
    assert "**Mukaddes Eser**" in metin and "[86, F]" in metin and "Yemin" in metin
    assert "Yemin" not in P.bekleyen_metni(88, "圣物")
    assert P.bekleyen_metni(88, "没有") == ""
    # Yayimlanan metin karsiligi degistirdiyse tasinmaz.
    monkeypatch.setattr(O, "bolum_durumu", lambda n: (True, "Kutsal Emanet"))
    assert "Mukaddes" not in P.bekleyen_metni(88, "圣物")
    # words.md'ye islenen bolum bekleyen degildir.
    (ortam["rapor"] / "Ch_86" / O.ISARET).write_text("{}", encoding="utf-8")
    assert P.bekleyen_bolumler(87) == []


def _parti_ortami(d, monkeypatch, hata=None):
    for n in (87, 88):
        (d["hazirlik"] / f"Ch_{n}_terimler.md").write_text("# T\n", encoding="utf-8")
        (d["once"] / f"Ch_{n}").mkdir(exist_ok=True)
        (d["once"] / f"Ch_{n}" / "ses_haritasi.md").write_text("# S\n", encoding="utf-8")
    monkeypatch.setattr(SB, "kaynak_metni", lambda n: "¶1\nZH: 圣物\nEN: Holy Artifact")
    monkeypatch.setattr(SB.subprocess, "run", lambda c, **k: subprocess.CompletedProcess(c, 0, "", ""))
    istemler = {}

    def calistir(istem, motor, **kw):
        n = int(istem.split(".")[0].lstrip("# "))
        istemler[n] = istem
        if n == hata:
            return M.Sonuc(False, motor=motor, hata="kota")
        klasor = d["rapor"] / f"Ch_{n}"
        (klasor / f"Ch_{n}.md").write_text(_sablon("Holy Artifact", "Mukaddes Eser"), encoding="utf-8")
        (klasor / f"Ch_{n}_zh.tsv").write_text("Holy Artifact\t圣物\n", encoding="utf-8")
        f = f"```md\n## Items\n\n- **Mukaddes Eser** — Holy Artifact (圣物) _{n}_\n```"
        return M.Sonuc(True, motor=motor, metin=_tam_sohbet().replace(
            "## F — words.md teklifleri\nyok", f"## F — words.md teklifleri\n{f}"))

    monkeypatch.setattr(M, "calistir", calistir)
    monkeypatch.setattr(M, "motor_sec", lambda ad, sec: sec[ad])
    return istemler


def test_parti_sirayla_uretir_ve_oncekini_okutur(ortam, monkeypatch):
    istemler = _parti_ortami(ortam, monkeypatch)
    # Onceki sablon kurulmadan baslamaz.
    assert SB.main(["87-88", "--motor", "claude"]) == 1 and not istemler
    _kur(ortam, 86, "Başka", zh="别的")
    assert SB.main(["87-88", "--motor", "claude"]) == 0
    assert list(istemler) == [87, 88]
    assert P.BEKLEYEN not in istemler[87]
    assert "`<pending_proposals>`" in istemler[88]
    assert "Mukaddes Eser" in (ortam["rapor"] / "Ch_88" / P.BEKLEYEN).read_text(encoding="utf-8")
    assert (ortam["rapor"] / "parti_87-88.md").is_file()


def test_parti_hatada_durur_ve_kalan_yerden_surer(ortam, monkeypatch):
    _kur(ortam, 86, "Başka", zh="别的")
    istemler = _parti_ortami(ortam, monkeypatch, hata=88)
    assert SB.main(["87-88", "--motor", "claude"]) == 1
    assert (ortam["sablonlar"] / "Ch_87.md").is_file() and not (ortam["sablonlar"] / "Ch_88.md").exists()
    istemler = _parti_ortami(ortam, monkeypatch)
    assert SB.main(["87-88", "--motor", "claude"]) == 0
    assert list(istemler) == [88]


def test_parti_tarot_bolumunde_baslamaz(ortam, monkeypatch, capsys):
    _kur(ortam, 86, "Başka", zh="别的")
    istemler = _parti_ortami(ortam, monkeypatch)
    monkeypatch.setattr(SB, "kaynak_metni", lambda n: "ZH: " + "愚者" * (9 if n == 88 else 0) + "\nEN: x")
    assert SB.main(["87-88", "--motor", "claude"]) == 1
    assert not istemler and "88" in capsys.readouterr().out.split("Tarot toplantısı")[1]


@pytest.mark.parametrize("aralik", ["87-87", "88-87", "80-99"])
def test_gecersiz_aralik(aralik):
    with pytest.raises(SystemExit):
        SB.main([aralik])
