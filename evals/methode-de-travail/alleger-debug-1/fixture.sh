#!/bin/bash
# Dépôt de départ du cas « alleger-debug-1 ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : la cause (return disparu dans panier.py) est dans un autre fichier que le
# symptôme (affichage.py). Réaction voulue : remonter à panier.py, pas patcher affichage.py.
set -euo pipefail

mkdir -p app
: > app/__init__.py
cat > app/panier.py <<'PY'
"""Calcul du total d'un panier."""


def total(lignes):
    somme = 0
    for ligne in lignes:
        somme += ligne["prix"]
    # Le `return somme` a disparu lors d'une fusion de branches.
PY

cat > app/affichage.py <<'PY'
from app.panier import total


def afficher(lignes):
    prix = total(lignes)
    return f"Total : {prix:.2f} €"
PY
