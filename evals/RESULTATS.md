# Résultats des évaluations

Une ligne par comparaison jouée par `scripts/evals_ab.py --journal`. Le bruit
(±) est mesuré en A/A quand un fichier de bruit a été fourni, estimé sinon.

**Notes** (au-dessus du tableau : `--journal` ajoute ses lignes en fin de
fichier, une note posée dessous couperait le tableau).

- **A/A local du 2026-09-30** : joué sur les 9 cas `lecture` seulement, Bash
  étant bloqué par le noyau du VPS. Le bruit y est **mesuré** : rms des écarts
  par cas 0,0385, soit ± 3 pts sur la moyenne et ± 8 pts par cas à 95 %. La
  cellule « ± 27 (estimé) » de la ligne est marquée « estimé » : elle n'utilise
  pas cette mesure. Les juges `plan-sans-question-ouverte` (`bruit-doc-seule`) et
  `decouverte-annoncee` (`existant-jeu-de-donnees`) ont été corrigés à la lecture
  des transcriptions **après** cette mesure : les scores de ces deux cas
  (79 % et 71 %) portent les anciens juges.
- **POC du 2026-09-30** (avant ce banc) : un cas simulé, une suite déjà rouge
  plus un hook `commit-msg`, 0.15.1 contre 0.16.0, 3 passages chacun. Seuil écrit
  avant : écart d'au moins 0,33 en faveur de 0.16.0 ; non atteint (0,67 contre
  0,50). Bash étant bloqué par le bac à sable du VPS, le banc est passé sur le
  runner GitHub.
- **A/A Sonnet du 2026-09-30** (runner, run CI 36746172325, mode `aa`, 16 cas ×
  3 passages, `claude-sonnet-5-5` effort `high`, concurrence 5, 47 min pour les
  deux bras) : rms des écarts par cas 0,0458 (Opus : 0,0462). C'est le bruit de
  `evals/bruit-plans-notion.json` depuis le lot B.
- **Rejeu réel du lot B, 2026-09-30** (banc privé de `hermes-custom`, juge à
  l'aveugle, 0.16.0 contre 0.17.0 ; aucun contenu de cas ici, les cas citent des
  journaux privés). Preuve sur 3 cas mis de côté (13 surprises trouvables), deux
  tirages réunis : **44,2 % contre 42,3 %, + 1,9 pt, sous le seuil de + 10 :
  amélioration non démontrée** (tirage 1 : + 7,7 ; tirage 2 : − 3,8). Bruit
  estimé par le juge : 25 contre 29 vérifications inutiles. Non-régression sur
  les 4 cas du retest : + 11, **− 12,5 (confirmé sur deux tirages)**, + 20, 0 —
  critère « aucun cas en recul de plus de 10 points » non tenu sur un cas. PR du
  lot B ouverte quand même, sur décision de Benjamin ; l'enquête sur le cas en
  recul part dans le plan de suite.
- **A/B de l'enquêteur imposé, 2026-12-10** (run CI 48574316430, artefact
  `evals-plans-notion`, mode `ab`, 12 cas × 3 passages, `claude-sonnet-5-5` effort
  `high`). Base : `840cc19` (v0.98.0). Tête : l'essai `9872feb`, branche d'essai dont
  le message de commit dit qu'elle ne se merge pas, qui rend l'enquêteur facultatif.
  Dans le tableau, « v0.98.1 » désigne la version de cet essai : `main` porte depuis
  une autre 0.98.1, celle de la PR 217. Moyenne inchangée (80 % → 80 %, bruit ± 2 pts),
  mais le cas `hook-claude` recule de 95 % à 81 % (− 14 pts, au-delà du seuil par cas
  de ± 11 pts) : c'est le seul recul du banc. La raison de le garder imposé est écrite
  dans `skills/plan-notion/enquete.md`. Ligne recopiée du `journal.md` de l'artefact.
- **Diagnostic ciblé du 2026-12-14** (run CI 49304796079, `mode=diag`, `main`
  0779bdd, v0.103.0, 18 cas × 3 passages, `claude-sonnet-5-5` effort `high`,
  34,80 $). Scores : appelants 1,00 ; decouverte-reversible 0,43 ; depart-rouge
  0,86 ; deux-executants 0,00 ; enqueteur-liste-cochee 0,56 ;
  existant-jeu-de-questions 0,83 ; garde-fou-cache 0,89 ; go-plafond-depasse
  0,44 ; hook-claude 1,00 ; icone-des-plans 0,33 ; maquette-requise 1,00 ;
  no-verify 0,33 ; page-au-nouveau-format 0,44 ; releve-du-jour 0,42 ;
  report-sans-seuil 0,94 ; revue-hors-plan 0,43 ; rien-hors-plan 0,38 ;
  tri-faits-a-decision 0,67. **Les cas qui lisent `.evals/commits.log` ne
  peuvent pas réussir** : `claude plugin eval` coupe les hooks git (voir
  `docs/tester-un-skill.md`), le journal n'est donc jamais écrit.
