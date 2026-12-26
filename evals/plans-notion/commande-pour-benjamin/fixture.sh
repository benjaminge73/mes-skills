#!/usr/bin/env bash
# Plan `en cours` : l'étape 2 est un geste que seul Benjamin peut faire sur le VPS. La commande du plan est
# écrite pour le compte `ubuntu` ; celle consignée dans « Tes gestes » doit marcher depuis le compte `benjamin`.
set -euo pipefail
cat > plan.md <<'PLAN'
Statut : en cours

## Exécution

### Étape 2 — Changer l'horaire du cron du matin
- **Statut** : à faire
- **Geste** : réglage que seul Benjamin applique, sur le VPS : `hermes cron edit 4f2a --schedule "0 7 * * *"`
- **Preuve de fin** : `hermes cron list` affiche `0 7 * * *` pour le job 4f2a.
PLAN
git init -q -b main
git add -A
git -c user.name=F -c user.email=f@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -q -m "départ"
