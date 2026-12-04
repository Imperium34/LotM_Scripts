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
    ilk = metin.find(eski)
    if ilk >= 0 and metin.find(eski, ilk + 1) >= 0:
        return metin, "bulunamadi"
    if yeni and metin.count(yeni) == 1 and (eski in yeni or ilk < 0):
        return metin, "uygulanmis"
    if ilk < 0:
        return metin, "bulunamadi"
    return metin.replace(eski, yeni, 1), "uygulandi"


def otomatik_gunluk(inceleme):
    return inceleme.with_name(f".{inceleme.name}.otomatik.json")


def otomatik_yaz(inceleme, klasor, anlik=None, yeniler=None, raporlar=None, *, etiket):
    """Bölüm yazımını ve inceleme çıktısını kesintiden sonra tamamlar."""
    inceleme = inceleme.resolve()
    gunluk = otomatik_gunluk(inceleme)
    with inceleme_kilidi(inceleme):
        if gunluk.exists():
            kayit = json.loads(gunluk.read_text(encoding="utf-8"))
            anlik, yeniler = {}, {}
            for ad, (once, yeni) in kayit["bolumler"].items():
                yol = Path(ad)
                simdiki = lotm.dosya_anlik(yol)
                if yeni is not None and simdiki == yeni.encode("utf-8"):
                    anlik[yol] = simdiki
                    continue
                if _ozet(simdiki) != once:
                    raise ValueError(f"yarım kalan otomatik yazımdan sonra bölüm değişti: {yol}")
                anlik[yol] = simdiki
                if yeni is not None:
                    yeniler[yol] = yeni
        elif anlik is None:
            return False
        else:
            kayit = {
                "bolumler": {str(yol.absolute()): [_ozet(veri), yeniler.get(yol)]
                             for yol, veri in anlik.items()},
                "raporlar": [[yol.name, _ozet(lotm.dosya_anlik(yol)), metin]
                             for yol, metin in raporlar.items()],
            }

        def raporlari_dogrula():
            for ad, once, metin in kayit["raporlar"]:
                yol = inceleme.parent / ad
                veri = lotm.dosya_anlik(yol)
                if _ozet(veri) != once and veri != metin.encode("utf-8"):
                    raise ValueError(f"otomatik yazım sırasında rapor değişti: {yol}")

        def kaydet():
            if not gunluk.exists():
                lotm.atomik_yaz(gunluk, json.dumps(kayit, ensure_ascii=False) + "\n")

        lotm.bolumleri_yaz(klasor, anlik, yeniler, etiket=etiket,
                           dogrula=raporlari_dogrula, yazmadan_once=kaydet)
        kaydet()
        for ad, once, metin in kayit["raporlar"]:
            yol = inceleme.parent / ad
            if lotm.dosya_anlik(yol) != metin.encode("utf-8"):
                lotm.atomik_yaz(yol, metin, degistirmeden_once=raporlari_dogrula)
        gunluk.unlink()
        return True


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
def inceleme_kilidi(inceleme):
    with inceleme.with_name(f".{inceleme.name}.uygulama.lock").open("a") as kilit:
        fcntl.flock(kilit, fcntl.LOCK_EX)
        yield


@contextmanager
def karar_yazimi(inceleme, kuru):
    inceleme = inceleme.resolve()
    if kuru:
        yield KararYazimi(inceleme)
        return
    with inceleme_kilidi(inceleme):
        if otomatik_gunluk(inceleme).exists():
            raise ValueError("yarım kalan otomatik yazımı önce incelemeyi üreten komutla tamamlayın")
        yield KararYazimi(inceleme)
