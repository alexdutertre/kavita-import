"""Réglages, lus dans l'environnement (voir docker-compose.yml)."""
import os
from pathlib import Path

# Racine des bibliothèques Kavita : ebook/ (light novels), manga/, book/ et SHA256SUMS.txt
BIBLIO = Path(os.getenv("BIBLIO", "/kavita"))
# Données de l'appli : lots en cours, métadonnées des séries
DONNEES = Path(os.getenv("DONNEES", "/app/data"))

KAVITA_URL = os.getenv("KAVITA_URL", "http://kavita:5000").rstrip("/")
# Clé API Kavita (profil Kavita > Clé API) ; sans elle, pas d'analyse ni de métadonnées en base
KAVITA_CLE = os.getenv("KAVITA_API_KEY", "")

# Dossier de bibliothèque → chemin vu par Kavita (montages du conteneur Kavita)
CHEMINS_KAVITA = {"ebook": "/ebook", "manga": "/manga", "book": "/book"}
LIBS = ("ebook", "manga", "book")

SOMMES = BIBLIO / "SHA256SUMS.txt"
METADONNEES = DONNEES / "metadata-anilist.json"
LOTS = DONNEES / "lots"

# Âge Kavita (énumération AgeRating)
AGES = {"Teen": 8, "MA15+": 9, "Mature 17+": 10, "Adults Only 18+": 13}
