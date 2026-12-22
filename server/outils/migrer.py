#!/usr/bin/env python3
"""Reprend metadata-anilist.json (clé = id Kavita) en series.json (clé = « ebook/<Dossier> »).

    migrer.py metadata-anilist.json kavita.db series.json

La base Kavita n'est lue qu'en lecture seule (Series.FolderPath).
"""
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kimport.metadonnees import migrer  # noqa: E402


def main():
    ancien, base, sortie = sys.argv[1:4]
    c = sqlite3.connect(f"file:{base}?mode=ro&immutable=1", uri=True)
    dossiers = {}
    for sid, chemin in c.execute("select Id, FolderPath from Series"):
        if chemin:
            dossiers[str(sid)] = chemin.strip("/").replace("\\", "/")
    fiches = migrer(json.load(open(ancien, encoding="utf-8")), dossiers)
    with open(sortie, "w", encoding="utf-8") as f:
        json.dump(fiches, f, ensure_ascii=False, indent=1, sort_keys=True)
    for cle, p in sorted(fiches.items()):
        print(f"{p['kavita_id']:>4}  {cle}")


if __name__ == "__main__":
    main()
