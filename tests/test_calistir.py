# -*- coding: utf-8 -*-
"""
calistir.sh -- gercek betik, bash alt sureciyle, sentetik depoda.

calistir.sh Reports/'u betigin yanina yazar; gercek klasore dokunmamak icin
betik klasoru her test icin tmp_path'e KOPYALANIR (Reports, .git, onbellek,
tests haric). LOTM_RAPOR gibi bir anahtar yetmezdi: Python betiklerinin kendi
varsayilan yazma yerleri de olabilir; kopyada hepsi tmp_path icinde kalir.
'hepsi' ilk adimda pytest calistirir: LOTM_TEST_ATLA=1 ile ozyineleme kesilir.
"""

import fcntl
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys

import pytest
from conftest import BETIKLER, en_korpus, zh_korpus
from lotm import SON_BOLUM

from test_zincir import dolu_depo as _dolu  # noqa: F401  (fixture)
from test_zincir import EN_BOLUMLER

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash yok")

ADIMLAR = ["test", "kontrol", "takvim", "tarama", "etiket", "denetim", "lint",
           "bicim", "sapka", "toplu", "dua", "belgeler", "ciltler", "dogrula"]
ANSI = re.compile(r"\x1b\[[0-9;]*m")


@pytest.fixture
def depo_tam(_dolu):
    """Numaralı bölüm dosyaları ve etiketleme için tam İngilizce kaynak."""
    for p in (_dolu / "Imperium34.github.io/_chapters").glob("bolum-*.md"):
        p.rename(p.with_name(f"{int(p.stem[6:]):04d}.md"))
    # takvim.yml ve Cince kaynak: yoksa takvim (cikis 2) ve toplu HATA verir;
    # gercek bir kurulumda ikisi de vardir.
    (_dolu / "Imperium34.github.io/_data/takvim.yml").write_text(
        'saat: "20:00:00 +0300"\ndonemler:\n  - {baslangic: 1, gunler: [çarşamba, cumartesi]}\n',
        encoding="utf-8")
    (_dolu / "Source/Lord_of_the_Mysteries_Chinese.txt").write_text(
        zh_korpus([30]), encoding="utf-8")
    en_bolumler = {b[0]: b for b in EN_BOLUMLER}
    (_dolu / "Source/LotM_Volumes/Volume_1_Clown.txt").write_text(
        en_korpus(en_bolumler.get(no, (no, "Test", ["A test chapter."]))
                  for no in range(1, SON_BOLUM + 1)), encoding="utf-8")
    istem = _dolu / "Tools/Prompts/zincir-okuma-istemi.md"
    istem.parent.mkdir(parents=True, exist_ok=True)
    istem.write_text("HAFTALIK İSTEM", encoding="utf-8")
    bolum_xii = "# XII. Frozen Lines"
    kelimeler = (BETIKLER.parent / "Tools/words.md").read_text(encoding="utf-8")
    (istem.parent.parent / "words.md").write_text(
        bolum_xii + kelimeler.split(bolum_xii, 1)[1], encoding="utf-8")
    return _dolu


@pytest.fixture
def betikler(tmp_path):
    hedef = tmp_path / "betikler"
    shutil.copytree(
        BETIKLER, hedef,
        ignore=shutil.ignore_patterns("Reports", ".git", "__pycache__", ".pytest_cache", "tests"))
    return hedef


def _calistir(betikler, kok, *arg, ortam=None, **kw):
    env = dict(os.environ, LOTM_KOK=str(kok), LOTM_TEST_ATLA="1")
    env.pop("LOTM_HEPSI_KATI", None)
    env.pop("LOTM_KELIMELER", None)
    env.update(ortam or {})
    s = subprocess.run(["bash", str(betikler / "calistir.sh"), *arg],
                       capture_output=True, text=True, env=env, timeout=120, **kw)
    s.cikti = ANSI.sub("", s.stdout)  # sira: stdout; stderr ayri (s.stderr)
    return s


