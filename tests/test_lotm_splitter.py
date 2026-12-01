from zipfile import ZipFile

import pytest

import lotm
import lotm_splitter


@pytest.fixture(autouse=True)
def kucuk_ciltler(monkeypatch):
    monkeypatch.setattr(lotm, "SON_BOLUM", 3)
    monkeypatch.setattr(lotm, "CILTLER", [(1, "Bir", 1, 1), (2, "Iki", 2, 2)])


def test_epub_govde_basliklari_ve_okuma_sirasi(tmp_path):
    epub = tmp_path / "kaynak.epub"
    with ZipFile(epub, "w") as arsiv:
        arsiv.writestr("META-INF/container.xml", """
          <container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
            <rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles>
          </container>
        """)
        arsiv.writestr("OEBPS/book.opf", """
          <package xmlns="http://www.idpf.org/2007/opf">
            <manifest>
              <item id="ilk" href="z.xhtml"/>
              <item id="son" href="a%20b.xhtml"/>
              <item id="nav" href="nav.xhtml" properties="nav"/>
            </manifest>
            <spine><itemref idref="ilk"/><itemref idref="son"/><itemref idref="nav"/></spine>
          </package>
        """)
        arsiv.writestr("OEBPS/z.xhtml", """
          <html><head><title>0</title></head><body>
            <h2>Chapter 1: First</h2><p>First body.</p>
            <h2>Chapter 2: Second</h2><p>Second body.</p>
          </body></html>
        """)
        arsiv.writestr("OEBPS/a b.xhtml",
                       "<head><title>Chapter 3: Side Story</title></head><p>Third body.</p>")
        arsiv.writestr("OEBPS/nav.xhtml", "<h2>Chapter 1: First</h2>")

    hedef = tmp_path / "ciltler"
    hedef.mkdir()
    eski = hedef / "Volume_1_First.txt"
    eski.write_text("eski", encoding="utf-8")
    lotm_splitter.split_epub_by_chapters(epub, hedef)

    bolumler = lotm.bolumler_en(hedef)
    assert [b.no for b in bolumler] == [1, 2, 3]
    assert [b.kaynak for b in bolumler] == [eski.name, "Volume_2_Iki.txt", "Volume_2_Iki.txt"]
    assert [b.metin.strip().splitlines()[-1].strip() for b in bolumler] == [
        "First body.", "Second body.", "Third body."
    ]
    assert eski.read_text(encoding="utf-8").startswith("Chapter 1: First\n")


@pytest.mark.parametrize(("nolar", "hata"), [
    ([1, 3], "eksik bölüm"),
    ([1, 2, 2, 3], "tekrarlanan"),
    ([2, 1, 3], "sıra dışı"),
])
def test_epub_hataliysa_mevcut_cilt_yazilmaz(tmp_path, nolar, hata):
    epub = tmp_path / "kaynak.epub"
    with ZipFile(epub, "w") as arsiv:
        for sira, no in enumerate(nolar):
            arsiv.writestr(f"bolum{sira}.xhtml",
                           f"<head><title>Chapter {no}</title></head><h2>Chapter {no}</h2>")

    eski = tmp_path / "Volume_1_Bir.txt"
    eski.write_text("eski", encoding="utf-8")
    with pytest.raises(ValueError, match=hata):
        lotm_splitter.split_epub_by_chapters(epub, tmp_path)
    assert list(tmp_path.glob("*.txt")) == [eski]
    assert eski.read_text(encoding="utf-8") == "eski"
