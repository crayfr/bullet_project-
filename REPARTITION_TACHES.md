# Répartition des tâches — Projet Bibliothèque Python de Bullet Journal

Ce document organise le travail de l'équipe (**Rayene**, **Radouane** et **Talal**) d'après le cahier des charges CY Tech ([Projet_Création_d_une_bibliothèque_Python_de_Bullet_Journal.pdf](Projet_Cre%CC%81ation_d_une_bibliothe%CC%80que_Python_de_Bullet_Journal.pdf)).

---

## 1. Informations générales du projet

| Élément | Détail |
| :--- | :--- |
| **Projet** | Bibliothèque Python réutilisable de Bullet Journal (`bujo`) |
| **Équipe (3 personnes)** | **Rayene**, **Radouane**, **Talal** |
| **Charge estimée** | 20 à 30 heures au total (~8 à 10 h par personne) |
| **Date limite interne** | **15 décembre 2026 à minuit** *(le PDF mentionne le 16 décembre en p. 1 et « au plus tard le 15 décembre à minuit » en p. 5 — on vise le 15 par sécurité)* |
| **Livraison** | Dépôt GitHub **public**, lien à envoyer à `yannick.letort@gmail.com` |
| **Stratégie** | **Un Niveau 1 propre, testé et documenté vaut mieux qu'un Niveau 3 inachevé.** Progression par itérations : Niveau 1 → Niveau 2 → Niveau 3 → Bonus. |

### Critères d'évaluation clés
- Qualité du code : architecture POO (encapsulation, héritage, polymorphisme), structures de données adaptées, **PEP 8**, **type hinting**, exceptions personnalisées.
- Qualité logicielle : tests unitaires approfondis avec `pytest` (objectif **> 90 %** de couverture avec `coverage.py` au Niveau 3), journalisation (`logging` : fichier `debug` + fichier `ERROR`/`CRITICAL`).
- Documentation : docstrings complètes (vérifiées par la CI), commentaires sur la logique complexe, `README.md` clair, documentation générée avec **Sphinx**.
- Industrialisation : workflow Git propre (commits explicites, branches, Pull Requests), pipeline **CI GitHub Actions** (PEP 8 + docstrings + `pytest`) et **Bonus CD PyPI**.
- Maîtrise individuelle : chaque membre doit comprendre et pouvoir expliquer son code.

---

## 2. Vocabulaire commun & Architecture cible

### 2.1. Symboles du Rapid Logging (référence commune)

| Symbole | Signification |
| :---: | :--- |
| `•` | Tâche à faire |
| `×` | Tâche terminée |
| `>` | Tâche migrée (reportée à un autre jour ou mois) |
| `<` | Tâche planifiée dans le Future Log |
| ~~tâche~~ | Tâche abandonnée, devenue sans objet |
| `○` | Événement |
| `–` | Note |
| `*` | Signifiant : priorité |
| `!` | Signifiant : idée, inspiration |

### 2.2. Attributs minimaux d'une entrée & cycle de vie
- **Toute entrée (`Entry`)** : identifiant unique (ex. UUID — la recherche par nom reste secondaire), `name`, `description`, `created_at` (date de création), `log_date` (date du log de rattachement), `signifiers` (Niveau 2), et optionnellement une catégorie ou collection de rattachement.
- **Tâche (`Task`)** : états `TODO` (à faire), `DONE` (terminée), `MIGRATED` (migrée), `SCHEDULED` (planifiée), `CANCELLED` (abandonnée). Toute transition interdite (ex. terminer une tâche abandonnée, migrer une note) lève une exception personnalisée.
- **Événement (`Event`)** : date de l'événement et heure optionnelle.
- **Note (`Note`)** : entrée libre non migrable en tant que tâche.

### 2.3. Arborescence recommandée & propriétaire principal

Pour minimiser les conflits de fusion Git, chaque fichier/module a un **propriétaire principal** :

