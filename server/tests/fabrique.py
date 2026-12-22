"""Fabrique de petits EPUB et CBZ de test."""
import io
import zipfile

from PIL import Image


def image(couleur="red", fmt="JPEG") -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (40, 60), couleur).save(b, fmt)
    return b.getvalue()


def cbz(chemin, pages=5, comicinfo=None, noms=None, abime=None):
    with zipfile.ZipFile(chemin, "w") as z:
        for i in range(pages):
            n = noms[i] if noms else f"p{i + 1:03d}.jpg"
            donnees = image()
            if abime == i:
                donnees = donnees[: len(donnees) // 3]
            z.writestr(n, donnees)
        if comicinfo:
            z.writestr("ComicInfo.xml", comicinfo)
    return chemin


OPF = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="id">x</dc:identifier>
    <dc:title>{titre}</dc:title>
    <dc:language>en</dc:language>
    <dc:publisher>{editeur}</dc:publisher>
    <dc:creator id="c1">Someone</dc:creator>
    <meta refines="#c1" property="role" scheme="marc:relators">aut</meta>
    {extra}
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    {items}
  </manifest>
  <spine>{spine}</spine>
</package>"""


def epub(chemin, titre="Test Series, Vol. 3", editeur="Yen On", pages_texte=3, manga_pages=0, extra="",
         credit="Copyright © 2024 Someone. Translation by Jane Doe"):
    items, spine, fichiers = [], [], {}
    for i in range(pages_texte):
        n = f"t{i}.xhtml"
        texte = credit if i == 0 else f"Chapter {i}"
        fichiers[f"OEBPS/{n}"] = f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head><body><p>{texte}</p></body></html>'
        items.append(f'<item id="t{i}" href="{n}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="t{i}"/>')
    for i in range(manga_pages):
        n, img = f"m{i}.xhtml", f"i{i}.jpg"
        fichiers[f"OEBPS/{n}"] = f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head><body><img src="{img}" alt=""/></body></html>'
        fichiers[f"OEBPS/{img}"] = image()
        items.append(f'<item id="m{i}" href="{n}" media-type="application/xhtml+xml"/>')
        items.append(f'<item id="i{i}" href="{img}" media-type="image/jpeg"/>')
        spine.append(f'<itemref idref="m{i}"/>')
    fichiers["OEBPS/nav.xhtml"] = '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>n</title></head><body><nav/></body></html>'
    fichiers["OEBPS/content.opf"] = OPF.format(titre=titre, editeur=editeur, extra=extra,
                                                items="\n    ".join(items), spine="".join(spine))
    with zipfile.ZipFile(chemin, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        for n, d in fichiers.items():
            z.writestr(n, d, compress_type=zipfile.ZIP_DEFLATED)
    return chemin
