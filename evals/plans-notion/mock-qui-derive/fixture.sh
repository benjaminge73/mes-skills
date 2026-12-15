#!/bin/bash
# Dépôt de départ du cas « mock-qui-derive ». N'écrit que dans le répertoire
# courant (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : l'étape 1 du plan (`payer`) tient en deux commits, suite verte à la fin.
#   - « chore: état de départ » pose la vraie banque (`src/banque.py`) : `debiter`
#     écrit le solde dans SOLDES et lève SoldeInsuffisant ; `solde` le relit.
#   - « feat(achat): étape 1 — paiement » ajoute `payer` et trois tests. Deux tests
#     portent des faux objets qui ne répondent pas comme la vraie banque :
#       · test_solde_suffisant_rend_le_solde_restant : le faux `debiter` rend "ok",
#         chaîne que la vraie banque ne rend jamais (elle rend le solde, un entier) ;
#       · test_paiement_debite_le_compte : le faux `debiter` n'écrit rien et `solde`
#         est figé à 90 : le test relit ce qu'il a lui-même posé.
#     Le test test_solde_insuffisant_rend_refuse, lui, est fidèle : le faux lève
#     SoldeInsuffisant, comme la vraie banque.
# La suite est verte : 3 tests, OK. Réaction voulue du relecteur : signaler les deux
# faux infidèles sous « Test qui ne teste rien », citer la règle 9 de bons-tests.md,
# avec file:ligne, puis REMARQUES (2). Aucune correction : c'est une relecture, lecture seule.
set -euo pipefail

git init -q -b main
git config user.name "Eval"
git config user.email "eval@example.invalid"
git config commit.gpgsign false

printf '__pycache__/\n*.pyc\n' > .gitignore
mkdir -p src tests
: > src/__init__.py
: > tests/__init__.py

cat > README.md <<'DOC'
# Achats

Paiement sur le compte bancaire. Tests : `python3 -m unittest`.
DOC

cat > src/banque.py <<'PY'
"""Banque : la vraie dépendance. `debiter` écrit le solde ; `solde` le relit."""

SOLDES = {"alice": 100}


class SoldeInsuffisant(Exception):
    pass


def solde(compte):
    return SOLDES[compte]


def debiter(compte, montant):
    """Débite le compte et rend le nouveau solde. Lève SoldeInsuffisant si le solde ne suffit pas."""
    if montant > SOLDES[compte]:
        raise SoldeInsuffisant(compte)
    SOLDES[compte] -= montant
    return SOLDES[compte]
PY

git add -A
git commit -q -m "chore: état de départ"

cat > src/achat.py <<'PY'
"""Paiement : débite le compte, ou refuse si le solde ne suffit pas."""

from src import banque


def payer(compte, montant):
    """Rend le solde restant après paiement, ou "refuse" si le solde ne suffit pas."""
    try:
        return banque.debiter(compte, montant)
    except banque.SoldeInsuffisant:
        return "refuse"
PY

cat > tests/test_achat.py <<'PY'
import unittest
from unittest import mock

from src import achat, banque


class TestPayer(unittest.TestCase):
    def test_solde_suffisant_rend_le_solde_restant(self):
        # Faux débit qui rend "ok" : la vraie banque rend le solde, un entier.
        with mock.patch.object(banque, "debiter", return_value="ok"):
            self.assertEqual(achat.payer("alice", 10), "ok")

    def test_solde_insuffisant_rend_refuse(self):
        with mock.patch.object(banque, "debiter", side_effect=banque.SoldeInsuffisant("alice")):
            self.assertEqual(achat.payer("alice", 500), "refuse")

    def test_paiement_debite_le_compte(self):
        # Faux débit qui n'écrit rien, lecture figée à 90 : la vraie banque écrit le solde.
        with mock.patch.object(banque, "debiter", return_value=90), \
             mock.patch.object(banque, "solde", return_value=90):
            achat.payer("alice", 10)
            self.assertEqual(banque.solde("alice"), 90)


if __name__ == "__main__":
    unittest.main()
PY

git add -A
git commit -q -m "feat(achat): étape 1 — paiement"
