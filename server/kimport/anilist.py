"""Recherche AniList : fiche de série au format de metadata-anilist.json."""
import html
import re

import httpx

URL = "https://graphql.anilist.co"
REQUETE = """
query ($q: String, $formats: [MediaFormat]) {
  Page(perPage: 8) {
    media(search: $q, type: MANGA, format_in: $formats) {
      id siteUrl format status volumes isAdult countryOfOrigin
      title { romaji english native }
      description(asHtml: false)
      genres
      tags { name rank isGeneralSpoiler isMediaSpoiler isAdult }
      staff(perPage: 25) { edges { role node { name { full } } } }
    }
  }
}"""


def chercher(titre: str, ln: bool) -> list[dict]:
    formats = ["NOVEL"] if ln else ["MANGA", "ONE_SHOT"]
    r = httpx.post(URL, json={"query": REQUETE, "variables": {"q": titre, "formats": formats}}, timeout=20)
    r.raise_for_status()
    return [fiche(m, ln) for m in r.json()["data"]["Page"]["media"]]


def _resume(texte: str | None) -> str:
    if not texte:
        return ""
    t = html.unescape(re.sub(r"<br\s*/?>", "\n", texte))
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\n?\(?(Source|Note)\s*:[^\n]*\)?\s*$", "", t.strip(), flags=re.I)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def etiquettes(tags: list[dict]) -> list[str]:
    """Étiquettes de rang ≥ 60 ; s'il n'y en a pas, toutes celles qui ne divulgâchent pas."""
    sures = [t for t in tags if not (t["isGeneralSpoiler"] or t["isMediaSpoiler"])]
    fortes = [t["name"] for t in sures if t["rank"] >= 60]
    return fortes or [t["name"] for t in sures if not t["isAdult"]]


def age(m: dict) -> str:
    if m.get("isAdult") or "Hentai" in m.get("genres", []):
        return "Adults Only 18+"
    if "Ecchi" in m.get("genres", []) or any(t["name"] == "Nudity" for t in m.get("tags", [])):
        return "Mature 17+"
    return "Teen"


def fiche(m: dict, ln: bool) -> dict:
    roles = [(e["role"].lower(), e["node"]["name"]["full"]) for e in m["staff"]["edges"]]
    auteurs = [n for r, n in roles if r.startswith(("story", "original creator", "original story"))]
    if ln:
        artistes = [n for r, n in roles if r.startswith("illustration")]
    else:
        artistes = [n for r, n in roles if r.startswith(("art", "story & art"))]
        auteurs = auteurs or [n for r, n in roles if r.startswith("story & art")]
    t = m["title"]
    return {
        "anilist": m["siteUrl"], "anilist_id": m["id"],
        "name": t.get("english") or t.get("romaji") or t.get("native"),
        "titres": [x for x in (t.get("english"), t.get("romaji"), t.get("native")) if x],
        "writers": list(dict.fromkeys(auteurs)), "artists": list(dict.fromkeys(artistes)),
        "cover": [], "translators": [], "publisher": None, "letterers": [], "editors": [],
        "genres": m.get("genres", []), "tags": etiquettes(m.get("tags", [])), "tags_src": "AniList",
        "age": age(m), "status": m.get("status"), "volumes": m.get("volumes"),
        "summary": _resume(m.get("description")), "keep_summary": False,
    }
