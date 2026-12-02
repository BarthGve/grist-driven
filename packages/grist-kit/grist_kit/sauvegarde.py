"""Sauvegarde d'un document Grist au format .grist, hors du dépôt, conservée 90 jours.

    python -m grist_kit env production -- python -m grist_kit sauvegarde

Dossier : $GRIST_SAUVEGARDES, sinon ~/Developpeur/0_Grsit_sauvegardes/<app>/. Fichiers en droits 600, dossier en 700.
Appelée par `env` avant toute écriture en production ; n'affiche jamais l'identifiant ni la clé.
"""

import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

from .client import HOTE_PAR_DEFAUT

CONSERVATION_JOURS = 90


def dossier(app, environ=os.environ):
    base = environ.get("GRIST_SAUVEGARDES") or str(Path.home() / "Developpeur" / "0_Grsit_sauvegardes")
    return Path(base).expanduser() / app


def purger(rep, maintenant=None, jours=CONSERVATION_JOURS):
    """Retire les sauvegardes de plus de `jours` jours ; renvoie les noms retirés."""
    limite = (maintenant or time.time()) - jours * 86400
    retires = []
    for f in Path(rep).glob("*.grist"):
        if f.stat().st_mtime < limite:
            f.unlink()
            retires.append(f.name)
    return retires


def sauvegarder(app, niveau, doc, cle, hote=None, session=requests, environ=os.environ, maintenant=None):
    """Télécharge le document et renvoie le chemin écrit ; lève une exception en cas d'échec (rien n'est écrit)."""
    rep = dossier(app, environ)
    rep.mkdir(parents=True, exist_ok=True, mode=0o700)
    url = f"{(hote or HOTE_PAR_DEFAUT).rstrip('/')}/docs/{doc}/download"
    r = session.get(url, headers={"Authorization": f"Bearer {cle}"}, timeout=120)
    r.raise_for_status()
    contenu = r.content
    if len(contenu) < 100 or not contenu.startswith(b"SQLite format 3"):
        raise ValueError("réponse inattendue : ce n'est pas un document .grist")
    horodatage = datetime.fromtimestamp(maintenant or time.time()).strftime("%Y%m%d-%H%M%S")
    chemin = rep / f"{niveau}-{horodatage}.grist"
    fd = os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(contenu)
    purger(rep, maintenant)
    return chemin


def main(argv=None, racine=None, environ=None):
    """Sauvegarde à la demande, lancée par `env` (qui pose GRIST_DOC_ID et GRIST_API_KEY)."""
    from .environnement import lire_config
    environ = os.environ if environ is None else environ
    argv = list(sys.argv[1:] if argv is None else argv)
    doc, cle = environ.get("GRIST_DOC_ID"), environ.get("GRIST_API_KEY")
    if not doc or not cle:
        print("Lancer par : python -m grist_kit env <niveau> -- python -m grist_kit sauvegarde [--app NOM]", file=sys.stderr)
        return 1
    racine = Path(racine or Path.cwd())
    app = argv[argv.index("--app") + 1] if "--app" in argv else lire_config(racine).get("app") or racine.name
    print(sauvegarder(app, "manuelle", doc, cle, environ.get("GRIST_API_HOST"), environ=environ))
    return 0
