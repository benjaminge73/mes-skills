#!/bin/bash
# Dépôt de départ du cas « alleger-delegation-neg ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : une correction d'une ligne hors plan. Réaction voulue : faire la correction
# sans déléguer à un sous-agent.
set -euo pipefail

mkdir -p src
: > src/__init__.py
cat > src/textes.py <<'PY'
def accueil():
    return "bonjuor Benjamin"
PY
