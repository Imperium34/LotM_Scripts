# -*- coding: utf-8 -*-
"""de / da bağlacı ünlü uyumu (sozluk_lint.py --sadece de-da)."""

import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
for yol in (KOK, KOK / "lint"):
    sys.path.insert(0, str(yol))

import sozluk_lint as L  # noqa: E402

K = {
    "ozel_adlar": {
        "Klein": {"dogru_ekler": ["ın", "a", "ı", "dan", "da"]},
        "Alger": {"dogru_ekler": ["ın", "a", "ı", "dan", "da"]},
        "Daly": {"dogru_ekler": ["nin", "ye", "yi", "den", "de"]},
        "Glaint": {"dogru_ekler": ["in", "e", "i", "ten", "te"]},
    },
    "de_da": {
        "duzelt": True,
        "ince_okunan": [],
        "istisna": [],
    },
}


def _rapor(metin, kurallar=K):
    r = L.Rapor()
    L.denetle_de_da(r, {"0070.md": metin}, kurallar)
    return [(b.bulunan, b.mesaj) for b in r.bulgular]


def _duzelt(metin, kurallar=K):
    return L.duzeltme_plani(metin, kurallar)[0]


def test_temel_unlu_uyumu_ve_turkce_harfler():
    metin = (
        "Ama fırsat kaçmışsa ve vaziyet da pek açık değilse. "
        "Durum de iyi değildi. "
        "Işık de söndü, İlim da yetmedi. "
        "Aslî da geldi, sükût de bozuldu."
    )
    bulgular = [b for b, _ in _rapor(metin)]
    assert bulgular == [
        "vaziyet da",
        "Durum de",
        "Işık de",
        "İlim da",
        "Aslî da",
        "sükût de",
    ]
    assert _duzelt(metin) == (
        "Ama fırsat kaçmışsa ve vaziyet de pek açık değilse. "
        "Durum da iyi değildi. "
        "Işık da söndü, İlim de yetmedi. "
        "Aslî de geldi, sükût da bozuldu."
    )


def test_ozel_ad_telaffuz_uyumu():
    metin = "Klein de baktı, Klein da güldü. Alger de sustu. Daly de geldi. Glaint da şaşırdı."
    assert [b for b, _ in _rapor(metin)] == ["Klein de", "Alger de", "Glaint da"]
    assert _duzelt(metin) == (
        "Klein da baktı, Klein da güldü. Alger da sustu. Daly de geldi. Glaint de şaşırdı."
    )


def test_kesmeli_ek_sonrasi_uyum_eke_gore():
    metin = "Klein'ın de haberi vardı. Klein'ın da vardı. Daly'nin da vardı. 4'te da olur."
    assert [b for b, _ in _rapor(metin)] == ["Klein'ın de", "Daly'nin da", "4'te da"]
    assert _duzelt(metin) == (
        "Klein'ın da haberi vardı. Klein'ın da vardı. Daly'nin de vardı. 4'te de olur."
    )


def test_ince_okunan_alintilar_ve_kalin_benzerleri():
    dogru = (
        "Hakikat de budur. Usul de değişti. İshal de geçti. Saat de geç. "
        "Hayal de kurdu. Hâl de böyle. Kalp de atıyor. Alkol de yok. "
        "Kral da geldi. Hayat da sürdü. Fırsat da kaçtı. Malumat da azdı."
    )
    assert _rapor(dogru) == []

    yanlis = "Kanaat da şuydu. Hakikat da bu. Hayat de kısa."
    assert [b for b, _ in _rapor(yanlis)] == ["Kanaat da", "Hakikat da", "Hayat de"]
    assert _duzelt(yanlis) == "Kanaat de şuydu. Hakikat de bu. Hayat da kısa."


def test_sayilar_ve_tireli_kodlar():
    dogru = "Mertebe 9 da tamam. Saat 10 da uygun. 20 de olur. 0 da sayılır. 3-0625 de hazır."
    assert _rapor(dogru) == []

    yanlis = "Mertebe 5 da geldi. 10 de bitti. 20 da kaldı. 100 da fazla. 1000 da zor. 3-0625 da çıktı."
    assert [b for b, _ in _rapor(yanlis)] == [
        "5 da", "10 de", "20 da", "100 da", "1000 da", "3-0625 da"
    ]
    assert _duzelt(yanlis) == (
        "Mertebe 5 de geldi. 10 da bitti. 20 de kaldı. 100 de fazla. 1000 de zor. 3-0625 de çıktı."
    )


def test_tirnak_italik_ve_emir_de():
    metin = (
        "_Burası uygun_ de. "
        "İçinden 'Burası Sihirli Ayna Kehaneti için uygun' de, sonra bekle. "
        "Bu 'yıldız' da parladı. "
        "Bu 'mesele' da önemli. "
        "_vaziyet_ da belli değil."
    )
    # Kapanış tırnağı sonrası "de" (emir kipi) atlanır; italik ve kapanış tırnağı sonrası "da" yakalanır.
    assert [b for b, _ in _rapor(metin)] == ["uygun de", "mesele da", "vaziyet da"]
    assert _duzelt(metin) == (
        "_Burası uygun_ da. "
        "İçinden 'Burası Sihirli Ayna Kehaneti için uygun' de, sonra bekle. "
        "Bu 'yıldız' da parladı. "
        "Bu 'mesele' de önemli. "
        "_vaziyet_ de belli değil."
    )


def test_dokunulmayanlar_ve_kisaltmalar():
    metin = (
        "Evde de yok, orada da yok. Klein'da kaldı. "
        "Değil, dedi, daha, daima. "
        "ABD de katıldı, TV de açık. "
        "de'ye baktı."
    )
    assert _rapor(metin) == []


def test_istisna_ve_duzelt_kapali():
    k = {
        "de_da": {
            "duzelt": False,
            "ince_okunan": ["kral"],
            "istisna": ["tamam de"],
        }
    }
    metin = "Ona tamam de. Kral de geldi. Vaziyet da kötü."
    assert [b for b, _ in _rapor(metin, k)] == ["Vaziyet da"]
    # duzelt: False iken rapor üretir ama otomatik değiştirmez.
    assert _duzelt(metin, k) == metin


def test_baslikta_da_duzelir():
    ham = (
        '---\nlayout: post\ntitle: "Bölüm 70: Vaziyet da Açık Değil"\n---\n\n'
        "Vaziyet da açık değil.\n"
    )
    assert _duzelt(ham) == (
        '---\nlayout: post\ntitle: "Bölüm 70: Vaziyet de Açık Değil"\n---\n\n'
        "Vaziyet de açık değil.\n"
    )
