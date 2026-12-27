"""Üç yerel CLI'dan abonelik kotasını sorgula."""

from __future__ import annotations

import argparse
import json
import os
import re
import select
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone

SURE = 20


class KotaHatasi(RuntimeError):
    pass


def _nesne(deger):
    return deger if isinstance(deger, dict) else {}


def _nesneler(deger):
    if isinstance(deger, list):
        yield from (oge for oge in deger if isinstance(oge, dict))


def _kalan(kullanilan):
    if type(kullanilan) in (int, float) and kullanilan >= 0:
        return max(0, 100 - kullanilan)
    return None


def _tarih(deger):
    try:
        if isinstance(deger, str):
            tarih = datetime.fromisoformat(deger.replace("Z", "+00:00"))
        elif type(deger) in (int, float) and deger > 0:
            tarih = datetime.fromtimestamp(deger, timezone.utc)
        else:
            return None
        return tarih if tarih.tzinfo else tarih.astimezone()
    except (OSError, OverflowError, ValueError):
        return None


SAAT5 = 5 * 3600
HAFTA = 7 * 24 * 3600
CUBUK = 20


def _tempo(tarih, pencere):
    """Eşit hızla harcansaydı şu an kalacak yüzde (pencere saniye)."""
    if tarih is None or not pencere:
        return None
    kalan_sn = (tarih - datetime.now(timezone.utc)).total_seconds()
    return min(100.0, max(0.0, 100 * kalan_sn / pencere))


def _cubuk(kalan, tempo):
    """Dolu kısım kalan kota; ┃ eşit harcamada olunacak yer."""
    dolu = round(kalan / 100 * CUBUK)
    hucreler = ["█"] * dolu + ["░"] * (CUBUK - dolu)
    if tempo is not None:
        hucreler[min(CUBUK - 1, round(tempo / 100 * CUBUK))] = "┃"
    return "".join(hucreler)


def _kota(ad, kalan, yenilenme, pencere=None, genel=True):
    """genel: hattın kullandığı modelleri sınırlar (yalnız tek bir başka modele ait değil)."""
    return {"ad": ad, "kalan": kalan, "yenilenme": _tarih(yenilenme), "pencere": pencere, "genel": genel}


def _satir(kota):
    ad, kalan, tarih, pencere = (kota[k] for k in ("ad", "kalan", "yenilenme", "pencere"))
    yuzde = f"%{kalan:.1f}".removesuffix(".0").replace(".", ",")
    metin = f"  {ad:<36} {_cubuk(kalan, _tempo(tarih, pencere))} {yuzde:>6} kaldı"
    if tarih is None:
        return metin
    return f"{metin}  |  Yenilenme {tarih.astimezone().strftime('%Y-%m-%d %H:%M %Z')}"


def _json_akisi(fd):
    son = time.monotonic() + SURE
    tampon = b""
    while (kalan := son - time.monotonic()) > 0 and select.select([fd], [], [], kalan)[0]:
        parca = os.read(fd, 65536)
        if not parca:
            return
        *satirlar, tampon = (tampon + parca).split(b"\n")
        for satir in satirlar:
            try:
                veri = json.loads(satir)
            except ValueError:
                continue
            if isinstance(veri, dict):
                yield veri
    raise TimeoutError


@contextmanager
def _oturum(komut):
    with subprocess.Popen(
        komut, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, bufsize=0,
    ) as surec:
        try:
            yield surec.stdin, _json_akisi(surec.stdout.fileno())
        finally:
            surec.stdin.close()
            try:
                surec.wait(timeout=1)
            except subprocess.TimeoutExpired:
                surec.kill()


def _gonder(girdi, mesaj):
    girdi.write(json.dumps(mesaj).encode("utf-8") + b"\n")
    girdi.flush()


def _yanit(akis, anahtar, kimlik):
    return next((mesaj for mesaj in akis if mesaj.get(anahtar) == kimlik), {})


