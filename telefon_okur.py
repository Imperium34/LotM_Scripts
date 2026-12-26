#!/usr/bin/env python3
"""Telefonda bölüm okumak ve doğrudan Markdown'a küçük düzeltmeler yapmak."""

from __future__ import annotations

import argparse
import errno
import hashlib
import ipaddress
import json
import os
import re
import secrets
import subprocess
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import bosta
import lotm
import okundu

PORT = 8765
VARLIKLAR = Path(__file__).with_name("telefon_okur")
SAYFALAR = {
    "/": ("index.html", "text/html"),
    "/okur.css": ("okur.css", "text/css"),
    "/okur.js": ("okur.js", "text/javascript"),
}
PARAGRAF = re.compile(r"^(?![^\S\r\n]*\r?$)[^\r\n]+(?:\r?\n(?![^\S\r\n]*\r?$)[^\r\n]+)*", re.M)
BOLUM_YOLU = re.compile(r"/api/bolum/([1-9][0-9]{0,3})")
OKUNDU_YOLU = re.compile(r"/api/okundu/([1-9][0-9]{0,3})")
TAILSCALE_AGI = ipaddress.IPv4Network("100.64.0.0/10")
OZEL_AGLAR = tuple(ipaddress.IPv4Network(ag) for ag in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
)) + (TAILSCALE_AGI,)
CAKISMA = "Bölüm dosyası değişti. Güncel metni görmek için sayfayı yenile."
KOD_KARAKTERLERI = "abcdefghjkmnpqrstuvwxyz23456789"
CEREZ_SURESI = 2592000  # 30 gün (inceleme_sunucu.py ile aynı)
BETIKLER = Path(__file__).resolve().parent


def jeton_al(yeni: bool = False) -> str:
    """Telefon kipinin kalici erisim anahtari (Reports/.telefon_jeton, 0600)."""
    yol = Path(os.environ.get("LOTM_TELEFON_JETON") or BETIKLER / "Reports" / ".telefon_jeton")
    if not yeni and yol.exists():
        jeton = yol.read_text(encoding="utf-8").strip()
        if len(jeton) >= 20:
            return jeton
    yol.parent.mkdir(parents=True, exist_ok=True)
    jeton = secrets.token_urlsafe(24)
    fd = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(jeton + "\n")
    return jeton


class OkurHatasi(Exception):
    def __init__(self, durum, mesaj):
        super().__init__(mesaj)
        self.durum = durum


def baslik_ve_govde(metin, no):
    baslik = f"Bölüm {no}"
    bom = int(metin.startswith("\ufeff"))
    fm = lotm.FRONT_MATTER.match(metin[bom:])
    if fm is None:
        return baslik, None
    try:
        bilgi = lotm.yaml_yukle("\n".join(fm[0].strip().splitlines()[1:-1]))
        if isinstance(bilgi, dict) and bilgi.get("title"):
            baslik = str(bilgi["title"]).strip() or baslik
    except lotm.yaml.YAMLError:
        pass
    return baslik, bom + fm.end()


def bolum_yolu(klasor, no):
    yol = klasor / f"{no:04d}.md"
    if not 0 < no < 10000 or yol.is_symlink() or not yol.is_file():
        raise FileNotFoundError(yol)
    return yol


def bolumler(klasor):
    liste = []
    for yol in sorted(klasor.glob("[0-9][0-9][0-9][0-9].md")):
        no = int(yol.stem)
        if no == 0:
            continue
        try:
            metin = bolum_yolu(klasor, no).read_text(encoding="utf-8")
        except (FileNotFoundError, UnicodeError):
            continue
        baslik, _ = baslik_ve_govde(metin, no)
        liste.append({"no": no, "baslik": baslik})
    return liste


