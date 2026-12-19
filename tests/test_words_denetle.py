"""words_denetle.py ve Tools pre-commit kancasi testleri."""
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))

import words_denetle as wd  # noqa: E402


def _calistir(tmp_path: Path, metin: str):
    p = tmp_path / "words.md"
    p.write_text(metin, encoding="utf-8")
    return wd.denetle(p)


def test_temiz_ornek(tmp_path):
    hatalar, _ = _calistir(
        tmp_path,
        "# I. Test\n\n"
        "- **gümüş hançer** — silver dagger (仪式银匕 / 银匕) _51_\n"
        "- **esrarengiz** — mysterious (神秘); \"gizemli\" kullanılmaz {geniş}\n"
        "- **Sterlin, soli, peni** — pound, soli, pence (「镑」/苏勒/便士)\n",
    )
    assert hatalar == []


def test_dengesiz_isaretler(tmp_path):
    hatalar, _ = _calistir(
        tmp_path,
        "- **kalem memuru** — civilian staff (文职); evrak personeli)\n"
        "- **bozuk — eksik kalin (测试)\n",
    )
    assert any("dengesiz parantez" in h for h in hatalar)
    assert any("tek sayıda **" in h for h in hatalar)


def test_kalinti_yama_ve_artik_tirnak(tmp_path):
    hatalar, _ = _calistir(
        tmp_path,
        "- **sunak** — altar (祭台/祭坛) ← DEĞİŞTİRME: eklendi\n"
        '- **rozet** — badge (徽章) _21_""\n',
    )
    assert any("DEĞİŞTİRME:" in h for h in hatalar)
    assert any('artık \'""\'' in h for h in hatalar)


def test_paketlenmis_ikinci_terim(tmp_path):
    hatalar, _ = _calistir(
        tmp_path,
        "# III. Mistisizm\n- **Necaset Kralı** — King (污秽之王); **Aşındıran** (侵蚀者)\n",
    )
    assert any("paketlenmiş" in h for h in hatalar)


def test_donmus_satirlar_paket_serbest(tmp_path):
    hatalar, _ = _calistir(
        tmp_path,
        "# XII. Frozen Lines\n- **Bu söz** — (这是) **Üst âlemlerde** (上界)\n",
    )
    assert not any("paketlenmiş" in h for h in hatalar)


def test_tek_karakter_cince_anahtar(tmp_path):
    hatalar, _ = _calistir(tmp_path, "- **karakol** — police station (警局/警/察局)\n")
    assert any("tek karakterlik Çince anahtar '警'" in h for h in hatalar)


def test_ayni_satirda_yinelenen_cince(tmp_path):
    hatalar, _ = _calistir(tmp_path, "- **Dev Yolu** — Giant (“巨人”途径 / ‘巨人’途径)\n")
    assert any("yinelenen Çince anahtar '巨人途径'" in h for h in hatalar)


def test_birebir_cift_madde(tmp_path):
    hatalar, _ = _calistir(
        tmp_path,
        "- **sunak** — altar (祭台)\n"
        "- **sunak** — altar (祭台/祭坛)\n",
    )
    assert any("birebir çift" in h for h in hatalar)


def test_yasakli_bicim_tirnak_disinda_yakalanir(tmp_path):
    hatalar, _ = _calistir(
        tmp_path,
        "- **Lavos** — gizemli ahtapot (章鱼)\n"
        "- **Gawain** — unvanla Bay Gawain (高文)\n"
        '- **esrarengiz** — "gizemli" kullanılmaz (神秘) {geniş}\n',
    )
    assert any("gizemli → esrarengiz" in h for h in hatalar)
    assert any("Bay Gawain → Gawain Bey" in h for h in hatalar)
    assert len([h for h in hatalar if "gizemli" in h]) == 1


def test_bilinmeyen_etiket(tmp_path):
    hatalar, _ = _calistir(tmp_path, "- **x** — x (测试) {bozuk}\n")
    assert any("bilinmeyen tarama etiketi" in h for h in hatalar)


def test_gercek_words_md_hatasiz():
    gercek = SCRIPTS.parent / "Tools" / "words.md"
    if not gercek.exists():
        return
    hatalar, _ = wd.denetle(gercek)
    assert hatalar == []