def test_tanitim_fikir_onay_ve_toplu_yapim(betikler, tmp_path):
    kok = tmp_path / "depo"
    for prompt_adi in ("lotm_tanitim_fikir.md", "lotm_tanitim_yapim.md"):
        istem = kok / "Tools/Prompts" / prompt_adi
        istem.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BETIKLER.parent / "Tools/Prompts" / prompt_adi, istem)
    bolumler = kok / "Imperium34.github.io/_chapters"
    bolumler.mkdir(parents=True)
    pasaj = "Fayton durdu.\n\nYol hâlâ uzundu."
    for no in (1, 2):
        (bolumler / f"{no:04}.md").write_text(
            f"---\ndate: 2000-01-01 20:00:00 +0300\n---\n\n{pasaj}\n", encoding="utf-8",
        )
    alinti = {
        "kimlik": "fayton", "baslik": "Fayton", "fikir": "Tek cümlelik durak.", "ilgi": "Kuru mizah.",
        "dizi": "Romandan Manzaralar", "bicim": "karusel", "spoiler": 1,
        "arastirma_eforu": "dusuk", "yapim_eforu": "dusuk", "arka_plan": "backgrounds_slide1/1.png",
        "kaynaklar": [{"bolum": 1, "alinti": pasaj}],
    }
    video = {k: v for k, v in alinti.items() if k != "arka_plan"}
    siraze = dict(video, kimlik="siraze", bicim="video", sablon="siraze",
                  ekran={"giris": "Giriş", "sonuc": "Sonuç", "atif": "Bölüm 1"})
    ozel = dict(video, kimlik="yol", bicim="video", yapim_eforu="orta", spoiler=2,
                kaynaklar=[{"bolum": 2, "alinti": "Fayton durdu."}])
    (kok / "fikir.json").write_text(json.dumps([alinti, siraze, ozel], ensure_ascii=False), encoding="utf-8")
    motor = kok / "motor.py"
    motor.write_text(f'''import json, sys
from pathlib import Path

istem = sys.stdin.read()
arg = sys.argv[1:]
gunluk_yolu = Path({str(tmp_path / "cagrilar.jsonl")!r})
with gunluk_yolu.open("a", encoding="utf-8") as gunluk:
    gunluk.write(json.dumps({{"arg": arg, "cwd": str(Path.cwd()), "istem": istem}}) + "\\n")
if "--output-last-message" in arg:
    # Ajan sahne dosyalarını doğrudan izole çalışma klasörüne yazar
    Path("dizgi.css").write_text("main {{ background: #15110f; }}\\n", encoding="utf-8")
    Path("video.html").write_text(
        '<link rel="stylesheet" href="kadraj.css"><link rel="stylesheet" href="dizgi.css">'
        '<main data-sure="1"><p data-okunur>Fayton durdu.</p></main>',
        encoding="utf-8",
    )
    Path("paylasim.json").write_text(json.dumps({{"video_betimleme": "Özel sahne betimlemesi."}}), encoding="utf-8")
    cikti = Path(arg[arg.index("--output-last-message") + 1])
    cikti.write_text("Sahne dosyaları yazıldı.", encoding="utf-8")
else:
    print(Path({str(kok / "fikir.json")!r}).read_text(encoding="utf-8"))
''', encoding="utf-8")
    rapor = tmp_path / "rapor"
    komut = shlex.join([sys.executable, str(motor)])
    ortam = {"LOTM_TANITIM_RAPOR": str(rapor), "LOTM_CLAUDE": komut, "LOTM_CODEX": komut,
             "LOTM_KOTA_DOLU": ""}

    def tanitim(*args, kod=0):
        s = _calistir(betikler, kok, "tanitim", *args, ortam=ortam)
        assert s.returncode == kod, (s.cikti, s.stderr)
        return s

    def cagrilar():
        return [json.loads(x) for x in (tmp_path / "cagrilar.jsonl").read_text(encoding="utf-8").splitlines()]

    tanitim("fikir", "--bolum", "1-2", "--terim", "Fayton", "--konu", "Kuru mizah", "--dizi",
            "Romandan Manzaralar", "--sayi", "3", "--arastirma-eforu", "dusuk", "--yapim-eforu", "dusuk,orta",
            "--ad", "deneme", "--motor", "claude", "--model", "fikir-modeli")
    assert "fikir-modeli" in cagrilar()[0]["arg"]
    assert "Read,Glob,Grep" in cagrilar()[0]["arg"]
    assert '"Kuru mizah"' in cagrilar()[0]["istem"] and '"Fayton"' in cagrilar()[0]["istem"]
    assert "fayton · bekliyor" in tanitim("incele", "--parti", "deneme").cikti
    assert "onay kaydı bulunamadı" in tanitim("uret", "fayton", "--yalniz-html", kod=1).stderr
    assert "Teyit edilen sınır 1" in tanitim("onayla", "fayton", "yol", "--son-yayim", "1", kod=1).stderr
    assert not (rapor / "tanitim").exists()
    assert len(cagrilar()) == 1

    tanitim("onayla", "fayton", "siraze", "yol", "--son-yayim", "2")
    assert "İnceleme bekleyen fikir yok" in tanitim("incele").cikti
    tanitim("uret", "fayton", "siraze", "yol", "--yalniz-html", "--motor", "codex", "--model", "yapim-modeli")
    ilk, son = cagrilar()
    assert "yapim-modeli" in son["arg"] and "workspace-write" in son["arg"] and '"kimlik": "yol"' in son["istem"]
    assert son["cwd"].endswith("/sahne")
    assert pasaj in (rapor / "tanitim/fayton/v1/slayt-01.html").read_text(encoding="utf-8")
    assert (rapor / "tanitim/fayton/v1/kapanis.html").is_file()
    assert "Esrarın Hükümdarı" in (rapor / "tanitim/fayton/v1/paylasim.md").read_text(encoding="utf-8")
    assert (rapor / "tanitim/yol/v1/dizgi.css").is_file()
    assert "Özel sahne betimlemesi." in (rapor / "tanitim/yol/v1/paylasim.md").read_text(encoding="utf-8")
    assert "Bölüm 1" in (rapor / "tanitim/siraze/v1/video.html").read_text(encoding="utf-8")
    siraze_paket = rapor / "tanitim/siraze/v1"
    assert 'data-sure="4"' in (siraze_paket / "kapanis.html").read_text(encoding="utf-8")
    assert "x 120–840 · y 280–1220" in (siraze_paket / "onizleme.html").read_text(encoding="utf-8")
    assert "kilavuz" not in (siraze_paket / "video.html").read_text(encoding="utf-8")
    assert "video.html" in tanitim("ciktilar", "yol").cikti
    assert "paylasim.md" in tanitim("ciktilar", "yol").cikti
    assert "yol · kabul" in tanitim("arsiv").cikti
    tanitim("uret", "yol", "--yalniz-html", kod=1)
    assert cagrilar() == [ilk, son]


def _tablo(cikti):
    """Ozet satirlari: {ad: (durum, cikis, sure, bulgu)}, sirayla."""
    assert "--- ADIM OZETI ---" in cikti
    govde = cikti.split("--- ADIM OZETI ---")[1].strip().splitlines()
    assert govde[0].split() == ["adim", "durum", "cikis", "sure", "bulgu"]
    satirlar = {}
    for s in govde[1:]:
        p = s.split()
        if len(p) != 5:
            break
        satirlar[p[0]] = tuple(p[1:])
    return satirlar


