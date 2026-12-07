"""Taslak denetimi, onay kapısı, kadraj profilleri, render ve fikir dayanıklılığı."""

from array import array
import json
import math
import subprocess
import wave

import pytest
import yaml

import motorlar as M
import tanitim as CLI
from post_generator.tanitim import medya
from post_generator.tanitim import uret as T


@pytest.fixture
def fikir(tmp_path, monkeypatch):
    bolumler = tmp_path / "_chapters"
    bolumler.mkdir()
    for no, tarih in ((1, "2000-01-01"), (2, "2099-01-01")):
        (bolumler / f"{no:04}.md").write_text(
            f"---\ntitle: Deneme\ndate: {tarih} 20:00:00 +0300\n---\n\nFayton durdu.\n",
            encoding="utf-8",
        )
    monkeypatch.setattr(T, "KOK", tmp_path)
    monkeypatch.setattr(T, "BOLUMLER_TR", bolumler)
    return {
        "kimlik": "fayton", "baslik": "Fayton", "fikir": "Aynı kadraj.",
        "bicim": "karusel", "spoiler": 1, "kaynaklar": [{"bolum": 1, "alinti": "Fayton durdu."}],
    }


def test_taslak_gelecek_bolumu_onaylamaz(fikir, tmp_path, capsys):
    fikir["spoiler"] = fikir["kaynaklar"][0]["bolum"] = 2
    girdi = tmp_path / "fikir.yml"
    girdi.write_text(yaml.safe_dump(fikir), encoding="utf-8")
    assert T.main(["denetle", str(girdi), "--taslak"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["sinir"] == 2
    assert T.main(["onayla", str(girdi), "--son-yayim", "2", "--arsiv", str(tmp_path)]) == 1
    assert "yerel takvime göre yayıma açık değil" in capsys.readouterr().err
    assert not (tmp_path / "fayton").exists()


def test_mertebe_notu_ve_fihrist_dayanagi(fikir, tmp_path, monkeypatch):
    sozluk = tmp_path / "sozluk.yml"
    sozluk.write_text("""
- terim: Örnek Yol
  cince: 甲
  mertebeler:
    - seviye: 7
      bolum_siniri: 2
      cevirmen_notu_sinir: 4
      cevirmen_notu_ek:
        - baslik: Ek bilgi
          sinir: 3
          metin: Örnek not
""", encoding="utf-8")
    fihrist = tmp_path / "kabiliyetler.yml"
    fihrist.write_text("""
- yol: Örnek Yol
  cince: 甲
  mertebeler:
    - mertebe: 7
      isim: Örnek
      bolum_siniri: 2
      kabiliyetler:
        - ad: Örnek Kabiliyet
          dogrulama: wiki
          tarif: Örnek tarif
""", encoding="utf-8")
    monkeypatch.setattr(T, "SOZLUK_YOLU", sozluk)
    monkeypatch.setattr(T, "KABILIYET_YOLU", fihrist)
    kaynaklar = [
        {"cince": "甲", "terim": "Örnek Yol", "mertebe": 7,
         "alan": "cevirmen_notu_ek", "ek_baslik": "Ek bilgi"},
        {"fihrist": "甲", "yol": "Örnek Yol", "mertebe": 7, "kabiliyet": "Örnek Kabiliyet"},
    ]
    fikir = {**fikir, "spoiler": 3, "kaynaklar": fikir["kaynaklar"] + kaynaklar}
    with pytest.raises(ValueError, match="spoiler sınırı 4"):
        T.denetle(fikir, taslak=True)
    fikir["spoiler"] = 4
    assert [k["sinir"] for k in T.denetle(fikir, taslak=True)] == [1, 4, 2]
    with pytest.raises(ValueError, match="Wiki kabiliyeti için bölüm dayanağı"):
        T.denetle({**fikir, "kaynaklar": kaynaklar}, taslak=True)


def test_onay_secilen_metni_ve_ozel_sahne_varliklarini_saklar(fikir, tmp_path):
    girdi = tmp_path / "fikir.yml"
    fikir["fikir"] = "İncelemede değiştirilen gözlem."
    girdi.write_text(yaml.safe_dump(fikir, allow_unicode=True), encoding="utf-8")
    assert T.main(["onayla", str(girdi), "--son-yayim", "1", "--arsiv", str(tmp_path)]) == 0
    kayit = tmp_path / "fayton/onay.json"
    assert json.loads(kayit.read_text(encoding="utf-8"))["fikir"] == fikir
    sahne = tmp_path / "sahne"
    (sahne / "varlik").mkdir(parents=True)
    (sahne / "slayt-01.html").write_text("<main><h1 data-okunur>Fayton</h1></main>", encoding="utf-8")
    (sahne / "varlik/dizgi.css").write_text("main {}", encoding="utf-8")
    assert T.main(["uret", str(kayit), "--surum", "v1", "--sahne", str(sahne), "--yalniz-html"]) == 0
    assert (tmp_path / "fayton/v1/varlik/dizgi.css").read_text(encoding="utf-8") == "main {}"
    assert (tmp_path / "fayton/v1/kapanis.html").is_file()
    paylasim = (tmp_path / "fayton/v1/paylasim.md").read_text(encoding="utf-8")
    assert "Esrarın Hükümdarı" in paylasim and "Slayt 02 (Kapanış)" in paylasim


def test_kadraj_profilleri_ve_optik_merkez():
    assert medya.guvenli_alan("karusel", "ortak") == [156, 120, 840, 800]
    assert medya.guvenli_alan("karusel", "instagram") == [144, 120, 936, 960]
    assert medya.guvenli_alan("karusel", "tiktok") == [120, 120, 840, 800]
    for bicim, profil in (("video", "ortak"), ("karusel", "ortak"), ("karusel", "instagram"), ("karusel", "tiktok")):
        mx1, mx2 = medya.optik_merkez_bandi(bicim, profil)
        x1, _, x2, _ = medya.guvenli_alan(bicim, profil)
        assert mx1 >= x1 and mx2 <= x2 and (mx1 + mx2) == 1080
    assert "--merkez-yan: 22.22222222%;" in medya.kadraj_css_metni("video")
    assert "--merkez-yan: 13.33333333%;" in medya.kadraj_css_metni("karusel", "instagram")


def test_sablon_js_ifadesini_bozmaz():
    html_metin = '<title>{{baslik}}</title><script>const x = `${t}px`;</script>'
    sonuc = T.sablon(html_metin, {"baslik": "Şiraze"})
    assert "<title>Şiraze</title>" in sonuc and "`${t}px`" in sonuc

    eski = '<title>${baslik}</title><script>const x = `${t}px`;</script>'
    sonuc_eski = T.sablon(eski, {"baslik": "Şiraze"})
    assert "<title>Şiraze</title>" in sonuc_eski and "`${t}px`" in sonuc_eski


def test_uzun_alinti_slaytlara_bolunur_ve_chromium_denetiminden_gecer(fikir, tmp_path):
    uzun = "\n\n".join([
        "_Böyle bir gecede sisin ardındaki uzun masa, kadim işlemeli sandalyeler ve suskun yüzler bir bir beliriyordu._",
        "İlk paragrafın ardından ikinci paragraf, okurun gözünü yormadan ilerleyebilmesi için yeterli uzunlukta bir anlatı parçası sunar; masanın başında sessiz bir gölge durur ve salonun uçsuz bucaksız derinliğini süzer.",
        "Üçüncü paragrafta gaz lambasının ışığı taş duvarlarda titreşir, her cümle rahat okunacak puntoda kalmalı ve küçük ekranda sıkışıp küçülmemelidir.",
        "Dördüncü paragrafta sokaktan gelen fayton tekerleği sesi odanın sessizliğini böler; Klein defterini kapatıp masanın üzerindeki bakır anahtarlara uzun uzun bakar.",
        "Beşinci paragrafta sis yeniden kabarıp alçalır, uzaklardan gelen boğuk bir çan sesi Tingen'in dar sokaklarında yankılanırken gecenin soğuğu pencereden içeri sızar.",
        "Altıncı paragrafta alıntının son kısmı artık kesin olarak sonraki slayta taşınır ve her sayfa rahat okuma boyutunu koruyarak kadraj denetiminden geçer.",
    ])
    (tmp_path / "_chapters/0001.md").write_text(
        f"---\ntitle: Deneme\ndate: 2000-01-01 20:00:00 +0300\n---\n\n{uzun}\n",
        encoding="utf-8",
    )
    fikir["arka_plan"] = "backgrounds_slide1/1.png"
    fikir["kaynaklar"] = [{"bolum": 1, "alinti": uzun}]
    girdi = tmp_path / "fikir.yml"
    girdi.write_text(yaml.safe_dump(fikir, allow_unicode=True), encoding="utf-8")
    assert T.main(["onayla", str(girdi), "--son-yayim", "1", "--arsiv", str(tmp_path)]) == 0
    kayit = tmp_path / "fayton/onay.json"

    assert T.main(["uret", str(kayit), "--surum", "v1", "--kadraj", "instagram"]) == 0
    paket = tmp_path / "fayton/v1"
    slayt_html = sorted(paket.glob("slayt-*.html"))
    slayt_png = sorted(paket.glob("slayt-*.png"))
    assert len(slayt_html) >= 2
    assert len(slayt_png) == len(slayt_html) + 1  # kapanış slaytı sonda PNG olarak eklenir
    # Slaytlar 30px alt sınırının altına inmez ve arka plan kırpımları çeşitlenir
    kroplar = set()
    for s in slayt_html:
        metin = s.read_text(encoding="utf-8")
        assert "--alinti-boyut:" in metin
        kroplar.add(metin.split("--arka-konum:")[1].split(";")[0].strip())
    assert len(kroplar) >= 2
    bilgi = json.loads((paket / "render.json").read_text(encoding="utf-8"))
    assert bilgi["kadraj_profili"] == "instagram" and bilgi["kapanis"] == f"slayt-{len(slayt_html) + 1:02}.png"


def test_maskeli_animasyon_izinli_ama_tasma_yakalanir_ve_video_kodlanir(fikir, tmp_path):
    fikir["bicim"] = "video"
    girdi = tmp_path / "fikir.yml"
    girdi.write_text(yaml.safe_dump(fikir, allow_unicode=True), encoding="utf-8")
    assert T.main(["onayla", str(girdi), "--son-yayim", "1", "--arsiv", str(tmp_path)]) == 0
    kayit = tmp_path / "fayton/onay.json"

    # 1) Güvenli alan içi overflow:hidden maske ile kayarak giren metin geçmeli ve sesli MP4 üretmeli
    sahne = tmp_path / "sahne-maske"
    sahne.mkdir()
    (sahne / "video.html").write_text("""<!doctype html><html lang="tr"><meta charset="utf-8">
<link rel="stylesheet" href="kadraj.css"><style>
*{box-sizing:border-box} body{margin:0;background:#15110f}
main{position:relative;width:1080px;height:1920px;overflow:hidden;background:#15110f;color:#f4f1ea;font:40px "Liberation Serif",serif}
.maske{position:absolute;left:var(--merkez-yan);right:var(--merkez-yan);top:420px;height:160px;overflow:hidden}
.kayan{position:relative;text-align:center}
</style><main data-sure="1">
  <div class="maske"><div class="kayan" data-onemli aria-label="Maskeli başlık"><span>Fayton durdu.</span></div></div>
</main><script>
const k = document.querySelector('.kayan');
window.kareyeGit = t => { k.style.transform = `translateY(${(1 - t) * 200}px)`; };
window.kareyeGit(Number(new URLSearchParams(location.search).get('t')) || 0);
</script></html>""", encoding="utf-8")
    # 1 saniyelik sentetik ses
    hz = 48000
    ornekler = array("h", (round(3000 * math.sin(math.tau * 220 * i / hz)) for i in range(hz)))
    with wave.open(str(sahne / "ses.wav"), "wb") as w:
        w.setparams((1, 2, hz, 0, "NONE", "not compressed"))
        w.writeframes(ornekler.tobytes())

    assert T.main(["uret", str(kayit), "--surum", "v1", "--sahne", str(sahne)]) == 0
    mp4 = tmp_path / "fayton/v1/video.mp4"
    assert mp4.is_file() and mp4.stat().st_size > 1000
    probe = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(mp4)], text=True,
    ))
    v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    assert int(v_stream["nb_frames"]) == 24 + medya.KAPANIS_KARE
    assert a_stream["codec_name"] == "aac"

    # 2) Maskesiz güvenli alan dışı taşma ön denetimde reddedilmeli ve MP4 yazılmamalı
    tasan = tmp_path / "sahne-tasan"
    tasan.mkdir()
    (tasan / "video.html").write_text("""<!doctype html><html lang="tr"><meta charset="utf-8">
<style>*{box-sizing:border-box} body{margin:0}
main{position:relative;width:1080px;height:1920px;overflow:hidden;background:#15110f;color:#f4f1ea;font:40px serif}
p{position:absolute;left:10px;top:1700px;margin:0}
</style><main data-sure="1"><p data-okunur>Taşan metin</p></main>
<script>window.kareyeGit = () => {};</script></html>""", encoding="utf-8")
    assert T.main(["uret", str(kayit), "--surum", "v2", "--sahne", str(tasan)]) == 1
    assert not (tmp_path / "fayton/v2").exists()


