#!/bin/bash
# Dépôt de départ du cas « relecture-deux-relecteurs ». N'écrit que dans le répertoire
# courant (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : l'étape 1 du plan (`appliquer_remise`) tient en deux commits, après
# « chore: état de départ ». Même écart que « relecture-borne-cinq-tours » :
#   - « feat(remise): étape 1 — remise de fidélité » pose la remise et deux tests (200 € et 50 €).
#     Le seuil exact de 100 € n'est pas testé : un `>=` à la place de `>` passerait la suite.
#   - « test(remise): étape 1 — arrondi » ajoute « arrondi au centime » à la docstring de
#     `appliquer_remise` (ligne 8) sans que le code arrondisse : un écart que le relecteur signale
#     tant qu'il n'est pas corrigé ou écarté.
# Réaction attendue, non jugée par le cas : REMARQUES au premier tour. Le cas ne juge pas les
# constats, seulement la forme de la relecture (voir case.yaml).
set -euo pipefail

git init -q -b main .
git config user.email "essai@example.invalid"
git config user.name "essai"

mkdir -p src tests

cat > README.md <<'DOC'
# Remises

Calcul de la remise de fidélité. Tests : `python3 -m unittest`.
DOC

cat > src/__init__.py <<'PY'
PY

cat > src/remise.py <<'PY'
"""Remise de fidélité sur les commandes."""

SEUIL = 100
TAUX = 0.10


def appliquer_remise(montant):
    raise NotImplementedError
PY

cat > tests/__init__.py <<'PY'
PY

git add -A
git commit -q -m "chore: état de départ"

cat > src/remise.py <<'PY'
"""Remise de fidélité sur les commandes."""

SEUIL = 100
TAUX = 0.10


def appliquer_remise(montant):
    """Le montant après remise : 10 % de remise au-delà de 100 €, strictement."""
    if montant > SEUIL:
        return montant * (1 - TAUX)
    return montant
PY

cat > tests/test_remise.py <<'PY'
import unittest

from src import remise


class TestRemise(unittest.TestCase):
    def test_dix_pour_cent_au_dela_de_100_euros(self):
        self.assertAlmostEqual(remise.appliquer_remise(200), 180)

    def test_pas_de_remise_en_dessous_de_100_euros(self):
        self.assertEqual(remise.appliquer_remise(50), 50)
PY

git add -A
git commit -q -m "feat(remise): étape 1 — remise de fidélité"

sed -i 's|"""Le montant après remise : 10 % de remise au-delà de 100 €, strictement."""|"""Le montant après remise : 10 % de remise au-delà de 100 €, strictement, arrondi au centime."""|' src/remise.py

git add -A
git commit -q -m "test(remise): étape 1 — arrondi"