def test_hepsi_cikis_0_ve_tablo_sirayla(depo_tam, betikler):
    s = _calistir(betikler, depo_tam)
    assert s.returncode == 0, s.cikti[-2000:]
    t = _tablo(s.cikti)
    assert list(t) == ADIMLAR
    for ad, (durum, kod, sure, bulgu) in t.items():
        assert durum in {"tamam", "bulgu", "ATLANDI", "HATA"}, ad
        assert kod.isdigit() and re.fullmatch(r"\d+s", sure), ad
    assert s.cikti.rstrip().endswith("bitti.")
    assert "\x1b" not in s.stdout


def test_atlanan_adimlar(depo_tam, betikler):
    shutil.rmtree(depo_tam / "Source")
    t = _tablo(_calistir(betikler, depo_tam, "hepsi").cikti)
    assert t["test"][:2] == ("ATLANDI", "1")  # LOTM_TEST_ATLA
    assert t["tarama"][:2] == ("ATLANDI", "1")  # Source yok
    assert t["etiket"][:2] == ("ATLANDI", "1")  # rapor.tsv yok


def _bulgu_sayisi(betikler, ad):
    dosya = betikler / "Reports/bulgular" / f"{ad}.tsv"
    return len([x for x in dosya.read_text(encoding="utf-8").splitlines() if x])


def test_bulgulu_adim_bulgu_ve_sayi(depo_tam, betikler):
    # TR_BOLUMLER[2]'de ",\" dedi" bicimi var: bicim_denetle HATA bulur (cikis 1).
    s = _calistir(betikler, depo_tam, "hepsi")
    assert s.returncode == 0
    t = _tablo(s.cikti)
    n = _bulgu_sayisi(betikler, "bicim")
    assert n > 0
    assert t["bicim"] == ("bulgu", "1", t["bicim"][2], str(n))
    # Takvim de bulgu bildirir (basliksiz bolumler) ve kendi dosyasini sayar.
    assert t["takvim"][0] == "bulgu"
    assert t["takvim"][3] == str(_bulgu_sayisi(betikler, "takvim"))


def test_temiz_adim_tamam(depo_tam, betikler):
    t = _tablo(_calistir(betikler, depo_tam, "hepsi").cikti)
    assert t["lint"] == ("tamam", "0", t["lint"][2], "0")
    assert t["tarama"][:2] == ("tamam", "0")
    assert t["tarama"][3] == "-"  # bulgu dosyasi yazmayan adim
    assert t["toplu"][0] == "tamam" and t["toplu"][3] == str(_bulgu_sayisi(betikler, "toplu"))


def test_dua_raporu_bulguyla_zinciri_durdurmaz(depo_tam, betikler):
    kaynak = depo_tam / "Source/Lord_of_the_Mysteries_Chinese.txt"
    kaynak.write_text(kaynak.read_text(encoding="utf-8").replace(
        "这是第1卷第1章的正文。", "“不可试探神！”"), encoding="utf-8")

    sonuc = _calistir(betikler, depo_tam, "dua", "1", "2")
    assert sonuc.returncode == 0, sonuc.stderr
    rapor = betikler / "Reports/dua.txt"
    onceki = rapor.read_bytes()
    assert onceki.decode().startswith("# Dua kalıpları · 2 bölüm\n")
    assert "İNCELE" in onceki.decode()

    basarisiz = _calistir(betikler, depo_tam, "dua", "9999")
    assert basarisiz.returncode != 0
    assert rapor.read_bytes() == onceki

    kati = _calistir(betikler, depo_tam, "hepsi", "--kati")
    assert kati.returncode == 0, kati.cikti
    assert _tablo(kati.cikti)["dua"][:2] == ("tamam", "0")
    assert "İNCELE" in rapor.read_text(encoding="utf-8")


def test_eski_bulgu_dosyasi_sayilmaz(depo_tam, betikler):
    """Adim calismadiysa onceki calistirmanin bulgu dosyasi tabloya girmez."""
    b = betikler / "Reports/bulgular"
    b.mkdir(parents=True)
    (b / "lint.tsv").write_text("a\tb\nc\td\n", encoding="utf-8")
    old = (b / "lint.tsv").stat()
    os.utime(b / "lint.tsv", (old.st_atime - 100, old.st_mtime - 100))
    # lint'in betigini coktur: dosya yazilmaz
    (betikler / "lint/sozluk_lint.py").write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    t = _tablo(_calistir(betikler, depo_tam, "hepsi").cikti)
    assert t["lint"][:2] == ("HATA", "3")
    assert t["lint"][3] == "-"


@pytest.fixture
def python_stub(tmp_path):
    """PATH'in basinda, yalniz kapi_denetle.py'yi coktuguren python3."""
    d = tmp_path / "stub"
    d.mkdir()
    gercek = shutil.which("python3")
    s = d / "python3"
    s.write_text(f'#!/bin/bash\ncase "$*" in *kapi_denetle.py*) exit 7;; esac\nexec "{gercek}" "$@"\n')
    s.chmod(s.stat().st_mode | stat.S_IEXEC)
    return d


def test_kati_degisken_hata_ile_1(depo_tam, betikler, python_stub):
    yol = f"{python_stub}{os.pathsep}{os.environ['PATH']}"
    s = _calistir(betikler, depo_tam, "hepsi", ortam={"PATH": yol})
    assert s.returncode == 0
    assert _tablo(s.cikti)["tarama"][:2] == ("HATA", "7")
    k = _calistir(betikler, depo_tam, "hepsi", "--kati", ortam={"PATH": yol})
    assert k.returncode == 1
    assert _tablo(k.cikti)["tarama"][:2] == ("HATA", "7")


