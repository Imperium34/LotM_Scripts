# -*- coding: utf-8 -*-
"""
lotm.Terim -- arama_adi (Turkce) ile en_arama_adi (Ingilizce) ayrimi.

Sozlukteki uc arama_adi kullanimi da Turkce: kapi_denetle bu terimlerin
ilk gecisini Ingilizce metinde "El Yazması", "gökkubbe", "şiraze"
arayarak bulmaya calisiyordu.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import lotm  # noqa: E402


def test_ingilizce_tarama_turkce_arama_adini_kullanmaz():
    t = lotm.Terim(tr="Antigonus Ailesinin El Yazması", en="Antigonus Family Notebook",
                   en_ham="Antigonus Family Notebook", arama_adi=["El Yazması"])
    adaylar = t.arama_adaylari()
    assert "Antigonus Family Notebook" in adaylar
    assert not any("Yazması" in a for a in adaylar)


def test_en_arama_adi_verilirse_o_kullanilir():
    t = lotm.Terim(tr="Yıldızlı Gökkubbe", en="Cosmos", en_ham="Cosmos",
                   en_arama_adi=["starry sky"])
    assert "starry sky" in t.arama_adaylari()
    assert "Cosmos" not in t.arama_adaylari()


def test_sozluk_arama_ingilizce_adi_ve_arama_adini_bulur():
    t = lotm.Terim(tr="Dimağ Beden", en="Heart and Mind Body",
                   en_arama_adi=["Body of Heart and Mind"])
    sozluk = lotm.Sozluk([t], veri={})
    assert sozluk.ara("body of HEART and mind") == [t]
    assert sozluk.ara("Heart and Mind Body") == [t]


def test_yml_iki_alani_ayri_okur(tmp_path):
    pytest.importorskip("yaml")
    yol = tmp_path / "sozluk.yml"
    yol.write_text(
        "- terim: Şirazesini Yitirmek\n"
        "  ingilizce: Losing Control\n"
        "  kategori: Kavramlar\n"
        "  arama_adi: [şiraze]\n"
        "  en_arama_adi: [lose control]\n",
        encoding="utf-8",
    )
    t, = lotm.sozluk_yukle(yol).terimler
    assert t.arama_adi == ["şiraze"]
    assert t.en_arama_adi == ["lose control"]


def test_tr_bicimleri_terimi_ve_arama_adini_birlestirir():
    t = lotm.Terim(tr="Ruhani Beden", arama_adi=["ruhani varlık", "ruhani beden"])
    # terimin kendisi her zaman ilk ve tek; harf farki ikinci kopya degil
    assert t.tr_bicimleri() == ["Ruhani Beden", "ruhani varlık"]


def test_iki_denetleyici_ayni_bicimleri_kullanir(monkeypatch):
    import ceviri_denetle as C
    import toplu_denetle as TD

    t = lotm.Terim(tr="Antigonus Ailesinin El Yazması", en="Antigonus Family Notebook",
                   kategori="Temel Kavramlar", arama_adi=["El Yazması"],
                   eski_karsiliklar=["defter"])
    monkeypatch.setattr(lotm, "sozluk_yukle", lambda *a, **k: lotm.Sozluk([t], veri={}))
    tek = C.sozlukten_adaylar("Antigonus Family Notebook", "tr")
    (_s, _t, toplu, _d, eski), = TD.sweep_terimleri("en", "tr")[0]
    assert tek == toplu == ["Antigonus Ailesinin El Yazması", "El Yazması", "defter"]
    assert eski == {"defter"}


def test_bolgesel_liste_ve_tek_kayit_yuklenir(tmp_path):
    pytest.importorskip("yaml")
    yol = tmp_path / "sozluk.yml"
    yol.write_text(
        "- terim: Denizci Yolu\n"
        "  ingilizce: Sailor Pathway\n"
        "  kategori: Aşkın Yolları\n"
        "  mertebeler:\n"
        "    - seviye: 9\n"
        "      isim: Denizci (Sailor)\n"
        "      cince: 水手\n"
        "      bolum_siniri: 6\n"
        "      bolgesel:\n"
        "        - kultur: Kadim İsim\n"
        "          isim: Deryakutlu (Keeper of the Seas)\n"
        "          cince: 海眷者\n"
        "        - kultur: Alternatif İsim\n"
        "          isim: Test Adı (Test Name)\n"
        "          cince: 测试名\n"
        "          bolum_siniri: 42\n"
        "          genis: true\n"
        "    - seviye: 8\n"
        "      isim: Hiddet Halkı (Folk of Rage)\n"
        "      cince: 暴怒之民\n"
        "      bolum_siniri: 65\n"
        "      bolgesel:\n"
        "        kultur: Kadim İsim\n"
        "        isim: Fırtına Muhafızı (Guardian of the Storm)\n"
        "        cince: 风暴守卫\n",
        encoding="utf-8",
    )
    sozluk = lotm.sozluk_yukle(yol)
    d = sozluk.ara("海眷者")
    assert len(d) == 1
    assert d[0].tr == "Deryakutlu"
    assert d[0].en == "Keeper of the Seas"
    assert d[0].zh == "海眷者"
    assert d[0].bolum_siniri == 6
    assert d[0].bolgesel_kultur == "Kadim İsim"
    assert d[0].yer == "Denizci Yolu S9 · Kadim İsim"

    t2, = sozluk.ara("测试名")
    assert t2.bolum_siniri == 42
    assert t2.genis is True

    fm, = sozluk.ara("风暴守卫")
    assert fm.tr == "Fırtına Muhafızı"
    assert fm.bolum_siniri == 65

