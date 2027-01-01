# -*- coding: utf-8 -*-
"""sablon.py -- beceri kesfi, istem_kur, cikti_kurtar, --kopyala, uretim, bayrak denetimi."""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import motorlar as M  # noqa: E402
import sablon as SB  # noqa: E402


def _ortam_kur(tmp_path, monkeypatch, no=86):
    kok = tmp_path / "LotM"
    tools = kok / "Tools"
    prompts = tools / "Prompts"
    haritalar = tools / "Voice_Maps"
    sablonlar = tools / "Schemas"
    site = kok / "Imperium34.github.io"
    hazirlik = tmp_path / "hazirlik"
    once_r = tmp_path / "once"
    rapor = tmp_path / "sablon"
    yedek = tmp_path / "yedek"
    for d in (prompts, haritalar, sablonlar, site / "_chapters", hazirlik, once_r / f"Ch_{no}", rapor):
        d.mkdir(parents=True, exist_ok=True)

    cekirdek = prompts / "lotm_system_prompt_v5.1.md"
    cekirdek.write_text("CEKIRDEK\n", encoding="utf-8")
    for parca in SB.BECERI_PARCALARI:
        (prompts / f"lotm_chapter_template_v5_{parca}.md").write_text(f"{parca}\n", encoding="utf-8")
    (haritalar / "Echo_Notes.md").write_text("# Echo\n", encoding="utf-8")
    (haritalar / "Schema.md").write_text("# Schema\n", encoding="utf-8")
    (haritalar / "Klein.md").write_text("# Klein\n", encoding="utf-8")
    (haritalar / "Side_Character_Maps.md").write_text("# Side\n", encoding="utf-8")
    kelimeler = tools / "words.md"
    kelimeler.write_text("# Words\n", encoding="utf-8")
    (hazirlik / f"Ch_{no}_terimler.md").write_text("# Terimler\n", encoding="utf-8")
    (hazirlik / "ayrilmis_dizin.md").write_text("# Dizin\n", encoding="utf-8")
    (once_r / f"Ch_{no}" / "ses_haritasi.md").write_text("# Ses\n", encoding="utf-8")

    monkeypatch.setattr(SB, "KOK", kok)
    monkeypatch.setattr(SB, "TOOLS", tools)
    monkeypatch.setattr(SB, "PROMPTS", prompts)
    monkeypatch.setattr(SB, "HARITALAR", haritalar)
    monkeypatch.setattr(SB, "SITE", site)
    monkeypatch.setattr(SB, "SABLONLAR", sablonlar)
    monkeypatch.setattr(SB, "KELIMELER", kelimeler)
    monkeypatch.setattr(SB, "HAZIRLIK", hazirlik)
    monkeypatch.setattr(SB, "ONCE", once_r)
    monkeypatch.setattr(SB, "RAPOR", rapor)
    monkeypatch.setenv("LOTM_CEKIRDEK", str(cekirdek))
    monkeypatch.setenv("LOTM_YEDEK", str(yedek))
    monkeypatch.setattr(SB, "kaynak_metni", lambda n: "¶1\nZH: 你好\nEN: Hello")
    import baslik_yanki
    monkeypatch.setattr(baslik_yanki, "blok", lambda n: f"# {n}. bölümün başlığı\n\nÇince başlık: 你好\n")
    return {
        "kok": kok, "prompts": prompts, "sablonlar": sablonlar,
        "hazirlik": hazirlik, "once": once_r, "rapor": rapor, "yedek": yedek,
    }


def _tam_sohbet() -> str:
    return "\n\n".join(f"{b}\nyok" for b in SB.BASLIKLAR) + "\n"


def test_beceri_dosyalari_en_yeni_surumu_secer_ve_old_atlar(tmp_path):
    prompts = tmp_path / "Prompts"
    old_dir = prompts / "old"
    old_dir.mkdir(parents=True)
    for v in ("5", "6.1", "6.2"):
        for p in SB.BECERI_PARCALARI:
            (prompts / f"lotm_chapter_template_v{v}_{p}.md").write_text(f"v{v}-{p}\n", encoding="utf-8")
    # old/ altindaki daha yuksek surum numarasi bile secilmemeli.
    for p in SB.BECERI_PARCALARI:
        (old_dir / f"lotm_chapter_template_v99_{p}.md").write_text("eski\n", encoding="utf-8")

    secilen = SB.beceri_dosyalari(prompts)
    assert [p.name for p in secilen] == [
        "lotm_chapter_template_v6.2_SKILL.md",
        "lotm_chapter_template_v6.2_sartname.md",
        "lotm_chapter_template_v6.2_sohbet_ciktilari.md",
    ]


