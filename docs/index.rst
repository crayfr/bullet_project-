Documentation de bujo
=====================

``bujo`` est une bibliothèque Python réutilisable qui implémente la méthode
du **Bullet Journal** : tâches, événements et notes organisés en logs
quotidiens, avec gestion du cycle de vie des tâches et journalisation.

Exemple rapide
--------------

.. code-block:: python

   from bujo.journal import BulletJournal

   journal = BulletJournal()
   task = journal.add_task("Réviser Python", "Chapitre sur la POO")
   journal.add_note("Idée", "Ajouter une CLI")
   journal.complete_task(task.id)
   print(task.status)  # TaskStatus.DONE

.. toctree::
   :maxdepth: 2
   :caption: Sommaire

   api

Index
-----

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
