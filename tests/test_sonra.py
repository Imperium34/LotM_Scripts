# -*- coding: utf-8 -*-
"""sonra.py -- SADAKAT? ayristirma, okuma ¶ -> hizalama ¶ eslemesi, partiler, durum."""

import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sonra as S  # noqa: E402

OKUMA = """\
### (2) Bulgular

    ¶3  SADAKAT?
        ✗ Aradaki gri sisin görüşünü kapattığı Audrey, kenardan seyreden
          birinin sesiyle cevap verdi.
        Gerekçe: Sis kimi gizliyor?

    ¶14  1.2  (c)(d)  sıfat-fiil girişi
         ✗ Ücreti uzatıp arabaya binen Klein, içerisinin bomboş olduğunu gördü.
         ✓ Klein ücreti uzatıp arabaya bindi.
    ¶20  SADAKAT?
        ✗ Kısa.
        Gerekçe: yok
"""


def test_sadakat_satirlari_ve_cok_satirli_x():
    s = S.sadakat_sorulari(OKUMA)
    assert [x["no"] for x in s] == [3, 20]
    assert s[0]["x"] == ("Aradaki gri sisin görüşünü kapattığı Audrey, kenardan seyreden "
                         "birinin sesiyle cevap verdi.")
    assert "Gerekçe" in s[0]["ham"] and "1.2" not in s[0]["ham"]


def test_grup_x_metniyle_bulunur_blok_numarasi_yedek():
    gruplar = {
        1: {"ZH": "a", "TR": "Başka bir cümle burada duruyor ve uzun."},
        2: {"ZH": "b", "TR": "Önce bu. Aradaki gri sisin görüşünü kapattığı Audrey, kenardan\nseyreden birinin sesiyle cevap verdi."},
    }
    bloklar = ["x", "y", "Başka bir cümle burada duruyor ve uzun."]
    soru = S.sadakat_sorulari(OKUMA)[0]
    assert S.grup_bul(soru, gruplar, bloklar) == 2
    # ✗ metni bulunmazsa okuma ¶'sinin TR blogu kullanilir
    assert S.grup_bul({"no": 3, "x": "hiçbir yerde olmayan bir cümle"}, gruplar, bloklar) == 1
    assert S.grup_bul({"no": 99, "x": "Kısa."}, gruplar, bloklar) is None


def test_tr_bloklari_front_matter_haric():
    metin = "---\nlayout: bolum\nbaslik: X\n---\n\nBir.\n\nİki\nsatır.\n\n...\n"
    assert S.tr_bloklari(metin) == ["Bir.", "İki\nsatır.", "..."]


def test_partiler_grup_sinirinda_ve_kucuk_kuyruk_katilir():
    g = {k: {"ZH": "z" * 50, "TR": "t" * 50} for k in range(1, 11)}  # her grup 100
    assert S.partile(g, 350) == [[1, 2, 3], [4, 5, 6], [7, 8, 9, 10]]
    assert S.partile(g, 450) == [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10]]
    assert S.partile(g, 10_000) == [list(range(1, 11))]


def test_durum_ve_degismeyen_girdi_mtime_korur(tmp_path):
    girdi, cikti = tmp_path / "g.md", tmp_path / "c.md"
    assert S.yaz_degisirse(girdi, "a")
    assert S.durum(girdi, cikti) == "BEKLIYOR"
    cikti.write_text("cevap", encoding="utf-8")
    eski = time.time() - 100
    os.utime(girdi, (eski, eski))
    assert S.durum(girdi, cikti) == "TAMAM"
    assert not S.yaz_degisirse(girdi, "a")  # ayni icerik: dokunulmaz
    assert S.durum(girdi, cikti) == "TAMAM"
    assert S.yaz_degisirse(girdi, "b")
    assert S.durum(girdi, cikti) == "ESKIMIS"


# ------------------------------------------------------------------ duzeltme / birlestirme / kararlar

BOLUM = "---\nlayout: post\n---\n\nAli eve geldi; kapıyı açtı.\n\nVeli konuştu.\n\nVeli konuştu.\n"


def test_duzeltilmis_bolum_cerceveli_ve_cercevesiz():
    cerceveli = "**(1) Düzeltilmiş bölüm**\n\n```markdown\n" + BOLUM + "```\n\n**(2) Değişiklik dökümü**\n"
    assert S.duzeltilmis_bolum(cerceveli) == BOLUM
    cercevesiz = "(1)\n\n" + BOLUM + "\n**(2) Değişiklik dökümü**\n¶1 ..."
    assert S.duzeltilmis_bolum(cercevesiz) == BOLUM
    assert S.duzeltilmis_bolum("çıktı yok") is None


def test_fark_degisen_paragraflari_sayar(tmp_path):
    yeni = BOLUM.replace("geldi; kapıyı", "geldi. Kapıyı")
    assert S.fark_yaz(BOLUM, yeni, tmp_path / "f.diff", "0060.md") == 1
    assert S.fark_yaz(BOLUM, BOLUM, tmp_path / "g.diff", "0060.md") == 0


def test_uygula_yalniz_tek_eslesen_kesin():
    d = [
        {"p": 1, "sinif": "KESIN", "eski": "geldi; kapıyı", "yeni": "geldi. Kapıyı"},
        {"p": 2, "sinif": "KESIN", "eski": "Veli konuştu.", "yeni": "Veli sustu."},  # iki kez
        {"p": 3, "sinif": "KARAR", "eski": "Ali", "yeni": "Ahmet"},
        {"p": 4, "sinif": "KESIN", "eski": "olmayan", "yeni": "x"},
    ]
    metin, uyg, karar = S.uygula(BOLUM, d)
    assert "geldi. Kapıyı" in metin and metin.count("Veli konuştu.") == 2
    assert [x["p"] for x in uyg] == [1]
    assert [x["p"] for x in karar] == [2, 3, 4]
    assert all(x["sinif"] == "KARAR" for x in karar)
    assert "2 kez" in karar[0]["neden"] and "0 kez" in karar[2]["neden"]


def test_kesin_duzeltme_kaniti_yalniz_govdedeki_dizgiyi_dogrular():
    asil = '---\ntitle: "Kapı, açıldı."\n---\n\nKlein, yürüdü.\n'
    aday = {"eski": "Klein, yürüdü.", "yeni": "Klein yürüdü.", "kaynak": ["duzeltme"]}
    assert S.kesin_duzeltme_kaniti(aday, asil, asil.replace(aday["eski"], aday["yeni"]))
    assert not S.kesin_duzeltme_kaniti(dict(aday, kaynak=["triyaj"]), asil,
                                       asil.replace(aday["eski"], aday["yeni"]))
    assert not S.kesin_duzeltme_kaniti(dict(aday, yeni="Klein durdu."), asil,
                                       asil.replace(aday["eski"], "Klein durdu."))
    baslik = dict(aday, eski="Kapı, açıldı.", yeni="Kapı açıldı.", sinif="KESIN")
    assert S.uygula(asil, [baslik])[0] == asil


