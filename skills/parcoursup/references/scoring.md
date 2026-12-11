# Le calcul de la colonne `est`

`est` part du **taux d'accès officiel** de la formation et le corrige par trois
facteurs tirés du profil des admis de 2025. Rien d'autre.

```
est = taux_acces_ens  ×  f_specialite  ×  f_bac  ×  f_mention  ×  f_secteur   (plafonné à 99)
```

## Le point de départ : `taux_acces_ens`

Définition du MESR, mot pour mot : « rapport entre le nombre de candidats dont le
rang de classement est inférieur ou égal au rang du dernier appelé de son groupe et
le nombre de candidats ayant validé un vœu pour la formation étudiée en phase
principale ».

Autrement dit : la part des candidats qui ont reçu une proposition. Calculé en fin
de **phase principale** (mi-juillet), donc **hors phase complémentaire**.

## `f_specialite` — le lift de la doublette

`lift = taux_proposition(doublette, famille) / taux_proposition(toutes doublettes, famille)`

Les deux taux viennent du jeu de données « enseignements de spécialité », niveau
d'agrégation 1. Le lift isole l'effet de la doublette du niveau de sélectivité de la
filière : maths+NSI obtient 1.23 en licence informatique (avantagée) et 0.72 en
CPGE scientifique (désavantagée face à maths+physique-chimie).

Borné à **[0.60, 1.60]**. Vaut 1.0 — neutre — quand la formation n'a pas pu être
rattachée à une famille ; la ligne affiche alors `lift = -` et le script compte ces
cas en fin de sortie.

## `f_bac` — le type de bac

`bac%` = part des admis 2025 titulaires du bac du candidat (`pct_bg` / `pct_bt` / `pct_bp`).

```
bac% < 1       -> 0.05     aucun admis de ce bac : la porte est de fait fermée
bac% >= 20     -> 1.00     présence normale, aucun effet
entre les deux -> 0.10 + 0.045 × bac%
```

**Jamais de bonus au-dessus de 1.0** : le taux d'accès inclut déjà les candidats de
ce bac, les majorer les compterait deux fois. Ce facteur ne fait que signaler les
filières fermées en pratique à un profil.

## `f_mention` — la position dans la cohorte admise

`sous%` = part des admis dont la mention est **strictement inférieure** à celle
visée (somme des `pct_*` sous le seuil ; les « mention non renseignée » sont exclus).

C'est le bon sens de lecture : si 80 % des admis avaient une mention plus faible que
celle du candidat, il est au-dessus du profil courant. Si `sous%` est proche de 0,
il est au plancher de ce que la formation a retenu.

```
f_mention = borné(0.70 + 0.0125 × sous%,  entre 0.60 et 1.25)
      sous% = 0   -> 0.70
      sous% = 24  -> 1.00
      sous% >= 44 -> 1.25
```

Sans `--mention`, le facteur vaut 1.0 et la colonne reste vide.

## `f_secteur` — le quota de secteur géographique

Appliqué seulement si `--academie` est donné (nom d'académie, code de département ou
ville : la correspondance est lue dans le jeu de données, rien n'est codé en dur).

**Il ne s'applique qu'aux formations non sélectives** — licences, PASS. Pour une
formation sélective (BTS, BUT, CPGE, école, établissement privé sous contrat de
sélection), le facteur vaut 1 et la colonne affiche `-` : il n'y a pas de quota de
secteur sur ces formations.

L'ampleur vient de `pct_aca_orig`, la part des admis venant de l'académie de
l'établissement. Avec `a = pct_aca_orig / 100` :

```
hors secteur : f = borné(1.25 × (1 − a) + 0.15,  entre 0.25 et 1.00)
      a = 0.95 -> 0.25     la formation remplit chez elle, porte quasi fermée
      a = 0.75 -> 0.46
      a = 0.50 -> 0.78
      a ≤ 0.30 -> 1.00     elle recrute nationalement, aucune pénalité

dans le secteur : f = borné(0.85 + 0.5 × a,  entre 1.00 et 1.30)
      a = 0.95 -> 1.30     être du secteur vaut beaucoup ici
      a = 0.50 -> 1.10
      a ≤ 0.30 -> 1.00     être du secteur n'apporte rien de mesurable
```

Jamais de pénalité quand on est dans le secteur, jamais de bonus quand on est dehors.

**C'est la plus grossière des quatre corrections.** Les données ne donnent pas la
part des *candidats* venant de l'académie, seulement celle des *admis* : on ne peut
donc pas calculer un vrai rapport de chances. Ce facteur sert à classer les
formations entre « elle remplit chez elle » et « elle recrute partout », pas à
chiffrer un écart. Ce que le résultat révèle est souvent contre-intuitif : les
grandes facultés parisiennes recrutent nationalement (Paris 1 en droit : 17 % de ses
admis viennent de l'académie de Paris) alors que beaucoup de facultés régionales
remplissent à plus de 90 % avec leur propre académie.

## Les paliers

| palier | `est` | lecture |
|---|---|---|
| sécurité | ≥ 60 % | la cohorte admise 2025 était largement à portée de ce profil |
| cible | 25-60 % | profil dans la zone de recrutement |
| ambition | < 25 % | profil sous le niveau habituel des admis |

Une liste de vœux a besoin des trois. Les seuils sont des conventions de lecture,
pas des résultats de calibration.

## Ce que `est` n'est pas, et ce qu'il ignore

Ce n'est **pas** une probabilité d'admission, ni un modèle calibré sur des
admissions individuelles. C'est un taux de cohorte repondéré, à annoncer comme tel.

Il ignore, faute de données ouvertes : les **notes réelles** du candidat (seule la
mention, qui est une grosse maille, entre dans le calcul), la **fiche Avenir** et les
appréciations, le **projet de formation motivé**, le **lycée d'origine** et son
niveau, les **frais de scolarité** — plusieurs milliers d'euros par an dans les
établissements privés, que `est` ne distingue pas des formations publiques —, le
**rang du vœu**, le
**statut de boursier** (les quotas apparaissent dans `pct_bours` mais ne sont pas
modélisés), et la **grille de critères de la commission**, qui est précisément
l'objet de `psup.py fiche` et doit être lue formation par formation.

Deux formations avec le même `est` peuvent donc attendre des dossiers très
différents. La grille de la fiche tranche, pas `est`.