def test_eksik_basliklar_tam_satir_eslesmesi_ister():
    tam = _tam_sohbet()
    assert SB.eksik_basliklar(tam) == []
    # Buyuk/kucuk harf ve tire farklari kabul edilir (ör. 'Yankı Defteri', 'Ses Haritası Boşlukları').
    buyuk = (tam
             .replace("## G — Yankı defteri teklifleri", "## G — Yankı Defteri teklifleri")
             .replace("## Ses haritası boşlukları", "## Ses Haritası Boşlukları"))
    assert SB.eksik_basliklar(buyuk) == []
    # Baslik sonunda ekstra metin varsa sablon_oneri.bolumler bunu yakalamaz: eksik sayilmali.
    bozuk = tam.replace("## F — words.md teklifleri", "## F — words.md teklifleri (3)")
    assert SB.eksik_basliklar(bozuk) == ["## F — words.md teklifleri"]


def test_cikti_kurtar_tsv_tek_basina_ve_en_yeni_dosya(tmp_path):
    klasor = tmp_path / "Ch_86"
    klasor.mkdir()
    # Ch_86.md zaten var; yalniz Ch_86_zh.tsv eksik ve iki scratchpad'de bulunuyor.
    (klasor / "Ch_86.md").write_text("# Sablon\n", encoding="utf-8")
    oturum = "11111111-2222-3333-4444-555555555555"
    eski = tmp_path / "claude-a" / "proj" / oturum / "scratchpad" / "Ch_86_zh.tsv"
    yeni = tmp_path / "claude-b" / "proj" / oturum / "scratchpad" / "Ch_86_zh.tsv"
    eski.parent.mkdir(parents=True)
    yeni.parent.mkdir(parents=True)
    eski.write_text("eski\t旧\n", encoding="utf-8")
    yeni.write_text("yeni\t新\n", encoding="utf-8")
    os.utime(eski, (1000, 1000))
    os.utime(yeni, (2000, 2000))

    kurtarilan = SB.cikti_kurtar(klasor, oturum, 86, tmp_kok=tmp_path)
    assert kurtarilan == ["Ch_86_zh.tsv"]
    assert (klasor / "Ch_86_zh.tsv").read_text(encoding="utf-8") == "yeni\t新\n"
    # Bos ya da glob karakterli oturum kimligi hic arama yapmaz.
    assert SB.cikti_kurtar(klasor, "", 86, tmp_kok=tmp_path) == []
    assert SB.cikti_kurtar(klasor, "?", 86, tmp_kok=tmp_path) == []


def test_kopyala_istem_bozmaz_mtime_tazeler_ve_eski_tsv_kaldirir(tmp_path, monkeypatch, capsys):
    d = _ortam_kur(tmp_path, monkeypatch, no=86)
    klasor = d["rapor"] / "Ch_86"
    klasor.mkdir(parents=True)
    (klasor / "istem.md").write_text("ORIJINAL ISTEM\n", encoding="utf-8")
    (klasor / "sohbet.md").write_text(_tam_sohbet(), encoding="utf-8")
    (klasor / "oturum.txt").write_text("abc-123\n", encoding="utf-8")
    cikti = klasor / "Ch_86.md"
    cikti.write_text("# Yeni Sablon\n", encoding="utf-8")
    # Ciktinin mtime'i cok eski olsun (sohbette once duzenlenmis).
    os.utime(cikti, (1000, 1000))

    # Tools/Schemas'ta onceki sablon ve eski zh.tsv dursun.
    (d["sablonlar"] / "Ch_86.md").write_text("# Eski Sablon\n", encoding="utf-8")
    (d["sablonlar"] / "Ch_86_zh.tsv").write_text("eski\t旧\n", encoding="utf-8")

    once_cagrilari = []

    def sahte_run(cmd, **kw):
        once_cagrilari.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "TEMIZ sablon_denetimi.md", "")

    monkeypatch.setattr(SB.subprocess, "run", sahte_run)
    assert SB.main(["86", "--kopyala"]) == 0
    out = capsys.readouterr().out

    # Aday yerinde denetlenir, ardından kurulu şablonun raporu yenilenir.
    assert len(once_cagrilari) == 2
    assert "--yapi" in once_cagrilari[0]
    assert "--sadece-hazirlik" not in once_cagrilari[1]
    assert (klasor / "istem.md").read_text(encoding="utf-8") == "ORIJINAL ISTEM\n"
    # Hedefin mtime'i tazelendi (1000 degil), eski zh.tsv yedeklenip kaldirildi.
    hedef = d["sablonlar"] / "Ch_86.md"
    assert hedef.read_text(encoding="utf-8") == "# Yeni Sablon\n"
    assert hedef.stat().st_mtime > 1000
    assert not (d["sablonlar"] / "Ch_86_zh.tsv").exists()
    assert "eski Ch_86_zh.tsv kaldirildi" in out
    assert list(d["yedek"].rglob("Ch_86_zh.tsv"))