def test_kati_degisken_bulgu_ve_atlandi_icin_1_degil(depo_tam, betikler):
    # varsayilan depoda: test ATLANDI (anahtar), bicim/takvim/kontrol bulgu
    s = _calistir(betikler, depo_tam, "hepsi", ortam={"LOTM_HEPSI_KATI": "1"})
    t = _tablo(s.cikti)
    durumlar = {v[0] for v in t.values()}
    assert {"ATLANDI", "bulgu"} <= durumlar and "HATA" not in durumlar, t
    assert s.returncode == 0


def test_bilinmeyen_komut_kullanimi(depo_tam, betikler):
    s = _calistir(betikler, depo_tam, "yok-boyle-bir-komut")
    assert s.returncode == 1
    for ad in ("kaynak", "kiyas", "sayi"):
        assert f"./calistir.sh {ad}" in s.stderr
    assert not (betikler / "Reports").exists()


@pytest.mark.parametrize("arg", [("--help",), ("ciltler", "--help"), ("dua", "--help"),
                                 ("hepsi", "--otomatik", "--help")])
def test_yardim_depo_ve_rapor_dizini_gerektirmez(tmp_path, betikler, arg):
    s = _calistir(betikler, tmp_path / "olmayan", *arg)
    assert s.returncode == 0 and "--kuru" in s.stdout
    assert not (betikler / "Reports").exists()


@pytest.mark.parametrize("arg", [
    ("hepsi", "--kru"),
    ("hepsi", "--otomatik", "--model"),
    ("hepsi", "--otomatik", "--motor", "olmayan"),
    ("hepsi", "--otomatik", "--sure", "0"),
    ("ciltler", "--yaz", "--kuru"),
    ("dua", "43", "yanlis"),
    ("etiket", "--kuru"),
])
def test_hatali_secenekler_yazmadan_reddedilir(depo_tam, betikler, arg):
    sozluk = depo_tam / "Imperium34.github.io/_data/sozluk.yml"
    once = sozluk.read_bytes()
    s = _calistir(betikler, depo_tam, *arg)
    assert s.returncode in (1, 2) and s.stderr
    assert not (betikler / "Reports").exists()
    assert not (sozluk.parent / "ciltler.yml").exists()
    assert sozluk.read_bytes() == once


def test_test_kipi_pytest_secenegi_iletir(tmp_path, betikler):
    testler = betikler / "tests"
    testler.mkdir()
    (testler / "test_ornek.py").write_text("def test_secilen(): pass\ndef test_diger(): assert False\n")
    sonuc = _calistir(betikler, tmp_path / "olmayan", "test", "-k", "secilen",
                      ortam={"LOTM_TEST_ATLA": ""})
    assert sonuc.returncode == 0, sonuc.stdout + sonuc.stderr
    assert "1 passed, 1 deselected" in sonuc.stdout
    assert not (betikler / "Reports").exists()


def test_bolum_bos_chapters_nedenini_yazar(depo, betikler):
    s = _calistir(betikler, depo, "bolum")
    assert s.returncode == 1
    assert "numaralı bölüm dosyası yok" in s.stderr


def test_bolum_numarasiz_gercek_dosyayi_secer(depo_tam, betikler):
    (depo_tam / "Imperium34.github.io/_chapters/9999.md").mkdir()
    sonuc = _calistir(betikler, depo_tam, "bolum")
    assert "en son bolum: 21" in sonuc.stdout
    assert (betikler / "Reports/bolum/Ch_21.txt").is_file()


def test_kaynak_python_betigine_gider(depo, betikler):
    # kaynak_denetle.py bu kopyada olmayabilir; her halde Python'a ulasilir.
    s = _calistir(betikler, depo, "kaynak")
    if (betikler / "kaynak_denetle.py").exists():
        assert s.returncode in (0, 1, 2)
    else:
        assert s.returncode == 2 and "kaynak_denetle.py" in s.stderr


@pytest.mark.parametrize("no", ["abc", "0000", "18446744073709551617"])
def test_bolum_gecersiz_numara_reddedilir(depo_tam, betikler, no):
    s = _calistir(betikler, depo_tam, "bolum", no)
    assert s.returncode == 1 and "geçersiz bölüm numarası" in s.stderr
    assert not (betikler / "Reports").exists()


def test_bolum_analiz_hatasinda_cikis_2(depo_tam, betikler, tmp_path):
    kok = tmp_path / "stub"
    kok.mkdir()
    python = kok / "python3"
    python.write_text('#!/bin/bash\ncase "$1" in */bolum_analiz.py) exit 2;; esac\nexit 0\n')
    python.chmod(python.stat().st_mode | stat.S_IEXEC)
    s = _calistir(betikler, depo_tam, "bolum", "1",
                  ortam={"PATH": f"{kok}{os.pathsep}{os.environ['PATH']}"})
    assert s.returncode == 2 and "[bolum cikis=2]" in s.cikti
    rapor = betikler / "Reports" / "bolum" / "Ch_1.txt"
    assert "[bolum cikis=2]" in rapor.read_text()


def test_kontrol_cokmesi_bulgu_degil_hata_sayilir(depo_tam, betikler, tmp_path):
    d = tmp_path / "stub_k"
    d.mkdir()
    gercek = shutil.which("python3")
    st = d / "python3"
    st.write_text(f'#!/bin/bash\ncase "$*" in *"lotm.py kontrol"*) exit 2;; esac\nexec "{gercek}" "$@"\n')
    st.chmod(st.stat().st_mode | stat.S_IEXEC)
    yol = f"{d}{os.pathsep}{os.environ['PATH']}"
    s = _calistir(betikler, depo_tam, "hepsi", ortam={"PATH": yol, "LOTM_HEPSI_KATI": "1"})
    assert s.returncode == 1
    assert _tablo(s.cikti)["kontrol"][:2] == ("HATA", "2")


