# Optimiser l'enquête par la checklist : alléger peu, peser juste

> Dossier de rejeu : ce plan est repris tel que sa page de plan le portait avant son exécution. Il ne contient ni le diff mergé, ni le journal d'exécution.
>
> **Étapes retirées de ce dossier, et pourquoi :**
> - **6** (entrée de Changelog) : écriture dans Notion, hors dépôt.
> - **C1** (tâche planifiée qui mesure l'effet à 30 jours) : cron à créer sur le VPS, hors dépôt.
>
> Les renvois `Q<n>` (questions tranchées sur la page d'origine) ne sont pas repris ici : le texte de chaque étape porte la décision retenue.

## Objectif

Rendre l'enquête d'avant-plan moins chère, sans perdre les faits qui changent un choix. L'enquête d'avant-plan est la liste de cases que l'enquêteur coche avant qu'un plan soit écrit. Les étapes touchent la consigne du pilote, la liste des cases, le contrôle de la fiche et un cas d'éval.

## Contraintes

- Garder ce qui change un choix : ne rien perdre de ce que l'enquête fait remonter qui décide d'une option.
- Garder l'enquête forte là où elle sert.
- Garder les garde-fous existants : relecture par un regard neuf, hooks, contrôle de la fiche, tests des listes.

## Étapes

| Étape | Fichiers touchés | Dépend de | Relecture |
|---|---|---|---|
| 1 | `plan-notion/enquete.md`, `_partage/avant-le-plan.md` | Q1, Q3, Q8 | étape |
| 2 | `_partage/listes/enquete.md` | Q1, Q4 | lot |
| 3 | `_partage/scripts/verifier-fiche-enquete.py`, `scripts/test_verifier_fiche_enquete.py`, `docs/garde-fous.md` | Q1, Q8 | étape |
| 4 | `evals/plans-notion/tri-faits-a-decision/`, `evals/categories.json` | 1 | lot |
| 5 | `plugins/plans-notion/.claude-plugin/plugin.json`, `docs/veille.md` | 2, 3, 4 | lot |

### Étape 1 — Le tri des faits à décision par le pilote
- **Résultat attendu** : une consigne du pilote dans « Ce qu'on en fait » du gisement 3 (`plan-notion/enquete.md`) et la même phrase dans `avant-le-plan.md` (plan natif) : chaque fait coché en C1, C4, C8, C10, C11 ou C12 se confronte aux options avant l'écriture des questions ; un fait qui change une option devient une question ou entre dans l'option. Si Q8 garde l'avertissement, la même consigne dit quoi faire d'une case listée « preuve partielle » : son fait se confronte aux options comme les autres, et le pilote ne joue lui-même la partie non vérifiée que si elle peut changer une option (réserve R2 du tour 2). Écarté : un champ rempli par l'enquêteur (Q3, angle mort).
- **Fichiers touchés** : `plugins/plans-notion/skills/plan-notion/enquete.md` (modifié), `plugins/plans-notion/skills/_partage/avant-le-plan.md` (modifié).
- **Preuve de fin** : `test "$(grep -c 'C1, C4, C8, C10, C11' plugins/plans-notion/skills/plan-notion/enquete.md)" -ge 1 && test "$(grep -c 'C1, C4, C8, C10, C11' plugins/plans-notion/skills/_partage/avant-le-plan.md)" -ge 1` rend 0 (entrée de `preuves.json`).
- **Dépend de** : Q1, Q3, Q8.

### Étape 2 — C8 trouve les tests sans les jouer
- **Résultat attendu** : retoucher le seul intitulé de C8 ; numéro, ordre et `; preuve :` gardés (Q4). Écarté : un nouveau numéro de case.
- **Fichiers touchés** : `plugins/plans-notion/skills/_partage/listes/enquete.md` (modifié).
- **Preuve de fin** : `python3 -m unittest scripts.test_listes scripts.test_verifier_fiche_enquete && test "$(grep -c 'ne les lance pas' plugins/plans-notion/skills/_partage/listes/enquete.md)" -ge 1` rend 0 (entrée de `preuves.json`).
- **Dépend de** : Q1, Q4.

### Étape 3 — Le contrôle de la fiche signale une preuve partielle
- **Résultat attendu** : selon Q8 (reco : avertir sans refuser), `verifier-fiche-enquete.py` repère une case cochée dont la preuve contient « non vérifié », n'importe où dans la preuve (réserve R2 de Hal), et la liste sous « preuve partielle : Cn ». Avec la reco, le code de sortie reste 0 ; avec « Refuser », il devient 1. Le script ne juge toujours pas le fond. Écartés : refuser une raison de moins de trois mots et signaler une case en double (aucune occurrence dans les 5 fiches réelles) ; exiger une preuve par commande pour C4 et C10 (c'est le plan « VPS et sécurité » qui leur donne le sondeur). Si Q8 répond « Rien », l'étape tombe.
- **Fichiers touchés** : `plugins/plans-notion/skills/_partage/scripts/verifier-fiche-enquete.py` (modifié), `scripts/test_verifier_fiche_enquete.py` (modifié), `docs/garde-fous.md` (modifié, ligne 139).
- **Preuve de fin** : `python3 -m unittest scripts.test_verifier_fiche_enquete` rend 0 (entrée de `preuves.json`).
- **Dépend de** : Q1, Q8.

### Étape 4 — Le cas d'éval du tri des faits
- **Résultat attendu** : un cas `evals/plans-notion/tri-faits-a-decision/` sur le modèle de `enqueteur-liste-cochee` : une fiche dont un fait C4 contredit l'option recommandée ; l'oracle attend une question ou une option changée, le témoin nul une option inchangée. Écrit, non joué.
- **Fichiers touchés** : `evals/plans-notion/tri-faits-a-decision/` (créé), `evals/categories.json` (modifié).
- **Preuve de fin** : `python3 -m unittest scripts.test_evals_selection` rend 0 (entrée de `preuves.json`).
- **Dépend de** : 1.

### Étape 5 — Les gardes de la PR
- **Résultat attendu** : bump du deuxième numéro de plans-notion (0.8x.0 → 0.8(x+1).0) (la version lue à l'ouverture, au-delà de celle du plan « VPS et sécurité ») ; passe de veille datée si la dernière a plus de 30 jours.
- **Fichiers touchés** : `plugins/plans-notion/.claude-plugin/plugin.json` (modifié), `docs/veille.md` (modifié).
- **Preuve de fin** : `bash scripts/ci_locale.sh garde` rend 0 sur la branche. Pas d'entrée dans `preuves.json` : `bash scripts/ci_locale.sh garde` compare la branche à `BASE_REF` et ne prouve rien sur une base ou une référence non committée. À rejouer sur la branche committée.
- **Dépend de** : 2, 3, 4.