def test_uret_write_ve_edit_izni_verir_ve_eski_oturumu_yedekler(tmp_path, monkeypatch):
    d = _ortam_kur(tmp_path, monkeypatch, no=86)
    # Claude yolunun izinleri sinanir; varsayilan motor (antigravity) agy
    # kurulu makinede secilirdi.
    monkeypatch.setenv("LOTM_MOTOR_SABLON", "claude")
    klasor = d["rapor"] / "Ch_86"
    klasor.mkdir(parents=True)
    (klasor / "sohbet.md").write_text("ESKI SOHBET\n", encoding="utf-8")
    (klasor / "oturum.txt").write_text("eski-oturum\n", encoding="utf-8")

    once_cagrilari = []

    def sahte_run(cmd, **kw):
        once_cagrilari.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "TEMIZ", "")

    yakalanan = {}

    def sahte_calistir(metin, motor, **kw):
        yakalanan.update(kw)
        (klasor / "Ch_86.md").write_text("# Uretilen\n", encoding="utf-8")
        (klasor / "Ch_86_zh.tsv").write_text("a\t甲\n", encoding="utf-8")
        return M.Sonuc(True, metin=_tam_sohbet(), motor="claude")

    monkeypatch.setattr(SB.subprocess, "run", sahte_run)
    monkeypatch.setattr(M, "calistir", sahte_calistir)

    assert SB.main(["86"]) == 0
    # Hazırlık, aday denetimi, kurulu şablonun raporu.
    assert "--sadece-hazirlik" in once_cagrilari[0]
    assert "--yapi" in once_cagrilari[1]
    assert "--sadece-hazirlik" not in once_cagrilari[2]
    # Write ve Edit her ikisi de izinli; Skill ve --add-dir yok
    araclar = yakalanan["araclar"]
    assert any(a.startswith("Write(//") for a in araclar)
    assert any(a.startswith("Edit(//") for a in araclar)
    assert "Skill" not in araclar
    assert "--add-dir" not in yakalanan["ek_argumanlar"]
    istem = (klasor / "istem.md").read_text(encoding="utf-8")
    assert "Tools/Prompts/old/" in istem
    assert "~/.claude/skills" not in istem
    # Eski oturum yedeklendi
    yedek_sohbetler = list(d["yedek"].rglob("sohbet.md"))
    assert len(yedek_sohbetler) == 1
    assert yedek_sohbetler[0].read_text(encoding="utf-8") == "ESKI SOHBET\n"
    assert (d["sablonlar"] / "Ch_86.md").read_text(encoding="utf-8") == "# Uretilen\n"
    assert (d["sablonlar"] / "Ch_86_zh.tsv").read_text(encoding="utf-8") == "a\t甲\n"


