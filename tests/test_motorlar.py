# -*- coding: utf-8 -*-
"""motorlar.py: sahte claude/codex/agy kabuk betikleriyle (LOTM_CLAUDE/LOTM_CODEX/LOTM_AGY)."""

from pathlib import Path

import motorlar as M
import sonra as S


def _betik(yol: Path, govde: str) -> Path:
    yol.write_text("#!/bin/sh\n" + govde, encoding="utf-8")
    yol.chmod(0o755)
    return yol


def _claude(t: Path, monkeypatch, govde='echo "$@" > "$(dirname "$0")/args"\ncat\n'):
    monkeypatch.setenv("LOTM_CLAUDE", str(_betik(t / "claude", govde)))
    return t / "args"


def _codex(t: Path, monkeypatch):
    # --output-last-message'dan sonraki argumana "SON: <stdin>" yazar, ekrana iz basar.
    _betik(t / "codex", 'echo "$@" > "$(dirname "$0")/args"\n'
                        'while [ $# -gt 0 ]; do [ "$1" = --output-last-message ] && f="$2"; shift; done\n'
                        'printf "SON: " > "$f"; cat >> "$f"\necho "codex iz satiri"\n')
    monkeypatch.setenv("LOTM_CODEX", f"{t / 'codex'} exec")
    return t / "args"


def _agy(t: Path, monkeypatch):
    # stdin'den bir sey gelirse STDIN basar; -p='<dosya> dosyasını...' yolunu acar.
    _betik(t / "agy", 'echo "$@" > "$(dirname "$0")/args"\n'
                      'g=$(cat); [ -n "$g" ] && echo STDIN\n'
                      'for a; do f="$a"; done\nf=${f#-p=}; f=${f%% dosyasını*}\n'
                      'echo "$f" > "$(dirname "$0")/yol"\nprintf "CEVAP: "; cat "$f"\n')
    monkeypatch.setenv("LOTM_AGY", f"{t / 'agy'} --output-format text --disable-slash-commands --mode plan")
    return t / "args"


def test_claude_stdin_ve_ek_argumanlar(tmp_path, monkeypatch):
    args = _claude(tmp_path, monkeypatch)
    s = M.calistir("merhaba", "claude", sure=30, cwd=tmp_path, ek_argumanlar=["--tools", "x"], kota={})
    assert s.ok and s.metin == "merhaba" and s.motor == "claude"
    a = args.read_text()
    assert "--model" in a and "--effort" in a and a.rstrip().endswith("--tools x")


def test_codex_son_mesaj_dosyasi_silinir(tmp_path, monkeypatch):
    args = _codex(tmp_path, monkeypatch)
    oneki = tmp_path / "cikti.md"
    s = M.calistir("girdi metni", "codex", sure=30, cwd=tmp_path, gecici=oneki, kota={})
    assert s.ok and s.metin == "SON: girdi metni"  # stdout'taki iz degil, son mesaj
    assert "-s read-only" in args.read_text()
    assert not (tmp_path / "cikti.md.codex-son").exists()


def test_agy_stdin_yok_istem_dosyada_ve_silinir(tmp_path, monkeypatch):
    args = _agy(tmp_path, monkeypatch)
    is_ = tmp_path / "is"
    is_.mkdir()
    s = M.calistir("x" * 200_000 + "\nson", "antigravity", sure=30, cwd=is_, kota={})
    assert s.ok and s.metin.startswith("CEVAP: xxx") and "STDIN" not in s.metin
    a = args.read_text()
    assert "-p=" in a and "--mode plan" in a and "--effort" not in a
    yol = Path((tmp_path / "yol").read_text().strip())
    assert yol.is_absolute() and yol.parent == is_.resolve()
    assert list(is_.iterdir()) == []  # gecici girdi silindi


