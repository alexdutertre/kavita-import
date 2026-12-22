"""Lots de fichiers déposés : analyse (contrôles + proposition), puis traitement après validation.

Un lot vit dans DONNEES/lots/<id>/ : lot.json, fichiers/ (dépôts), sortie/ (fichiers préparés).
Rien n'est écrit dans la bibliothèque avant la validation.
"""
import json
import os
import queue
import shutil
import threading
import time
import traceback
import uuid
import zipfile

from . import anilist, bibliotheque, cbz, controle, epub, metadonnees, sommes
from .config import BIBLIO, LOTS
from .noms import (etiquette_editeur, etiquettes, format_tome, lire_tome, nom_dossier, nom_ln, nom_manga,
                   titre_probable)

_file = queue.Queue()
_verrou = threading.Lock()
EXTENSIONS = (".epub", ".cbz")


# ---------- stockage ----------

def dossier(lot_id: str):
    if not lot_id.replace("-", "").isalnum():
        raise KeyError(lot_id)
    return LOTS / lot_id


def lire(lot_id: str) -> dict:
    p = dossier(lot_id) / "lot.json"
    if not p.exists():
        raise KeyError(lot_id)
    return json.loads(p.read_text(encoding="utf-8"))


def ecrire(lot: dict) -> None:
    with _verrou:
        d = dossier(lot["id"])
        tmp = d / "lot.tmp"
        tmp.write_text(json.dumps(lot, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, d / "lot.json")


def lister() -> list[dict]:
    if not LOTS.exists():
        return []
    sortie = []
    for d in LOTS.iterdir():
        try:
            l = lire(d.name)
        except (KeyError, ValueError):
            continue
        sortie.append({k: l[k] for k in ("id", "cree", "etat")} | {"fichiers": len(l["fichiers"])})
    return sorted(sortie, key=lambda l: l["cree"], reverse=True)


def creer(noms: list[str]) -> dict:
    lot_id = uuid.uuid4().hex[:12]
    (dossier(lot_id) / "fichiers").mkdir(parents=True)
    lot = {"id": lot_id, "cree": time.time(), "etat": "depot", "journal": [],
           "fichiers": [{"id": i, "nom": n, "etat": "depot"} for i, n in enumerate(noms)]}
    ecrire(lot)
    return lot


def journal(lot: dict, message: str) -> None:
    lot["journal"].append(f"{time.strftime('%H:%M:%S')} {message}")
    ecrire(lot)


def supprimer(lot_id: str) -> None:
    lot = lire(lot_id)
    if lot["etat"] in ("analyse", "traitement", "kavita"):
        raise RuntimeError("lot en cours")
    shutil.rmtree(dossier(lot_id))


# ---------- analyse ----------

def _sans_tome(titre: str | None) -> str | None:
    return titre_probable(titre + ".epub") if titre else None


def analyser_fichier(chemin: str, nom: str, index: list[dict], fiches: dict) -> dict:
    f = {"nom": nom, "problemes": [], "avertissements": []}
    racine, ext = os.path.splitext(nom)
    ext = ext.lower()
    if ext == ".epub":
        f["problemes"] = controle.controler_epub(chemin)
        try:
            inf = epub.infos(chemin)
        except (KeyError, TypeError, zipfile.BadZipFile) as e:
            f["problemes"].append(f"OPF illisible : {e}")
            inf = {}
        f["type"] = "manga-epub" if inf.get("manga") else "ln"
        titres = [inf.get("serie"), titre_probable(nom), _sans_tome(inf.get("titre"))]
        tome = lire_tome(racine) or inf.get("tome") or lire_tome(inf.get("titre") or "")
        f["editeur"] = inf.get("editeur")
        f["traducteur"] = inf.get("traducteur")
        f["langue"] = inf.get("langue")
    elif ext == ".cbz":
        f["type"] = "manga"
        f["problemes"], f["pages"] = controle.controler_cbz(chemin)
        ci = cbz.champs(cbz.lire_comicinfo(chemin)[1]) if not f["problemes"] else {}
        titres = [ci.get("Series"), titre_probable(nom)]
        tome = lire_tome(racine) or (float(ci["Volume"]) if ci.get("Volume", "").replace(".", "").isdigit() else None)
        f["traducteur"] = None
    else:
        return f | {"type": None, "problemes": ["format non pris en charge (EPUB ou CBZ seulement)"]}
    f["tome"] = tome
    f["titres"] = [t for t in titres if t]
    lib = "ebook" if f["type"] == "ln" else "manga"
    s, sc = bibliotheque.rapprocher(f["titres"], lib, index)
    f["score"] = round(sc, 2)
    if s:
        f["cle"] = s["cle"]
    else:
        f["cle"] = None
        try:
            f["propositions"] = anilist.chercher(f["titres"][0] if f["titres"] else racine, f["type"] == "ln")
        except Exception as e:  # noqa: BLE001 — AniList injoignable : on laisse choisir à la main
            f["propositions"] = []
            f["avertissements"].append(f"AniList : {e}")
        if f["propositions"]:
            f["nouvelle"] = f["propositions"][0]
    completer(f, index, fiches)
    return f


def completer(f: dict, index: list[dict], fiches: dict) -> None:
    """Calcule dossier, série, nom final et avertissements à partir des choix (cle / nouvelle / tome)."""
    if not f.get("type"):
        return
    lib = "ebook" if f["type"] == "ln" else "manga"
    f["lib"] = lib
    f["avertissements"] = [a for a in f.get("avertissements", []) if a.startswith("AniList")]
    tome = f.get("tome")
    s = next((x for x in index if x["cle"] == f.get("cle")), None)
    if s:
        f["dossier"], f["serie"] = s["dossier"], s["nom"]
        f["cle_fiche"] = s["cle"]
        prefixe, style_japonais = s["prefixe"], s["style_japonais"]
        tag_existant = etiquettes(s["etiquettes"])[:1] if s["etiquettes"] else []
        if tome is not None and tome in s["tomes"]:
            f["avertissements"].append(f"le tome {format_tome(tome)} est déjà dans la bibliothèque"
                                       + ("" if f.get("remplacer") else " : cocher « remplacer » pour l'écraser"))
        if not fiches.get(s["cle"]):
            f["avertissements"].append("série sans fiche de métadonnées : seuls la série et le tome seront écrits")
    elif f.get("nouvelle"):
        n = f["nouvelle"]
        f["dossier"] = f.get("dossier_choisi") or nom_dossier(n["name"])
        f["serie"] = n["name"]
        f["cle_fiche"] = f"{lib}/{f['dossier']}"
        prefixe, style_japonais, tag_existant = f["dossier"], False, []
        f["avertissements"].append("nouvelle série")
        if (BIBLIO / lib / f["dossier"]).exists():
            f["avertissements"].append(f"le dossier « {f['dossier']} » existe déjà")
    else:
        f["dossier"] = f["serie"] = None
        f["nom_final"] = None
        return
    if tome is None:
        f["nom_final"] = None
        f["avertissements"].append("numéro de tome introuvable : à saisir")
        return
    if f.get("nom_choisi"):
        f["nom_final"] = f["nom_choisi"]
    elif lib == "ebook":
        editeur = etiquette_editeur(f.get("editeur")) or (tag_existant[0] if tag_existant else None)
        sources = [e for e in etiquettes(f["nom"]) if not lire_tome(e)]
        f["nom_final"] = nom_ln(prefixe, tome, editeur, sources, style_japonais)
    else:
        f["nom_final"] = nom_manga(f["dossier"], tome)
    if (BIBLIO / lib / f["dossier"] / f["nom_final"]).exists() and not (s and tome in s["tomes"]):
        f["avertissements"].append("un fichier du même nom existe déjà")


def analyser(lot_id: str) -> None:
    lot = lire(lot_id)
    lot["etat"] = "analyse"
    ecrire(lot)
    fiches = metadonnees.charger()
    index = bibliotheque.series(fiches)
    for f in lot["fichiers"]:
        chemin = str(dossier(lot_id) / "fichiers" / f"{f['id']}-{f['nom']}")
        try:
            f.update(analyser_fichier(chemin, f["nom"], index, fiches))
            f["etat"] = "analyse"
        except Exception as e:  # noqa: BLE001
            f.update({"etat": "erreur", "problemes": [f"analyse impossible : {e}"]})
            traceback.print_exc()
        ecrire(lot)
    lot["etat"] = "pret"
    ecrire(lot)


def modifier(lot_id: str, fichier_id: int, changements: dict) -> dict:
    """Choix de l'utilisateur sur un fichier : série existante, nouvelle série AniList, tome, nom..."""
    lot = lire(lot_id)
    if lot["etat"] != "pret":
        raise RuntimeError("le lot n'est pas modifiable maintenant")
    f = lot["fichiers"][fichier_id]
    permis = {"cle", "nouvelle", "tome", "nom_choisi", "dossier_choisi", "traducteur", "ignorer", "remplacer", "type", "propositions"}
    for k, v in changements.items():
        if k in permis:
            f[k] = v
    if "cle" in changements and changements["cle"]:
        f["nouvelle"] = None
    if "nouvelle" in changements and changements["nouvelle"]:
        f["cle"] = None
    if f.get("tome") is not None:
        f["tome"] = float(f["tome"])
    fiches = metadonnees.charger()
    completer(f, bibliotheque.series(fiches), fiches)
    ecrire(lot)
    return f


# ---------- traitement ----------

def meme_tome(f: dict) -> list:
    """Fichiers de la bibliothèque qui portent déjà ce tome (même dossier)."""
    d = BIBLIO / f["lib"] / f["dossier"]
    if not d.is_dir():
        return []
    return [d / n for n in os.listdir(d) if n.lower().endswith((".epub", ".cbz"))
            and (n == f["nom_final"] or lire_tome(os.path.splitext(n)[0]) == float(f["tome"]))]


def pret_a_traiter(f: dict) -> str | None:
    if f.get("ignorer"):
        return None
    if f.get("problemes"):
        return "fichier abîmé"
    if not f.get("nom_final") or not f.get("dossier"):
        return "série ou tome non choisi"
    if meme_tome(f) and not f.get("remplacer"):
        return "tome déjà présent (cocher « remplacer » pour l'écraser)"
    return None


def traiter_fichier(lot: dict, f: dict, fiches: dict) -> None:
    d = dossier(lot["id"])
    source = str(d / "fichiers" / f"{f['id']}-{f['nom']}")
    (d / "sortie").mkdir(exist_ok=True)
    prep = str(d / "sortie" / f["nom_final"])
    cle = f["cle_fiche"]
    fiche = fiches.get(cle)
    if not fiche and f.get("nouvelle"):
        fiche = dict(f["nouvelle"], lib=f["lib"], kavita_id=None)
        fiches[cle] = fiche
        metadonnees.mettre(cle, fiche)
    tome = float(f["tome"])
    if f["type"] == "ln":
        meta = metadonnees.pour_epub(fiche, f.get("traducteur")) if fiche else None
        epub.preparer(source, prep, f["serie"], tome, meta)
        problemes = controle.controler_epub(prep)
    elif f["type"] == "manga":
        cbz.preparer(source, prep, fiche or {"name": f["serie"]}, tome, f.get("traducteur"))
        problemes, _ = controle.controler_cbz(prep)
    else:
        f["pages"] = cbz.convertir(source, prep, fiche or {"name": f["serie"]}, tome)
        problemes, _ = controle.controler_cbz(prep)
    if problemes:
        raise RuntimeError("fichier préparé invalide : " + "; ".join(problemes[:3]))
    anciens = meme_tome(f) if f.get("remplacer") else []
    cible_dossier = BIBLIO / f["lib"] / f["dossier"]
    cible_dossier.mkdir(exist_ok=True)
    cible = cible_dossier / f["nom_final"]
    partiel = cible_dossier / (f["nom_final"] + ".part")
    shutil.copyfile(prep, partiel)
    h = sommes.empreinte(prep)
    if sommes.empreinte(str(partiel)) != h:
        partiel.unlink()
        raise RuntimeError("copie corrompue")
    os.chmod(partiel, 0o644)
    os.replace(partiel, cible)
    remplaces = [a for a in anciens if a != cible]
    for a in remplaces:
        a.unlink()
    sommes.ajouter({sommes.relatif(str(cible)): h}, retirer=[sommes.relatif(str(a)) for a in remplaces])
    if remplaces:
        f["remplaces"] = [a.name for a in remplaces]
    os.unlink(prep)


def finir_kavita(lot: dict, faits: list[dict], fiches: dict) -> None:
    """Analyse Kavita des dossiers touchés, puis métadonnées verrouillées (genres, étiquettes, âge, artistes)."""
    from .config import KAVITA_CLE
    if not KAVITA_CLE:
        journal(lot, "Kavita : pas de clé API, lancer l'analyse de la bibliothèque à la main")
        return
    from .kavita import Kavita
    k = Kavita()
    groupes = {}
    for f in faits:
        groupes.setdefault(f["cle_fiche"], []).append(f)
    for cle, fs in groupes.items():
        lib, dos = fs[0]["lib"], fs[0]["dossier"]
        try:
            nouveau = any(f.get("nouvelle") for f in fs) and not (fiches.get(cle) or {}).get("kavita_id")
            if nouveau:
                k.analyser_bibliotheque(lib)
            else:
                k.analyser_dossier(lib, dos)
            journal(lot, f"Kavita : analyse de « {dos} » lancée")
            noms = [f["nom_final"] for f in fs]
            s = k.attendre_fichiers(lib, dos, noms)
            if not s:
                journal(lot, f"Kavita : « {dos} » pas encore à jour après 15 min, métadonnées non appliquées")
                continue
            fiche = fiches.get(cle)
            if fiche:
                k.metadonnees_serie(s["id"], fiche, lib == "ebook")
                if not fiche.get("kavita_id"):
                    fiche["kavita_id"] = s["id"]
                    metadonnees.mettre(cle, fiche)
            n = k.illustrateurs_chapitres(s["id"], noms) if lib == "ebook" else 0
            journal(lot, f"Kavita : « {s['name']} » à jour (série {s['id']}"
                         + (f", illustrateurs de {n} tome(s) en Artistes" if n else "") + ")")
        except Exception as e:  # noqa: BLE001
            journal(lot, f"Kavita : erreur sur « {dos} » : {e}")
            traceback.print_exc()


def traiter(lot_id: str) -> None:
    lot = lire(lot_id)
    lot["etat"] = "traitement"
    ecrire(lot)
    fiches = metadonnees.charger()
    faits = []
    for f in lot["fichiers"]:
        if f.get("ignorer") or f["etat"] == "fait":
            continue
        raison = pret_a_traiter(f)
        if raison:
            f["etat"], f["message"] = "refuse", raison
            ecrire(lot)
            continue
        try:
            traiter_fichier(lot, f, fiches)
            f["etat"], f["message"] = "fait", f"{f['lib']}/{f['dossier']}/{f['nom_final']}"
            faits.append(f)
            journal(lot, f"rangé : {f['message']}")
        except Exception as e:  # noqa: BLE001
            f["etat"], f["message"] = "erreur", str(e)
            journal(lot, f"échec {f['nom']} : {e}")
            traceback.print_exc()
        ecrire(lot)
    if faits:
        lot["etat"] = "kavita"
        ecrire(lot)
        finir_kavita(lot, faits, fiches)
    lot = lire(lot_id) | {"fichiers": lot["fichiers"]}
    if all(f["etat"] == "fait" or f.get("ignorer") for f in lot["fichiers"]):
        shutil.rmtree(dossier(lot_id) / "fichiers", ignore_errors=True)
        shutil.rmtree(dossier(lot_id) / "sortie", ignore_errors=True)
        lot["etat"] = "fini"
    else:
        lot["etat"] = "pret"
    ecrire(lot)


# ---------- file de travail (un seul traitement à la fois) ----------

def planifier(action: str, lot_id: str) -> None:
    _file.put((action, lot_id))


def _travailleur():
    while True:
        action, lot_id = _file.get()
        try:
            (analyser if action == "analyser" else traiter)(lot_id)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            try:
                lot = lire(lot_id)
                lot["etat"] = "pret"
                journal(lot, f"erreur interne pendant « {action} »")
            except KeyError:
                pass


def demarrer() -> None:
    threading.Thread(target=_travailleur, daemon=True, name="lots").start()
    # Lots interrompus par un redémarrage : on les remet en état de reprendre
    for l in lister():
        if l["etat"] in ("analyse", "depot"):
            planifier("analyser", l["id"])
        elif l["etat"] in ("traitement", "kavita"):
            lot = lire(l["id"])
            lot["etat"] = "pret"
            journal(lot, "traitement interrompu (redémarrage) : relancer la validation")
