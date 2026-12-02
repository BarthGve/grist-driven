"""Choix du document Grist par la branche, clé lue dans le Trousseau, sauvegarde avant écriture en production.

    python -m grist_kit env [--app NOM] [--var-heritee VAR] auto|preprod|production [-- commande…]

- preprod = branche `next` (GRIST_DOC_ID_PREPROD) ; production = branche `main` (GRIST_DOC_ID_PRODUCTION, à défaut
  la variable historique du projet : `doc_id_herite` de `.grist-driven.json` ou `--var-heritee`).
- Refus : mauvaise branche, identifiant absent, document partagé entre deux niveaux (recette comprise),
  `--doc` dans la commande, production sans VERSION publiée dans CHANGELOG.md.
- Pose GRIST_DOC_ID (et la variable historique) et GRIST_API_KEY pour la seule commande lancée, jamais dans `.env`.
- Clé : Trousseau macOS (service « grist-api-key ») en priorité, sinon GRIST_API_KEY de l'environnement ou de `.env`.
- Production : sauvegarde `.grist` du document avant toute commande d'écriture (sans `--dry-run` ni `--check`).
  Un échec de sauvegarde annule la commande.
- N'affiche jamais un identifiant de document ni une clé.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

BRANCHE = {"preprod": "next", "production": "main"}
VAR = {"preprod": "GRIST_DOC_ID_PREPROD", "production": "GRIST_DOC_ID_PRODUCTION"}
SERVICE_TROUSSEAU = "grist-api-key"
OPTIONS_LECTURE = ("--dry-run", "--check")
CONFIG = ".grist-driven.json"


class Refus(Exception):
    """Déploiement refusé ; le message ne contient jamais d'identifiant ni de clé."""


