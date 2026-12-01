"""İnceleme kararlarının bölüm yazımından önce ve sonra kaydı."""

import fcntl
import hashlib
import json
from contextlib import contextmanager
from pathlib import Path

import lotm


def _ozet(veri):
    return hashlib.sha256(veri).hexdigest() if veri is not None else None


def madde_anahtari(no, madde, *, geri=False):
    # Kutu ve açıklama değişiklikleri aynı metin düzenlemesini yeniden uygulamaz.
    alanlar = [no, geri, madde["i" if geri else "k"], madde["p"],
               madde["kural"], madde["eski"], madde["yeni"]]
    return _ozet(json.dumps(alanlar, ensure_ascii=False).encode("utf-8"))


def degistir(metin, eski, yeni):
    """(Yeni metin, durum). Tam eşleşme koşulu eski incelemeler için de geçerli."""
    if not eski or eski == yeni:
        return metin, "ayni"
    if yeni and metin.count(yeni) == 1 and (eski in yeni or eski not in metin):
        return metin, "uygulanmis"
    if metin.count(eski) != 1:
        return metin, "bulunamadi"
    return metin.replace(eski, yeni, 1), "uygulandi"


class KararYazimi:
    def __init__(self, inceleme):
        self.inceleme = inceleme
        self.anlik = inceleme.read_bytes()
        self.metin = self.anlik.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        self.yol = inceleme.with_name(f".{inceleme.name}.uygulama.json")
        try:
            veri = json.loads(self.yol.read_text(encoding="utf-8"))
        except FileNotFoundError:
            veri = {"uygulanan": [], "bekleyen": {}}
        self.uygulanan = set(veri["uygulanan"])
        for ad, kayit in veri["bekleyen"].items():
            simdiki = _ozet(lotm.dosya_anlik(Path(ad)))
            if simdiki == kayit["sonra"]:
                self.uygulanan.update(kayit["maddeler"])
            elif simdiki != kayit["once"]:
                raise ValueError(f"yarım kalan inceleme uygulaması doğrulanamadı: {ad} ({self.yol})")

    def _kaydet(self, bekleyen):
        lotm.atomik_yaz(self.yol, json.dumps({
            "uygulanan": sorted(self.uygulanan), "bekleyen": bekleyen,
        }, ensure_ascii=False) + "\n")

    def yaz(self, klasor, anlik, yeniler, maddeler, **ayarlar):
        bekleyen = {
            str(yol.resolve()): {"once": _ozet(anlik[yol]), "sonra": _ozet(metin.encode("utf-8")),
                                 "maddeler": maddeler[yol]}
            for yol, metin in yeniler.items()
        }
        def incelemeyi_dogrula():
            if lotm.dosya_anlik(self.inceleme) != self.anlik:
                raise ValueError(f"inceleme okunduktan sonra değişti: {self.inceleme}")

        def yazimi_kaydet():
            incelemeyi_dogrula()
            self._kaydet(bekleyen)

        incelemeyi_dogrula()
        lotm.bolumleri_yaz(klasor, anlik, yeniler, yazmadan_once=yazimi_kaydet, **ayarlar)
        if bekleyen or self.yol.exists():
            self.uygulanan.update(anahtar for kayit in bekleyen.values() for anahtar in kayit["maddeler"])
            self._kaydet({})


@contextmanager
def karar_yazimi(inceleme, kuru):
    inceleme = inceleme.resolve()
    if kuru:
        yield KararYazimi(inceleme)
        return
    with inceleme.with_name(f".{inceleme.name}.uygulama.lock").open("a") as kilit:
        fcntl.flock(kilit, fcntl.LOCK_EX)
        yield KararYazimi(inceleme)
