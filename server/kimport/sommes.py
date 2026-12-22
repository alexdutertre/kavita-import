"""SHA256SUMS.txt à la racine de la bibliothèque (chemins relatifs : « ebook/Dossier/fichier.epub »)."""
import hashlib
import os
import threading

from .config import BIBLIO, SOMMES

_verrou = threading.Lock()


def empreinte(chemin: str) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def ajouter(chemins_relatifs: dict[str, str], retirer: list[str] = ()) -> None:
    """{chemin relatif: empreinte} : remplace ou ajoute les lignes, trie comme LC_ALL=C sort -k2.

    Le fichier est réécrit sur place (c'est un fichier monté seul dans le conteneur :
    os.replace échouerait).
    """
    with _verrou:
        lignes = {}
        if SOMMES.exists():
            for l in SOMMES.read_text(encoding="utf-8").splitlines():
                if "  " in l:
                    h, chemin = l.split("  ", 1)
                    lignes[chemin] = h
        for c in retirer:
            lignes.pop(c, None)
        lignes.update(chemins_relatifs)
        texte = "".join(f"{lignes[c]}  {c}\n" for c in sorted(lignes, key=lambda c: c.encode()))
        with open(SOMMES, "r+" if SOMMES.exists() else "w", encoding="utf-8") as f:
            f.seek(0)
            f.write(texte)
            f.truncate()
            f.flush()
            os.fsync(f.fileno())


def relatif(chemin: str) -> str:
    return os.path.relpath(chemin, BIBLIO)