def test_kopyala_hatalı_adayla_kurulu_sablonu_degistirmez(tmp_path, monkeypatch):
    d = _ortam_kur(tmp_path, monkeypatch, no=86)
    klasor = d["rapor"] / "Ch_86"
    klasor.mkdir(parents=True)
    (klasor / "Ch_86.md").write_text("\n")
    eski = d["sablonlar"] / "Ch_86.md"
    eski.write_text("Kurulu şablon")
    yan = eski.with_name("Ch_86_zh.tsv")
    yan.write_text("Kurulu anahtarlar")
    monkeypatch.setattr(SB.subprocess, "run", lambda cmd, **kw:
                        subprocess.CompletedProcess(cmd, 1, "1 HATA", ""))
    assert SB.main(["86", "--kopyala"]) == 1
    assert eski.read_text() == "Kurulu şablon"
    assert yan.read_text() == "Kurulu anahtarlar"


def test_step1_hazirlik_hatasinda_bayat_dokumle_devam_etmez(tmp_path, monkeypatch, capsys):
    _ortam_kur(tmp_path, monkeypatch, no=86)
    # Ch_86_terimler.md zaten diskte var (bayat), ama once.py 1 donuyor.
    monkeypatch.setattr(
        SB.subprocess, "run",
        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "HATA: hazirlik uretilemedi", "boom"),
    )
    assert SB.main(["86", "--kuru"]) == 1
    out = capsys.readouterr().out
    assert "HATA: hazirlik" in out and "boom" in out


def test_manuel_web_girdilerini_ayri_eklere_yazar(tmp_path, monkeypatch):
    d = _ortam_kur(tmp_path, monkeypatch)
    monkeypatch.setattr(SB, "BETIKLER", tmp_path)
    monkeypatch.setenv("LOTM_MOTOR_SABLON", "antigravity")
    monkeypatch.setenv("LOTM_AGY_SABLON_IZIN", "gecersiz JSON")
    monkeypatch.setattr(M, "calistir", lambda *a, **kw: pytest.fail("model çağrıldı"))
    cince = "带来灾祸、疾病和痛苦的邪恶者"
    monkeypatch.setattr(SB, "kaynak_metni", lambda n: f"¶1\nZH: {cince}\nEN: A test")
    monkeypatch.setattr(SB.yanki_adaylari.bolum, "kaynagi_getir", lambda k: {
        267: SimpleNamespace(metin=f"第二百六十七章\n扮演的要求是，成为{cince}。"),
    })

    def sadece_hazirlik(cmd, **kw):
        assert cmd[-3:] == [str(tmp_path / "once.py"), "86", "--sadece-hazirlik"]
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(SB.subprocess, "run", sadece_hazirlik)
    kurulu = d["sablonlar"] / "Ch_86.md"
    kurulu.write_text("Kurulu şablon", encoding="utf-8")
    onceki = d["sablonlar"] / "Ch_85.md"
    onceki.write_text("Önceki şablon", encoding="utf-8")
    otomatik = d["rapor"] / "Ch_86"
    otomatik.mkdir()
    (otomatik / "istem.md").write_text("Otomatik istem", encoding="utf-8")

    assert SB.main(["86", "--manuel"]) == 0
    klasor = d["rapor"] / "Ch_86-manuel"
    assert {y.name for y in klasor.iterdir()} == {"istem.md", "ekler", "yanki_adaylari.md", SB.YANKI_SECIM,
                                                  SB.BASLIK_GIRDISI}
    ekler = {y.name: y.read_text(encoding="utf-8") for y in (klasor / "ekler").iterdir()}
    assert set(ekler) == {
        "kilavuzlar.txt", "sabit_cekirdek.txt", "kaynak.txt", "terim_dokumu.txt",
        "dizin_ve_ses_ozeti.txt", "yanki_defteri.txt", "onceki_bolum.txt", "words.txt",
        "Klein.txt", "Side_Character_Maps.txt", "yanki_defteri_tam.txt",
    }
    # Sablona bolume dusen Yanki girisleri okunur, tam defter yalniz aranir.
    assert "===== GİRDİ: yanki_bolum.md =====" in ekler["yanki_defteri.txt"]
    assert "===== GİRDİ: Echo_Notes.md =====" in ekler["yanki_defteri_tam.txt"]
    assert ekler["kaynak.txt"].startswith(f"===== GİRDİ: kaynak.md =====\n¶1\nZH: {cince}\nEN: A test\n")
    assert "===== GİRDİ: baslik.md =====\n# 86. bölümün başlığı\n\nÇince başlık: " in ekler["kaynak.txt"]
    assert "267 ¶1 (ZH)" in ekler["yanki_defteri.txt"]
    assert "===== GİRDİ: yanki_adaylari.md =====" in ekler["yanki_defteri.txt"]
    for yol in [*SB.beceri_dosyalari(), *(y for e, y, _ in SB.girdiler(86, klasor)
                                              if y.is_file() and e != "abilities")]:
        belge = f"===== GİRDİ: {yol.name} =====\n{yol.read_text(encoding='utf-8')}"
        assert sum(belge in ek for ek in ekler.values()) == 1
    istem = (klasor / "istem.md").read_text(encoding="utf-8")
    assert all(f"`{ad}`" in istem for ad in ekler)
    assert str(tmp_path) not in istem
    assert "===== DOSYA: Ch_86_zh.tsv =====" in istem and SB.SOHBET_ISARETI in istem
    assert "`<previous_template>`: Ch_85.md (`onceki_bolum.txt`)" in istem
    assert "`<echo_candidates>`: yanki_adaylari.md (`yanki_defteri.txt`)" in istem
    assert "`<review>`: 5_inceleme.md" in istem.split("Bulunamayanlar")[1]
    assert kurulu.read_text(encoding="utf-8") == "Kurulu şablon"
    assert (otomatik / "istem.md").read_text(encoding="utf-8") == "Otomatik istem"

    onceki.unlink()
    assert SB.main(["86", "--manuel"]) == 0
    assert not (klasor / "ekler" / "onceki_bolum.txt").exists()
    istem = (klasor / "istem.md").read_text(encoding="utf-8")
    assert "`<previous_template>`: Ch_85.md" in istem.split("Bulunamayanlar")[1]


