# Clôture : les points un par un

Détail du § 6 (« Clore ») de `executer-plan-notion/SKILL.md`, lu à la demande (renvoi du SKILL.md). Texte déplacé tel quel, sans réécriture.

- **Une session ne finit jamais sur un plan `en cours` que plus rien ne peut avancer.** Règle de Benjamin
  (2026-12-04) : « un plan en cours ne doit jamais être laissé en l'état, il faut le reprendre jusqu'à en
  attente s'il y a une ou plusieurs raison ou jusqu'à execute ». Avant son dernier tour (`HAL: livre`
  ou `HAL: bloque`), la session relit le `Statut` de **chacun** des plans qu'elle porte, y compris le second
  plan d'une session à plusieurs plans, sans fiche (`Statut` et `Raison de l'attente` posés sur la page).
  Pourquoi : le 2026-12-04, une session a laissé un plan `en cours`, sa phase 2 attendant deux gestes ;
  rien ne l'a repris (filet de Hal : hermes-custom #1388).

- **`en attente` ou `geste` seulement quand plus aucune étape n'est jouable sans Benjamin ni sans une date.** Avant de
  poser ce statut, la session liste les étapes encore jouables, de ce plan et des plans dont il dépend :
  - il en reste une dans ce plan : pas de `en attente` ni `geste`, le plan reste `en cours` et la session la joue ;
    si elle doit s'arrêter malgré tout (quota, panne), il reste `en cours` ;
  - le travail jouable est dans un autre plan : `Raison de l'attente` nomme ce plan et qui relance
    (« Hal, dès … »), jamais un geste de Benjamin ;
  - il n'en reste aucune : `geste` ou `en attente`, ci-dessous (« Mettre le plan en attente », `ouverture.md`).
  **`geste` ou `en attente`** : la même pause, la même marche. Le statut suit la **prochaine action qui débloque
  le plan**. `geste` : cette action est un geste de Benjamin, jouable maintenant, avec alors une case ouverte dans
  « ## Tes gestes » ; sinon `en attente`, c'est-à-dire un cron, une date, une vérification, une mesure, un autre plan
  ou un travail de Hal, même si un geste de Benjamin vient ensuite (sa case est ouverte dès la pause, avec le moment
  où le faire). L'attente levée alors que ce geste reste à faire, celui qui la lève pose `geste`. Une date garde son
  cron, qui relance le plan même si la case est encore ouverte. Un plan bloqué
  par les seuls gestes de Benjamin reste ouvert, en `geste` (`plan-de-suite.md`). Chaque case qui passe de
  non cochée à cochée réveille Hal une fois : il réévalue le Statut, `en cours` dès qu'une étape est jouable
  (même si d'autres cases restent ouvertes), `en attente` s'il ne reste qu'une date ou une vérification.
  Un plan `en cours` sans session vivante est relancé par la veille.
  Pourquoi : le 2026-12-26, un plan `geste` attendait d'abord un cron : Benjamin n'avait rien à faire encore.
  `Raison de l'attente` cite une relance **durable** : un cron Hermes actif, par son identifiant (12 hex) ou
  son nom, créé dans le même tour s'il manque (skill `verification-differee`) ; ou une case non cochée de
  « ## Tes gestes » ; ou un autre plan nommé. Jamais une boucle tmux, un processus de fond, ni « Hal
  relancera » sans cron : ils meurent au premier redémarrage. La veille des plans signale à Hal une attente
  sans relance durable (`attente_sans_relance`).
  Pourquoi : le 2026-12-10, un plan attendait un redémarrage de la gateway veillé par une boucle tmux ; la
  gateway a redémarré, la boucle avait disparu, et le plan est resté en attente.
  Le dernier message (`HAL: livre` ou `HAL: bloque`) liste les étapes encore jouables, ou « aucune », pour
  que Hal relance. Sinon le plan va à `a merger` puis `execute`.
  Pourquoi : le 2026-12-08, un plan était `en attente` alors que ses étapes 26 à 37 étaient jouables, et un
  autre attendait ce travail comme un geste de Benjamin ; personne ne les a relancées pendant 4 jours.

- `Statut` : **`a merger`** tant que le code n'est pas sur `main` — l'état de fin
  de clôture, sur tous les dépôts (PR ouverte, en brouillon seulement si
  Benjamin l'a demandé). **`execute`** se pose dès que le merge est
  vérifié sur `main`, dans le tour où on le constate, **avec `Date execution` = la date du merge**
  (`AAAA-MM-JJ`, heure de Paris) dans la même écriture : la vue « Terminé » trie dessus. `execute` ne se pose que
  sur du code **vérifié sur `main`**, et la symétrie est vraie aussi : jamais
  `a merger` sur du travail déjà parti sur `main`. `execute` est le seul statut de fin.
- `Branche` renseignée ; `PR` porte l'URL de la PR dès qu'elle existe, et reste
  **vide** tant que la PR n'a pas été ouverte.
- `Journal d'exécution` clos par une entrée `État final` (H3) : ce qui est
  livré, le verdict de la suite complète (CI, point 8), les écarts, le reste à faire (chaque
  ligne avec son propriétaire, §7), plus : le décompte des découvertes **vérifié
  mécaniquement** (`grep -c`, jamais de tête), le contrôle des libellés, le
  registre des outils, **un verdict par étape (`verified` ou
  `unverifiable`, jamais un troisième mot)**, une rétrospective en six
  questions.
- Le compte rendu est le **récap** (`changelog-et-doc.md`, § 3) : les quatre rubriques,
  puis `PR` et `Statut`, puis « Côté technique » — étapes parties en sous-agent
  `executant` (Haiku) et pourquoi pour les autres, PR ouverte (son URL, prête, ou
  pourquoi retenue), palier qui a posé le Changelog.
- **Preuve doc, avant le push** : `qualite-doc.py lecteurs` puis `juger` (`cloture.md`, point 2 bis, détail dans `cloture-doc.md`) ; passages douteux ou marqués d'office traités, sinon la clôture ne s'ouvre pas.
- **Porte des preuves, avant le push** : `preuves-des-etapes.py <page.md>
  --apres` — code 0, on poursuit ; code 1, des défauts de journal, on corrige
  la page et on rejoue ; code 3, une étape `unverifiable` est nommée, et sa
  question part à Benjamin avant la PR (`cloture.md`, point 3, détail dans `cloture-pr-et-ci.md`).
- **Livrer la PR prête, et la suivre jusqu'au merge** : les tests des fichiers touchés
  joués en local (jamais la suite complète sur le VPS : le hook la refuse, la CI la joue) — la PR ne s'ouvre pas
  sur un test rouge ; puis le push de la branche, et la PR ouverte (`gh pr
  create`, sans `--draft`), label décidé en regardant ce dépôt-là. Un trou e2e
  non couvert par la CI du dépôt se pose à Benjamin **avant** cette ouverture.
  Juste après, et **avant toute attente de CI**, le contrôle bloquant
  (`git branch --list '<branche-du-plan>-etape-*'`, `git worktree list`). Dans le
  même tour : `Statut` = `a merger`, `PR`, `État final` et le compte rendu. Alors
  seulement, la CI : elle se suit en arrière-plan, **sans jamais merger
  soi-même**. Merge constaté sur `main` → `execute`, puis retrait du worktree,
  **pas la branche**. Rouge → correction dans le worktree encore présent. Retenue,
  ou session qui s'arrête avant le merge → le worktree se retire, `a merger`
  reste avec l'URL de la PR. Le détail des points et des trois issues : `cloture.md` (noyau), qui renvoie aux trois fichiers de détail.
