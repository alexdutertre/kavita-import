"""Contrôles d'intégrité : archive, décodage complet des images, XML, continuité des pages."""
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import xml.dom.minidom
import zipfile

IMAGES = (".jpg", ".jpeg", ".png", ".gif", ".webp")


def est_image(nom: str) -> bool:
    return nom.lower().endswith(IMAGES)


def decoder(donnees: bytes, extension: str, dossier: str) -> str | None:
    """Décode entièrement une image ; renvoie l'avertissement de ffmpeg, ou None si elle est saine."""
    chemin = os.path.join(dossier, "img" + extension.lower())
    with open(chemin, "wb") as f:
        f.write(donnees)
    if shutil.which("ffmpeg"):
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-v", "warning", "-i", chemin, "-f", "null", "-"],
                           capture_output=True, text=True)
        lignes = r.stderr.strip().splitlines()
        if donnees.rstrip(b"\0\r\n ").endswith(b"\xff\xd9"):
            # ffmpeg 7.1 signale « EOI missing » sur des JPEG complets : faux positif
            lignes = [l for l in lignes if "EOI missing, emulating" not in l]
        return "\n".join(lignes)[:150] or None
    from PIL import Image  # repli sans ffmpeg (tests)
    try:
        with Image.open(chemin) as im:
            im.load()
    except Exception as e:  # noqa: BLE001 — toute erreur de décodage compte
        return str(e)[:150]
    return None


def controler_zip(chemin: str) -> list[str]:
    try:
        with zipfile.ZipFile(chemin) as z:
            mauvais = z.testzip()
    except zipfile.BadZipFile as e:
        return [f"archive illisible : {e}"]
    return [f"archive abîmée (CRC) : {mauvais}"] if mauvais else []


def controler_images(z: zipfile.ZipFile, noms: list[str]) -> list[str]:
    problemes = []
    with tempfile.TemporaryDirectory() as d:
        for n in noms:
            err = decoder(z.read(n), os.path.splitext(n)[1], d)
            if err:
                problemes.append(f"image {posixpath.basename(n)} : {err}")
    return problemes


def controler_epub(chemin: str) -> list[str]:
    """Archive, mimetype, fichiers du manifeste présents, images décodées, XML valides."""
    problemes = controler_zip(chemin)
    if problemes:
        return problemes
    with zipfile.ZipFile(chemin) as z:
        noms = z.namelist()
        if not noms or noms[0] != "mimetype" or z.read("mimetype").strip() != b"application/epub+zip":
            problemes.append("mimetype absent ou mal placé")
        try:
            opf = re.search(r'full-path="([^"]+)"', z.read("META-INF/container.xml").decode())[1]
        except (KeyError, TypeError):
            return problemes + ["META-INF/container.xml absent ou invalide"]
        base = posixpath.dirname(opf)
        contenu = z.read(opf).decode("utf-8", "replace")
        manquants = []
        for item in re.findall(r"<(?:\w+:)?item\b[^>]*>", contenu):
            h = re.search(r'href="([^"]+)"', item)
            if h:
                p = posixpath.normpath(posixpath.join(base, h.group(1))).replace("%20", " ")
                if p not in noms:
                    manquants.append(p)
        if manquants:
            problemes.append(f"{len(manquants)} fichier(s) du manifeste absent(s) : {', '.join(manquants[:3])}")
        for n in noms:
            if n.lower().endswith((".xhtml", ".html", ".opf", ".ncx")):
                try:
                    xml.dom.minidom.parseString(z.read(n))
                except Exception as e:  # noqa: BLE001
                    problemes.append(f"XML invalide {n} : {str(e)[:80]}")
        problemes += controler_images(z, [n for n in noms if est_image(n)])
    return problemes


def pages_numerotees(noms: list[str]) -> list[int] | None:
    """Numéros de page lus dans les noms (« p012 », doubles pages « p004-p005 » / « 004-005 »).

    None si les noms ne portent pas de numéro de page exploitable.
    """
    pages = []
    for n in noms:
        b = posixpath.basename(n)
        m = re.search(r"\bp(\d{2,4})(?:-p?(\d{2,4}))?", b) or re.match(r"(\d{2,4})(?:[-~](?:i-)?(\d{2,4}))?[ab]?\.", b)
        if not m:
            return None
        a = int(m.group(1))
        pages += range(a, int(m.group(2)) + 1) if m.group(2) else [a]
    return pages or None


def trous(pages: list[int]) -> list[int]:
    return sorted(set(range(min(pages), max(pages) + 1)) - set(pages)) if pages else []


def controler_cbz(chemin: str) -> tuple[list[str], int]:
    """Problèmes et nombre de pages d'un CBZ."""
    problemes = controler_zip(chemin)
    if problemes:
        return problemes, 0
    with zipfile.ZipFile(chemin) as z:
        images = sorted(n for n in z.namelist() if est_image(n) and not n.startswith("__MACOSX"))
        if not images:
            return ["aucune image"], 0
        pages = pages_numerotees(images)
        if pages:
            manque = trous(pages)
            if manque:
                problemes.append(f"page(s) manquante(s) : {', '.join(map(str, manque[:10]))}")
        problemes += controler_images(z, images)
    return problemes, len(images)