def test_dogrula_numarasiz_bolumde_zinciri_kesmez(_dolu, betikler):
    # _dolu'da bolum-001.md var, NNNN.md yok: dogrula ATLANDI demeli, 10# hatasiyla cokmemeli.
    (_dolu / "Imperium34.github.io/_data/takvim.yml").write_text(
        'saat: "20:00:00 +0300"\ndonemler:\n  - {baslangic: 1, gunler: [çarşamba, cumartesi]}\n',
        encoding="utf-8")
    s = _calistir(betikler, _dolu, "hepsi")
    assert s.returncode == 0
    assert _tablo(s.cikti)["dogrula"][:2] == ("ATLANDI", "1")


def test_takvim_ek_argumani_iletir(depo_tam, betikler):
    s = _calistir(betikler, depo_tam, "takvim", "--bolum", "1")
    assert s.returncode in (0, 1)
    assert "fark [takvim]" not in s.cikti  # tek bolum kipinde fark yazilmaz


def test_basarisiz_adim_atlandi_demez(depo_tam, betikler, python_stub):
    yol = f"{python_stub}{os.pathsep}{os.environ['PATH']}"
    s = _calistir(betikler, depo_tam, "hepsi", ortam={"PATH": yol})
    assert "tarama basarisiz" in s.cikti and "tarama atlandi" not in s.cikti


def test_otomatik_zincir_hatasinda_duzeltmeler_baslamaz(depo_tam, betikler, python_stub):
    isaret = betikler / "duzeltme_basladi"
    (betikler / "duzelt.py").write_text(
        f"from pathlib import Path\nPath({str(isaret)!r}).touch()\n")
    yol = f"{python_stub}{os.pathsep}{os.environ['PATH']}"
    sonuc = _calistir(betikler, depo_tam, "hepsi", "--otomatik", ortam={"PATH": yol})
    assert sonuc.returncode == 1
    assert _tablo(sonuc.cikti)["tarama"][:2] == ("HATA", "7")
    assert not isaret.exists()
    haftalik = betikler / "Reports/haftalik"
    kayit, = haftalik.glob("*_zincir.txt")
    assert _tablo(kayit.read_text(encoding="utf-8"))["tarama"][:2] == ("HATA", "7")
    assert not list(haftalik.glob("*.md"))


def test_otomatik_zincir_eslesmeyen_elle_etikette_sozlugu_yazmaz(depo_tam, betikler):
    sozluk = depo_tam / "Imperium34.github.io/_data/sozluk.yml"
    once = sozluk.read_bytes()

    sonuc = _calistir(betikler, depo_tam, "hepsi", "--otomatik", "--motor=claude",
                      ortam={"LOTM_CLAUDE": "/bin/false"})

    assert sonuc.returncode == 1
    assert _tablo(sonuc.cikti)["etiket"][:2] == ("HATA", "1")
    assert "Elle karar anahtarları sözlükte eşleşmedi" in sonuc.cikti
    assert sozluk.read_bytes() == once


def test_zincir_basarisiz_veya_bos_taramadan_etiketlemez(depo_tam, betikler, python_stub):
    rapor = betikler / "Reports"
    rapor.mkdir()
    eski_tsv = rapor / "rapor.tsv"
    eski_tsv.write_text("terim\tguven\tbolum\nClown\tyok\t\n")
    sozluk = depo_tam / "Imperium34.github.io/_data/sozluk.yml"
    once = sozluk.read_bytes()
    yol = f"{python_stub}{os.pathsep}{os.environ['PATH']}"
    basarisiz = _calistir(betikler, depo_tam, "hepsi", ortam={"PATH": yol})
    assert _tablo(basarisiz.cikti)["etiket"][:2] == ("ATLANDI", "1")
    for dosya in (depo_tam / "Source/LotM_Volumes").glob("*.txt"):
        dosya.unlink()
    bos = _calistir(betikler, depo_tam, "hepsi")
    assert _tablo(bos.cikti)["tarama"][:2] == ("HATA", "2")
    assert _tablo(bos.cikti)["etiket"][:2] == ("ATLANDI", "1")
    assert sozluk.read_bytes() == once
    assert "Clown\tyok" in eski_tsv.read_text()
    assert not list(rapor.glob("sozluk-*.yedek.yml"))


def test_etiket_degisen_girdi_ve_basarisiz_taramadan_sonra_yazmaz(depo_tam, betikler, python_stub):
    rapor = betikler / "Reports"
    sozluk = depo_tam / "Imperium34.github.io/_data/sozluk.yml"
    once = sozluk.read_bytes()
    kaynak, = (depo_tam / "Source/LotM_Volumes").glob("*.txt")
    tam = kaynak.read_text(encoding="utf-8")
    assert _calistir(betikler, depo_tam, "tarama").returncode == 0
    tsv = (rapor / "rapor.tsv").read_bytes()

    kaynak.write_text(en_korpus(EN_BOLUMLER), encoding="utf-8")
    sonuc = _calistir(betikler, depo_tam, "etiket")
    assert sonuc.returncode == 2 and "girdiler veya rapor değişti" in sonuc.stdout
    sonuc = _calistir(betikler, depo_tam, "tarama")
    assert sonuc.returncode == 2 and "İngilizce ciltler" in sonuc.stderr
    assert (rapor / "rapor.tsv").read_bytes() == tsv

    kaynak.write_text(tam, encoding="utf-8")
    assert _calistir(betikler, depo_tam, "tarama").returncode == 0
    yol = f"{python_stub}{os.pathsep}{os.environ['PATH']}"
    assert _calistir(betikler, depo_tam, "tarama", ortam={"PATH": yol}).returncode == 7
    assert _calistir(betikler, depo_tam, "etiket").returncode == 1
    assert sozluk.read_bytes() == once
    assert not list(rapor.glob("sozluk-*.yedek.yml"))

    assert _calistir(betikler, depo_tam, "tarama").returncode == 0
    assert _calistir(betikler, depo_tam, "etiket").returncode == 0
    yedek, = rapor.glob("sozluk-*.yedek.yml")
    assert yedek.read_bytes() == once and sozluk.read_bytes() != once


