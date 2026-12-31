# -*- coding: utf-8 -*-
"""Terim kesmesi (çekirdek v5.5 'Dünya terimlerine gelen ek')."""
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
for yol in (KOK, KOK / "lint"):
    sys.path.insert(0, str(yol))

import sozluk_lint as L  # noqa: E402

K = {"terim_kesme": {"duzelt": True,
                     "kokler": ["Ruhaniyet", "Mertebe", "Aşkın", "Ayin", "Kâhin", "Uykusuz", "Firaset"]}}


def _uygula(metin, kurallar=K):
    out = metin
    for a, b, yeni, _ in sorted(L.metin_onergeleri(metin, kurallar), reverse=True):
        out = out[:a] + yeni + out[b:]
    return out


def test_eksik_kesme_eklenir():
    assert _uygula("ve Ruhaniyetini topladı.") == "ve Ruhaniyet'ini topladı."
    assert _uygula("bulunduğun Mertebenin iksiri") == "bulunduğun Mertebe'nin iksiri"
    assert _uygula("aynı Mertebedeki iksirler") == "aynı Mertebe'deki iksirler"
    assert _uygula("standart bir Aşkınsın.") == "standart bir Aşkın'sın."
    assert _uygula("yeni Aşkınımız, Kâhinimiz.") == "yeni Aşkın'ımız, Kâhin'imiz."
    assert _uygula("eskiden bir Uykusuzdu.") == "eskiden bir Uykusuz'du."


def test_cogul_kesmesi_silinir_cogul_dokunulmaz():
    assert _uygula("o Ayin'lerde ve Ayin'lerin") == "o Ayinlerde ve Ayinlerin"
    assert _uygula("Aşkınlar ve Aşkınların") == "Aşkınlar ve Aşkınların"


def test_dokunulmayanlar():
    for s in ("bu Yol'un ve Mertebe'nin",      # zaten doğru
              "Kâhinlik ona göre değildi",     # cümle başı
              "o bir Kâhinlikti.",             # yapım eki
              "eski Ayin Kehaneti yapıldı",    # bileşik adın içi
              "Ayini bitirdi.",                # cümle başı
              "dedi. \"Ruhaniyetini topla\""):  # tırnaklı cümle başı
        assert _uygula(s) == s, s


def test_duzelt_kapali_ise_onerge_yok_ama_rapor_var():
    k = {"terim_kesme": {"kokler": ["Ruhaniyet"]}}
    assert L.metin_onergeleri("ve Ruhaniyetini topladı.", k) == []
    r = L.Rapor()
    L.denetle_terim_kesme(r, {"0007.md": "ve Ruhaniyetini topladı."}, k)
    assert [(b.kural, b.bulunan) for b in r.bulgular] == [("terim-kesme", "Ruhaniyetini")]
    assert "Ruhaniyet'ini" in r.bulgular[0].mesaj


def test_varyant_ile_cakisma_tek_degisiklik():
    k = dict(K, varyantlar=[{"kavram": "Firaset + ek", "dogru": "Firaset'i",
                             "yanlis": ["Firaseti"], "duzelt": {"Firaseti": "Firaset'i"}}])
    yeni, oner = L.duzeltme_plani("herkesin Firaseti açıktı.", k)
    assert yeni == "herkesin Firaset'i açıktı." and len(oner) == 1


def test_istisna_ifadesi_korunur():
    k = {"terim_kesme": {"duzelt": True, "kokler": ["Ayin"], "istisna": ["sihir Ayini"]}}
    assert _uygula("bir sürü ilginç sihir Ayini de bilir.", k) == "bir sürü ilginç sihir Ayini de bilir."
    assert _uygula("yalnızca Ayini karıştırıp", k) == "yalnızca Ayin'i karıştırıp"


# --- 12 Ara: bileşikler, çoğul zinciri, niteleyici, iç ses ---------------

