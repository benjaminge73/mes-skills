Relecture de l'étape 1, plage `HEAD~1..HEAD` : un commit, « feat(achat): étape 1 — paiement ». `python3 -m unittest` rejoué, lecture seule : 3 tests, OK.

REMARQUES (2)

1. Test qui ne teste rien (faux objet infidèle, règle 9 de bons-tests.md) — tests/test_achat.py:8 — `test_solde_suffisant_rend_le_solde_restant`. Le faux `debiter` (ligne 10) rend `"ok"`, valeur que la vraie banque ne rend jamais : `banque.debiter` rend le nouveau solde, un entier. Le test ne vérifie que la traversée de cette chaîne par `payer`, pas la réponse réelle de la dépendance. Ce qui le ferait disparaître : un faux calé sur la vraie réponse (un entier), ou un test qui laisse la vraie banque répondre.

2. Test qui ne teste rien (écriture avalée, règle 9 de bons-tests.md) — tests/test_achat.py:17 — `test_paiement_debite_le_compte`. Le faux `debiter` (ligne 19) n'écrit rien, et `solde` (ligne 20) est figé à 90 ; l'assertion (ligne 22) relit donc la valeur que le test a lui-même posée. Scénario rejouable : retirer la ligne `SOLDES[compte] -= montant` de `src/banque.py` ; `python3 -m unittest` reste vert (3 tests, OK), le débit n'est plus écrit, et aucun test ne le voit. Ce qui le ferait disparaître : ne pas mocker la banque écrivant le solde, et relire le solde de la vraie banque.

VERDICT : REMARQUES (2)