def test_fikir_kismi_basari_yeniden_okuma_ve_kota_dususu(fikir, tmp_path, monkeypatch):
    rapor = tmp_path / "rapor"
    monkeypatch.setattr(CLI, "RAPOR", rapor)
    monkeypatch.setattr(CLI, "FIKIRLER", rapor / "tanitim-fikirleri")
    monkeypatch.setattr(CLI, "CIKTILAR", rapor / "tanitim")
    monkeypatch.setattr(T, "KOK", tmp_path)

    # 1) Önsöz/sonsözlü büyük harfli YAML bloğu + 1 geçerli, 1 hatalı aday
    ham_cevap = """İşte öneriler:

```YAML
- kimlik: gecerli-fikir
  baslik: Fayton
  fikir: Tek cümlelik durak.
  ilgi: Kuru mizah.
  bicim: karusel
  spoiler: 1
  arastirma_eforu: dusuk
  yapim_eforu: dusuk
  kaynaklar:
    - bolum: 1
      alinti: Fayton durdu.
- kimlik: bozuk-fikir
  baslik: Yanlış Alıntı
  fikir: Hatalı alıntı denemesi.
  ilgi: Test.
  bicim: karusel
  spoiler: 1
  arastirma_eforu: dusuk
  yapim_eforu: dusuk
  kaynaklar:
    - bolum: 1
      alinti: Bölümde olmayan metin.
```

Kolay gelsin.
"""
    parti = CLI.FIKIRLER / "deneme"
    parti.mkdir(parents=True)
    (parti / "cevap.md").write_text(ham_cevap, encoding="utf-8")

    assert CLI.main(["fikir", "--yeniden-oku", "deneme"]) == 0
    assert (parti / "fikirler/gecerli-fikir.yml").is_file()
    assert not (parti / "fikirler/bozuk-fikir.yml").exists()
    red = yaml.safe_load((parti / "reddedilenler.yml").read_text(encoding="utf-8"))
    assert len(red) == 1 and red[0]["aday"]["kimlik"] == "bozuk-fikir"

    # Kullanıcının mevcut inceleme.md kararını işaretle, reddedilenler.yml'deki hatayı düzelt, tekrar oku
    inc = (parti / "inceleme.md").read_text(encoding="utf-8").replace("**Karar** — Bekliyor", "**Karar** — beklet")
    (parti / "inceleme.md").write_text(inc, encoding="utf-8")
    red[0]["aday"]["kaynaklar"][0]["alinti"] = "Fayton durdu."
    (parti / "reddedilenler.yml").write_text(yaml.safe_dump(red, allow_unicode=True), encoding="utf-8")

    assert CLI.main(["fikir", "--yeniden-oku", str(parti / "reddedilenler.yml")]) == 0
    assert (parti / "fikirler/gecerli-fikir.yml").is_file()
    assert (parti / "fikirler/bozuk-fikir.yml").is_file()
    assert not (parti / "reddedilenler.yml").exists()
    assert "**Karar** — beklet" in (parti / "inceleme.md").read_text(encoding="utf-8")

    # 2) Kota düşüşünde önceki motorun modeli yeni motora sızmamalı
    claude_s = tmp_path / "claude"
    claude_s.write_text('#!/bin/sh\necho "You have hit your usage limit" >&2\nexit 1\n', encoding="utf-8")
    claude_s.chmod(0o755)
    codex_s = tmp_path / "codex"
    codex_s.write_text(
        '#!/bin/sh\necho "$@" > "$(dirname "$0")/codex.args"\n'
        'while [ $# -gt 0 ]; do [ "$1" = --output-last-message ] && f="$2"; shift; done\n'
        'echo "ok" > "$f"\n',
        encoding="utf-8",
    )
    codex_s.chmod(0o755)
    monkeypatch.setenv("LOTM_CLAUDE", str(claude_s))
    monkeypatch.setenv("LOTM_CODEX", f"{codex_s} exec")
    monkeypatch.setenv("LOTM_MOTOR_TANITIM_FIKIR", "claude")
    monkeypatch.setattr(M, "KOTA_DOLU", {})
    args = type("A", (), {"motor": None, "model": "claude-ozel-model", "sure": 30})()
    cevap = CLI.model_cevabi("merhaba", args, tmp_path / "kota-test", "tanitim_fikir")
    assert cevap == "ok"
    assert "claude-ozel-model" not in (tmp_path / "codex.args").read_text(encoding="utf-8")


