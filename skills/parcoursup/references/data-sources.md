# Sources de données

Tout est public, sans authentification, sous **Licence Ouverte Etalab v2.0**
(réutilisation libre avec mention de la source).

## 1. API Opendatasoft du ministère (MESR)

Base : `https://data.enseignementsup-recherche.gouv.fr/api/explore/v2.1/catalog/datasets`

Les jeux de données référencés sur data.gouv.fr pointent vers cette API : c'est la
même donnée, mais interrogeable avec filtres, tris et agrégations, sans télécharger
le fichier. Le connecteur data.gouv.fr sert à *découvrir* un jeu de données ; cette
API sert à l'*exploiter*. La skill elle-même **n'utilise aucun connecteur** : `psup.py` appelle directement cette API (et les fiches Parcoursup + le fichier Zenodo de la note flash SIES) en HTTP via `urllib`.

| dataset_id | contenu | granularité |
|---|---|---|
| `fr-esr-parcoursup` | session 2025 : vœux, capacités, admis, taux d'accès, profil des admis | 1 ligne = 1 formation (~14 250) |
| `fr-esr-parcoursup-enseignements-de-specialite-bacheliers-generaux-3` | session 2025 : vœux / propositions / acceptations par **doublette de spécialités** | 1 ligne = doublette × famille de formations (~17 200) |
| `fr-esr-cartographie_formations_parcoursup` | catalogue des formations, liens de fiche, géolocalisation | 1 ligne = formation × année (~157 000) |
| `fr-esr-parcoursup-apprentissage` | voie de l'apprentissage | non utilisé par le script |
| `fr-esr-parcoursup_2024`, `_2023`, `_2022`, `_2021`, `_2020` | sessions antérieures, mêmes champs | pour une tendance |
| `fr-esr-insersup` | insertion professionnelle des diplômés | pour les débouchés |
| `fr-esr-parcours-et-reussite-des-bacheliers-en-licence` | passage en L2 et obtention de la licence, **par mention au bac**, série, sexe et âge | discipline × profil, 5 508 lignes |
| `fr-esr-insertion_professionnelle-master` | devenir des diplômés de **master par établissement** (salaire net médian, emplois cadres/stables, insertion), 2010-2020 | utilisé par `insertion` |
| `fr_esr_mentions_de_licence_vers_master` | passerelles : mentions de master qui font suite à chaque mention de licence | utilisé par `masters` |
| **Note flash SIES n° 2026-31** (xlsx sur Zenodo, `zenodo.org/records/22256087`) | réussite en 3 et 3-4 ans + **valeur ajoutée PAR ÉTABLISSEMENT**, par grande discipline, session 2025 | utilisé par `reussite-etab` (lu en stdlib, mis en cache) |

### Endpoints utiles

```
GET /{dataset_id}                                  -> schéma : tous les champs et leur type
GET /{dataset_id}/records?where=...&limit=100       -> lignes (limit plafonné à 100, paginer avec offset)
GET /{dataset_id}/facets?facet=champ[&where=...]    -> valeurs distinctes d'un champ + effectifs
GET /{dataset_id}/records?group_by=champ&select=... -> agrégation
```

### ODSQL, les pièges rencontrés

- `where` accepte `=`, `>=`, `like`, `search(champ,"texte")`, `AND`, `OR`.
  `search()` est insensible à la casse et aux accents : c'est le bon choix pour un
  libellé saisi par un humain.
- **Champs multivalués** (`doublette`) : `doublette="Mathématiques Spécialité"`
  teste l'appartenance au tableau. Il faut le **libellé exact** — « Mathématiques »
  seul renvoie 0 résultat, le libellé est « Mathématiques Spécialité ».
- `select` accepte des agrégats et des alias :
  `select=regroupement_de_formations as r, sum(voeux) as v` avec `group_by`.
- `facets` n'accepte pas `select`. Le catalogue (`/catalog/datasets`) n'accepte
  ni `search(default,...)` ni `select=metas`.
- Envoyer `Accept-Encoding: gzip` et décompresser : les réponses le sont souvent.
- Quotas anonymes : ~5 requêtes/s. Le script retente avec backoff sur 429/5xx et
  met tout en cache 7 jours (`PSUP_CACHE_TTL` pour changer, `PSUP_CACHE` pour le
  répertoire).

## 2. Fiches formation Parcoursup

```
https://dossierappel.parcoursup.fr/Candidats/public/fiches/afficherFicheFormation?g_ta_cod={code}&typeBac=0&originePc=0
```

`{code}` = le champ `cod_aff_form` de `fr-esr-parcoursup` (identique au `g_ta_cod`
du lien `lien_form_psup`). Page HTML publique, ~100 ko, pas de connexion requise.

