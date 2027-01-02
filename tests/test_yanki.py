# -*- coding: utf-8 -*-
"""yanki.py -- Donmus ayristirma, kesin bicim, eslestirme, dogrulama, yeniden yazma."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yanki as Y  # noqa: E402

DEFTER = """\
# Yankı Defteri

## Defter

### #7 · Şans ritüeli

`Nesne / Edim · kritik · denetlenmedi`

- **Kurulum:** 2 (ilk ad); 51, 55
- **Donmuş:** 19'a kadar 'şans artırma ritüeli'; 25'ten itibaren 'şans artırma ayini'
- **Ödeme:** **1167**: efsun gereksiz
- **Neden bozulur:** ...

### #79 · Demir madeni

`Nesne / Edim · orta · denetlenmedi`

- **Kurulum:** 62 ¶52–¶53
- **Donmuş:** "hisse senedi" (B satırı; yayımlanınca değiştirilir)
- **Ödeme:** **115–116**
- **Neden bozulur:** ...

### #90 · Kesin örnek

`Birebir · kritik · sabit`

- **Kurulum:** 62 ¶3
- **Donmuş:**
  - «pişman» `–100` ← 后悔
  - «yakalan-»
- **Donmuş notu:** kullanıcı kararı
- **Ödeme:** 63
- **Neden bozulur:** ...

### #91 · Biçim

`Biçim · kritik · eklenecek`

- **Kurulum:** 6
- **Donmuş:** —
- **Ödeme:** 1389

## Birleştirilen kayıtlar