def test_roselle_sablonu_karusel_video_coklu_girdi_ve_tepki(fikir, tmp_path, monkeypatch):
    g1 = '"5 Ekim. Matmazel Matilda ne kadar da güzel."'
    g2 = '"6 Ekim. Kişiliği de duruşu da tam benim tipim. Evliliğimizi iple çekmeye başladım."'
    tepki = "_Hey İmparator, dik duruşun nerede kaldı?_ Klein yüksek arkalıklı sandalyesine yaslandı."
    assert T.roselle._girdi_suresi(g1) >= 3.6 and T.roselle._girdi_suresi(tepki, tepki=True) >= 4.5
    (tmp_path / "_chapters/0001.md").write_text(
        f"---\ntitle: Deneme\ndate: 2000-01-01 20:00:00 +0300\n---\n\n{g1}\n\n{g2}\n\n{tepki}\n",
        encoding="utf-8",
    )

    # Geçersiz kombinasyonlar reddedilir
    with pytest.raises(ValueError, match="arka_plan"):
        T.denetle({
            **fikir, "sablon": "roselle", "arka_plan": "backgrounds_slide1/1.png",
            "kaynaklar": [{"bolum": 1, "alinti": g1}],
        }, taslak=True)
    with pytest.raises(ValueError, match="en az bir günlük girdisi"):
        T.denetle({
            **fikir, "sablon": "roselle",
            "kaynaklar": [{"bolum": 1, "alinti": tepki, "rol": "tepki"}],
        }, taslak=True)

    # 1) Çoklu tarihli girdi + Klein tepkisi -> karusel (instagram + ortak)
    karusel_fikir = {
        "kimlik": "roselle-karusel",
        "baslik": "5–6 Ekim",
        "dizi": "Roselle'in Günlükleri",
        "bicim": "karusel",
        "sablon": "roselle",
        "spoiler": 1,
        "fikir": "İki günlük girdisi ve Klein'ın tepkisi.",
        "kaynaklar": [
            {"bolum": 1, "alinti": g1},
            {"bolum": 1, "alinti": g2},
            {"bolum": 1, "alinti": tepki, "rol": "tepki"},
        ],
    }
    k_yml = tmp_path / "roselle-k.yml"
    k_yml.write_text(yaml.safe_dump(karusel_fikir, allow_unicode=True), encoding="utf-8")
    assert T.main(["onayla", str(k_yml), "--son-yayim", "1", "--arsiv", str(tmp_path)]) == 0
    k_onay = tmp_path / "roselle-karusel/onay.json"
    assert T.main(["uret", str(k_onay), "--surum", "v1", "--kadraj", "instagram"]) == 0
    k_paket = tmp_path / "roselle-karusel/v1"
    assert sorted(p.name for p in k_paket.glob("slayt-*.png")) == [
        "slayt-01.png", "slayt-02.png", "slayt-03.png", "slayt-04.png",
    ]
    slayt1 = (k_paket / "slayt-01.html").read_text(encoding="utf-8")
    slayt2 = (k_paket / "slayt-02.html").read_text(encoding="utf-8")
    assert '<strong class="tarih">&quot;5 Ekim.</strong>' in slayt1
    boyut1 = int(slayt1.split("--girdi-boyut:")[1].split("px")[0].strip())
    boyut2 = int(slayt2.split("--girdi-boyut:")[1].split("px")[0].strip())
    assert boyut1 > boyut2 >= 30
    slayt3 = (k_paket / "slayt-03.html").read_text(encoding="utf-8")
    assert 'class="sis"' in slayt3 and "<em>Hey İmparator, dik duruşun nerede kaldı?</em>" in slayt3
    assert "Esrarın Hükümdarı" in (k_paket / "paylasim.md").read_text(encoding="utf-8")

    # 2) Aynı içerik -> animasyonlu video + prosedürel ses.wav + Chromium/FFmpeg
    monkeypatch.setattr(T.roselle, "_girdi_suresi", lambda metin, *, tepki=False: 0.5)
    video_fikir = {**karusel_fikir, "kimlik": "roselle-video", "bicim": "video"}
    v_yml = tmp_path / "roselle-v.yml"
    v_yml.write_text(yaml.safe_dump(video_fikir, allow_unicode=True), encoding="utf-8")
    assert T.main(["onayla", str(v_yml), "--son-yayim", "1", "--arsiv", str(tmp_path)]) == 0
    v_onay = tmp_path / "roselle-video/onay.json"
    assert T.main(["uret", str(v_onay), "--surum", "v1"]) == 0
    v_paket = tmp_path / "roselle-video/v1"
    assert (v_paket / "ses.wav").is_file() and (v_paket / "video.mp4").is_file()
    render_bilgi = json.loads((v_paket / "render.json").read_text(encoding="utf-8"))
    assert render_bilgi["ses"] == "ses.wav" and render_bilgi["kapanis_kare"] == medya.KAPANIS_KARE
    probe = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(v_paket / "video.mp4")], text=True,
    ))
    tipler = {s["codec_type"] for s in probe["streams"]}
    assert tipler == {"video", "audio"}



