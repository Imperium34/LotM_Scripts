# -*- coding: utf-8 -*-
"""ses_haritasi.py -- kapsam araliklari, ad anahtarlari, giris ayristirma."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ses_haritasi as H  # noqa: E402


def test_kapsam():
    assert H.kapsar("24–136 · kendisi, geçmişi", 30) is True
    assert H.kapsar("24–136 · kendisi", 200) is False
    assert H.kapsar("Tüm aşamalar · Klein, Cohen", 30) is None
    assert H.kapsar("4.–6. Aşama · replik", 1200, {4: (1166, 1351), 5: (1352, 1380), 6: (1381, 1390)}) is True
    assert H.kapsar("4.–6. Aşama · replik", 30, {4: (1166, 1351), 5: (1352, 1380), 6: (1381, 1390)}) is False
    assert H.kapsar("25 ¶12 örneği", 25) is True  # ¶ numarasi bolum sayilmaz


def test_anahtarlar():
    assert set(H.anahtarlar("Old Neil (İhtiyar Neil) `kaynak: metin`")) >= {"Old Neil", "İhtiyar Neil", "Neil"}
    a = H.anahtarlar("Melissa'nın Arkadaşları: Selena Wood ve Elizabeth (Toplu Harita)")
    assert "Melissa" not in a and "Selena" in a and "Elizabeth" in a
    assert "Gece" not in H.anahtarlar("Tingen Gece Şahinleri — Müfreze (Toplu Harita)")
    assert H.anahtarlar("Susie (Audrey'nin köpeği) `kaynak: metin`") == ["Susie"]
    assert "Fors" not in H.anahtarlar("Dorian Gray Abraham (Fors'un hocası) `kaynak: metin`")


def test_girisler():
    gov = ("**Tarz:** x\n\n##### DUN1.1 — Sakin cümle\n\n**Kapsam:** Tüm aşamalar\n"
           "**Yap:** Cümleleri sakin kur.\n**Yapma:** Üç nokta serpiştirme.\n**Ayar:** _\"Pekâlâ.\"_\n\n"
           "##### DUN1.2 — Soru\n\n**Kapsam:** 24–136\n**Yap:** Soruyla yönlendir.\n")
    g = H.girisler(gov)
    assert [(x["kod"], x["kapsam"]) for x in g] == [("DUN1.1", "Tüm aşamalar"), ("DUN1.2", "24–136")]
    assert g[0]["yapma"] == "Üç nokta serpiştirme."


def test_toplu_harita_tam_anahtarla_ve_kapsaminda_secilir(tmp_path, monkeypatch):
    yan = tmp_path / "Side_Character_Maps.md"
    yan.write_text(
        "## 12. İlahların Metruk Diyarı\n"
        "### Gümüş Şehir Ahalisi (Toplu Harita)\n"
        "**Eşleşme:** Gümüş Şehir / City of Silver\n\n"
        "##### GSA1.2 — Ölüler Evi'ndeki yaşlı adam\n"
        "**Kapsam:** 137 · Derrick\n**Yap:** Üçlü hükmü sırayla ver.\n\n"
        "## Sonraki bölüm\n"
        "##### ORN1.1 — Öteki kural\n"
        "**Kapsam:** Tüm görünümleri\n**Yap:** Öteki kural.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(H, "YAN", yan)

    for ad in ("Gümüş Şehir", "City of Silver"):
        [(baslik, sayi, _tarz, _asamalar, kurallar)] = H.yan_karakterler(137, f"{ad}. {ad}.")
        assert baslik == "Gümüş Şehir Ahalisi (Toplu Harita)"
        assert sayi == 2
        assert [k["kod"] for k in kurallar] == ["GSA1.2"]
    assert not H.yan_karakterler(137, "Silver Knight. Silver Knight.")
    assert not H.yan_karakterler(138, "City of Silver. City of Silver.")


def test_soytari_maskesi_ingilizce_kaynakta_secilir(tmp_path, monkeypatch):
    klein = tmp_path / "Klein.md"
    klein.write_text(
        "### Klein'ın Maskeleri\n\n"
        "### Soytarı\n"
        "##### SOY1.2 — Ağırlıksız Biz\n"
        "**Kapsam:** 6–1388 · replik\n**Yap:** Tek muhataba siz der.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(H, "KLEIN", klein)
    _, _, [(ad, kurallar)] = H.klein(137, "The Fool nodded. He addressed Mr. Fool.")
    assert ad == "Soytarı"
    assert [k["kod"] for k in kurallar] == ["SOY1.2"]


def test_varsayilan_sicil(tmp_path, monkeypatch):
    yan = tmp_path / "Side_Character_Maps.md"
    yan.write_text("# Baslik\n\n**Varsayılan sicil:** Sade modern değildir.\n\n## 3. Bolum\n\n"
                   "### Roselle Gustav (Günlükler) `kaynak: metin | sicil: modern`\n\n**Tarz:** x\n\n"
                   "### Audrey Hall (Adalet) `kaynak: metin`\n\n**Tarz:** y\n", encoding="utf-8")
    monkeypatch.setattr(H, "YAN", yan)
    assert H.varsayilan_sicil() == "Sade modern değildir."
    assert H.modern_basliklar() == {"Roselle Gustav (Günlükler)"}


def test_kapsar_kural_kodu_ve_genel_ilk_bolum():
    import ses_haritasi as SH
    # 'M1' / '(K2)' sayi degil; ilk bolumu genel olan Kapsam geneldir
    assert SH.kapsar("bütün aşamalar · muhatap yok M1 — İç ses", 82) is None
    assert SH.kapsar("bütün aşamalar · iç ses · mesafe tamamen kapandığında (K2)", 82) is None
    assert SH.kapsar("Arrodes'le bütün konuşmalar · replik · en saf hâli 1390", 82) is None
    assert SH.kapsar("1345–1346 · replik M5 — Esir alan akran", 5) is False
    assert SH.kapsar("561–1366 · replik", 600) is True
    assert SH.kapsar("4.–6. Aşama · replik", 82, {4: (1166, 1351), 5: (1352, 1380), 6: (1381, 1394)}) is False


def test_kapsar_cilt_ve_itibaren():
    # 30 Kas: "Cilt 1" bolum 1 sayiliyordu, "95'ten itibaren" yalniz 95.
    assert H.kapsar("Cilt 1 · herkes · gündelik konuşma", 109) is True
    assert H.kapsar("Cilt 1 · herkes", 300) is False
    assert H.kapsar("Cilt 2–4 · ekip, üstler", 300) is True
    assert H.kapsar("Cilt 2–4 · ekip, üstler", 109) is False
    assert H.kapsar("Cilt 5'ten itibaren · Soytarı Efendi", 1300) is True
    assert H.kapsar("Cilt 5'ten itibaren · Soytarı Efendi", 300) is False
    assert H.kapsar("95'ten itibaren · Klein, kulüp", 120) is True
    assert H.kapsar("106'dan itibaren · iş sahibi", 105) is False
    assert H.kapsar("Anlatı ve hitap · 122'den itibaren", 500) is True


def test_gecis_sayisi_cince_anahtar():
    # 21 Ara: \w CJK'yi de tuttuğu için Çince anahtar hiç eşleşmiyordu.
    from ses_haritasi import gecis_sayisi
    assert gecis_sayisi(["侦探"], "老科勒说：侦探先生，私家侦探") == 2
    assert gecis_sayisi(["Will"], "Willow and Will") == 1


def test_girdi_sonraki_bolumde_biter_ve_zumreler_sona_kalir(tmp_path, monkeypatch):
    yan = tmp_path / "Side_Character_Maps.md"
    yan.write_text(
        "## 9. A\n\n### Reinette `k`\n\n**Tarz:** x\n\n##### REI1.1 — R\n\n**Kapsam:** Tümü\n**Yap:** r\n\n"
        "## 10. Z\n\n##### ORT1.1 — Sahipsiz\n\n**Kapsam:** Tümü\n**Yap:** o\n\n"
        "### Zümre: Korsanlar (Toplu Harita) `k`\n\n**Eşleşme:** pirate\n\n##### ZMR1.6 — K\n\n"
        "**Kapsam:** Beş Deniz\n**Yap:** z\n", encoding="utf-8")
    monkeypatch.setattr(H, "YAN", yan)
    s = H.yan_karakterler(300, "pirate pirate pirate Reinette Reinette")
    assert [(b, [g["kod"] for g in gl]) for b, _, _, _, gl in s] == [
        ("Reinette", ["REI1.1"]), ("Zümre: Korsanlar (Toplu Harita)", ["ZMR1.6"])]


def test_gercek_haritada_basliksiz_kural_yok():
    """Her ##### kurali, kendi '## ' bolumunde bir '### ' basliginin altinda olmali."""
    if not H.YAN.exists():
        return
    import re
    for bol in re.split(r"^## ", H.YAN.read_text(encoding="utf-8"), flags=re.M)[1:]:
        assert not re.search(r"^##### ", bol.split("\n### ", 1)[0], re.M), bol.split("\n", 1)[0]
