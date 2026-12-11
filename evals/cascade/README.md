# Campagne cascade : mesurer ce que coûte un plan rejoué

Cette campagne compare deux façons d'exécuter un même plan de travail figé :

- le bras **cascade** : le plan est exécuté par la chaîne Sonnet « délègue à Haiku, relecture
  par le relecteur » (`plans-notion:deleguer-a-haiku`) ;
- le bras **seul** : une seule session, sans sous-agent, sans skill de délégation.

Elle répond à une question : pour chaque plan, lequel des deux bras le termine proprement, et à
quel coût. Elle ne sert pas à juger une consigne ni un skill : aucun autre test ne la remplace.

## Ce qu'elle joue

Trois plans figés, dans `evals/cascade/plans/` (un dossier par plan : `plan.md`, `base`, `reference.diff`,
`bugs-connus.json`, `preuves.json`), chacun joué deux fois, une par bras : six sessions de rejeu.

Puis le juge (`evals/cascade/juger.py`) : mesures sans modèle (preuves de fin, suite du dépôt, tests
neufs, périmètre, écart au diff de référence), puis jugement à l'aveugle par l'agent
`plans-notion:evaluateur`, deux passages à l'ordre inversé. Barème sur 100. Un bras est « juste » si sa mesure est valide, si toutes les
preuves de fin passent, si la suite du dépôt est verte, et si le juge ne relève aucun défaut
bloquant. Le coût par plan terminé et juste sort par bras.

Le workflow `.github/workflows/cascade.yml` joue la campagne sur un runner GitHub jetable. Il n'y a
pas d'autre voie : on ne lance pas `rejouer.py` ni `juger.py` à la main pour une campagne.

## Comment la lancer

Commande exacte, depuis un poste où `gh` est connecté au dépôt :

```
gh workflow run cascade.yml -f plafond=300 -f confirmation='go de Benjamin'
```

Conditions, toutes requises :

- **Le « go de Benjamin » vient de Benjamin, dans son message qui lance la campagne.** Un « go »
  donné pour exécuter un plan ne vaut pas. Le premier pas du workflow compare la confirmation au
  texte exact `go de Benjamin` ; sinon rien ne part et aucune dépense n'est faite.
- **Seul un lancement à la main**, par Benjamin ou par la session du bot qui relaie ses ordres
  (garde d'acteur du job `valider`). Le workflow ne se déclenche sur aucun push, aucune PR, aucun
  cron : `workflow_dispatch` seul.
- **Hors sessions pilotées.** Une session de plan, ou Hermes, ne lance pas la campagne d'elle-même.
- **Fenêtre : le soir, vers 21 h, heure de Paris.** Le soir même, avant de lancer, relire
  `hermes cron list` : les horaires ci-dessous datent de la rédaction de cette page, pas de la
  nuit à venir. À la rédaction, les crons à modèle tournent à 02 h 05, 03 h 00, 03 h 10, 03 h 45,
  05 h 40 et 06 h 00, heure de Paris.
- **La campagne chevauche les crons de la nuit.** Une campagne lancée vers 21 h dure sans doute
  au-delà de 02 h 05 : elle partage alors le quota de l'abonnement avec les crons de 02 h à 06 h,
  qui le consomment en même temps. Ce chevauchement est accepté par le « go » de Benjamin ; son
  message de lancement doit le nommer. Ce qui protège tout le monde, c'est l'arrêt au premier refus
  de quota (voir « Les états » plus bas) : dès qu'un bras se voit refuser le quota, la campagne
  s'arrête et ne le redemande plus.
- **Durée inconnue.** C'est la première campagne : personne ne sait encore combien de temps elle
  prend. Chaque bras tient au plus 4 h (délai de la session), et son job est borné à 300 minutes ;
  le juge est borné à 360 minutes. Six bras à la suite et le juge peuvent donc durer, au pire,
  36 heures. Le suivi se fait dans l'onglet Actions du dépôt.
- **Arrêt manuel : « Cancel workflow »**, dans l'onglet Actions du run. L'annulation n'ouvre plus
  aucun bras ni le juge. Le bras en cours est arrêté ; sa part déjà faite doit être téléversée par
  les pas `if: always()` : ce point n'a pas encore été vérifié sur un vrai run.

## Le budget

- Le plafond total (entrée `plafond`, 300 dollars par défaut) couvre tout : rejeux et juge.
- Le juge garde une réserve de 30 dollars.
- Chaque bras reçoit `min(50 dollars, plafond total − 30 − dépense déjà constatée)`. La dépense
  constatée est lue dans les `mesure.json` déjà téléversés. Un bras dont le coût n'a pas pu être
  mesuré compte pour son plafond. Un bras sans budget n'est pas lancé (état `arret-budget`).
- **Mesure de remplacement.** Un bras lancé qui n'a pas écrit son `mesure.json` (plantage, délai du
  job) reçoit, à la fin de son job, une mesure de remplacement : `cout_usd: null` et `plafond` égal à
  son plafond. Son plafond entre donc dans le compte. Pas de remplacement pour un bras non lancé, ni
  pour un bras qui a écrit sa vraie mesure.
