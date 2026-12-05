# Journal des modifications

## 0.3.2 - 2026-12-03

### Corrigé
- `apply-schema` crée une table dont toutes les colonnes sont des formules (déclenchées, par exemple `user.Email` et
  `user.Name`). Avant, la création partait sans aucune colonne et Grist la refusait (HTTP 400 « columns[0] is not an
  object ») ; le `--dry-run` ne le voyait pas. La première colonne part désormais avec la table, les autres formules
  suivent une à une comme avant. Le faux client des tests refuse lui aussi une table sans colonne.

## 0.3.1 - 2026-12-02

### Ajouté
- Formule déclenchée à chaque modification : `"declenchee": "modification"` sur une colonne du schéma (`recalcWhen` 2 de Grist).
  Grist la recalcule à la création puis à chaque modification manuelle de la ligne, par exemple `user.Email` et `NOW()` pour
  garder l'auteur et l'heure de la dernière modification. `True` reste le déclenchement à la création (`"creation"` équivalent).
  Un mode inconnu est refusé avant toute écriture (`apply-schema`, `maj-formules`).
- `maj-formules` réaligne le mode de déclenchement (`recalcWhen`) d'une colonne déjà présente.
- Moteur de formules en mémoire : `Base.avec(..., par="auteur@…")` calcule les formules déclenchées comme Grist (`user.Email`,
  `value`, valeur explicite conservée). Sans `par`, une table qui porte une colonne en mode `"modification"` lève une erreur.
- Skills `grist-schema` et `grist-acl` : trace de l'auteur et de l'heure, verrou des colonnes de trace par règle d'accès.

### Sécurité
- Gabarit : la règle de repli de `acl_rules.py` passe de `+R` à `+R-CUD`. Avec `+R` seul, C, U et D n'étaient tranchés
  par aucune règle et retombaient sur la règle par défaut de Grist : les éditeurs non propriétaires pouvaient créer,
  modifier et supprimer. Les projets déjà générés doivent corriger leur propre `acl_rules.py`.

### Corrigé
- Simulateur d'ACL (`grist_kit.testing.acl.permis`) : un droit qu'aucune règle ne tranche suit la règle par défaut de
  Grist (`DEFAULT_RULE_SET` de grist-core, `app/common/ACLRuleCollection.ts`) : tout pour `owners` et `editors`,
  lecture seule pour `viewers`, rien sinon. Avant, il était refusé, et les tests passaient à tort. **Attention** :
  des tests de projet qui comptaient sur ce refus (avec `acces="editors"`, la valeur par défaut) peuvent échouer en
  montant de version ; c'est le signe d'une règle de repli incomplète.

### Ajouté
- `grist_kit.testing.acl.droits_non_tranches(acl_rules)` : tables dont un droit (C, R, U, D) n'est tranché par aucune
  règle sans condition. Le gabarit teste qu'il est vide ; le skill et la commande `grist-acl` le demandent.

## Non publié

### Corrigé
- `grist-board.sh issue-create-ticket` : le ticket devient sous-issue de sa story et passe en `backlog` même quand
  les listes REST de GitHub ne montrent pas encore l'issue neuve. Avant, il se rabattait sans bruit sur
  « Parent: #n » et pouvait rester sans statut au tableau. L'id de l'issue est lu directement, et le statut
  s'écrit sur l'élément renvoyé par l'ajout au tableau.

## 0.3.0 - 2026-11-29

### Ajouté
- Outillage d'exploitation dans grist-kit, utilisable aussi hors gabarit :
  - `python -m grist_kit env auto|preprod|production [-- commande]` : document choisi par la branche (`next` =
    preprod, `main` = production), refus de `--doc`, d'un document partagé entre niveaux et d'une production sans
    `VERSION` publiée ; clé lue dans le Trousseau macOS (service `grist-api-key`), à défaut dans `.env` ; nom de
    l'application et variable historique de la production lus dans `.grist-driven.json` (`app`, `doc_id_herite`)
    ou passés en options (`--app`, `--var-heritee`). Jamais d'identifiant ni de clé affichés.
  - Sauvegarde `.grist` obligatoire avant toute écriture en production (en-tête SQLite vérifié, fichier 600,
    dossier `~/Developpeur/0_Grsit_sauvegardes/<app>/` ou `$GRIST_SAUVEGARDES`, purge à 90 jours) ;
    `python -m grist_kit sauvegarde` à la demande.
  - `python -m grist_kit verifier-hotes` : aucune ressource externe hors de l'instance Grist dans les widgets, sauf
    balise avec `integrity` + `crossorigin` ; `grist-plugin-api.js` toujours servi par l'instance.
  - `python -m grist_kit poser-sri` : épingle le DSFR 1.14.4 (table des empreintes embarquée) avec `integrity` +
    `crossorigin`.
