"""koku.py: çeviri kokusu geçişinin ayrıştırması ve hatta bağlanışı."""

import koku
import okuma as O
import okuma_onerisi
import sonra as S

BOLUM = ("---\ntitle: x\n---\n\nKlein kapıyı açtı.\n\nBu feryat son derece şiddetli bir dehşet barındırıyordu.\n\n"
         "Dunn sustu. Dunn sustu.\n")
CIKTI = ("✗ Bu feryat son derece şiddetli bir dehşet barındırıyordu.\n✓ Feryatta müthiş bir dehşet vardı.\n"
         "G: Dehşet barındırmak kimsenin ağzından çıkmaz.\nP: 3\n\n"
         "✗ Dunn sustu.\n✓ Dunn bir şey demedi.\nG: iki kez geçiyor\nP: 1\n")


def test_ayristir():
    bulgular, sorular, bilgi = koku.ayristir(CIKTI, BOLUM, 7, "codex")
    assert [(d["p"], d["yeni"], d["kural"], d["puan"], d["okuma_motor"]) for d in bulgular] == [
        (2, "Feryatta müthiş bir dehşet vardı.", koku.KURAL, 3, ["codex"])]
    assert sorular == [] and len(bilgi) == 1 and "2 kez" in bilgi[0]["not"]


def test_butun_cumle():
    b = "Kapı açıldı. Tehlikeyi göz önünde bulundurup sana hak tanıdık. Sustu.\n"
    assert koku.cumle(b, "göz önünde bulundurup sana hak tanıdık", "göz önünde bulundurularak sana hak tanındı") == (
        "Tehlikeyi göz önünde bulundurularak sana hak tanındı.")
    assert koku.cumle(b, "Sustu.", "Bir şey demedi.") == "Bir şey demedi."


def test_denetim_duzeltir_ya_da_korur():
    def d(**k):
        return {"bolum": 7, "p": 1, "eski": "midesi bulandı", "yeni": "içi kalktı", "neden": "eğreti — ZH uyarı: x", **k}

    metin = "Klein'ın midesi bulandı.\n"
    kalan, notlar = koku.sonuclandir([
        d(zh_karar="ONAY", zh_not="", zh_yeni=""),
        d(zh_karar="UYARI", zh_not="ZH 有点", zh_yeni="midesi biraz bulandı", dikkat="uyarı"),
        d(zh_karar="RET", zh_not="yankı", zh_yeni="")], metin)
    assert [x["yeni"] for x in kalan] == ["içi kalktı", "midesi biraz bulandı"]
    assert "dikkat" not in kalan[1] and "içi kalktı" in kalan[1]["neden"]
    assert "Bütün cümle: «Klein'ın midesi biraz bulandı.»" in kalan[1]["neden"]
    assert len(notlar) == 1 and notlar[0]["not"].startswith("KORU: «midesi bulandı»")


def test_korunan_ve_reddedilen_yeniden_sorulmaz(tmp_path, monkeypatch):
    monkeypatch.setattr(O, "RAPOR", tmp_path)
    monkeypatch.setattr(S, "ISTEMLER", tmp_path / "Prompts")
    assert len(koku.ayristir(CIKTI, BOLUM, 7)[0]) == 1
    tablo = tmp_path / "koku_koru.tsv"
    tablo.write_text("7\tşiddetli bir dehşet barındırıyordu\tkullanıcı\n", encoding="utf-8")
    bulgular, _, bilgi = koku.ayristir(CIKTI, BOLUM, 7)
    assert bulgular == [] and any("KORU" in b["not"] for b in bilgi)
    assert len(koku.ayristir(CIKTI, BOLUM, 8)[0]) == 1
    tablo.write_text("", encoding="utf-8")
    (tmp_path / "koku-7").mkdir()
    (tmp_path / "koku-7" / "inceleme.md").write_text(
        "### K1 · Ch_7 · ¶2 · KARAR · koku\n✗ Bu feryat son derece şiddetli bir dehşet barındırıyordu.\n✓ y\n"
        "[ ] kabul   [x] ret   [ ] hep\n", encoding="utf-8")
    assert koku.ayristir(CIKTI, BOLUM, 7)[0] == []


