"""Bölüm şablonu için ilk romanın ilerleyen bölümlerinde Çince dize ara."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re

import bolum
import lotm


RAPOR_ADI = "yanki_adaylari.md"
EN_AZ = 12
ADAY_SINIRI = 6
ORNEK_SINIRI = 3
_HARF = re.compile(r"[\u3400-\u9fffA-Za-z0-9]")
_HARF_DISI = re.compile(r"[^\u3400-\u9fffA-Za-z0-9]+")
_GRUP = re.compile(r"^¶(\d+)\nZH: (.+)$", re.M)
_CUMLE_SONU = re.compile(r"[。！？；…!?;]")
_ANLATI_KALIBI = re.compile(
    r"(?:克莱恩|他|她).{0,9}(?:点头|颔首|摇头|回过神来|深吸了口气)"
    r"|看见了一道.{0,8}身影"
    r"|(?:房间)?(?:克莱恩|他|她)(?:进入了|走进了).{1,10}"
    r"|(?:[金银]色)?怀表啪地按开看了一眼"
    r"|这真是一件让人高兴的事情"
    r"|身穿.{1,8}(?:头戴|戴着).{1,8}礼帽"
)


@dataclass(frozen=True)
class Paragraf:
    no: int
    metin: str
    duz: str

    @classmethod
    def metinden(cls, no: int, metin: str):
        return cls(no, metin, _HARF_DISI.sub("", metin))

    def alinti(self, bas: int, son: int, baglam: int = 18) -> str:
        """Eşleşmeye komşu birkaç karakter ekle, kaynak noktalamasını koru."""
        konumlar = [m.start() for m in _HARF.finditer(self.metin)]
        sol, sag = konumlar[bas], konumlar[son - 1] + 1
        once = max(0, sol - baglam)
        sonra = min(len(self.metin), sag + baglam)
        dize = self.metin[sol:sag]
        if len(dize) > 100:
            dize = dize[:65] + "…" + dize[-25:]
        return (f"{'…' if once else ''}{self.metin[once:sol]}"
                f"**{dize}**{self.metin[sag:sonra]}"
                f"{'…' if sonra < len(self.metin) else ''}")

    def cumleyi_kapsar(self, bas: int, son: int) -> bool:
        """Tam bir cümle içeren eşleşmeyi kesik anlatı parçalarından önce göster."""
        konum = 0
        for parca in _CUMLE_SONU.split(self.metin):
            uzunluk = len(_HARF_DISI.sub("", parca))
            if uzunluk >= EN_AZ and bas <= konum and konum + uzunluk <= son:
                return True
            konum += uzunluk
        return False


@dataclass(frozen=True)
class Tekrar:
    bolum: int
    paragraf: Paragraf
    bas: int
    son: int


@dataclass
class Aday:
    kurulum: Paragraf
    bas: int
    son: int
    tekrarlar: dict[int, Tekrar]


def _eslesmeler(kurulumlar: list[Paragraf], gelecek, terimler: set[str]) -> list[Aday]:
    tohumlar = defaultdict(list)
    for i, kurulum in enumerate(kurulumlar):
        for bas in range(len(kurulum.duz) - EN_AZ + 1):
            tohumlar[kurulum.duz[bas:bas + EN_AZ]].append((i, bas))
    if not tohumlar:
        return []

    isabetler: dict[tuple[int, int, int], dict[int, Tekrar]] = defaultdict(dict)
    for no, paragraflar in gelecek:
        for paragraf in paragraflar:
            metin = paragraf.duz
            for bas in range(len(metin) - EN_AZ + 1):
                for i, ilk in tohumlar.get(metin[bas:bas + EN_AZ], ()):
                    kurulum = kurulumlar[i].duz
                    if bas and ilk and metin[bas - 1] == kurulum[ilk - 1]:
                        continue
                    boy = EN_AZ
                    while (bas + boy < len(metin) and ilk + boy < len(kurulum)
                           and metin[bas + boy] == kurulum[ilk + boy]):
                        boy += 1
                    isabetler[i, ilk, ilk + boy].setdefault(
                        no, Tekrar(no, paragraf, bas, bas + boy)
                    )

    def sira(kayit):
        (i, bas, son), tekrarlar = kayit
        return (-(son - bas + 6 * kurulumlar[i].cumleyi_kapsar(bas, son)),
                -min(len(tekrarlar), ORNEK_SINIRI), i, bas)

    secilen: list[tuple[int, Aday]] = []
    for (i, bas, son), tekrarlar in sorted(isabetler.items(), key=sira):
        dize = kurulumlar[i].duz[bas:son]
        # En fazla üç ek karakterle dönen yerleşik bir ad yeni bir ifade sayılmaz.
        if _ANLATI_KALIBI.fullmatch(dize) or any(
            dize[sol:len(dize) - sag] in terimler
            for sol in range(4) for sag in range(4 - sol)
        ):
            continue
        for j, aday in secilen:
            ortak = min(son, aday.son) - max(bas, aday.bas)
            if i == j and 4 * ortak >= 3 * min(son - bas, aday.son - aday.bas):
                for no, tekrar in tekrarlar.items():
                    aday.tekrarlar.setdefault(no, tekrar)
                break
        else:
            if len(secilen) < ADAY_SINIRI:
                secilen.append((i, Aday(kurulumlar[i], bas, son, tekrarlar)))
    return [aday for _, aday in secilen]


def _gelecek(no: int):
    for bolum_no, kaynak in sorted(bolum.kaynagi_getir("zh").items()):
        if no < bolum_no <= lotm.ANA_HIKAYE_SONU:
            yield bolum_no, (
                Paragraf.metinden(p, metin)
                for p, metin in enumerate(bolum.paragraflar(kaynak.metin, lotm.ZH_BASLIK), 1)
                if not bolum.dipnot_mu(metin)
            )


def rapor(no: int, kaynak: str, defter: Path, kelimeler: Path) -> str:
    kurulumlar = [Paragraf.metinden(int(p), metin)
                 for p, grup in _GRUP.findall(kaynak)
                 for metin in grup.split(" / ") if not bolum.dipnot_mu(metin)]
    sozluk = lotm.kelimeler_yukle(kelimeler)
    donmus = [t for t in sozluk if t.kategori.endswith(" › XII. Frozen Lines") and t.zh]
    sabit_anahtarlar = {z for t in donmus for z in t.zh.split("/")}
    terimler = {z for t in [*sozluk, *lotm.kabiliyet_terimleri(sozluk)] for z in (t.zh or "").split("/") if len(z) >= EN_AZ - 3}
    adaylar = _eslesmeler(kurulumlar, _gelecek(no), terimler - sabit_anahtarlar)
    satirlar = [
        f"# Bölüm {no} · İleride yinelenen Çince dizeler", "",
        "Kalın parçalar noktalama ve boşluk dışında eşleşir. Kısa örnekler aynı dizenin bir bölümünü içerir. "
        "İlk ¶ şablonun ZH/EN grubu, sonraki ¶ yalnız Çince paragraf sırasıdır.", "",
    ]
    if not adaylar:
        return "\n".join([*satirlar, "Eşik üstünde aday yok.", ""])

    import yanki

    baglar = {}
    for kimlik, giris in yanki.girisler(defter.read_text(encoding="utf-8")).items():
        bolumler = yanki.bolum_numaralari(giris.kurulum) | yanki.bolum_numaralari(giris.odeme)
        if no in bolumler:
            baglar[kimlik] = bolumler
    for sira, aday in enumerate(adaylar, 1):
        satirlar += [f"## {sira}. ¶{aday.kurulum.no}", "",
                     f"- Bu bölüm: {aday.kurulum.alinti(aday.bas, aday.son)}"]
        for tekrar in sorted(aday.tekrarlar.values(), key=lambda t: t.bolum)[:ORNEK_SINIRI]:
            satirlar.append(f"- {tekrar.bolum} ¶{tekrar.paragraf.no} (ZH): "
                            f"{tekrar.paragraf.alinti(tekrar.bas, tekrar.son)}")
        if len(aday.tekrarlar) > ORNEK_SINIRI:
            satirlar.append(f"- Eşleşen bölüm sayısı: {len(aday.tekrarlar)}")
        ilgili = [f"#{kimlik}" for kimlik, bolumler in baglar.items() if bolumler.intersection(aday.tekrarlar)]
        if ilgili:
            satirlar.append(f"- Defterde aynı bölümleri anan kayıtlar: {', '.join(ilgili)}. Dizeyi ayrıca karşılaştır.")
        dize = aday.kurulum.duz[aday.bas:aday.son]
        for terim in donmus:
            anahtarlar = terim.zh.split("/")
            if any(z in dize for z in anahtarlar):
                satirlar.append(f"- Frozen Lines anahtarı: {terim.tr}")
            elif (any(z in aday.kurulum.duz for z in anahtarlar)
                  and any(z in t.paragraf.duz for t in aday.tekrarlar.values() for z in anahtarlar)):
                satirlar.append(f"- Aynı paragraflardaki Frozen Lines anahtarı: {terim.tr}")
        satirlar.append("")
    return "\n".join(satirlar)
