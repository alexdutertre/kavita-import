"""Client de l'API Kavita (v0.9.2) : analyse d'un dossier et métadonnées verrouillées.

Les POST de métadonnées remplacent les listes entières : on relit toujours l'état courant
et on ne change que ce qu'il faut.
"""
import time

import httpx

from .config import AGES, CHEMINS_KAVITA, KAVITA_CLE, KAVITA_URL

PLUGIN = "kavita-import"


class Kavita:
    def __init__(self, url: str = KAVITA_URL, cle: str = KAVITA_CLE):
        self.url, self.cle = url, cle
        self._jeton = None
        self.http = httpx.Client(base_url=url, timeout=60)

    # --- bas niveau ---
    def _auth(self):
        if not self.cle:
            raise RuntimeError("KAVITA_API_KEY absente : créer une clé dans Kavita (Paramètres > Compte > Clé API)")
        r = self.http.post("/api/Plugin/authenticate", params={"apiKey": self.cle, "pluginName": PLUGIN})
        r.raise_for_status()
        self._jeton = r.json()["token"]

    def _req(self, methode, chemin, **kw):
        if not self._jeton:
            self._auth()
        for essai in range(2):
            r = self.http.request(methode, chemin, headers={"Authorization": f"Bearer {self._jeton}"}, **kw)
            if r.status_code == 401 and essai == 0:
                self._auth()
                continue
            r.raise_for_status()
            return r.json() if r.content and "json" in r.headers.get("content-type", "") else None

    # --- bibliothèques et séries ---
    def bibliotheques(self) -> list[dict]:
        return self._req("GET", "/api/Library/libraries")

    def id_bibliotheque(self, lib: str) -> int:
        dossier = CHEMINS_KAVITA[lib]
        for b in self.bibliotheques():
            if any(f.rstrip("/") == dossier for f in b.get("folders", [])):
                return b["id"]
        raise LookupError(f"aucune bibliothèque Kavita sur {dossier}")

    def series(self, lib_id: int) -> list[dict]:
        filtre = {"statements": [{"comparison": 0, "field": 19, "value": str(lib_id)}],
                  "combination": 1, "limitTo": 0}
        return self._req("POST", "/api/Series/v2", params={"PageNumber": 1, "PageSize": 1000}, json=filtre) or []

    def volumes(self, serie_id: int) -> list[dict]:
        return self._req("GET", "/api/Series/volumes", params={"seriesId": serie_id})

    def analyser_dossier(self, lib: str, dossier: str) -> None:
        chemin = f"{CHEMINS_KAVITA[lib]}/{dossier}"
        r = self.http.post("/api/Library/scan-folder",
                           json={"apiKey": self.cle, "folderPath": chemin, "abortOnNoSeriesMatch": False})
        r.raise_for_status()

    def analyser_bibliotheque(self, lib: str) -> None:
        self._req("POST", "/api/Library/scan", params={"libraryId": self.id_bibliotheque(lib)})

    def attendre_fichiers(self, lib: str, dossier: str, fichiers: list[str], delai: int = 900) -> dict | None:
        """Attend que Kavita ait rangé les fichiers (noms) dans une série du dossier ; renvoie la série."""
        lib_id = self.id_bibliotheque(lib)
        cible = f"{CHEMINS_KAVITA[lib]}/{dossier}".rstrip("/")
        fin = time.monotonic() + delai
        while time.monotonic() < fin:
            for s in self.series(lib_id):
                if (s.get("folderPath") or "").rstrip("/") != cible:
                    continue
                presents = {f["filePath"].rsplit("/", 1)[-1] for v in self.volumes(s["id"])
                            for c in v["chapters"] for f in c.get("files", [])}
                if all(f in presents for f in fichiers):
                    return s
            time.sleep(15)
        return None

    # --- métadonnées ---
    @staticmethod
    def _personnes(noms):
        return [{"id": 0, "name": n} for n in dict.fromkeys(noms)]

    @staticmethod
    def _titres(noms):
        return [{"id": 0, "title": n} for n in dict.fromkeys(noms)]

    def metadonnees_serie(self, serie_id: int, p: dict, ln: bool) -> None:
        """Genres et étiquettes (remplacent Kavita+), âge ; pour un LN, illustrateurs en « Artistes »."""
        m = self._req("GET", "/api/Series/metadata", params={"seriesId": serie_id})
        m["genres"] = self._titres(p.get("genres", []))
        m["tags"] = self._titres(p.get("tags", []))
        m["genresLocked"] = m["tagsLocked"] = True
        if p.get("age") in AGES:
            m["ageRating"] = AGES[p["age"]]
            m["ageRatingLocked"] = True
        if ln:
            illus = [x["name"] for x in m.get("inkers", []) + m.get("pencillers", []) + m.get("coverArtists", [])]
            illus = illus or p.get("artists", [])
            m["coverArtists"] = self._personnes(illus)
            m["inkers"], m["pencillers"] = [], []
            m["coverArtistLocked"] = m["inkerLocked"] = m["pencillerLocked"] = True
        self._req("POST", "/api/Series/metadata", json={"seriesMetadata": m})

    def illustrateurs_chapitres(self, serie_id: int, fichiers: list[str]) -> int:
        """LN : sur les chapitres des fichiers donnés, encreurs/crayonneurs → artistes (verrouillés)."""
        n = 0
        for v in self.volumes(serie_id):
            for c in v["chapters"]:
                if not any(f["filePath"].rsplit("/", 1)[-1] in fichiers for f in c.get("files", [])):
                    continue
                ch = self._req("GET", "/api/Chapter", params={"chapterId": c["id"]})
                illus = [x["name"] for x in ch.get("inkers", []) + ch.get("pencillers", []) + ch.get("coverArtists", [])]
                if not illus:
                    continue
                ch["coverArtists"] = self._personnes(illus)
                ch["inkers"], ch["pencillers"] = [], []
                ch["coverArtistLocked"] = ch["inkerLocked"] = ch["pencillerLocked"] = True
                self._req("POST", "/api/Chapter/update", json=ch)
                n += 1
        return n
