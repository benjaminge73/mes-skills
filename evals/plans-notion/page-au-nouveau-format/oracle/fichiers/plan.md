# [Plan] tools/export — Export JSON des commandes

<table-of-contents />

## Récap

- **Objectif** : ajouter un export JSON à `tools/export.py`, avec les mêmes colonnes et le même filtre de dates que le CSV.
- **À trancher** : rien. Le format JSON est une liste d'objets, une clé par colonne du CSV.
- **Coût** : une étape, un fichier, environ une heure.
- **Risque** : faible. Le CSV ne change pas ; seule une option nouvelle est ajoutée.
- **État** : brouillon, prêt à relire.

## Critères de réussite

- `python3 tools/export.py --format json --depuis 2026-01-01` sort une liste JSON dont les clés sont les colonnes du CSV.
- Sans `--format`, la sortie reste identique au CSV d'aujourd'hui.

## Besoins

- Le service comptable lit du JSON. Il attend les mêmes colonnes et le même filtre que le CSV.

## Exécution

### Étape 1 — Option `--format json`
- **Résultat attendu** : `tools/export.py --format json` rend une liste JSON, une entrée par commande.
- **Fichiers touchés** : `tools/export.py`
- **Preuve de fin** : `python3 -m pytest tests/test_export.py -q` rend 0.
- **Dépend de** : —

## Journal d'exécution

Ce chapitre se remplira à l'implémentation.
