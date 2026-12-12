# Modèle Objet & Contrats d'Interface — Bibliothèque `bujo`

Ce document fige le vocabulaire et les contrats techniques du **Pôle A (Rayene)** à l'issue de la **Phase 0**, afin de permettre aux **Pôles B (Radouane)** et **C (Talal)** de développer en parallèle sans conflit d'interface.

---

## 1. Principes métier retenus (Bullet Journal)

1. **Trois types d'entrées polymorphiques** héritant de la classe abstraite `Entry` :
   - `Task` : action à accomplir, dotée d'un cycle de vie (`TaskStatus`).
   - `Event` : événement daté (`event_date: date` et `event_time: time | None`), symbole `○`.
   - `Note` : note ou observation libre, symbole `–`.
2. **Identifiant unique (`id: str`)** : généré automatiquement via `str(uuid.uuid4())` (ou fourni au rechargement JSON). Deux entrées pouvant porter le même `name` (notamment après migration), toutes les opérations fiables de suppression, complétion et migration ciblent `entry.id`.
3. **Migration traçable** : migrer une tâche `TODO` d'un log source vers un log cible passe la tâche source à `TaskStatus.MIGRATED` (`>`) et crée une **nouvelle** instance `Task` (`TODO`, nouvel `id`) dans le log cible.
4. **Signifiants orthogonaux (`Signifier`)** : toute entrée peut porter zéro, un ou plusieurs signifiants (`*` pour priorité, `!` pour idée/inspiration).

---

## 2. Symboles du Rapid Logging

| Élément / État | Enum / Classe | Symbole (`entry.symbol`) | Rendu texte |
| :--- | :--- | :---: | :--- |
| Tâche à faire | `TaskStatus.TODO` | `•` | `• Acheter du pain` |
| Tâche terminée | `TaskStatus.DONE` | `×` | `× Acheter du pain` |
| Tâche migrée | `TaskStatus.MIGRATED` | `>` | `> Acheter du pain` |
| Tâche planifiée (Future Log) | `TaskStatus.SCHEDULED` | `<` | `< Acheter du pain` |
| Tâche abandonnée | `TaskStatus.CANCELLED` | `~` | `~~Acheter du pain~~` |
| Événement | `Event` | `○` | `○ Soutenance projet (14:00)` |
| Note | `Note` | `–` | `– Idée d'architecture` |
| Signifiant priorité | `Signifier.PRIORITY` | `*` | `* • Réviser l'examen` |
| Signifiant idée | `Signifier.IDEA` | `!` | `! – Sujet de blog` |

---

## 3. Diagramme de classes (`bujo.models`)

```mermaid
classDiagram
    class Entry {
        <<abstract>>
        +id: str
        +name: str
        +description: str
        +created_at: datetime
        +log_date: date
        +category: str | None
        +signifiers: frozenset~Signifier~
        +symbol: str*
        +entry_type: str*
        +add_signifier(signifier: Signifier) None
        +remove_signifier(signifier: Signifier) None
        +to_dict() dict~str, Any~
    }

    class Task {
        +status: TaskStatus
        +symbol: str
        +entry_type: str
        +complete() None
        +reopen() None
        +migrate() None
        +schedule() None
        +cancel() None
        +transition_to(new_status: TaskStatus) None
    }

    class Event {
        +event_date: date
        +event_time: time | None
        +symbol: str
        +entry_type: str
    }

    class Note {
        +symbol: str
        +entry_type: str
    }

    class EntryContainer {
        <<abstract>>
        +entries: list~Entry~
        +entry_ids: list~str~
        +add_entry(entry: Entry) Entry
        +get_entry(entry_id: str) Entry
        +remove_entry(entry_id: str) Entry
        +find_by_name(name: str) list~Entry~
        +get_tasks(status: TaskStatus | None) list~Task~
    }

    class Collection {
        +id: str
        +name: str
        +description: str
        +created_at: datetime
        +to_dict() dict~str, Any~
    }

    class IndexKind {
        <<enumeration>>
        FUTURE
        MONTHLY
        DAILY
        COLLECTION
    }

    class IndexItem {
        +kind: IndexKind
        +key: str
        +title: str
        +to_dict() dict~str, str~
    }

    class Index {
        +register(kind: IndexKind, key: str, title: str) IndexItem
        +add_daily_log(log_date: date, title: str | None) IndexItem
        +add_monthly_log(year: int, month: int, title: str | None) IndexItem
        +add_future_log(title: str) IndexItem
        +add_collection(collection: Collection) IndexItem
        +get(kind: IndexKind, key: str) IndexItem
        +remove(kind: IndexKind, key: str) IndexItem
        +items(kind: IndexKind | None) list~IndexItem~
        +to_dict() dict~str, Any~
    }

    Entry <|-- Task
    Entry <|-- Event
    Entry <|-- Note
    EntryContainer <|-- Collection
    EntryContainer o-- Entry
    Index *-- IndexItem
    IndexItem --> IndexKind
```

