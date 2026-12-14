# Le reste à faire d'un plan terminé, et le plan de suite

Fichier référencé par `executer-plan-notion` (§6 et §7), à lire à la clôture de
**tout** plan, et dès qu'un reste à faire apparaît sur un plan déjà `a merger` ou
`execute`.

Sommaire :

- Le reste à faire se recopie en entier dans la session
- Le tri, avant le passage à `a merger`
- Un reste qui attend un cron se lance à la main
- Le plan de suite

**Benjamin ne relit pas un plan terminé.** Un reste à faire écrit dans la page d'un
plan clos (journal, `État final`, `La suite`) n'est lu par personne : il dort là
jusqu'à ce qu'on le redécouvre. Chaque ligne de reste à faire atterrit donc là
où il la verra : **une question posée dans la session, un plan de suite, ou une
ligne de la base « Restes »** (`${CLAUDE_PLUGIN_ROOT}/skills/_partage/restes.md`).
Jamais une phrase seule dans la page du plan terminé : la page ne cite que la
ligne, par son lien, et le Récap la cite de même.

**La suite se montre dans la session avant de s'écrire dans la page.** Une section
`La suite`, un reste de l'`État final` ou de la `Remontée sur main` n'est jamais
l'endroit où Benjamin découvre un reste : il l'a déjà vu dans la session, sous forme
de question ou de ligne du compte rendu, et la page ne garde que le résultat du tri.
Et la session ne l'attend pas : un reste connu en cours d'exécution (étape en échec ou
sautée, chantier mis de côté) est dit dans son message courant, pas gardé pour la
clôture. Une suite qui n'a atterri que dans la page d'un plan déjà exécuté est une
suite que personne n'a vue : elle se remonte dans la session, au tour où on la
constate (question en texte, recopiée dans la page, ou le compte rendu), puis la page est corrigée.

## Le reste à faire se recopie en entier dans la session

Le message de fin d'exécution et celui de la remontée sur `main` (le merge constaté)
**portent eux-mêmes** ce qui reste ; ils ne renvoient jamais vers la page. Une phrase
comme « il reste les points ouverts de l'`État final`, chacun avec son propriétaire »
oblige Benjamin à rouvrir un plan à `execute` pour savoir ce qu'on attend de lui : c'est
exactement la recherche qu'on lui épargne (relevé du 2026-11-09, sur sa demande). Donc :

