"""Varsayılan kabul: hangi madde sorulur, hangisi geri alınabilir biçimde uygulanır."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sonra as S  # noqa: E402
import varsayilan as V  # noqa: E402

METIN = ("Ali kapıyı yavaşça açtı ve içeri girdi.\n\nVeli masaya oturup uzun uzun düşündü.\n\n"
         "Ayşe pencereden dışarı baktı.\n\nZeynep mektubu okudu.\n")


def madde(eski, yeni, kural="sadakat Ş sözcük kayması", neden="ZH başka diyor.", **ek):
    return dict({"p": 1, "sinif": "KARAR", "kaynak": ["sadakat"], "kural": kural,
                 "eski": eski, "yeni": yeni, "neden": neden}, **ek)


def test_cakisan_ve_bozuk_maddeler_hedef_sifirken_de_sorulur():
    d = [madde("kapıyı yavaşça açtı", "kapıyı usulca açtı"), madde("yavaşça açtı ve", "ağır ağır açtı ve"),
         madde("dışarı baktı", "sokağa baktı"), madde("metinde yok", "olmayan"),
         madde("mektubu okudu", "mektubu okudu")]
    assert V.sec(METIN, d, 0) == [2]


def test_gotik_sozcuk_ya_da_ikileme_eksilten_madde_hep_sorulur():
    metin = "Marazî bir ışık vardı.\n\nXio aval aval baktı.\n\nKapı kapandı.\n"
    d = [madde("Marazî bir ışık", "Soluk bir ışık"), madde("aval aval baktı", "şaşkın şaşkın baktı"),
         madde("Kapı kapandı", "Kapı örtüldü")]
    assert V.sec(metin, d, 0) == [2]
    assert not V.imge_kaybi("Marazî bir ışık", "Marazî, soluk bir ışık")
    # «alacalı» yalnız Tarot masasında korunur.
    assert V.imge_kaybi("alacalı uzun tunç masanın", "rengi atmış uzun tunç masanın")
    assert not V.imge_kaybi("sönük ve alacalı", "sönük ve benekli")


def test_yalniz_paragraf_bolen_madde_uygulanabilir():
    d = [madde("kapıyı yavaşça açtı ", "kapıyı yavaşça açtı\n\n", kural="düzeltme §2.2a")]
    assert V.sec(METIN, d, 0) == [0]


def test_kesin_ve_sablon_maddesiyle_cakisma_da_sorulur():
    for sinif in ("KESIN", "SABLON"):
        d = [madde("dışarı baktı", "sokağa baktı"), madde("pencereden dışarı", "camdan dışarı", sinif=sinif)]
        assert V.sec(METIN, d, 0) == []


def test_hedef_en_riskliyle_dolar_ve_hep_sorulan_hedefi_asar():
    d = [madde("dışarı baktı", "sokağa baktı"), madde("uzun uzun düşündü", "düşündü"),
         madde("mektubu okudu", "mektuba baktı", kural="triyaj terim geçişi")]
    assert V.sec(METIN, d, 0) == [0]        # silme (3+1) ve triyaj eşiği geçer
    assert V.sec(METIN, d, 3) == []


def test_itiraz_one_alir_ama_notr_ek_almaz():
    assert V.itiraz("Tekrar var — şablon E bu sözü açıkça istiyor")
    assert not V.itiraz("Tekrar var — şablonun hazır cümlesi de böyle")
    assert not V.itiraz("Tekrar var — codex önerisi: «ama dışarı baktı»")
    assert not V.itiraz("Çincede ama var.")
    a = madde("dışarı baktı", "sokağa baktı")
    assert V.risk(dict(a, neden="x — yeni metin ayrıntıyı düşürüyor")) == V.risk(a) + 3


def test_ayni_degisiklik_birlikte_sorulur():
    metin = "Eski kapı açıldı.\n\nEski kapı kapandı sonra.\n\nEski kapı durdu.\n"
    d = [madde("Eski kapı açıldı", "Köhne kapı açıldı"), madde("Eski kapı kapandı", "Köhne kapı kapandı"),
         madde("kapandı sonra", "kapandı ardından", kural="okuma 1.9 kayan sözcük")]
    assert V.sec(metin, d, 0) == []


def test_uygulanan_bekleyenin_yerini_belirsizlestirmez():
    metin = "Ali baktı.\n\nVeli gördü.\n"
    d = [madde("Veli gördü", "Ali baktı"), madde("Ali baktı", "Ali süzdü", kural="triyaj sözcük")]
    assert V.sec(metin, d, 0) == []


@pytest.fixture
def bolum(tmp_path, monkeypatch):
    klasor = tmp_path / "_chapters"
    klasor.mkdir()
    (klasor / "0149.md").write_text("---\ntitle: x\n---\n\n" + METIN, encoding="utf-8")
    for ad, yol in (("BOLUMLER", klasor), ("RAPOR", tmp_path / "sonra"), ("KARARLAR", tmp_path / "k.md"),
                    ("ISTATISTIK", tmp_path / "i.tsv"), ("MOTOR_IST", tmp_path / "m.tsv")):
        monkeypatch.setattr(S, ad, yol)
    monkeypatch.setenv("LOTM_YEDEK", str(tmp_path / "yedek"))
    b = S.Bolum(149, 6000)
    b.klasor.mkdir(parents=True)
    veri = {"duzeltmeler": [madde("Ayşe pencereden dışarı baktı.", "Ayşe camdan sokağı süzdü."),
                            madde("mektubu okudu", "mektuba baktı", kural="triyaj terim geçişi")], "bilgi": []}
    (b.klasor / "5_birlestir_cikti.md").write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(S.Bolum, "yayimlandi", lambda self: False)
    monkeypatch.setattr(S.Bolum, "yeni_terimler", lambda self: [])
    return b


def test_son_adim_kapaliyken_her_sey_sorulur(bolum):
    once = bolum.dosya.read_text(encoding="utf-8")
    bolum.son_adim(False, soru_hedefi=0)
    assert bolum.dosya.read_text(encoding="utf-8") == once
    assert len(S.inceleme_oku((bolum.klasor / "5_inceleme.md").read_text(encoding="utf-8"))) == 2


def test_son_adim_uygular_geri_alinir_istatistige_girmez(bolum):
    once = bolum.dosya.read_text(encoding="utf-8")
    assert "1 varsayılan kabul" in bolum.son_adim(False, soru_hedefi=1)
    assert "Ayşe camdan sokağı süzdü." in bolum.dosya.read_text(encoding="utf-8")  # boyut sınırı aranmaz
    yol = bolum.klasor / "5_inceleme.md"
    metin = yol.read_text(encoding="utf-8")
    u, = S.uygulanan_oku(metin)
    assert u["varsayilan"] and not u["otomatik"] and u["geri"] is False
    assert S.otomatik_secimler(metin) == []
    assert "düzeltmeler var" in bolum.yeniden_dagitma_engeli()
    yol.write_text(S.geri_yaz(metin, 1, True), encoding="utf-8")
    assert "geri alindi" in bolum.kararlari_isle(kuru=False)
    assert bolum.dosya.read_text(encoding="utf-8") == once
    assert bolum.yeniden_dagitma_engeli() == "kararlar zaten işlenmiş"


def test_kesin_yok_varsayilani_da_kapatir(bolum):
    once = bolum.dosya.read_text(encoding="utf-8")
    bolum.son_adim(False, True, soru_hedefi=1)
    assert bolum.dosya.read_text(encoding="utf-8") == once


def test_isaretli_inceleme_yeniden_dagitilmaz(bolum):
    bolum.son_adim(False, soru_hedefi=0)
    assert bolum.yeniden_dagitma_engeli() is None
    yol = bolum.klasor / "5_inceleme.md"
    yol.write_text(yol.read_text(encoding="utf-8").replace("[ ] ret", "[x] ret", 1), encoding="utf-8")
    assert "işaretli" in bolum.yeniden_dagitma_engeli()


def test_zaten_yapilmis_degisiklik_sorulmaz(bolum):
    metin = bolum.dosya.read_text(encoding="utf-8")
    bolum.dosya.write_text(metin.replace("mektubu okudu", "mektuba baktı"), encoding="utf-8")
    bolum.son_adim(False, soru_hedefi=1)
    metin = (bolum.klasor / "5_inceleme.md").read_text(encoding="utf-8")
    assert "metinde zaten yapılmış" in metin
    assert all(s["yeni"] != "mektuba baktı" for s in S.inceleme_oku(metin))


def test_yalniz_noktali_virgul_degisikligi_sorulmaz():
    metin = "Ali, Veli ve Can geriledi, yüzleri soldu.\n\nAyşe baktı, güldü.\n"
    d = [madde("geriledi, yüzleri", "geriledi; yüzleri", kural="okuma 1.1", kaynak=["okuma"]),
         madde("baktı, güldü", "baktı, gülümsedi")]
    assert V.sec(metin, d, 16) == [0]
    assert not V.yalniz_noktali_virgul("geldi; gitti", "geldi, gitti")
    assert not V.yalniz_noktali_virgul("geldi, gitti", "geldi; güldü")


def test_ses_ayari_maddesi_hep_sorulur():
    d = [madde("dışarı baktı", "harice baktı", kural="gotik doruk ¶3", kaynak=["ses_ayari"]),
         madde("mektubu okudu", "mektubu baştan okudu", kaynak=["okuma", "ses_ayari"]),
         madde("masaya oturup", "masaya çöküp")]
    assert V.sec(METIN, d, 0) == [2]