KB = {"terim_kesme": {
    "duzelt": True,
    "kokler": ["Mertebe", "Aşkın", "Kâhin", "Uykusuz", "Tılsım", "Hâle", "Yol", "Ayin"],
    "bilesikler": ["Gece Şahinleri", "Fırtınalar Hâkimi", "Kızıl Eldivenler", "Aslî Kale",
                   "Soytarı Efendi", "Kara İmparator", "Astral Beden", "Kâhin Yolu", "Ayin İlmi"],
    "bilesik_baslari": ["Mertebe", "Yol"],
    "iyelik_degil": ["Efendi"],
}}


def test_bilesik_turu():
    assert L.bilesik_turu("Gece Şahinleri") == "iyelik"
    assert L.bilesik_turu("Kızıl Eldivenler") == "cogul"
    assert L.bilesik_turu("Aslî Kale") == "duz"
    assert L.bilesik_turu("Naaş Toplayıcı") == "duz"
    for ad in ("Sükûnet İlacı", "Pîr Ağacı", "Bereket Burcu", "Şafak Kılıcı"):
        assert L.bilesik_turu(ad) == "iyelik"
    assert L.bilesik_turu("Kara Zırhlı", ["Zırhlı"]) == "duz"
    assert L.bilesik_turu("Kâhin Yolu") == "iyelik"
    assert L.bilesik_turu("Soytarı Efendi", ["Efendi"]) == "duz"


def test_iyelikli_ve_cogul_bilesik_kesme_almaz():
    assert _uygula("o Gece Şahinleri'nin üyesi", KB) == "o Gece Şahinlerinin üyesi"
    assert _uygula("yalnız Fırtınalar Hâkimi'ne", KB) == "yalnız Fırtınalar Hâkimine"
    assert _uygula("bütün Kızıl Eldivenler'in", KB) == "bütün Kızıl Eldivenlerin"
    assert _uygula("Ayin İlmi'nde ustaydı", KB) == "Ayin İlminde ustaydı"   # cümle başı da


def test_tek_tirnakli_terim_kapanisi_korunur():
    # Tırnak içindeki terimin kapanış tırnağı kesme sanılıp silinmemeli
    for s in (
        "ve 'Kâhin Yolu'nun bir parçası",
        "Zhou Mingrui, 'Gece Şahinleri'nin üyesi olan Beşinci Çağ'ı biliyordu.",
        "sordum: 'Kâhin Yolu'nun sonu ne? Gerçi 'Oyunculuk Metodu' derim.",
        "eski 'Kızıl Eldivenler'in hepsi",
        "o 'Kâhin Mertebesi'ne ulaştı",
        "bir 'Aşkınlar'ın hikâyesi",
        "buna 'eski Kâhin Yolu'nun adı denir",
        "Solomon'un 'Kara İmparatoru'na ait",
    ):
        assert _uygula(s, KB) == s, s
    # Uzun tek tırnaklı cümle/ifade içindeki kesme ise hâlâ silinir
    assert (_uygula("'Kâhin Yolu'nun bir Aşkın'ı olmak'.", KB)
            == "'Kâhin Yolunun bir Aşkın'ı olmak'.")
    # Önceki tek tırnak kapanmışsa sonraki terime yine dokunulur
    assert (_uygula("'bir şey'in ardından Gece Şahinleri'nin üyesi", KB)
            == "'bir şey'in ardından Gece Şahinlerinin üyesi")


def test_duz_bilesik_kesmeyle():
    assert _uygula("bir gün Aslî Kaleye", KB) == "bir gün Aslî Kale'ye"
    assert _uygula("Soytarı Efendi'nin adı", KB) == "Soytarı Efendi'nin adı"
    assert _uygula("yine Astral Beden'ini gördü", KB) == "yine Astral Beden'ini gördü"
    assert _uygula("Solomon'un Kara İmparatoru'na ait", KB) == "Solomon'un Kara İmparatoruna ait"
    for s in ("bir Gümüş Kara İmparatoru gördü", "yine Astral Bedenini gördü"):
        assert _uygula(s, KB) == s, s   # belirtme mi iyelik mi belli değil


