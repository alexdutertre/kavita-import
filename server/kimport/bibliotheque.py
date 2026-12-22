"""Index des séries déjà présentes (dossiers de ebook/ et manga/) et rapprochement d'un fichier."""
import difflib
import os
import re
import zipfile

from . import cbz, epub
from .config import BIBLIO
from .noms import cle, lire_tome, nom_dossier


def _tomes(fichiers: list[str]) -> dict[str, float | None]:
    return {f: lire_tome(os.path.splitext(f)[0]) for f in fichiers}


def _nom_serie(chemin: str) -> str | None:
    try:
        if chemin.endswith(".epub"):
            return epub.infos(chemin)["serie"]
        return cbz.champs(cbz.lire_comicinfo(chemin)[1]).get("Series")
    except (zipfile.BadZipFile, KeyError, OSError, TypeError):
        return None


def series(fiches: dict) -> list[dict]:
    """Une entrée par dossier : lib, dossier, nom de série, préfixe des fichiers, style, tomes."""
    sortie = []
    partages = {k.split("#")[0] for k in fiches if "#" in k}
    for k, f in sorted(fiches.items()):
        if "#" in k:
            lib, dossier = k.split("#")[0].split("/", 1)
            sortie.append({
                "cle": k, "lib": lib, "dossier": dossier, "nom": f["name"],
                "prefixe": f.get("prefixe") or nom_dossier(f["name"]), "style_japonais": False,
                "etiquettes": "", "tomes": [], "dernier": None, "fiche": True,
                "titres": [f["name"]] + f.get("titres", []),
            })
    for lib, ext in (("ebook", ".epub"), ("manga", ".cbz")):
        racine = BIBLIO / lib
        if not racine.is_dir():
            continue
        for dossier in sorted(os.listdir(racine)):
            d = racine / dossier
            if not d.is_dir() or dossier.startswith(".") or f"{lib}/{dossier}" in partages:
                continue
            fichiers = sorted(f for f in os.listdir(d) if f.lower().endswith(ext) and not f.startswith("."))
            tomes = _tomes(fichiers)
            fiche = fiches.get(f"{lib}/{dossier}")
            dernier = max(fichiers, key=lambda f: (tomes[f] or 0, f)) if fichiers else None
            nom = (fiche or {}).get("name") or (dernier and _nom_serie(str(d / dernier))) or dossier
            prefixe, style_japonais, etiquettes = dossier, False, ""
            if dernier and lib == "ebook":
                m = re.match(r"(.+?) - Volume ", dernier)
                if m:
                    prefixe = m.group(1)
                    etiquettes = "".join(re.findall(r"\[[^\]]+\]", dernier))
                else:
                    m = re.match(r"(.+?) \d+(?:\.\d+)?\.epub$", dernier)
                    if m:
                        prefixe, style_japonais = m.group(1), True
            sortie.append({
                "cle": f"{lib}/{dossier}", "lib": lib, "dossier": dossier, "nom": nom,
                "prefixe": prefixe, "style_japonais": style_japonais, "etiquettes": etiquettes,
                "tomes": sorted(t for t in tomes.values() if t is not None),
                "dernier": dernier, "fiche": bool(fiche),
                "titres": [nom, dossier, prefixe] + (fiche or {}).get("titres", []),
            })
    return sortie


def score(titre: str, s: dict) -> float:
    """Ressemblance entre un titre lu dans le fichier et une série (0 à 1)."""
    c = cle(titre)
    if not c:
        return 0.0
    meilleur = 0.0
    for t in s["titres"]:
        ct = cle(t)
        if not ct:
            continue
        r = difflib.SequenceMatcher(None, c, ct).ratio()
        if c.startswith(ct) or ct.startswith(c):
            r = max(r, 0.9 if min(len(c), len(ct)) >= 6 else r)
        meilleur = max(meilleur, r)
    return meilleur


def rapprocher(titres: list[str], lib: str, index: list[dict]) -> tuple[dict | None, float]:
    candidats = [(max((score(t, s) for t in titres if t), default=0.0), s) for s in index if s["lib"] == lib]
    if not candidats:
        return None, 0.0
    sc, s = max(candidats, key=lambda x: x[0])
    return (s, sc) if sc >= 0.75 else (None, sc)