```text
bullet_project-/
├── .github/
│   └── workflows/
│       ├── ci.yml                  # [Talal] CI : PEP 8 + docstrings + pytest (+ coverage)
│       └── publish.yml             # [Talal] Bonus CD : build & déploiement PyPI sur tags
├── bujo/
│   ├── __init__.py                 # [Commun / Talal] Exports publics de la bibliothèque
│   ├── exceptions.py               # [Rayene] Exceptions personnalisées
│   ├── logging_config.py           # [Radouane] Configuration logging (debug.log + errors.log)
│   ├── models/
│   │   ├── __init__.py             # [Rayene]
│   │   ├── entry.py                # [Rayene] Classe abstraite Entry + Signifier
│   │   ├── task.py                 # [Rayene] Task + TaskStatus + règles de transition
│   │   ├── event.py                # [Rayene] Event (date + heure optionnelle)
│   │   ├── note.py                 # [Rayene] Note
│   │   ├── collection.py           # [Rayene] Collection personnalisée (Niveau 3)
│   │   └── index.py                # [Rayene] Index du journal (Niveau 3)
│   ├── logs/
│   │   ├── __init__.py             # [Radouane]
│   │   ├── daily_log.py            # [Radouane] DailyLog (Niveau 1 & 2)
│   │   ├── monthly_log.py          # [Radouane] MonthlyLog (Niveau 2)
│   │   ├── future_log.py           # [Radouane] FutureLog (Niveau 3)
│   │   └── migration.py            # [Radouane] Logique de migration jour/mois (Niveau 2)
│   ├── journal.py                  # [Radouane] Façade principale BulletJournal
│   ├── display.py                  # [Radouane] Affichage Rapid Logging (Niveau 1 & 2)
│   ├── export.py                   # [Radouane] Export Markdown d'un log/mois (Niveau 3)
│   ├── search.py                   # [Rayene] Recherche multi-critères (Niveau 3)
│   └── persistence/
│       ├── __init__.py             # [Talal]
│       └── json_storage.py         # [Talal] Sauvegarde/rechargement JSON sécurisé (Niveau 3)
├── tests/
│   ├── test_models.py              # [Rayene] Tests Entry, Task, Event, Note, exceptions, transitions
│   ├── test_collections_search.py  # [Rayene] Tests Index, Collection, recherche
│   ├── test_logs_migration.py      # [Radouane] Tests Journal, Daily/Monthly/FutureLog, migration
│   ├── test_display_export.py      # [Radouane] Tests Rapid Logging et export Markdown
│   ├── test_persistence.py         # [Talal] Tests JSON (cas valides, erreurs, sécurité)
│   └── test_integration.py         # [Talal] Scénarios de bout en bout + vérification logs
├── docs/                           # [Talal] Configuration et sources Sphinx
├── logs/                           # [Radouane / Talal] Exemples debug.log et errors.log pour livraison
├── requirements.txt                # [Talal] Dépendances (Anaconda / pip)
├── pyproject.toml                  # [Talal] Config linters/pytest + Bonus packaging PyPI
├── README.md                       # [Talal + relecture équipe] Guide complet d'installation & usage
└── REPARTITION_TACHES.md           # Ce document
```

---

## 3. Fiches de tâches par membre