---

## 4. Machine à états de `Task` (`ALLOWED_TRANSITIONS`)

| État courant | Transitions autorisées | Méthodes associées | Transitions interdites (lèvent `InvalidStateTransitionError`) |
| :--- | :--- | :--- | :--- |
| `TODO` | `DONE`, `MIGRATED`, `SCHEDULED`, `CANCELLED` | `complete()`, `migrate()`, `schedule()`, `cancel()` | `TODO → TODO` |
| `DONE` | `TODO` *(décocher une tâche cochée par erreur)* | `reopen()` | `DONE → MIGRATED`, `SCHEDULED`, `CANCELLED`, `DONE` |
| `MIGRATED` | *Aucune (état final sur l'entrée source)* | — | Toutes |
| `SCHEDULED` | *Aucune (état final sur l'entrée source)* | — | Toutes |
| `CANCELLED` | *Aucune (état final)* | — | Toutes (ex. terminer une tâche abandonnée) |

---

## 5. Contrats d'intégration inter-pôles

### 5.1. Pour le Pôle B — Radouane (`journal.py`, `logs/`, `display.py`)

```python
from datetime import date, time
from bujo.exceptions import EntryNotFoundError, InvalidStateTransitionError
from bujo.models import Entry, Event, Note, Signifier, Task, TaskStatus

# Création d'entrées
task = Task(name="Rédiger les tests", description="Couvrir les transitions")
event = Event(
    name="Réunion d'équipe",
    description="Point Jalon 1",
    event_date=date(2026, 12, 4),
    event_time=time(18, 30),
)
note = Note(name="Rappel PEP 8", description="Max 79 caractères par ligne")

# Lecture polymorphique
print(task.id, task.entry_type, task.symbol, task.status)
```

- Si une méthode du journal cherche un `entry_id` inexistant → lever `EntryNotFoundError`.
- Si l'utilisateur tente de migrer une `Note` ou un `Event` → lever `InvalidStateTransitionError`.

### 5.2. Pour le Pôle C — Talal (`persistence/json_storage.py`)

Format dictionnaire standard retourné par `entry.to_dict()` (100 % compatible `json.dumps`, **sans `pickle`**) :

```json
{
  "id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "entry_type": "task",
  "name": "Rédiger les tests",
  "description": "Couvrir les transitions",
  "created_at": "2026-12-01T10:15:00",
  "log_date": "2026-12-01",
  "category": null,
  "signifiers": ["*"],
  "status": "todo"
}
```

Pour un `Event`, les clés spécifiques sont `"event_date": "2026-12-04"` et `"event_time": "18:30:00"` (ou `null`). En cas de JSON corrompu ou invalide au chargement, lever `PersistenceError` (ou une sous-classe de `ValidationError`).

Format retourné par `collection.to_dict()` (Niveau 3 — contrat persistance v2 par identifiants pour éviter de dupliquer une entrée appartenant à la fois à un log et à une collection) :

```json
{
  "id": "a1b2c3d4-0000-4000-8000-000000000001",
  "name": "Liste de lecture",
  "description": "Ouvrages Python et architecture",
  "created_at": "2026-12-10T09:00:00",
  "entry_ids": [
    "f47ac10b-58cc-4372-a567-0e02b2c3d479"
  ]
}
```

Format retourné par `index.to_dict()` (Niveau 3) :

```json
{
  "items": [
    {"kind": "future", "key": "future", "title": "Future Log"},
    {"kind": "monthly", "key": "2026-12", "title": "Monthly Log — 2026-12"},
    {"kind": "daily", "key": "2026-12-10", "title": "Daily Log — 2026-12-10"},
    {"kind": "collection", "key": "a1b2c3d4-0000-4000-8000-000000000001", "title": "Liste de lecture"}
  ]
}
```
