# Nomenclatures et pont entre les deux jeux de données

Les deux jeux de données clés ne parlent pas le même langage. `mapping.json` fait le
pont ; ce fichier explique le pourquoi et les points faibles.

## Les 13 enseignements de spécialité (libellés exacts du champ `doublette`)

| libellé exact | alias acceptés par `--spe` |
|---|---|
| Mathématiques Spécialité | maths, math |
| Physique-Chimie Spécialité | pc, physique, chimie |
| Sciences de la vie et de la Terre Spécialité | svt, bio |
| Sciences Economiques et Sociales Spécialité | ses, eco |
| Histoire-Géographie, Géopolitique et Sciences politiques | hggsp, hgg |
| Humanités, Littérature et Philosophie | hlp, philo |
| Langues, littératures et cultures étrangères et régionales | llcer, llce, langues |
| Numérique et Sciences Informatiques | nsi |
| Sciences de l'ingénieur et sciences physiques | si |
| Éducation physique, pratiques et culture sportives | eppcs, eps, sport |
| Art | art, arts, musique, theatre |
| Littérature et langues et cultures de l'Antiquité | llca, latin, grec |
| Biologie/Ecologie | biologie ecologie, ecologie |

Attention aux suffixes « Spécialité » sur quatre d'entre elles : sans eux, le filtre
ODSQL renvoie zéro ligne. `resolve_spe()` normalise l'entrée (minuscules, accents
retirés) et refuse plutôt que de deviner si l'entrée est ambiguë.

Le champ `niveau_d_agregation` vaut `0` (ensemble des bacheliers), `1` (famille de
formations) ou `2` (formation précise). Le script travaille au niveau `1`.

## `fili` : les 11 filières de `fr-esr-parcoursup`

`BTS`, `Licence`, `Autre formation`, `CPGE`, `BUT`, `Ecole d'Ingénieur`,
`Licence_Las`, `IFSI`, `PASS`, `Ecole de Commerce`, `EFTS`.

`fil_lib_voe_acc` donne la mention (100 valeurs distinctes), `lib_for_voe_ins`
l'intitulé complet affiché au candidat, `select_form` la sélectivité.

## Le pont, et ce qu'il vaut

| cas | méthode | fiabilité |
|---|---|---|
| PASS, L.AS, écoles d'ingénieurs, écoles de commerce, IFSI, EFTS | `fili_to_regroup`, 1 pour 1 | sûr |
| Licence | table `licence_mention_to_regroup`, 50 mentions nommées | sûr sur ce qui est listé, `lift` vide sinon |
| CPGE | préfixe de `fil_lib_voe_acc` → `CPGE S` / `CPGE L` / `CPGE ECG` | sûr |
| BTS et BUT | vote par mots-clés entre `Production` et `Service` | **heuristique** |

Le découpage BTS/BUT Production vs Service est la seule approximation. Les deux
listes de mots-clés sont dans `mapping.json` ; en cas d'égalité le script renonce
et laisse `lift` vide plutôt que de trancher au hasard. Les taux diffèrent
sensiblement entre les deux (ex. ~49 % vs ~57 % pour la doublette maths+NSI), donc
une erreur de classement déplace l'estimation de quelques points, pas d'un palier.

**Pour améliorer le pont** : ajouter une entrée dans `licence_mention_to_regroup`
(clé = valeur exacte de `fil_lib_voe_acc`, valeur = regroupement exact) ou un
mot-clé dans les listes BTS/BUT. `python3 scripts/psup.py filieres` affiche les deux
vocabulaires côte à côte.