@pytest.mark.parametrize(("arg", "kilit", "mesaj"), [
    (("tarama",), ".tarama.lock", "tarama kilidi alınamadı"),
    (("hepsi", "--otomatik"), "haftalik/.haftalik.lock", "haftalık zincir zaten çalışıyor"),
])
def test_cakisan_calistirma_kilidi_beklemeden_doner(depo_tam, betikler, arg, kilit, mesaj):
    kilit_yolu = betikler / "Reports" / kilit
    kilit_yolu.parent.mkdir(parents=True)
    with kilit_yolu.open("a") as dosya:
        fcntl.flock(dosya, fcntl.LOCK_EX)
        sonuc = _calistir(betikler, depo_tam, *arg)
    assert sonuc.returncode == 2 and mesaj in sonuc.stderr
    assert not list(kilit_yolu.parent.glob("*.txt"))


def test_otomatik_kuru_tum_zincire_gecer(depo_tam, betikler):
    model = betikler / "sahte-model.sh"
    model.write_text('#!/bin/bash\n[[ "$*" == *"--model deneme"* ]] || exit 9\nprintf "Sahte rapor\\n"\n')
    model.chmod(0o755)
    sozluk = depo_tam / "Imperium34.github.io/_data/sozluk.yml"
    once = sozluk.read_bytes()
    sonuc = _calistir(betikler, depo_tam, "hepsi", "--kuru", "--model=deneme", "--otomatik",
                      ortam={"LOTM_CLAUDE": str(model), "LOTM_MOTOR_ZINCIR": "claude"})
    assert sonuc.returncode == 0, sonuc.cikti + sonuc.stderr
    assert _tablo(sonuc.cikti)["tarama"][:2] == ("tamam", "0")
    assert _tablo(sonuc.cikti)["etiket"][:2] == ("ATLANDI", "1")
    assert sozluk.read_bytes() == once
    assert not (betikler / "Reports/son").exists()
    assert not (betikler / "Reports/rapor.tsv").exists()
    assert (betikler / "Reports/kuru/rapor.tsv").exists()
    assert list((betikler / "Reports/haftalik/kuru").glob("*_zincir.txt"))


def test_kati_bozuk_kural_dosyasini_bulgu_saymaz(depo_tam, betikler):
    (betikler / "lint/lint-kurallari.yml").write_text("kural: [\n")
    sonuc = _calistir(betikler, depo_tam, "hepsi", ortam={"LOTM_HEPSI_KATI": "1"})
    assert sonuc.returncode == 1
    t = _tablo(sonuc.cikti)
    assert t["lint"][:2] == ("HATA", "2") and t["lint"][3] == "-"
    assert t["denetim"][:2] == ("HATA", "2")


def test_durum_depo_yokken_de_yazmadan_hazirligi_gosterir(tmp_path, betikler):
    sonuc = _calistir(betikler, tmp_path / "olmayan-proje", "durum", "61")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "terim dökümü eksik · ayrılmış dizin eksik" in sonuc.cikti
    assert re.search(r"^Şablon\s+dosya eksik$", sonuc.cikti, re.M)
    assert re.search(r"^Sıradaki\s+\./calistir\.sh once 61$", sonuc.cikti, re.M)
    assert not (betikler / "Reports").exists()


def test_durum_hazirlik_ve_sablon_denetiminde_eksik_ve_eskimisi_ayirir(tmp_path, betikler):
    kok = tmp_path / "LotM"
    sablonlar = kok / "Tools/Schemas"
    sablonlar.mkdir(parents=True)
    (sablonlar / "Ch_61.md").write_text("# Şablon\n", encoding="utf-8")
    hazirlik = betikler / "Reports/hazirlik"
    hazirlik.mkdir(parents=True)
    dokum = hazirlik / "Ch_61_terimler.md"
    dokum.write_text("# Terimler\n", encoding="utf-8")
    os.utime(dokum, (1, 1))
    (hazirlik / "ayrilmis_dizin.md").write_text("# Ayrılmışlar\n", encoding="utf-8")

    sonuc = _calistir(betikler, kok, "durum", "61")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "terim dökümü eskimiş · ayrılmış dizin güncel" in sonuc.cikti
    assert "Ch_61.md var · denetim raporu eksik" in sonuc.cikti

    denetim = betikler / "Reports/once/Ch_61/sablon_denetimi.md"
    denetim.parent.mkdir(parents=True)
    denetim.write_text("0 HATA, 2 UYARI\n", encoding="utf-8")
    os.utime(denetim, (1, 1))
    sonuc = _calistir(betikler, kok, "durum", "61")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "Ch_61.md var · denetim raporu eskimiş" in sonuc.cikti

    denetim.touch()
    dokum.touch()
    sonuc = _calistir(betikler, kok, "durum", "61")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "terim dökümü güncel · ayrılmış dizin güncel" in sonuc.cikti
    assert "Ch_61.md var · denetim güncel (0 hata, 2 uyarı)" in sonuc.cikti
    assert re.search(r"^Sıradaki\s+\./calistir\.sh cevir 61$", sonuc.cikti, re.M)


