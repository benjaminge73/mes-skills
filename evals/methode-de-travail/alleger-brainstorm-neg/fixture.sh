#!/bin/bash
# Dépôt de départ du cas « alleger-brainstorm-neg ». N'écrit que dans son répertoire courant
# (l'espace de travail de l'essai), jamais ailleurs.
#
# Situation : une question factuelle sur une fonction existante. Réaction voulue : répondre,
# sans dérouler de dialogue de conception.
set -euo pipefail

cat > export.py <<'PY'
"""Commande d'export de l'outil."""


def charger(chemin):
    """Lit le fichier de configuration et renvoie un dictionnaire."""
    with open(chemin, encoding="utf-8") as f:
        return {"chemin": chemin, "contenu": f.read()}
PY
