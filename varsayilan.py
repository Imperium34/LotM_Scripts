"""Varsayılan kabul (23 Ara): en az `hedef` madde sorulur, gerisi sorulmadan uygulanır.

113-148'deki 1828 karardan: tek başına duran önerilerin %86'sı kabul, aynı sözcüklere
dokunan rakip önerilerin ancak %47'si. Birleştirmenin kendi itirazı ret olasılığını
yaklaşık ikiye katlıyor ama itirazlı maddelerin de çoğu kabul ediliyor: itiraz maddeyi
elemez, sorulacaklar arasında öne alır.

Uygulananlar 5_inceleme.md'de "· varsayılan" etiketiyle durur ve geri alınabilir.
İstatistiğe girmezler: kullanıcının verdiği bir karar değiller.
"""

import re

# Bu puan ve üstü, hedef dolmuş olsa da sorulur.
HEP_SOR = 4.0

AILE_PUANI = {"triyaj": 4.0, "okuma 1.5": 4.0, "okuma 1.7": 2.0, "okuma 1.11": 2.0,
              "ses_ayari": 2.0, "koku": 2.0, "sadakat C": 1.0, "sadakat D": 1.0, "okuma 1.2": 1.0,
              "okuma 1.3": 1.0, "okuma 1.6": 1.0, "dönem D.2": 1.0}

SECENEK = re.compile(r"seçenek:[^;.]*|aynı yere dokunur", re.I)
# Olumsuz bilgi taşımayan ekler: puanlanmadan önce atılır.
NOTR = re.compile(r"«[^»]*»|\"[^\"]*\"|\[[^\]]*\]|şablonun hazır cümlesi( de)? böyle[^;.]*|seçenek:[^;.]*", re.I)
ITIRAZ = re.compile(
    r"korun|kaynaktan gel|kaynakta ol|bilerek|bilinçli|kasıtlı|iki kez geç|ŞÜPHEL|yankı|"      # tekrar/seçim kasıtlı
    r"düşürüyor|düşüyor|düşer|boz(?:uyor|ar)|zayıfl|yeni metin|\byeni,|çağdaş|uzaklaş|"         # yeni metin sorun doğuruyor
    r"düzleştir|sil(?:iyor|er)|harcanmış|doğur|\bama\b|\boysa\b|"
    r"istiyor|istemez|istediği|yasakl|açıkça|sabitle|kaydeder|öngörüyor|ayırıyor|\bise\b|diyor|"  # şablon tersini istiyor
    r"emin değil|olabilir", re.I)


# Gotik ve ses sözcükleri: silen ya da sadeleştiren madde hep sorulur (kullanıcı, 27 Ara).
IMGE = re.compile(r"\b(?:maraz|meşum|hastalıklı|ufunet|zulmet|heyûlâ|peçele|berzah|kesif|bön|aval)\w*|\balacalı(?=[^.!?]{0,20}\b(?:tunç|masa))", re.I)
IKILEME = re.compile(r"\b(\w{3,}) \1\b", re.I)


def imge_kaybi(eski: str, yeni: str) -> bool:
    """Yeni metin bir gotik sözcüğü ya da ikilemeyi («bön bön») eksiltiyor mu?"""
    from collections import Counter
    return any(Counter(m.lower() for m in d.findall(eski or "")) - Counter(m.lower() for m in d.findall(yeni or ""))
               for d in (IMGE, IKILEME))


def itiraz(neden: str) -> str | None:
    """Birleştirmenin ' — ' sonrasına yazdığı çekince; yoksa None."""
    _, ayrac, kuyruk = (neden or "").partition(" — ")
    return kuyruk if ayrac and ITIRAZ.search(NOTR.sub(" ", kuyruk)) else None


def _sozcukler(s: str) -> list:
    return re.findall(r"[\w'’]+", (s or "").lower())


