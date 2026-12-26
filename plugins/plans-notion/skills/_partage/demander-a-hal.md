# Quand s'adresser à Hal

Hal est l'agent Hermes qui tourne sur le VPS, avec la mémoire de Benjamin (le `fact_store`,
profil `jerome-kairviel`). Une session peut lui poser une **question**, lui faire **relire un plan**
avant sa revue, ou lui demander un **geste**. Ce fichier dit quand, comment, et ce qu'on ne lui demande jamais.

Sommaire :

- 1. Poser une question
- 1 bis. Faire relire le plan
- 2. Demander un geste
- 2 bis. Une étape déjà validée se transmet à Hal
- 3. Ce qu'on met dans la demande
- 4. Ce qu'on ne demande pas
- 5. Depuis un Mac, sans Hermes
- 6. Le joindre par Slack, depuis n'importe quelle session

## 1. Poser une question

Le premier geste reste la recherche sans modèle dans la mémoire (`skills/plan-notion/enquete.md`,
section « La mémoire de Hal »). On pose une question à Hal quand elle ne tranche pas :

- une préférence de Benjamin que le `fact_store` ne porte pas ;
- un état du VPS (un service, un fichier, une version) qu'on ne peut pas lire depuis la session.

Depuis le VPS, la question part sur l'entrée standard, la réponse sort sur la sortie (depuis un Mac, par `ssh ovh-vps` : § 5) :

```bash
python3 ~/.hermes/scripts/demander_a_hal.py question --plan <page du plan> [--session <id>] <<'EOF'
<la question, en texte>
EOF
```

Si Hal ne répond pas dans les 120 secondes, ou rend une sortie vide, la commande sort avec un
code non nul et une erreur lisible sur la sortie d'erreur. Ce n'est pas une réponse : on le dit
au pilote, on n'invente pas la réponse. Il n'y a aucun plafond d'appels (décision de Benjamin) ;
ce qui compte, c'est de ne pas poser une question que la mémoire tranche déjà.

## 1 bis. Faire relire le plan

Avant de poser `Statut` = `en revue`, la session fait relire la page du plan par Hal. Hal est
appelé en direct : il n'a ni Notion ni le contexte de la session, donc la session lui passe le
texte de la page sur l'entrée standard.

```bash
python3 ~/.hermes/scripts/demander_a_hal.py relire --plan <page du plan> --tour <1|2> <<'EOF'
<le texte de la page, tel que la session le relit, suivi du bloc « Plans ouverts des mêmes dépôts »>
EOF
```

- `--tour 1` pour la première relecture, `--tour 2` pour la seconde, après les réponses de la
  session aux réserves du tour 1. Deux tours au plus.
- Budget de **570 secondes** (contre 120 pour `question`), relances comprises : Hal lit l'état du VPS avant de répondre. Un tour
  coupé ou vide est relancé par la commande elle-même, dans le même appel, s'il reste au moins 200 secondes
  (60 secondes d'attente si la passerelle n'a pas été jointe) ; l'avis resté dans la passerelle est repris d'abord,
  et c'est tout ce qui joue pour un tour qui atteint le délai.