def test_agy_arac_isterse_claude(tmp_path, monkeypatch, capsys):
    _agy(tmp_path, monkeypatch)
    args = _claude(tmp_path, monkeypatch)
    s = M.calistir("selam", "antigravity", sure=30, araclar=["Read"], cwd=tmp_path, kota={})
    assert s.ok and s.motor == "claude" and "--allowedTools Read" in args.read_text()
    assert "antigravity arac izni ayarlanamiyor" in capsys.readouterr().out


def test_kota_dolunca_bir_daha_cagrilmaz(tmp_path, monkeypatch, capsys):
    _claude(tmp_path, monkeypatch, 'cat >/dev/null\necho "You have hit your usage limit" >&2\nexit 1\n')
    kota = {}
    s = M.calistir("a", "claude", sure=30, cwd=tmp_path, kota=kota)
    assert not s.ok and s.kota and "usage limit" in kota["claude"]
    out = capsys.readouterr().out
    assert "HATA (cikis 1)" in out and "KOTA claude:" in out
    _claude(tmp_path, monkeypatch)  # artik basarirdi, ama denenmez
    s = M.calistir("a", "claude", sure=30, cwd=tmp_path, kota=kota)
    assert not s.ok and "ATLANDI claude" in capsys.readouterr().out


def test_komut_yoksa_hata_ve_motor_sec_duser(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOTM_CLAUDE", str(tmp_path / "yok-boyle"))
    assert not M.calistir("a", "claude", sure=30, cwd=tmp_path, kota={}).ok
    assert "HATA: claude komutu bulunamadi" in capsys.readouterr().out
    monkeypatch.setenv("LOTM_CODEX", str(tmp_path / "yok-boyle"))
    monkeypatch.delenv("LOTM_MOTOR_CEVIR", raising=False)
    assert M.motor_sec("cevir", {"cevir": "codex"}) == "claude"
    monkeypatch.setenv("LOTM_MOTOR_CEVIR", "codex")
    _codex(tmp_path, monkeypatch)
    assert M.motor_sec("cevir") == "codex"


def test_sonra_yurut_motor_etiketi_ve_ortak_ad(tmp_path, monkeypatch):
    assert S.KOTA_DOLU is M.KOTA_DOLU and S.motor_sec is M.motor_sec
    _codex(tmp_path, monkeypatch)
    _claude(tmp_path, monkeypatch)
    monkeypatch.setattr(S, "KOTA_DOLU", {})
    girdi, cikti = tmp_path / "1_okuma_girdi.md", tmp_path / "1_okuma_cikti.md"
    girdi.write_text("metin", encoding="utf-8")
    assert S.yurut(girdi, cikti, None, 30, None, "codex")
    assert cikti.read_text(encoding="utf-8").startswith("SON: metin")
    assert M.etiket_oku(cikti) == "codex"
    assert S.yurut(girdi, cikti, None, 30, None, "claude")
    assert not (tmp_path / "1_okuma_cikti.md.motor").exists() and M.etiket_oku(cikti) == "claude"


def test_cevir_motor_adi():
    import cevir
    assert cevir.motor_adi("claude", "sonnet") == "sonnet"
    assert cevir.motor_adi("claude", None) == M.VARSAYILAN_MODEL
    assert cevir.motor_adi("codex", None).startswith("codex")


def test_agy_arac_dususu_claude_kotasina_uyar(tmp_path, monkeypatch, capsys):
    _agy(tmp_path, monkeypatch)
    _claude(tmp_path, monkeypatch)
    kota = {"claude": "session limit"}
    s = M.calistir("selam", "antigravity", sure=30, araclar=["Read"], cwd=tmp_path, kota=kota)
    assert not s.ok and s.kota and s.motor == "claude"
    assert "ATLANDI claude" in capsys.readouterr().out


def test_stdout_kota_stderr_gurultusunde_kacmaz(tmp_path, monkeypatch):
    _claude(tmp_path, monkeypatch,
            'cat >/dev/null\necho "DeprecationWarning: minor" >&2\n'
            'echo "You have hit your session limit · resets 6:30am"\nexit 1\n')
    kota = {}
    s = M.calistir("a", "claude", sure=30, cwd=tmp_path, kota=kota)
    assert not s.ok and s.kota and "session limit" in kota["claude"]


def test_bos_ortam_ve_bilinmeyen_motor(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setenv("LOTM_CODEX", "")
    assert M.codex_komutu(tmp_path / "son")[0] == "codex"
    with pytest.raises(ValueError):
        M.calistir("a", "bilinmeyen", sure=30, cwd=tmp_path, kota={})


def test_bes_saatlik_kota_yakalanir():
    assert M.KOTA.search("You've hit your 5-hour limit · resets 5:50pm (Europe/Istanbul) · out of usage credits")
    assert M.KOTA.search("out of credits")


def test_ikinci_motor_secimler(tmp_path, monkeypatch):
    # Varsayilan motorlar zamanla degisir; yalniz acik secim ve dusus sinanir.
    _codex(tmp_path, monkeypatch)
    _agy(tmp_path, monkeypatch)
    monkeypatch.delenv("LOTM_MOTOR_SADAKAT2", raising=False)
    assert M.ikinci_motor("codex", {"sadakat2": "antigravity"}) == "antigravity"
    assert M.ikinci_motor("antigravity", {"sadakat2": "codex"}) == "codex"
    assert M.ikinci_motor("codex", {"sadakat2": "codex"}) == "claude"  # birinciyle ayni olamaz
    monkeypatch.setenv("LOTM_CODEX", str(tmp_path / "yok-boyle"))
    assert M.ikinci_motor("antigravity", {"sadakat2": "codex"}) == "claude"


def test_model_param_codex_agy_ve_dususte_sizmaz(tmp_path, monkeypatch):
    codex_args = _codex(tmp_path, monkeypatch)
    # Eski claude-only 'model' parametresi codex'e sizmamali (sonra/cevir uyumlulugu)
    s = M.calistir("girdi", "codex", model="sonnet", sure=30, cwd=tmp_path, kota={})
    assert s.ok and "sonnet" not in codex_args.read_text()

    # Acik motor_model yalniz hedef motora uygulanir
    s = M.calistir(
        "girdi", "codex", motor_model="o4-mini", sure=30, cwd=tmp_path,
        codex_sandbox="workspace-write", kota={},
    )
    assert s.ok and "-m o4-mini" in codex_args.read_text() and "-s workspace-write" in codex_args.read_text()

    agy_args = _agy(tmp_path, monkeypatch)
    sahne = tmp_path / "sahne"
    sahne.mkdir()
    s = M.calistir(
        "girdi", "antigravity", motor_model="gemini-pro", sure=30, cwd=tmp_path,
        agy_yazma_dizini=sahne, kota={},
    )
    a = agy_args.read_text()
    assert s.ok and "--model gemini-pro" in a and "--mode accept-edits" in a and str(sahne.resolve()) in a

    # antigravity + araclar -> claude dususunde antigravity motor_model'i claude'a gecmemeli
    claude_args = _claude(tmp_path, monkeypatch)
    s = M.calistir(
        "girdi", "antigravity", motor_model="gemini-pro", sure=30, araclar=["Read"], cwd=tmp_path, kota={},
    )
    assert s.ok and s.motor == "claude"
    assert "gemini-pro" not in claude_args.read_text()


def test_seviye_model_secimi_ve_override(monkeypatch):
    import pytest

    for deg in (
        "LOTM_MODEL",
        "LOTM_CODEX_MODEL",
        "LOTM_AGY_MODEL",
        "LOTM_SEVIYE",
        "LOTM_SEVIYE_SADAKAT",
        "LOTM_SEVIYE_OKUMA",
    ):
        monkeypatch.delenv(deg, raising=False)

    # Bos seviye (adim olmadan) mevcut varsayilanlari korur
    assert M.model_ve_efor("claude")[0] == M.VARSAYILAN_MODEL
    assert M.model_ve_efor("codex")[0] == M.CODEX_MODEL
    assert M.model_ve_efor("antigravity")[0] == M.AGY_MODEL

    # Adim basina varsayilanlar (VARSAYILAN_SEVIYE)
    assert M.seviye_sec("okuma") == "yuksek"
    assert M.seviye_sec("sadakat") == "orta"
    assert M.seviye_sec("sadakat2") == "orta"
    assert M.seviye_sec("birlestir") == "yuksek"
    assert M.model_ve_efor("claude", adim="okuma")[0] == "opus"
    assert M.model_ve_efor("codex", adim="sadakat")[0] == "gpt-6.2-sol"
    assert M.model_ve_efor("antigravity", adim="sadakat2")[0] == "gemini-helium-high"

    # LOTM_SEVIYE_<ADIM> genel LOTM_SEVIYE'yi ve varsayilani ezer
    monkeypatch.setenv("LOTM_SEVIYE", "orta")
    monkeypatch.setenv("LOTM_SEVIYE_SADAKAT", "yuksek")
    assert M.seviye_sec("okuma") == "orta"
    assert M.seviye_sec("sadakat") == "yuksek"
    assert M.model_ve_efor("codex", adim="sadakat")[0] == "gpt-6.3-astra"
    assert M.model_ve_efor("claude", adim="okuma")[0] == "sonnet"

    # secimler sozlugu ortam degiskenlerini ezer
    assert M.seviye_sec("sadakat", {"sadakat": "mid"}) == "orta"
    monkeypatch.delenv("LOTM_SEVIYE_SADAKAT", raising=False)

    # orta / mid
    monkeypatch.setenv("LOTM_SEVIYE", "orta")
    assert M.model_ve_efor("claude")[0] == "sonnet"
    assert M.model_ve_efor("codex")[0] == "gpt-6.2-sol"
    assert M.model_ve_efor("antigravity")[0] == "gemini-helium-high"

    monkeypatch.setenv("LOTM_SEVIYE", "mid")
    assert M.model_ve_efor("claude")[0] == "sonnet"
    assert M.model_ve_efor("codex")[0] == "gpt-6.2-sol"
    assert M.model_ve_efor("antigravity")[0] == "gemini-helium-high"

    # yuksek / high
    monkeypatch.setenv("LOTM_SEVIYE", "yuksek")
    assert M.model_ve_efor("claude")[0] == "opus"
    assert M.model_ve_efor("codex")[0] == "gpt-6.3-astra"
    assert M.model_ve_efor("antigravity")[0] == "gemini-4-neon-high"

    monkeypatch.setenv("LOTM_SEVIYE", "high")
    assert M.model_ve_efor("claude")[0] == "opus"
    assert M.model_ve_efor("codex")[0] == "gpt-6.3-astra"
    assert M.model_ve_efor("antigravity")[0] == "gemini-4-neon-high"

    # Motor basina acik ortam degiskeni (bos dize dahil) seviyeyi ezer
    monkeypatch.setenv("LOTM_SEVIYE", "orta")
    monkeypatch.setenv("LOTM_MODEL", "")
    monkeypatch.setenv("LOTM_CODEX_MODEL", "gpt-6.3-astra")
    monkeypatch.setenv("LOTM_AGY_MODEL", "gemini-4-neon-high")
    assert M.model_ve_efor("claude")[0] == ""
    assert M.model_ve_efor("codex")[0] == "gpt-6.3-astra"
    assert M.model_ve_efor("antigravity")[0] == "gemini-4-neon-high"

    # Bilinmeyen seviye hata verir (astra kaldirildi)
    with pytest.raises(ValueError):
        M.seviye_modeli("claude", "bilinmeyen")
    with pytest.raises(ValueError):
        M.seviye_modeli("codex", "astra")
    with pytest.raises(SystemExit):
        M.seviye_sec("okuma", {"okuma": "bilinmeyen"})


def test_adim_calistir_ve_cevap_ayari_ile_uygulanir(tmp_path, monkeypatch):
    for deg in (
        "LOTM_MODEL",
        "LOTM_CODEX_MODEL",
        "LOTM_AGY_MODEL",
        "LOTM_SEVIYE",
        "LOTM_SEVIYE_SADAKAT",
        "LOTM_SEVIYE_SADAKAT2",
        "LOTM_SEVIYE_OKUMA",
    ):
        monkeypatch.delenv(deg, raising=False)

    claude_args = _claude(tmp_path, monkeypatch)
    codex_args = _codex(tmp_path, monkeypatch)
    agy_args = _agy(tmp_path, monkeypatch)

    assert M.calistir("g", "claude", sure=30, cwd=tmp_path, kota={}, adim="okuma").ok
    assert "--model opus" in claude_args.read_text()

    assert M.calistir("g", "codex", sure=30, cwd=tmp_path, kota={}, adim="sadakat").ok
    assert "-m gpt-6.2-sol" in codex_args.read_text()

    assert M.calistir("g", "antigravity", sure=30, cwd=tmp_path, kota={}, adim="sadakat2").ok
    assert "--model gemini-helium-high" in agy_args.read_text()

    assert M.cevap_ayari("g", "g", "codex", None, adim="sadakat")["model"] == "gpt-6.2-sol"
    assert M.cevap_ayari("g", "g", "antigravity", None, adim="sadakat2")["model"] == "gemini-helium-high"
    assert M.cevap_ayari("g", "g", "claude", None, adim="okuma")["model"] == "opus"




def test_onayar_secimi_onceligi_ve_bozuk_dosya(tmp_path, monkeypatch, capsys):
    import pytest

    for komut in ("LOTM_CLAUDE", "LOTM_CODEX", "LOTM_AGY"):
        monkeypatch.setenv(komut, str(_betik(tmp_path / komut.lower(), "")))
    for ad in ("LOTM_ONAYAR", "LOTM_MOTOR_CEVIR", "LOTM_MOTOR_SABLON", "LOTM_MOTOR_SADAKAT"):
        monkeypatch.delenv(ad, raising=False)
    yol = tmp_path / "Tools" / "motor.json"
    monkeypatch.setattr(M, "ONAYAR_YOLU", yol)
    assert M.onayar() == "varsayilan"
    assert (M.motor_sec("sablon"), M.motor_sec("cevir")) == ("antigravity", "claude")

    for one in M.MOTORLAR:
        assert M.main([one]) == 0
        d = {x["adim"]: (x["motor"], x["model"]) for x in M.ozet()["adimlar"]}
        # Ön ayar adını şablonu yazan motordan alır, her biri üç motoru da kullanır.
        assert d["sablon"][0] == one
        assert {m for m, _ in d.values()} == set(M.MOTORLAR)
        # Çeviren motor sadakatte tek başına kalmaz; çift okuyucular ayrı motorlardır.
        assert d["cevir"][0] != d["sadakat"][0] != d["sadakat2"][0]
        assert d["okuma"][0] != d["okuma2"][0]
        assert M.ikinci_motor(d["okuma"][0], adim="okuma") == d["okuma2"][0]
    M.main(["codex"])
    assert dict((x["adim"], x["model"]) for x in M.ozet()["adimlar"])["sablon"] == "gpt-6.3-astra"

    # Bayrak ve adım değişkeni ön ayarı ezer; hat'ın sabitlediği ön ayar dosyayı ezer.
    monkeypatch.setenv("LOTM_MOTOR_CEVIR", "claude")
    assert M.motor_sec("cevir") == "claude"
    assert M.motor_sec("cevir", {"cevir": "antigravity"}) == "antigravity"
    monkeypatch.setenv("LOTM_ONAYAR", "varsayilan")
    assert M.motor_sec("sablon") == "antigravity"
    monkeypatch.delenv("LOTM_ONAYAR")

    for bozuk in ("{", "[]", '{"onayar": "x"}', '{"onayar": []}'):
        yol.write_text(bozuk, encoding="utf-8")
        assert M.onayar() == "varsayilan"
    assert "UYARI" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        M.main(["bilinmeyen"])