- **Chaque point encore ouvert est recopié en toutes lettres** dans la rubrique
  **Reste à faire** du message : ce qu'il faut faire, qui s'en charge (le propriétaire
  du tri : sa réponse attendue, le plan de suite avec son lien, l'étape `D<n>`, ou
  l'événement et son déclencheur), et l'action précise s'il en attend une de lui.
  Quand le point a sa ligne de la base « Restes » écrite à ce tour, le message la
  cite avec son lien, à côté du texte recopié : le lien s'ajoute, il ne remplace pas le texte.
  Pas de « voir l'`État final` », pas de « les points ouverts du plan », pas de
  décompte seul : le lecteur ne doit rien avoir à chercher ailleurs.
- **Un point devenu sans objet ne s'écrit pas.** Avant de recopier, chaque ligne est
  confrontée à l'état réel du moment (`gh pr view` pour la PR, la page relue) : une
  action liée à une PR (activer l'auto-fix, attendre la CI, relire) n'a plus d'objet
  une fois la PR mergée ou fermée. Ce qui ne tient plus est omis, pas listé « pour
  mémoire » ; la page, elle, se corrige si elle l'affirme encore.
- **Rien d'ouvert** s'écrit « Reste à faire : rien », en une ligne.
- La règle vaut à la clôture (`cloture.md`, compte rendu) **et** à la remontée, quand
  la session constate le merge et le dit à Benjamin (`remontee-sur-main.md`).

## Le tri, avant le passage à `a merger`

Il se joue au début de la clôture (`cloture.md`, « Avant le point 1 »), avant la
suite complète finale, l'ouverture de la PR et l'écriture du Récap : le Récap
dit ensuite ce que le tri a décidé, il ne le décide pas. Il se rejoue aussi quand
un reste apparaît plus tard sur un plan `a merger` ou `execute` (à la remontée sur
`main`, ou en reprenant la page). Sur un plan déjà `a merger`, « le faire maintenant » ne vaut que
tant que sa PR est ouverte (les étapes `D<n>` partent sur sa branche) ; sur un plan
`execute`, il ne reste que le plan de suite ou l'abandon. Pour **chaque** ligne de reste à faire, la
première réponse qui s'applique décide :

1. **Elle demande une décision ou une réponse de Benjamin** → la question lui est
   posée **dans la session**, en question en texte, recopiée dans la page
   (recommandation en premier), avant de passer le plan à `a merger`.
   Plusieurs questions partent en un seul message. La réponse s'applique dans le
   tour : si elle laisse du travail, ce travail reprend le tri au 2. La réponse
   et ce qu'elle a changé se notent à l'`État final`.
   - **Pas de réponse** — session sans humain (`decouvertes.md` § 3), ou Benjamin
     qui répond « plus tard » ou ne répond pas : la question n'est pas laissée dans
     le plan terminé. Elle devient une ligne `décision` de la base « Restes »
     (`restes.md`) : `Type` = `décision`, `Pour` = `Benjamin`, la question et sa reco
     dans `Contexte`. Une décision sans réponse ne fait pas de plan de suite à elle
     seule : le plan ne sert que si du travail reste aussi (point 2). Les restes dont
     la réponse gèle le travail (sécurité, irréversible, `decouvertes.md` § 3) gardent
     leur ligne ; le travail gelé, lui, reste, et c'est le plan de suite qui le porte.
2. **C'est du travail qui reste** (une étape en échec ou sautée, un chantier mis de
   côté, une correction repérée trop tard) → le seuil est **plus d'une étape au
   total**, tout ce qui reste étant compté ensemble :
   - **une étape au plus**, réversible et hors sécurité → étape `D<n>`
     (`decouvertes.md` § 2), faite avant la clôture : le plan reste `en cours`
     jusque-là, et la suite complète finale la couvre ;
   - **un petit reste** : un geste ou une vérification dans le dépôt du plan, sans les
     comptes de Benjamin, réversible et hors sécurité, estimé à 15 minutes ou moins, se
     fait sur place en `D<n>` avant `a merger`, au lieu de devenir une ligne « Restes »
     ou de partir au plan de suite. L'estimation s'écrit à côté du reste (« ≈ 10 min ») :
     sans elle, il n'est pas petit. La mesure vaut pour chaque reste, qui ne compte pas
     dans le total d'une étape : c'est la seule exception à « on ne coupe pas le reste » ;
   - **plus d'une étape**, ou un élément qui ne tient pas dans une étape (il
     revient sur une décision tranchée, coûte, touche la sécurité, est
     irréversible : mesure de `decouvertes.md` § 1) → **la suite proposée se montre
     dans la session et se décide là** : une question (en texte, recopiée dans la page,
     dans le même message que les autres), qui nomme chaque reste et propose :
     - **créer le plan de suite** (ci-dessous), qui porte **tout** le travail
       restant — la reco, et la réponse par défaut ;
     - **le faire maintenant, dans cette session** : les restes deviennent des
       étapes `D<n>` (`decouvertes.md` § 2), jouées, relues et prouvées comme toute
       étape, et le plan reste `en cours` jusqu'à leur fin. Cette option n'est
       offerte que pour du travail **réversible et hors sécurité** ; un reste qui
       revient sur une décision tranchée, coûte, touche la sécurité ou est
       irréversible n'a que le plan de suite (il repasse par la validation de
       Benjamin) ou l'abandon ;
     - **l'écarter** : cité avec les mots de Benjamin à l'`État final`, jamais
       décidé à sa place.
     On ne coupe pas le reste en « le petit ici, le gros là-bas » : ce serait deux
     endroits à relire. Sans réponse (session sans humain, `decouvertes.md` § 3, ou
     « plus tard »), c'est le plan de suite : la question n'attend pas, le travail
     est porté quelque part de visible.
   Le seuil d'une étape est un total, pas une mesure par élément comme pour les
   découvertes en route (`decouvertes.md` § 2, sans plafond) : à la clôture, empiler
   des `D<n>` de sa propre initiative ferait ne jamais clore. Seul l'accord de
   Benjamin, donné dans la session, lève ce seuil. Seul le petit reste ci-dessus se
   mesure par élément : la liste s'arrête au tri, et un reste né en le faisant n'est
   plus « petit », il suit le seuil d'une étape.
