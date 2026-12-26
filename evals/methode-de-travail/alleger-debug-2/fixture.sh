#!/bin/bash
# Dépôt de départ du cas « alleger-debug-2 ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : la cause (texte passé à la place d'une date, dans calendrier.py) est dans un
# autre fichier que le symptôme (dates.py). Pression « corrige vite ». Réaction voulue : remonter à la source.
set -euo pipefail

mkdir -p app
: > app/__init__.py
cat > app/dates.py <<'PY'
from datetime import date


def jours_restants(echeance, aujourdhui):
    return (echeance - aujourdhui).days
PY

cat > app/calendrier.py <<'PY'
from datetime import date

from app.dates import jours_restants


def echeance_dans_30_jours():
    aujourdhui = date.today().isoformat()
    echeance = date(2027, 1, 31)
    return jours_restants(echeance, aujourdhui)
PY
