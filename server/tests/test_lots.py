import json
import shutil

from fabrique import cbz, epub
from kimport import config, lots, metadonnees


def preparer_biblio():
    for lib in ("ebook", "manga"):
        shutil.rmtree(config.BIBLIO / lib, ignore_errors=True)
    d = config.BIBLIO / "ebook" / "Test Series"
    d.mkdir(parents=True)
    epub(d / "Test Series - Volume 01 [Yen Press][Stick].epub", titre="Test Series, Vol. 1",
         extra='<meta name="calibre:series" content="Test Series"/>')
    m = config.BIBLIO / "manga" / "Chasing Spica"
    m.mkdir(parents=True)
    cbz(m / "Chasing Spica 01.cbz", comicinfo="<ComicInfo><Series>Chasing Spica</Series></ComicInfo>")
    config.SOMMES.write_text("")
    metadonnees.enregistrer({"ebook/Test Series": {
        "name": "Test Series", "lib": "ebook", "writers": ["A"], "artists": ["B"], "translators": [],
        "genres": ["Fantasy"], "tags": ["Magic"], "age": "Teen", "summary": "S", "kavita_id": 5}})


def deposer(tmp_path, *fichiers):
    lot = lots.creer([f.name for f in fichiers])
    for i, f in enumerate(fichiers):
        shutil.copy(f, lots.dossier(lot["id"]) / "fichiers" / f"{i}-{f.name}")
    lots.analyser(lot["id"])
    return lots.lire(lot["id"])


def test_lot_complet(tmp_path, monkeypatch):
    preparer_biblio()
    monkeypatch.setattr(lots.anilist, "chercher", lambda *a: [])
    ln = epub(tmp_path / "Test Series - Volume 02 [Yen Press] [Stick].epub", titre="Test Series, Vol. 2")
    ma = cbz(tmp_path / "Chasing Spica v02 (2024) (Digital) (LuCaZ).cbz")
    lot = deposer(tmp_path, ln, ma)
    f_ln, f_ma = lot["fichiers"]
    assert f_ln["cle"] == "ebook/Test Series" and f_ln["tome"] == 2
    assert f_ln["nom_final"] == "Test Series - Volume 02 [Yen Press][Stick].epub"
    assert f_ma["cle"] == "manga/Chasing Spica" and f_ma["nom_final"] == "Chasing Spica 02.cbz"
    assert lot["etat"] == "pret"
    # Rien n'est rangé avant validation
    assert not (config.BIBLIO / "manga" / "Chasing Spica" / "Chasing Spica 02.cbz").exists()
    lots.traiter(lot["id"])
    lot = lots.lire(lot["id"])
    assert [f["etat"] for f in lot["fichiers"]] == ["fait", "fait"], lot
    assert lot["etat"] == "fini"
    assert (config.BIBLIO / "ebook" / "Test Series" / f_ln["nom_final"]).exists()
    sommes = config.SOMMES.read_text().splitlines()
    assert [l.split("  ", 1)[1] for l in sommes] == sorted(
        ["ebook/Test Series/" + f_ln["nom_final"], "manga/Chasing Spica/Chasing Spica 02.cbz"], key=str.encode)


def test_doublon_et_nouvelle_serie(tmp_path, monkeypatch):
    preparer_biblio()
    fiche = {"name": "Brand New: Story", "anilist": "https://anilist.co/manga/9", "writers": ["W"], "artists": ["I"],
             "genres": ["Drama"], "tags": [], "age": "Teen", "summary": "", "translators": []}
    monkeypatch.setattr(lots.anilist, "chercher", lambda *a: [fiche])
    deja = epub(tmp_path / "Test Series - Volume 01.epub", titre="Test Series, Vol. 1")
    neuf = epub(tmp_path / "Brand New Story - Volume 01 [Yen Press].epub", titre="Totally Different, Vol. 1")
    lot = deposer(tmp_path, deja, neuf)
    f_deja, f_neuf = lot["fichiers"]
    assert any("déjà" in a for a in f_deja["avertissements"])
    assert f_neuf["cle"] is None and f_neuf["dossier"] == "Brand New Story"
    lots.traiter(lot["id"])
    lot = lots.lire(lot["id"])
    assert lot["fichiers"][0]["etat"] == "refuse"
    assert lot["fichiers"][1]["etat"] == "fait"
    assert "ebook/Brand New Story" in json.loads(metadonnees.FICHIER.read_text())
    assert lot["etat"] == "pret"
