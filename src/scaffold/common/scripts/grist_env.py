"""Sélection d'environnement de déploiement : délègue à `python -m grist_kit env` (grist-kit ≥ 0.3.0).

    .venv/bin/python scripts/grist_env.py auto|preprod|production [-- commande…]

Gardé pour les habitudes et la documentation existantes ; tout le comportement (branche, clé du Trousseau,
sauvegarde avant écriture en production) vit dans grist_kit.environnement.
"""
import sys
from pathlib import Path

from grist_kit.environnement import main

if __name__ == "__main__":
    sys.exit(main(racine=Path(__file__).resolve().parent.parent))