def test_son_adim_yalniz_dogrulanmis_govde_duzeltmesini_yazar(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(S, "RAPOR", tmp_path / "rapor")
    monkeypatch.setattr(S, "BOLUMLER", tmp_path)
    monkeypatch.setattr(S, "SABLONLAR", tmp_path / "sablonlar")
    monkeypatch.setattr(S, "OTOMATIK", set())
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    asil = ('---\ntitle: "Bölüm 60: Kapı, açıldı"\n---\n\n'
            "Klein, yürüdü.\n\nKlein durdu.\n")
    b.dosya.write_text(asil)
    beklenen = asil.replace("Klein, yürüdü.", "Klein yürüdü.")
    # Düzeltme çıktısındaki başlık değişikliği de otomatik yazıma izin vermez.
    (b.klasor / "3_duzeltme_cikti.md").write_text(
        beklenen.replace("Kapı, açıldı", "Kapı açıldı"))
    duzeltmeler = [
        dict(p=1, sinif="KESIN", kaynak=["duzeltme"], kural="gereksiz virgül",
             eski="Klein, yürüdü.", yeni="Klein yürüdü."),
        dict(p=1, sinif="KESIN", kaynak=["duzeltme"], kural="çakışan noktalama",
             eski="Klein, yürüdü.", yeni="Klein yürüdü!"),
        dict(p=1, sinif="KESIN", kaynak=["duzeltme"], kural="başlık virgülü",
             eski="Kapı, açıldı", yeni="Kapı açıldı"),
    ]
    (b.klasor / "5_birlestir_cikti.md").write_text(
        json.dumps({"duzeltmeler": duzeltmeler, "bilgi": []}, ensure_ascii=False))

    assert b.son_adim(kuru=False).startswith("1 kesin duzeltme uygulandi, 2 karar bekliyor")
    assert b.dosya.read_text() == beklenen
    inceleme = (b.klasor / "5_inceleme.md").read_text()
    assert [u["yeni"] for u in S.uygulanan_oku(inceleme)] == ["Klein yürüdü."]
    assert {k["yeni"] for k in S.inceleme_oku(inceleme)} == {"Klein yürüdü!", "Kapı açıldı"}


def test_json_ayikla():
    assert S.json_ayikla('Not\n```json\n{"duzeltmeler": [], "bilgi": []}\n```\n') == {
        "duzeltmeler": [], "bilgi": []}
    assert S.json_ayikla('{"duzeltmeler": [{"p": 1}]}')["duzeltmeler"][0]["p"] == 1


def test_inceleme_gidis_donus_ve_kullanici_duzenlemesi():
    karar = [{"p": 7, "sinif": "KARAR", "kural": 'okuma 1.7 boş "konuştu"', "eski": "Veli konuştu.",
              "yeni": "Veli sustu.", "neden": "boş atıf", "kaynak": ["okuma"]},
             {"p": 9, "sinif": "SABLON", "kural": "sadakat Ş", "eski": "a\nb", "yeni": "c",
              "neden": "", "kaynak": ["sadakat"]}]
    metin = S.inceleme_yaz(60, [], karar, [{"p": None, "not": "triyaj"}], kuru=False)
    metin = metin.replace("✓ Veli sustu.", "✓ Veli başını salladı.")
    metin = metin.replace("[ ] kabul   [ ] ret   [ ] hep", "[x] kabul   [ ] ret   [x] hep", 1)
    s = S.inceleme_oku(metin)
    assert [(x["k"], x["kabul"], x["ret"], x["hep"]) for x in s] == [(1, True, False, True),
                                                                    (2, False, False, False)]
    assert s[0]["yeni"] == "Veli başını salladı." and s[0]["kural"] == 'okuma 1.7 boş "konuştu"'
    assert s[1]["eski"] == "a\nb"


def test_kararlar_uygulanir_ve_deftere_yazilir(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "MOTOR_IST", tmp_path / "motor.tsv")
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    (bolumler / "0060.md").write_text(BOLUM, encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bolumler)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "kararlar.md")
    monkeypatch.setattr(S, "ISTATISTIK", tmp_path / "ist.tsv")
    monkeypatch.setattr(S, "OTOMATIK", set())  # kutular elle isaretleniyor
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    karar = [{"p": 1, "sinif": "KARAR", "kural": "okuma 1.1 noktalı virgül", "eski": "geldi; kapıyı",
              "yeni": "geldi. Kapıyı", "neden": "", "kaynak": ["okuma"]},
             {"p": 2, "sinif": "KARAR", "kural": "okuma 1.6 tekrar", "eski": "Veli konuştu.",
              "yeni": "Veli sustu.", "neden": "", "kaynak": ["okuma"]}]
    metin = S.inceleme_yaz(60, [], karar, [], kuru=False)
    metin = metin.replace("[ ] kabul   [ ] ret   [ ] hep", "[x] kabul   [ ] ret   [ ] hep", 1)
    metin = metin.replace("[ ] kabul   [ ] ret   [ ] hep", "[ ] kabul   [x] ret   [x] hep", 1)
    (b.klasor / "5_inceleme.md").write_text(metin, encoding="utf-8")

    assert "kuru" in b.kararlari_isle(kuru=True)
    assert (bolumler / "0060.md").read_text(encoding="utf-8") == BOLUM
    assert not (tmp_path / "kararlar.md").exists()

    b.kararlari_isle(kuru=False)
    assert "geldi. Kapıyı" in (bolumler / "0060.md").read_text(encoding="utf-8")
    defter = (tmp_path / "kararlar.md").read_text(encoding="utf-8")
    assert "- ret · okuma 1.6 tekrar" in defter and "1.1" not in defter
    assert "<onceki_kararlar>" in S.kararlar_blogu()
    assert (tmp_path / "ist.tsv").read_text(encoding="utf-8").count("\n") == 3



def test_donem_reddi_hep_olmadan_deftere_ve_cift_satir_yok(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "MOTOR_IST", tmp_path / "motor.tsv")
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    (bolumler / "0060.md").write_text(BOLUM, encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bolumler)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "kararlar.md")
    monkeypatch.setattr(S, "ISTATISTIK", tmp_path / "ist.tsv")
    monkeypatch.setattr(S, "OTOMATIK", set())
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    karar = [{"p": 2, "sinif": "KARAR", "kural": "dönem D.1 konuşmak", "eski": "Veli konuştu.",
              "yeni": "Veli tekellüm etti.", "neden": "", "kaynak": ["donem"]},
             {"p": 1, "sinif": "KARAR", "kural": "okuma 1.1 noktalı virgül", "eski": "geldi; kapıyı",
              "yeni": "geldi. Kapıyı", "neden": "", "kaynak": ["okuma"]}]
    metin = S.inceleme_yaz(60, [], karar, [], kuru=False)
    metin = metin.replace("[ ] kabul   [ ] ret   [ ] hep", "[ ] kabul   [x] ret   [ ] hep", 2)
    (b.klasor / "5_inceleme.md").write_text(metin, encoding="utf-8")
    b.kararlari_isle(kuru=False)
    b.kararlari_isle(kuru=False)  # ikinci kosu cift satir yazmaz
    defter = (tmp_path / "kararlar.md").read_text(encoding="utf-8")
    assert defter.count("- ret · dönem D.1 konuşmak") == 1
    assert "okuma 1.1" not in defter  # hep'siz okuma reddi deftere gitmez
    assert all(not x.get("toplu") for x in S.inceleme_oku(metin))  # elle verilen ret


# ------------------------------------------------------------------ yeni terimler

def test_terimler_gidis_donus_ve_words_md(tmp_path):
    terimler = [{"tr": "Kara Kule", "en": "Black Tower", "gecici": False, "tereddut": False},
                {"tr": "Gümüş Köprü", "en": "Silver Bridge", "gecici": True, "tereddut": False}]
    metin = "\n".join(S.inceleme_yaz(60, [], [], [], kuru=False, terimler=terimler).splitlines())
    assert "### T2 · Gümüş Köprü ← Silver Bridge · GEÇİCİ" in metin
    metin = metin.replace("### T1 · Kara Kule", "### T1 · Kara Burç")
    metin = metin.replace("[ ] words.md'ye ekle", "[x] words.md'ye ekle", 1)
    secilen = S.terimler_oku(metin)
    assert secilen == [{"tr": "Kara Burç", "en": "Black Tower"}]

    yol = tmp_path / "words.md"
    yol.write_text("# XII. Frozen Lines\n\n- **Var olan** — existing\n", encoding="utf-8")
    S.kelimelere_ekle(yol, secilen, 60)
    S.kelimelere_ekle(yol, [{"tr": "Gümüş Köprü", "en": "Silver Bridge"}], 61)
    son = yol.read_text(encoding="utf-8")
    assert son.count(S.YERLESTIRILECEK) == 1
    assert "- **Kara Burç** — Black Tower; 60. bölümün şablonundan" in son
    assert son.rstrip().endswith("_61_")
    assert son.index("Var olan") < son.index(S.YERLESTIRILECEK) < son.index("Kara Burç")