- #58 → #46
"""


def test_girisler_alanlar_ve_etiket():
    g = Y.girisler(DEFTER)
    assert sorted(g) == [7, 79, 90, 91]
    assert (g[7].tur, g[7].oncelik, g[7].durum) == ("Nesne / Edim", "kritik", "denetlenmedi")
    assert g[7].kurulum_bolumleri() == [2, 51, 55]
    assert g[79].odeme_bolumleri() == [115, 116]
    assert "Birleştirilen" not in g[91].blok


def test_kesin_bicim_okunur():
    g = Y.girisler(DEFTER)
    assert g[7].dizeler is None and not g[7].kesin
    d = g[90].dizeler
    assert [(x.tr, x.bas, x.son, x.zh) for x in d] == [("pişman", None, 100, "后悔"), ("yakalan-", None, None, "")]
    assert g[90].donmus_notu == "kullanıcı kararı"
    assert g[91].dizeler == [] and g[91].kesin


def test_tirnakli_kesme_isaretiyle_karismaz():
    assert Y.tirnakli("19'a kadar 'şans ritüeli'; 25'ten 'şans ayini'") == ["şans ritüeli", "şans ayini"]
    assert Y.tirnakli("'Ay'a dikkat' — 1346 'Seyirci'ye dikkat'") == ["Ay'a dikkat", "Seyirci'ye dikkat"]
    assert Y.tirnakli('«Rab», “yıkım günü”, "kalbin huzuru".') == ["Rab", "yıkım günü", "kalbin huzuru"]
    assert Y.tirnakli("_yaz bana; cevap veremem_") == ["yaz bana; cevap veremem"]
    assert Y.tirnakli("Azik'in verdiği çağrı aleti") == []
    assert Y.tirnakli("\"'Cambaz', 'Hokkabaz'\" (unvan)") == ["Cambaz", "Hokkabaz"]


def test_mekanik_yalniz_tirnak_ve_rakamsiz_aciklama():
    g = Y.girisler(DEFTER)
    dizeler, not_ = Y.mekanik(g[79])
    assert [d.tr for d in dizeler] == ["hisse senedi"] and not_ == "B satırı; yayımlanınca değiştirilir"
    assert Y.mekanik(g[7]) is None  # bolum kapsami var
    assert Y.mekanik(g[90]) is None  # zaten kesin
    g[79].alanlar["Donmuş"] = "'天鹅绒幕布'"
    assert Y.mekanik(g[79]) is None  # Cince dize modele kalir


def test_eslestirme_ek_yumusama_govde_ve_uc_nokta():
    assert Y.tr_gecer("hisse senet", "Hisse senedini aldı.")
    assert Y.tr_gecer("hüküm", "Benim hükmüm: Ondan uzaklaş!")
    assert Y.tr_gecer("alakalı bir eşya", "Lanevus'la alâkalı bir eşya")
    assert Y.tr_gecer("İlim", "îlim öğrenmek")
    assert Y.tr_gecer("o kadar kolay yakalan-", "O kadar kolay yakalanmaz.")
    assert Y.tr_gecer("İnsan yüzlü gül", "insan yüzlü gülü buldu")
    assert Y.tr_gecer("Soytarı... gri sislerin", "“Soytarı… Gri sislerin fevkinde")
    assert Y.tr_gecer("düşünce mavisi", "Hâle'si ’düşünce mavisi’ne bürünmüştü")
    assert not Y.tr_gecer("ışık", "işik")


def test_dogrulama_baslik_kurulumu(monkeypatch):
    _sahte_bolumler(monkeypatch, {156: {1: {"ZH": "你好", "TR": "Merhaba."}}})
    monkeypatch.setattr(Y, "basliklar_bolum", lambda no: ("第一百五十六章 考虑长远的梅丽莎", "Bölüm 156: İleriyi Düşünen Melissa"))
    blok = (
        "### #466 · Başlık\n`Birebir · marjinal · denetlenmedi`\n\n"
        "- **Kurulum:** 156 başlık\n"
        "- **Donmuş:**\n  - «ileriyi düşün-» ← 考虑长远\n"
        "- **Ödeme:** 157\n"
    )
    g = Y.girisler(blok)[466]
    s = Y.dogrula(g)
    assert [(x.durum, x.zh_durum, x.tr_yerler) for x in s] == [("tr-var", "doğru", [(156, 0)])]
    assert Y.hukum(s) == "geçti"


def test_paragraf_ipuclari():
    assert Y.paragraf_ipuclari("101 ¶4, ¶5, ¶59; 102 ¶3–¶6") == {101: {4, 5, 59}, 102: {3, 4, 5, 6}}
    assert Y.paragraf_ipuclari("126 ¶67 (Neil), ¶69") == {126: {67, 69}}
    assert Y.paragraf_ipuclari("2 (ilk ad); 51, 55") == {}


def _sahte_bolumler(monkeypatch, veri):
    monkeypatch.setattr(Y, "yayimlanmis", lambda: frozenset(veri))
    monkeypatch.setattr(Y, "gruplar", lambda no: veri.get(no, {}))


def test_dogrulama_tr_zh_ve_hukum(monkeypatch):
    _sahte_bolumler(monkeypatch, {
        62: {3: {"ZH": "他很后悔。", "TR": "Pişmandı."}, 4: {"ZH": "抓住了", "TR": "Yakalandı."},
             5: {"ZH": "远处", "TR": "Uzak."}},
    })
    g = Y.girisler(DEFTER)[90]
    s = Y.dogrula(g)
    assert [(x.durum, x.zh_durum, x.tr_yerler) for x in s] == [("tr-var", "doğru", [(62, 3)]),
                                                               ("tr-var", "boş", [(62, 4)])]
    assert Y.hukum(s) == "kısmi"  # ikinci dizenin zh'si yok: tam gecis degil
    assert Y.hukum(s[:1]) == "geçti"
    # zh komsu grupta: hizalama bir-iki kaymis
    s = Y.dogrula(g, [Y.Dize("yakalan-", zh="后悔")])
    assert s[0].zh_durum == "komşu"
    s = Y.dogrula(g, [Y.Dize("pişman", zh="远处")])
    assert s[0].zh_durum == "komşu"
    s = Y.dogrula(g, [Y.Dize("yok böyle", zh="后悔")])
    assert s[0].durum == "tr-yok" and Y.hukum(s) == "kaldı"
    s = Y.dogrula(g, [Y.Dize("pişman", bas=200)])
    assert s[0].durum == "kapsam-dışı" and Y.hukum(s) == "bekliyor"
    assert Y.hukum([], denetlenemez=True) == "denetlenemez"


def test_odeme_ve_izle_sapma(monkeypatch):
    _sahte_bolumler(monkeypatch, {
        62: {3: {"ZH": "他很后悔不已。", "TR": "Pişmandı."}},
        63: {1: {"ZH": "后悔不已", "TR": "Nadim oldu."}, 2: {"ZH": "x", "TR": "y"}},
        70: {5: {"ZH": "他至今仍然后悔不已", "TR": "Yine nadim."}},
    })
    g = Y.girisler(DEFTER)[90]
    dz = [Y.Dize("pişman", zh="后悔不已")]
    assert Y.odeme_denetle(g, dz) == [(63, "pişman", False)]
    # Cincesi odeme bolumunde gecmeyen capali dize bulgu uretmez
    assert Y.odeme_denetle(g, [Y.Dize("pişman", zh="开心")]) == []
    # capasiz dizeler: biri gecerse odeme tamam sayilir
    assert Y.odeme_denetle(g, [Y.Dize("nadim"), Y.Dize("pişman")]) == [(63, "nadim", True)]
    assert Y.odeme_denetle(g, [Y.Dize("yok1"), Y.Dize("yok2")]) == [(63, "yok1", False), (63, "yok2", False)]
    # alt capa: ust capa odeme bolumunde yoksa bakilmaz; varsa ust capanin disinda aranir
    alt = [Y.Dize("çok pişman", zh="他很后悔不已"), Y.Dize("pişman", zh="后悔")]
    assert Y.odeme_denetle(g, alt) == []
    alt = [Y.Dize("nadim", zh="后悔不已"), Y.Dize("pişman", zh="后悔")]
    assert Y.odeme_denetle(g, alt) == [(63, "nadim", True)]
    # ayni capaya bagli dizeler secenek; tek karakterlik capa bakilmaz
    assert Y.odeme_denetle(g, [Y.Dize("nadim", zh="后悔不已"), Y.Dize("pişman", zh="后悔不已")]) == [(63, "nadim", True)]
    assert Y.odeme_denetle(g, [Y.Dize("pişman", zh="悔")]) == []
    # izle odeme bolumune bakmaz; disarida yalniz uzun capa izlenir
    assert Y.izle(g, dz) == []
    uzun = [Y.Dize("pişman", zh="至今仍然后悔不已")]
    assert Y.izle(g, uzun) == [(70, 5, "pişman", "至今仍然后悔不已")]
    assert Y.izle(g, [Y.Dize("pişman", son=65, zh="至今仍然后悔不已")]) == []
    assert Y.izle(g, [Y.Dize("nadim", zh="至今仍然后悔不已")]) == []


def test_yeniden_yazma_yalniz_donmus_satirlari(monkeypatch):
    yeni = Y.defteri_yaz(DEFTER, {7: ([Y.Dize("şans artırma ritüeli", son=19, zh="转运仪式"),
                                       Y.Dize("şans artırma ayini", bas=25, zh="转运仪式")], "kullanıcı kararı"),
                                  90: ([], "")})
    g = Y.girisler(yeni)
    assert [(d.tr, d.bas, d.son, d.zh) for d in g[7].dizeler] == [
        ("şans artırma ritüeli", None, 19, "转运仪式"), ("şans artırma ayini", 25, None, "转运仪式")]
    assert g[7].donmus_notu == "kullanıcı kararı"
    assert g[90].dizeler == [] and g[90].donmus_notu == ""
    assert g[7].odeme == "**1167**: efsun gereksiz" and g[7].alan("Neden bozulur") == "..."
    assert "- **Donmuş:**\n  - «şans artırma ritüeli» `–19` ← 转运仪式\n" in yeni
    # dokunulmayanlar birebir
    assert Y.girisler(yeni)[79].blok == Y.girisler(DEFTER)[79].blok
    assert yeni.endswith("- #58 → #46\n")
    # yeni bicim de bolumlere baglanir (sablon/sadakat/okuma secimi)
    assert [g.no for g, _ in Y.bolum_secimi(Y.girisler(yeni), 51, "")] == [7]


def test_cevap_coz_gurultuye_dayanikli():
    c = Y.cevap_coz('Tamam:\n```json\n{"dizeler": [{"tr": "«pişman»", "bas": "25", "son": null, '
                    '"zh": "后悔"}, {"tr": ""}], "not": " x ", "denetlenemez": false}\n```')
    assert [(d.tr, d.bas, d.son, d.zh) for d in c["dizeler"]] == [("pişman", 25, None, "后悔")]
    assert c["not"] == "x" and c["denetlenemez"] is False


def test_tam_kesin_olmayanlari_donusturur_ve_inceleme_listesi_yazar(monkeypatch, tmp_path):
    _sahte_bolumler(monkeypatch, {62: {52: {"ZH": "股票", "TR": "Hisse senedi aldı."}}})
    defter = tmp_path / "Echo_Notes.md"
    defter.write_text(DEFTER, encoding="utf-8")
    monkeypatch.setattr(Y, "DEFTER", defter)
    monkeypatch.setattr(Y, "RAPOR", tmp_path / "rapor")
    cagrilar = []

    def sahte(istem, model, efor, sure=600, motor="claude"):
        cagrilar.append(istem)
        if "Demir madeni" in istem:
            return {"metin": '{"dizeler": [{"tr": "hisse senedi", "zh": "股票"}], "not": "B satırı"}',
                    "maliyet": 0.0, "sure": 0.1, "hata": ""}
        return {"metin": '{"dizeler": [{"tr": "yok böyle", "zh": ""}], "not": ""}',
                "maliyet": 0.0, "sure": 0.1, "hata": ""}
    monkeypatch.setattr(Y, "model_cagir", sahte)
    ozet, cikti, fark, liste, n, k = Y.tam("agy-hydrogen-high", 1)
    assert len(cagrilar) == 2  # #90 ve #91 zaten kesin: modele gitmez
    assert "«hisse senedi» ← 股票" in cikti.read_text(encoding="utf-8")
    assert "#79" not in liste.read_text(encoding="utf-8")
    assert defter.read_text(encoding="utf-8") == DEFTER  # gercek deftere yazmaz


def test_tuketiciler_kesin_bicimi_okur():
    g = Y.girisler(DEFTER)
    blok = g[90].blok
    assert Y.donmus_eksik(blok, "Yakalandı.") == []
    assert Y.donmus_eksik(blok, "hiç") == ["pişman", "yakalan"]


def test_bosluk_doldur_bolumun_sozunu_alir():
    blok = ("### # · Kalkış\n\n- **Donmuş:**\n  - «bacaklarını...ayağa kalk» ← 站了起来\n"
            "- **Donmuş notu:** «a...b»\n")
    yeni, dolan = Y.bosluk_doldur(blok, "Leonard bacaklarını bir çırpıda geri çekip ayağa kalktı. Sustu.")
    assert "  - «bacaklarını bir çırpıda geri çekip ayağa kalktı» ← 站了起来" in yeni
    assert "«a...b»" in yeni and len(dolan) == 1
    assert Y.donmus_eksik(yeni, "bacaklarını bir çırpıda geri çekip ayağa kalktı") == []
    # Baska cumlede ya da iki ayri bicimde geciyorsa kalip kalir, arac reddeder.
    assert Y.bosluk_doldur(blok, "Bacaklarını çekti. Sonra ayağa kalktı.") == (blok, [])
    iki = "bacaklarını çekip ayağa kalktı. bacaklarını toplayıp ayağa kalktı."
    assert Y.bosluk_doldur(blok, iki) == (blok, [])


def test_kesinlestir_serbest_donmusu_cevirir():
    serbest = ("### # · Yeni\n`Birebir · orta · denetlenmedi`\n\n- **Kurulum:** 130 ¶4\n"
               "- **Donmuş:** \"yarım penilik bakır para\" ve \"madenî para\"\n- **Ödeme:** ileride\n")
    yeni = Y.kesinlestir(serbest)
    assert "- **Donmuş:**\n  - «yarım penilik bakır para»\n  - «madenî para»\n- **Ödeme:** ileride" in yeni
    kesin = Y.girisler(DEFTER)[90].blok
    assert Y.kesinlestir(kesin) == kesin
    aciklamali = serbest.replace("ve \"madenî para\"", "(130'dan itibaren)")
    assert Y.kesinlestir(aciklamali) == aciklamali  # rakamli aciklama: model/elle


def test_defter_ayristirmasi_tek_yerde():
    """Defteri baska betik kendi regex'iyle ayristirmasin (sapma olmasin)."""
    import sonra, okuma, sablon_oneri, yanki_adaylari  # noqa: F401
    for mod in (sonra, okuma, sablon_oneri, yanki_adaylari):
        kaynak = Path(mod.__file__).read_text(encoding="utf-8")
        assert "### #(" not in kaynak and "Donmuş:\\*\\*" not in kaynak, mod.__name__
        for ad in ("yanki_girisleri", "bolum_numaralari", "yanki_secimi_akilli", "yankiya_ekle"):
            assert f"def {ad}(" not in kaynak, (mod.__name__, ad)


