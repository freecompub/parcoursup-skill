# Documentation technique

Page destinée aux développeurs et aux curieux. Pour l'usage courant (parler à l'IA),
voir le [README](README.md).

## Architecture

- **`skills/parcoursup/SKILL.md`** — les instructions/le déroulé que l'IA suit.
- **`skills/parcoursup/scripts/psup.py`** — un outil en ligne de commande autonome,
  **Python 3.9+, stdlib uniquement** (ni pip, ni dépendance, ni clé d'API, ni connecteur).
- **`skills/parcoursup/data/`** et **`references/`** — nomenclatures et documentation des jeux de données.

Le script fait des appels HTTP directs (`urllib`) vers trois hôtes publics, et met les
réponses en cache 7 jours dans `.cache/` :

| Hôte | Rôle |
|---|---|
| `data.enseignementsup-recherche.gouv.fr` | API Opendatasoft du ministère (MESR/SIES) : formations, doublettes, réussite par mention, insertion master, passerelles licence→master |
| `dossierappel.parcoursup.fr` | fiches formation publiques : grilles de critères, attendus, taux d'accès |
| `zenodo.org` | fichier officiel de la note flash SIES n° 2026-31 : réussite et **valeur ajoutée par établissement** |

**Aucun `data.gouv.fr`, aucun connecteur MCP.** Le connecteur data.gouv sert seulement à
*découvrir* un jeu de données ; la skill, elle, interroge directement les API.

## Installation détaillée

### Claude Code (plugin + marketplace)

```
/plugin marketplace add freecompub/parcoursup-skill
/plugin install parcoursup@freecompub
```
(En shell : `claude plugin marketplace add freecompub/parcoursup-skill` puis
`claude plugin install parcoursup@freecompub`.) La skill est ensuite auto-découverte et
se déclenche sur les sujets d'orientation post-bac.

### Claude Desktop ou tout hôte de skills « Agent Skills »

```bash
git clone https://github.com/freecompub/parcoursup-skill
cp -R parcoursup-skill/skills/parcoursup ~/.claude/skills/
```

### Utiliser la skill avec n'importe quelle IA

La skill = un fichier d'instructions (`SKILL.md`) + un script CLI sans dépendances.

**Cas A — l'IA peut exécuter du code** (ChatGPT Code Interpreter, Cursor, agent avec *tool-use*) :

1. `git clone https://github.com/freecompub/parcoursup-skill`
2. Donne-lui ces instructions :
   > Tu es un assistant d'orientation Parcoursup. Lis le fichier
   > `parcoursup-skill/skills/parcoursup/SKILL.md` et suis-le. Pour répondre, exécute
   > `python3 parcoursup-skill/skills/parcoursup/scripts/psup.py …` et appuie-toi
   > UNIQUEMENT sur la sortie — n'invente aucun chiffre.
3. L'IA appelle les commandes et construit la liste de vœux.

**Cas B — l'IA ne peut pas exécuter de code** (chat simple) : tu lances les commandes
toi-même et tu colles leur sortie dans la conversation ; colle d'abord `SKILL.md` pour
qu'elle sache quoi te proposer.

### Sans aucune IA (CLI pur)

```bash
git clone https://github.com/freecompub/parcoursup-skill
cd parcoursup-skill/skills/parcoursup
python3 scripts/psup.py specialites
```

## Fichiers d'instructions par outil

Pour être reconnu automatiquement par chaque assistant, le dépôt fournit, en plus de la
skill, le fichier de configuration que chaque écosystème lit à l'ouverture du dossier.
Tous pointent vers le même cœur (`skills/parcoursup/SKILL.md` + `psup.py`) :

| Outil | Fichier lu |
|---|---|
| Claude Code | plugin `.claude-plugin/` + `CLAUDE.md` |
| GitHub Copilot | `.github/copilot-instructions.md` |
| Google Gemini (CLI) | `GEMINI.md` |
| Cursor | `.cursor/rules/parcoursup.mdc` |
| OpenAI Codex & agents génériques | `AGENTS.md` |

Ces fichiers sont volontairement minces et redondants (mêmes consignes) : chaque outil
n'en lit qu'un, il doit donc se suffire à lui-même. Pour en ajouter un (Windsurf, Continue…),
copie le même corps dans le fichier attendu par l'outil.

## Commandes

| Commande | Rôle |
|---|---|
| `specialites` | les 13 spécialités de terminale et leurs alias |
| `filieres` | filières (Licence, BUT, BTS, CPGE, PASS…) et regroupements |
| `affinity` | familles de formations qui réussissent le mieux à une doublette de spécialités |
| `search` | formations réelles + stats (filtres : discipline, dép., région, `--public`, `--presentiel`…) |
| `match` | croise profil (spés + mention + secteur) → paliers sécurité / cible / ambition |
| `fiche` | grille de critères d'une formation (poids des blocs, importance des critères) |
| `reussite` | réussite en licence selon la mention au bac (national) |
| `reussite-etab` | réussite **et valeur ajoutée par établissement** (note flash SIES) |
| `insertion` | devenir des diplômés de master par établissement (salaire, cadres, emplois stables) |
| `masters` | mentions de master qui font suite à une licence |

Exemples :

```bash
cd skills/parcoursup
python3 scripts/psup.py affinity --spe ses --spe hggsp --by-lift
python3 scripts/psup.py search --fili Licence --discipline Droit --public --presentiel --dep 59
python3 scripts/psup.py match --spe ses --spe hggsp --mention tb --discipline Droit --academie Lille
python3 scripts/psup.py fiche 20947 --short
python3 scripts/psup.py reussite-etab --discipline Droit --sort va
python3 scripts/psup.py insertion --discipline Droit --sort salaire
python3 scripts/psup.py masters --licence Droit
```

Chaque commande affiche une légende expliquant ses colonnes ; `--help` est disponible
sur chacune (`python3 scripts/psup.py match --help`).

## Sources de données

Le détail des jeux, des champs et de la syntaxe d'interrogation est dans
[`skills/parcoursup/references/data-sources.md`](skills/parcoursup/references/data-sources.md).
Le calcul de l'estimation (`match`) et ses limites sont dans
[`references/scoring.md`](skills/parcoursup/references/scoring.md), la nomenclature dans
[`references/nomenclature.md`](skills/parcoursup/references/nomenclature.md).

## Limites connues

- L'**apprentissage** est dans un jeu séparé, non couvert par `search`/`match`.
- Les **doublettes** ne couvrent que le bac général.
- La **réussite par établissement** n'existe qu'à la grande discipline (pas la mention fine) ; sa valeur ajoutée peut refléter les pratiques de notation d'une fac.
- Le **taux d'accès** est celui de fin de phase principale (mi-juillet).
- Les **grilles de critères** viennent du HTML des fiches : si Parcoursup refond ses gabarits, le parseur (`parse_fiche`) peut nécessiter une mise à jour.
- **Aucun classement officiel des licences n'existe** : tout classement produit est une synthèse d'indicateurs.

## Développement

Valider les manifestes avant de pousser :

```bash
claude plugin validate .
```

Structure du dépôt :

```text
parcoursup-skill/
├── .claude-plugin/
│   ├── marketplace.json
│   └── plugin.json
├── skills/parcoursup/
│   ├── SKILL.md
│   ├── scripts/psup.py
│   ├── data/mapping.json
│   └── references/*.md
├── README.md
└── TECHNICAL.md
```

## Licence

- **Code** : MIT (voir [`LICENSE`](LICENSE)).
- **Données** : Licence Ouverte Etalab 2.0 (données publiques du ministère et de Parcoursup). Le dépôt ne redistribue aucune donnée : il interroge les API publiques à la volée.
