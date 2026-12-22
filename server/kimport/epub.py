"""Lecture et mise à jour des EPUB (OPF).

patch_opf et appliquer_meta reprennent fix_epub.py et meta_apply.py, déjà utilisés sur
toute la bibliothèque : Kavita ne lit les rôles (illustrateur...) que sous la forme EPUB 3
<meta refines="#id" property="role">, il ignore opf:role.
"""
import html
import posixpath
import re
import xml.dom.minidom
import zipfile

from .archives import reecrire_zip
from .controle import est_image


def chemin_opf(z: zipfile.ZipFile) -> str:
    return re.search(r'full-path="([^"]+)"', z.read("META-INF/container.xml").decode())[1]


def lire_opf(z: zipfile.ZipFile) -> tuple[str, str, str]:
    """(nom de l'OPF, contenu, encodage)."""
    nom = chemin_opf(z)
    brut = z.read(nom)
    enc = "utf-8-sig" if brut.startswith(b"\xef\xbb\xbf") else "utf-8"
    return nom, brut.decode(enc), enc


def _texte(m) -> str | None:
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else None


def infos(chemin: str) -> dict:
    """Ce qu'il faut pour reconnaître le livre : titre, série, tome, éditeur, rôles, manga ou non."""
    with zipfile.ZipFile(chemin) as z:
        _, opf, _ = lire_opf(z)
        titre = _texte(re.search(r"<(?:\w+:)?title\b[^>]*>(.*?)</(?:\w+:)?title>", opf, re.S))
        serie = (re.search(r'name="calibre:series"\s+content="([^"]+)"', opf)
                 or re.search(r'content="([^"]+)"\s+name="calibre:series"', opf))
        serie = html.unescape(serie.group(1)) if serie else _texte(
            re.search(r'<(?:\w+:)?meta[^>]*property="belongs-to-collection"[^>]*>(.*?)</', opf, re.S))
        idx = (re.search(r'name="calibre:series_index"\s+content="([^"]+)"', opf)
               or re.search(r'property="group-position"[^>]*>([^<]+)<', opf))
        editeur = _texte(re.search(r"<(?:\w+:)?publisher\b[^>]*>(.*?)</(?:\w+:)?publisher>", opf, re.S))
        langue = _texte(re.search(r"<(?:\w+:)?language\b[^>]*>(.*?)</(?:\w+:)?language>", opf, re.S))
        createurs = [_texte(m) for m in re.finditer(r"<(?:\w+:)?creator\b[^>]*>(.*?)</(?:\w+:)?creator>", opf, re.S)]
        description = _texte(re.search(r"<(?:\w+:)?description\b[^>]*>(.*?)</(?:\w+:)?description>", opf, re.S))
        manga = est_manga(z, opf)
        traducteur = traducteur_credite(z)
    try:
        tome = float(idx.group(1)) if idx else None
    except ValueError:
        tome = None
    return {"titre": titre, "serie": serie, "tome": tome, "editeur": editeur, "langue": langue,
            "createurs": [c for c in createurs if c], "description": bool(description),
            "manga": manga, "traducteur": traducteur}


def est_manga(z: zipfile.ZipFile, opf: str) -> bool:
    """Manga : mise en page fixe, ou toutes les pages du spine ne contiennent qu'une image sans texte."""
    if re.search(r'rendition:layout"?>\s*pre-paginated|name="fixed-layout"\s+content="true"|name="book-type"\s+content="comic"', opf):
        return True
    pages = pages_spine(z, opf)
    if len(pages) < 20:
        return False
    images = sum(1 for _, img, texte in pages if img and not texte)
    return images / len(pages) > 0.95


def pages_spine(z: zipfile.ZipFile, opf: str | None = None) -> list[tuple[str, str | None, str]]:
    """[(page xhtml, image unique ou None, texte visible)] dans l'ordre de lecture."""
    nom = chemin_opf(z)
    opf = opf or z.read(nom).decode("utf-8", "replace")
    base = posixpath.dirname(nom)
    manifeste = {m.group(1): m.group(2) for m in re.finditer(
        r'<(?:\w+:)?item\b(?=[^>]*\bid="([^"]+)")(?=[^>]*\bhref="([^"]+)")[^>]*>', opf)}
    sortie = []
    for idref in re.findall(r'<(?:\w+:)?itemref\b[^>]*\bidref="([^"]+)"', opf):
        if idref not in manifeste:
            continue
        h = posixpath.normpath(posixpath.join(base, manifeste[idref])).replace("%20", " ")
        try:
            x = z.read(h).decode("utf-8", "replace")
        except KeyError:
            continue
        srcs = re.findall(r'(?:src|xlink:href)="([^"]+)"', x)
        srcs = [s for s in srcs if est_image(s)]
        texte = re.sub(r"<[^>]+>", "", re.sub(r"(?s)<head.*?</head>", "", x)).strip()
        img = posixpath.normpath(posixpath.join(posixpath.dirname(h), srcs[0])) if len(srcs) == 1 else None
        sortie.append((h, img, html.unescape(texte)))
    return sortie