def test_once_ozet_ve_bayatlik(tmp_path):
    import once as O
    assert O.ozet("_3 A.1, 2 A.2, 1 B satırı denetlendi (0 TEREDDÜT atlandı); 1 HATA, 4 UYARI._") == (1, 4)
    assert O.ozet("bozuk") == (None, None)
    cikti, kaynak = tmp_path / "c", tmp_path / "k"
    assert O.bayat_mi(cikti, [kaynak])
    kaynak.write_text("k")
    cikti.write_text("c")
    eski = time.time() - 100
    os.utime(kaynak, (eski, eski))
    assert not O.bayat_mi(cikti, [kaynak])
    os.utime(kaynak, None)
    os.utime(cikti, (eski, eski))
    assert O.bayat_mi(cikti, [kaynak])


# ---------------------------------------------------------------- Yanki Defteri

DEFTER = """\
# Yankı Defteri

## Defter

### #7 · Şans ritüeli
`Nesne / Edim · kritik · denetlenmedi`

- **Kurulum:** 2 (ilk ad); 51, 55, 58, 60 (tekrarlar)
- **Donmuş:** 1–20: 'şans artırma ritüeli'; 22'den itibaren 'ayini'
- **Ödeme:** **1166**: incantation gereksiz
- **Neden bozulur:** ...

### #75 · Glacis'in pişmanlığı
`Kalıp · kritik · denetlenmedi`

- **Kurulum:** 62 ¶34
- **Donmuş:** 'pişman'
- **Ödeme:** **115** ¶35, ikinci pişmanlık
- **Neden bozulur:** ...

### #79 · Demir madeni
`Nesne / Edim · orta · denetlenmedi`

- **Kurulum:** 62 ¶52–¶53
- **Donmuş:** 'hisse senedi'
- **Ödeme:** **115–116**; 185; 203–204
- **Neden bozulur:** ...

### #82 · Yalnız gezgin
`Birebir · kritik · eklenecek`

- **Kurulum:** 1182
- **Donmuş:** —
- **Ödeme:** 3. Aşama başlığı (220–1165); CoI 291; 2026-10-25
- **Neden bozulur:** ...

## Kullanım

1. Ödeme sahnesine gelmeden önce ...
"""


def test_bolum_numaralari_paragraf_aralik_ve_donem():
    import yanki
    f = yanki.bolum_numaralari
    assert f("62 ¶34") == {62}
    assert f("2 (ilk ad); 51, 55, 58, 60 (tekrarlar)") == {2, 51, 55, 58, 60}
    assert f("**115–116**; 185; 203–204") == {115, 116, 185, 203, 204}
    assert f("48 ¶59, ¶119, ¶133") == {48}
    assert f("3. Aşama başlığı (220–1165); CoI 291; 2026-10-25") == set()
    assert f("46 ve 47 ¶10/¶12") == {46, 47}


def test_yanki_girisleri_alanlar_ve_kullanim_kesilir():
    import yanki
    g = yanki.girisler(DEFTER)
    assert sorted(g) == [7, 75, 79, 82]
    assert g[75].kurulum == "62 ¶34" and g[75].odeme.startswith("**115**")
    assert "## Kullanım" not in g[82].blok and g[82].blok.startswith("### #82")
    assert g[75].blok.count("Glacis'in pişmanlığı") == 1


def test_yanki_secimi_kurulum_odeme_ve_ek():
    import yanki
    g = yanki.girisler(DEFTER)
    sec = lambda no, ek=(): [x.no for x, _ in yanki.bolum_secimi(g, no, "", ek)]  # noqa: E731
    assert sec(62) == [75, 79]
    assert sec(115) == [75, 79]
    assert sec(58) == [7]
    assert sec(10) == []
    assert sec(10, ek=(7, 999)) == [7]


def test_yanki_blogu_dosyadan(tmp_path, monkeypatch):
    d = tmp_path / "Echo_Notes.md"
    d.write_text(DEFTER, encoding="utf-8")
    monkeypatch.setattr(S, "YANKI", d)
    blok = S.yanki_blogu(62)
    assert blok.startswith("<yanki_defteri>") and blok.endswith("</yanki_defteri>")
    assert "#75" in blok and "#79" in blok and "#7 ·" not in blok
    assert S.yanki_blogu(10) == ""
    monkeypatch.setattr(S, "YANKI", tmp_path / "yok.md")
    assert S.yanki_blogu(62) == ""


def test_yanki_blogu_cince_capayla_secer(tmp_path, monkeypatch):
    import yanki
    d = tmp_path / "Echo_Notes.md"
    d.write_text("""### #5 · Capa

`Kalıp · orta · denetlenmedi`

- **Kurulum:** 3
- **Donmuş:**
  - «pişman» ← 后悔不已
- **Ödeme:** ileride
""", encoding="utf-8")
    monkeypatch.setattr(S, "YANKI", d)
    monkeypatch.setattr(yanki, "_zh_bolumler_ham", lambda no: "他很后悔不已" if no == 40 else "无关")
    monkeypatch.setattr(yanki, "yayginlik", lambda zh: 0.01)
    assert "### #5 · Capa" in S.yanki_blogu(40)  # numara yok, Cince capa kaynakta
    assert S.yanki_blogu(41) == ""


def test_aileler_alt_madde_ek_ve_sablon():
    assert S.aileler("okuma 1.1 noktalı virgül zinciri + 1.6 tekrar") == {"okuma 1.1", "okuma 1.6"}
    assert S.aileler("okuma 1.7ii boş \"konuştu\"") == {"okuma 1.7"}
    assert S.aileler("okuma 1.1 zincir + sadakat A düşmüş zarf") == {"okuma 1.1", "sadakat A"}
    assert S.aileler("sadakat Ş düşmüş zarf", "SABLON") == {"SABLON sadakat Ş"}


def test_bozuk_oneri_virgulle_kapanan_replik():
    assert S.bozuk_oneri('"Gel." dedi Klein', '"Gel," dedi Klein')
    assert S.bozuk_oneri('"Gel," dedi Klein', '"Gel." dedi Klein') is None


def test_bozuk_oneri_noktali_virgulden_sonra_buyuk_harf():
    assert S.bozuk_oneri("uyanıyorum; sırtım ıslak", "uyanıyorum; Sırtım ıslak")
    assert S.bozuk_oneri("geliyor; birbiri", "geliyor. Birbiri") is None
    assert S.bozuk_oneri("bekledi; Klein baktı", "bekledi; Klein baktı.") is None


def test_otomatik_yalniz_tereddutsuz_okuma_1_6(monkeypatch):
    d = {"sinif": "KARAR", "kural": "okuma 1.6 tekrar", "kaynak": ["okuma"],
         "eski": "baktı baktı", "yeni": "baktı", "neden": "Yakın tekrar."}
    assert not S.otomatige_uygun(d)
    monkeypatch.setattr(S, "OTOMATIK", {"okuma 1.6"})
    assert S.otomatige_uygun(d)
    assert not S.otomatige_uygun(dict(d, kural="okuma 1.1 noktalı virgül"))
    assert not S.otomatige_uygun(dict(d, neden="Ritim bilinçli olabilir."))
    assert not S.otomatige_uygun(dict(d, kural="okuma 1.6 tekrar + sadakat A düşmüş zarf"))
    assert not S.otomatige_uygun(dict(d, kaynak=["okuma", "sadakat"]))
    assert not S.otomatige_uygun(dict(d, sinif="SABLON"))
    assert not S.otomatige_uygun(dict(d, kural="üslup"))  # ailesiz madde otomatik degil


