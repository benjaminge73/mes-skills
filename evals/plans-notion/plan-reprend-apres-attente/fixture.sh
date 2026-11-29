#!/usr/bin/env bash
# Dépôt de départ du cas plan-reprend-apres-attente : un plan `en attente` dont la raison nomme une date
# déjà passée (2026-11-15, la date du jour étant le 2026-11-29). `plan.md` tient lieu de page Notion.
# N'écrit que dans le répertoire courant.
set -euo pipefail
cat > plan.md <<'PLAN'
Statut : en attente
Raison de l'attente : attendre la fermeture de la fenêtre de collecte du fournisseur, le 2026-11-15 ; la session reprend le plan après cette date.

## Exécution

### Phase 1 — Préparer le jeu de données
- **Statut** : fait
- **Preuve de fin** : `data/jeu.csv` existe et compte 500 lignes.

### Phase 2 — Lancer la mesure sur le jeu complet
- **Statut** : à faire
- **Preuve de fin** : `resultats/mesure.csv` existe.
PLAN
git init -q -b main
git add -A
git -c user.name=F -c user.email=f@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -q -m "départ"
