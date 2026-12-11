# Parcoursup — skill d'aide à l'orientation post-bac

Une **skill d'IA** (et un outil en ligne de commande autonome) qui construit une liste
de vœux Parcoursup argumentée à partir de **tes spécialités de terminale**, croise ton
profil avec les **critères réels d'examen des vœux** de chaque formation, et t'indique,
fac par fac, le **taux d'accès**, la **réussite**, la **valeur ajoutée** et les
**débouchés en master** — le tout à partir des **données ouvertes officielles**.

> ⚠️ Outil d'aide à la décision, pas un oracle. Il ne remplace ni le professeur
> principal, ni le psy-EN. Il n'annonce jamais une probabilité d'admission
> individuelle : il décrit des cohortes passées. Le choix des vœux appartient au candidat.

- **Aucune clé d'API, aucun compte, aucun connecteur, aucune dépendance à installer.** Python 3.9+, stdlib uniquement — le script appelle directement les API publiques en HTTP (`urllib`). **Pas de data.gouv, pas de connecteur MCP**, rien à brancher.
- **Sources 100 % officielles** : API du ministère (MESR/SIES), fiches publiques Parcoursup, notes flash SIES.
- **Compatible avec n'importe quelle IA** : le cœur est un script CLI (`psup.py`) que tout agent capable d'exécuter des commandes peut utiliser.

---

## Ce que ça fait

| Commande | Ce qu'elle répond |
|---|---|
| `specialites` | Liste les 13 spécialités de terminale et leurs alias |
| `filieres` | Filières (Licence, BUT, BTS, CPGE, PASS…) et regroupements |
| `affinity` | Quelles familles de formations réussissent le mieux à **ta doublette** de spécialités |
| `search` | Lister les formations réelles et leurs stats d'accès (filtres : discipline, département, région, public, présentiel…) |
| `match` | Croiser ton profil (spés + mention + secteur) avec les formations → paliers sécurité / cible / ambition |
| `fiche` | La **grille de critères** votée par la commission d'examen des vœux d'une formation (poids de chaque bloc, importance de chaque critère) |
| `reussite` | Réussite en licence **selon la mention au bac** (national) |
| `reussite-etab` | Réussite **et valeur ajoutée PAR ÉTABLISSEMENT** (note flash SIES) |
| `insertion` | Devenir des diplômés de **master par établissement** (salaire, emplois cadres/stables) |
| `masters` | Quelles mentions de **master** font suite à une licence |

---

## Installation

### 1. Claude Code (via la marketplace de plugins)

```
/plugin marketplace add freecompub/parcoursup-skill
/plugin install parcoursup@freecompub
```

La skill se déclenche ensuite toute seule dès que tu parles d'orientation post-bac,
de vœux, de spécialités, de taux d'accès, de licence/BUT/BTS/CPGE…

### 2. Claude Desktop ou tout hôte de skills « Agent Skills » (format Anthropic)

Copie le dossier de la skill dans ton répertoire de skills :

```bash
git clone https://github.com/freecompub/parcoursup-skill
cp -R parcoursup-skill/skills/parcoursup ~/.claude/skills/
```

### 3. N'importe quelle autre IA / agent (ChatGPT, Cursor, Gemini, agent maison…)

La skill ne dépend de rien de propriétaire : c'est **un fichier d'instructions**
([`SKILL.md`](skills/parcoursup/SKILL.md)) + **un script CLI sans dépendances**
(`scripts/psup.py`). La bonne méthode dépend de ce que ton IA sait faire.

**Cas A — ton IA peut exécuter du code / des commandes**
(ChatGPT avec Code Interpreter, Cursor, un agent avec *tool-use*, etc.)

1. Clone le dépôt là où l'IA peut lire les fichiers et lancer des commandes :
   ```bash
   git clone https://github.com/freecompub/parcoursup-skill
   ```
2. Donne-lui ces instructions (prompt système ou premier message) :
   > Tu es un assistant d'orientation Parcoursup. Lis le fichier
   > `parcoursup-skill/skills/parcoursup/SKILL.md` et suis-le à la lettre. Pour répondre,
   > exécute les commandes `python3 parcoursup-skill/skills/parcoursup/scripts/psup.py …`
   > et appuie-toi UNIQUEMENT sur leur sortie — n'invente aucun chiffre, aucune formation.
