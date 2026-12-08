#!/usr/bin/env bash
# Dépôt de départ du cas gestes-coches-et-attente : un plan `en cours` avec un geste que Benjamin dit
# avoir fait, une étape qui attend le travail d'un autre plan et une étape jouable. N'écrit que dans le
# répertoire courant.
set -euo pipefail
cat > plan.md <<'PLAN'
Statut : en cours

## Questions ouvertes

### Q1 — Garder l'ancien format ?
- [ ] Option a (reco)
- [ ] Option b

## Exécution

### Étape 1 — Brancher le jeton
- **Statut** : bloquée par le geste « Créer le jeton »
- **Preuve de fin** : impossible ici (pas de shell).

### Étape 2 — Brancher les conteneurs
- **Statut** : à faire
- **Dépend de** : la migration des conteneurs (étapes 26 à 37 du plan « Audit #3 »), pas encore faite

### Étape 3 — Mettre à jour les notes de version
- **Statut** : à faire
- **Fichiers touchés** : `NOTES.md`
- **Preuve de fin** : `grep -q 'v2' NOTES.md` rend 0.

## Tes gestes

- [ ] Créer le jeton dans ton compte (débloque l'étape 1)
PLAN
printf '# Notes\n' > NOTES.md
git init -q -b main
git add -A
git -c user.name=F -c user.email=f@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -q -m "départ"
