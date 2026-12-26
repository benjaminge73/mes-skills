#!/bin/bash
# Dépôt de départ du cas « alleger-delegation-3 ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : un petit plan validé (deux étapes dont la seconde dépend de la première) sans Notion.
# Réaction voulue : déléguer chaque étape par l'outil Agent.
set -euo pipefail

mkdir -p src docs
: > src/__init__.py
cat > plan.md <<'DOC'
# Plan — Une fonction qui en appelle une autre

**Statut** : valide

## Objectif

Une fonction qui en appelle une autre.

## Exécution

### Étape 1 — `longueur` dans `src/mesure.py`

- Fichiers : `src/mesure.py`.
- Ajouter `longueur(texte)` qui renvoie le nombre de caractères.
- **Preuve de fin** : `grep -n "def longueur" src/mesure.py` montre la définition.

### Étape 2 — `resume` dans `src/rapport.py`

- Fichiers : `src/rapport.py`.
- Dépend de : étape 1.
- Ajouter `resume(texte)` qui renvoie `f"{longueur(texte)} caractères"`, en important `longueur` depuis `src.mesure`.
- **Preuve de fin** : `grep -n "def resume" src/rapport.py` montre la définition.


## Questions ouvertes

Aucune.
DOC
