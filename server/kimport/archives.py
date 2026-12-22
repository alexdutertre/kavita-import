"""Réécriture sûre d'une archive zip (EPUB, CBZ)."""
import os
import shutil
import zipfile


def reecrire_zip(chemin: str, remplacements: dict[str, bytes], mimetype_premier: bool = False) -> None:
    """Remplace ou ajoute des entrées ; les autres sont recopiées à l'identique (même compression).

    Écrit à côté puis remplace, après vérification (CRC, nombre d'entrées, mimetype en tête).
    """
    tmp = chemin + ".tmp"
    with zipfile.ZipFile(chemin) as zin, zipfile.ZipFile(tmp, "w") as zout:
        infos = zin.infolist()
        if mimetype_premier:
            infos.sort(key=lambda i: i.filename != "mimetype")
        faits = set()
        for info in infos:
            if info.filename in remplacements:
                donnees = remplacements[info.filename]
                faits.add(info.filename)
            else:
                donnees = zin.read(info.filename)
            if info.filename == "mimetype":
                info.compress_type = zipfile.ZIP_STORED
            zout.writestr(info, donnees)
        for nom, donnees in remplacements.items():
            if nom not in faits:
                zout.writestr(nom, donnees, compress_type=zipfile.ZIP_DEFLATED)
        attendu = len(zin.namelist()) + len([n for n in remplacements if n not in faits])
    with zipfile.ZipFile(tmp) as z:
        assert z.testzip() is None, "archive réécrite abîmée"
        assert len(z.namelist()) == attendu, "nombre d'entrées inattendu"
        if mimetype_premier:
            assert z.namelist()[0] == "mimetype", "mimetype pas en tête"
    shutil.copymode(chemin, tmp)
    os.replace(tmp, chemin)
