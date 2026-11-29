# Passer un projet à grist-kit 0.3.0

Pour un projet qui a recopié l'outillage d'exploitation (`scripts/grist_env.py`, `scripts/sauvegarde.py`,
`scripts/verifier_hotes.py`, un `poser_sri.py` et sa table DSFR) : le remplacer par la dépendance épinglée.

## Compatibilité

- Les modules existants de grist-kit (`apply_schema`, `apply_acl`, `deployer`, `testing`…) ne changent pas : un
  projet épinglé en 0.2.x peut passer en 0.3.0 sans rien modifier.
- Le `scripts/grist_env.py` posé par le gabarit 0.2.x reste fonctionnel ; le gabarit ne l'écrase jamais. Le nouveau
  ne fait que déléguer à `grist_kit.environnement`.
- Différences de comportement de `env` par rapport au `scripts/grist_env.py` du gabarit 0.2.x :
  - une commande lancée par `env` exige une clé (Trousseau ou `GRIST_API_KEY`), qu'il passe à la commande ;
  - en production, toute commande sans `--dry-run` ni `--check` déclenche d'abord une sauvegarde `.grist`
    (réseau requis) ; si elle échoue, la commande n'est pas lancée ;
  - les variables `GRIST_*` de l'environnement priment sur `.env` (avant : seules les `GRIST_DOC_ID*`).
- Le client ne journalise plus l'identifiant du document.

## Étapes

1. Épingler le kit dans `requirements.txt` (tag posé après fusion) :

   ```
   grist-kit @ git+https://github.com/BarthGve/grist-driven.git@v0.3.0#subdirectory=packages/grist-kit
   ```

2. Déclarer les constantes du projet dans `.grist-driven.json` (ou les passer en options à chaque appel) :

   ```json
   {"app": "<nom du dossier de sauvegarde>", "doc_id_herite": "<ancienne variable de la production, facultatif>"}
   ```

   Un projet qui n'utilise pas les autres commandes du kit peut s'en tenir à ces deux clés ; `apply-schema` et les
   autres exigent en plus `package` et `design_system`. Sans fichier : `env --app <nom> --var-heritee <VAR>`.

3. Remplacer les scripts recopiés :

   | Avant | Après |
   |---|---|
   | `python3 scripts/grist_env.py auto -- <cmd>` | `python -m grist_kit env auto -- <cmd>` |
   | `python3 scripts/sauvegarde.py` (lancé par `grist_env`) | `python -m grist_kit sauvegarde` |
   | `python3 scripts/verifier_hotes.py` | `python -m grist_kit verifier-hotes` |
   | `python3 poser_sri.py <table> <fichiers>` | `python -m grist_kit poser-sri <fichiers>` |

   Pour garder `scripts/grist_env.py` (documentation, habitudes), le réduire à l'appel du kit :

   ```python
   import sys
   from pathlib import Path
   from grist_kit.environnement import main
   sys.exit(main(racine=Path(__file__).resolve().parent.parent, argv=["--app", "<app>"] + sys.argv[1:]))
   ```

4. Supprimer les copies (`scripts/sauvegarde.py`, `scripts/verifier_hotes.py`, `poser_sri.py`, la table DSFR) et
   leurs tests : `tests/test_outillage.py` est couvert par les tests du kit. Garder les tests propres au projet.

5. CI : reprendre `src/ci/ci.yml` du dépôt grist-driven ou, au minimum, remplacer l'étape `verifier_hotes` par
   `python -m grist_kit verifier-hotes` et donner `pull-requests: read` au job gitleaks.

6. Vérifier : `python -m pytest -q`, `python -m grist_kit verifier-hotes`, puis
   `python -m grist_kit env auto` sur `next` (ne lance rien, affiche le niveau).
