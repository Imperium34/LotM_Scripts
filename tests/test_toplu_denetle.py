# -*- coding: utf-8 -*-
"""
toplu_denetle.terimi_tara -- sentetik, onceden hizalanmis bir onbellek ile.

Bu dosyanin sebebi bir KeyError: ceviri_denetle.tara() vurus kaydina
'hedef_metin_dar' alani eklendi ve siniflandir() onu okumaya basladi, ama
toplu_denetle kendi vurus kayitlarini elle kuruyordu ve alan orada hic
yoktu. Iki uretici, bir sema; biri guncellendi. Artik ikisi de
ceviri_denetle.vurus_kur() kullaniyor ve bu test toplu tarafini
calistirarak semanin yeniden ayrismasini yakalar.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import toplu_denetle as TD  # noqa: E402


def _bolum(no, k_par, h_par, nereye, kayan):
    """Hizalamasi onceden verilmis bir HizalanmisBolum; diske yazmaz."""
    b = TD.HizalanmisBolum(no, "en", "tr", "\n".join(k_par), "\n".join(h_par), k_par, h_par)
    b._sonuc = (nereye, kayan)
    return b


def onbellek():
    k_par = ["The Beyonder arrived.", "Nothing here.", "Another Beyonder spoke."]
    h_par = ["Aşkın geldi.", "Burada bir şey yok.", "Başka biri konuştu."]
    nereye = {0: [0], 1: [1], 2: [2]}
    kayan = {2}  # ucuncu paragraf kaymis bolgede
    return {7: _bolum(7, k_par, h_par, nereye, kayan)}


def test_es_zamanli_onbellek_yazimi(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    monkeypatch.setattr(TD, "ONBELLEK_DIZINI", tmp_path)
    ilk, ikinci = onbellek()[7], onbellek()[7]
    sonuc = ilk.hizalama
    degistir = TD.lotm.os.replace
    bariyer = Barrier(2)

    def es_zamanli(eski, yeni):
        bariyer.wait(timeout=5)
        degistir(eski, yeni)

    monkeypatch.setattr(TD.lotm.os, "replace", es_zamanli)
    with ThreadPoolExecutor(2) as havuz:
        list(havuz.map(lambda b: b.ayarla(sonuc), (ilk, ikinci)))
    assert len(list(tmp_path.iterdir())) == 1
    ikinci._sonuc = None
    assert ikinci.hizalama == sonuc


def test_havuz_baslatilamazsa_hizalamalar_yine_hesaplanir(tmp_path, monkeypatch, capsys):
    class KapaliHavuz:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def map(self, *_):
            raise PermissionError("soket açılamadı")

    monkeypatch.setattr(TD, "ONBELLEK_DIZINI", tmp_path)
    monkeypatch.setattr(TD, "ProcessPoolExecutor", lambda _: KapaliHavuz())
    k_par, h_par = ["The Beyonder arrived."], ["Aşkın geldi."]
    bolumler = {
        no: TD.HizalanmisBolum(no, "en", "tr", k_par[0], h_par[0], k_par, h_par)
        for no in range(1, 5)
    }
    TD.hepsini_hizala(bolumler)

    assert all(b.diskte_var() for b in bolumler.values())
    assert "tek süreçte devam" in capsys.readouterr().err


def test_terimi_tara_calisir_ve_siniflandirir():
    vuruslar = TD.terimi_tara("Beyonder", ["Aşkın"], onbellek(), "en", "tr", duyarsiz=False)
    assert [v["bulunan"] for v in vuruslar] == [["Aşkın"], []]
    assert [v["kayan"] for v in vuruslar] == [False, True]


def test_ozetle_kayan_eslesmeyeni_karantinaya_alir():
    vuruslar = TD.terimi_tara("Beyonder", ["Aşkın"], onbellek(), "en", "tr", duyarsiz=False)
    sayim, eslesmeyen, karantina, tek, komsu = TD.ozetle(vuruslar)
    assert sayim == {"Aşkın": 1}
    assert eslesmeyen == [] and len(karantina) == 1 and tek == 0 and komsu == []


def test_iki_uretici_ayni_semayi_kullanir():
    import ceviri_denetle as CD
    tek = CD.vurus_kur(1, "x", ["a", "b"], [0])
    vuruslar = TD.terimi_tara("Beyonder", ["Aşkın"], onbellek(), "en", "tr", duyarsiz=False)
    # toplu ek alanlar ekleyebilir ama ortak alanlarin hicbirini dusuremez.
    assert set(tek) <= set(vuruslar[0])


def test_tablo_sutunlari_basliga_hizali(capsys):
    kayit = {
        "terim": "Aşkın", "sorgu": "Beyonder", "kategori": "Temel Kavramlar",
        "eski_gorulen": set(), "toplam": 12, "sayim": {"Aşkın": 9},
        "eslesmeyen": [{"bolum": 3, "hedef_metin": "x"}], "karantina": [{}, {}],
        "tek_tarafli": 0, "oran": 0.1,
    }
    TD.satir_yaz([kayit], 100)
    satirlar = [s for s in capsys.readouterr().out.splitlines() if s.strip("─ ")]
    baslik, veri = satirlar[0], satirlar[1]
    # krntn degeri basligin altinda, karsiliklar kendi basliginin altinda
    assert veri[baslik.index("krntn") + 4] == "2"
    assert veri.index("Aşkın×9") == baslik.index("karşılıklar")


def _kayik_onbellek(ikinci_turkce):
    # Bolum 28'in sonundaki durum: kaynak paragraf ¶1'e hizalandi ama Turkce
    # ceviri ayni icerigi iki paragrafa boldugu icin terim ¶2'de duruyor.
    k_par = ["Dunn named the Seer pathway.",
             "Klein recalled Roselle's regret: Apprentice, Marauder, Seer!"]
    h_par = ["Dunn Kâhin yolunu andı.", "_Kâhin mi?_", ikinci_turkce]
    return {28: _bolum(28, k_par, h_par, {0: [0], 1: [1]}, set())}


def test_terim_komsu_paragrafta_ise_eslesmeyen_sayilmaz():
    ob = _kayik_onbellek("Klein pişmanlığı andı: Çırak, Kapkaççı veya Kâhin!")
    v = TD.terimi_tara("Marauder", ["Kapkaççı"], ob, "en", "tr", duyarsiz=False)
    sayim, eslesmeyen, karantina, tek, komsu = TD.ozetle(v)
    assert eslesmeyen == [] and len(komsu) == 1
    assert sayim == {"Kapkaççı": 1}


def test_komsuda_da_yoksa_gercek_bulgu():
    ob = _kayik_onbellek("Klein pişmanlığı andı: Çırak, Yağmacı veya Kâhin!")
    v = TD.terimi_tara("Marauder", ["Kapkaççı"], ob, "en", "tr", duyarsiz=False)
    _s, eslesmeyen, _k, _t, komsu = TD.ozetle(v)
    assert len(eslesmeyen) == 1 and komsu == []
    # ayrinti eslesmeyende hizalanan (dar) paragrafi gosterir
    assert eslesmeyen[0]["hedef_metin_dar"] == "_Kâhin mi?_"


def test_eski_isareti_dar_ekranda_da_gorunur(capsys):
    kayit = {
        "terim": "İlm-i Esrar", "sorgu": "Mysticism", "kategori": "Temel Kavramlar",
        "eski_gorulen": {"mistisizm"}, "toplam": 29,
        "sayim": {"İlm-i Esrar": 25, "mistisizm": 4},
        "eslesmeyen": [], "karantina": [], "komsu": [], "tek_tarafli": 0, "oran": 0.0,
    }
    TD.satir_yaz([kayit], 80)  # karsiliklar sutununa ancak 11 karakter kalir
    satir = [s for s in capsys.readouterr().out.splitlines() if s.startswith("İlm-i")][0]
    assert "⚠" in satir and "mistisizm" in satir


def _tek_bolum(k_par, h_par):
    return {32: _bolum(32, k_par, h_par, {i: [i] for i in range(len(k_par))}, set())}


def test_en_arama_adi_ile_aranir(monkeypatch):
    import lotm
    t = lotm.Terim(tr="Dimağ Beden", en="Heart and Mind Body", kategori="Temel Kavramlar",
                   en_arama_adi=["Body of Heart and Mind"])
    monkeypatch.setattr(lotm, "sozluk_yukle", lambda *a, **k: lotm.Sozluk([t], veri={}))
    (sorgu, *_), = TD.sweep_terimleri("en", "tr")[0]
    assert sorgu == "Body of Heart and Mind"
    ob = _tek_bolum(["Further out will be the Body of Heart and Mind."],
                    ["Daha da dışarıda Dimağ Beden bulunur."])
    v = TD.terimi_tara(sorgu, ["Dimağ Beden"], ob, "en", "tr", duyarsiz=True)
    assert [x["bulunan"] for x in v] == [["Dimağ Beden"]]


def test_etiketteki_slash_alternatifleri_ayri_aranir():
    ob = _tek_bolum(["A scene from the Fog of History."], ["Tarihin Sisi'nden bir sahne."])
    v = TD.terimi_tara("Historical Void / Fog of History", ["Tarihin Sisi"], ob,
                       "en", "tr", duyarsiz=False)
    assert len(v) == 1


def test_duyarli_taramada_kucuk_harfli_gecis_sayilmaz():
    ob = _tek_bolum(["the sequence ended."], ["dizi bitti."])
    assert TD.terimi_tara("Sequence", ["Mertebe"], ob, "en", "tr", duyarsiz=False) == []


def test_ikisi_her_terimi_en_iyi_anahtariyla_tarar(monkeypatch):
    import lotm
    ts = [
        lotm.Terim(tr="kâhya", en="butler", zh="管家", kategori="words.md › X"),   # ikisi de: zh
        lotm.Terim(tr="Ferman", en="Decree", zh="令", kategori="words.md › X"),     # tek karakter: en
        lotm.Terim(tr="bölme", zh="隔断", kategori="words.md › X"),                # yalniz zh
        lotm.Terim(tr="Aşkın", en="Beyonder", kategori="Temel Kavramlar"),         # yalniz en
        lotm.Terim(tr="yalnız ad", kategori="words.md › X"),                       # hicbiri
    ]
    monkeypatch.setattr(lotm, "sozluk_yukle", lambda *a, **k: lotm.Sozluk(ts, veri={}))
    isler, atlanan = TD.isleri_kur("ikisi", "tr")
    hangi = {t.tr: k for k, _s, t, *_ in isler}
    assert hangi == {"kâhya": "zh", "bölme": "zh", "Ferman": "en", "Aşkın": "en"}
    assert atlanan == 1


def test_ikisi_ayni_terimi_tek_satira_indirir(monkeypatch):
    import lotm
    ts = [
        lotm.Terim(tr="Asılmış Adam", en="Hanged Man", kategori="Tarot Cemiyeti"),
        lotm.Terim(tr="Asılmış Adam", en="Hanged Man", zh="倒吊人", kategori="words.md › Tarot"),
        lotm.Terim(tr="Kâhin", en="Seer", kategori="Kâhin Yolu"),
        lotm.Terim(tr="kâhin", en="Seer", kategori="words.md › X"),
    ]
    monkeypatch.setattr(lotm, "sozluk_yukle", lambda *a, **k: lotm.Sozluk(ts, veri={}))
    isler, _ = TD.isleri_kur("ikisi", "tr")
    satirlar = [(k, t.tr, t.kategori) for k, _s, t, *_ in isler]
    assert ("zh", "Asılmış Adam", "words.md › Tarot") in satirlar     # Cince kazanir
    assert ("en", "Kâhin", "Kâhin Yolu") in satirlar                   # esitlikte sozluk
    assert len(satirlar) == 2


def test_mertebe_isaret_deseni_tirnak_ve_序列():
    d = TD.mertebe_isaret_deseni(re.compile("错误"))
    assert d.search("序列0“错误”")
    assert d.search("‘错误’途径")
    assert d.search("错误途径的非凡者")
    assert d.search("序列9错误")
    assert not d.search("这一定是错误的")


def test_ayin_ilmi_tekil_ayin_yerine_sayilmaz():
    kaynak = ["仪式魔法", "仪式", "仪式和仪式魔法", "仪式和仪式魔法", "仪式"]
    hedef = ["Ayin İlmi", "Ayin İlmi", "Ayin İlmi", "Ayin İlmi ve Ayin", "ritüel"]
    bolum = _bolum(23, kaynak, hedef, {i: [i] for i in range(len(kaynak))}, set())
    vuruslar = TD.terimi_tara(
        "仪式/仪式魔法", ["Ayin", "Ayin İlmi", "ritüel"], {23: bolum},
        "zh", "tr", True, desen=re.compile("仪式"), ayin_tekil=re.compile("仪式(?!魔法)"),
    )
    assert [bool(v["bulunan_dar"]) for v in vuruslar] == [True, False, False, True, True]
    assert TD.eski_ozeti(vuruslar, {"ritüel"}, 22)[1] == {"ritüel": 1}
    assert TD.eski_ozeti(vuruslar, {"ritüel"}, 24)[1] == {}


def test_eski_bicim_yalniz_saglam_hizalamada_sayilir():
    kaynak = ["扮演法", "扮演", "扮演和扮演法", "扮演法"]
    hedef = ["Yöntemi anlattı.", "Rol yapmayı öğrendi.",
             "Rol yapmayı öğrenip Rol İfasını kavradı.", "Rol yapmayı öğrendi."]
    bolum = _bolum(148, kaynak, hedef, {i: [i] for i in range(4)}, {2})
    vuruslar = TD.terimi_tara("扮演法", ["Rol İfası", "rol yapma"], {148: bolum},
                            "zh", "tr", duyarsiz=True)
    assert all("rol yapma" in v["bulunan"] for v in vuruslar)
    assert TD.eski_ozeti(vuruslar[:-1], {"rol yapma"}, 93) == (set(), {})
    assert TD.eski_ozeti(vuruslar, {"rol yapma"}, 93) == ({"rol yapma"}, {"rol yapma": 1})


def test_ikisi_farkli_cince_anahtarli_ayni_turkce_terimi_korur(monkeypatch):
    import lotm
    ts = [
        lotm.Terim(tr="Yargı", en="Xio Derecha", zh="“审判”", kategori="Tarot Cemiyeti"),
        lotm.Terim(tr="Yargı", en="Justiciar", zh="审判者", kategori="Aşkın Yolları"),
        lotm.Terim(tr="Asılmış Adam", en="Alger Wilson", zh="“倒吊人”", kategori="Tarot Cemiyeti"),
        lotm.Terim(tr="Asılmış Adam", en="Hanged Man", zh="倒吊人", kategori="words.md › Tarot"),
    ]
    monkeypatch.setattr(lotm, "sozluk_yukle", lambda *a, **k: lotm.Sozluk(ts, veri={}))
    isler, _ = TD.isleri_kur("ikisi", "tr")
    sonuc = [(k, t.tr, s, t.kategori) for k, s, t, *_ in isler]
    assert ("zh", "Yargı", "“审判”", "Tarot Cemiyeti") in sonuc
    assert ("zh", "Yargı", "审判者", "Aşkın Yolları") in sonuc
    # tirnak farki disinda ayni Cince anahtar: sozluk words.md'ye tercih edilir
    assert [x for x in sonuc if x[1] == "Asılmış Adam"] == [
        ("zh", "Asılmış Adam", "“倒吊人”", "Tarot Cemiyeti")
    ]


def test_fark_kayitlari_ayni_terimli_farkli_sorgulari_ayirir():
    def kayit(sorgu, kaynak_metin, eski_n):
        return {
            "terim": "Yargı", "sorgu": sorgu, "kategori": "X",
            "eslesmeyen": [{"bolum": 12, "kaynak_metin": kaynak_metin, "hedef_metin_dar": "h"}],
            "eski_sayim": {"Mahkeme": eski_n},
        }
    out = TD.fark_kayitlari([
        kayit("“审判”", "same line", 1),
        kayit("审判者", "same line", 2),
    ])
    anahtarlar = [a for a, _ in out]
    assert len(set(anahtarlar)) == 4
    assert ("eski", "Yargı", "“审判”", "Mahkeme") in anahtarlar
    assert ("eski", "Yargı", "审判者", "Mahkeme") in anahtarlar