- Hal tourne avec le toolset `terminal` (la mémoire et la recherche de sessions s'y ajoutent),
  12 tours au plus, **en lecture seule**. La consigne nomme les commandes permises : `ls`, `cat`,
  `grep`, `git log`, `git diff`, `git show`, `git status`, `hermes cron list`, `systemctl --user status`.
- Dans cette relecture, Hal ne coche aucune case : les cases des questions restent à Benjamin. Il peut appuyer ou contester une recommandation. (Les cases de `## Tes gestes` suivent le § 4.)

Codes de sortie :

- **0** : avis rendu. La session le recopie dans la section `Avis de Hal` de la page.
- **1** : pas d'avis (délai dépassé, sortie vide, avis illisible, ou code non nul de Hal). Un tour coupé a déjà été
  relancé par la commande, dans son budget : elle note l'appel au registre en un seul tour et rend 1. C'est
  la **session** qui relance une fois, avec le même `--tour`. Deux échecs notés au registre valent un
  avis rendu pour le hook, quel que soit leur tour. C'est alors seulement que la session écrit la
  variante « Avis non rendu : <erreur>, deux essais, <dates> » dans `Avis de Hal`. Un avis n'est
  jamais inventé.
- **2** : usage incorrect, ou tour 1 refusé (aucun appel, rien n'est noté) : la page n'a pas la ligne
  `Cadrage avec Hal : …`, en n'importe quel endroit avant le bloc des plans ouverts.

Un avis illisible (sans ligne `VERDICT:`, réserve sans `(source :`, `OK` sans la liste de ce qui a
été vérifié) compte comme une sortie vide : il déclenche le second essai.

**Commandes jouées par Hal.** Chaque commande que Hal joue est notée au registre
(`~/.hermes/state/relectures-hal/`) et recopiée sous « Commandes jouées par Hal » dans l'avis. Une
commande qui écrit (redirection, `rm`, `mv`, `git fetch`, `git commit`, `sed -i`, `systemctl start`…)
est signalée en tête par « Écriture signalée : <commande> ». Elle est signalée, pas empêchée : la
session le relève dans son compte rendu.

**Pré-lecture.** Avant l'appel, la session lance un agent `plans-notion:lecteur` par plan ouvert des
mêmes dépôts et joint ses fiches à la page. Cela se fait hors du budget de 570 secondes. Le détail
(quels plans, quelle forme de fiche, le tour 2) est dans `${CLAUDE_PLUGIN_ROOT}/skills/_partage/relecture-par-hal.md`.

**Hors VPS.** Sur un Mac sans script, `relire` n'existe pas et le hook laisse passer `en revue`. Une
session ouverte depuis le Mac par Remote Control tourne sur le VPS : elle a le script, et la règle s'y applique.

## 2. Demander un geste

Un geste est une commande que la session ne peut pas tenir elle-même : longue, interactive, ou à
lancer dans tmux (un terminal persistant). La session ne la lance pas : elle la demande.

```bash
python3 ~/.hermes/scripts/demander_a_hal.py geste --plan <page du plan> \
  --demande "<ce qu'on veut, précisément>" --pourquoi "<la raison>" \
  [--refus "<le refus de garde-fou, mot pour mot>"] [--session <id>]
```

La commande rend l'identifiant de la lettre, puis sa classe (`a_faire` ou `a_renvoyer`), puis
« Hal la lira à son prochain passage, 10 minutes au plus ». Code 0 : lettre posée. Code 1 : lettre
non écrite, rien n'est parti, à reprendre. Code 2 : usage incorrect.

Le cron `plans-veille` relève la lettre à chaque passe (dix minutes au plus) et la rend à Hal.
Hal répond dans la section « ## Courrier de Hal » de la page du plan, et la session reçoit la
sonnette (le signal qui la réveille). Après avoir posé un `geste`, la session pose
`plan-en-cours.py attendre --raison "geste demandé à Hal"`, sans réveil : la sonnette de la
réponse la relance.

## 2 bis. Une étape déjà validée se transmet à Hal

Une étape du plan peut être **confiée à Hal** (ligne `Pour` = Hal, ou un geste que la session ne peut
pas tenir) et avoir son coût, son plafond ou son périmètre **déjà validé dans le plan** : une question
cochée par Benjamin, ou un plafond écrit. Cette étape se transmet à Hal tout de suite, sans demander de
« go » à Benjamin, par la commande du § 2 plus deux arguments :

```bash
python3 ~/.hermes/scripts/demander_a_hal.py geste --plan <page du plan> \
  --demande "<le geste, précisément>" --pourquoi "<la raison>" \
  --valide "<où la validation se lit dans la page>" --plafond <dollars>
```

- `--valide` : un texte libre qui cite la question cochée ou la ligne de plafond, p.ex.
  « Q3 cochée : plafond 20 $, estimation 12 $ ».
- `--plafond` : le montant validé, en dollars, sans l'unité (`20`).
- Le compte rendu de la session dit « transmise à Hal, plafond X $, validé en Qn ».

Hal relit lui-même la page du plan avant d'agir : il cherche la case cochée ou le plafond écrit. La
lettre ne vaut pas preuve, et une validation qu'il ne retrouve pas dans la page ne passe pas.

**Un dépassement n'est pas une validation.** Si l'estimation dépasse le plafond coché, ou si le
périmètre s'élargit au-delà de ce qui a été coché, rien ne se transmet : la question part à Benjamin,
en texte, dans la session et dans la section `## Questions en attente` (`pilotable-par-hal.md`).

On ne demande à Benjamin un « go » que pour : un dépassement de ce qu'il a validé, la sécurité, ou un
secret (clé, jeton, `.env`). Les autres gestes irréversibles restent à lui (§ 4).

Pourquoi : un cas du 2026-11-19, une étape restée plusieurs heures sur un « dis-moi go » alors que sa
dépense de 20 $ était déjà validée. Le « go » n'ajoute rien à ce que la page décide déjà.

**Classe de lettre** : cette transmission passe par une classe de lettre, `depense_validee`, classée avant que
Hal la lise selon la règle décrite dans `demander_a_hal.py`, et lue par Hal selon la consigne du cron (tâche planifiée) `plans-veille`. Si une lettre
de cette classe arrive à Hal sans être reconnue (consigne du cron en retard), il la consigne dans la section
`## Tes gestes` de la page du plan (§ 4), où Benjamin tranche, sans message Slack. Le compte rendu de la
session le dit alors tel quel.

## 3. Ce qu'on met dans la demande

- **Le plan** : sa page Notion.
- **Ce qu'on veut**, précisément : la commande ou le geste, pas un résumé.
- **Pourquoi** : la raison pour laquelle la session ne peut pas le tenir.
- **Le refus, s'il y en a un** : si la demande suit un refus de garde-fou, ce refus va dans
  `--refus` (ou `Refus :`), mot pour mot. Sans lui, Hal ne sait pas qu'un garde-fou a dit non, et
  le geste n'est pas noté à #journal.

Le classement lit la demande et le refus, pas le pourquoi. Une formulation qui nomme le geste
sans ambiguïté évite un classement à tort.

## 4. Ce qu'on ne demande pas

Un geste **irréversible** ne va jamais à Hal, sauf la dépense déjà validée (§ 2 bis). Ce sont, au
minimum :

- supprimer sans copie ;
- réécrire l'historique d'une branche partagée (force push) ;
- envoyer quelque chose à un tiers (courriel, message, commentaire public) ;
- dépenser de l'argent au-delà de ce que Benjamin a validé dans le plan ;
- toucher à un secret (jeton, mot de passe, clé, `.env`).

Ces gestes-là sont à Benjamin, et ils **s'écrivent dans la page du plan, pas dans Slack**
(décision de Benjamin du 2026-11-27 : « consolide plutôt le document Notion, je traiterai tout une fois
le plan terminé ou bloqué par mes gestes »). Le script les classe `a_renvoyer` : Hal ne les exécute pas,
ne poste rien dans `#arbitrage` ni ailleurs, et les consigne lui-même dans la section `## Tes gestes` de
la page (`plans_veille.py geste`). La session fait de même pour un geste qu'elle découvre : elle ajoute
l'entrée dans `## Tes gestes` et n'envoie aucun message Slack pour lui (ni à Benjamin, ni à Hal, ni à
`#arbitrage`) ; l'entrée est une case (`- [ ]`) qui dit **quoi** (le geste), **Pourquoi toi** (la raison pour laquelle seul Benjamin peut le faire), la **commande ou les chemins exacts**, les **étapes qu'il débloque** et la **reco**.
Une commande pour le VPS s'écrit pour le compte `benjamin` : `${CLAUDE_PLUGIN_ROOT}/skills/_partage/commandes-pour-benjamin.md`.
Insertion seule : une entrée ajoutée sous le titre `## Tes gestes` (créé en fin de page s'il manque),
aucune ligne existante réécrite, et pas de seconde entrée pour un geste déjà consigné. La session
continue tout ce qui n'en dépend pas ; la fin du plan suit `plan-de-suite.md` (« Un plan bloqué par
les seuls gestes de Benjamin »).

### La section `## Tes gestes` : ce qui y entre, qui coche

La section s'ouvre sur cette phrase, mot pour mot : « Ce que seul Benjamin peut faire. L'agent coche chaque case dès que l'action est faite ou que Benjamin dit l'avoir faite. »

**N'y entre que ce que seul Benjamin peut faire** : un mot de passe root ou une commande hors de la liste fermée de `sudo`, ses comptes, ses secrets, un réglage de son compte, une décision. Chaque case dit **Pourquoi toi**. Un travail d'agent (étape d'un autre plan, migration, PR, cron) n'y va **jamais** : il va dans « Dépend de » de l'étape, avec « porté par Hal » et le lien du plan qui le porte. Dans le tableau de tête, la case n'ajoute que « porté par Hal » : le lien et les numéros d'étapes de l'autre plan vont dans la ligne « Dépend de » du détail de l'étape (`vagues.py` refuse un numéro absent du tableau).

**C'est l'agent qui coche** (la session, ou Hal), dès que l'action est faite et prouvée, ou dès que Benjamin dit l'avoir faite. Sous la case, une ligne bleue datée : « <date> — cochée par <session|Hal> — preuve : <commande et sa sortie> », ou « <date> — cochée par <session|Hal> — Benjamin l'a dit le <date> ». Cocher et poser cette ligne sont les seules retouches permises d'une entrée consignée. Cela ne vaut que pour `## Tes gestes` : les cases des questions (encadrés 🧭, options, « Autre / complément ») restent à Benjamin, l'agent ne les coche jamais. Si le geste a aussi sa ligne dans la base « Restes », Hal la clôt avec la même preuve (`restes.md`, règle 8) ; une session sans Hal le signale dans son compte rendu.

Pourquoi : le 2026-12-08, « Les conteneurs d'ubuntu sont migrés vers Docker sans root (Audit #3, étapes 26 à 37) » figurait dans les gestes d'un plan ; c'était un travail d'agent, Benjamin a cru devoir le faire et personne ne l'a relancé pendant 4 jours.

**Le statut suit le geste** (`executer-plan-notion/points-de-cloture.md`) : la session qui met son plan en pause
pour un geste pose `geste` ; Hal le pose là où il écrivait `en attente` ; la veille le pose quand elle consigne
un geste sur un plan déjà `en attente`, jamais sur un plan `en cours`, à qui il reste du travail.

Le merge vers `main` reste à la CI, au vert : ni la session ni Hal ne le font.

Hal fait tout le reste, y compris ce qu'un garde-fou vient de refuser, **si le geste est
réversible**. C'est la décision de Benjamin du 2026-11-17 : Hal note alors ce geste, la demande et
le refus d'origine à #journal.

## 5. Depuis un Mac, sans Hermes

Sur un Mac, il n'y a pas de script : `demander_a_hal.py` tourne sur le VPS seulement. Le type de besoin décide de la voie.

**Une question à Hal, ou une lecture de sa mémoire** : la session la pose par `ssh ovh-vps`, avec la clé personnelle de Benjamin chargée dans l'agent SSH du Mac. C'est la voie décrite par le skill `joindre-les-autres-ia` (`methode-de-travail`, fichier `joindre-les-autres-ia/depuis-le-mac.md`, § 2) : ce § 5 ne la redéfinit pas. Elle ne permet que ces deux commandes :

```bash
ssh ovh-vps 'python3 ~/.hermes/scripts/demander_a_hal.py question --plan <page du plan>' <<'EOF'
<la question, en texte>
EOF
```

```bash
ssh ovh-vps '~/.hermes/hermes-agent/venv/bin/python ~/.hermes/scripts/fact-store-cli.py search --query "<mots>"'
```

Les mots de la recherche sont des mots de sujet, sans apostrophe, guillemet, `$` ni accent grave : une apostrophe casse le découpage de la commande ou change la recherche sans le dire, et un `$` ou un accent grave est interprété par le shell distant.

Cette voie est en lecture seule : Hal répond, il n'agit pas. Chaque question est notée au registre, comme sur le VPS. Les délais, les sorties vides et les codes de sortie sont ceux du § 1 : si la commande échoue, on le dit au pilote, on n'invente pas la réponse. Aucune autre sous-commande ne passe par ce chemin : ni `geste`, ni `relire`, ni `annonce`, ni `lever` de `demander_a_hal.py`, ni `add` ou `feedback` de `fact-store-cli.py`.

**Un geste** : il ne passe jamais par `ssh`. La demande s'écrit dans une section `## Demandes à Hal` de la page du plan, en lignes qui commencent par :

- `Demande :` : le geste, précisément ;
- `Pourquoi :` : la raison ;
- `Refus :` si besoin : le refus de garde-fou, mot pour mot ;
- `Validé :` et `Plafond :` si la demande est une étape déjà validée (§ 2 bis) : où la validation se lit, en citant la question cochée, puis le montant validé en dollars. Ce sont les deux arguments `--valide` et `--plafond` du script.

Une ligne chacune, en début de ligne (une puce devant est tolérée). Une demande sans `Pourquoi :` est dite illisible par le relevé. Le relevé `plans-veille` la lit au passage suivant (dix minutes au plus) et la traite comme ci-dessus. Cette section ne porte que des gestes : une question ne s'y écrit pas, elle se pose par `ssh` (ci-dessus).

## 6. Le joindre par Slack, depuis n'importe quelle session

Quand Benjamin demande « communique ça à Hal », la session écrit à Hal sur Slack, dans le canal `#arbitrage`
(`C0BPSR77QP9`), et le **mentionne par son identifiant** : `<@U0BCE143069>`. La mention par nom (`@Hal`)
ne résout rien et le message part sans que Hal soit prévenu : c'est l'erreur à ne pas refaire.

- Le message se **lit seul** : Hal n'a pas le contexte de la session. Il dit quoi faire, pourquoi, et où lire le détail.
- Une réponse de Hal arrive dans le **fil** du message : la relire là (`slack_read_thread`) avant de relancer.
- Un message envoyé par l'app Claude porte « Envoyé avec Claude ». Hermes l'ignorait comme un message de bot jusqu'au
  2026-11-20 (liste des humains ajoutée côté Hermes, gateway redémarré à 15:29). Sans réponse de Hal, ne pas conclure à un mauvais
  tag : relire le fil, puis renvoyer un message de test qui lui demande de répondre « reçu ».