def test_odeme_paragraf_ipucuna_daralir(monkeypatch):
    _sahte_bolumler(monkeypatch, {
        62: {3: {"ZH": "他很后悔不已。", "TR": "Pişmandı."}},
        63: {1: {"ZH": "后悔不已", "TR": "Nadim oldu."}, 9: {"ZH": "仍后悔不已", "TR": "Pişmandı."}},
    })
    blok = Y.girisler(DEFTER)[90].blok.replace("- **Ödeme:** 63", "- **Ödeme:** 63 ¶9")
    g = Y.girisler(blok)[90]
    assert Y.odeme_denetle(g, [Y.Dize("pişman", zh="后悔不已")]) == [(63, "pişman", True)]


def test_bolum_secimi_numara_ve_cince_capa(monkeypatch):
    monkeypatch.setattr(Y, "_zh_bolumler", lambda: {n: "" for n in range(1, 40)} | {40: "后悔"})
    Y.yayginlik.cache_clear()
    d = Y.girisler(DEFTER)
    secim = {g.no: neden for g, neden in Y.bolum_secimi(d, 63, "无关的句子")}
    assert secim == {90: "bölüm numarası"}  # Odeme 63
    secim = {g.no: neden for g, neden in Y.bolum_secimi(d, 80, "他很后悔")}
    assert secim == {90: "Çince «后悔»"}  # capa kaynakta, dize 80'i kapsiyor
    assert Y.bolum_secimi(d, 120, "他很后悔") == []  # «pişman» `–100`
    metin = Y.bolum_defteri(d, 80, "他很后悔")
    assert "1 / 4 giriş" in metin and "### #90 · Kesin örnek" in metin
    Y.yayginlik.cache_clear()


def test_bolum_numaralari_giris_gondermesini_almaz():
    import yanki as Y
    assert Y.bolum_numaralari("126 ¶43 (bkz. #153), 140 ¶22") == {126, 140}