def test_yanki_adaylari_ortusen_dizeleri_birlestirir(tmp_path, monkeypatch):
    yanki = SB.yanki_adaylari
    asil = "非常危险，最高重视度，最高保密等级，不可打听，不可外传，不可描述，不可窥探"
    kisa = asil.split("，", 1)[1]
    tepki = "克莱恩仿佛在思考般微微点头"
    kaynak = f"¶7\nZH: “{asil}。” / {tepki}。\nEN: A test"
    monkeypatch.setattr(yanki.bolum, "kaynagi_getir", lambda k: {
        12: SimpleNamespace(metin=asil),
        212: SimpleNamespace(metin=f"有{kisa}。"),
        474: SimpleNamespace(metin=f"“{asil}。”\n{tepki}。"),
        1395: SimpleNamespace(metin=asil),
    })
    defter, kelimeler = tmp_path / "Echo_Notes.md", tmp_path / "words.md"
    defter.write_text("# Yankı Defteri\n", encoding="utf-8")
    kelimeler.write_text("# XII. Frozen Lines\n- **soru sorulamaz** — (不可打听) _19_\n", encoding="utf-8")
    rapor = yanki.rapor(19, kaynak, defter, kelimeler)
    assert rapor.count("\n## ") == 1 and "## 1. ¶7" in rapor
    assert "212 ¶1 (ZH)" in rapor and "474 ¶1 (ZH)" in rapor
    assert "- 12 ¶1 (ZH)" not in rapor
    assert "1395 ¶1 (ZH)" not in rapor and tepki not in rapor
    assert "Frozen Lines anahtarı: soru sorulamaz" in rapor


def test_cakisan_bayraklar_reddedilir(capsys):
    for argv in (
        ["86", "devam", "--kararlar"],
        ["86", "--kuru", "--kopyala"],
        ["86", "--yeniden"],
        ["86", "--kararlar", "--uzerine-yaz"],
        ["86", "oneriler", "--uzerine-yaz"],
        ["86", "--manuel", "--kuru"],
        ["86", "--manuel", "--motor", "antigravity"],
        ["86", "--manuel", "--kopyala"],
    ):
        with pytest.raises(SystemExit) as e:
            SB.main(argv)
        assert e.value.code == 2
        capsys.readouterr()


def test_incele_oneriler_yoksa_ipucu_verir(tmp_path, monkeypatch, capsys):
    _ortam_kur(tmp_path, monkeypatch, no=86)
    assert SB.main(["86", "incele"]) == 1
    assert "sablon 86 oneriler" in capsys.readouterr().out
