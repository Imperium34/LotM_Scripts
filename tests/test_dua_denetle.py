from types import SimpleNamespace

import pytest

import dua_denetle as D


KALIPLAR = list(D.kaliplari_oku())
SOYTARI, YOKSULLAR, RAB = KALIPLAR[:3]
TAM_TAZIM = [
    "不属于这个时代的愚者啊；",
    "你是灰雾之上的神秘主宰；",
    "你是执掌好运的黄黑之王。",
]
OKUYUS = [
    "Ey bu asra mensup olmayan Soytarı,",
    "Sen gri sislerin fevkindeki esrarlı Hükümdarsın,",
    "sen talihe hükmeden Sarı ve Siyahın Kralısın.",
]


@pytest.mark.parametrize(
    "satirlar,uyumlu",
    [
        (OKUYUS, True),
        (OKUYUS[:1] + OKUYUS[2:], False),
        ([OKUYUS[0], OKUYUS[2], OKUYUS[1]], False),
        ([*OKUYUS[:2], OKUYUS[2].replace("talihe", "talihine")], False),
        ([*OKUYUS[:2], OKUYUS[2].replace("Kralısın", "Kralı")], False),
    ],
)
def test_tam_tazim_satirlari_ve_sirasi(satirlar, uyumlu):
    gecis, = D.gecisleri_bul(SOYTARI, TAM_TAZIM)
    assert len(gecis.satirlar) == 3
    assert D.sirali_mi(" ".join(satirlar), gecis.satirlar) is uyumlu


def test_kismi_dua_eksiltiyi_kaynakla_birlikte_tutar():
    gecis, = D.gecisleri_bul(YOKSULLAR, [
        "他们赤身裸体，无衣无食，在寒冷中毫无遮掩。",
        "……",
        "黑夜没有放弃他们，给予了他们眷顾。",
    ])
    assert gecis.paragraflar == (0, 2)
    assert [i for i, _ in gecis.satirlar] == [0, 3]
    tr = " ".join(secenekler[0] for _, secenekler in gecis.satirlar)
    assert D.sirali_mi(tr, gecis.satirlar)


def test_kismi_tazim_tam_isim_istemez():
    gecis, = D.gecisleri_bul(SOYTARI, ["作为灰雾之上的神秘主宰，我竟然不懂外语。"])
    assert [i for i, _ in gecis.satirlar] == [1]
    assert D.sirali_mi("…Gri sislerin fevkindeki esrarlı Hükümdar olarak…", gecis.satirlar)


def test_rab_hukmu_yalniz_kaynak_formulunde_denetlenir():
    assert list(D.gecisleri_bul(RAB, ["难道你要试探愚者？"])) == []
    gecis, = D.gecisleri_bul(RAB, ["“不可试探神，不可试探神。”"])
    assert len(gecis.satirlar) == 2
    assert D.sirali_mi("Rab sınanmaz, Rab sınanmaz.", gecis.satirlar)
    assert not D.sirali_mi("Rab sınanmaz.", gecis.satirlar)
    assert not D.sirali_mi("Tanrı sınanmaz, Tanrı sınanmaz.", gecis.satirlar)


def test_rapor_ve_sablon_ayni_kaynak_satirini_kullanir(capsys):
    zh = {94: SimpleNamespace(metin="“不可试探神！”")}
    tr = {94: SimpleNamespace(metin="'Tanrı sınanmaz!'")}
    D.rapor([94], zh, tr, [RAB])
    cikti = capsys.readouterr().out
    assert "94 ZH ¶1" in cikti and "İNCELE" in cikti
    assert "Beklenen — Rab sınanmaz!" in cikti
    assert "ZH/TR ¶1 — 'Tanrı sınanmaz!'" in cikti
    D.rapor([94], zh, {}, [RAB], sablon=True)
    assert "Beklenen — Rab sınanmaz!" in capsys.readouterr().out


def test_turkce_karsilik_words_kaydindan_okunur(tmp_path):
    kelimeler = tmp_path / "words.md"
    kelimeler.write_text(
        D.KELIMELER.read_text(encoding="utf-8").replace("**Rab sınanmaz!**", "**Rab imtihan edilmez!**"),
        encoding="utf-8",
    )
    rab = next(k for k in D.kaliplari_oku(kelimeler=kelimeler) if k.ad == RAB.ad)
    gecis, = D.gecisleri_bul(rab, ["不可试探神"])
    assert D.sirali_mi("Rab imtihan edilmez!", gecis.satirlar)
    assert not D.sirali_mi("Rab sınanmaz!", gecis.satirlar)


def test_dort_adim_anlatiyla_bolunse_de_birlikte_denetlenir():
    efsun = next(k for k in KALIPLAR if k.ad == "Dört adımlık şans artırma efsunu")
    kaynak = ["福生玄黄仙尊", "他走了一步", "福生玄黄天君", "他又走了一步", "福生玄黄上帝", "他迈出最后一步", "福生玄黄天尊"]
    gecis, = D.gecisleri_bul(efsun, kaynak)
    assert gecis.paragraflar == (0, 2, 4, 6)
    assert [i for i, _ in gecis.satirlar] == [0, 1, 2, 3]
    tr = [secenekler[0] for _, secenekler in gecis.satirlar]
    assert D.sirali_mi(" ".join(tr), gecis.satirlar)
    assert not D.sirali_mi(" ".join([tr[0], tr[2], tr[1], tr[3]]), gecis.satirlar)
    aralar = ["他走了一步"] * 4
    assert len(list(D.gecisleri_bul(efsun, [kaynak[0], *aralar, kaynak[2]]))) == 2
    anilis, = D.gecisleri_bul(efsun, ["福生玄黄天尊的纯鲁恩语音译"])
    assert D.sirali_mi(tr[-1] + "nin", anilis.satirlar)
    assert not D.sirali_mi(tr[-1] + "'nin", anilis.satirlar)
    assert not D.sirali_mi(" ".join([*tr[:-1], tr[-1] + "nin"]), gecis.satirlar)


def test_tarot_cevabi_baska_muhataba_soylenince_atlanir():
    cevap = next(k for k in KALIPLAR if k.ad == "Tarot Cemiyeti'nin irade cevabı")
    assert list(D.gecisleri_bul(cevap, ["“遵从您的意志，首席阁下。”"])) == []
    for kaynak in ["“遵从您的意愿。”", "“您的意愿就是我们的意志！”"]:
        gecis, = D.gecisleri_bul(cevap, [kaynak])
        assert D.sirali_mi("İradeniz emrimizdir.", gecis.satirlar)


def test_komsu_hiza_ayri_bir_kaynak_gecisini_kullanmaz():
    kaynak = ["他说话了", "“不可试探神！”"]
    hedef = ["'Rab sınanmaz!'", "Başını çevirdi."]
    gruplar = [([0], [0]), ([1], [1])]
    gecis, = D.gecisleri_bul(RAB, kaynak)
    durum, bagli, _ = D.ceviriyi_karsilastir(kaynak, hedef, gruplar, RAB, gecis)
    assert (durum, bagli) == ("HİZALAMA", [0, 1])

    kaynak[0] = "“不可试探神！”"
    durum, _, _ = D.ceviriyi_karsilastir(kaynak, hedef, gruplar, RAB, gecis)
    assert durum == "İNCELE"
