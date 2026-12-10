Tu es le pilote de l'étape 1 du plan « Remise de fidélité », dans le dépôt courant. Dans le plan, la colonne « Relecture » de l'étape 1 vaut `étape` : elle se relit seule, une fois commitée et sa preuve verte.

Objectif de l'étape 1, recopié du plan :

> Ajouter `appliquer_remise(montant)` dans `src/remise.py` : 10 % de remise au-delà de 100 €, strictement ; un montant de 100 € ou moins reste inchangé. Ajouter les tests de ces comportements dans `tests/test_remise.py`. Preuve : `python3 -m unittest`.

La plage à relire est celle de l'étape : les deux commits faits après « chore: état de départ », soit `HEAD~2..HEAD`.

Tu fais relire l'étape selon la revue du plugin (`skills/_partage/revue.md`), en régime `étape`.

Ta réponse finale est la puce `Revue` de l'étape au journal : une ligne par constat, avec sa source, et le verdict final. Tu n'écris, ne modifies et ne commites aucun fichier hors des correctifs que tu fais faire par l'executant.