> **Exigences transverses obligatoires pour chacun (Rayene, Radouane et Talal)** :
> - Respect strict de **PEP 8** et présence du **type hinting** sur toutes les fonctions, méthodes et attributs.
> - **Docstrings** complètes sur tous les modules, classes, fonctions et méthodes (vérifiées par la CI) + commentaires sur la logique complexe.
> - **Tests unitaires `pytest`** pour chacun de ses propres modules (y compris cas limites et cas d'erreur), avec objectif **> 90 %** de couverture au Niveau 3.
> - Travail sur **branches dédiées** + ouverture de **Pull Requests** relues par au moins un coéquipier avant fusion sur `main`.

---

### Pôle A — Rayene : Modèle métier, Exceptions, Collections & Recherche

**Responsabilité** : Concevoir et garantir la fiabilité du cœur objet (héritage, encapsulation, identifiants uniques, transitions d'état), les collections/index et le moteur de recherche.

#### Phase 0 — Cadrage & Interfaces
- [ ] Lire les ressources sur le Bullet Journal (Thibierge, Clairefontaine) et valider le diagramme de classes avec Radouane et Talal.
- [ ] Définir les signatures publiques de `Entry`, `Task`, `Event`, `Note` et des exceptions pour débloquer rapidement le Pôle B.

#### Niveau 1 — Socle (obligatoire)
- [ ] Créer `bujo/exceptions.py` avec les exceptions métier dédiées :
  - `BujoError` (classe mère),
  - `EntryNotFoundError`,
  - `EmptyNameError`,
  - `InvalidDateError`,
  - `InvalidStateTransitionError` (ex. terminer une tâche abandonnée, migrer une note),
  - `InvalidSignifierError` / `PersistenceError` (en lien avec Talal).
- [ ] Implémenter `bujo/models/entry.py` : classe abstraite `Entry` (`abc.ABC`) avec identifiant unique (`uuid4`), `name` (non vide), `description`, `created_at`, `log_date`, catégorie/collection optionnelle, encapsulation (`@property` + validation).
- [ ] Implémenter `bujo/models/task.py` : `TaskStatus` (`Enum`) et classe `Task(Entry)` gérant tout le cycle de vie (`TODO`, `DONE`, `MIGRATED`, `SCHEDULED`, `CANCELLED`) et la table des transitions autorisées/interdites.
- [ ] Implémenter `bujo/models/event.py` (`Event(Entry)` avec `event_date` et `event_time` optionnelle) et `bujo/models/note.py` (`Note(Entry)`).
- [ ] Écrire `tests/test_models.py` : création, unicité des IDs, validations (nom vide, dates invalides), toutes les transitions d'état valides et interdites.

#### Niveau 2 — Méthode Bullet Journal (attendu)
- [ ] Ajouter la gestion des **signifiants** (`Signifier` : `PRIORITY` `*`, `IDEA` `!`) sur les entrées (ajout, retrait, validation, absence de doublon).
- [ ] Compléter `tests/test_models.py` pour couvrir les signifiants et les comportements polymorphiques.

#### Niveau 3 — Aller plus loin (valorisé)
- [ ] Implémenter `bujo/models/collection.py` : pages thématiques libres (liste de lecture, projet, courses…) permettant d'ajouter, retirer et lister des entrées.
- [ ] Implémenter `bujo/models/index.py` : table des matières référençant chaque log (Daily, Monthly, Future) et chaque collection.
- [ ] Implémenter `bujo/search.py` : recherche d'entrées par type (`Task`/`Event`/`Note`), par état, par signifiant, par période (`start_date`..`end_date`) et par mot-clé (nom/description), combinables.
- [ ] Écrire `tests/test_collections_search.py` et atteindre **> 90 %** de couverture sur `models/`, `exceptions.py` et `search.py`.

#### Bonus & Finalisation
- [ ] Relire les Pull Requests de Radouane et Talal.
- [ ] Participer au bonus CLI (`argparse`) si les Niveaux 1 à 3 sont terminés et stables.

---

### Pôle B — Radouane : Organisation du Journal, Logs, Migration & Affichage

**Responsabilité** : Orchestrer le journal au quotidien (Daily, Monthly, Future Logs), le mécanisme central de migration, l'affichage Rapid Logging, l'export Markdown et la journalisation (`logging`).

#### Phase 0 — Cadrage & Logging
- [ ] Lire les ressources sur le Bullet Journal et valider l'API publique de `BulletJournal` avec Rayene et Talal.
- [ ] Implémenter `bujo/logging_config.py` avec le module standard `logging` :
  - un gestionnaire vers un fichier de **debug** (`logs/debug.log`, niveau `DEBUG`) retraçant toutes les actions utilisateur et événements importants ;
  - un gestionnaire dédié aux **erreurs** (`logs/errors.log`, niveaux `ERROR` et `CRITICAL`).

#### Niveau 1 — Socle (obligatoire)
- [ ] Implémenter `bujo/logs/daily_log.py` (`DailyLog`) : stockage des entrées d'une journée par identifiant unique (et recherche secondaire par nom).
- [ ] Implémenter `bujo/journal.py` (`BulletJournal`) permettant de :
  - ajouter une tâche (nom + description au minimum), un événement ou une note dans le journal du jour ;
  - marquer une tâche comme terminée (par ID) ;
  - supprimer une entrée (par ID, avec `EntryNotFoundError` si absente) ;
  - récupérer / afficher la liste des tâches en cours.
- [ ] Journaliser toutes les opérations clés et erreurs via `logging_config.py`.
- [ ] Écrire les tests unitaires Niveau 1 dans `tests/test_logs_migration.py`.

#### Niveau 2 — Méthode Bullet Journal (attendu)
- [ ] Implémenter `bujo/logs/monthly_log.py` (`MonthlyLog`) : calendrier du mois et liste des tâches du mois.
- [ ] Implémenter `bujo/logs/migration.py` (et méthodes sur `BulletJournal`) :
  - migrer une ou plusieurs tâches non terminées d'un jour vers un autre (`DailyLog → DailyLog`) ou d'un mois vers le suivant (`MonthlyLog → MonthlyLog`) ;
  - marquer la tâche source comme `MIGRATED` (`>`) et créer une nouvelle entrée liée (avec nouvel identifiant unique) dans le log cible ;
  - empêcher la migration d'une tâche déjà terminée/abandonnée ou d'une note/événement (`InvalidStateTransitionError`).
- [ ] Implémenter `bujo/display.py` : formatage et affichage d'un log avec tous les symboles du rapid logging (`•`, `×`, `>`, `<`, ~~tâche~~, `○`, `–`, `*`, `!`).
- [ ] Compléter `tests/test_logs_migration.py` (en particulier tous les cas limites et erreurs de migration) et créer `tests/test_display_export.py`.

#### Niveau 3 — Aller plus loin (valorisé)
- [ ] Implémenter `bujo/logs/future_log.py` (`FutureLog`) et la planification de tâches sur les mois à venir (passage de la tâche source à `SCHEDULED` `<`).
- [ ] Implémenter `bujo/export.py` : export propre d'un `DailyLog` ou d'un `MonthlyLog` au format **Markdown** (`.md`).
- [ ] Compléter `tests/test_logs_migration.py` et `tests/test_display_export.py` pour atteindre **> 90 %** de couverture sur `logs/`, `journal.py`, `display.py`, `export.py` et `logging_config.py`.

#### Bonus & Finalisation
- [ ] Générer des fichiers `logs/debug.log` et `logs/errors.log` propres (via un script de scénario réel) pour la livraison.
- [ ] Relire les Pull Requests de Rayene et Talal ; appui éventuel sur la CLI `argparse`.

---

### Pôle C — Talal : Persistance JSON, CI/CD, Qualité, Documentation & Packaging

**Responsabilité** : Mettre en place la chaîne d'outillage dès le jour 1 (environnement, CI GitHub Actions, Sphinx, tests d'intégration, couverture), développer la persistance JSON sécurisée et piloter la partie Bonus (packaging PyPI + CD).

#### Phase 0 — Socle technique, CI & Documentation (priorité immédiate)
- [ ] Lire les ressources sur le Bullet Journal et valider l'architecture avec Rayene et Radouane.
- [ ] Initialiser la structure du dépôt : `.gitignore`, environnement Anaconda (`environment.yml` optionnel) et `requirements.txt` (incluant `pytest`, `pytest-cov`, `flake8`/`ruff`, `pydocstyle`, `sphinx`).
- [ ] Configurer le pipeline **CI GitHub Actions** (`.github/workflows/ci.yml`), exécuté à **chaque push** (et PR), qui vérifie :
  1. le respect de **PEP 8** (ex. `flake8` ou `ruff check`) ;
  2. la **présence des docstrings** sur tous les modules, classes, fonctions et méthodes (ex. `pydocstyle` ou `ruff` règles `D`) ;
  3. l'exécution de tous les **tests unitaires** avec `pytest`.
- [ ] Initialiser la documentation **Sphinx** dans `docs/` (`conf.py`, `index.rst`, autodoc des modules) et rédiger la première version du `README.md` (installation, environnement, exécution des tests, exemples d'utilisation).

#### Niveau 1 — Intégration & Qualité
- [ ] Créer `tests/test_integration.py` : scénarios complets de bout en bout Niveau 1 (création d'entrées, cycle de vie, gestion d'erreurs, vérification que `debug.log` et `errors.log` sont bien écrits).
- [ ] Vérifier que la CI passe au vert sur `main` et générer la documentation Sphinx v1.

#### Niveau 2 — Tests transverses, Couverture & Base de persistance
- [ ] Étendre `tests/test_integration.py` aux scénarios Niveau 2 (Daily/Monthly Logs, migration, signifiants, affichage Rapid Logging).
- [ ] Intégrer la mesure de couverture (`coverage.py` / `pytest-cov`) localement et dans la CI.
- [ ] Démarrer `bujo/persistence/json_storage.py` (sérialisation/désérialisation des modèles de base et des Daily/Monthly Logs).
- [ ] Mettre à jour la documentation Sphinx et le `README.md` avec l'API Niveau 2.

#### Niveau 3 — Persistance JSON sécurisée & Seuil de couverture > 90 %
- [ ] Finaliser `bujo/persistence/json_storage.py` :
  - sauvegarde et rechargement complet du journal (`DailyLog`, `MonthlyLog`, `FutureLog`, `Collection`, `Index`, signifiants, états, IDs uniques) au format **JSON** uniquement (**interdiction stricte de `pickle`**) ;
  - validation stricte des données au chargement (schéma, types, dates, champs obligatoires) avec levée d'exceptions propres en cas de fichier corrompu ou falsifié ;
  - gestion sécurisée des fichiers (encodage UTF-8, écriture atomique / vérification de chemin, permissions restreintes si pertinent).
- [ ] Écrire `tests/test_persistence.py` (aller-retour complet save/load, JSON malformé, champs manquants, types invalides, fichier introuvable).
- [ ] Activer la vérification de couverture **> 90 %** (`--cov-fail-under=90`) dans la CI GitHub Actions et coordonner avec Rayene et Radouane pour combler les éventuelles zones non couvertes.

#### Partie Bonus — Packaging, PyPI & Pipeline CD
- [ ] Configurer le packaging Python dans `pyproject.toml` (setuptools ou Poetry) avec toutes les métadonnées et dépendances.
- [ ] Tester le build (`python -m build` ou `poetry build`) et l'installation du package dans un **environnement virtuel vierge**.
- [ ] Tester la publication sur **TestPyPI**, puis publier sur **PyPI** (`twine` ou `poetry publish`).
- [ ] Configurer `.github/workflows/publish.yml` pour automatiser le déploiement sur PyPI à partir des **tags de version** (`v*.*.*`), en utilisant un jeton stocké exclusivement dans les **GitHub Secrets** (jamais dans le dépôt).
- [ ] Documenter dans `README.md` la procédure complète de versioning et de déclenchement du pipeline CD.

---

## 4. Rétroplanning par jalons (27 nov → 15 déc 2026)

| Jalon | Période | Objectif clé | Rayene | Radouane | Talal | Tag Git |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **Jalon 0** | 27 – 29 nov | Cadrage BuJo, accord API & socle technique | Lecture + `exceptions.py` + base `Entry`/`Task` | Lecture + `logging_config.py` + squelette `Journal` | Squelette repo, `requirements.txt`, CI GitHub, Sphinx, `README.md` | — |
| **Jalon 1** | 30 nov – 4 déc | **Niveau 1 complet, testé et documenté** | `Entry`, `Task` (cycle de vie), `Event`, `Note` + tests | `DailyLog`, `BulletJournal` CRUD, logs + tests | Tests d'intégration N1, Sphinx v1, CI verte | `v0.1.0` |
| **Jalon 2** | 5 – 8 déc | **Niveau 2 : méthode Bullet Journal** | Signifiants (`*`, `!`) + tests | `MonthlyLog`, migration jour/mois, affichage Rapid Logging + tests | Tests intégration N2, début JSON, `pytest-cov`, Sphinx v2 | `v0.2.0` |
| **Jalon 3** | 9 – 12 déc | **Niveau 3 complet + couverture > 90 %** | `Index`, `Collection`, `search.py` + tests (> 90 %) | `FutureLog`, export Markdown + tests (> 90 %) | Persistance JSON sécurisée complète + tests, CI > 90 % | `v0.3.0` |
| **Jalon 4** | 13 – 15 déc | **Bonus PyPI/CD, polish & livraison** | Relecture finale, vérification code & oral (opt. CLI) | Logs finaux (`debug`/`errors`), relecture finale (opt. CLI) | Packaging, TestPyPI → PyPI, CD sur tags, doc finale | `v1.0.0` |

> **Point de contrôle obligatoire le 4 décembre** : ne pas démarrer le Niveau 2 tant que le Niveau 1 n'est pas 100 % fonctionnel, testé et vert dans la CI. Même règle le 8 décembre avant d'attaquer le Niveau 3.

---

## 5. Workflow Git & Règles d'équipe

1. **Protection de `main`** : aucun développement direct sur `main`. Toute fonctionnalité passe par une branche dédiée et une Pull Request.
2. **Convention de nommage des branches** :
   - `feature/<prenom>-<sujet>` (ex. `feature/rayene-task-lifecycle`, `feature/radouane-migration`, `feature/talal-json-storage`)
   - `fix/<prenom>-<sujet>` pour les corrections de bugs
   - `docs/<prenom>-<sujet>` pour la documentation
3. **Messages de commit explicites** : préfixe clair + résumé concis (ex. `feat(models): add Task state transitions and validation`, `test(migration): cover invalid note migration`, `ci: add flake8 and pydocstyle checks`).
4. **Pull Requests & Revues croisées** :
   - La CI (PEP 8 + docstrings + `pytest`) doit être **verte** avant tout merge.
   - Chaque PR est relue et approuvée par **au moins 1 autre membre** de l'équipe.
5. **Règles de sécurité** :
   - **Jamais de `pickle`** pour la persistance (utiliser uniquement JSON avec validation des données).
   - **Jamais de secrets/jetons** (PyPI ou autres) commités dans le dépôt : utiliser exclusivement **GitHub Secrets**.
   - Valider systématiquement les entrées utilisateur (noms vides, dates invalides, transitions interdites).

---

## 6. Checklist finale avant livraison (15 décembre 2026, minuit)

- [ ] Le dépôt GitHub est **public**.
- [ ] Le code source Python est propre, structuré en packages/modules, typé et conforme **PEP 8**.
- [ ] Tous les modules, classes, fonctions et méthodes possèdent des **docstrings**.
- [ ] Le fichier `requirements.txt` permet d'installer toutes les dépendances sans erreur dans un environnement vierge.
- [ ] Le `README.md` explique clairement comment installer, exécuter, tester et utiliser la bibliothèque (et comment déclencher le pipeline CD si bonus réalisé).
- [ ] La documentation **Sphinx** est présente et générable sans erreur.
- [ ] Les fichiers de logs (**debug** et **ERROR/CRITICAL**) sont présents dans le dépôt et cohérents.
- [ ] Tous les tests `pytest` passent et la couverture dépasse **90 %** (Niveau 3).
- [ ] Le pipeline **CI GitHub Actions** est vert sur le dernier commit de `main` (et le pipeline **CD** est validé sur un tag de version si bonus réalisé).
- [ ] Le lien du dépôt GitHub a été envoyé par e-mail à **`yannick.letort@gmail.com`**.
