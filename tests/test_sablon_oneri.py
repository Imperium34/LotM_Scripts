# -*- coding: utf-8 -*-
"""sablon_oneri: F satirlarinin degistirme isaretleri ve words.md'ye uygulama."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sablon_oneri as O  # noqa: E402
import yanki as Y  # noqa: E402
import sablon as SB  # noqa: E402
import sonra as S  # noqa: E402

KELIMELER = """# Words

## Ritual Supplies

- **gümüş bıçak** — silver dagger (银匕) _51_
- **mum** — candle (蜡烛) _5_

## Period Vocabulary

- **yanılsama** — illusion (幻影) _72_
"""


def test_isaret_bicimleri():
    kod = [
        "## Ritual Supplies",
        "- **gümüş bıçak** — silver dagger (银匕/银制小刀) _51_   ← DEĞİŞTİRME: anahtar eklendi",
        "- **mum** — candle (蜡烛/白蜡烛) _5_ ← replacement",
        "- **kâse** — bowl (碗) _86_",
        "## Period Vocabulary ← DEĞİŞTİRME",
        "- **yanılsama** — illusion (幻影/幻象) _72_",
    ]
    s = O.f_satirlari(kod)
    assert [x[2] for x in s] == [True, True, False, True]
    assert s[0][3] == "anahtar eklendi" and "←" not in s[0][1]
    assert s[3][0] == "Period Vocabulary"


def test_eski_bul_ve_ekle():
    eski, _ = O.eski_bul("- **gümüş bıçak** — silver dagger (银匕/银制小刀) _51_", KELIMELER)
    assert eski == "- **gümüş bıçak** — silver dagger (银匕) _51_"
    eski, _ = O.eski_bul("- **gümüş hançer** — silver dagger (银匕) _51_", KELIMELER)  # Cince anahtardan
    assert eski.startswith("- **gümüş bıçak**")
    yeni = O.basliga_ekle(KELIMELER, "Ritual Supplies", "- **kâse** — bowl (碗) _86_")
    assert yeni.index("**kâse**") < yeni.index("## Period") and yeni.index("**mum**") < yeni.index("**kâse**")
    assert O.basliga_ekle(KELIMELER, "Yok Böyle", "x") is None


def test_basliga_ekle_ayiricidan_once_ekler():
    metin = (
        "# V. Kişiler\n\n"
        "## Other Characters\n\n"
        "- **Yonina** — Yonina (尤妮娜) _85_\n\n"
        "---\n\n"
        "# VI. Coğrafya\n"
    )
    yeni = O.basliga_ekle(metin, "Other Characters", "- **Tolle** — Tolle (托勒) _89_")
    yeni = O.basliga_ekle(yeni, "Other Characters", "- **Gate** — Gate (盖特) _89_")
    assert yeni == (
        "# V. Kişiler\n\n"
        "## Other Characters\n\n"
        "- **Yonina** — Yonina (尤妮娜) _85_\n"
        "- **Tolle** — Tolle (托勒) _89_\n"
        "- **Gate** — Gate (盖特) _89_\n\n"
        "---\n\n"
        "# VI. Coğrafya\n"
    )


def test_donmus():
    blok = '### # · x\n- **Donmuş:** "kara yeşil", “aşındır-”\n'
    assert Y.donmus_eksik(blok, "kara yeşil leke aşındırdı") == []
    assert Y.donmus_eksik(blok, "Kara yeşil leke") == []
    assert Y.donmus_eksik(blok, "yüzeyi aşındırdı") == []
    assert Y.donmus_eksik(blok, "yeşil") == ["kara yeşil", "aşındır"]
    assert Y.donmus_eksik("### # · x\n", "kara yeşil leke") == ["Donmuş satırı yok"]
    blok = '''- **Donmuş:** "İnci'nin ışığı"'''
    assert Y.donmus_eksik(blok, "inci’nin IŞIĞI") == []
    assert Y.donmus_eksik(blok, "ınci’nin IŞIĞI") == ["İnci'nin ışığı"]


def test_taslagi_sil():
    tam = "- **Av Köpekleri** — Hunting Dogs (猎狗); lakap _211_"
    taslak = "- **Av Köpekleri** — Hunting Dogs; 211. bölümün şablonundan (Çincesi eklenmeli) _211_"
    baska = taslak.replace("Av Köpekleri", "İz Sürücüler")
    assert O.taslagi_sil("\n".join([tam, taslak, baska, ""]), tam, 211) == "\n".join([tam, baska, ""])
    assert O.taslagi_sil(taslak, tam, 212) == taslak


def test_metinde_mi():
    b = "Kardeşim, niye gidip kalemle, fincanla cin çağırmıyorsunuz?"
    assert O.metinde_mi("- **kalemle cin çağırma** — x (笔仙) _85_", b)
    assert not O.metinde_mi("- **kalemle ruh çağırma** — x (笔仙) _85_", b)
    assert O.metinde_mi("- **ruh çağırma / cin çağırma** — x (笔仙) _85_", b)


@pytest.mark.parametrize("ayirici", ["/", " / "])
def test_firin_karsiliklari_bolumde_ayri_aranir(ayirici):
    satir = (
        f"- **Bayan Wendy'nin dükkânı{ayirici}Smyrin Fırını** — "
        "Mrs. Wendy's/Smyrin Bakery (斯麦尔面包房/斯林面包房). Sahibi Wendy Smyrin"
    )
    assert O.metinde_mi(satir, "Bir araya gelip Smyrin Fırını'nı geçtiler.")
    assert O.metinde_mi(satir, "Bayan Wendy’nin dükkânına uğradılar.")
    assert not O.metinde_mi(satir, "Bir araya gelip fırını geçtiler.")


if __name__ == "__main__":
    for ad, f in list(globals().items()):
        if ad.startswith("test_"):
            f()
    print("tamam")


SOHBET = """## Tarama makbuzu
yok

