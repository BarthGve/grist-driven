"""Refuse toute ressource chargée hors de l'instance Grist de la DINUM dans les widgets.

    python -m grist_kit verifier-hotes [--hote AUTRE]…

Toléré en transition : une balise <script> ou <link> externe qui porte `integrity` (SRI) et `crossorigin`
(voir `poser-sri`). Jamais toléré : `grist-plugin-api.js` servi par un autre hôte que l'instance.
Examine les fichiers suivis par git (.html, .js, .mjs, .ts, .tsx, .jsx, .css) hors docs/, spike/, maquettes, tests,
node_modules et dist. Les liens de navigation (<a href>) ne sont pas concernés : seuls src=, <link href>, @import,
url() et import … from. Code de sortie 1 s'il y a un écart.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

HOTES_AUTORISES = frozenset({"grist.numerique.gouv.fr"})
EXTENSIONS = (".html", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".css")
EXCLUS = re.compile(r"(^|/)(docs|spike|maquettes?|tests?|node_modules|dist)/")
BALISES = re.compile(r"""<(?:script|link)\b[^>]*>""", re.I)
URL_BALISE = re.compile(r"""\b(?:src|href)\s*=\s*["'](https?://[^"']+)""", re.I)
SRI = re.compile(r"""\bintegrity\s*=\s*["']sha(?:256|384|512)-[A-Za-z0-9+/=]+["']""", re.I)
MOTIFS = [
    re.compile(r"""<(?!script|link)[a-z]+\b[^>]*\bsrc\s*=\s*["'](https?://[^"']+)""", re.I),
    re.compile(r"""@import\s+(?:url\()?["']?(https?://[^"')\s]+)"""),
    re.compile(r"""url\(\s*["']?(https?://[^"')\s]+)"""),
    re.compile(r"""\bimport\s*(?:[^'"]*\bfrom\s*)?["'](https?://[^"']+)"""),
]


def fichiers(racine):
    sortie = subprocess.run(["git", "-C", str(racine), "ls-files"], capture_output=True, text=True, check=True).stdout
    return [f for f in sortie.splitlines() if f.endswith(EXTENSIONS) and not EXCLUS.search(f)]


def hote(url):
    return re.sub(r"^https?://", "", url).split("/")[0].split(":")[0].lower()


def ecarts(racine, liste=None, autorises=HOTES_AUTORISES):
    """Liste triée de « fichier:ligne: url » interdits."""
    trouves = []
    for rel in (fichiers(racine) if liste is None else liste):
        texte = (Path(racine) / rel).read_text(encoding="utf-8", errors="replace")
        for b in BALISES.finditer(texte):
            u = URL_BALISE.search(b.group(0))
            if not u or hote(u.group(1)) in autorises:
                continue
            protege = SRI.search(b.group(0)) and re.search(r"\bcrossorigin\b", b.group(0), re.I)
            if "grist-plugin-api" in u.group(1) or not protege:
                trouves.append(f"{rel}:{texte.count(chr(10), 0, b.start()) + 1}: {u.group(1)}")
        for motif in MOTIFS:
            for m in motif.finditer(texte):
                if hote(m.group(1)) not in autorises:
                    trouves.append(f"{rel}:{texte.count(chr(10), 0, m.start()) + 1}: {m.group(1)}")
    return sorted(set(trouves))


def main(argv=None, racine=None):
    p = argparse.ArgumentParser(prog="python -m grist_kit verifier-hotes", description=__doc__.splitlines()[0])
    p.add_argument("--hote", action="append", default=[], help="hôte supplémentaire admis (instance Grist du projet)")
    args = p.parse_args(argv)
    autorises = HOTES_AUTORISES | {h.lower() for h in args.hote}
    trouves = ecarts(Path(racine or Path.cwd()), autorises=autorises)
    if trouves:
        print(f"Ressources externes interdites (admis : {', '.join(sorted(autorises))}) :", file=sys.stderr)
        for t in trouves:
            print("  " + t, file=sys.stderr)
        return 1
    print("verifier-hotes : aucune ressource externe non protégée (instance Grist, ou SRI + crossorigin)")
    return 0