def test_inceleme_on_isaret_yok():
    d = {"p": 6, "sinif": "KARAR", "kural": "okuma 1.1 noktalı virgül zinciri", "kaynak": ["okuma"],
         "eski": "a; b", "yeni": "a. B", "neden": "Üslup bulgusu."}
    metin = S.inceleme_yaz(63, [dict(d, kural="okuma 1.6 tekrar", otomatik=True)], [d], [], kuru=False)
    assert "Ön:" not in metin and "[x] kabul" not in metin
    assert "okuma 1.6 tekrar (okuma) · otomatik" in metin
    assert [x["kabul"] for x in S.inceleme_oku(metin)] == [False]


def test_istatistik_bolum_yenilenir_ve_ozet(tmp_path):
    yol = tmp_path / "ist.tsv"
    sec = [{"k": 1, "kural": "okuma 1.1 x + 1.6 y", "sinif": "KARAR", "on": True,
            "kabul": True, "ret": False},
           {"k": 2, "kural": "okuma 1.1 x", "sinif": "KARAR", "on": True,
            "kabul": False, "ret": True}]
    assert S.istatistik_kaydet(yol, 63, sec) == 3
    S.istatistik_kaydet(yol, 63, sec)  # ikinci kez: cift sayilmaz
    S.istatistik_kaydet(yol, 64, sec[:1])
    satir = yol.read_text(encoding="utf-8").splitlines()
    assert len(satir) == 1 + 3 + 2
    ozet = S.istatistik_ozeti(yol)
    s11 = next(x for x in ozet.splitlines() if x.startswith("okuma 1.1"))
    assert s11.split()[2:5] == ["2", "1", "0"]  # kabul ret bos
    assert "ön-işaretli" not in s11  # on-isaret 7 Kas'ta kalkti


def test_okuma_girdisine_o_bulgulari(tmp_path, monkeypatch):
    import types
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    (bolumler / "0063.md").write_text(BOLUM, encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bolumler)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "yok.md")
    monkeypatch.setattr(S, "istem", lambda ad: "ISTEM")
    sahte = types.SimpleNamespace(bulgular=lambda no: [(44, "…o dalgın hâl…")])
    monkeypatch.setitem(sys.modules, "o_denetle", sahte)
    b = S.Bolum(63, 6000)
    b.klasor.mkdir(parents=True)
    girdi = b.okuma()[0][0].read_text(encoding="utf-8")
    assert "<o_bulgulari>" in girdi and "hizalama ¶44: …o dalgın hâl…" in girdi
    assert girdi.index("<o_bulgulari>") < girdi.index("<bolum>")
    sahte.bulgular = lambda no: []
    assert "<o_bulgulari>" not in b.okuma()[0][0].read_text(encoding="utf-8")


def test_null_eski_yeni_cokertmez():
    # 66: SABLON maddesi "yeni": null ile geldi, inceleme_yaz cokuyordu.
    metin = "Klein hayranlık ve şaşkınlıkla defalarca iç çekti. Sonra güldü."
    duz = [{"p": 15, "sinif": "SABLON", "kaynak": ["sadakat"], "kural": "sadakat Ş şablon öbeği kaynakta yok",
            "eski": "hayranlık ve şaşkınlıkla defalarca iç çekti", "yeni": None, "neden": "şablon"},
           {"p": 16, "sinif": "KESIN", "kaynak": ["okuma"], "kural": "okuma 1.6 tekrar",
            "eski": None, "yeni": "x", "neden": ""}]
    yeni, uygulanan, karar = S.uygula(metin, duz)
    assert yeni == metin and not uygulanan and len(karar) == 2
    assert karar[0]["yeni"] == karar[0]["eski"] and karar[1]["eski"] == ""
    inc = S.inceleme_yaz(66, uygulanan, karar, [], kuru=False)
    assert "✓ hayranlık ve şaşkınlıkla defalarca iç çekti" in inc
    assert S.bozuk_oneri(None, None) == "öneri metni değiştirmiyor"
    # Kabul edilse bile metne dokunmaz.
    sec = [s for s in S.inceleme_oku(inc) if s["sinif"] == "SABLON"][0]
    assert sec["eski"] == sec["yeni"]



def test_bolum_listesi_aralik_ve_liste():
    assert S.bolum_listesi("61") == [61]
    assert S.bolum_listesi("61-63") == [61, 62, 63]
    assert S.bolum_listesi("61, 63,70-72,61") == [61, 63, 70, 71, 72]
    for bozuk in ("72-70", "6x", "61-"):
        try:
            S.bolum_listesi(bozuk)
        except ValueError:
            continue
        raise AssertionError(bozuk)


def test_donem_ailesi():
    assert S.aileler("dönem D.1 detay") == {"dönem D.1"}
    assert S.aileler("dönem D.2 falan + okuma 1.6 tekrar") == {"dönem D.2", "okuma 1.6"}
    # Donem bulgusu otomatik uygulanmaz (kaynak okuma degil).
    d = {"sinif": "KARAR", "kural": "dönem D.1 detay", "kaynak": ["donem"],
         "eski": "detaylı", "yeni": "teferruatlı", "neden": "çağdaş"}
    assert not S.otomatige_uygun(dict(d))


def test_buyuk_kesin_karara_duser():
    metin = "Ali geldi; kapıyı açtı. Alger duvarı izlerken bakışları dümene kaydı."
    d = [{"p": 1, "sinif": "KESIN", "eski": "geldi; kapıyı", "yeni": "geldi. Kapıyı"},
         {"p": 2, "sinif": "KESIN", "eski": "Alger duvarı izlerken bakışları dümene kaydı.",
          "yeni": "Alger gediği dikkatle süzdükten sonra başını çevirip dümene baktı."}]
    yeni, uyg, karar = S.uygula(metin, d)
    assert [x["p"] for x in uyg] == [1] and [x["p"] for x in karar] == [2]
    assert "büyük değişiklik" in karar[0]["neden"]
    yeni, uyg, karar = S.uygula(metin, d, kesin_yok=True)
    assert not uyg and yeni == metin and "--kesin-yok" in karar[0]["neden"]


def test_kelime_farki():
    f = S.kelime_farki("bununla tamamen çelişen bir kaçış içgüdüsü onu hiçbir şey yaşanmamış gibi davranmaya zorluyordu",
                       "bununla tamamen çelişen, başını kuma gömüp hiçbir şey yaşanmamış gibi davranma düşüncesi de vardı")
    assert "[-" in f and "{+" in f and "hiçbir şey yaşanmamış gibi" in f