- **Trou connu.** Si GitHub tue le job avant ses pas `if: always()`, rien n'est écrit et la dépense de
  ce bras sort du compte. C'est pour cela que le délai de session (4 h) reste sous la borne du job (5 h).

## Les états (`etat-rejeu-<n>`)

Chaque bras écrit un état, que lisent les bras suivants et le juge :

- `ok` : le bras a tourné, ou pouvait tourner ; la chaîne continue.
- `arret-quota` : le service a refusé le quota (code 3 du lanceur), dans ce bras ou un précédent.
  La campagne s'arrête : aucun bras suivant ne part, et le juge ne rappelle pas le service épuisé.
- `arret-mesures` : les mesures des bras précédents, ou le calcul de budget, n'ont pas pu être lus.
  La campagne ne peut pas savoir ce qui part : les bras suivants ne partent pas. Le juge joue.
- `arret-budget` : le budget de ce bras est épuisé, il n'a pas été lancé. Rien ne se propage : les
  bras suivants recalculent leur budget, et le juge joue (sa réserve de 30 dollars est intacte).

Le message du service est gardé tel quel dans la sortie du job qui a reçu le refus. Il n'y a aucune
réparation automatique.

## Le quota est commun

Le quota de l'abonnement sert à Hal, aux crons et aux sessions, en même temps. Une erreur
« out of extra usage » arrête la campagne, et elle arrête aussi tout le reste : ce n'est pas un
échec de la campagne seule. Si cette erreur apparaît, ne pas relancer dans la foulée.

## Les jobs

Huit jobs, enchaînés par `needs` :

1. `valider` : garde d'acteur, go de Benjamin, plafond, et le SHA du commit lu une seule fois.
2. `rejeu-1` à `rejeu-6` : un bras chacun, dans l'ordre ombre-sonnet-semaine (cascade, seul),
   optimiser-enquete-checklist (cascade, seul), traiter-passif-restes (cascade, seul). Chacun part
   si la campagne n'est pas annulée et si le bras précédent n'a pas été sauté ; un échec de bras ne
   coupe pas la chaîne, seul l'état `arret-quota` ou `arret-mesures` l'arrête.
3. `juge` : part si la campagne n'est pas annulée. Il lit les états : après un `arret-quota`, il ne
   prépare rien et ne lance pas `juger.py` ; il téléverse les mesures seules (sans `verdict.json` ni
   `tableau.md`). Sinon il joue, y compris après un budget épuisé ou des mesures illisibles.

Pourquoi un job par bras : un job GitHub tient au plus 6 heures, et un bras peut durer 4 heures.
Un job par plan (deux bras à la suite) pourrait dépasser. La dépense passe d'un job à l'autre
par artefact (`cascade-bras-<n>`), et l'état aussi : un bras suivant lit ces fichiers avant de dépenser.

