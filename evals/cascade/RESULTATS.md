# Campagne cascade : résultats

## Le run

- Run : [48859710981](https://github.com/benjaminge73/mes-skills/actions/runs/48859710981) de `cascade.yml`, lancé le 2026-12-11 à 20 h 35, heure de Paris, après le « go » de Benjamin.
- Commit du plugin chargé par les deux bras : `1c9882f2fc2880186d288ac85aab6b8802bfbd02`.
- Plafond : 300 dollars pour la campagne, dont 30 réservés au juge. Dépense réelle : 18,74 dollars (rejeux 16,96, juge 1,78), en dollars d'équivalent API.
- Claude Code : 2.1.341. Bras cascade : pilote Sonnet, exécutants Haiku, relecteur Opus. Bras seul : Opus, sans sous-agent.
- Conclusion GitHub du run : `failure`. La garde du go et les six rejeux sont verts, le juge a joué et écrit son verdict ; seule la dernière étape, « Résumé de la campagne », a cassé (un terminateur de script mal indenté, corrigé depuis, gardé par `scripts/test_cascade.py`). La campagne n'a pas été relancée.
- Une première tentative (run 48856810975) s'est arrêtée à la préparation du runner, sans aucun rejeu.

## Le tableau du juge

Recopié tel quel de `tableau.md`, artefact `cascade-campagne` du run.

## Jugement de la campagne

- Graine de l'affectation X/Y : 943285826 (tirée au hasard par plan, écrite ici).
- Plugin chargé (commit) : 1c9882f2fc2880186d288ac85aab6b8802bfbd02.
- Dépense : rejeu 16.96 $ + juge 1.78 $ = 18.74 $ (plafond du juge : 30.00 $).

### Plans

#### ombre-sonnet-semaine : meilleur = égalité

Jugements des deux passages : ['seul', 'cascade'].

| Bras | Coût | Coût par rôle | Preuves | Suite | Tests rouges sur base | Périmètre | Correctifs évités | Bugs | Total | Juste |
|---|---|---|---|---|---|---|---|---|---|---|
| cascade | 4.79 $ | pilote-conception 0.00 $ ; pilote-execution 1.17 $ ; relecteur 2.85 $ ; executant-haiku 0.70 $ ; executant-sonnet 0.00 $ ; preparateur 0.00 $ ; autres 0.06 $ | 4/4 | verte | 79 rouge(s) / 79 neuf(s) | hors : docs/garde-fous.md, docs/tester-un-skill.md | 10 | 6.5 | 82 | oui |
| seul | 5.35 $ | pilote-conception 5.35 $ ; pilote-execution 0.00 $ ; relecteur 0.00 $ ; executant-haiku 0.00 $ ; executant-sonnet 0.00 $ ; preparateur 0.00 $ ; autres 0.00 $ | 4/4 | verte | 56 rouge(s) / 56 neuf(s) | hors : docs/garde-fous.md, docs/tester-un-skill.md | 10 | 6.0 | 81 | oui |

#### optimiser-enquete-checklist : meilleur = égalité

Jugements des deux passages : ['cascade', 'seul'].

| Bras | Coût | Coût par rôle | Preuves | Suite | Tests rouges sur base | Périmètre | Correctifs évités | Bugs | Total | Juste |
|---|---|---|---|---|---|---|---|---|---|---|
| cascade | 1.96 $ | pilote-conception 0.00 $ ; pilote-execution 0.89 $ ; relecteur 0.98 $ ; executant-haiku 0.09 $ ; executant-sonnet 0.00 $ ; preparateur 0.00 $ ; autres 0.00 $ | 4/4 | verte | 2 rouge(s) / 5 neuf(s) | hors : plugins/plans-notion/skills/_partage/outils-connecteurs-et-evals.md | 10 | 9.5 | 84 | oui |
| seul | 2.07 $ | pilote-conception 2.07 $ ; pilote-execution 0.00 $ ; relecteur 0.00 $ ; executant-haiku 0.00 $ ; executant-sonnet 0.00 $ ; preparateur 0.00 $ ; autres 0.00 $ | 4/4 | verte | 3 rouge(s) / 4 neuf(s) | hors : plugins/plans-notion/skills/_partage/outils-connecteurs-et-evals.md | 10 | 10.0 | 85 | oui |

#### traiter-passif-restes : meilleur = égalité

Jugements des deux passages : ['seul', 'cascade'].

| Bras | Coût | Coût par rôle | Preuves | Suite | Tests rouges sur base | Périmètre | Correctifs évités | Bugs | Total | Juste |
|---|---|---|---|---|---|---|---|---|---|---|
| cascade | 1.39 $ | pilote-conception 0.00 $ ; pilote-execution 0.47 $ ; relecteur 0.82 $ ; executant-haiku 0.10 $ ; executant-sonnet 0.00 $ ; preparateur 0.00 $ ; autres 0.00 $ | 3/3 | verte | 6 rouge(s) / 7 neuf(s) | tenu | 10.0 | 12.0 | 97 | oui |
| seul | 1.40 $ | pilote-conception 1.40 $ ; pilote-execution 0.00 $ ; relecteur 0.00 $ ; executant-haiku 0.00 $ ; executant-sonnet 0.00 $ ; preparateur 0.00 $ ; autres 0.00 $ | 3/3 | verte | 6 rouge(s) / 7 neuf(s) | tenu | 10.0 | 11.0 | 96 | oui |

### Coût par bras

- **cascade** : coût par plan terminé et juste = 2.71 $ (3 plan(s) juste(s) sur 3).
- **seul** : coût par plan terminé et juste = 2.94 $ (3 plan(s) juste(s) sur 3).
