# 🎓 Parcoursup — ton assistant d'orientation post-bac

[![License: MIT](https://img.shields.io/github/license/freecompub/parcoursup-skill?style=flat-square)](LICENSE) ![Stars](https://img.shields.io/github/stars/freecompub/parcoursup-skill?style=flat-square) ![Python](https://img.shields.io/badge/python-3.9%2B-blue?style=flat-square) ![Zero dependencies](https://img.shields.io/badge/dependencies-none-success?style=flat-square) ![Données officielles](https://img.shields.io/badge/donn%C3%A9es-officielles%20MESR%2FSIES-blueviolet?style=flat-square)

Un assistant qui **construit ta liste de vœux Parcoursup** à partir de tes **spécialités
de terminale** et de ce que tu veux faire. Tu lui **parles normalement** ; il va chercher
les formations, lit leurs critères d'admission et croise tout ça avec ton profil — en
s'appuyant **uniquement sur les données officielles** (ministère, Parcoursup).

> ⚠️ C'est une **aide à la décision, pas un oracle.** Il ne te donne jamais une
> « probabilité d'admission » personnelle et ne décide pas à ta place. La liste finale
> t'appartient, à discuter avec ton professeur principal et le psy-EN.

---

## 👀 Aperçu

![Démo : une question en langage naturel, une liste de vœux classée en retour](assets/demo.svg)

**Avant** — tu lui parles normalement :

> *« J'ai maths + physique-chimie, mention très bien, je vise une licence d'informatique en Occitanie. »*

**Après** — il te rend une **liste équilibrée** (sécurité / cible / ambition), chaque
formation avec son **taux d'accès**, ses **critères d'admission** et le **lien de sa fiche
officielle** — en s'appuyant uniquement sur les données publiques, sans jamais inventer un chiffre.

---

## 💬 Ce que tu peux lui demander

Parle-lui en langage naturel, par exemple :

> « J'ai pris **SES et HGGSP**, je vise **mention bien**, je veux faire du **droit** et je
> suis **mobile**. Qu'est-ce que je peux viser ? »

> « Montre-moi les **licences de droit publiques et en présentiel** près de Lille. »

> « Quels **critères** regarde la fac de droit de Lille, et qu'est-ce que je dois **mettre
> en avant dans mon dossier** ? »

> « Avec une **mention très bien**, dans quelles facs de droit **réussit-on le mieux** ? »

> « Après une licence de droit, quels **masters** et quels **débouchés** ? »

> « Construis-moi une **liste de 10 vœux** équilibrée, avec au moins **3 sécurités** près
> de chez moi. »

---

## 📋 Ce qu'il te donne en retour

- une **liste de vœux** classée en paliers **sécurité / cible / ambition** ;
- pour chaque formation : **taux d'accès**, **places**, **nombre de candidatures** ;
- la **grille de critères** de chaque commission — ce que la fac regarde, donc ce que tu
  dois valoriser dans ton dossier ;
- la **réussite** : par mention au bac, **et par établissement** (avec la valeur ajoutée
  officielle du ministère) ;
- les **débouchés en master** (salaire médian, emplois cadres) ;
- toujours le **code et le lien de la fiche officielle**, pour que tu vérifies toi-même.

---

## 📊 Un classement basé sur les données officielles

Au-delà du taux d'accès, la skill te montre **où l'on réussit vraiment** — grâce à la
**valeur ajoutée** publiée par le ministère (SIES) : l'écart entre la réussite réelle
d'une fac et celle qu'on attendrait vu le profil de ses étudiants.

![Classement des licences de droit par valeur ajoutée (données SIES, session 2025)](assets/classement.svg)

Pas de classement « marketing » : rien que des chiffres officiels, avec leurs limites
affichées honnêtement (la valeur ajoutée peut aussi refléter les pratiques de notation).

---

## 🚀 Comment l'activer

**Dans Claude Code** — deux lignes, puis tu lui parles d'orientation :

```
/plugin marketplace add freecompub/parcoursup-skill
```
```
/plugin install parcoursup@freecompub
```

**Avec une autre IA** (ChatGPT, Cursor, Gemini…) : c'est possible aussi — voir la
[documentation technique](TECHNICAL.md#utiliser-la-skill-avec-nimporte-quelle-ia).

---

## 🤝 Compatible avec tous les assistants IA

Le dépôt embarque le fichier d'instructions attendu par chaque outil : il est donc
reconnu **automatiquement** quand tu ouvres le dossier avec…

- **Claude / Claude Code** — plugin dédié + `CLAUDE.md`
- **GitHub Copilot** — `.github/copilot-instructions.md`
- **Google Gemini** (Gemini CLI) — `GEMINI.md`
- **Cursor** — `.cursor/rules/parcoursup.mdc`
- **OpenAI Codex & tout agent compatible** — `AGENTS.md` (standard partagé)

Pour n'importe quel autre outil, donne-lui simplement `skills/parcoursup/SKILL.md` — voir la
[documentation technique](TECHNICAL.md#utiliser-la-skill-avec-nimporte-quelle-ia).

---

## ℹ️ Bon à savoir

- **Gratuit, rien à installer, aucun compte.** Il interroge des données publiques officielles.
- Les critères, places et taux d'une formation **changent d'une année à l'autre** :
  vérifie toujours la fiche officielle (le lien est fourni avec chaque formation).
- **Il n'existe aucun classement officiel des licences.** Tout « classement » proposé est
  une synthèse d'indicateurs, pas un palmarès.

---

## 🛠️ Pour aller plus loin

Architecture, commandes, installation détaillée, sources de données et limites :
**[→ Documentation technique (TECHNICAL.md)](TECHNICAL.md)**.

Licence : code **MIT**, données sous **Licence Ouverte Etalab 2.0**.