Le timeout est de 300 minutes par bras et de 360 minutes pour le juge (la borne d'un job).

## Ce qui est téléversé

- `cascade-bras-<n>` (un par bras) : `mesure.json` (ou sa mesure de remplacement), `diff.patch`,
  `commits.txt`, `claude.json`, et le fichier d'état. Sert à la reprise entre jobs.
- `cascade-campagne` (le résultat) : `verdict.json`, `tableau.md`, et les quatre fichiers de chaque
  bras. Après un arrêt de quota, seuls les fichiers de mesure existent : pas de verdict, pas de tableau.
- `commits.txt` : les messages de commit du bras (`base..HEAD`). Le juge les donne au commit jetable de
  chaque bras, pour que la garde « Une leçon a son cas » y lise les lignes `Eval-cas:`. Sans lui, la garde
  rougit sur tout bras qui touche un skill, et « juste » vaut faux à tort. Le juge lit trois fichiers par
  bras (`mesure.json`, `diff.patch`, `commits.txt`) : `scripts/test_cascade.py` vérifie que chaque bras
  les téléverse, et que l'artefact du juge contient `commits.txt`.

Le journal complet de chaque session (`journal/`) n'est **pas** téléversé. Décision : il
contient la transcription entière de chaque session et de ses sous-agents, sa taille n'a pas été
mesurée, et ni le verdict ni le tableau ne le lisent. `mesure.json` garde les chiffres (coût, rôles, modèle,
validité) ; `claude.json` garde la sortie finale.

Le plugin figé ne fait pas partie des artefacts. Le commit est écrit dans `mesure.json`
(`commit_plugin`) et dans `verdict.json` (`commits_plugin`). Pour le reconstituer :
`git archive <sha> plugins/plans-notion`.

## Version de la CLI

Le préparateur du runner (`evals/outillage/preparer-runner.sh`) installe Claude Code en 2.1.285. Cette
version est épinglée pour le banc d'évals, et ce script n'y touche pas. La campagne, elle, installe la
2.1.341 (`CLAUDE_CODE_VERSION_CAMPAGNE`, en tête du workflow), juste après le préparateur, dans chaque
job qui lance `claude`.

Pourquoi : la 2.1.285 compte les lectures de cache de Sonnet 5.5 deux fois leur tarif (corrigé en 2.1.296,
`docs/veille.md`, dernière entrée). Son plafond côté client, `--max-budget-usd`, coupe donc plus tôt le bras
cascade (pilote Sonnet) que le bras seul (Opus) : la comparaison pencherait sans que le plan y soit pour
rien. `rejouer.py` et `juger.py` ont été vérifiés sur la 2.1.341, pas sur la 2.1.285. Le pin et le
ccusage du dépôt ne changent pas : seule la campagne prend cette version.

## Lire le résultat

Le résumé du run (onglet du run, `$GITHUB_STEP_SUMMARY`) reprend `tableau.md` et donne la dépense
réelle : rejeux d'après les mesures, juge, total. Après un arrêt de quota, il le dit en tête, et
le juge n'y apparaît pas.

`verdict.json` :

- `depense` : `rejeu`, `juge`, `total`, en dollars ;
- `plafond_juge` et `part_par_appel` : la réserve du juge, et la part par appel ;
- `plans` : une entrée par plan, avec son `statut` (`juge`, `non jugé` ou `incomplet`), la raison
  s'il n'est pas jugé, le `meilleur` des deux bras et le détail par bras ;
- `bras` : le résumé de chaque bras sur l'ensemble des plans.

`tableau.md` : une section par plan, une ligne par bras. Colonnes : coût, coût par rôle, preuves
de fin, suite du dépôt, tests rouges sur la base, périmètre, correctifs évités, bugs, total sur 100,
et « juste » (oui, non, ou `?` si la mesure manque). Un bras « non mesuré » n'a pas de jugement.

## Limites

- Trois plans seulement : un résultat sur trois plans n'est pas une moyenne sur un corpus.
- Un seul passage par bras : le hasard d'une session pèse sur le résultat. Aucune mesure de bruit
  n'a été faite pour cette campagne ; ne pas lire une petite différence comme un gain.
- Le juge est un modèle : il lit deux diffs anonymes, deux passages à l'ordre inversé. Son jugement
  reste un avis, que les mesures sans modèle confirment ou non, plan par plan.
- La réserve de 30 dollars du juge et le plafond de 50 par bras sont des choix de départ, sans
  mesure préalable de leur coût réel.

## Où ça vit

- Harnais d'un bras : `evals/cascade/rejouer.py` (et ses tests, `evals/cascade/test_rejouer.py`).
- Juge : `evals/cascade/juger.py` (et `evals/cascade/test_juger.py`).
- Workflow : `.github/workflows/cascade.yml` ; ses gardes : `scripts/test_cascade.py`.
- Registre des garde-fous : `docs/garde-fous.md`, ligne « La campagne cascade ».