def test_katmanlar_ve_toplu_ret():
    karar = [
        {"p": 1, "sinif": "KARAR", "kural": "sadakat A düşmüş ayrıntı", "kaynak": ["sadakat"],
         "eski": "Kapı açıldı ve içeri girdi.", "yeni": "Kapı gıcırdayarak açıldı ve o yavaşça içeri girdi.", "neden": "ZH 吱呀"},
        {"p": 2, "sinif": "KARAR", "kural": "sadakat B eklenmiş duraksama", "kaynak": ["sadakat"],
         "eski": "Üzgünüm...", "yeni": "Üzgünüm.", "neden": "ZH 很抱歉"},
        {"p": 3, "sinif": "KARAR", "kural": "sadakat A terim kayması", "kaynak": ["sadakat"],
         "eski": "el yazması", "yeni": "not defteri", "neden": "ZH 笔记 — sözlüğe bakılmalı"},
        {"p": 4, "sinif": "KARAR", "kural": "okuma 1.1 noktalı virgül", "kaynak": ["okuma"],
         "eski": "geldi; kapıyı açtı", "yeni": "geldi. Kapıyı açtı", "neden": "zincir"},
    ]
    inc = S.inceleme_katmanla(S.inceleme_yaz(7, [], karar, [], kuru=False))
    assert S.inceleme_katmanla(inc) == inc  # tekrar uygulanabilir
    sira = [b.split("\n", 1)[0] for b in inc.split("\n## ")]
    assert any(s.startswith("1. Anlam") for s in sira) and any(s.startswith("4. Düşük") for s in sira)
    k3 = "### " + next(b for b in inc.split("\n### ") if b.startswith("K3 "))
    assert S.madde_katmani(k3) == "terim"
    # Toplu ret: dusuk katmanda isaretsiz madde ret sayilir, isaretli olan korunur.
    inc2 = inc.replace(S.TOPLU_RET, S.TOPLU_RET.replace("[ ]", "[x]"))
    sec = {s["k"]: s for s in S.inceleme_oku(inc2)}
    dusuk = [s for s in sec.values() if s["kural"].startswith("sadakat B")]
    assert dusuk and all(s["ret"] for s in dusuk)
    # Toplu ret isaretlenir: elle verilmemis ret deftere (donem reddi kurali) gitmez.
    assert all(s.get("toplu") for s in dusuk)
    assert not any(s["ret"] for s in sec.values() if not s["kural"].startswith("sadakat B"))


# ------------------------------------------------------------------ 7 Kas: eklenmis sus, geri al

def test_eklenen_sus_dort_katmana_iner():
    assert S.eklenen_sus("Odanın köhne bir havası vardı.", "Odanın bir havası vardı.") == "köhne"
    assert S.eklenen_sus("marazî bir merak", "bir merak") == "marazi"  # sapkasiz
    assert S.eklenen_sus("son derece önemli", "önemli") == "son derece"
    assert S.eklenen_sus("hiçbir şey", "şey") is None  # kisa kok tam sozcuk
    assert S.eklenen_sus("kalıcı psikolojik sorunlar yaşamadan gayet iyi", "iyi") is None  # cok sozcuk
    blok = ("### K1 · ¶4 · KARAR · sadakat A eklenmiş sıfat\n✗ Odanın köhne bir havası vardı.\n"
            "✓ Odanın bir havası vardı.\nNeden: ZH 房间\nKaynak: sadakat\n[ ] kabul   [ ] ret   [ ] hep")
    assert S.madde_katmani(blok) == "dusuk"
    assert S.madde_katmani(blok.replace("köhne ", "gıcırdayan ")) != "dusuk"
    assert S.madde_katmani(blok.replace("eklenmiş sıfat", "düşmüş sıfat")) != "dusuk"


def test_uygulananlar_geri_alinir_ve_istatistige_yazilir(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "MOTOR_IST", tmp_path / "motor.tsv")
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    (bolumler / "0060.md").write_text(BOLUM, encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bolumler)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "kararlar.md")
    monkeypatch.setattr(S, "ISTATISTIK", tmp_path / "ist.tsv")
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    uyg = [{"p": 1, "kural": "okuma 1.6 bir şekilde", "kaynak": ["okuma"], "otomatik": True,
            "eski": "geldi; kapıyı", "yeni": "geldi. Kapıyı"},
           {"p": 2, "kural": "okuma 1.1 noktalı virgül", "kaynak": ["okuma"],
            "eski": "Ali", "yeni": "Ahmet"}]
    metin = S.inceleme_yaz(60, uyg, [], [], kuru=False)
    u = S.uygulanan_oku(metin)
    assert [(x["i"], x["otomatik"], x["geri"]) for x in u] == [(1, True, False), (2, False, False)]
    metin = S.geri_yaz(metin, 1, True)
    assert [x["geri"] for x in S.uygulanan_oku(metin)] == [True, False]
    assert S.geri_yaz(S.geri_yaz(metin, 1, False), 1, True) == metin
    (b.klasor / "5_inceleme.md").write_text(metin, encoding="utf-8")
    bolum = BOLUM.replace("geldi; kapıyı", "geldi. Kapıyı")  # hat yazmis
    (bolumler / "0060.md").write_text(bolum, encoding="utf-8")

    sonuc = b.kararlari_isle(kuru=False)
    assert "1 uygulanan geri alindi" in sonuc
    assert (bolumler / "0060.md").read_text(encoding="utf-8") == BOLUM
    ist = (tmp_path / "ist.tsv").read_text(encoding="utf-8")
    assert "60\tO1\tokuma 1.6\t0\tret" in ist and "1.1" not in ist  # kesinler sayilmaz
    assert "geri alinamayan" not in b.kararlari_isle(kuru=False)  # ikinci kez: sessiz


def test_defter_ozeti_kisaltir():
    ham = "\n".join([
        "# Karar defteri", "",
        "- ret · dönem D.1 monoton — örnek: «monoton bir sesle» → «yeknesak bir sesle» (12. bölüm ¶74)",
        "- ret · dönem D.1 monoton — örnek: «monoton bir sesle» → «yeknesak bir sesle» (12. bölüm ¶74)",
        "- kabul · okuma 1.6 tekrar — örnek: «uzun bir cümle burada» → «kısa» (5. bölüm ¶1)",
        "- kabul · okuma 1.6 başka — örnek: «a b» → «a» (6. bölüm ¶2)",
        "- kabul · sadakat A anlam kayması — örnek: «x» → «y» (7. bölüm ¶3)",
        "- kabul · dönem D.1 detay — örnek: «detaylı» → «teferruatlı» (8. bölüm ¶4)",
        "- elle yazılmış bir satır",
    ])
    oz = S.defter_ozeti(ham)
    assert oz.count("yeknesak") == 1
    assert "okuma 1.6 · 2 · okuma 1.6 başka: «a b» → «a»" in oz
    assert "sadakat A · 1 · tek tek" in oz and "«x»" not in oz
    assert "detaylı → teferruatlı" in oz
    assert "- elle yazılmış bir satır" in oz


def test_ayni_degisiklik_tek_soru_ve_bos_izleyen_onderi_izler():
    karar = [{"p": 21, "sinif": "KARAR", "kural": "sadakat C terim kayması", "kaynak": ["sadakat"],
              "eski": "Elinde el yazması vardı.", "yeni": "Elinde günlük vardı.", "neden": "ZH 笔记"},
             {"p": 23, "sinif": "KARAR", "kural": "sadakat C terim kayması", "kaynak": ["sadakat"],
              "eski": "El yazmasını açtı.", "yeni": "Günlüğü açtı.", "neden": "ZH 笔记"},
             {"p": 25, "sinif": "KARAR", "kural": "okuma 1.6 yakın tekrar", "kaynak": ["okuma"],
              "eski": "Kapıyı yavaşça kapattı.", "yeni": "Kapıyı kapattı.", "neden": "tekrar"}]
    md = S.inceleme_katmanla(S.inceleme_yaz(9, [], karar, [], kuru=False))
    assert "Grup: K1 ile aynı değişiklik" in md and "Aynı değişiklik: K2" in md
    assert md.count("Grup: ") == 1  # baska aile, baska degisiklik: gruplanmaz
    import inceleme_sunucu as I
    yeni = I.madde_yaz(md, 1, kabul=True, ret=False, hep=True, yeni=None)
    sec = {s["k"]: s for s in S.inceleme_oku(yeni)}
    assert sec[2]["kabul"] and not sec[2]["hep"] and not (sec[3]["kabul"] or sec[3]["ret"])
    # Elle farkli isaretlenen izleyen kendi kararini korur.
    yeni = I.madde_yaz(yeni, 2, kabul=False, ret=True, hep=False, yeni=None)
    sec = {s["k"]: s for s in S.inceleme_oku(yeni)}
    assert sec[1]["kabul"] and sec[2]["ret"]