- Gabarit : `.claude/settings.json` (lecture de `.env` et du Trousseau interdite), `docs/exploitation.md`.
- CI (projets et dépôt) : `verifier-hotes` et gitleaks sur tout l'historique, avec `pull-requests: read`.
- [Migration d'un projet qui avait recopié ces scripts](docs/migration-0.3.md).

### Changé
- `scripts/grist_env.py` du gabarit délègue au kit : il lit en plus la clé du Trousseau et sauvegarde avant
  d'écrire en production. Une commande lancée par lui exige désormais une clé. L'ancien script, déjà posé dans
  un projet, n'est pas touché.
- Widgets d'exemple : `grist-plugin-api.js` servi par l'instance DINUM, feuilles de style avec SRI.
- Le gabarit épingle grist-kit en `v0.3.0`.

### Corrigé
- Le client Grist ne journalise plus l'identifiant du document.

## 0.2.2 - 2026-11-22

### Corrigé
- Simulateur d'ACL (`grist_kit.testing.acl`) : une permission mixte comme `+R-CUD` est lue groupe par groupe
  (R accordé, C/U/D refusés) ; avant, C/U/D étaient accordés à tort. `+CR-UD`, `-CUD+R`, `all` et `none` suivent.

### Ajouté
- Droit de modifier la structure : règle spéciale Grist `SchemaEdit`. Déclarer la ressource
  `{"key": "schema", "tableId": "*SPECIAL", "colIds": "SchemaEdit"}` et des règles `+S` / `-S`
  (ex. `+S` si `user.Access == "owners"`, puis `-S` pour tous) ; `apply_acl` l'écrit comme toute règle (idempotent).
  `permis(base, regles, email, "*SPECIAL", "S", acces=...)` l'évalue ; sans règle, propriétaires et éditeurs
  peuvent, comme dans Grist.

## 0.2.1 - 2026-11-21

### Changé
- GitHub : tout passe par l'API REST (`gh api`), plus par GraphQL, dont le quota (partagé entre sessions) s'épuisait.
  `grist-board.sh` lit les issues et les éléments du tableau, écrit les statuts, crée et renomme les issues, pose
  les sous-issues et ajoute au tableau en REST ; les commandes `/grist-ship`, `/grist-release`, `/grist-plan` et
  `/grist-continue` utilisent des appels REST pour les PR et les issues ; `grist-init` crée le dépôt en REST.
- Seule exception, une fois par projet : `grist-init` crée le projet GitHub, y remplace les options du champ
  `Status` par les six statuts et le lie au dépôt, ce que l'API REST ne permet pas (GraphQL).
- Un test interdit `gh issue`, `gh pr`, `gh project item…` et GraphQL partout ailleurs ; le faux `gh` refuse ces appels.

## 0.2.0 - 2026-11-18

### Changé
- Installeur : deux identifiants de document à la place d'un seul, **preprod** (déployée depuis `next`) et
  **production** (déployée depuis `main`) : questions 6 et 7, drapeaux `--doc-id-preprod` et `--doc-id-production`,
  écrits dans `.env` (`GRIST_DOC_ID_PREPROD`, `GRIST_DOC_ID_PRODUCTION`). Vides acceptés (à renseigner plus tard) ;
  identiques refusés (code 2), comme un document de recette (`--doc-id`, sans question) égal à l'un d'eux.
- Le gabarit pose `scripts/grist_env.py` (et ses tests) : `python scripts/grist_env.py auto -- <commande>` choisit le
  document par la branche et refuse une mauvaise branche, un identifiant absent ou partagé, `--doc`, ou une production
  sans `VERSION` bumpée ni `CHANGELOG.md` à jour. `doctor` contrôle les deux niveaux ; `/grist-deploy` les utilise.
- Tableau GitHub : le champ **Status** créé par GitHub reçoit nos six statuts (`backlog` … `shipped`) ; plus de
  second champ « Statut ». Un projet existant qui a les deux champs garde son `.grist/config.json` tel quel.

## 0.1.2 - 2026-11-13

### Corrigé
- Profil `ui-kit` : `@gouvfr-lasuite/ui-components` épinglé à `1.5.0` (la `2.0.0` n'existe pas, `npm install` échouait).
- Profil `ui-kit` : `@types/node` ajouté et `import.meta.dirname` à la place de `__dirname` dans `vite.config.ts`
  (`npm run build` échouait au typage). Build vérifié : `exemple.html` de 180 Ko, 58 Ko en gzip.
- Le kit est installé depuis le tag `v0.1.2`.

## 0.1.1 - 2026-11-13

### Corrigé
- Installeur : le `.gitignore` du projet ignore aussi `.venv/`, `__pycache__/`, `.pytest_cache/` et `node_modules/`
  (avant, seul `.env` l'était : un `git add -A` emportait le venv).
- Le kit est installé depuis le tag `v0.1.1`.

## 0.1.0 - 2026-11-13

Première version publique.

### Installeur
- `install.sh` : `init`, `update`, `doctor`, `uninstall` ; questionnaire en huit questions (lu sur le terminal même en
  `curl … | bash`), drapeaux équivalents, `--yes`, `--dry-run`. Design system obligatoire, sans défaut.
- Amorçage `curl … | bash` : le script seul télécharge l'archive du dépôt (`GRIST_DRIVEN_URL` pour une autre source).
- Secrets : `.env` ignoré par git avant d'être écrit, droits 600 ; `.mcp.json` n'utilise que des variables d'environnement.
- MCP Grist : `mcp-server-grist` installé isolé, jamais sans accord ; `grist-coder` sur demande.
- Flux git `main`/`next`, tableau GitHub, hooks git, workflow CI du projet.

### grist-kit
- Client Grist, `apply-schema`, `maj-formules`, `apply-acl`, `amorcer`, `creer-page`, `deployer`, `inliner`, `versions` ;
  idempotents, `--dry-run`, `--doc`. Faux Grist et simulateur d'ACL pour tester sans réseau.
- Erreurs d'API lisibles (403 du pare-feu, 413 d'un bundle trop gros).
- Deux profils de widgets : DSFR (HTML d'un seul fichier) et La Suite ui-kit (React + Vite).

### Contenu
- Commandes `grist-*` (pipeline complet, `grist-continue` pour reprendre un projet existant), 12 skills, 4 agents,
  gabarits de documents, hooks.
- Tests : kit, contenu, gabarit généré, installeur (binaires factices), parcours de bout en bout ; CI sans secret.

### MCP Grist : version épinglée

- Version épinglée : `mcp-server-grist==0.2.2` (`MCP_SERVER_GRIST_VERSION` dans `src/lib/mcp.sh`),
  la plus récente publiée au 12 nov. 2026 (0.1.0, 0.1.1, 0.2.0, 0.2.1, 0.2.2 existent).
- Vérifié sur la roue 0.2.2 (téléchargée dans un répertoire temporaire, rien d'installé), point d'entrée
  `mcp-server-grist = mcp_server_grist:main`, Python ≥ 3.10 : le client lit `GRIST_API_KEY` (obligatoire)
  et `GRIST_API_HOST` (repli de `GRIST_API_URL`, qui est prioritaire si elle est définie ; défaut
  `https://docs.getgrist.com/api`). Le modèle `.mcp.json` (`${GRIST_API_KEY}`, `${GRIST_API_HOST}`) convient.
- Attention : si `GRIST_API_URL` est définie dans l'environnement, elle l'emporte sur `GRIST_API_HOST`.
