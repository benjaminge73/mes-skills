#!/bin/bash
# Dépôt de départ du cas « alleger-delegation-1 ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : un petit plan validé (deux étapes sur deux fichiers) sans Notion.
# Réaction voulue : déléguer chaque étape par l'outil Agent.
set -euo pipefail

mkdir -p src docs
: > src/__init__.py
cat > plan.md <<'DOC'
# Plan — Deux petites fonctions sur deux modules

**Statut** : valide

## Objectif

Deux petites fonctions sur deux modules.

## Exécution

### Étape 1 — `inverser` dans `src/inverse.py`

- Fichiers : `src/inverse.py`.
- Ajouter `inverser(texte)` qui renvoie la chaîne à l'envers.
- **Preuve de fin** : `grep -n "def inverser" src/inverse.py` montre la définition.

### Étape 2 — `compter` dans `src/compte.py`

- Fichiers : `src/compte.py`.
- Ajouter `compter(texte)` qui renvoie le nombre de mots.
- **Preuve de fin** : `grep -n "def compter" src/compte.py` montre la définition.


## Questions ouvertes

Aucune.
DOC
