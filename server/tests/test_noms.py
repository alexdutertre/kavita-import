from kimport.noms import cle, format_tome, lire_tome, nom_dossier, nom_ln, nom_manga, titre_probable


def test_format_tome():
    assert format_tome(9) == "09"
    assert format_tome(8.5) == "08.5"
    assert format_tome(12) == "12"


def test_lire_tome():
    assert lire_tome("Bofuri - Volume 18 [Yen Press][Stick]") == 18
    assert lire_tome("Chasing Spica v01 (2024) (Digital) (LuCaZ)") == 1
    assert lire_tome("The Eminence in Shadow, Vol. 6") == 6
    assert lire_tome("ひきこまり吸血姫の悶々 第03巻") == 3
    assert lire_tome("No Game No Life 12.5") == 12.5


def test_titre_probable():
    assert titre_probable("Chasing Spica v01 (2024) (Digital) (LuCaZ).cbz") == "Chasing Spica"
    assert titre_probable("Bofuri - Volume 18 [Yen Press][Stick].epub") == "Bofuri"


def test_cle():
    assert cle("There’s No Freaking Way") == cle("Theres no freaking way")


def test_noms_finaux():
    assert nom_dossier("Re:Zero: Starting Life?") == "ReZero Starting Life"
    assert nom_ln("Bofuri", 18, "Yen Press", ["Yen Press", "Stick", "Digital"]) == "Bofuri - Volume 18 [Yen Press][Stick].epub"
    assert nom_ln("ひきこまり吸血姫の悶々", 3, None, [], True) == "ひきこまり吸血姫の悶々 03.epub"
    assert nom_manga("Chasing Spica", 2) == "Chasing Spica 02.cbz"