def _claude_istek(girdi, yanitlar, tur, **alanlar):
    _gonder(girdi, {
        "type": "control_request", "request_id": tur,
        "request": {"subtype": tur, **alanlar},
    })
    yanit = _yanit(yanitlar, "request_id", tur)
    if yanit.get("subtype") != "success":
        raise KotaHatasi("Claude Code kullanım sorgusunu yanıtlamadı")
    return _nesne(yanit.get("response"))


def claude():
    # Agent SDK'nın deneysel get_usage isteği. Kullanıcı mesajı gönderilmez.
    komut = [
        "claude", "-p", "--safe-mode", "--no-session-persistence", "--verbose",
        "--input-format", "stream-json", "--output-format", "stream-json",
    ]
    with _oturum(komut) as (girdi, akis):
        yanitlar = (
            _nesne(mesaj.get("response")) for mesaj in akis
            if mesaj.get("type") == "control_response"
        )
        _claude_istek(girdi, yanitlar, "initialize")
        veri = _claude_istek(girdi, yanitlar, "get_usage", skip_behaviors=True)

    if veri.get("rate_limits_available") is False:
        raise KotaHatasi("Bu giriş yöntemi abonelik kotasını göstermiyor")
    kotalar = _nesne(veri.get("rate_limits"))
    pencereler = [
        ("5 saat", _nesne(kotalar.get("five_hour")), SAAT5, True),
        ("Haftalık · Tüm modeller", _nesne(kotalar.get("seven_day")), HAFTA, True),
        ("Haftalık · Opus", _nesne(kotalar.get("seven_day_opus")), HAFTA, True),
        ("Haftalık · Sonnet", _nesne(kotalar.get("seven_day_sonnet")), HAFTA, True),
        ("Haftalık · OAuth uygulamaları", _nesne(kotalar.get("seven_day_oauth_apps")), HAFTA, False),
    ]
    pencereler.extend(
        (f"Haftalık · {pencere['display_name']}", pencere, HAFTA, pencere["display_name"] in ("Opus", "Sonnet"))
        for pencere in _nesneler(kotalar.get("model_scoped")) if pencere.get("display_name")
    )
    return [
        _kota(ad, kalan, pencere.get("resets_at"), sure, genel)
        for ad, pencere, sure, genel in pencereler
        if (kalan := _kalan(pencere.get("utilization"))) is not None
    ]


def _sure_adi(dakika, varsayilan):
    if type(dakika) is not int or dakika <= 0:
        return varsayilan
    if dakika == 7 * 24 * 60:
        return "Haftalık"
    return f"{dakika // 60} saat" if dakika % 60 == 0 else f"{dakika} dk"


def codex():
    with _oturum(["codex", "app-server"]) as (girdi, akis):
        _gonder(girdi, {
            "method": "initialize", "id": 1,
            "params": {"clientInfo": {"name": "lotm-kullanim", "version": "1.0"}},
        })
        if "result" not in _yanit(akis, "id", 1):
            raise KotaHatasi("Codex app-server başlatılamadı")
        _gonder(girdi, {"method": "initialized"})
        _gonder(girdi, {"method": "account/rateLimits/read", "id": 2})
        yanit = _yanit(akis, "id", 2)
    veri = _nesne(yanit.get("result"))
    kotalar = _nesne(veri.get("rateLimitsByLimitId"))
    if not kotalar:
        kotalar = {"codex": veri.get("rateLimits")}

    satirlar = []
    for kimlik, kota in kotalar.items():
        kota = _nesne(kota)
        for anahtar, varsayilan in (("primary", "Birincil"), ("secondary", "İkincil")):
            pencere = _nesne(kota.get(anahtar))
            kalan = _kalan(pencere.get("usedPercent"))
            if kalan is None:
                continue
            dakika = pencere.get("windowDurationMins")
            ad = _sure_adi(dakika, varsayilan)
            if kimlik != "codex":
                ad = f"{kota.get('limitName') or kimlik} · {ad}"
            sure = dakika * 60 if type(dakika) is int and dakika > 0 else None
            satirlar.append(_kota(ad, kalan, pencere.get("resetsAt"), sure, kimlik == "codex"))
    return satirlar