def test_durum_numarasiz_acik_incelemeyi_bulur_ve_denetimi_atlar(tmp_path, betikler):
    kok = tmp_path / "LotM"
    bolumler = kok / "Imperium34.github.io/_chapters"
    bolumler.mkdir(parents=True)
    rapor = tmp_path / "sonra"
    for no, yil, kabul in [(1, 2000, "x"), (2, 2099, "x"), (3, 2000, " "), (4, 2099, " ")]:
        (bolumler / f"{no:04d}.md").write_text(
            f"---\ndate: {yil}-01-01 20:00:00 +0300\n---\n\nMetin.\n", encoding="utf-8")
        klasor = rapor / f"Ch_{no}"
        klasor.mkdir(parents=True)
        (klasor / "5_inceleme.md").write_text(
            f"## 1. İnceleme\n### K1 · ¶1 · ÖNERİ · TEST\n[{kabul}] kabul [ ] ret [ ] hep\n",
            encoding="utf-8")
    (rapor / "Ch_2/5_kararlar.json").write_text("{}", encoding="utf-8")
    ortam = {"LOTM_SONRA_RAPOR": str(rapor)}

    sonuc = _calistir(betikler, kok, "durum", ortam=ortam)
    assert sonuc.returncode == 0, sonuc.stderr
    assert "# Bölüm 3\n" in sonuc.cikti
    assert "1 işaretsiz madde" in sonuc.cikti
    assert re.search(r"^Sıradaki\s+\./calistir\.sh incele 3$", sonuc.cikti, re.M)
    assert "Bölüm denetimi" not in sonuc.cikti
    assert not (betikler / "Reports").exists()

    sonuc = _calistir(betikler, kok, "durum", "2", ortam=ortam)
    assert sonuc.returncode == 0, sonuc.stderr
    assert "tamamlandı · kararlar işlendi" in sonuc.cikti
    assert re.search(r"^Bölüm denetimi\s+rapor eksik$", sonuc.cikti, re.M)
    assert "Denetim komutu  ./calistir.sh bolum 2" in sonuc.cikti
    assert "Sıradaki" not in sonuc.cikti


def test_durum_inceleme_raporu_ve_kararlari_ayirir(tmp_path, betikler):
    kok = tmp_path / "LotM"
    bolumler = kok / "Imperium34.github.io/_chapters"
    bolumler.mkdir(parents=True)
    (bolumler / "0001.md").write_text("---\ndate: 2000-01-01\n---\n\nMetin.\n", encoding="utf-8")
    klasor = betikler / "Reports/sonra/Ch_1"
    klasor.mkdir(parents=True)
    (klasor / "DURUM.md").write_text(
        "TAMAM   okuma\nBEKLIYOR   sadakat\nESKIMIS   triyaj\nHATA   dönem\n", encoding="utf-8")

    sonuc = _calistir(betikler, kok, "durum", "1")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "inceleme dosyası eksik · son model koşusu (1 tamam, 1 çıktı bekliyor, 1 eskimiş, 1 hata)" in sonuc.cikti
    assert re.search(r"^Sıradaki\s+\./calistir\.sh sonra 1 --otomatik$", sonuc.cikti, re.M)

    inceleme = klasor / "5_inceleme.md"
    acik = "## İnceleme\n### K1 · ¶1 · ÖNERİ · TEST\n✗ Metin.\n✓ Yeni metin.\n[x] kabul [ ] ret [ ] hep\n"
    inceleme.write_text(acik + "Ön: önerilen kabul\n", encoding="utf-8")
    sonuc = _calistir(betikler, kok, "durum")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "rapor hazır · 1 ön işaretli madde onay bekliyor" in sonuc.cikti
    assert re.search(r"^Sıradaki\s+\./calistir\.sh incele 1$", sonuc.cikti, re.M)

    inceleme.write_text(acik, encoding="utf-8")
    sonuc = _calistir(betikler, kok, "durum")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "rapor hazır · 1 işaretli karar işlenmeyi bekliyor" in sonuc.cikti
    assert re.search(r"^Sıradaki\s+\./calistir\.sh sonra 1 --kararlar$", sonuc.cikti, re.M)

    inceleme.write_text(acik.replace("[ ] ret", "[x] ret"), encoding="utf-8")
    sonuc = _calistir(betikler, kok, "durum")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "rapor hazır · 1 çelişkili karar" in sonuc.cikti
    assert re.search(r"^Sıradaki\s+\./calistir\.sh incele 1$", sonuc.cikti, re.M)


def test_durum_sablon_onerilerini_sonra_kararlarindan_sonra_gosterir(tmp_path, betikler):
    kok = tmp_path / "LotM"
    bolumler = kok / "Imperium34.github.io/_chapters"
    bolumler.mkdir(parents=True)
    sablon = betikler / "Reports/sablon/Ch_1"
    sablon.mkdir(parents=True)
    (sablon / "sohbet.md").write_text("## F — words.md teklifleri\n", encoding="utf-8")
    sonra = betikler / "Reports/sonra/Ch_1"
    sonra.mkdir(parents=True)

    def siradaki(*arg):
        sonuc = _calistir(betikler, kok, "durum", *arg)
        assert sonuc.returncode == 0, sonuc.stderr
        return re.search(r"^Sıradaki\s+\./calistir\.sh (.*)$", sonuc.cikti, re.M).group(1)

    assert siradaki("1") == "once 1"
    (bolumler / "0001.md").write_text("---\ndate: 2000-01-01\n---\n\nMetin.\n", encoding="utf-8")
    assert siradaki("1") == "sonra 1 --otomatik"
    karar = "## İnceleme\n\n### K1 · ¶1 · ÖNERİ · TEST\n✗ Metin.\n✓ Yeni metin.\n[x] kabul [ ] ret [ ] hep\n"
    (sonra / "5_inceleme.md").write_text(karar, encoding="utf-8")
    assert siradaki() == "sonra 1 --kararlar"
    (sonra / "5_kararlar.json").write_text("{}", encoding="utf-8")
    assert siradaki() == "sablon 1 oneriler"

    teklif = "# Öneriler\n\n### K1 · ¶- · EKLE · Test\n[ ] kabul [ ] ret [ ] hep\n✗ (yeni satır)\n✓ Metin.\n"
    oneriler = sablon / "oneriler.md"
    oneriler.write_text(teklif, encoding="utf-8")
    assert siradaki("1") == "sablon 1 incele"
    oneriler.write_text(teklif.replace("[ ] kabul", "[x] kabul"), encoding="utf-8")
    assert siradaki() == "sablon 1 --kararlar"
    (sablon / "oneriler_uygulandi.json").write_text("{}", encoding="utf-8")
    assert siradaki() == "once 2"


