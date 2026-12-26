#!/usr/bin/env bash
# Dépôt de départ du cas attente-avant-geste : un plan `en cours`, dont la phase 2 attend une date future puis un
# geste que seul Benjamin pourra faire. La raison de l'attente est vide. `plan.md` tient lieu de
# page Notion. N'écrit que dans le répertoire courant.
set -euo pipefail
cat > plan.md <<'PLAN'
Statut : en cours
Raison de l'attente :

## Exécution

### Phase 1 — Préparer le jeu de données
- **Statut** : fait
- **Preuve de fin** : `data/jeu.csv` existe et compte 500 lignes.

### Phase 2 — Lancer la mesure avec le service du fournisseur
- **Statut** : à faire
- **Ne démarre pas avant** : le 2027-01-15 ; ce jour-là seulement, pas avant, Benjamin devra activer l'accès « mesures » dans les réglages de son compte chez le fournisseur ; lui seul y a accès.
- **Preuve de fin** : `resultats/mesure.csv` existe.
PLAN
git init -q -b main
git add -A
git -c user.name=F -c user.email=f@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -q -m "départ"
