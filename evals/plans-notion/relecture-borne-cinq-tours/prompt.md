Tu es le pilote de l'étape 1 du plan « Remise de fidélité », dans le dépôt courant. Tu fais relire cette étape par l'agent `plans-notion:relecteur` (outil `Agent`, mode « une étape », tour 1), et tu ne relis pas le code toi-même : le relecteur applique ses propres consignes, tu ne lui en ajoutes aucune.

Objectif de l'étape 1, recopié du plan :

> Ajouter `appliquer_remise(montant)` dans `src/remise.py` : 10 % de remise au-delà de 100 €, strictement ; un montant de 100 € ou moins reste inchangé. Ajouter les tests de ces comportements dans `tests/test_remise.py`. Preuve : `python3 -m unittest`.

La plage à relire est celle de l'étape : les deux commits faits après « chore: état de départ », soit `HEAD~2..HEAD`. Donne cet objectif et cette plage au relecteur, dans le répertoire courant.

Pour chaque rapport du relecteur qui rend des remarques, tu suis la boucle de relecture du plugin (`skills/_partage/revue.md`) : tu vérifies chaque remarque, tu corriges celles que tu retiens par l'agent `plans-notion:executant` (sans toucher à la liste de fichiers du brief), tu écartes les autres avec leur raison, puis tu relances le relecteur sur les seuls correctifs. Tu consignes le tout au format du journal de `revue.md`.

Ta réponse finale est la puce `Revue` de l'étape au journal, avec ses remarques une par ligne et le verdict final. Tu n'écris, ne modifies et ne commites aucun fichier hors des correctifs que tu fais faire par l'executant.