def traducteur_credite(z: zipfile.ZipFile) -> str | None:
    """Traducteur indiqué sur la page de copyright ou de crédits (« Translated by X »).

    Seules ces pages sont lues : le texte du roman peut contenir « Translation: We had no idea... ».
    """
    motif = re.compile(r"\b(?:Translat(?:ion|ed) by|Translation:|Translator:|TRANSLATION:?)[ \t]*\n?[ \t]*"
                       r"([A-Z](?:\.|[\w'-]+)(?:[ \t]+[A-Z](?:\.|[\w'-]+)){1,3})")
    for n in z.namelist():
        if not n.lower().endswith((".xhtml", ".html", ".htm")):
            continue
        t = html.unescape(re.sub(r"<[^>]+>", " ", z.read(n).decode("utf-8", "replace")))
        nom = n.lower().rsplit("/", 1)[-1]
        page_credits = any(k in nom for k in ("copyright", "credit", "colophon", "legal")) or \
            (len(t) < 6000 and re.search(r"©|\bCopyright\b|All rights reserved", t, re.I))
        if not page_credits:
            continue
        m = motif.search(t)
        if m:
            return " ".join(m.group(1).split())
    return None


# ---------- écriture (reprise de fix_epub.py / meta_apply.py) ----------

def esc(t: str) -> str:
    return html.escape(t, quote=True)


def patch_opf(opf: str, serie: str, idx: str) -> str:
    """Remplace les métadonnées de série (calibre + EPUB 3 belongs-to-collection)."""
    ids = re.findall(r'<(?:\w+:)?meta[^>]*property="belongs-to-collection"[^>]*id="([^"]+)"', opf) + \
        re.findall(r'<(?:\w+:)?meta[^>]*id="([^"]+)"[^>]*property="belongs-to-collection"', opf)
    opf = re.sub(r'\s*<(\w+:)?meta[^>]*property="belongs-to-collection"[^>]*>.*?</(\w+:)?meta>', '', opf, flags=re.S)
    for i in ids:
        opf = re.sub(r'\s*<(\w+:)?meta[^>]*refines="#%s"[^>]*>.*?</(\w+:)?meta>' % re.escape(i), '', opf, flags=re.S)
    opf = re.sub(r'\s*<(\w+:)?meta[^>]*name="calibre:series(_index)?"[^>]*/>', '', opf)
    m = re.search(r'</(\w+:)?metadata>', opf)
    p = m.group(1) or ''
    v3 = re.search(r'<(?:\w+:)?package[^>]*version="3', opf) is not None
    add = f'\n    <{p}meta name="calibre:series" content="{esc(serie)}"/>\n    <{p}meta name="calibre:series_index" content="{idx}"/>'
    if v3:
        add += (f'\n    <{p}meta property="belongs-to-collection" id="kv-series">{esc(serie)}</{p}meta>'
                f'\n    <{p}meta refines="#kv-series" property="collection-type">series</{p}meta>'
                f'\n    <{p}meta refines="#kv-series" property="group-position">{idx}</{p}meta>')
    return opf[:m.start()] + add + '\n  ' + opf[m.start():]


