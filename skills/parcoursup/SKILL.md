---
name: parcoursup
description: Construire une liste de vœux Parcoursup à partir des spécialités de terminale, de la mention visée et de contraintes géographiques, puis lire les critères d'examen des vœux de chaque formation. À utiliser pour toute question d'orientation post-bac française : quelles licences/BUT/BTS/CPGE/écoles viser avec telles spécialités, quelles sont mes chances dans telle formation, quels critères regarde telle commission d'examen des vœux, quel taux d'accès a telle formation. Déclencheurs : Parcoursup, orientation post-bac, vœux, spécialités de terminale, taux d'accès, attendus, licence, BUT, BTS, CPGE, PASS, L.AS.
---

# Parcoursup : choisir ses vœux à partir de ses spécialités

Cette skill interroge **les données ouvertes officielles** (API du ministère de
l'Enseignement supérieur, licence Etalab 2.0) et **les fiches formation publiques
de Parcoursup**, puis croise le profil du candidat avec les critères réels d'accès
de chaque formation. Aucune clé d'API, aucun compte, aucune dépendance à installer.

Le script unique est `scripts/psup.py` (Python 3.9+, stdlib seulement).
Les réponses de l'API sont mises en cache 7 jours dans `.cache/`.

## Règles non négociables

1. **Ne jamais annoncer une probabilité d'admission individuelle.** Les données
   décrivent des cohortes passées (session 2025). La colonne `est` est un ordre de
   grandeur statistique. Dis toujours « sur les admis de 2025… », jamais « tu as
   X % de chances ».
2. **Ne jamais inventer un taux, une capacité, un critère ou un attendu.** Tout
   chiffre affiché doit sortir d'un appel au script. Si une donnée manque, dis
   qu'elle manque.
3. **Citer l'année.** Les données sont celles de la session indiquée par le script.
   Les critères et capacités d'une formation peuvent changer d'une année à l'autre.
4. **Donner le code et le lien.** Chaque formation citée doit porter son
   `cod_aff_form` et son lien de fiche, pour que la personne vérifie elle-même.
5. **Ne pas décider à la place du candidat.** Cette skill produit une liste
   argumentée à discuter, pas un verdict. Rappeler que le professeur principal et
   le psy-EN restent les interlocuteurs de référence, et que la liste de vœux
   relève du candidat.
6. **Rester dans le périmètre.** Pas de rédaction de « projet de formation motivé »
   présenté comme écrit par le candidat ; aide à la structure et à la relecture, oui.

## Déroulé d'une session

### 1. Recueillir le profil (demander ce qui manque, ne rien supposer)

- les **deux spécialités de terminale** — obligatoire ;
- la **mention visée** au bac : `sans`, `ab`, `b`, `tb`, `tbf` ;
- le **type de bac** : `general` (défaut), `technologique`, `professionnel` ;
- le **secteur** : domaine d'études envisagé, même flou ;
- la **géographie** : département(s), région(s), ville(s), ou mobilité totale ;
- les **types de formation** acceptés : licence, BUT, BTS, CPGE, PASS/L.AS, école.

Si la personne ne sait pas quoi viser, commence par `affinity` : c'est précisément
la commande qui part des spécialités pour proposer des familles de formations.

### 2. Explorer les familles de formations qui réussissent à cette doublette

```bash
python3 scripts/psup.py affinity --spe maths --spe nsi --top 25
python3 scripts/psup.py affinity --spe ses --spe hggsp --by-lift   # trier par affinité
```

`taux` = propositions / vœux pour cette doublette précise.
`moy` = le même taux toutes doublettes confondues.
`lift` = `taux / moy` : au-dessus de 1, cette doublette est **avantagée** dans cette
famille ; en dessous, elle y est **désavantagée**. C'est le signal le plus utile :
il isole l'effet de la spécialité du simple niveau de sélectivité de la filière.

### 3. Lister les formations réelles

```bash
python3 scripts/psup.py search --fili Licence --discipline Informatique --region Occitanie
python3 scripts/psup.py search --fili BUT --dep 31 --dep 34 --min-capa 50
python3 scripts/psup.py search --fili CPGE --discipline MPSI --max-taux 40 --limit 30
python3 scripts/psup.py search --fili Licence --discipline Droit --public --presentiel   # public, sans distanciel
python3 scripts/psup.py filieres    # valeurs acceptées par --fili et vocabulaire des regroupements
```

### 4. Croiser le profil et les formations

```bash
python3 scripts/psup.py match --spe maths --spe pc --mention tb --academie 31 \
    --fili Licence --fili BUT --region Occitanie --discipline Informatique
```

**Donne toujours `--academie`** (nom d'académie, code de département ou ville de
résidence) dès que la personne te l'a dit : sans lui, le quota de secteur est ignoré
et les licences non sélectives d'autres académies sont très surestimées. La colonne
`sect` montre `in` ou `HORS` avec le facteur appliqué, et `-` sur les formations
sélectives, où il n'y a pas de quota de secteur.

Sortie en trois paliers — **sécurité** (`est` ≥ 60 %), **cible** (25-60 %),
**ambition** (< 25 %). Une liste de vœux équilibrée en contient des trois.
Le détail du calcul est dans `references/scoring.md` : lis-le avant de commenter
la colonne `est`, et explique les facteurs plutôt que le seul résultat.

### 5. Dire ce qui se passe une fois entré

```bash
python3 scripts/psup.py reussite --discipline "Sciences juridiques"
python3 scripts/psup.py reussite --regroup "Licence Psychlogie, Sciences cognitives"
python3 scripts/psup.py insertion --discipline Droit --sort salaire       # débouchés MASTER par établissement
python3 scripts/psup.py reussite-etab --discipline Droit --sort va        # réussite + VALEUR AJOUTÉE par établissement (SIES)
python3 scripts/psup.py masters --licence Droit                           # quels masters après cette licence
```

`match` affiche déjà ce résultat en bas de sortie pour les disciplines dominantes de
la liste, quand `--mention` est donné. La commande sert à creuser une discipline.

C'est souvent l'information la plus décisive de toute la session, et celle que
personne ne regarde : **l'écart de réussite entre mentions au bac écrase l'écart
entre établissements**. En licence de droit, l'obtention en 3-4 ans va de 29 %
(mention passable) à 80 % (bien) et 90 % (très bien). Le passage en L2 du premier
coup est le vrai mur : 20 % contre 88 %.

Deux choses à dire chaque fois que tu cites ces chiffres : les cohortes sont
anciennes (passage 2014, obtention 2012, jeu figé depuis 2017) et **antérieures à la
réforme 2021**, donc elles ignorent les spécialités ; et le jeu ne couvre que les
licences universitaires — pour un BTS, un BUT, une CPGE ou une école, il n'y a rien,
et le script n'affiche alors aucun bandeau.

Il n'existe **aucun classement officiel** des licences, et les taux de réussite **de
la fiche Parcoursup** sont nationaux par mention (identiques pour toutes les formations
d'une même mention) : ne jamais les présenter comme un critère de choix entre
établissements. Mais ne pas dire pour autant qu'aucune réussite par établissement
n'existe — c'est faux. La réussite **par établissement** (réussite en 3 et 3-4 ans,
**valeur ajoutée**) vient de la **note flash SIES n° 2026-31** (session 2025), dont le
fichier officiel est archivé sur Zenodo (URL stable) : la skill le lit en stdlib et le
met en cache — commande `reussite-etab`. Et le **devenir des diplômés de master par
établissement** (salaire, emplois cadres/stables) est dans l'API — commande `insertion`.
La passerelle **licence → master** (quels masters font suite à la licence) : `masters`.

### 6. Lire les critères d'examen des vœux, formation par formation

```bash
python3 scripts/psup.py fiche 4188 10310 --short
python3 scripts/psup.py fiche 4188            # + attendus nationaux et conseils
```

C'est **l'étape qui répond vraiment à « quels sont les critères d'acceptance »** :
la grille votée par la commission d'examen des vœux, avec le poids en % de chaque
bloc (résultats scolaires / méthodes de travail / savoir-être / engagement) et le
degré d'importance de chaque critère sur 4. Ne commente le dossier d'un candidat
qu'à partir de cette grille, formation par formation : deux licences de la même
mention peuvent pondérer très différemment.

Lance-la sur les 5 à 10 formations retenues, puis dis pour chacune ce que le
candidat doit mettre en avant.

### 7. Rendre le résultat

Un tableau par palier : code, établissement, formation, ville, capacité, taux
d'accès, et en une phrase ce que la commission regarde en premier. Puis les trous
de la liste (un seul palier représenté, une seule ville, un seul type de formation).

## Référence

- `references/data-sources.md` — les jeux de données, les champs, la syntaxe ODSQL,
  comment interroger l'API directement pour un besoin que le script ne couvre pas.
- `references/nomenclature.md` — les 13 spécialités, les filières, les 74
  regroupements, et comment le pont entre les deux nomenclatures est construit.
- `references/scoring.md` — le calcul de `est`, ses hypothèses et ses limites.

## Limites connues, à dire à la personne quand elles mordent

- **L'apprentissage** est dans un jeu de données séparé (`fr-esr-parcoursup-apprentissage`),
  non couvert par `search` et `match`.
- Les **doublettes** ne couvrent que le bac **général**. Pour un bac technologique
  ou professionnel, `--bac` ajuste le facteur « type de bac » mais le `lift` reste
  vide : dis-le.
- Le **triplet** de première n'est pas dans les données, seulement la doublette de
  terminale.
- Les formations que `match` n'a pas pu rattacher à un regroupement affichent
  `lift = -` : leur estimation ignore la spécialité. Le script en donne le nombre.
- Le **taux d'accès** est calculé en fin de phase principale (mi-juillet) ; il
  ignore la phase complémentaire.
- La **réussite par mention** (`reussite`) ne couvre que les licences universitaires,
  sur des cohortes d'avant la réforme 2021. La réussite **par établissement**
  (`reussite-etab`, note flash SIES 2026-31) n'est donnée que par **grande discipline**
  (Droit, Économie, Arts-lettres-langues-SHS, Sciences-santé, STAPS), pas par mention fine ;
  sa **valeur ajoutée** peut refléter aussi les pratiques de notation d'une fac. Le
  **devenir en master par établissement** vient de `insertion` (enquête nationale, 2010-2020).
- Le **secteur géographique** n'entre dans `est` que si `--academie` est donné, et
  c'est la plus grossière des corrections (voir `scoring.md`).
- Les **frais de scolarité** ne sont dans aucun champ : `est` ne distingue pas une
  licence publique à 175 € d'un établissement privé à 5 000-11 000 € par an. La fiche
  les porte sous « Frais de scolarité » — les vérifier et les annoncer dès qu'un
  établissement privé entre dans une liste.