class Bolum:
    def __init__(self, no, ham):
        self.ham = ham
        self.no = no
        self.metin = ham.decode("utf-8")
        self.baslik, govde = baslik_ve_govde(self.metin, no)
        if govde is None:
            raise OkurHatasi(422, "Bölümün üst bilgisi okunamadı.")
        self.bloklar = list(PARAGRAF.finditer(self.metin, govde))
        self.surum = hashlib.sha256(ham).hexdigest()

    def veri(self):
        return {"no": self.no, "baslik": self.baslik, "surum": self.surum,
                "paragraflar": [b[0].replace("\r\n", "\n") for b in self.bloklar]}

    def duzenle(self, yol, veri):
        sira, yeni, surum = (veri.get(alan) for alan in ("sira", "metin", "surum"))
        if type(sira) is not int or not isinstance(yeni, str) or not isinstance(surum, str):
            raise OkurHatasi(400, "Düzenleme isteği okunamadı.")
        if surum != self.surum:
            raise OkurHatasi(409, CAKISMA)
        if not 0 <= sira < len(self.bloklar):
            raise OkurHatasi(400, "Paragraf bulunamadı.")
        if not yeni.strip() or "\0" in yeni:
            raise OkurHatasi(400, "Paragraf metni gerekli.")
        eski = self.bloklar[sira]
        yeni = yeni.replace("\r\n", "\n").replace("\r", "\n")
        if yeni == eski[0].replace("\r\n", "\n"):
            return self
        if "\r\n" in self.metin:
            yeni = yeni.replace("\n", "\r\n")
        try:
            ham = (self.metin[:eski.start()] + yeni + self.metin[eski.end():]).encode("utf-8")
        except UnicodeError as hata:
            raise OkurHatasi(400, "Paragrafta geçersiz karakter var.") from hata

        sonuc = Bolum(self.no, ham)

        def hedefi_dogrula():
            if yol.is_symlink():
                raise OkurHatasi(409, CAKISMA)

        try:
            lotm.bolumleri_yaz(yol.parent, {yol: self.ham}, {yol: ham}, etiket="telefon",
                              dogrula=hedefi_dogrula)
        except lotm.BolumYazmaHatasi as hata:
            if yol.is_symlink() or lotm.dosya_anlik(yol) != self.ham:
                raise OkurHatasi(409, CAKISMA) from hata
            raise
        return sonuc


def okuma_durumu(klasor, kayit_yolu):
    kayit = okundu.oku(kayit_yolu)
    mevcut = [b["no"] for b in bolumler(klasor)]
    return {"okundu": sorted(no for no in kayit if no in set(mevcut)),
            "yer": okundu.okuma_yeri(kayit, mevcut)}


def kod_eslesiyor(kod, beklenen):
    return isinstance(kod, str) and kod.isascii() and secrets.compare_digest(kod, beklenen)


