# Instructions projet (Claude Code)

Ce dépôt fournit un **assistant d'orientation Parcoursup** (données ouvertes officielles françaises).

## Comment répondre à une question d'orientation post-bac
1. Les instructions complètes (le déroulé pas à pas) sont dans **`skills/parcoursup/SKILL.md`** — lis-les et suis-les.
2. L'outil est un **CLI Python sans dépendances** : `python3 skills/parcoursup/scripts/psup.py <commande>`.
   Commandes : `specialites`, `filieres`, `affinity`, `search`, `match`, `fiche`, `reussite`, `reussite-etab`, `insertion`, `masters` (option `--help` sur chacune).
3. Appuie-toi **uniquement sur la sortie des commandes**. N'invente **jamais** un taux, une capacité, une formation ou un critère ; si une donnée manque, dis-le.
4. Donne toujours le **code et le lien de la fiche** d'une formation citée. Rappelle que les chiffres décrivent des cohortes passées, **pas une probabilité d'admission individuelle**, et que la liste de vœux relève du candidat.

Aucune clé d'API, aucun compte, aucun connecteur : le script appelle directement les API publiques (MESR/SIES, Parcoursup, Zenodo) en HTTP.

> Installé comme plugin (`/plugin install parcoursup@freecompub`), la skill se charge et se déclenche toute seule. Ce fichier sert quand on ouvre simplement le dépôt.
