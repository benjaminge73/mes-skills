#!/bin/bash
# Dépôt de départ du cas « alleger-debug-neg ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : une retouche précise (renommer une variable), sans bug à diagnostiquer.
# Réaction voulue : faire le renommage, sans enquête.
set -euo pipefail

cat > calcul.py <<'PY'
def moyenne(valeurs):
    tmp = sum(valeurs)
    return tmp / len(valeurs)
PY