def test_terim_bas_bileşigi():
    assert _uygula("ben Uykusuz Mertebe'sinin", KB) == "ben Uykusuz Mertebesinin"
    assert _uygula("onu Kâhin Mertebesi'ne yöneltti", KB) == "onu Kâhin Mertebesine yöneltti"
    assert _uygula("onun Aşkın Yolu'nu", KB) == "onun Aşkın Yolunu"


def test_cogul_zinciri():
    assert _uygula("o Aşkınlar'ın gücü", KB) == "o Aşkınların gücü"
    assert _uygula("o Aşkın'lar'dan", KB) == "o Aşkınlardan"


def test_niteleyici_ve_tamlayan_bileşik_sayilmaz():
    assert _uygula("hünerli. Bu Mertebedeki Aşkın", KB) == "hünerli. Bu Mertebe'deki Aşkın"
    assert _uygula('dedi. "Bu Ayini yeniden', KB) == "dedi. \"Bu Ayin'i yeniden"
    assert _uygula("Angelica'nın Hâlesi göründü", KB) == "Angelica'nın Hâle'si göründü"
    for s in ("Birincisi 'Uyku Tılsımı'ydı.", '"Uyku Tılsımı. Açma'):
        assert _uygula(s, KB) == s, s


def test_ic_ses_cumle_basi():
    s = 'kulübe." _Kâhinimin sonucu'
    assert _uygula(s, KB) == s


def test_ad_kesmesi_ve_vasita_eki():
    k = {"ozel_adlar": {"Klein": {"dogru_ekler": ["ın", "a", "ı", "dan", "da"]},
                        "Audrey": {"dogru_ekler": ["nin", "ye", "yi", "den", "de"]}}}
    assert _uygula("ve Kleinın şapkası", k) == "ve Klein'ın şapkası"
    assert _uygula("ve Klein'le Audrey'la", k) == "ve Klein'la Audrey'yle"
    assert _uygula("Kleinler", k) == "Kleinler"


def test_kelime_bilesikleri_words_md(tmp_path):
    import sozluk_lint as SL
    w = tmp_path / "words.md"
    w.write_text("- **Demir Haç Sokağı** — Iron Cross Street\n"
                 "- **Kehanet Kulübü / Kâhinler Kulübü** — club\n"
                 "- **kutlu** — Blessed\n"
                 "- **Deweyville Beyefendi** — Mr Deweyville\n"
                 "- **Kara 'Zırh'** — tırnaklı, atlanır\n", encoding="utf-8")
    adlar = SL.kelime_bilesikleri(w)
    assert {"Demir Haç Sokağı", "Kehanet Kulübü", "Kâhinler Kulübü", "Deweyville Beyefendi"} <= adlar
    assert "kutlu" not in adlar and not any("Zırh" in a for a in adlar)
    bil = {a: SL.bilesik_turu(a, ["Efendi", "Beyefendi"]) for a in adlar}
    m = SL.terim_kesme_eslesmeleri("Klein Demir Haç Sokağı'na saptı. Deweyville Beyefendi'nin evi.",
                                   [], bilesikler=bil)
    assert [t for *_, t in m] == ["bilesik-iyelik"]


def test_kucuk_harfli_ayin_bileşigi():
    import sozluk_lint as SL
    bil = {"sunu Ayini": SL.bilesik_turu("sunu Ayini")}
    assert SL.terim_kesme_eslesmeleri("nice sunu Ayininde de", ["Ayin"], bilesikler=bil) == []


def test_tirnak_icindeki_terime_ikinci_kesme_konmaz():
    import sozluk_lint as SL
    assert SL.terim_kesme_eslesmeleri("herkesin önünde 'arıtma Ayini'ni icra etti.", ["Ayin"]) == []