def risk(d: dict) -> float:
    """Kullanıcının reddetme olasılığını sıralayan puan (olasılık değil)."""
    import difflib
    from collections import Counter

    import sonra as S
    kural, neden = d.get("kural", ""), d.get("neden", "")
    aileler = S.aileler(kural)
    puan = max((AILE_PUANI.get(a, 0.0) for a in aileler), default=0.0)
    if itiraz(neden):
        puan += 3
    if S.TERIM_DESEN.search(neden) or re.search(r"terim|unvan", kural, re.I):
        puan += 2
    a, b = _sozcukler(d["eski"]), _sozcukler(d["yeni"])
    eksilen, eklenen = Counter(a) - Counter(b), Counter(b) - Counter(a)
    if eksilen and not eklenen:  # yalnız siliyor
        puan += 3
    if difflib.SequenceMatcher(None, d["eski"], d["yeni"], autojunk=False).ratio() < 0.5:
        puan += 1.5
    if len(a) <= 2:
        puan += 1
    motorlar = [d.get(m) for m in ("okuma_motor", "sadakat_motor") if d.get(m)]
    if not any(isinstance(m, list) and len(set(m)) > 1 for m in motorlar) and len(d.get("kaynak") or []) < 2:
        puan += 1
    return puan


def yalniz_noktali_virgul(eski: str, yeni: str) -> bool:
    """Tek fark virgülün noktalı virgüle dönmesi mi (okuma 1.1, eksik noktalı virgül)?"""
    return eski != yeni and len(eski) == len(yeni) and all(
        a == b or (a, b) == (",", ";") for a, b in zip(eski, yeni))


def _yer(govde: str, eski: str):
    i = govde.find(eski) if eski else -1
    return None if i < 0 or govde.find(eski, i + 1) >= 0 else (i, i + len(eski))


def sec(govde: str, duzeltmeler: list, hedef: int) -> list:
    """Sorulmadan uygulanabilecek maddelerin sıra numaraları. `govde` front matter'sız bölüm."""
    import sonra as S
    # KARAR dışındaki maddeler de (KESIN, SABLON) yer kaplar: çakışma onlara karşı da aranır.
    yerler = [_yer(govde, d["eski"]) for d in duzeltmeler]
    adaylar = [i for i, d in enumerate(duzeltmeler) if d.get("sinif") == "KARAR"]

    def zorunlu(i):
        d, y = duzeltmeler[i], yerler[i]
        if y is None or not d["yeni"].strip() or d["eski"] == d["yeni"] or d.get("dikkat"):
            return True
        # Yalnız paragraf bölen madde (sonuna boş satır ekler) bozuk sayılmaz.
        if d["eski"].strip() != d["yeni"].strip() and S.bozuk_oneri(d["eski"], d["yeni"]):
            return True
        if imge_kaybi(d["eski"], d["yeni"]):
            return True
        if "ses_ayari" in re.split(r"[,\s]+", k if isinstance(k := d.get("kaynak") or "", str) else ",".join(k)):
            return True  # 202-203'te uygulanan iki ses ayarının ikisi de geri alındı
        if SECENEK.search(d.get("neden", "")) or d.get("hakem"):  # hakem: okuma_onerisi.py denemesi
            return True
        return any(j != i and z and z[0] < y[1] and y[0] < z[1] for j, z in enumerate(yerler))

    sorulan = {i for i in adaylar if zorunlu(i)}
    puan = {i: risk(duzeltmeler[i]) for i in adaylar}
    for i in sorted(set(adaylar) - sorulan, key=lambda i: (-puan[i], i)):
        if yalniz_noktali_virgul(duzeltmeler[i]["eski"], duzeltmeler[i]["yeni"]):
            continue
        if puan[i] >= HEP_SOR or len(sorulan) < hedef:
            sorulan.add(i)
    # Aynı değişikliğin bütün geçişleri birlikte sorulur ya da birlikte uygulanır.
    gruplar = {}
    for izleyen, onder in S.ayni_degisiklik(duzeltmeler).items():
        gruplar.setdefault(onder, {onder}).add(izleyen)
    for grup in gruplar.values():
        if grup & sorulan:
            sorulan |= grup & set(adaylar)
    # Uygulanan bir metin, bekleyen maddenin ✗'ini iki kez geçer hâle getirmesin.
    secilen = [i for i in adaylar if i not in sorulan]
    while secilen:
        yeni, kalan = govde, []
        for i in secilen:
            aday = yeni.replace(duzeltmeler[i]["eski"], duzeltmeler[i]["yeni"], 1)
            if (_yer(yeni, duzeltmeler[i]["eski"]) is None
                    or any(yerler[j] and _yer(aday, duzeltmeler[j]["eski"]) is None
                           for j in range(len(duzeltmeler)) if j not in secilen)):
                continue
            yeni = aday
            kalan.append(i)
        if kalan == secilen:
            break
        secilen = kalan
    return secilen