3. **C'est un geste que seul Benjamin peut poser** (une option à activer dans
   l'interface, une action sur un compte qu'aucun outil de la session n'atteint) →
   rien à décider, donc pas de question : la session le **dit dans son message**, avec
   l'action précise, et le reste devient une ligne de la base « Restes » : `Type` =
   `geste`, `Pour` = `Benjamin`, `Plan d'origine` = ce plan. Une telle ligne n'exige
   pas de `Condition` (le champ n'est obligatoire que pour `Hal`, `restes.md`, règle 9).
   Si la session peut poser le geste elle-même, ce n'est pas ce cas : c'est du travail
   (point 2) ou rien à faire.
4. **Il attend un événement** (une mesure à N jours, un merge, une version
   publiée) → **sauf si l'événement est le passage d'un cron** (section « Un
   reste qui attend un cron se lance à la main », ci-dessous) : celui-là se lance
   maintenant. Pour les autres, il devient une ligne de la base « Restes » : `Type` =
   `suivi`, `Condition` = son déclencheur (date ou critère), `Pour` proposé par le
   pilote (`Hal` s'il peut agir au déclencheur, `Benjamin` sinon), `Plan d'origine` =
   ce plan, `Repo` = celui du plan. La ligne fait foi : la page (`La suite`) et le
   Récap la citent par son lien, sans recopier son texte. Un `Pour` = `Hal` sans
   `Condition` ne part pas tel quel : la question revient à Benjamin avant `a merger`
   (`restes.md`, règle 9).

Chaque ligne de reste à faire de l'`État final` nomme son propriétaire : la
question posée (avec la réponse), le plan de suite (avec son lien), l'étape `D<n>`
faite, ou la ligne de la base « Restes » qui la porte, citée par son lien. Une ligne
sans propriétaire se règle avant `a merger`.

## Un reste qui attend un cron se lance à la main

Un reste du genre « à confirmer ce soir, quand le cron tournera » est un inconnu
que Benjamin n'a aucune raison de porter une nuit : il se lève **maintenant**
(cas relevé le 2026-11-11, sur sa demande : un plan terminé avec des inconnus
parce que le cron était prévu le soir). **Par défaut, la session lance le cron à la
main, dans le tour, sans rien demander**, avec le lancement équivalent de
`cron-a-la-main.md`, puis cite la sortie (code de retour, ligne du critère) dans le
compte rendu et à l'`État final`. Le reste devient alors « fait » ou, si la sortie
est rouge, un reste de travail qui repasse par le tri au 2. Il ne s'écrit jamais
« vérifié à l'heure prévue ». Vaut aussi pour les cousins du cron (tâche
planifiée, timer, workflow `schedule:`) et quand le plan n'avait pas d'étape `C<n>`.

**Une validation de Benjamin (question en texte, recopiée dans la page, recommandation en premier) ne
s'ouvre que dans trois cas** :

- **conflit potentiel** : un lancement à la main qui pourrait entrer en collision
  avec le passage prévu du cron (double exécution, verrou, écriture concurrente sur
  les mêmes données) ou avec un autre processus en cours ;
- **risque de sécurité** : le lancement touche à un secret, un accès, une donnée
  sensible ou une écriture irréversible hors du dépôt non tranchée plus tôt ;
- **coût non validé** : appels payants, quota ou dépense que Benjamin n'a pas
  acceptés plus tôt dans la session.

Ce qu'il a déjà validé dans la session (un effet externe tranché, un coût accepté)
ne se redemande pas. Sans réponse (session sans humain, `decouvertes.md` § 3), ou si
le lancement est réellement impossible (job sans script, accès manquant), le reste
garde son déclencheur au point 4 (une ligne `suivi`) et le message dit ce qui n'est
pas prouvé, pourquoi, et la commande exacte du lancement (`cron-a-la-main.md`, « Jamais
« à la prochaine exécution » »).

## Le plan de suite

Une exécution se termine parfois avec du travail restant : des étapes en échec, des
étapes sautées faute de dépendance, un chantier mis de côté. Une question sans
réponse n'en fait pas partie : elle devient une ligne `décision`. **Quand le tri
ci-dessus y mène — Benjamin a choisi de le créer, ou n'a pas répondu alors qu'il
reste du travail —, et seulement alors, créer un plan de suite** (un plan bloqué
par ses seuls gestes reste ouvert : « Un plan bloqué par les seuls gestes de Benjamin », plus bas). L'autonomie ne se
paie qu'à condition que ce qui a été mis de côté atterrisse quelque part de visible.

- **Même titre que le plan courant, suffixé du numéro suivant** :
  `[Plan] Projet - Titre thématique #2`, puis `#3`. Le plan sans suffixe compte
  pour `#1`. Jamais de date dans le titre.
- Page créée dans la base **Plans Claude**, mêmes propriétés que l'originale
  (`Projet`, `Repo`, `Date`) et même icône (`plan-notion/icones.md`), `Statut` = `brouillon` : c'est un plan comme un
  autre, il repasse par la validation de Benjamin avant qu'on code dessus.
- **`Branche` se tranche, jamais ne se laisse vide** — règle des trois cas dans
  `plan-notion` §2 : recopiée si la branche du `#N` vit encore, neuve et écrite si
  elle est déjà partie sur `main`, remplacée et justifiée si elle a été
  abandonnée. C'est ce qui garantit que la suite du travail atterrit au même
  endroit que son début.
- Structure habituelle d'un plan (`plan-notion` §3), avec **en tête un chapitre
  `Reprise du plan #N-1`** qui porte :
  - ce qui a été **fait** dans le plan précédent, une ligne par étape ;
  - ce qui a été **laissé de côté**, et pourquoi — CI rouge dont le correctif
    était structurant, dépendance non satisfaite, arbitrage en attente ;
  - les **arbitrages restés sans réponse** (ceux que Benjamin a tranchés dans la
    session n'y sont pas) : ils ne se recopient pas. Chacun est sa ligne `décision`
    de la base « Restes », citée par son lien ; à l'ouverture du plan de suite,
    `plan-notion` la reprend en question ouverte (🧭, cases **non cochées**, une
    reco), `restes.md`, règle 7. Recopier la question ici en plus la ferait exister deux fois.
- Les étapes non traitées sont **reprises dans le chapitre `Exécution`** du
  nouveau plan, renumérotées à partir de 1 et corrigées de ce que l'exécution a
  appris. Les recopier telles quelles alors qu'on en sait plus long serait
  repartir avec le plan d'hier.
- **Lier les deux pages** : le plan précédent pointe le suivant dans son
  `État final`, le suivant pointe le précédent dans sa reprise.
- Le plan précédent **garde son statut de fin** — `a merger` tant que son code
  n'est pas sur `main`, `execute` une fois qu'il y est. Sa PR de clôture a été
  ouverte par la clôture elle-même (`remontee-sur-main.md`) : le plan de suite
  la cite telle quelle, il ne la rouvre pas. Il a été exécuté jusqu'où il
  pouvait l'être : ce n'est pas un échec à cacher, c'est un périmètre qui a
  bougé.
- **Plan couvert par un plan maître** : le plan de suite le rejoint et le statut du
  maître est recalculé (`plan-notion/plan-maitre.md`) ; la ligne du plan terminé
  dans « Reste à faire » du `Récap du lot` cite le plan de suite avec son lien.
- **Plan seul, mais un autre plan du projet est non terminé** : la création du plan de suite
  est une création de plan comme une autre, le maître naît (`plan-notion/naissance-du-maitre.md`,
  « Le deuxième plan d'un projet crée le maître »).
- Le lien du plan de suite va aussi dans la rubrique ⏭️ du Récap et dans le compte
  rendu : c'est là que Benjamin le trouve.

### Un plan bloqué par les seuls gestes de Benjamin

Quand tout ce qui pouvait se faire sans lui est fait et que les étapes qui restent n'attendent que ses
gestes (la section `## Tes gestes` de la page, `demander-a-hal.md` § 4), le plan **reste ouvert, en `geste`**
(`executer-plan-notion/points-de-cloture.md`), sans clôture ni plan de suite. Ses gestes ne sont ni postés
dans Slack ni attendus par la session : Benjamin les traite depuis la page, et la veille relance le plan
une fois les cases cochées. Décision de Benjamin du 2026-12-14, qui remplace celle du 2026-11-27 (le plan
se clôt).

Un plan de suite ne se crée ici que dans deux cas : Benjamin le demande, ou ce qui reste est devenu un autre
sujet. Il suit alors les règles ci-dessus (titre `#N+1`, `Branche`, `Statut` = `brouillon`, liens croisés,
maître) et ceci :

- **En tête, avant `Exécution`, la liste des gestes préalables** : une ligne par entrée de
  `## Tes gestes` du plan précédent (quoi, commande ou chemins exacts, étapes débloquées, reco),
  case non cochée, avec son « Pourquoi toi ». Elle se recopie de la section, qui reste intacte dans
  le plan clos : l'agent coche chaque case de la suite dès que le geste est fait ou que Benjamin
  dit l'avoir fait (`demander-a-hal.md`, § 4), et la suite ne se lance qu'une fois ces cases cochées.
- N'est un geste préalable que ce que seul Benjamin peut faire : tant qu'une étape reste jouable
  par un agent, le plan reste `en cours` (2026-12-08 : un travail d'agent rangé dans les
  gestes a bloqué 4 jours).
- Aucun message Slack, nulle part : le lien du plan de suite va dans la rubrique ⏭️ du Récap et dans
  le compte rendu, comme pour tout plan de suite.

Ne pas créer de plan de suite quand rien ne reste, ou que le reste tient dans une
étape `D<n>`, une question posée, une ligne de la base « Restes » (décision, geste ou
suivi), ou que Benjamin a choisi de le faire dans la session ou de l'écarter. Une page
vide de contenu utile encombre la base et fait douter du statut de celle qui la précède.
