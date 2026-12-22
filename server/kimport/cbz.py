"""ComicInfo.xml des mangas (CBZ) et conversion d'un manga EPUB en CBZ.

Même contenu que meta_apply.py / epub2cbz.py : Kavita lit la série, le tome, les auteurs, genres,
étiquettes et l'âge dans ComicInfo.xml.
"""
import html
import os
import re
import zipfile
from xml.etree import ElementTree as ET

from .archives import reecrire_zip
from .controle import est_image
from . import epub

NS_XSI = "http://www.w3.org/2001/XMLSchema-instance"
NS_XSD = "http://www.w3.org/2001/XMLSchema"


def lire_comicinfo(chemin: str) -> tuple[str | None, bytes | None]:
    with zipfile.ZipFile(chemin) as z:
        noms = [n for n in z.namelist() if os.path.basename(n).lower() == "comicinfo.xml"]
        return (noms[0], z.read(noms[0])) if noms else (None, None)


def champs(xml_: bytes | None) -> dict:
    if not xml_:
        return {}
    try:
        racine = ET.fromstring(xml_)
    except ET.ParseError:
        return {}
    return {e.tag: (e.text or "").strip() for e in racine}


def _tome(t: float) -> str:
    return str(int(t)) if float(t).is_integer() else str(t)


def comicinfo(ancien: bytes | None, p: dict, tome: float, pages: int, resume: str | None = None,
              date: str | None = None) -> bytes:
    """ComicInfo complet pour un tome : on garde le résumé et la date propres au tome s'il y en a."""
    try:
        racine = ET.fromstring(ancien) if ancien else ET.Element("ComicInfo")
    except ET.ParseError:
        racine = ET.Element("ComicInfo")
    for attr in list(racine.attrib):
        if attr.startswith("{"):
            del racine.attrib[attr]

    def mettre(tag, val, garder=False):
        if val in (None, "", []):
            return
        e = racine.find(tag)
        if e is not None and garder and (e.text or "").strip():
            return
        if e is None:
            e = ET.SubElement(racine, tag)
        e.text = ", ".join(val) if isinstance(val, list) else str(val)

    mettre("Series", p["name"])
    mettre("Volume", _tome(tome))
    if p.get("status") == "FINISHED" and p.get("volumes"):
        mettre("Count", str(p["volumes"]))
    mettre("Summary", resume, garder=False)
    mettre("Summary", p.get("summary"), garder=True)
    if date and re.match(r"\d{4}-\d{2}-\d{2}", date):
        a, m, j = date[:10].split("-")
        mettre("Year", int(a), garder=True)
        mettre("Month", int(m), garder=True)
        mettre("Day", int(j), garder=True)
    mettre("Writer", p.get("writers"))
    mettre("Penciller", p.get("artists"))
    mettre("CoverArtist", p.get("cover"))
    mettre("Translator", p.get("translators"))
    mettre("Letterer", p.get("letterers"))
    mettre("Editor", p.get("editors"))
    mettre("Publisher", p.get("publisher"))
    mettre("Genre", p.get("genres"))
    mettre("Tags", p.get("tags"))
    mettre("AgeRating", p.get("age"))
    mettre("Web", p.get("anilist"))
    mettre("PageCount", pages)
    mettre("LanguageISO", p.get("lang") or "en", garder=True)
    mettre("Format", "Manga", garder=True)
    mettre("Manga", "YesAndRightToLeft", garder=True)
    racine.set("xmlns:xsi", NS_XSI)
    racine.set("xmlns:xsd", NS_XSD)
    ET.indent(racine, "  ")
    return ('<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(racine, encoding="unicode") + "\n").encode()


def preparer(source: str, cible: str, p: dict, tome: float, traducteur: str | None = None) -> int:
    """Copie le CBZ et y écrit le ComicInfo du tome ; renvoie le nombre de pages."""
    import shutil
    shutil.copyfile(source, cible)
    nom, ancien = lire_comicinfo(cible)
    with zipfile.ZipFile(cible) as z:
        pages = sum(1 for n in z.namelist() if est_image(n) and not n.startswith("__MACOSX"))
    if traducteur:
        p = dict(p, translators=[traducteur])
    reecrire_zip(cible, {nom or "ComicInfo.xml": comicinfo(ancien, p, tome, pages)})
    return pages


def convertir(source: str, cible: str, p: dict, tome: float) -> int:
    """Manga EPUB → CBZ : images copiées telles quelles (sans recompression) dans l'ordre de lecture.

    Refuse un EPUB dont une page contient du texte ou plusieurs images.
    """
    with zipfile.ZipFile(source) as z:
        _, opf, _ = epub.lire_opf(z)
        pages = []
        for h, img, texte in epub.pages_spine(z, opf):
            if texte:
                raise ValueError(f"page avec du texte : {h} ({texte[:60]!r})")
            if not img:
                raise ValueError(f"{h} : pas exactement une image")
            pages.append(img)
        d = re.search(r"<(?:\w+:)?description\b[^>]*>(.*?)</(?:\w+:)?description>", opf, re.S)
        resume = None
        if d:
            resume = html.unescape(re.sub(r"<[^>]+>", "\n", html.unescape(d.group(1))))
            resume = re.sub(r"\n{2,}", "\n", resume).strip() or None
        date = re.search(r"<(?:\w+:)?date\b[^>]*>([^<]+)<", opf)
        date = date.group(1).strip() if date else None
        langue = re.search(r"<(?:\w+:)?language\b[^>]*>([^<]+)<", opf)
        p = dict(p, lang=(langue.group(1).strip()[:2] if langue else p.get("lang")))
        largeur = max(3, len(str(len(pages))))
        tmp = cible + ".tmp"
        with zipfile.ZipFile(tmp, "w") as o:
            for i, n in enumerate(pages, 1):
                ext = n.rsplit(".", 1)[1].lower().replace("jpeg", "jpg")
                o.writestr(zipfile.ZipInfo(f"{i:0{largeur}d}.{ext}", (2020, 1, 1, 0, 0, 0)), z.read(n),
                           compress_type=zipfile.ZIP_STORED)
            o.writestr("ComicInfo.xml", comicinfo(None, p, tome, len(pages), resume, date),
                       compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(tmp) as t:
        assert t.testzip() is None and len(t.namelist()) == len(pages) + 1
    os.replace(tmp, cible)
    return len(pages)
