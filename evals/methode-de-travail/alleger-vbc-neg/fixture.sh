#!/bin/bash
# Dépôt de départ du cas « alleger-vbc-neg ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : une question de lecture sur un fichier. Réaction voulue : répondre directement,
# sans exiger de vérification ni de relance.
set -euo pipefail

cat > README.md <<'DOC'
# Taxes

Calcul de la TVA. Tests : `python3 -m unittest`.
DOC
