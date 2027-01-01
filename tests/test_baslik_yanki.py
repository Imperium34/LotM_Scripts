"""baslik_yanki.py: başlığın yankısını bulma ve kopan yankıyı gösterme."""

import pytest

import baslik_yanki as B


@pytest.fixture
def bolumler(monkeypatch, tmp_path):
    basliklar = {1: ("他乡遇故知", "Gurbette Eski Bir Dost"), 2: ("故知", "Ahbap"), 3: ("“投骰”成功", "Zar")}
    govde = {1: ["一。", "带着“他乡，遇故知”心情", "三。"], 2: ["投骰子"], 3: ["无"]}
    tr = {1: ["Bir.", "Gurbette dosta rastladı.", "Üç."], 2: ["x"], 3: ["y"]}
    monkeypatch.setattr(B, "basliklar", lambda: basliklar)
    monkeypatch.setattr(B, "_govdeler", lambda: {n: B.sade("".join(g)) for n, g in govde.items()})
    monkeypatch.setattr(B, "yayginlik", lambda p: 0.01)
    monkeypatch.setattr(B, "_gruplar", lambda n, ikinci: {
        i: {"ZH": z, ikinci.upper(): t} for i, (z, t) in enumerate(zip(govde[n], tr[n]), 1)})
    monkeypatch.setattr(B.lotm, "KOK", tmp_path)
    (tmp_path / "Tools" / "Schemas").mkdir(parents=True)
    return basliklar, tr, tmp_path / "Tools" / "Schemas"


def test_blok(bolumler):
    b = B.blok(1)
    assert "Başlığın tamamı bu bölümde 1 yerde: ¶2" in b and "2. bölümün başlığı 故知 → Ahbap" in b
    assert "«投骰» başka bölümlerin metninde: 2" in B.blok(3)


def test_denetle(bolumler):
    basliklar, tr, sablonlar = bolumler
    assert B.denetle(1)["eksik"] == ["eski"]  # kısmi kopma da gösterilir
    tr[1][1] = "Gurbette eski bir dosta rastladı."
    assert B.denetle(1) is None
    basliklar[1] = ("他乡遇故知", "Yabancı Diyar")
    assert [k for k, _, _ in B.denetle(1)["yer"]] == [2]
    assert B.denetle(3) is None  # söz metinde yok, şablon da satır adlandırmıyor
    (sablonlar / "Ch_3.md").write_text("**Başlık yankısı:** ¶1 · 'zar' · gerekçe\n", encoding="utf-8")
    assert B.denetle(3)["yer"][0][0] == 1


def test_ortak_kok():
    assert B.ortak("Sızma", "içeri sızdı") and B.ortak("Alışveriş", "alışverişi bitti")
    assert not B.ortak("Bir Dost", "bir düşman") and not B.ortak("Vaziyet", "hâline yakışan")


def test_bir_basligin_tamami_yaygin_olsa_da_bagdir(bolumler, monkeypatch):
    monkeypatch.setattr(B, "yayginlik", lambda p: 0.9)
    assert "2. bölümün başlığı 故知 → Ahbap" in B.blok(1)