def test_koku_girdisi_butun_cumleyi_gosterir(monkeypatch):
    monkeypatch.setattr(O, "_gruplari_yukle", lambda no: {1: {"ZH": "哀嚎", "TR": "Bu feryat"}, 2: {"ZH": "邻", "TR": "x"}})
    monkeypatch.setattr(O, "_zh_gruplari", lambda no: {1: "哀嚎", 2: "邻"})
    monkeypatch.setattr(O, "_hizali_baglam", lambda *_: "ZH: 哀嚎")
    monkeypatch.setattr(O, "zh_kontrol_istemi", lambda: "ISTEM")
    monkeypatch.setattr(S, "grup_bul", lambda *_: 1)
    monkeypatch.setattr(S, "ses_blogu", lambda no, tr: "<ses_kararlari>s</ses_kararlari>")
    b = koku.ayristir(CIKTI, BOLUM, 7)[0]
    olagan = O.zh_girdi_kur(7, BOLUM, b, [], "")
    assert "sonraki grup" not in olagan and "Uygulanınca" not in olagan and "ses_kararlari" not in olagan
    monkeypatch.setattr(O, "KOKU", True)
    yeni = O.zh_girdi_kur(7, BOLUM, b, [], "")
    assert "Uygulanınca: Feryatta müthiş bir dehşet vardı." in yeni and "ses_kararlari" in yeni
    assert "ZH (sonraki grup, ¶2): 邻" in yeni and "önceki grup" not in yeni


def test_turkcesi_bos_komsu_grup_da_gosterilir(monkeypatch):
    import gruplar as G
    ham = {1: {"ZH": "一", "TR": "ilk"}, 2: {"ZH": "孤", "TR": ""}, 3: {"ZH": "三", "TR": "Dunn kapıyı usulca kapattı."}}
    monkeypatch.setattr(G, "gruplar", lambda no, ikinci: ham)
    assert sorted(O._gruplari_yukle(7)) == [1, 3]
    assert O._komsu_zh(O._zh_gruplari(7), O._gruplari_yukle(7), [], 1, "Dunn kapıyı usulca kapattı.") == (
        "\nZH (önceki grup, ¶2): 孤")


def test_bicim():
    assert koku.gecerli(CIKTI)
    assert koku.gecerli("Bulgu yok.\n")
    assert not koku.gecerli("Bölümü okudum, güzel olmuş.")
    assert not koku.gecerli(CIKTI + "\n✗ yarım kalan")


def test_sadakat_onerilerine_girer(tmp_path):
    yol = tmp_path / "1d_koku_cikti.md"
    yol.write_text(CIKTI, encoding="utf-8")
    o = okuma_onerisi.oneriler([], BOLUM, 7, yol)
    assert [(x["id"], x["no"], x["kural"]) for x in o] == [("O1", 2, f"{koku.KURAL} P3")]
    assert okuma_onerisi.oneriler([], BOLUM, 7) == []


def test_aile_ayri():
    assert S.aileler(koku.KURAL) == {"koku"}


def test_okuma_kipi_ayri_klasor(monkeypatch):
    assert O.bolum_klasoru(5).name == "Ch_5" and O.okuma_adimi() == "okuma"
    monkeypatch.setattr(O, "KOKU", True)
    assert O.bolum_klasoru(5).name == "Koku_5" and O.okuma_adimi() == "koku"
    assert O.bicim_gecerli("Bulgu yok.")