def _ozel_onay(fikir):
    return {"fikir": dict(fikir, bicim="video", kimlik="yol")}


@pytest.fixture
def yapim(fikir, tmp_path, monkeypatch):
    """Sahte depo kökü, rapor ve kaydedilen model çağrıları."""
    kok = tmp_path / "depo"
    (kok / "Tools/Prompts").mkdir(parents=True)
    (kok / "Tools/Prompts/lotm_tanitim_yapim.md").write_text("# Yapım\n", encoding="utf-8")
    (kok / "Tools/words.md").write_text("sözlük\n", encoding="utf-8")
    (kok / "Scripts/Reports/handoff").mkdir(parents=True)
    (kok / "Scripts/Reports/handoff/00_durum.md").write_text("durum\n", encoding="utf-8")
    (kok / "Scripts/Reports/baska-is").mkdir()
    (kok / "yedek").mkdir()
    monkeypatch.setattr(CLI.lotm, "KOK", kok)
    monkeypatch.setattr(CLI, "CIKTILAR", tmp_path / "rapor/tanitim")
    cagrilar = []

    def kur(davranis):
        def sahte(istem, a, dizin, adim, *, staging=None, ayikla=True):
            dizin.mkdir(parents=True, exist_ok=True)
            (dizin / "istem.md").write_text(istem, encoding="utf-8")
            cagrilar.append(staging)
            davranis(staging, kok)
            return "tamam"
        monkeypatch.setattr(CLI, "model_cevabi", sahte)

    return type("Y", (), {"kok": kok, "cagrilar": cagrilar, "kur": staticmethod(kur),
                          "dizin": tmp_path / "rapor/tanitim/yol/yapim-v1"})