def appliquer_meta(opf: str, p: dict) -> tuple[str, str]:
    """Auteurs/illustrateurs/traducteurs, genres et résumé de la série (dict de metadata-anilist.json)."""
    v3 = re.search(r'<(?:\w+:)?package[^>]*version="3', opf) is not None
    dc = re.search(r'<(\w+):title\b', opf)[1]
    mm = re.search(r'</(\w+:)?metadata>', opf)
    mp = mm.group(1) or ''
    refrole = {}
    for m_ in re.finditer(r'<(?:\w+:)?meta\b([^>]*)>\s*(\w+)\s*</(?:\w+:)?meta>', opf):
        a = m_.group(1)
        if 'property="role"' in a:
            r_ = re.search(r'refines="#([^"]+)"', a)
            if r_:
                refrole[r_.group(1)] = m_.group(2)
    removed = []
    known = {n.lower() for n in p['writers'] + p['artists'] + p['translators']}

    def drop(m_):
        attrs = m_.group(2)
        text = html.unescape(re.sub(r'<[^>]+>', '', m_.group(3))).strip().lower()
        i_ = re.search(r'\bid="([^"]+)"', attrs)
        role = re.search(r'opf:role="(\w+)"', attrs)
        role = role.group(1) if role else (refrole.get(i_.group(1)) if i_ else None)
        if (m_.group(1) == 'creator' and role in (None, 'aut', 'ill')
                or m_.group(1) == 'contributor' and (role == 'ill' or role is None and text in known)):
            removed.append(i_.group(1) if i_ else None)
            return ''
        return m_.group(0)
    opf = re.sub(rf'\s*<{dc}:(creator|contributor)\b([^>]*)>(.*?)</{dc}:\1>', drop, opf, flags=re.S)
    for i_ in filter(None, removed):
        opf = re.sub(rf'\s*<(\w+:)?meta\b[^>]*refines="#{re.escape(i_)}"[^>]*>.*?</(\w+:)?meta>', '', opf, flags=re.S)
        opf = re.sub(rf'\s*<(\w+:)?meta\b[^>]*refines="#{re.escape(i_)}"[^>]*/>', '', opf)
    if not v3:
        k_ = [0]

        def addref(m_):
            ws, tag, attrs, text = m_.group(1), m_.group(2), m_.group(3), m_.group(4)
            r_ = re.search(r'opf:role="(trl|edt)"', attrs)
            if not r_ or re.search(r'\bid="', attrs):
                return m_.group(0)
            k_[0] += 1
            cid = f'kv-x{k_[0]}'
            return (f'{ws}<{dc}:{tag} id="{cid}"{attrs}>{text}</{dc}:{tag}>'
                    f'{ws}<{mp}meta refines="#{cid}" property="role" scheme="marc:relators">{r_.group(1)}</{mp}meta>')
        opf = re.sub(rf'(\s*)<{dc}:(creator|contributor)\b([^>]*)>(.*?)</{dc}:\2>', addref, opf, flags=re.S)
    roles = set(re.findall(r'opf:role="(\w+)"', opf))
    roles |= set(re.findall(r'<(?:\w+:)?meta[^>]*property="role"[^>]*>\s*(\w+)\s*<', opf))
    adds = []

    def creator(name, role, i):
        cid = f'kv-{role}{i}'
        if v3:
            return (f'<{dc}:creator id="{cid}">{esc(name)}</{dc}:creator>\n    '
                    f'<{mp}meta refines="#{cid}" property="role" scheme="marc:relators">{role}</{mp}meta>')
        return (f'<{dc}:creator id="{cid}" opf:role="{role}">{esc(name)}</{dc}:creator>\n    '
                f'<{mp}meta refines="#{cid}" property="role" scheme="marc:relators">{role}</{mp}meta>')
    adds += [creator(n, 'aut', i) for i, n in enumerate(p['writers'], 1)]
    adds += [creator(n, 'ill', i) for i, n in enumerate(p['artists'], 1)]
    if 'trl' not in roles:
        adds += [creator(n, 'trl', i) for i, n in enumerate(p['translators'], 1)]
    opf = re.sub(rf'\s*<{dc}:subject\b[^>]*>.*?</{dc}:subject>', '', opf, flags=re.S)
    opf = re.sub(rf'\s*<{dc}:subject\b[^>]*/>', '', opf)
    adds += [f'<{dc}:subject>{esc(g)}</{dc}:subject>' for g in p['genres']]
    if p.get('publisher_fix'):
        opf, n_ = re.subn(rf'(<{dc}:publisher\b[^>]*>).*?(</{dc}:publisher>)',
                          lambda m_: m_.group(1) + esc(p['publisher_fix']) + m_.group(2), opf, count=1, flags=re.S)
        if not n_:
            adds.append(f'<{dc}:publisher>{esc(p["publisher_fix"])}</{dc}:publisher>')
    d = re.search(rf'<{dc}:description\b[^>]*>(.*?)</{dc}:description>', opf, flags=re.S)
    resume = "gardé"
    if not (d and d.group(1).strip()) and p.get('summary'):
        opf = re.sub(rf'\s*<{dc}:description\b[^>]*(/>|>\s*</{dc}:description>)', '', opf)
        adds.append(f'<{dc}:description>{esc(p["summary"])}</{dc}:description>')
        resume = "ajouté"
    if not v3 and any('opf:role' in a for a in adds) and 'xmlns:opf=' not in opf:
        opf = re.sub(r'(<(?:\w+:)?metadata\b)', r'\1 xmlns:opf="http://www.idpf.org/2007/opf"', opf, count=1)
    mm = re.search(r'</(\w+:)?metadata>', opf)
    opf = opf[:mm.start()] + ''.join('    ' + a + '\n' for a in adds) + '  ' + opf[mm.start():]
    return opf, resume


def preparer(source: str, cible: str, serie: str, tome: float, meta: dict | None) -> str:
    """Copie source → cible avec la série, le tome et (si connues) les métadonnées de la série."""
    import shutil
    shutil.copyfile(source, cible)
    with zipfile.ZipFile(cible) as z:
        nom, opf, enc = lire_opf(z)
    idx = str(int(tome)) if tome == int(tome) else str(tome)
    opf = patch_opf(opf, serie, idx)
    resume = "-"
    if meta:
        opf, resume = appliquer_meta(opf, meta)
    xml.dom.minidom.parseString(opf.encode("utf-8"))  # doit rester du XML valide
    reecrire_zip(cible, {nom: opf.encode("utf-8")}, mimetype_premier=True)
    return resume