Elle contient ce qui **n'existe dans aucun jeu de données ouvert** :

- la **grille d'analyse des candidatures** votée par la commission d'examen des
  vœux : 4 blocs pondérés en % (résultats scolaires, méthodes de travail,
  savoir-être, engagements) ;
- le **détail des critères** de chaque bloc avec un degré d'importance sur 4
  (Complémentaire 1, Important 2, Très important 3, Essentiel 4) ;
- les **attendus nationaux** de la mention ;
- les **conditions pour candidater** ;
- les **conseils aux candidats** et le rapport public d'examen des vœux.

`psup.py fiche` en fait l'extraction (`parse_fiche`). Le parsing suit la structure
texte de la page : si Parcoursup refond ses gabarits, `poids_globaux` ou `criteres`
reviendront vides — c'est le signal qu'il faut relire le HTML et corriger le parseur.
Dans ce cas, ne pas improviser les critères : renvoyer la personne vers le lien.

Les seuls endpoints JSON de cette page (`/Candidats/api/fiches/favoris`,
`abonnementJPO`, `modifAppPerso`) appartiennent au compte candidat et demandent une
session authentifiée. Ils ne servent à rien ici, et la skill ne s'y connecte pas.

## 3. Réussite : ce qui existe et ce qui n'existe pas

**Il n'existe aucun classement officiel des licences — mais la réussite par
établissement, elle, existe.** Le bloc « La réussite des étudiants » de la fiche
Parcoursup donne un taux de passage en 2e année et d'obtention en 3-4 ans, et
`parse_fiche` les extrait (`taux_passage_2a`, `taux_reussite_3_4a`) — mais ce sont des
**chiffres nationaux par mention**, identiques pour toutes les formations d'une même
mention (vérifié : les licences de droit affichent toutes 47,3 % et 42,4 %) : ne jamais
les présenter comme un critère de choix entre établissements.

La réussite **par établissement** (réussite en 3 et 3-4 ans, **valeur ajoutée** à
profil égal) est publiée par le **SIES dans sa note flash n° 2026-31** (session 2025).
Le fichier officiel (xlsx) est archivé sur **Zenodo** à une URL stable
(`zenodo.org/api/records/22256087/files/1316_2.xlsx/content`, feuille « Réussite en 3 ou
4 ans ») : la commande `reussite-etab` le télécharge, le lit en stdlib (`zipfile` +
`xml.etree`, voir `xlsx_rows`) et le met en cache. Limite : la granularité est la
**grande discipline** (Droit, Économie, Arts-lettres-langues-SHS, Sciences-santé, STAPS),
pas la mention fine ; et la valeur ajoutée peut refléter les pratiques de notation d'une
fac. C'est la seule source par établissement — il n'existe toujours aucun classement
officiel.

Ce qui discrimine vraiment est dans
`fr-esr-parcours-et-reussite-des-bacheliers-en-licence` : la réussite **selon la
mention au bac du candidat**, par discipline. En licence de droit, l'obtention en
3-4 ans passe de 29 % (mention passable) à 58 % (assez bien), 80 % (bien) et 90 %
(très bien) — un écart bien plus grand que tout écart entre établissements.

Deux réserves à dire systématiquement : les cohortes sont anciennes (passage 2014,
réussite 2012, jeu figé depuis 2017) et les séries sont celles d'**avant la réforme
2021**, donc L / ES / S et non des doublettes de spécialités. On s'en sert pour un
ordre de grandeur sur l'effet de la mention, jamais comme une prédiction.

La fiche porte aussi le devenir des sortants (`devenir`) et le salaire médian
national du diplôme (`salaire_median`), également nationaux.

Le **devenir des diplômés de master PAR établissement** est, lui, dans l'API :
`fr-esr-insertion_professionnelle-master` (salaire net médian, emplois cadres et
stables, taux d'insertion), discipline × établissement, années 2010-2020. C'est la
commande `insertion`. Attention : c'est l'insertion **après** un master, pas un taux de
passage licence → master — l'entrée en master est un processus sélectif distinct
(plateforme « Mon Master »), qu'aucune donnée ouverte ne relie à la licence d'origine.

## 4. Pourquoi pas de reverse engineering d'API

`reverse-api-engineer` sert à fabriquer un client pour une API privée découverte
dans le trafic d'un navigateur. Ce n'est pas nécessaire ici : l'API Opendatasoft est
documentée et publique, et la partie « critères » est du HTML public. L'outil
resterait utile si Parcoursup publiait un jour la recherche de formations derrière
une API interne non documentée — mais la `cartographie_formations_parcoursup`
couvre déjà ce besoin.
