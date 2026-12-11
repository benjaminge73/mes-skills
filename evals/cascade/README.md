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
- **Fenêtre : le soir, vers 22 h, heure de Paris.** Avant de lancer, vérifier par `hermes cron list`
  qu'aucun cron à modèle ne tombe pendant le run. Les crons à modèle tournent aujourd'hui à
  02 h 05, 03 h 00, 03 h 10, 03 h 45, 05 h 40 et 06 h 00, heure de Paris.
- **Durée inconnue.** C'est la première campagne : personne ne sait encore combien de temps elle
  prend. Au plus, chaque bras dure 4 h (délai de la session) ; les six bras s'enchaînent, la
  campagne peut donc durer plusieurs heures. Le suivi se fait dans l'onglet Actions du dépôt.

## Le budget

- Le plafond total (entrée `plafond`, 300 dollars par défaut) couvre tout : rejeux et juge.
- Le juge garde une réserve de 30 dollars.
- Chaque bras reçoit `min(50 dollars, plafond total − 30 − dépense déjà constatée)`. La dépense
  constatée est lue dans les `mesure.json` déjà écrits ; un bras dont le coût n'a pas pu être mesuré
  compte pour son plafond. Un bras sans budget n'est pas lancé.
- La campagne s'arrête net au **premier refus de quota** du service. Le message du service est gardé
  tel quel dans la sortie du job ; il n'y a aucune réparation automatique, et les bras suivants ne
  partent pas. Le juge joue quand même sur ce qui existe.

## Le quota est commun

Le quota de l'abonnement sert à Hal, aux crons et aux sessions, en même temps. Une erreur
« out of extra usage » arrête la campagne, et elle arrête aussi tout le reste : ce n'est pas un
échec de la campagne seule. Si cette erreur apparaît, ne pas relancer dans la foulée.

## Les jobs

Huit jobs, enchaînés par `needs` :

1. `valider` : garde d'acteur, go de Benjamin, plafond, et le SHA du commit lu une seule fois.
2. `rejeu-1` à `rejeu-6` : un bras chacun, dans l'ordre ombre-sonnet-semaine (cascade, seul),
   optimiser-enquete-checklist (cascade, seul), traiter-passif-restes (cascade, seul).
3. `juge` : joué après tous les bras, même si un bras s'est arrêté.

Pourquoi un job par bras : un job GitHub tient au plus 6 heures, et un bras peut durer 4 heures.
Un job par plan (deux bras à la suite) pourrait dépasser. La dépense passe d'un job à l'autre
par artefact (`cascade-bras-<n>`), et l'état « arrêt » aussi : un bras suivant lit ces fichiers
avant de dépenser.

Le timeout est de 300 minutes par bras et de 360 minutes pour le juge (la borne d'un job).

## Ce qui est téléversé

- `cascade-bras-<n>` (un par bras) : `mesure.json`, `diff.patch`, `claude.json`, et le fichier
  d'état. Sert à la reprise entre jobs.
- `cascade-campagne` (le résultat) : `verdict.json`, `tableau.md`, et les trois fichiers de chaque
  bras.

Le journal complet de chaque session (`journal/`) n'est **pas** téléversé. Décision : il
contient la transcription entière de chaque session et de ses sous-agents, sa taille n'a pas été
mesurée, et ni le verdict ni le tableau ne le lisent. `mesure.json` garde les chiffres (coût, rôles, modèle,
validité) ; `claude.json` garde la sortie finale.

Le plugin figé ne fait pas partie des artefacts. Le commit est écrit dans `mesure.json`
(`commit_plugin`) et dans `verdict.json` (`commits_plugin`). Pour le reconstituer :
`git archive <sha> plugins/plans-notion`.

## Lire le résultat

Le résumé du run (onglet du run, `$GITHUB_STEP_SUMMARY`) reprend `tableau.md` et donne la dépense
réelle : rejeux d'après les mesures, juge, total.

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