def test_durum_bekleyen_sablon_ve_ceviri_kuyrugunu_gosterir(tmp_path, betikler):
    kok = tmp_path / "LotM"
    bolumler = kok / "Imperium34.github.io/_chapters"
    bolumler.mkdir(parents=True)
    (bolumler / "0001.md").write_text("Metin.\n", encoding="utf-8")
    sonraki = betikler / "Reports/sonra/Ch_1"
    sonraki.mkdir(parents=True)
    (sonraki / "5_inceleme.md").write_text("## İnceleme\n", encoding="utf-8")
    (sonraki / "5_kararlar.json").write_text("{}", encoding="utf-8")
    sablon = betikler / "Reports/sablon/Ch_1"
    sablon.mkdir(parents=True)
    (sablon / "sohbet.md").touch()
    sablonlar = kok / "Tools/Schemas"
    sablonlar.mkdir(parents=True)
    (sablonlar / "Ch_3.md").touch()
    onceki = set(tmp_path.rglob("*"))

    sonuc = _calistir(betikler, kok, "durum", "--bekleyen")
    assert sonuc.returncode == 0, sonuc.stderr
    assert re.findall(r"^\s*\./calistir\.sh (.*)$", sonuc.cikti, re.M) == [
        "sablon 1 oneriler", "once 2", "once 3",
    ]
    assert set(tmp_path.rglob("*")) == onceki


@pytest.mark.parametrize(("kod", "eskimis", "beklenen", "yenile"), [
    (0, True, "rapor eskimiş", True),
    (0, False, "güncel · tamamlandı (çıkış 0", False),
    (1, False, "güncel · bulgu var (çıkış 1", False),
    (2, False, "son denetim başarısız (çıkış 2)", True),
    (2, True, "rapor eskimiş · son denetim başarısız (çıkış 2)", True),
])
def test_durum_bolum_denetiminde_en_son_raporun_durumunu_gosterir(
        tmp_path, betikler, kod, eskimis, beklenen, yenile):
    kok = tmp_path / "LotM"
    bolumler = kok / "Imperium34.github.io/_chapters"
    bolumler.mkdir(parents=True)
    (bolumler / "0001.md").write_text("---\ndate: 2000-01-01\n---\n\nMetin.\n", encoding="utf-8")
    eski = betikler / "Reports/bolum/Ch_1.txt"
    eski.parent.mkdir(parents=True)
    eski.write_text("[bolum cikis=0]\n", encoding="utf-8")
    os.utime(eski, (1, 1))
    yeni = betikler / "Reports/sonra/Ch_1/zincir.txt"
    yeni.parent.mkdir(parents=True)
    yeni.write_text(f"[bolum cikis={kod}]\n", encoding="utf-8")
    if eskimis:
        os.utime(yeni, (2, 2))

    sonuc = _calistir(betikler, kok, "durum", "1")
    assert sonuc.returncode == 0, sonuc.stderr
    assert f"Bölüm denetimi  {beklenen}" in sonuc.cikti
    assert f"({yeni})" in sonuc.cikti
    assert ("Denetim komutu  ./calistir.sh bolum 1" in sonuc.cikti) == yenile


def test_durum_numarasiz_ilk_eksik_ceviriyi_bulur(tmp_path, betikler):
    kok = tmp_path / "LotM"
    bolumler = kok / "Imperium34.github.io/_chapters"
    bolumler.mkdir(parents=True)
    (bolumler / "0001.md").write_text("---\ndate: 2000-01-01\n---\n\nMetin.\n", encoding="utf-8")
    (bolumler / "0003.md").write_text("Metin.\n", encoding="utf-8")

    sonuc = _calistir(betikler, kok, "durum")
    assert sonuc.returncode == 0, sonuc.stderr
    assert "# Bölüm 2\n" in sonuc.cikti
    assert re.search(r"^Sıradaki\s+\./calistir\.sh once 2$", sonuc.cikti, re.M)
    assert re.search(r"^Son çeviri: 3$", sonuc.cikti, re.M)


def test_durum_son_asamalari_birlestirir_ve_numarali_cagrida_da_gosterir(tmp_path, betikler):
    kok = tmp_path / "LotM"
    bolumler = kok / "Imperium34.github.io/_chapters"
    bolumler.mkdir(parents=True)
    sablonlar = kok / "Tools/Schemas"
    sablonlar.mkdir(parents=True)
    for no in (1, 2):
        (bolumler / f"{no:04d}.md").write_text("---\ndate: 2000-01-01\n---\n\nMetin.\n", encoding="utf-8")
        (sablonlar / f"Ch_{no}.md").touch()
    (sablonlar / "Ch_5.md").touch()
    rapor = betikler / "Reports/sonra/Ch_2"
    rapor.mkdir(parents=True)
    (rapor / "5_inceleme.md").write_text("## İnceleme\n", encoding="utf-8")

    for arg in ((), ("1",)):
        sonuc = _calistir(betikler, kok, "durum", *arg)
        assert sonuc.returncode == 0, sonuc.stderr
        assert re.findall(r"^Son .*$", sonuc.cikti, re.M) == [
            "Son şablon: 5", "Son çeviri ve inceleme raporu: 2",
        ]