def test_hatta_sadakatten_once_kosar_ve_bicimsizse_durur(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from test_sonra_paralel import SahteBolum

    for ad, cevap, beklenen in (("iyi", CIKTI, 0), ("kotu", "Bölüm güzel.", 1)):
        klasor = tmp_path / ad
        klasor.mkdir()
        b, sira = SahteBolum(klasor), []
        asil_sadakat, asil_birlestir = b.sadakat, b.birlestir
        b.koku = lambda b=b: b._cift("1d_koku")
        b.koku_cila = lambda ham, k=klasor: k / "1d_koku_cila.md"
        b.sadakat = lambda okumalar, koku_cikti=None, f=asil_sadakat, s=sira: (s.append(koku_cikti), f(okumalar))[1]
        monkeypatch.setattr(S, "Bolum", lambda no, boy, ek=(), b=b: b)
        monkeypatch.setattr(S, "motor_sec", lambda adim, sec=None: "claude")

        def yurut(girdi, cikti, *_, adim=None, cevap=cevap, **__):
            cikti.write_text(cevap if adim == "koku" else "tamam", encoding="utf-8")
            return True

        monkeypatch.setattr(S, "yurut", yurut)
        a = SimpleNamespace(parti_boyu=6000, yanki="", kararlar=False, bastan=False, kuru=False, kesin_yok=False,
                            zincir_yeniden=False, motor=[], model=None, sure=30, ic_paralel=4)
        k, _ = S.bolum_isle(99, a, list(S.MODEL_ADIMLARI) + ["koku"], {}, cift=False, donem=False, koku_acik=True)
        assert k == beklenen
        assert sira == [klasor / "1d_koku_cila.md" if beklenen == 0 else None]
        assert (klasor / "5_birlestir_cikti.md").exists() == (beklenen == 0)


def test_sonra_cilasi_dusurur_ve_degistirir(tmp_path, monkeypatch):
    import koku_cila as C

    (tmp_path / "bolumler").mkdir()
    (tmp_path / "bolumler" / "0007.md").write_text("Bir iki üç.\n\nDört beş altı.\n\nYedi sekiz.\n", encoding="utf-8")
    monkeypatch.setattr(C.S, "BOLUMLER", tmp_path / "bolumler")
    monkeypatch.setattr(koku, "korunanlar", lambda no: [])
    ham = tmp_path / "1d_koku_cikti.md"
    ham.write_text("\n\n".join(f"✗ {e}\n✓ {y}\nG: neden\nP: 2" for e, y in
                               (("iki üç", "iki, üç"), ("beş altı", "altı beş"), ("Yedi sekiz", "Sekiz yedi"))), encoding="utf-8")

    def cila(no, maddeler, klasor, not_=""):
        assert not_ and [d["k"] for d in maddeler] == [1, 2, 3]
        return {1: {"karar": "KAL", "once": "iki, üç", "yeni": "iki, üç", "not": ""},
                2: {"karar": "DUSUR", "once": "altı beş", "yeni": "altı beş", "not": "doğal"},
                3: {"karar": "DEGISTIR", "once": "Sekiz yedi", "yeni": "Sekiz, yedi", "not": "virgül"}}

    monkeypatch.setattr(C, "bolum_cila", cila)
    metin = C.sonra_cilala(7, ham, tmp_path).read_text(encoding="utf-8")
    assert koku.gecerli(metin) and "altı beş" not in metin
    assert [(b["x"], b["v"]) for b in koku.BULGU.finditer(metin)] == [("iki üç", "iki, üç"), ("Yedi sekiz", "Sekiz, yedi")]
    ham.write_text("Bulgu yok.\n", encoding="utf-8")
    assert C.sonra_cilala(7, ham, tmp_path).read_text(encoding="utf-8") == "Bulgu yok.\n"


def test_cila_basarisizsa_ham_oneriler_kullanilir(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from test_sonra_paralel import SahteBolum

    b, sira = SahteBolum(tmp_path), []
    asil = b.sadakat
    b.koku = lambda: b._cift("1d_koku")
    b.sadakat = lambda okumalar, koku_cikti=None: (sira.append(koku_cikti), asil(okumalar))[1]

    def bozuk(ham):
        raise RuntimeError("kota")

    b.koku_cila = bozuk
    monkeypatch.setattr(S, "Bolum", lambda no, boy, ek=(): b)
    monkeypatch.setattr(S, "motor_sec", lambda adim, sec=None: "claude")
    monkeypatch.setattr(S, "yurut", lambda g, c, *_, adim=None, **__: bool(
        c.write_text(CIKTI if adim == "koku" else "tamam", encoding="utf-8")))
    a = SimpleNamespace(parti_boyu=6000, yanki="", kararlar=False, bastan=False, kuru=False, kesin_yok=False,
                        zincir_yeniden=False, motor=[], model=None, sure=30, ic_paralel=4)
    assert S.bolum_isle(99, a, list(S.MODEL_ADIMLARI) + ["koku"], {}, cift=False, donem=False, koku_acik=True)[0] == 0
    assert sira == [tmp_path / "1d_koku_cikti.md"]


def test_hafif_tarama_yalniz_p3(monkeypatch):
    cikti = CIKTI.split("✗ Dunn")[0] + "✗ Klein kapıyı açtı.\n✓ Klein kapıyı araladı.\nG: duraksatıyor\nP: 2\n"
    assert len(koku.ayristir(cikti, BOLUM, 7)[0]) == 2
    monkeypatch.setenv("LOTM_KOKU_HAFIF", "1")
    bulgular, _, bilgi = koku.ayristir(cikti, BOLUM, 7)
    assert [d["puan"] for d in bulgular] == [3]
    assert "hafif tarama" in bilgi[0]["not"]
