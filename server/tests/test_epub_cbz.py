import re
import zipfile

from fabrique import cbz, epub
from kimport import cbz as kcbz
from kimport import epub as kepub
from kimport.controle import controler_cbz, controler_epub

FICHE = {"name": "Test Series", "writers": ["Auteur A"], "artists": ["Illus B"], "translators": ["Trad C"],
         "genres": ["Fantasy", "Comedy"], "tags": ["Yuri"], "age": "Teen", "summary": "Résumé.",
         "anilist": "https://anilist.co/manga/1", "status": "FINISHED", "volumes": 4, "publisher": "Yen Press"}


def test_infos_ln(tmp_path):
    i = kepub.infos(str(epub(tmp_path / "a.epub")))
    assert i["manga"] is False
    assert i["editeur"] == "Yen On"
    assert i["traducteur"] == "Jane Doe"


def test_infos_manga(tmp_path):
    i = kepub.infos(str(epub(tmp_path / "a.epub", pages_texte=0, manga_pages=25)))
    assert i["manga"] is True


def test_preparer_ln(tmp_path):
    src = epub(tmp_path / "a.epub")
    out = tmp_path / "b.epub"
    meta = {"writers": FICHE["writers"], "artists": FICHE["artists"], "translators": ["Jane Doe"],
            "genres": FICHE["genres"], "summary": FICHE["summary"]}
    assert kepub.preparer(str(src), str(out), "Test Series", 3, meta) == "ajouté"
    assert controler_epub(str(out)) == []
    with zipfile.ZipFile(out) as z:
        assert z.namelist()[0] == "mimetype"
        opf = z.read("OEBPS/content.opf").decode()
    assert 'name="calibre:series" content="Test Series"' in opf
    assert 'property="group-position">3<' in opf
    assert re.search(r'refines="#kv-ill1" property="role"[^>]*>ill<', opf)
    assert "Someone" not in opf  # ancien auteur remplacé
    assert opf.count("<dc:subject>") == 2


def test_cbz_comicinfo(tmp_path):
    src = cbz(tmp_path / "a.cbz", comicinfo="<ComicInfo><Series>Faux</Series><Summary>Tome 1</Summary></ComicInfo>")
    out = tmp_path / "b.cbz"
    assert kcbz.preparer(str(src), str(out), FICHE, 2, "Kim M") == 5
    c = kcbz.champs(kcbz.lire_comicinfo(str(out))[1])
    assert c["Series"] == "Test Series" and c["Volume"] == "2" and c["PageCount"] == "5"
    assert c["Summary"] == "Tome 1" and c["Translator"] == "Kim M" and c["Count"] == "4"
    assert controler_cbz(str(out))[0] == []


def test_conversion(tmp_path):
    src = epub(tmp_path / "a.epub", pages_texte=0, manga_pages=6,
               extra="<dc:description>&lt;p&gt;Résumé du tome&lt;/p&gt;</dc:description><dc:date>2023-05-02</dc:date>")
    out = tmp_path / "b.cbz"
    assert kcbz.convertir(str(src), str(out), FICHE, 1) == 6
    with zipfile.ZipFile(out) as z:
        assert sorted(z.namelist())[:2] == ["001.jpg", "002.jpg"]
    c = kcbz.champs(kcbz.lire_comicinfo(str(out))[1])
    assert c["Summary"] == "Résumé du tome" and c["Year"] == "2023"


def test_traducteur_hors_page_credits(tmp_path):
    # « Translation: We... » dans le roman ne doit pas être pris pour un traducteur
    src = epub(tmp_path / "a.epub", credit="“Grr.” Translation: We had no idea what any of this meant.")
    assert kepub.infos(str(src))["traducteur"] is None


def test_traducteur_page_copyright(tmp_path):
    src = epub(tmp_path / "a.epub", credit="Copyright © 2024 Ryuyu. Translated by Kashi Kamitoma. Edited by Adam Haffen")
    assert kepub.infos(str(src))["traducteur"] == "Kashi Kamitoma"
