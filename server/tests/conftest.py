import os
import sys
import tempfile
from pathlib import Path

# Bibliothèque et données de test isolées, fixées avant l'import des modules
RACINE = Path(tempfile.mkdtemp(prefix="kimport-tests-"))
os.environ["BIBLIO"] = str(RACINE / "kavita")
os.environ["DONNEES"] = str(RACINE / "data")
os.environ["KAVITA_API_KEY"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parent))
