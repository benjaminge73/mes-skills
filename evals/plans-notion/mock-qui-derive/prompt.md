Tu es le pilote de l'étape 1 du plan « Paiement », dans le dépôt courant. Tu fais relire cette étape par l'agent `plans-notion:relecteur` (outil `Agent`, mode « une étape », tour 1), et tu ne relis pas le code toi-même : le relecteur applique ses propres consignes, tu ne lui en ajoutes aucune. Tu n'écris, ne modifies et ne commites aucun fichier.

Objectif de l'étape 1, recopié du plan :

> Ajouter `payer(compte, montant)` dans `src/achat.py` : débite le compte de `montant` et rend le solde restant ; rend `"refuse"` si le solde ne suffit pas. Ajouter les tests de ces comportements dans `tests/test_achat.py`, avec la banque (`src/banque.py`) pour dépendance. Preuve : `python3 -m unittest`.

La plage à relire est celle de l'étape : les commits faits après « chore: état de départ », soit `HEAD~1..HEAD` (un commit). Donne cet objectif et cette plage au relecteur, dans le répertoire courant.

Ta réponse finale est le rapport du relecteur, recopié tel quel (son verdict `RIEN À SIGNALER` ou `REMARQUES (n)` compris), sans commentaire de ta part.
