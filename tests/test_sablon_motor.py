"""sablon.py --motor / --deneme (30 Kas): dosya yazamayan motor icin isaretli cevap."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import motorlar as M  # noqa: E402
import sablon as S  # noqa: E402


def test_cevabi_ayir_uc_bolum():
    metin = "\n".join([
        S.DOSYA_ISARETI.format("Ch_9.md"), "# Şablon", "satır", "",
        S.DOSYA_ISARETI.format("Ch_9_zh.tsv"), "```tsv", "a\tb", "```",
        S.SOHBET_ISARETI, "## Tarama makbuzu", "yok",
    ])
    p = S.cevabi_ayir(metin, 9)
    assert p["Ch_9.md"] == "# Şablon\nsatır\n"
    assert p["Ch_9_zh.tsv"] == "a\tb\n"  # kod blogu soyulur
    assert p["sohbet.md"].startswith("## Tarama makbuzu")


def test_cevabi_ayir_isaretsiz_bos():
    assert S.cevabi_ayir("bir şey yazdım", 9) == {}


def test_istem_antigravity_dosya_yazdirmaz(tmp=Path("/tmp")):
    i = S.istem_kur(9, tmp, [], beceri=[], motor="antigravity", izinler=[])
    assert S.DOSYA_ISARETI.format("Ch_9.md") in i and S.SOHBET_ISARETI in i
    assert "dosyasına yaz" not in i
    assert "Hiçbir kabuk komutu çalıştırma" in i and "Grep ile ara" not in i
    c = S.istem_kur(9, tmp, [], beceri=[], motor="claude")
    assert "dosyasına yaz" in c and S.SOHBET_ISARETI not in c
    assert "Grep ile ara" in c and "bolum.py" in c


def test_agy_komutu_dosya_okur():
    eski = M.agy_komutu(Path("/x/g.md"))[-1]
    yeni = M.agy_komutu(Path("/x/g.md"), dosya_okur=True)[-1]
    assert "başka dosya açma" in eski
    assert "başka dosya açma" not in yeni and "yazma" in yeni
    yalniz_oku = M.agy_komutu(Path("/x/g.md"), dosya_okur=True,
                              ayarlar={"permissions": {"allow": ["read_file(/x)"]}})
    assert "kabuk komutu çalıştırma" in yalniz_oku[-1]
    izinli = M.agy_komutu(Path("/x/g.md"), dosya_okur=True,
                          ayarlar={"permissions": {"allow": ["read_file(/x)", "command(grep)"]}})
    assert "--settings" in izinli and "command(grep)" in izinli[izinli.index("--settings") + 1]
    assert "izin verdiği komutları" in izinli[-1]


def test_istem_agy_izinli_komutlar(tmp=Path("/tmp")):
    i = S.istem_kur(9, tmp, [], beceri=[], motor="antigravity",
                    izinler=["read_file(/x)", "command(python3 /x/bolum.py)", "command(grep)"])
    assert "`python3 /x/bolum.py`" in i and "`grep`" in i
    assert "read_file(" not in i
    assert "Her komut tek başına çalışır" in i and "bolum.py" in i


def test_agy_izinleri_ortamdan_ve_bicim(tmp_path):
    os.environ["LOTM_AGY_SABLON_IZIN"] = "[]"
    try:
        assert S.agy_izinleri() == []
    finally:
        del os.environ["LOTM_AGY_SABLON_IZIN"]
    izinler = S.agy_izinleri(tmp_path)
    # agy'de sonda '*' glob degil literal token sayilir; hicbir command(...) '*)' ile bitmemeli.
    assert all(not x.endswith("*)") for x in izinler)
    assert f"read_file({S.KOK.resolve()})" in izinler
    assert f"read_file({tmp_path.resolve()})" in izinler
    assert any("bolum.py)" in x and x.startswith("command(python3 ") for x in izinler)
    assert any("sozluk_ara.py)" in x and x.startswith("command(python3 ") for x in izinler)
    for k in ("grep", "egrep", "fgrep", "rg", "nl", "diff", "ls"):
        assert f"command({k})" in izinler
    for yasak in ("sed", "awk", "find", "sort", "uniq", "tee"):
        assert f"command({yasak})" not in izinler


def test_arguman_deneme_ve_codex():
    os.environ.pop("LOTM_MOTOR_SABLON", None)
    a = S._arguman_cozumle(["109", "--deneme"])
    assert a.motor == "claude" and a.model == os.environ.get("LOTM_SABLON_MODEL", "opus[1m]")
    try:
        S._arguman_cozumle(["109", "--motor", "codex"])
        assert False
    except SystemExit:
        pass
    try:
        S._arguman_cozumle(["109", "devam", "--deneme"])
        assert False
    except SystemExit:
        pass


def test_tarot_uyarisi_esik(tmp_path=None):
    import tempfile
    k = Path(tempfile.mkdtemp())
    (k / "kaynak.md").write_text("愚者先生 正义小姐 倒吊人先生 " * 3, encoding="utf-8")
    assert S.tarot_uyarisi(k, "antigravity", "gemini-4-neon-high", False) is False
    assert S.tarot_uyarisi(k, "antigravity", "gemini-4-neon-high", True) is True
    assert S.tarot_uyarisi(k, "antigravity", "gemini-4-carbon-high", False) is True
    assert S.tarot_uyarisi(k, "claude", "opus[1m]", False) is True
    (k / "kaynak.md").write_text("灰雾之上 正义", encoding="utf-8")
    assert S.tarot_uyarisi(k, "antigravity", "gemini-4-neon-high", False) is True


def test_varsayilan_motor_neon():
    import shutil
    a = S._arguman_cozumle(["120"])
    if shutil.which("agy"):
        assert a.motor == "antigravity" and a.model == S.SABLON_AGY_MODEL
    else:
        assert a.motor == "claude"  # agy yoksa motor_sec claude'a duser