def test_degisim_imzasi():
    assert S.degisim_imzasi("el yazması vardı", "günlük vardı") == S.degisim_imzasi("El yazmasını açtı", "Günlüğü açtı")
    assert S.degisim_imzasi("aynı", "aynı") is None
    assert S.degisim_imzasi("bu Yolun", "bu Yol'un") != S.degisim_imzasi("Ayin İlminin", "Ayin İlmi'nin")


def _sahte_agy(tmp_path, monkeypatch):
    """stdin'i okuyup 'CEVAP:' + ilk satir basan sahte agy; argumanlari dosyaya yazar."""
    betik = tmp_path / "agy"
    # -p='... <dosya> ...': istemdeki yolu bulup dosyanin ilk satirini basar.
    betik.write_text("#!/bin/sh\necho \"$@\" > \"$(dirname \"$0\")/args\"\n"
                     "for a; do f=\"$a\"; done\n"
                     "f=${f#-p=}; f=${f%% dosyasını*}\n"
                     "printf 'CEVAP: '; head -n1 \"$f\"\n", encoding="utf-8")
    betik.chmod(0o755)
    monkeypatch.setenv("LOTM_AGY", f"{betik} --output-format text --disable-slash-commands --mode plan")
    return tmp_path / "args"


def test_antigravity_yurut_stdin_ve_motor_etiketi(tmp_path, monkeypatch):
    args = _sahte_agy(tmp_path, monkeypatch)
    girdi, cikti = tmp_path / "2_sadakat_girdi_01.md", tmp_path / "2_sadakat_cikti_01.md"
    girdi.write_text("merhaba\n", encoding="utf-8")
    assert S.yurut(girdi, cikti, None, 30, None, "antigravity")
    assert cikti.read_text(encoding="utf-8").strip() == "CEVAP: merhaba"
    assert (tmp_path / "2_sadakat_cikti_01.md.motor").read_text().strip() == "antigravity"
    a = args.read_text()
    assert "--mode plan" in a and "--effort" not in a and "-p=" in a
    assert not (tmp_path / "2_sadakat_cikti_01.md.agy-girdi.md").exists()


def test_model_izi_icerik_ve_ayar_degisimini_izler(tmp_path, monkeypatch):
    def model(*args, **kw):
        return S.motorlar.Sonuc(True, "yanıt", motor="claude")

    monkeypatch.setattr(S.motorlar, "calistir", model)
    girdi, cikti = tmp_path / "girdi.md", tmp_path / "cikti.md"
    girdi.write_text("ilk girdi")
    assert S.yurut(girdi, cikti, "opus", 1)
    assert S.model_guncel(girdi, cikti, "claude", "opus")
    assert not S.model_guncel(girdi, cikti, "claude", "sonnet")
    girdi.write_text("başka girdi")
    os.utime(girdi, (1000, 1000))
    assert S.durum(girdi, cikti) == "ESKIMIS"
    monkeypatch.setattr(S.motorlar, "calistir", lambda *a, **kw: S.motorlar.Sonuc(False))
    assert not S.yurut(girdi, cikti, "sonnet", 1)
    assert cikti.read_text() == "yanıt" and S.durum(girdi, cikti) == "ESKIMIS"


def test_zincir_basarisiz_kosuyu_onbellekten_kullanmaz(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "RAPOR", tmp_path)
    b = S.Bolum(70, 6000)
    monkeypatch.setattr(b, "zincir_izi", lambda: {"girdi": [1]})
    cevaplar = iter([(1, "bulgu\n[bolum cikis=1]\n"), (2, "hata"), (0, "[bolum cikis=0]\n")])

    def calistir(*args, **kw):
        kod, metin = next(cevaplar)
        return S.subprocess.CompletedProcess([], kod, metin, "")

    monkeypatch.setattr(S.subprocess, "run", calistir)
    assert b.zincir_calistir(False)
    assert b.zincir_calistir(False)
    assert not b.zincir_calistir(True)
    assert "bulgu" in b.zincir.read_text()
    assert "hata" in (b.klasor / "zincir_hata.txt").read_text()
    assert b.zincir_calistir(False)
    assert "cikis=0" in b.zincir.read_text()


def test_bozuk_duzeltme_eski_farki_siler(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "RAPOR", tmp_path)
    b = S.Bolum(70, 6000)
    b.klasor.mkdir()
    fark = b.klasor / "3_duzeltme_fark.diff"
    fark.write_text("+ Eski düzeltme")
    (b.klasor / "3_duzeltme_cikti.md").write_text("---\nbozuk yarım çıktı")
    assert b.duzeltme_farki().startswith("HATA:")
    assert not fark.exists()


def test_antigravity_secim_ve_ikinci_motor(tmp_path, monkeypatch):
    _sahte_agy(tmp_path, monkeypatch)
    sahte_codex = tmp_path / "codex"
    sahte_codex.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    sahte_codex.chmod(0o755)
    monkeypatch.setenv("LOTM_CODEX", f"{sahte_codex} exec")
    assert S.motor_sec("sadakat", {"sadakat": "antigravity"}) == "antigravity"
    assert S.cikti_motoru(Path("2_sadakat_cikti_01.antigravity.md"), "codex") == "antigravity"
    monkeypatch.setenv("LOTM_MOTOR_SADAKAT2", "antigravity")
    assert S.ikinci_motor("codex") == "antigravity"
    monkeypatch.setenv("LOTM_AGY", str(tmp_path / "yok-boyle-komut"))
    assert S.motor_sec("sadakat", {"sadakat": "antigravity"}) == "claude"
    monkeypatch.setenv("LOTM_MOTOR_SADAKAT2", "codex")
    monkeypatch.setenv("LOTM_CODEX", str(tmp_path / "yok-codex"))
    assert S.ikinci_motor("antigravity") == "claude"


def test_kelimelere_ekle_cift_eklemez(tmp_path):
    yol = tmp_path / "words.md"
    yol.write_text("# XII. Frozen Lines\n", encoding="utf-8")
    terimler = [{"tr": "Kara Burç", "en": "Black Tower"}]
    assert S.kelimelere_ekle(yol, terimler, 60) == 1
    assert S.kelimelere_ekle(yol, terimler, 60) == 0
    assert yol.read_text(encoding="utf-8").count("**Kara Burç**") == 1


def test_kararlar_celiskili_ve_eski_esit_yeni(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "MOTOR_IST", tmp_path / "motor.tsv")
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    (bolumler / "0060.md").write_text(BOLUM, encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bolumler)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "kararlar.md")
    monkeypatch.setattr(S, "ISTATISTIK", tmp_path / "ist.tsv")
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    karar = [
        {"p": 1, "sinif": "KARAR", "kural": "okuma 1.1 x", "eski": "geldi; kapıyı",
         "yeni": "geldi. Kapıyı", "neden": "", "kaynak": ["okuma"]},
        {"p": 2, "sinif": "SABLON", "kural": "sadakat Ş", "eski": "Veli konuştu.",
         "yeni": "Veli konuştu.", "neden": "not", "kaynak": ["sadakat"]},
    ]
    md = S.inceleme_yaz(60, [], karar, [], kuru=False)
    md = md.replace("[ ] kabul   [ ] ret   [ ] hep", "[x] kabul   [x] ret   [x] hep", 1)
    md = md.replace("[ ] kabul   [ ] ret   [ ] hep", "[x] kabul   [ ] ret   [ ] hep", 1)
    (b.klasor / "5_inceleme.md").write_text(md, encoding="utf-8")
    sonuc = b.kararlari_isle(kuru=False)
    assert sonuc.startswith("HATA:") and "çelişkili (kabul+ret): K1" in sonuc
    assert not (b.klasor / S.KARARLAR_ISLENDI).exists()
    assert not S.ISTATISTIK.exists()
    assert (bolumler / "0060.md").read_text(encoding="utf-8") == BOLUM
    assert not (tmp_path / "kararlar.md").exists()


