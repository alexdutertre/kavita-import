"""Fiches de séries (auteurs, genres, étiquettes, âge...) : DONNEES/series.json.

Clé : « ebook/<Dossier> » ou « manga/<Dossier> » ; « ebook/<Dossier>#<id> » quand plusieurs
séries partagent un dossier (ebook/Autres). Même contenu que metadata-anilist.json
(clé = id Kavita) d'où les fiches ont été reprises ; l'id Kavita est gardé dans « kavita_id ».
"""
import json
import os
import threading

from .config import DONNEES

FICHIER = DONNEES / "series.json"
_verrou = threading.Lock()
LIBS_ANCIENNES = {"LN": "ebook", "M": "manga", "Manga": "manga"}


def charger() -> dict:
    if not FICHIER.exists():
        return {}
    return json.loads(FICHIER.read_text(encoding="utf-8"))


def enregistrer(fiches: dict) -> None:
    with _verrou:
        FICHIER.parent.mkdir(parents=True, exist_ok=True)
        tmp = FICHIER.with_suffix(".tmp")
        tmp.write_text(json.dumps(fiches, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, FICHIER)


def mettre(cle: str, fiche: dict) -> None:
    with _verrou:
        fiches = charger()
    fiches[cle] = fiche
    enregistrer(fiches)


def migrer(ancien: dict, dossiers: dict[str, str]) -> dict:
    """metadata-anilist.json → series.json ; dossiers : id Kavita → « ebook/<Dossier> »."""
    sortie = {}
    partages = [d for d in dossiers.values() if list(dossiers.values()).count(d) > 1]
    for sid, p in ancien.items():
        cle = dossiers.get(sid)
        if not cle:
            raise KeyError(f"dossier inconnu pour la série {sid} ({p['name']})")
        if cle in partages:  # plusieurs séries dans un même dossier (ex. ebook/Autres)
            cle = f"{cle}#{sid}"
        f = dict(p)
        f["lib"] = LIBS_ANCIENNES.get(p["lib"], p["lib"])
        f["kavita_id"] = int(sid)
        sortie[cle] = f
    return sortie


def pour_epub(f: dict, traducteur: str | None) -> dict:
    """Ce que epub.appliquer_meta attend."""
    return {
        "writers": f.get("writers", []), "artists": f.get("artists", []),
        "translators": [traducteur] if traducteur else f.get("translators", []),
        "genres": f.get("genres", []), "summary": f.get("summary"),
    }
