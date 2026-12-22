"""Comparaison de titres, numéros de tome et noms de fichiers (conventions de la bibliothèque).

Light novels : ebook/<Dossier>/<Préfixe> - Volume NN [Éditeur][source].epub
               (ou « <Préfixe> NN.epub » pour les séries japonaises déjà nommées ainsi)
Mangas       : manga/<Dossier>/<Dossier> NN.cbz
"""
import re
import unicodedata

# Éditeur (dc:publisher, en minuscules) → étiquette du nom de fichier
EDITEURS = {
    "yen on": "Yen Press", "yen press": "Yen Press", "yen press, llc": "Yen Press",
    "seven seas entertainment": "Seven Seas", "seven seas": "Seven Seas",
    "airship": "Seven Seas", "j-novel club": "J-Novel Club", "j-novel heart": "J-Novel Club",
    "cross infinite world": "Cross Infinite World", "square enix": "Square Enix",
    "kodansha": "Kodansha", "vertical": "Vertical", "tokyopop": "TOKYOPOP",
}
# Étiquettes d'éditeur à ne pas reprendre telles quelles du nom téléchargé
ETIQUETTES_EDITEUR = {k.lower() for k in EDITEURS} | {v.lower() for v in EDITEURS.values()}
# Mentions de téléchargement sans intérêt dans le nom final
BRUIT = {"digital", "digital-compilation", "f", "f2", "dig"}


def cle(titre: str) -> str:
    """Forme de comparaison : minuscules, ponctuation et guillemets courbes neutralisés."""
    t = unicodedata.normalize("NFKC", titre or "").lower()
    t = t.replace("’", "'").replace("‘", "'").replace("…", " ").replace("'", "")
    t = re.sub(r"[^\w]+", " ", t)
    return " ".join(t.split())


def format_tome(tome: float) -> str:
    """9 → « 09 », 8.5 → « 08.5 »."""
    entier = int(tome)
    if tome == entier:
        return f"{entier:02d}"
    return f"{entier:02d}" + str(round(tome - entier, 3))[1:]


def lire_tome(texte: str) -> float | None:
    """Numéro de tome dans un nom de fichier ou un titre."""
    for motif in (r"\bVolume\s*(\d+(?:\.\d+)?)", r"\bVol\.?\s*(\d+(?:\.\d+)?)", r"\bv(\d+(?:\.\d+)?)\b",
                  r"第\s*(\d+)\s*巻", r"(\d+(?:\.\d+)?)\s*巻", r"\s(\d+(?:\.\d+)?)(?:\s*\(|\s*\[|\s*$)"):
        m = re.search(motif, texte, re.I)
        if m:
            return float(m.group(1))
    return None


def etiquettes(nom_fichier: str) -> list[str]:
    """Contenu des crochets du nom téléchargé : « [Yen Press] [Stick] » → ['Yen Press', 'Stick']."""
    return [e.strip() for e in re.findall(r"\[([^\]]+)\]", nom_fichier) if e.strip()]


def titre_probable(nom_fichier: str) -> str:
    """Titre de série deviné d'après le nom téléchargé (sans tome, crochets ni parenthèses)."""
    t = re.sub(r"\.(epub|cbz|zip|pdf)$", "", nom_fichier, flags=re.I)
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}", " ", t)
    t = re.split(r"\s+-\s+Volume\s*\d|\s+Vol\.?\s*\d|\s+v\d+\b|\s+第?\d+巻", t, maxsplit=1, flags=re.I)[0]
    t = re.sub(r"\s+-\s*$", "", t.strip())
    return " ".join(t.split())


def nom_dossier(serie: str) -> str:
    """Nom de dossier d'une nouvelle série : sans « : » ni caractères interdits."""
    t = serie.replace(":", "").replace("/", "-").replace("?", "").replace("\\", "-")
    return " ".join(t.split()).rstrip(".")


def etiquette_editeur(editeur: str | None) -> str | None:
    return EDITEURS.get((editeur or "").strip().lower()) if editeur else None


def nom_ln(prefixe: str, tome: float, editeur: str | None, sources: list[str], style_japonais: bool = False) -> str:
    """Nom final d'un light novel."""
    if style_japonais:
        return f"{prefixe} {format_tome(tome)}.epub"
    tags = []
    if editeur:
        tags.append(editeur)
    for s in sources:
        if s.lower() in ETIQUETTES_EDITEUR or s.lower() in BRUIT or s in tags:
            continue
        tags.append(s)
    return f"{prefixe} - Volume {format_tome(tome)} " + "".join(f"[{t}]" for t in tags) + ".epub" if tags \
        else f"{prefixe} - Volume {format_tome(tome)}.epub"


def nom_manga(dossier: str, tome: float) -> str:
    return f"{dossier} {format_tome(tome)}.cbz"