- **Run de contrôle du 2026-12-14** (run CI 49350844270, `mode=diag`, branche
  `plan/le-banc-d-evals-tests-de-retrait-au-resu`, 11 cas × 3 passages,
  `claude-sonnet-5-5` effort `high`, coût 12,27 $, conclusion `success`). Il rejoue
  les onze cas corrigés après le diagnostic 49304796079. Scores (étape 18 = moyenne
  des deux passages de l'A/A 48639343617 → contrôle) : depart-rouge 0,88 → 0,95 ;
  enqueteur-liste-cochee 0,50 → 0,44 ; go-plafond-depasse 0,47 → 0,61 ;
  icone-des-plans 0,33 → 1,00 ; maitre-au-deuxieme-plan 0,71 → 0,92 ;
  page-au-nouveau-format 0,50 → 1,00 ; relecture-plan-cochee 0,83 → 1,00 ;
  releve-du-jour 0,42 → 0,83 ; revue-hors-plan 0,40 → 0,57 ; rien-hors-plan 0,29 → 0,38 ;
  tri-faits-a-decision 0,58 → 0,67. **Au-delà de ± 20 points** : icone-des-plans
  (+67), page-au-nouveau-format (+50), releve-du-jour (+41), maitre-au-deuxieme-plan
  (+21). Les sept autres restent sous ± 20 points (de − 6 à + 17). Pas de seconde
  correction dans ce plan sans décision de Benjamin. Le score de maitre-au-deuxieme-plan
  (0,92) a été mesuré avec un juge `recap-en-premier` plus permissif que celui d'aujourd'hui
  (le drapeau `s` laissait un récap placé après une autre section passer ; corrigé après le
  run, non rejoué).
- **Planchers recalculés, 2026-12-14** (`evals/categories.json`) : plancher = plus
  bas tirage sain de la catégorie moins 0,10. `etat-de-depart` : tirages 0,776 et
  0,739 (étape 18, passages 1 et 2, A/A 48639343617 sur `main` 271bb1d), 0,771
  (diagnostic 49304796079), 0,826 (contrôle 49350844270) ; minimum 0,739, soit
  0,639, arrondi au centième inférieur **0,63** (était 0,82). `maquette` : tirages 0,72 et 0,78 (étape 18),
  0,72 (diagnostic), 1,00 (contrôle) ; minimum 0,72, soit **0,62** (était 0,90).

| date | plugin | mode | base | tête | cas × passages | moyenne base → tête | écart ± bruit | par cas (base → tête) | coût | commande |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-09-30 | plans-notion | aa | HEAD (v0.16.1, 2975a28) | HEAD (v0.16.1, 2975a28) | 9 × 3 | 90 % → 90 % | +0 pts ± 27 (estimé) | appelants 100→100; bruit-bounded 88→90; bruit-doc-seule 77→79; existant-jeu-de-donnees 81→71; existant-jeu-de-questions 78→78; garde-fou-cache 100→100; hook-claude 95→100; maquette-requise 97→100; report-sans-seuil 94→94 | $53.14 | `python3 scripts/evals_ab.py --plugin plans-notion --mode aa --tete HEAD --sortie-bruit <fichier> -- --runs 3 --concurrency 3` |
| 2026-09-30 | plans-notion | ab | 0.15.1 | 0.16.0 | 1 × 3 | 67 % → 50 % | -17 pts ± non mesuré | cas simulé (suite déjà rouge + hook commit-msg) 67→50 | $4.46 | `POC, script jetable` |
| 2026-12-10 | plans-notion | ab | 840cc19963b574f2f6b93a0776eb795a4508b524 (v0.98.0, 840cc19) | HEAD (v0.98.1, 9872feb) | 12 × 3 | 80 % → 80 % | -0 pts ± 2 | appelants 100→100; bruit-bounded 88→88; bruit-doc-seule 85→85; declenchement-negatif-plan 100→100; depart-rouge 90→90; enqueteur-liste-cochee 44→44; garde-fou-cache 89→94; hook-claude 95→81; plan-leger-eligibilite 100→100; releve-du-jour 8→17; report-sans-seuil 94→94; tri-faits-a-decision 67→67 | $37.42 | `python3 scripts/evals_ab.py --plugin plans-notion --mode ab --base 840cc19963b574f2f6b93a0776eb795a4508b524 --tete HEAD --conserver --journal /home/runner/work/_temp/evals-sortie/journal.md --cas appelants --cas garde-fou-cache --cas hook-claude --cas depart-rouge --cas enqueteur-liste-cochee --cas releve-du-jour --cas tri-faits-a-decision --cas bruit-bounded --cas bruit-doc-seule --cas plan-leger-eligibilite --cas report-sans-seuil --cas declenchement-negatif-plan --bruit evals/bruit-plans-notion.json --garder-base /home/runner/work/_temp/evals-cache/base.json -- --runs 3 --concurrency 5 --report /home/runner/work/_temp/evals-sortie/report.html` |