## F — words.md teklifleri
```md
## Ritual Supplies

- **Cullen** — Cullen (卡伦); teyit bekliyor _89_
```

_Terfi edilmeyecekler:_
- 'fırfır': tek geçişlik.
- **Demirkan Salibi Tarikatı** sozluk.yml'de: `cince` alanına 铁血十字团 eklenmeli.

## G — Yankı defteri teklifleri
yok

## H — Ad kararları
Cullen (卡伦): iki seçenek.
```md
## Ritual Supplies
- **Cullen** — Cullen (卡伦); İngilizce ad korunur; "Callan" yazılmaz _89_
- **Callan** — Cullen (卡伦); istisna; "Cullen" yazılmaz _89_
```

## Ses haritası boşlukları
yok
"""


def test_notlar_kutusuz_ve_f_deki_ad_h_de_sorulmaz():
    md = O.oneriler_kur(89, SOHBET, KELIMELER, "")
    assert "BILGI" not in md and "· AD ·" not in md
    assert md.count("### K") == 1  # yalniz F satiri
    assert "## sozluk.yml'ye elle işlenecek (1)" in md and "铁血十字团" in md
    assert "- (F) 'fırfır': tek geçişlik." in md
    assert "ad sorusu olarak sorulmadı: Cullen, Callan" in md
    assert O.maddeleri_oku(md)[0]["sinif"] == "EKLE"


@pytest.mark.parametrize(
    ("eski", "yeni", "gecis_aranir", "not_var"),
    [
        ("- **kadın işçi** — female worker (女工) _90_",
         "- **kadın işçi** — female worker (女工) _90_ {geniş; hariç: 浆洗女工}", False, False),
        ("- **kadın işçi** — female worker (女工) _90_",
         "- **amele kadın** — female worker (女工) _90_", False, True),
        (None, "- **kadın işçi** — female worker (女工) _90_", True, True),
    ],
)
def test_degistirme_bolumde_gecis_istemez_yeni_satir_ister(
    tmp_path, monkeypatch, eski, yeni, gecis_aranir, not_var
):
    kelimeler = "## Period Vocabulary\n\n" + (eski + "\n" if eski else "")
    teklif = yeni + (" ← DEĞİŞTİRME" if eski else "")
    sohbet = f"## F — words.md teklifleri\n```md\n## Period Vocabulary\n{teklif}\n```\n"
    bolum = "Çamaşırcı kadın kapıyı çaldı."
    md = O.oneriler_kur(118, sohbet, kelimeler, "", bolum=bolum, kuyruk=0)
    assert ("yayımlanmış 118'da geçmiyor" in md) is not_var
    assert ("değiştirme yine de uygulanır" in md) is (not_var and not gecis_aranir)

    kelime_yolu = tmp_path / "words.md"
    kelime_yolu.write_text(kelimeler, encoding="utf-8")
    yanki_yolu = tmp_path / "Echo_Notes.md"
    yanki_yolu.write_text("", encoding="utf-8")
    (tmp_path / "oneriler.md").write_text(md.replace("[ ] kabul", "[x] kabul"), encoding="utf-8")
    monkeypatch.setattr(O, "KELIMELER", kelime_yolu)
    monkeypatch.setattr(O, "YANKI", yanki_yolu)
    monkeypatch.setattr(O, "KUYRUK", tmp_path / "Harita_Kuyrugu.md")
    monkeypatch.setattr(O, "bolum_durumu", lambda no: (True, bolum))
    monkeypatch.setattr(O.lotm, "yedek_klasoru", lambda ad: tmp_path / "yedek")

    assert O.kararlar(118, tmp_path) == int(gecis_aranir)
    beklenen = kelimeler if gecis_aranir else "## Period Vocabulary\n\n" + yeni + "\n"
    assert kelime_yolu.read_text(encoding="utf-8") == beklenen
    assert (tmp_path / O.ISARET).exists() is not gecis_aranir


def test_yeniden_kurulan_oneriler_ayni_kararlari_tasir(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(SB, "RAPOR", tmp_path)
    monkeypatch.setattr(O, "KELIMELER", tmp_path / "words.md")
    monkeypatch.setattr(O, "YANKI", tmp_path / "Echo_Notes.md")
    monkeypatch.setattr(O, "KUYRUK", tmp_path / "Harita_Kuyrugu.md")
    monkeypatch.setattr(O, "bolum_durumu", lambda no: (False, ""))
    O.KELIMELER.write_text(KELIMELER, encoding="utf-8")
    klasor = tmp_path / "Ch_89"
    klasor.mkdir()
    sohbet = klasor / "sohbet.md"
    sohbet.write_text("## F — words.md teklifleri\n```md\n## Ritual Supplies\n"
                      "- **kâse** — bowl (碗)\n- **kap** — pot (罐)\n"
                      "- **bıçak** — knife (刀)\n```\n", encoding="utf-8")
    assert SB.main(["89", "oneriler"]) == 0
    oneriler = klasor / "oneriler.md"
    eski = oneriler.read_text(encoding="utf-8")
    eski = eski.replace(O.KUTULAR, "[x] kabul [ ] ret [ ] hep", 1)
    giris, ikinci, ucuncu = eski.split(O.KUTULAR)
    oneriler.write_text(giris + "[ ] kabul [x] ret [ ] hep" + ikinci
                         + "[x] kabul [ ] ret [ ] hep" + ucuncu, encoding="utf-8")
    sohbet.write_text(sohbet.read_text(encoding="utf-8").replace(
        "- **kâse** — bowl (碗)\n- **kap** — pot (罐)\n- **bıçak** — knife (刀)",
        "- **kap** — pot (罐)\n- **bıçak** — knife (小刀)\n- **kâse** — bowl (碗)"
    ), encoding="utf-8")
    assert SB.main(["89", "oneriler", "--yeniden"]) == 0
    maddeler = O.maddeleri_oku(oneriler.read_text(encoding="utf-8"))
    assert [(O.kalin(m["yeni"]), m["kabul"], m["ret"]) for m in maddeler] == [
        ("kap", False, True), ("bıçak", False, False), ("kâse", True, False),
    ]
    assert "2 karar korundu · önceki 1 karar taşınmadı" in capsys.readouterr().out


def test_yeniden_kurulan_oneriler_uygulanmis_degisikligi_tasir():
    eski = "- **mum** — candle (蜡烛)"
    yeni = eski + " {hariç: 白蜡烛}"
    onceki = "\n" + O.madde(1, "DEGISTIR", "Ritual Supplies", eski, yeni)
    onceki = onceki.replace("[ ] kabul", "[x] kabul")
    sonuc = "\n" + O.madde(2, "DEGISTIR", "Ritual Supplies", yeni, yeni)
    madde, = O.maddeleri_oku(onceki)

    tasinan, sayi, kayip = O.kararlari_tasi(onceki, sonuc, {O.kimlik(madde)})
    assert (sayi, kayip) == (1, 0)
    assert O.maddeleri_oku(tasinan)[0]["kabul"]
    assert O.kararlari_tasi(onceki, sonuc, set()) == (sonuc, 0, 1)


def test_karar_onizleme_farklari_ve_engelleri_yazmadan_gosterir(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(SB, "RAPOR", tmp_path)
    monkeypatch.setattr(O, "KELIMELER", tmp_path / "words.md")
    monkeypatch.setattr(O, "YANKI", tmp_path / "Echo_Notes.md")
    monkeypatch.setattr(O, "KUYRUK", tmp_path / "Harita_Kuyrugu.md")
    monkeypatch.setattr(O, "bolum_durumu", lambda no: (True, "Kâse. Kara yeşil leke."))
    O.KELIMELER.write_text(KELIMELER, encoding="utf-8")
    O.YANKI.write_text("# Echo\n", encoding="utf-8")
    klasor = tmp_path / "Ch_89"
    klasor.mkdir()
    oneriler = klasor / "oneriler.md"
    metin = "# Öneriler\n\n" + "\n\n".join([
        O.madde(1, "EKLE", "Ritual Supplies", "(yeni)", "- **kâse** — bowl (碗)"),
        O.madde(2, "YANKI", "Leke", "(yeni)", '### # · Leke\n- **Donmuş:** "kara yeşil"'),
        O.madde(3, "HARITA", "Chris", "(yeni)", "- **Chris** · yeni not"),
    ])
    engelli = metin + "\n\n" + "\n\n".join([
        O.madde(4, "EKLE", "Ritual Supplies", "(yeni)", "- **kalem** — pen (笔)"),
        O.madde(5, "YANKI", "Bulut", "(yeni)", '### # · Bulut\n- **Donmuş:** "mavi bulut"'),
    ])
    for icerik, kod in ((engelli, 1), (metin, 0)):
        oneriler.write_text(icerik.replace("[ ] kabul", "[x] kabul"), encoding="utf-8")
        onceki = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
        assert SB.main(["89", "--kararlar", "--kuru"]) == kod
        cikti = capsys.readouterr().out
        assert "+- **kâse** — bowl (碗)" in cikti
        assert "+### #1 · Leke" in cikti
        assert "+- [89] **Chris** · yeni not" in cikti
        assert ("K4:" in cikti and "K5 (Bulut)" in cikti) is bool(kod)
        assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == onceki


BOSLUK = """- **Chris** · YENİ · eksik giriş: haritada girişi yok; ¶66 ve ¶69'dan çıkarıldı.
  - Yap: Kısa, resmî, muamelat avukatı dili.
  - Ayar: 87 ¶66: Klein'a ilk selamı.
