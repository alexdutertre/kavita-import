"""API et page web de kavita-import."""
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import anilist, bibliotheque, lots, metadonnees
from .config import KAVITA_CLE, LOTS

STATIQUE = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def cycle(_app):
    LOTS.mkdir(parents=True, exist_ok=True)
    lots.demarrer()
    yield


app = FastAPI(title="kavita-import", lifespan=cycle, docs_url=None, redoc_url=None)


def _lot(lot_id: str) -> dict:
    try:
        return lots.lire(lot_id)
    except KeyError:
        raise HTTPException(404, "lot inconnu") from None


@app.get("/api/etat")
def etat():
    return {"kavita": bool(KAVITA_CLE), "series": len(metadonnees.charger())}


@app.get("/api/lots")
def lister_lots():
    return lots.lister()


@app.post("/api/lots")
def deposer(fichiers: list[UploadFile]):
    noms = [Path(f.filename or "").name for f in fichiers]
    if not noms or any(not n or not n.lower().endswith(lots.EXTENSIONS) for n in noms):
        raise HTTPException(400, "seuls les fichiers .epub et .cbz sont acceptés")
    lot = lots.creer(noms)
    d = lots.dossier(lot["id"]) / "fichiers"
    for i, f in enumerate(fichiers):
        with open(d / f"{i}-{noms[i]}", "wb") as sortie:
            shutil.copyfileobj(f.file, sortie, 1 << 20)
    lots.planifier("analyser", lot["id"])
    return lot


@app.get("/api/lots/{lot_id}")
def voir(lot_id: str):
    return _lot(lot_id)


class Changements(BaseModel):
    model_config = {"extra": "allow"}


@app.patch("/api/lots/{lot_id}/fichiers/{fichier_id}")
def modifier(lot_id: str, fichier_id: int, changements: Changements):
    lot = _lot(lot_id)
    if not 0 <= fichier_id < len(lot["fichiers"]):
        raise HTTPException(404, "fichier inconnu")
    try:
        return lots.modifier(lot_id, fichier_id, changements.model_dump())
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None


@app.post("/api/lots/{lot_id}/valider")
def valider(lot_id: str):
    lot = _lot(lot_id)
    if lot["etat"] != "pret":
        raise HTTPException(409, "le lot n'est pas prêt")
    lot["etat"] = "traitement"
    lots.ecrire(lot)
    lots.planifier("traiter", lot_id)
    return {"ok": True}


@app.delete("/api/lots/{lot_id}")
def supprimer(lot_id: str):
    _lot(lot_id)
    try:
        lots.supprimer(lot_id)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from None
    return {"ok": True}


@app.get("/api/series")
def series():
    return [{k: s[k] for k in ("cle", "lib", "dossier", "nom", "tomes", "fiche")}
            for s in bibliotheque.series(metadonnees.charger())]


@app.get("/api/anilist")
def chercher_anilist(q: str, ln: bool = True):
    try:
        return anilist.chercher(q, ln)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"AniList : {e}") from None


@app.get("/")
def accueil():
    return FileResponse(STATIQUE / "index.html")


app.mount("/static", StaticFiles(directory=STATIQUE), name="static")
