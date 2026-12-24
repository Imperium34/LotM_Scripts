"""Canlı hesap kullanmadan üç CLI protokolünü kabuk girişinden sına."""

import os
import subprocess

import pytest
from conftest import BETIKLER


SAHTE_CLI = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

def oku():
    return json.loads(input())

def yaz(veri):
    print(json.dumps(veri), flush=True)

eksik = os.getenv("SAHTE_KOTA_EKSIK") == "1"
cli = Path(sys.argv[0]).name
if cli == "claude":
    def yanit(tur, veri):
        assert oku() == {
            "type": "control_request", "request_id": tur, "request": {
                "subtype": tur, **({"skip_behaviors": True} if tur == "get_usage" else {})
            }
        }
        yaz({"type": "control_response", "response": {
            "request_id": tur, "subtype": "success", "response": veri
        }})

    yanit("initialize", {})
    yanit("get_usage", {"rate_limits_available": True, "rate_limits": {
        "five_hour": {"utilization": 12.5, "resets_at": "2030-01-01T00:00:00Z"},
        "seven_day": None,
        "model_scoped": [{"display_name": "Fable", "utilization": 100}]
    }})
elif cli == "codex":
    assert sys.argv[1:] == ["app-server"]
    ilk = oku()
    assert ilk["method"] == "initialize"
    yaz({"id": ilk["id"], "result": {}})
    assert oku()["method"] == "initialized"
    istek = oku()
    assert istek["method"] == "account/rateLimits/read"
    if eksik:
        yaz({"id": istek["id"], "error": {"message": "no account quota"}})
    else:
        kota = {"primary": {"usedPercent": 23, "windowDurationMins": 300, "resetsAt": 1893456000}}
        yaz({"id": istek["id"], "result": {
            "rateLimits": kota, "rateLimitsByLimitId": {"codex": kota, "extra": {
                "limitName": "Spark", "secondary": {"usedPercent": 0, "windowDurationMins": 10080}
            }}
        }})
elif sys.argv[1:] == ["--version"]:
    print("1.1.10" if eksik else "1.5.21")
else:
    Path("agy-kota-cagrildi").touch()
    assert sys.argv[1:] == ["-p", "/usage", "--output-format", "json"]
    yaz({"command": {"data": {"groups": [
        {"name": "Gemini Models", "buckets": [
            {"window": "weekly", "remaining_fraction": 0.94, "reset_time": "2030-01-01T00:00:00Z"},
            {"window": "5h", "remaining_fraction": 1, "disabled": True}
        ]},
        {"name": "Claude and GPT models", "buckets": [
            {"window": "5h", "remaining_fraction": 0}
        ]}
    ]}}})
"""


@pytest.fixture
def kullanim_calistir(tmp_path):
    for ad in ("claude", "codex", "agy"):
        cli = tmp_path / ad
        cli.write_text(SAHTE_CLI, encoding="utf-8")
        cli.chmod(0o755)

    def calistir(bayrak, *, eksik=False):
        ortam = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", TZ="UTC",
                     LOTM_KOK=str(tmp_path), SAHTE_KOTA_EKSIK=str(int(eksik)))
        return subprocess.run(
            ["bash", str(BETIKLER / "calistir.sh"), bayrak],
            cwd=tmp_path, env=ortam, capture_output=True, text=True, timeout=10,
        )

    return calistir


def test_kullanim_kalan_kotalar_ve_yenilenme(kullanim_calistir):
    sonuc = kullanim_calistir("kullanim")
    assert sonuc.returncode == 0, sonuc.stdout + sonuc.stderr
    claude, codex_ve_agy = sonuc.stdout.split("\nCodex\n")
    codex, agy = codex_ve_agy.split("\nAntigravity\n")
    assert "%87,5 kaldı" in claude and "Fable" in claude and "%0 kaldı" in claude
    assert codex.count("%77 kaldı") == 1 and "Spark · Haftalık" in codex
    assert "Gemini Models · Haftalık" in agy and "%94 kaldı" in agy
    assert "Claude and GPT" not in agy
    assert "%100 kaldı" not in agy
    assert sonuc.stdout.count("2030-01-01 00:00 UTC") == 3
    # Yenilenme uzaktaysa eşit harcama işareti çubuğun sonunda durur.
    assert "█" * 19 + "┃" in agy
    assert "░" * 20 in claude  # %0, yenilenme yok: işaretsiz boş çubuk


def test_kullanim_kismi_sonuc_ve_eski_agy(kullanim_calistir, tmp_path):
    sonuc = kullanim_calistir("kullanim", eksik=True)
    assert sonuc.returncode == 1
    assert "%87,5 kaldı" in sonuc.stdout
    assert "codex → /status" in sonuc.stdout
    assert "agy 1.1.11 veya üstü gerekiyor" in sonuc.stdout
    assert not (tmp_path / "agy-kota-cagrildi").exists()
