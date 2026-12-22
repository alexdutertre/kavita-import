from fabrique import cbz, epub
from kimport.controle import controler_cbz, controler_epub, pages_numerotees, trous


def test_pages_doubles():
    assert pages_numerotees(["p001.jpg", "p002-p003.jpg", "p004.jpg"]) == [1, 2, 3, 4]
    assert pages_numerotees(["cover.jpg"]) is None
    assert trous([1, 2, 4, 6]) == [3, 5]


def test_cbz_sain(tmp_path):
    problemes, pages = controler_cbz(str(cbz(tmp_path / "a.cbz")))
    assert problemes == [] and pages == 5


def test_cbz_page_manquante(tmp_path):
    noms = ["p001.jpg", "p002.jpg", "p004.jpg"]
    problemes, _ = controler_cbz(str(cbz(tmp_path / "a.cbz", 3, noms=noms)))
    assert any("manquante" in p and "3" in p for p in problemes)


def test_cbz_image_abimee(tmp_path):
    problemes, _ = controler_cbz(str(cbz(tmp_path / "a.cbz", abime=2)))
    assert any("p003" in p for p in problemes)


def test_epub_sain(tmp_path):
    assert controler_epub(str(epub(tmp_path / "a.epub"))) == []