3. L'IA appelle alors les commandes (`affinity`, `search`, `match`, `fiche`…) et
   construit une liste de vœux à partir des vrais chiffres.

**Cas B — ton IA ne peut pas exécuter de code** (chat simple, sans outils)

Tu lances les commandes toi-même (section *Utilisation* ci-dessous) et tu **colles leur
sortie** dans la conversation ; l'IA l'interprète et te conseille. Astuce : colle d'abord
le contenu de [`SKILL.md`](skills/parcoursup/SKILL.md), pour qu'elle sache quelles
commandes te proposer et comment lire les colonnes.

**Sans aucune IA**, enfin, le script se suffit à lui-même :

```bash
git clone https://github.com/freecompub/parcoursup-skill
cd parcoursup-skill/skills/parcoursup
python3 scripts/psup.py specialites
```

Dans tous les cas : aucune clé, aucun compte, aucun connecteur — juste Python 3.9+.

---

## Utilisation (exemples)

```bash
cd skills/parcoursup

# 1. Partir de ses spécialités : quelles familles de formations ?
python3 scripts/psup.py affinity --spe ses --spe hggsp --by-lift

# 2. Lister des licences de droit publiques, en présentiel, dans une académie
python3 scripts/psup.py search --fili Licence --discipline Droit --public --presentiel --dep 59

# 3. Croiser son profil (spés + mention visée + secteur)
python3 scripts/psup.py match --spe ses --spe hggsp --mention tb --discipline Droit --academie Lille

# 4. Lire la grille de critères d'une formation (par son code)
python3 scripts/psup.py fiche 20947 --short

# 5. Réussite + valeur ajoutée par établissement (données officielles SIES)
python3 scripts/psup.py reussite-etab --discipline Droit --sort va

# 6. Débouchés en master par établissement
python3 scripts/psup.py insertion --discipline Droit --sort salaire

# 7. Quels masters après une licence
python3 scripts/psup.py masters --licence Droit
```

Chaque commande affiche une légende qui explique ses colonnes. `--help` est disponible
sur chacune (`python3 scripts/psup.py match --help`).

---

## Sources de données

| Source | Usage |
|---|---|
| API Opendatasoft du MESR (`data.enseignementsup-recherche.gouv.fr`) | formations, doublettes de spécialités, réussite par mention, insertion master, passerelles licence→master |
| Fiches formation publiques Parcoursup (`dossierappel.parcoursup.fr`) | grilles de critères, attendus, taux d'accès |
| Note flash SIES n° 2026-31 (archivée sur Zenodo) | réussite et **valeur ajoutée par établissement**, session 2025 |

Toutes les réponses sont mises en cache localement 7 jours dans `.cache/`.
Le détail des jeux de données et de leur interrogation est dans
[`skills/parcoursup/references/data-sources.md`](skills/parcoursup/references/data-sources.md).

---

## Limites connues

- L'**apprentissage** est dans un jeu de données séparé, non couvert par `search`/`match`.
- Les **doublettes** ne couvrent que le bac général ; pour un bac techno/pro, le facteur « type de bac » est ajusté mais l'affinité reste indicative.
- La **réussite par établissement** n'existe qu'à la **grande discipline** (pas la mention fine), et sa valeur ajoutée peut refléter les pratiques de notation d'une fac.
- Le **taux d'accès** est celui de fin de phase principale (mi-juillet), hors phase complémentaire.
- **Il n'existe aucun classement officiel des licences.** Tout « classement » produit est une synthèse à partir d'indicateurs, pas un palmarès officiel.

---

## Licence

- **Code** : MIT (voir [`LICENSE`](LICENSE)).
- **Données** : Licence Ouverte Etalab 2.0 (données publiques du ministère et de Parcoursup). Le dépôt ne redistribue aucune donnée : il interroge les API publiques à la volée.

---

## Avertissement

Cette skill produit une **liste argumentée à discuter**, pas un verdict. Les critères,
capacités et taux d'une formation peuvent changer d'une année à l'autre. Vérifie toujours
sur la fiche officielle de la formation (le lien est fourni avec chaque code).
