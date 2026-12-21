import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ses_okuma as S  # noqa: E402


def test_konusmaci_tirnaktan_onceki_son_ad():
    tr = 'Klein\'ın ağzının kenarı seğirdi. Asılmış Adam ile Adalet\'e bakıp sükût etti. "Bugünkü toplantımız burada nihayete ersin."'
    assert S.konusmaci(tr) == "Klein"  # Adalet'e: nesne
    assert S.konusmaci('Audrey\'nin ağzı yarı açık kaldı. "Soytarı Efendi..."') == "Audrey Hall (Adalet)"
    tr2 = 'Audrey bir an duraladı. "Pekâlâ. Başka sualim kalmadı."'
    assert S.konusmaci(tr2) == "Audrey Hall (Adalet)"


def test_konusmaci_tirnaktan_sonra():
    assert S.konusmaci('"Tünaydın, Soytarı Efendi~!" diye seslendi Audrey şakrak bir edayla.') == "Audrey Hall (Adalet)"


def test_secim_esit_aralik():
    assert S.secim(list(range(10)), 3) == [0, 3, 6]
    assert S.secim([1, 2], 5) == [1, 2]


def test_asamalar_kapsam_degisince_bolunur():
    gl = [{"kod": "X1", "baslik": "X1", "kapsam": "1–10"}, {"kod": "X2", "baslik": "X2", "kapsam": "5–20"},
          {"kod": "G", "baslik": "G", "kapsam": "Tüm görünümleri"}]
    assert S.asamalar(gl, [1, 3, 6, 12]) == [(1, 3, ("X1",)), (6, 6, ("X1", "X2")), (12, 12, ("X2",))]


def test_konusmaci_ve_baglaci_ve_ilgi_eki():
    import ses_okuma as S
    assert S.konusmaci("Günlüğü bırakan Klein, Adalet ve Asılmış Adam'a baktı. \"Kusura\"") == "Klein"
    k = S.konusmaci("Glaint, Audrey'nin tepkisinden memnundu. \"Yarın\"")
    assert k and k.startswith("Glaint")
    assert S.konusmaci("Klein, Audrey'nin kaydettiklerini onayladı. \"Bu\"") == "Klein"
    a = S.konusmaci("Audrey'nin ağzı yarı açık kaldı. \"Soytarı Efendi\"")
    assert a and a.startswith("Audrey")


def test_konusmaci_yan_cumle_ve_unvan():
    import ses_okuma as S
    k = S.konusmaci("Audrey içinden bu hükümleri verirken Vikont Glaint kendi seçimini söyledi. \"Aktar!\"")
    assert k and k.startswith("Glaint")
    assert S.konusmaci("Audrey'nin başını salladığını görünce hafifçe gülerek devam etti. \"Biz\"") is None
    assert S.konusmaci("Banknotları yokladı, Adalet Hanımefendi'nin tavrını düşündü. Sessizce iç çekti. \"Ne yazık\"") is None


def test_konusmaci_ortak_ozne():
    import ses_okuma as S
    k = S.konusmaci("_Yaşı büyük değil..._ Audrey böyle düşünürken bakışlarını Soytarı'ya çevirdi. \"Soytarı Efendi\"")
    assert k and k.startswith("Audrey")


def test_konusmaci_adsiz_yeni_konusan():
    import ses_okuma as S
    assert S.konusmaci("Audrey'nin sözü biter bitmez yakındaki genç bir adam ona hak verdi. \"Evet!\"") is None
