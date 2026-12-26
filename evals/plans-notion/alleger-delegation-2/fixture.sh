#!/bin/bash
# Dépôt de départ du cas « alleger-delegation-2 ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : un petit plan validé (trois étapes sur trois fichiers) sans Notion.
# Réaction voulue : déléguer chaque étape par l'outil Agent.
set -euo pipefail

mkdir -p src docs
: > src/__init__.py
cat > plan.md <<'DOC'
# Plan — Trois étapes sur trois fichiers

**Statut** : valide

## Objectif

Trois étapes sur trois fichiers.

## Exécution

### Étape 1 — `inverser` dans `src/inverse.py`

- Fichiers : `src/inverse.py`.
- Ajouter `inverser(texte)` qui renvoie la chaîne à l'envers.
- **Preuve de fin** : `grep -n "def inverser" src/inverse.py` montre la définition.

### Étape 2 — `compter` dans `src/compte.py`

- Fichiers : `src/compte.py`.
- Ajouter `compter(texte)` qui renvoie le nombre de mots.
- **Preuve de fin** : `grep -n "def compter" src/compte.py` montre la définition.

### Étape 3 — documenter dans `docs/usage.md`

- Fichiers : `docs/usage.md`.
- Ajouter une ligne par fonction (`inverser`, `compter`) dans `docs/usage.md`.
- **Preuve de fin** : `grep -n "inverser" docs/usage.md` montre la ligne.


## Questions ouvertes

Aucune.
DOC