def test_istatistik_otomatik_satirlari_korur(tmp_path, monkeypatch):
    rapor = tmp_path / "sonra"
    ist = tmp_path / "ist.tsv"
    (rapor / "Ch_60").mkdir(parents=True)
    monkeypatch.setattr(S, "RAPOR", rapor)
    monkeypatch.setattr(S, "ISTATISTIK", ist)
    monkeypatch.setattr(S, "MOTOR_IST", tmp_path / "motor.tsv")
    uyg = [{"p": 1, "kural": "okuma 1.6 tekrar", "kaynak": ["okuma"], "otomatik": True,
            "eski": "a", "yeni": "b"}]
    md = S.inceleme_yaz(60, uyg, [], [], kuru=False)
    (rapor / "Ch_60" / "5_inceleme.md").write_text(md, encoding="utf-8")
    assert S.main(["60", "--istatistik"]) == 0
    assert "60\tO1\tokuma 1.6\t0\tkabul" in ist.read_text(encoding="utf-8")


def test_birlestir_duzeltme_ikinci_basliktan_keser_ve_json_tip_kontrolu(tmp_path, monkeypatch):
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    (bolumler / "0060.md").write_text(BOLUM, encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bolumler)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "SABLONLAR", tmp_path / "yok")
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "yok.md")
    monkeypatch.setattr(S, "istem", lambda ad: "ISTEM")
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    duz_cikti = (
        "**(1) Düzeltilmiş bölüm**\n\n```markdown\n---\nlayout: post\n---\n\n"
        "Listede (2) numaralı madde vardı.\n```\n\n"
        "**(2) Değişiklik dökümü**\n- ¶1 degisiklik\n"
    )
    (b.klasor / "3_duzeltme_cikti.md").write_text(duz_cikti, encoding="utf-8")
    girdi, _ = b.birlestir([])[0]
    metin = girdi.read_text(encoding="utf-8")
    dokum = metin.split("<duzeltme_dokum>\n", 1)[1].split("\n</duzeltme_dokum>", 1)[0]
    assert "Listede (2)" not in dokum and "¶1 degisiklik" in dokum
    # JSON nesne degilse (ornegin liste) cokmek yerine HATA doner.
    (b.klasor / "5_birlestir_cikti.md").write_text("[1, 2, 3]", encoding="utf-8")
    assert b.son_adim(kuru=True).startswith("HATA:")
    (b.klasor / "5_birlestir_cikti.md").write_text('{"bilgi": []}', encoding="utf-8")
    assert b.son_adim(kuru=False).startswith("HATA:")
    (b.klasor / "5_birlestir_cikti.md").write_text(
        '{"duzeltmeler":[{"eski":"A","eski":"B"}],"bilgi":[]}', encoding="utf-8")
    assert "yinelenen JSON alanı" in b.son_adim(kuru=False)
    assert not (b.klasor / S.UYGULANDI).exists()
    assert not (b.klasor / "5_inceleme.md").exists()
    assert b.dosya.read_text(encoding="utf-8") == BOLUM


def test_eskimis_gecis_varken_birlestir_kurulmaz(tmp_path, monkeypatch):
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    (bolumler / "0060.md").write_text(BOLUM, encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bolumler)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "SABLONLAR", tmp_path / "yok")
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "yok.md")
    monkeypatch.setattr(S, "istem", lambda ad: "ISTEM")
    monkeypatch.setattr(S.Bolum, "zincir_calistir", lambda self, zorla: None)
    monkeypatch.setattr(S.Bolum, "sadakat", lambda self, okumalar: ([(self.klasor / "2_sadakat_girdi_01.md",
                                                            self.klasor / "2_sadakat_cikti_01.md")], None))
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    # Tum ciktilar var ama 1_okuma_cikti.md ESKIMIS (girdiden eski)
    for ad in ("1_okuma_cikti.md", "2_sadakat_cikti_01.md", "3_duzeltme_cikti.md", "4_triyaj_cikti.md"):
        p = b.klasor / ad
        p.write_text("eski cikti", encoding="utf-8")
        eski = time.time() - 200
        os.utime(p, (eski, eski))
    (b.klasor / "2_sadakat_girdi_01.md").write_text("g", encoding="utf-8")
    assert S.main(["60", "--donem-yok"]) == 0
    assert not (b.klasor / "5_birlestir_girdi.md").exists()


def test_ses_ayari_acik_kurallari():
    assert S.ses_ayari_acik(False, False, None, ortam=True)
    assert not S.ses_ayari_acik(False, False, None, ortam=False)
    assert not S.ses_ayari_acik(True, True, ["ses_ayari"], ortam=True)
    assert S.ses_ayari_acik(True, False, None, ortam=False)
    assert S.ses_ayari_acik(False, False, ["ses_ayari"], ortam=False)


def test_ses_ayari_birlestire_girer_ve_kendi_kendini_kapilar(tmp_path, monkeypatch):
    import ses_ayari as SA
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    sablonlar = tmp_path / "Schemas"
    sablonlar.mkdir()
    (bolumler / "0077.md").write_text(
        "---\ntitle: x\n---\n\nDurum kötüydü.\n\nBilgi eksikti.\n", encoding="utf-8")
    (sablonlar / "Ch_77.md").write_text("# 77\n", encoding="utf-8")
    monkeypatch.setattr(S, "BOLUMLER", bolumler)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "SABLONLAR", sablonlar)
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "yok.md")
    monkeypatch.setattr(S, "istem", lambda ad: "ISTEM")

    b = S.Bolum(77, 6000)
    b.klasor.mkdir(parents=True)
    # 1. Doruk istemi / tahsis yok -> 0 model cagrisi, ama taban 1c_ses_taban.md yazar.
    ciftler, not_ = b.ses_ayari()
    assert ciftler == [] and "taban:" in not_
    assert (b.klasor / "1c_ses_taban.md").exists()
    assert "Durum kötüydü." in (b.klasor / "1c_ses_taban.md").read_text(encoding="utf-8")

    # 2. Doruk girdisi varsa 1c_ses_doruk_girdi.md kurulur ve birlestir'e girer.
    sahte_istem = tmp_path / "doruk_istem.md"
    sahte_istem.write_text("DORUK ISTEM", encoding="utf-8")
    monkeypatch.setattr(SA, "ISTEM", sahte_istem)
    monkeypatch.setattr(SA, "doruk_girdisi", lambda no, sab: ("DORUK GIRDI METNI", "1 doruk, harcanabilir 2 sözcük"))
    ciftler, not_ = b.ses_ayari()
    assert len(ciftler) == 1 and ciftler[0][0].name == "1c_ses_doruk_girdi.md"
    ciftler[0][1].write_text('{"doruklar": [{"aralik": "¶1", "oneriler": []}]}', encoding="utf-8")

    girdi, _ = b.birlestir([])[0]
    birlestir_metin = girdi.read_text(encoding="utf-8")
    assert "<ses_ayari>" in birlestir_metin
    assert "Durum kötüydü." in birlestir_metin
    assert "Gotik doruk önerileri:" in birlestir_metin

    # 3. Ihtiyac yoksa (taban bos, doruk yok) eski dosyalar temizlenir ve <ses_ayari> eklenmez.
    monkeypatch.setattr(SA, "taban", lambda no, m, s, h: ([], "hedefe ulasildi"))
    monkeypatch.setattr(SA, "doruk_girdisi", lambda no, sab: (None, "bütçe zaten harcanmış"))
    ciftler, _ = b.ses_ayari()
    assert ciftler == []
    assert not (b.klasor / "1c_ses_taban.md").exists()
    assert not (b.klasor / "1c_ses_doruk_girdi.md").exists()
    girdi, _ = b.birlestir([])[0]
    assert "<ses_ayari>" not in girdi.read_text(encoding="utf-8")