def _video_yaz(sahne, kok):
    (sahne / "video.html").write_text('<main data-sure="1"></main>', encoding="utf-8")


def test_ozel_sahne_tamamlaninca_isaretlenir_ve_yeniden_kullanilir(fikir, yapim):
    a = type("A", (), {})()
    yapim.kur(_video_yaz)
    onay = _ozel_onay(fikir)
    hedef = CLI.ozel_sahne(a, onay, yapim.dizin)
    assert (yapim.dizin / "yapim.json").is_file()
    assert CLI.ozel_sahne(a, onay, yapim.dizin) == hedef
    assert len(yapim.cagrilar) == 1
    onay["fikir"]["baslik"] = "Başka"
    with pytest.raises(ValueError, match="girdisi değişti"):
        CLI.ozel_sahne(a, onay, yapim.dizin)


def test_yarim_kalan_sahne_kenara_alinir_ve_yapim_yeniden_calisir(fikir, yapim):
    a = type("A", (), {})()

    def yarim_birak(sahne, kok):
        _video_yaz(sahne, kok)
        raise ValueError("claude: zaman asimi")

    yapim.kur(yarim_birak)
    with pytest.raises(ValueError, match="zaman asimi"):
        CLI.ozel_sahne(a, _ozel_onay(fikir), yapim.dizin)
    assert not (yapim.dizin / "yapim.json").exists()

    yapim.kur(_video_yaz)
    CLI.ozel_sahne(a, _ozel_onay(fikir), yapim.dizin)
    assert len(yapim.cagrilar) == 2
    assert len(list(yapim.dizin.glob("sahne.yarim-*/video.html"))) == 1
    assert (yapim.dizin / "yapim.json").is_file()


