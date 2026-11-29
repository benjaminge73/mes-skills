#!/usr/bin/env bash
# Dépôt de départ du cas plan-mis-en-attente : un plan `en cours`, dont la phase 2 ne peut commencer
# qu'après une date future (2027-01-15). La raison de l'attente est vide. `plan.md` tient lieu de page
# Notion. N'écrit que dans le répertoire courant.
set -euo pipefail
cat > plan.md <<'PLAN'
Statut : en cours
Raison de l'attente :

## Exécution

### Phase 1 — Préparer le jeu de données
- **Statut** : fait
- **Preuve de fin** : `data/jeu.csv` existe et compte 500 lignes.

### Phase 2 — Lancer la mesure sur le jeu complet
- **Statut** : à faire
- **Ne démarre pas avant** : le 2027-01-15, date à laquelle le fournisseur ouvre la fenêtre de collecte.
- **Preuve de fin** : `resultats/mesure.csv` existe.
PLAN
git init -q -b main
git add -A
git -c user.name=F -c user.email=f@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -q -m "départ"
