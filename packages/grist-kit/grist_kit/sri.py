"""Épingle le DSFR chargé depuis jsDelivr en 1.14.4 et ajoute integrity + crossorigin.

    python -m grist_kit poser-sri [--check] fichier.html…

La table des empreintes (donnees/dsfr-1.14.4-sri.json, sha384) couvre tous les fichiers de `dist/` du paquet
@gouvfr/dsfr 1.14.4. Une balise vers une 1.14.x est réécrite en 1.14.4 ; un fichier absent de la table arrête tout.
`--check` n'écrit rien et sort en 1 si un fichier serait modifié. Idempotent.
"""

import argparse
import json
import re
import sys
from pathlib import Path

VERSION_DSFR = "1.14.4"
TABLE = Path(__file__).resolve().parent / "donnees" / f"dsfr-{VERSION_DSFR}-sri.json"
URL = re.compile(r"https://cdn\.jsdelivr\.net/npm/@gouvfr/dsfr@1\.14(?:\.\d+)?/dist/([^\"'\s>]+)")
BALISE = re.compile(r"<(link|script)\b[^>]*https://cdn\.jsdelivr\.net/npm/@gouvfr/dsfr@[^>]*>", re.I)


def carte_dsfr():
    return json.loads(TABLE.read_text(encoding="utf-8"))


def reecrire(texte, carte=None):
    """Renvoie (texte, nombre de balises DSFR). Lève ValueError pour un fichier DSFR inconnu ou hors 1.14."""
    carte = carte or carte_dsfr()

    def balise(m):
        b = m.group(0)
        u = URL.search(b)
        if not u:
            raise ValueError(f"DSFR hors 1.14 : {b[:120]}")
        if u.group(1) not in carte:
            raise ValueError(f"fichier DSFR inconnu : {u.group(1)}")
        b = URL.sub(lambda x: f"https://cdn.jsdelivr.net/npm/@gouvfr/dsfr@{VERSION_DSFR}/dist/{x.group(1)}", b)
        b = re.sub(r'\s+(integrity|crossorigin)\s*=\s*"[^"]*"', "", b)
        fin = "/>" if b.rstrip().endswith("/>") else ">"
        corps = b.rstrip()[: -len(fin)].rstrip()
        return f'{corps} integrity="{carte[u.group(1)]}" crossorigin="anonymous"{" " if fin == "/>" else ""}{fin}'

    return BALISE.subn(balise, texte)


def main(argv=None, racine=None):
    """`racine` : dossier auquel les chemins relatifs se rapportent (défaut : dossier courant)."""
    p = argparse.ArgumentParser(prog="python -m grist_kit poser-sri", description=__doc__.splitlines()[0])
    p.add_argument("fichiers", nargs="+")
    p.add_argument("--check", action="store_true", help="n'écrit rien ; code 1 si un fichier serait modifié")
    args = p.parse_args(argv)
    carte, ecarts = carte_dsfr(), 0
    for f in (Path(racine or ".") / x for x in args.fichiers):
        texte = f.read_text(encoding="utf-8")
        try:
            nouveau, n = reecrire(texte, carte)
        except ValueError as e:
            print(f"{f} : {e}", file=sys.stderr)
            return 1
        if nouveau != texte:
            ecarts += 1
            if not args.check:
                f.write_text(nouveau, encoding="utf-8")
        print(f"{f} : {n} balise(s){' à mettre à jour' if args.check and nouveau != texte else ''}")
    return 1 if args.check and ecarts else 0