def antigravity():
    surum = subprocess.run(
        ["agy", "--version"], capture_output=True, text=True, check=True, timeout=5,
    ).stdout
    eslesme = re.search(r"\b(\d+)\.(\d+)\.(\d+)\b", surum)
    # Daha eski sürümler /usage metnini model istemi olarak gönderebilir.
    if not eslesme or tuple(map(int, eslesme.groups())) < (1, 1, 11):
        raise KotaHatasi("Kota sorgusu için agy 1.1.11 veya üstü gerekiyor")
    sonuc = subprocess.run(
        ["agy", "-p", "/usage", "--output-format", "json"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=SURE,
    )
    if sonuc.returncode == 2:
        raise KotaHatasi("agy bu giriş için abonelik kotasını döndürmedi")
    sonuc.check_returncode()
    komut = _nesne(_nesne(json.loads(sonuc.stdout)).get("command"))
    gruplar = _nesne(komut.get("data")).get("groups")
    satirlar = []
    for grup in _nesneler(gruplar):
        grup_adi = grup.get("name") or "Kota"
        # Antigravity'deki Claude/GPT kotası kullanılmıyor; yalnız Gemini kalsın.
        if grup_adi.lower().startswith(("claude", "gpt")):
            continue
        for pencere in _nesneler(grup.get("buckets")):
            kalan = pencere.get("remaining_fraction")
            if pencere.get("disabled") or type(kalan) not in (int, float) or not 0 <= kalan <= 1:
                continue
            tur = pencere.get("window")
            sure = pencere.get("name")
            if isinstance(tur, str):
                sure = {"5h": "5 saat", "weekly": "Haftalık"}.get(tur, sure or tur)
            ad = f"{grup_adi} · {sure}" if sure else grup_adi
            uzunluk = {"5h": SAAT5, "weekly": HAFTA}.get(tur)
            satirlar.append(_kota(ad, 100 * kalan, pencere.get("reset_time"), uzunluk))
    return satirlar


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="./calistir.sh kullanim",
        description="Claude Code, Codex ve Antigravity için kalan abonelik kotasını göster.",
    )
    ap.add_argument("--json", action="store_true", help="motor başına kotalar, JSON (widget köprüsü okur)")
    a = ap.parse_args(argv)
    motorlar = (
        ("Claude Code", claude, "claude → /usage"),
        ("Codex", codex, "codex → /status"),
        ("Antigravity", antigravity, "agy → /usage"),
    )
    kod, veri = 0, {}
    with ThreadPoolExecutor(max_workers=len(motorlar)) as havuz:
        sorgular = [havuz.submit(sorgu) for _, sorgu, _ in motorlar]
        for (ad, islev, elle), sorgu in zip(motorlar, sorgular):
            if not a.json:
                print(ad)
            try:
                satirlar = sorgu.result()
                if not satirlar:
                    raise KotaHatasi("Kota bilgisi alınamadı")
            except KotaHatasi as hata:
                mesaj = str(hata)
            except FileNotFoundError:
                mesaj = "CLI bulunamadı"
            except (TimeoutError, subprocess.TimeoutExpired):
                mesaj = "Kota sorgusu zaman aşımına uğradı"
            except (OSError, ValueError, subprocess.CalledProcessError):
                mesaj = "CLI kota bilgisi döndüremedi"
            else:
                if a.json:
                    veri[islev.__name__] = {"kotalar": [
                        {**k, "yenilenme": k["yenilenme"] and int(k["yenilenme"].timestamp() * 1000)}
                        for k in satirlar]}
                else:
                    print(*map(_satir, satirlar), sep="\n")
                continue
            kod = 1
            if a.json:
                veri[islev.__name__] = {"hata": mesaj}
                continue
            print(f"  {mesaj}. Elle bakmak için {elle}.")
    if a.json:
        print(json.dumps(veri, ensure_ascii=False))
    return kod


if __name__ == "__main__":
    raise SystemExit(main())
