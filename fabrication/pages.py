#!/usr/bin/env python3
"""Fabrique les pages explicatives du site à partir des fichiers Markdown du dépôt.

    DEMARCHE.md -> demarche.html  (« Comment c'est fait »)
    SOURCES.md  -> sources.html   (« Sources »)

    pip install markdown
    python3 fabrication/pages.py

À relancer après toute retouche de DEMARCHE.md ou SOURCES.md.
"""
import html, os, re
import markdown

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPOT = "https://github.com/mamatdunet/Champtoce/blob/main/"
SITE = "Champtocé-sur-Loire vue du ciel"
PAGES = [("DEMARCHE.md", "demarche.html"), ("SOURCES.md", "sources.html")]
STYLE = """body{margin:0;background:#f3f1ea;color:#1d2126;font:17px/1.6 Georgia,'Times New Roman',serif}
main{max-width:46rem;margin:0 auto;padding:1.5rem 1.2rem 4rem}
h1,h2,h3{font-family:system-ui,sans-serif;line-height:1.25}h1{font-size:1.9rem}h2{margin-top:2.4rem;border-top:1px solid #c9c5b8;padding-top:1.2rem}
a{color:#b3371f;overflow-wrap:anywhere}img{max-width:100%;height:auto;display:block;margin:1rem 0}
table{border-collapse:collapse;display:block;overflow-x:auto;font:14px/1.4 system-ui,sans-serif;margin:1rem 0}
th,td{border:1px solid #c9c5b8;padding:.35rem .6rem;text-align:left;vertical-align:top}th{background:#e6e2d6}
th:empty{display:none}
code{font-size:.9em;background:#e6e2d6;padding:0 .25em;border-radius:3px}
pre{overflow-x:auto;background:#e6e2d6;padding:.6rem .8rem;border-radius:3px}pre code{padding:0}
nav{font:15px system-ui,sans-serif;margin-bottom:1.5rem}"""


def lien(m):
    """Les liens vers les fichiers du dépôt pointent vers GitHub ; ceux vers les autres pages restent sur le site."""
    texte, cible = m.group(1), m.group(2)
    if re.match(r"(https?:|mailto:|#|docs/|images/)", cible):
        return m.group(0)
    for md, page in PAGES:
        if cible == md:
            return "[%s](%s)" % (texte, page)
    return "[%s](%s%s)" % (texte, DEPOT, cible)


def page(source, cible):
    md = open(os.path.join(RACINE, source), encoding="utf-8").read()
    md = re.sub(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)", lien, md)
    md = re.sub(r"(?<![(<\"])(https?://[^\s)>]+[^\s)>.,;:])", r"<\1>", md)  # adresses nues : cliquables
    corps = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])
    corps = corps.replace('<a href="http', '<a target="_blank" rel="noopener" href="http')
    titre = re.search(r"<h1>(.*?)</h1>", corps).group(1)
    titre = html.unescape(re.sub(r"<[^>]+>", "", titre))
    doc = ('<!doctype html>\n<html lang="fr"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           "<title>%s · %s</title><style>%s</style></head><body><main>"
           '<nav><a href="./">← Retour à la carte</a></nav>\n%s\n</main></body></html>\n'
           % (html.escape(titre), SITE, STYLE, corps))
    open(os.path.join(RACINE, cible), "w", encoding="utf-8").write(doc)
    print(cible, len(doc) // 1024, "ko")


if __name__ == "__main__":
    for s, c in PAGES:
        page(s, c)