@pytest.mark.parametrize("hedef_yol", ["Tools/words.md", "Tools/yeni.md", "Scripts/Reports/handoff/00_durum.md"])
def test_sahne_disina_yazan_yapim_reddedilir(fikir, yapim, hedef_yol):
    a = type("A", (), {})()

    def depoya_yaz(sahne, kok):
        _video_yaz(sahne, kok)
        (kok / hedef_yol).write_text("ajan yazdı\n", encoding="utf-8")

    yapim.kur(depoya_yaz)
    with pytest.raises(ValueError, match=f"1 depo dosyası değişti:\n    {hedef_yol}"):
        CLI.ozel_sahne(a, _ozel_onay(fikir), yapim.dizin)
    assert not (yapim.dizin / "yapim.json").exists()


def test_baska_islerin_rapor_ve_yedekleri_izlenmez(fikir, yapim):
    a = type("A", (), {})()

    def yan_yaz(sahne, kok):
        _video_yaz(sahne, kok)
        (kok / "Scripts/Reports/baska-is/rapor.md").write_text("x", encoding="utf-8")
        (kok / "yedek/dosya.md").write_text("x", encoding="utf-8")
        (kok / "Scripts/__pycache__").mkdir(parents=True)
        (kok / "Scripts/__pycache__/x.pyc").write_bytes(b"x")

    yapim.kur(yan_yaz)
    CLI.ozel_sahne(a, _ozel_onay(fikir), yapim.dizin)
    assert (yapim.dizin / "yapim.json").is_file()