class OkurIstegi(BaseHTTPRequestHandler):
    timeout = 15

    def log_request(self, code="-", size="-"):
        pass

    def yanit(self, veri, durum=200, tur="application/json", *, cerez=None):
        if tur == "application/json":
            veri = json.dumps(veri, ensure_ascii=False).encode("utf-8")
        self.send_response(durum)
        self.send_header("Content-Type", f"{tur}; charset=utf-8")
        self.send_header("Content-Length", str(len(veri)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; "
                         "form-action 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if cerez:
            self.send_header("Set-Cookie", cerez)
        self.end_headers()
        self.wfile.write(veri)

    def json_oku(self):
        uzunluk = self.headers.get("Content-Length", "")
        if self.headers.get_content_type() != "application/json":
            raise OkurHatasi(415, "JSON isteği gerekli.")
        if not re.fullmatch(r"[0-9]{1,6}", uzunluk) or not 0 < int(uzunluk) <= 131072:
            raise OkurHatasi(400, "İstek boyutu geçersiz.")
        try:
            veri = json.loads(self.rfile.read(int(uzunluk)).decode("utf-8"))
        except (ValueError, RecursionError) as hata:
            raise OkurHatasi(400, "İstek okunamadı.") from hata
        if not isinstance(veri, dict):
            raise OkurHatasi(400, "İstek okunamadı.")
        return veri

    def oturum_var(self):
        try:
            cerez = SimpleCookie(self.headers.get("Cookie", "")).get("lotm_telefon")
        except CookieError:
            return False
        return cerez is not None and kod_eslesiyor(cerez.value, self.server.oturum)

    def do_GET(self):
        try:
            self.isle()
        except OkurHatasi as hata:
            self.yanit({"hata": str(hata)}, hata.durum)
        except FileNotFoundError:
            self.yanit({"hata": "Bölüm bulunamadı."}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (OSError, UnicodeError) as hata:
            self.log_error("%s", hata)
            self.yanit({"hata": "Dosya işlemi başarısız oldu."}, 500)

    do_POST = do_GET

    def oturum_cerezi(self):
        return (f"lotm_telefon={self.server.oturum}; HttpOnly; SameSite=Strict; "
                f"Path=/; Max-Age={CEREZ_SURESI}")

    def isle(self):
        if self.headers.get_all("Host") != [self.server.netloc]:
            raise OkurHatasi(403, "Sunucunun verdiği adresi kullan.")
        parca = urlsplit(self.path)
        yol = parca.path
        yazma = self.command == "POST"
        if not yazma and yol == "/":
            sorgu = parse_qs(parca.query)
            k = sorgu.get("k", [""])[0]
            jeton = getattr(self.server, "jeton", None)
            if k:
                if not (jeton and kod_eslesiyor(k, jeton)):
                    raise OkurHatasi(403, "Erişim anahtarı hatalı.")
                bolum = sorgu.get("bolum", [""])[0]
                hedef = f"/?bolum={bolum}" if re.fullmatch(r"[1-9][0-9]{0,3}", bolum) else "/"
                self.send_response(303)
                self.send_header("Location", hedef)
                self.send_header("Set-Cookie", self.oturum_cerezi())
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        if not yazma and yol in SAYFALAR:
            dosya, tur = SAYFALAR[yol]
            self.yanit((VARLIKLAR / dosya).read_bytes(), tur=tur)
            return
        if yazma and self.headers.get_all("Origin") != [self.server.kok]:
            raise OkurHatasi(403, "İstek farklı bir sayfadan geldi.")
        if yazma and yol == "/api/oturum":
            if not kod_eslesiyor(self.json_oku().get("kod"), self.server.kod):
                raise OkurHatasi(403, "Erişim kodu hatalı.")
            self.yanit({"tamam": True}, cerez=self.oturum_cerezi())
            return
        if not self.oturum_var():
            raise OkurHatasi(401, "Erişim koduyla tekrar giriş yap.")
        if not yazma and yol == "/api/acik":  # sayfa açık: bosta.py süreyi yeniler
            self.yanit({})
            return
        if not yazma and yol == "/api/bolumler":
            self.yanit(bolumler(self.server.klasor))
            return
        if not yazma and yol == "/api/okundu":
            self.okuma_yaniti()
            return
        if yazma and (isaret := OKUNDU_YOLU.fullmatch(yol)):
            no = int(isaret[1])
            bolum_yolu(self.server.klasor, no)
            deger = self.json_oku().get("okundu")
            if type(deger) is not bool:
                raise OkurHatasi(400, "Okundu bilgisi gerekli.")
            okundu.isaretle([no], deger, yol=self.server.okundu)
            self.okuma_yaniti()
            return
        eslesme = BOLUM_YOLU.fullmatch(yol)
        if not eslesme:
            raise FileNotFoundError(yol)
        no = int(eslesme[1])
        dosya = bolum_yolu(self.server.klasor, no)
        bolum = Bolum(no, dosya.read_bytes())
        if yazma:
            bolum = bolum.duzenle(dosya, self.json_oku())
        self.yanit(bolum.veri())


    def okuma_yaniti(self):
        try:
            self.yanit(okuma_durumu(self.server.klasor, self.server.okundu))
        except ValueError as hata:
            raise OkurHatasi(500, str(hata)) from hata


class OkurSunucusu(ThreadingHTTPServer):
    def __init__(self, adres, klasor, okundu_yolu=None, jeton=None):
        self.klasor = klasor.resolve()
        self.okundu = okundu_yolu or okundu.YOL
        self.jeton = jeton
        self.kod = "".join(secrets.choice(KOD_KARAKTERLERI) for _ in range(12))
        self.oturum = jeton if jeton else secrets.token_urlsafe(24)
        super().__init__(adres, OkurIstegi)
        ip, port = self.server_address
        self.netloc = ip if port == 80 else f"{ip}:{port}"
        self.kok = f"http://{self.netloc}"


def tailscale_adresi():
    try:
        sonuc = subprocess.run(
            ["tailscale", "ip", "-4"], capture_output=True, text=True, check=True, timeout=5,
        )
    except FileNotFoundError as hata:
        raise ValueError("tailscale komutu bulunamadı. Tailscale'i kurup giriş yap.") from hata
    except (OSError, subprocess.SubprocessError) as hata:
        raise ValueError("Tailscale IPv4 adresi alınamadı. Tailscale bağlantısını kontrol et.") from hata
    try:
        ip = ipaddress.IPv4Address(sonuc.stdout.strip())
        if ip in TAILSCALE_AGI:
            return ip
    except ValueError:
        pass
    raise ValueError("Tailscale geçerli bir Tailscale IPv4 adresi döndürmedi.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bolum", nargs="?", type=int, help="bağlantıda açılacak bölüm")
    adres_secimi = ap.add_mutually_exclusive_group()
    adres_secimi.add_argument("--adres", default="127.0.0.1",
                              help="bilgisayarın yerel ağ veya Tailscale IPv4 adresi (varsayılan: 127.0.0.1)")
    adres_secimi.add_argument("--tailscale", action="store_true",
                              help="bilgisayarın Tailscale IPv4 adresini otomatik bul")
    ap.add_argument("--port", type=int, default=None,
                    help=f"port (varsayılan: {PORT}; telefon kipinde doluysa boş bir port)")
    ap.add_argument("--yeni-jeton", action="store_true", help="telefon erişim anahtarını yenile")
    ap.add_argument("--bosta-kapan", type=bosta.dakika, metavar="DK",
                    help="bu kadar dakika istek gelmezse kapan (varsayılan: açık kalır)")
    a = ap.parse_args()
    try:
        ip = ipaddress.IPv4Address(a.adres)
        if not any(ip in ag for ag in OZEL_AGLAR):
            raise ValueError
    except ValueError:
        ap.error("--adres için bilgisayarın yerel ağ veya Tailscale IPv4 adresini gir.")
    if a.port is not None and not 0 <= a.port <= 65535:
        ap.error("Geçersiz port.")
    if a.bolum is not None:
        try:
            bolum_yolu(lotm.BOLUMLER_TR, a.bolum)
        except FileNotFoundError:
            ap.error(f"Bölüm bulunamadı: {a.bolum}")
    if a.tailscale:
        try:
            ip = tailscale_adresi()
        except ValueError as hata:
            ap.error(str(hata))
    uzak = a.tailscale or a.adres != "127.0.0.1"
    jeton = jeton_al(a.yeni_jeton) if uzak else None
    port = PORT if a.port is None else a.port
    ek = {"jeton": jeton} if jeton is not None else {}
    try:
        try:
            sunucu = OkurSunucusu((str(ip), port), lotm.BOLUMLER_TR, **ek)
        except OSError as hata:
            if a.port is not None or not uzak or hata.errno != errno.EADDRINUSE:
                raise
            print(f"port {port} kullanımda; boş bir port seçiliyor", flush=True)
            sunucu = OkurSunucusu((str(ip), 0), lotm.BOLUMLER_TR, **ek)
    except OSError as hata:
        ap.error(f"Sunucu açılamadı: {hata}")
    with sunucu:
        sorgu = f"?bolum={a.bolum}" if a.bolum is not None else ""
        adres = f"{sunucu.kok}/{sorgu}"
        if jeton is not None:
            ayrac = "&" if sorgu else "?"
            print(f"Telefon okuru: {adres}\n"
                  f"  telefonda ilk kez: {adres}{ayrac}k={jeton}\n"
                  f"  (anahtar 30 gün çerezde kalır; sonra düz adres yeter)", flush=True)
        else:
            print(f"Telefon okuru: {adres}\nErişim kodu: {sunucu.kod}", flush=True)
        bos = bosta.Bosta(sunucu, a.bosta_kapan * 60) if a.bosta_kapan else None
        try:
            sunucu.serve_forever()
            if bos:
                bos.bekle()
                print(f"{a.bosta_kapan:g} dakika istek gelmedi, sunucu kapandı.")
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