- **Elizabeth** · ELZ1.1 · çelişki: harita "Rol yapamaz" diyor, ¶52 yarı doğru hikâye anlatıyor.
- Klein, Benson: yok.
- **Dunn:** haritadan.
"""


def test_yanki_uygulamasi_defter_sonundaki_ekleri_korur(tmp_path, monkeypatch, capsys):
    defter = tmp_path / "Echo_Notes.md"
    kelimeler = tmp_path / "words.md"
    kelimeler.write_text(KELIMELER, encoding="utf-8")
    ana = "# Yankı Defteri\n\n### #11 · Asıl kayıt\n\n- **Kurulum:** 80\n"
    ekler = "## Birleştirilen kayıtlar\n\n- #350, #351 → #11\n\n## Kullanım\n\nEk bilgi.\n"
    onceki = ana + "\n" + ekler
    defter.write_text(onceki, encoding="utf-8")
    monkeypatch.setattr(O, "KELIMELER", kelimeler)
    monkeypatch.setattr(O, "YANKI", defter)
    monkeypatch.setattr(O, "KUYRUK", tmp_path / "Harita_Kuyrugu.md")
    monkeypatch.setattr(O, "bolum_durumu", lambda no: (True, "Kara yeşil ve mavi."))
    monkeypatch.setattr(O.lotm, "yedek_klasoru", lambda ad: tmp_path / "yedek")
    teklifler = [
        O.madde(1, "YANKI", "Leke", "(yeni)", '### # · Leke\n- **Kurulum:** 89\n- **Donmuş:** "kara yeşil"'),
        O.madde(2, "YANKI", "Bulut", "(yeni)", '### # · Bulut\n- **Kurulum:** 89\n- **Donmuş:** "mavi"'),
    ]
    (tmp_path / "oneriler.md").write_text(
        ("# Öneriler\n\n" + "\n\n".join(teklifler)).replace("[ ] kabul", "[x] kabul"),
        encoding="utf-8",
    )

    assert O.kararlar(89, tmp_path, kuru=True) == 0
    assert "+### #352 · Leke" in capsys.readouterr().out
    assert defter.read_text(encoding="utf-8") == onceki
    assert not (tmp_path / O.ISARET).exists()
    assert not (tmp_path / "yedek").exists()

    assert O.kararlar(89, tmp_path) == 0
    yeni = defter.read_text(encoding="utf-8")
    assert yeni.startswith(ana)
    assert yeni.endswith(ekler)
    assert yeni.index("### #352 · Leke") < yeni.index("### #353 · Bulut") < yeni.index(ekler)
    assert (tmp_path / "yedek" / defter.name).read_text(encoding="utf-8") == onceki
    girdiler = Y.girisler(yeni)
    assert girdiler[11] == Y.girisler(onceki)[11]
    assert [g.no for g, _ in Y.bolum_secimi(girdiler, 89, "")] == [352, 353]

    assert O.kararlar(89, tmp_path) == 0
    assert defter.read_text(encoding="utf-8") == yeni


def test_bosluk_maddeleri_ve_kuyruk():
    m = O.bosluk_maddeleri(BOSLUK)
    assert [a for a, _ in m] == ["Chris", "Elizabeth"]
    assert m[0][1].count("\n") == 2
    q = O.kuyruga_ekle("", "Chris", 87, m[0][1])
    q = O.kuyruga_ekle(q, "Elizabeth", 87, m[1][1])
    q = O.kuyruga_ekle(q, "Chris", 90, "- **Chris** · CHR1.1 · eksik kural: x")
    assert q.startswith("# Ses haritası kuyruğu")
    assert O.kuyruk_sayisi(q) == 3 and q.count("### Chris") == 1
    chris = q.split("### Chris")[1].split("###")[0]
    assert "- [87] **Chris**" in chris and "- [90] **Chris**" in chris and "  - Yap:" in chris


def test_harita_maddesi_oneride():
    s = SOHBET.replace("## Ses haritası boşlukları\nyok", "## Ses haritası boşlukları\n" + BOSLUK)
    md = O.oneriler_kur(87, s, KELIMELER, "", kuyruk=2)
    ms = [x for x in O.maddeleri_oku(md) if x["sinif"] == "HARITA"]
    assert [x["kural"] for x in ms] == ["Chris", "Elizabeth"] and "  - Ayar:" in ms[0]["yeni"]
    assert "kuyruğunda 2 giriş bekliyor" in md
    assert "kuyruğunda" not in O.oneriler_kur(87, s, KELIMELER, "", kuyruk=0)


def test_bolum_basliklari_buyuk_kucuk_harf_duyarsiz():
    sohbet = (
        "## Tarama makbuzu\nyok\n\n"
        "## F — words.md teklifleri\n```md\n## Ritual Supplies\n- **kâse** — bowl (碗) _161_\n```\n\n"
        "## G — Yankı Defteri teklifleri\n```\n### # · Ayak sesleri\n- **Kurulum:** 160\n"
        "- **Donmuş:** «ağır ayak sesleri»\n```\n\n"
        "## Section H — Ad Kararları\nyok\n\n"
        "## Ses Haritası Boşlukları\n" + BOSLUK
    )
    md = O.oneriler_kur(161, sohbet, KELIMELER, "", kuyruk=0)
    ms = O.maddeleri_oku(md)
    assert [(m["sinif"], m["kural"]) for m in ms] == [
        ("EKLE", "Ritual Supplies"),
        ("YANKI", "Ayak sesleri"),
        ("HARITA", "Chris"),
        ("HARITA", "Elizabeth"),
    ]


def test_ses_haritasi_kuyruk_girisleri(tmp_path):
    import ses_haritasi as SH
    k = tmp_path / "Harita_Kuyrugu.md"
    k.write_text("# Ses haritası kuyruğu\n\n### Chris\n\n- [87] **Chris** · YENİ · eksik giriş: x\n\n"
                 "### Leonard Mitchell\n\n- [88] **Leonard Mitchell** · LEO1.1 · eksik kural: y\n",
                 encoding="utf-8")
    eski, SH.KUYRUK = SH.KUYRUK, k
    try:
        g = SH.kuyruk_girisleri("Chris said hello.")
        assert [a for a, _ in g] == ["Chris"]
    finally:
        SH.KUYRUK = eski