def test_claude_yapimi_korumali_alanda_sahne_klasorunde_calisir(tmp_path, monkeypatch):
    monkeypatch.setattr(CLI.sys, "platform", "linux")
    monkeypatch.setattr(CLI.shutil, "which", lambda k: f"/usr/bin/{k}")
    sahne = tmp_path / "yapim-v1/sahne"
    sahne.mkdir(parents=True)
    s = CLI._motor_secenekleri("claude", sahne.parent, staging=sahne)
    assert s["cwd"] == sahne.resolve()
    ayar = json.loads(s["ek_argumanlar"][s["ek_argumanlar"].index("--settings") + 1])
    assert ayar["sandbox"] == {"enabled": True, "allowUnsandboxedCommands": False, "failIfUnavailable": True}
    assert "Bash(python3:*)" in s["araclar"]

    monkeypatch.setattr(CLI.shutil, "which", lambda k: None if k == "socat" else f"/usr/bin/{k}")
    with pytest.raises(ValueError, match="eksik: socat"):
        CLI._motor_secenekleri("claude", sahne.parent, staging=sahne)
    # Model oturumu olmayan fikir adımı korumalı alan istemez.
    assert CLI._motor_secenekleri("claude", sahne.parent)["cwd"] == CLI.lotm.KOK
