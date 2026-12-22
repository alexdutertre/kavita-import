# kavita-import

Page web pour ranger des light novels (EPUB) et des mangas (CBZ, ou EPUB converti en CBZ) dans la
bibliothèque Kavita du Pi, avec leurs métadonnées. Elle remplace les scripts `outils-kavita`
(fix_epub, meta_apply, meta_db, epub2cbz).

## Déroulement

1. **Dépôt** des fichiers sur la page.
2. **Analyse** (rien n'est écrit dans la bibliothèque) :
   - contrôle d'intégrité : archive, XML, décodage complet de chaque image (ffmpeg), pages manquantes ;
   - type : light novel, manga CBZ, ou manga EPUB (pages = une image) à convertir ;
   - rapprochement avec une série existante (titre, série calibre, ComicInfo), sinon recherche AniList ;
   - tome, traducteur crédité sur la page de copyright, nom final selon les conventions.
3. **Validation** sur la page (série, tome, nom, remplacer, ignorer modifiables), puis rangement :
   - métadonnées écrites dans le fichier (OPF ou ComicInfo.xml) depuis la fiche de la série ;
   - nouveau contrôle du fichier préparé, copie vérifiée, `SHA256SUMS.txt` mis à jour ;
   - Kavita : analyse du dossier, puis genres, étiquettes et âge verrouillés ; pour les light novels,
     illustrateurs passés en « Artistes ».

Un tome déjà présent n'est remplacé que si « remplacer » est coché.

## Données

- `/app/data/series.json` : fiches des séries, clé `ebook/<Dossier>` ou `manga/<Dossier>`
  (`<…>#<id Kavita>` quand plusieurs séries partagent un dossier, comme `ebook/Autres`).
  Reprises de `metadata-anilist.json` avec `server/outils/migrer.py`.
- `/app/data/lots/` : fichiers déposés en attente ; supprimés une fois tout rangé.

`SHA256SUMS.txt` est monté seul et réécrit sur place : s'il est remplacé par un autre outil
(`mv`), redémarrer le conteneur.

## Configuration

| Variable | Rôle |
|---|---|
| `KAVITA_API_KEY` | clé API Kavita (Paramètres > Compte). Sans elle, l'analyse Kavita est à lancer à la main. |
| `KAVITA_URL` | `http://kavita:5000` par défaut (réseau `proxy`). |

## Tests

```sh
cd server
pip install -r requirements.txt -r requirements-dev.txt
pytest -q
```