def _git(racine, *args):
    r = subprocess.run(["git", "-C", str(racine), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def lire_config(racine):
    """Contenu de `.grist-driven.json` s'il existe, sinon {} (projets hors gabarit : tout passe par les options)."""
    fichier = Path(racine) / CONFIG
    return json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else {}


def verifier_version(racine, git=_git):
    """VERSION renseignée et publiée dans CHANGELOG.md ; sur une fusion, VERSION doit avoir changé."""
    racine = Path(racine)
    version = (racine / "VERSION").read_text().strip() if (racine / "VERSION").exists() else ""
    if not version:
        raise Refus("VERSION absent : production refusée")
    journal = racine / "CHANGELOG.md"
    lignes = [l for l in journal.read_text().splitlines() if version in l] if journal.exists() else []
    if not lignes or any("à publier" in l for l in lignes):
        raise Refus(f"CHANGELOG.md ne publie pas la version {version} : production refusée")
    # ponytail: bump contrôlé seulement si HEAD est une fusion (premier parent = main précédent) ;
    # un fast-forward n'est vérifié que par le CHANGELOG, la porte de push couvrant le reste.
    if git(racine, "rev-parse", "--verify", "-q", "HEAD^2") and git(racine, "show", "HEAD^1:VERSION") == version:
        raise Refus(f"VERSION inchangée depuis la production précédente ({version}) : production refusée")


def identifiant(niveau, env, var_heritee=None):
    doc = (env.get(VAR[niveau]) or "").strip()
    if not doc and niveau == "production" and var_heritee:
        doc = (env.get(var_heritee) or "").strip()
    return doc


def choisir(niveau, branche, env, racine, version=verifier_version, var_heritee=None):
    """Renvoie (niveau, identifiant) ou lève Refus."""
    if niveau == "auto":
        niveau = next((n for n, b in BRANCHE.items() if b == branche), None)
        if niveau is None:
            raise Refus(f"branche « {branche} » sans environnement : seuls next (preprod) et main (production) se "
                        "déploient ; la recette utilise GRIST_DOC_ID du .env du worktree")
    if niveau not in VAR:
        raise Refus(f"niveau inconnu « {niveau} » (auto, preprod, production)")
    if branche != BRANCHE[niveau]:
        raise Refus(f"{niveau} se déploie depuis {BRANCHE[niveau]}, pas depuis « {branche} »")
    doc = identifiant(niveau, env, var_heritee)
    if not doc:
        raise Refus(f"{VAR[niveau]} absent ou vide dans .env")
    if niveau == "preprod":
        autres = ("GRIST_DOC_ID", VAR["production"], var_heritee)
    else:
        autres = ("GRIST_DOC_ID", VAR["preprod"])
    egaux = [k for k in autres if k and (env.get(k) or "").strip() == doc]
    if egaux:
        raise Refus(f"{VAR[niveau]} égal à {', '.join(egaux)} : chaque niveau a son propre document")
    if niveau == "production":
        version(racine)
    return niveau, doc


def cle_trousseau(executer=subprocess.run):
    """Clé lue dans le Trousseau macOS ; chaîne vide si absente ou hors macOS."""
    if sys.platform != "darwin":
        return ""
    try:
        r = executer(["security", "find-generic-password", "-s", SERVICE_TROUSSEAU, "-w"],
                     capture_output=True, text=True)
    except OSError:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def ecrit(cmd):
    """Une commande écrit, sauf si elle porte --dry-run ou --check."""
    return bool(cmd) and not any(a in OPTIONS_LECTURE for a in cmd)


def _parser():
    p = argparse.ArgumentParser(prog="python -m grist_kit env", description=__doc__.splitlines()[0])
    p.add_argument("niveau", help="auto, preprod ou production")
    p.add_argument("--app", help="nom de l'application (dossier de sauvegarde) ; défaut : `app` de .grist-driven.json")
    p.add_argument("--var-heritee", help="variable historique de la production ; défaut : `doc_id_herite`")
    return p


def main(argv=None, racine=None, environ=None, trousseau=cle_trousseau, sauvegarder=None, git=_git):
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = argv[argv.index("--") + 1:] if "--" in argv else []
    args = _parser().parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    if racine is None:
        racine = git(Path.cwd(), "rev-parse", "--show-toplevel") or Path.cwd()
    racine = Path(racine)
    config = lire_config(racine)
    app = args.app or config.get("app") or racine.name
    var_heritee = args.var_heritee or config.get("doc_id_herite") or None
    environ = dict(os.environ if environ is None else environ)
    fichier = dotenv_values(racine / ".env") if (racine / ".env").exists() else {}
    env = {**fichier, **{k: v for k, v in environ.items() if k.startswith("GRIST_")}}
    try:
        if any(a == "--doc" or a.startswith("--doc=") for a in cmd):
            raise Refus("--doc contourne la sélection d'environnement : retirer l'option")
        niveau, doc = choisir(args.niveau, git(racine, "rev-parse", "--abbrev-ref", "HEAD"), env, racine,
                              lambda r: verifier_version(r, git), var_heritee)
        cle = trousseau() or (env.get("GRIST_API_KEY") or "").strip()
        if cmd and not cle:
            raise Refus("aucune clé d'API : l'ajouter au Trousseau (voir docs/exploitation.md)")
    except Refus as e:
        print(f"grist-env : {e}", file=sys.stderr)
        return 1
    print(f"grist-env : niveau {niveau}", file=sys.stderr)
    if not cmd:
        return 0
    if niveau == "production" and ecrit(cmd):
        if sauvegarder is None:
            from .sauvegarde import sauvegarder
        try:
            chemin = sauvegarder(app, niveau, doc, cle, env.get("GRIST_API_HOST"))
        except Exception as e:  # la commande d'écriture ne part jamais sans sauvegarde
            print(f"grist-env : sauvegarde impossible, commande annulée ({type(e).__name__})", file=sys.stderr)
            return 1
        print(f"grist-env : sauvegarde écrite dans {chemin}", file=sys.stderr)
    enfant = {**environ, "GRIST_DOC_ID": doc, "GRIST_API_KEY": cle}
    if var_heritee:
        enfant[var_heritee] = doc
    return subprocess.run(cmd, cwd=racine, env=enfant).returncode
