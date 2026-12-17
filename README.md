# bujo — Bibliothèque Python de Bullet Journal

`bujo` est une bibliothèque Python réutilisable qui implémente la méthode du
**Bullet Journal** : tâches, événements et notes organisés en logs quotidiens,
avec gestion du cycle de vie des tâches, exceptions dédiées et journalisation.

Projet réalisé à CY Tech par **Rayene**, **Radouane** et **Talal**.

## Prérequis

- **Python 3.10 ou plus récent** (le code utilise la syntaxe `X | None`).
- `git`.
- **Anaconda** (ou Miniconda), recommandé ; à défaut, le module `venv` de Python.

## Installation

### 1. Cloner le dépôt

```bash
git clone https://github.com/crayfr/bullet_project-.git
cd bullet_project-
```

### 2. Créer et activer un environnement virtuel

**Avec conda (recommandé)** :

```bash
conda create -n bujo python=3.12
conda activate bujo
```

**Alternative avec venv** :

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
```

### 3. Installer les dépendances

Dans l'environnement activé (conda ou venv) :

```bash
pip install -r requirements.txt
```

## Utilisation

```python
from datetime import date, time

from bujo.exceptions import EntryNotFoundError
from bujo.journal import BulletJournal
from bujo.logging_config import setup_logging

# Active l'écriture de logs/debug.log et logs/errors.log
setup_logging()

journal = BulletJournal()

# Ajouter des entrées dans le log du jour
task = journal.add_task("Réviser Python", "Chapitre sur la POO")
journal.add_event("Partiel", date(2026, 12, 15), event_time=time(9, 0))
journal.add_note("Idée", "Ajouter une CLI")

# Lister les tâches en cours
print([t.name for t in journal.pending_tasks()])   # ['Réviser Python']

# Terminer une tâche par son identifiant
journal.complete_task(task.id)
print(task.status)                                 # TaskStatus.DONE

# Supprimer une entrée par son identifiant
journal.delete_entry(task.id)

# Les erreurs lèvent des exceptions dédiées
try:
    journal.delete_entry("id-inexistant")
except EntryNotFoundError as error:
    print(error)
```

## Démonstration

Le script `demo.py` déroule une semaine réaliste : Daily, Monthly et Future
Logs, migrations, planification, collections, recherche, export Markdown,
sauvegarde puis rechargement JSON. Il fait aussi quelques erreurs exprès pour
montrer leur gestion.

```bash
python demo.py
```

Il produit les fichiers de log livrés avec le projet :

- `logs/debug.log` : toutes les actions (niveaux DEBUG à ERROR) ;
- `logs/errors.log` : uniquement les erreurs (ERROR et CRITICAL).

Les deux fichiers sont vidés au début de chaque exécution. Le journal JSON et
l'export Markdown sont écrits dans `demo_output/`, ignoré par git.

## Sauvegarde et rechargement (JSON)

Le journal se sauvegarde dans un fichier **JSON** lisible (jamais avec
`pickle`) :

```python
from bujo.exceptions import PersistenceError
from bujo.persistence import JsonStorage

storage = JsonStorage("data/journal.json")
storage.save(journal)          # écriture atomique, fichier en lecture privée (600)

journal = storage.load()       # logs et collections restaurés à l'identique

try:
    JsonStorage("corrompu.json").load()
except PersistenceError as error:
    print(error)               # fichier absent, JSON invalide ou falsifié
```

Garanties de sécurité :

- **validation stricte au chargement** : format et version du fichier, champs
  obligatoires, aucun champ inconnu, types, dates ISO, statuts et signifiants
  connus, IDs uniques ; toute anomalie lève `PersistenceError` en indiquant
  l'emplacement exact (ex. `daily_logs[1].entries[0].status`) ;
- **JSON strict** : `NaN`/`Infinity` et clés dupliquées refusés ;
- **écriture atomique** (fichier temporaire puis `os.replace`) : un plantage
  pendant la sauvegarde ne corrompt jamais le fichier précédent ;
- fichier limité à 10 Mio, encodé en UTF-8, extension `.json` obligatoire.

Contenu du fichier : les **Daily Logs** (`daily_logs`), les **Monthly Logs**
(`monthly_logs`) et le **Future Log** (`future_log`, `null` s'il n'a jamais été
ouvert) avec toutes leurs entrées, puis les **collections** (`collections`), qui
ne stockent que les identifiants de leurs entrées (`entry_ids`). L'index n'est
pas enregistré : il est reconstruit au chargement.

Le fichier porte un numéro de version (`version: 4`). Les sauvegardes plus
anciennes restent lisibles (version 1 : sans Monthly Logs ; version 2 : sans
collections ; version 3 : sans Future Log) et passent en version 4 à la
sauvegarde suivante.

## Rapid Logging

| Symbole | Signification |
| :---: | :--- |
| `•` | Tâche à faire |
| `×` | Tâche terminée |
| `>` | Tâche migrée |
| `<` | Tâche planifiée (Future Log) |
| ~~tâche~~ | Tâche abandonnée |
| `○` | Événement |
| `–` | Note |
| `*` | Signifiant : priorité |
| `!` | Signifiant : idée |

## Qualité du code

Toutes les commandes se lancent à la racine du projet, environnement activé.

```bash
ruff check .          # PEP 8 (règles E, W, F) + présence des docstrings (règles D)
pytest                # tests unitaires
```

La configuration de ces outils se trouve dans `pyproject.toml`.

## Documentation

La documentation est générée par **Sphinx** à partir des docstrings du code :

```bash
sphinx-build -b html docs docs/_build/html
open docs/_build/html/index.html     # Linux : xdg-open
```

## Intégration continue

À chaque `push` et à chaque Pull Request, GitHub Actions
(`.github/workflows/ci.yml`) vérifie automatiquement :

1. le respect de PEP 8 et la présence des docstrings (`ruff check .`) ;
2. le passage de tous les tests (`pytest`) ;
3. la génération sans avertissement de la documentation (`sphinx-build -W`).

Une Pull Request ne doit être fusionnée que si la CI est verte.

## Organisation du dépôt

```text
bujo/          code source de la bibliothèque
tests/         tests unitaires pytest
docs/          documentation Sphinx
logs/          fichiers de logs (debug.log, errors.log)
```

La répartition des tâches de l'équipe est décrite dans
[REPARTITION_TACHES.md](REPARTITION_TACHES.md).