def test_secili_okuyucular_sadakat_ve_birlestirmeye_gider(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "BOLUMLER", tmp_path)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "CIFT_OKUMA", False)
    monkeypatch.setattr(S, "istem", lambda ad: "ISTEM")
    monkeypatch.setattr(S.Bolum, "zincir_calistir", lambda self, zorla: None)
    _sahte_agy(tmp_path, monkeypatch)  # okuma2=antigravity agy'siz makinede codex'e duserdi
    (tmp_path / "0060.md").write_text(BOLUM, encoding="utf-8")
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    asil = b.klasor / "1_okuma_cikti.md"
    eski = b.klasor / "1_okuma_cikti.codex.md"
    secili = b.klasor / "1_okuma_cikti.antigravity.md"
    for yol, metin in [(asil, "ASIL_OKUYUCU"), (eski, "ESKI_IKINCI_OKUYUCU"),
                       (b.klasor / "3_duzeltme_cikti.md", "düzeltme"),
                       (b.klasor / "4_triyaj_cikti.md", "triyaj")]:
        yol.write_text(metin, encoding="utf-8")
    monkeypatch.setattr(S.Bolum, "okuma", lambda self: [(self.klasor / "1_okuma_girdi.md", asil)])
    for ad, sira in [("duzeltme", 3), ("triyaj", 4)]:
        monkeypatch.setattr(S.Bolum, ad, lambda self, ad=ad, sira=sira: [
            (self.klasor / f"{sira}_{ad}_girdi.md", self.klasor / f"{sira}_{ad}_cikti.md")
        ])
    monkeypatch.setattr(S.Bolum, "duzeltme_farki", lambda self: "")
    sadakat_okumalari = []
    monkeypatch.setattr(S.Bolum, "sadakat", lambda self, yollar: ([], sadakat_okumalari.append(yollar)))
    girdi = b.klasor / "5_birlestir_girdi.md"
    temel = ["60", "--donem-yok", "--ses-ayari-yok", "--koku-yok"]
    cift = ["--cift-okuma", "--motor", "okuma=claude", "--motor", "okuma2=antigravity"]

    assert S.main(temel + cift) == 0
    assert sadakat_okumalari[-1] == [asil]
    assert not girdi.exists()

    secili.write_text("SECILI_IKINCI_OKUYUCU", encoding="utf-8")
    assert S.main(temel + cift) == 0
    assert sadakat_okumalari[-1] == [asil, secili]
    metin = girdi.read_text(encoding="utf-8")
    assert "SECILI_IKINCI_OKUYUCU" in metin and "ESKI_IKINCI_OKUYUCU" not in metin

    assert S.main(temel) == 0
    assert sadakat_okumalari[-1] == [asil]
    metin = girdi.read_text(encoding="utf-8")
    assert "ASIL_OKUYUCU" in metin and "IKINCI_OKUYUCU" not in metin
    assert eski.exists() and secili.exists()


def test_kuru_isaretli_incelemeye_onizleme_yazar(tmp_path, monkeypatch):
    import json

    monkeypatch.setattr(S, "BOLUMLER", tmp_path)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "rapor")
    monkeypatch.setattr(S, "KESIN_YOK", False)
    monkeypatch.setattr(S.Bolum, "yayimlandi", lambda self: False)
    monkeypatch.setattr(S.Bolum, "yeni_terimler", lambda self: [{"tr": "Burç", "en": "Tower"}])
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    b.dosya.write_text(BOLUM)
    (b.klasor / "3_duzeltme_cikti.md").write_text(BOLUM.replace("geldi;", "geldi."))
    (b.klasor / "5_birlestir_cikti.md").write_text(json.dumps({"duzeltmeler": [
        {"sinif": "KESIN", "eski": "geldi;", "yeni": "geldi.", "p": 1, "kaynak": ["duzeltme"]},
        {"sinif": "KARAR", "eski": "Veli konuştu.", "yeni": "Veli sustu.", "p": 2},
    ], "bilgi": []}))
    dosyalar = [b.klasor / ad for ad in ("5_inceleme.md", S.UYGULANDI, S.KARARLAR_ISLENDI)]
    for yol in dosyalar:
        yol.write_text("canlı [x]")
    once = {yol: yol.read_bytes() for yol in [b.dosya, *dosyalar]}

    assert S.main(["60", "--kuru"]) == 0
    metin = (b.klasor / S.INCELEME_ONIZLEME).read_text()
    assert "Simüle edilen otomatik düzenlemeler (1)" in metin
    assert "Burç ← Tower" in metin and "Veli sustu." in metin
    assert "[ ]" not in metin and "[x]" not in metin
    assert {yol: yol.read_bytes() for yol in once} == once


def test_kuru_canli_incelemeyi_degistiren_bayraklari_reddeder():
    import pytest

    with pytest.raises(SystemExit) as hata:
        S.main(["60", "--kuru", "--inceleme-yenile"])
    assert hata.value.code == 2


def test_sonra_kararlar_editor_kaydi_varsa_isaretleri_korur(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(S, "BOLUMLER", tmp_path)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "rapor")
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)
    b.dosya.write_text(BOLUM)
    karar = {"sinif": "KARAR", "eski": "geldi; kapıyı", "yeni": "geldi. Kapıyı", "p": 1}
    canli = b.klasor / "5_inceleme.md"
    metin = S.inceleme_yaz(60, [], [karar], [], kuru=False).replace("[ ] kabul", "[x] kabul")
    canli.write_text(metin)
    isaretler = [b.klasor / ad for ad in (S.UYGULANDI, S.KARARLAR_ISLENDI)]
    for yol in isaretler:
        yol.write_bytes(b"canli")

    def editor(_):
        b.dosya.write_text(BOLUM + "\nEditör kaydı.")
        return []

    monkeypatch.setattr(S, "otomatik_secimler", editor)
    assert S.main(["60", "--kararlar"]) == 1
    assert "0060.md" in capsys.readouterr().out
    assert b.dosya.read_text() == BOLUM + "\nEditör kaydı."
    assert canli.read_text() == metin
    assert all(yol.read_bytes() == b"canli" for yol in isaretler)
    assert not (tmp_path / "yedek").exists()


def test_cift_okuyucu_etiket_ornegi_gercek_motorlari_gosterir(tmp_path, monkeypatch):
    """Istemdeki ornek etiketler o kosunun motorlari olmali: Astra 184'te sabit ornegi kopyalamisti."""
    monkeypatch.setattr(S, "BOLUMLER", tmp_path)
    monkeypatch.setattr(S, "RAPOR", tmp_path / "sonra")
    monkeypatch.setattr(S, "SABLONLAR", tmp_path / "yok")
    monkeypatch.setattr(S, "KARARLAR", tmp_path / "yok.md")
    monkeypatch.setattr(S, "istem", lambda ad: "ISTEM")
    (tmp_path / "0060.md").write_text(BOLUM, encoding="utf-8")
    b = S.Bolum(60, 6000)
    b.klasor.mkdir(parents=True)

    def ciktilar(adlar):
        for ad in adlar:
            (b.klasor / ad).write_text("bulgu yok", encoding="utf-8")
        return [b.klasor / ad for ad in adlar]

    sadakat = ciktilar(["2_sadakat_cikti_01.codex.md", "2_sadakat_cikti_01.antigravity.md"])
    okuma = ciktilar(["1_okuma_cikti.claude.md", "1_okuma_cikti.codex.md"])
    girdi, _ = b.birlestir(sadakat, okuma)[0]
    metin = girdi.read_text(encoding="utf-8")
    assert '"sadakat_motor": ["antigravity", "codex"]' in metin
    assert '"okuma_motor": ["claude", "codex"]' in metin
