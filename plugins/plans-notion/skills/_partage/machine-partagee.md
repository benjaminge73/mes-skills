# La machine partagée, et le geste avant une action lourde

Fichier **partagé**, lu par `executer-plan-notion` (§3, pour la preuve ; §6,
pour la suite complète et les e2e de la clôture ; « Plusieurs plans », pour la
file) et par l'agent `executant`. Comme `vagues.md` et `revue.md`, il vit à un
seul endroit pour que le skill garde sa taille : la règle ne se duplique pas,
elle se référence.

Sommaire :

- Ce qui est lourd
- Le geste
- Le profil machine
- Machine `chargée`
- Machine `saturée`
- La file de la machine : ci, session et planifie
- Plusieurs plans

Il part d'une mesure. Le POC du 2026-10-01 (VPS, 6 cœurs) a vu deux actions
lourdes lancées ensemble faire tomber une e2e sur un timeout et allonger la
suite de 32 %. Plusieurs sessions Claude Code partagent la même machine ;
aucune ne voit ce que fait l'autre. D'où un **jeton à places** pour les actions
lourdes, et une prise pour le tenir. Le VPS n'a **qu'une place** depuis le
2026-11-25. Le POC du 2026-10-12 en avait accepté deux (la suite de hermes-custom
seule prend 677 s, avec l'e2e de vahiny en parallèle 727 s et 720 s, sans échec),
mais la mesure du 2026-11-25 a vu 2 à 5 suites tourner ensemble (charge 35 sur
6 cœurs, pression mémoire à 59, 5,7 Go de swap) pendant que le relevé disait
encore « libre ». Règle de Benjamin du 17/11 : on repasse à une place quand la
machine sature. Une autre machine déclare son nombre de places dans son profil
(§ « Le profil machine »).

## Ce qui est lourd

- une **suite de tests unitaire complète** (pytest, vitest, jest) : **refusée** sur le VPS, pas mise sous jeton (consigne de Benjamin du 2026-11-27, voir « Le geste ») ;
- un **test e2e** ou tout test qui lance un **navigateur** sans tête ;
- `claude plugin eval` (le banc d'évals local) ;
- un **conteneur** de runner (CI rejouée en local, `docker run`…) ;
- un **rejeu de sessions** Claude.

**Ce qui ne l'est pas** : une preuve ciblée — les tests des fichiers impactés
par une étape, quelques secondes (342 tests en 16 s au POC). Les rendre lourds
sérialiserait toutes les vagues pour rien. Elle le devient dès qu'elle lance un
navigateur ou un conteneur, ou qu'elle dépasse **2 minutes**. Les e2e de la clôture
prennent le jeton ; la suite complète est celle de la CI.

## Le geste

**La prise est automatique pour une suite lourde.** Le hook
`hooks/jeton_lourd.py` (plugin plans-notion) regarde chaque commande `Bash` avant
de la jouer. Si c'est une suite unitaire complète (pytest, vitest, jest, `npm test`,
sans fichier ciblé, y compris dans `bash sous-jeton.sh '…'`, `bash -c` ou `timeout`), il la
**refuse** : décision `deny`, code 0, motif « Suite complète refusée sur le VPS (consigne de
Benjamin) : lance seulement les fichiers de tests touchés, ex. pytest -q tests/test_x.py ; la CI
fait la preuve complète. » Si c'est Playwright, `claude plugin eval`, `docker run` ou un script
e2e, il le réécrit : elle part dans
l'enveloppeur `skills/_partage/scripts/sous-jeton.sh`, qui prend le jeton, joue la
commande, puis rend le jeton, même si la commande échoue. Une preuve ciblée (un
fichier de test, `-k`, `::`, `--version`) passe telle quelle, sans jeton.

- **Attente, pas refus.** Si le jeton est tenu, on attend par paliers de 60 s
  (`PLANS_NOTION_ATTENTE_PALIER`). Le plafond est de **300 s** en avant-plan et de
  **1800 s** en arrière-plan (`run_in_background`). Au plafond, la commande n'est
  pas jouée : sortie en **code 75**, avec le nom du détenteur.
- **Pas de double prise.** Une commande lancée sous un jeton déjà tenu par un
  parent (par exemple `lancer.sh`) ne reprend pas le jeton.
- **Refus, jamais de départ sans jeton.** `sous-jeton.sh` sort en **code 75**, sans
  jouer la commande, dès que `etat-machine.py` rend un code autre que 0, 3 ou 4 :
  2 pour un profil machine invalide, 5 pour un verrou inaccessible, ou quand le
  script est absent ou que Python échoue. Le message donne la cause. Le hook
  `jeton_lourd.py` est déclaré `onFailure: block` dans `hooks.json` : un plantage
  du hook bloque l'appel. Une exception du hook sort en **code 2**, avec son motif.
  Le hook ne pose de décision de permission que pour refuser une suite unitaire complète ;
  il réécrit le reste des commandes lourdes, et ne refuse autrement que sur exception.
- **Interrupteur d'urgence.** Si le fichier `/etc/jeton-lourd/hors-service` existe
  (posé par Benjamin, en root), le hook laisse passer les commandes lourdes sans jeton et l'écrit
  sur la sortie d'erreur, y compris sur une exception. C'est pour débloquer une
  machine en panne, puis Benjamin le retire. Une session ne le pose pas : le refus le dit. Son chemin est écrit en dur dans le hook :
  aucune variable d'environnement ne le déplace, sinon une session pourrait s'en
  dispenser elle-même. `sous-jeton.sh` le lit de même : présent, il joue la commande
  sans jeton et le dit sur stderr.
- **Ce qui n'est pas réécrit.** Une commande dont le programme ne lance pas de suite
  passe telle quelle : c'est le cas de `bash sous-jeton.sh '…'` ou de `lancer.sh …`
  en tête, dont le programme n'est pas une suite. Une suite enchaînée ensuite après
  `&&`, `;` ou `|` est réécrite : la reprise sous jeton ne couvre pas un descendant.
  Citer le nom dans un commentaire ou une chaîne ne fait pas passer une suite.
- **Commande que le hook ne sait pas découper.** Une commande que `shlex` ne lit pas
  (par exemple `printf $'a\'b'`, à guillemets ANSI-C) passe, sauf si son texte brut
  porte un marqueur de suite lourde : une famille lourde d'`etat-machine.py` sur une
  fenêtre de quatre mots, ou un mot `npm`, `pnpm`, `yarn`, `bun`, `playwright` ou
  `docker`. Une telle commande est refusée (code 2, motif « non découpable »). Issue :
  réécrire la commande sans ces guillemets, ou demander à Benjamin de lever l'interrupteur.
- **Limites.** Un `cd` dans une commande enveloppée ne persiste pas dans le shell
  de la session. Un `bash -c '…'` est jugé sur sa commande intérieure, comme
  `bash sous-jeton.sh '…'`. Un lancement par un script maison n'est pas
  reconnu : la commande est jouée sans jeton.

**Reste au geste manuel** : le rejeu d'un plan, un build, et toute suite lancée
par un script. Pour ceux-là, le geste ci-dessous tient.

**Tout tient dans un seul appel de shell.** Une session Claude ouvre un shell
**neuf à chaque appel de l'outil `Bash`**, et il meurt à la fin de l'appel. Le
jeton a pour détenteur un PID, et un jeton dont le PID a disparu est repris
aussitôt : un `prendre --pid $$` joué dans un appel et l'action dans un autre,
c'est un jeton qui ne protège rien. Relevé, `prendre`, `trap` de `rendre`, puis
l'action, **dans le même appel** (ou le même script). Une action plus longue que
le délai d'un appel se lance en arrière-plan (`run_in_background`) **dans ce
même appel**, jamais en deux.

```bash
EM="${CLAUDE_PLUGIN_ROOT}/skills/_partage/scripts/etat-machine.py"
python3 "$EM" releve                       # 1. verdict en 1re ligne ; saturée : stop
python3 "$EM" prendre "<action>" --plan "<titre du plan>" --attendre 0 --pid $$ \
  || exit $?                               # 2. 0 accordé, 3 occupé, 4 saturée, 5 verrou inaccessible, 2 usage
trap 'python3 "$EM" rendre --pid $$' EXIT  # 3. rendu même si l'action échoue
<l'action>                                 # 4. la suite, l'e2e, l'éval
```

`$$` est le PID du shell de l'appel : il vit autant que l'action, et c'est le
`trap` qui rend le jeton à sa sortie. (Dans un sous-shell `( … )`, `$$` reste
celui du shell **parent** ; `$BASHPID` donne celui du sous-shell.) `--attendre
<s>` fait réessayer une prise sur un jeton tenu ; le détail des attentes par
paliers est plus bas.

`etat-machine.py qui` dit qui le tient. Le journal gagne, sur chaque action
lourde, une ligne `Machine : <verdict> — attente <n> min` (verdict du relevé au
moment de la prise, durée réellement attendue ; `0` si aucune).

## Le profil machine

Le nombre de places et les seuils ne sont pas les mêmes partout : une machine les
déclare dans un **profil**, fichier JSON hors dépôt. Il est désigné par la variable
`PLANS_NOTION_MACHINE_PROFIL` ; sans elle, `${XDG_CONFIG_HOME:-~/.config}/plans-notion/machine.json`
est lu s'il existe. Ni l'un ni l'autre : pas de profil, et ce sont les valeurs du VPS.

Clés, toutes optionnelles :

- `machine` : libellé libre ;
- `places_lourdes` : entier ≥ 1 (VPS : 1) ;
- `seuil_mem_full_avg60`, `seuil_cpu_some_avg10` : nombres (VPS : 40 et 50) ;
- `seuil_mem_disponible_ko` : entier ≥ 0 (VPS : 1 572 864, soit 1,5 Go) ;
- `seuil_io_some_avg60` : nombre de 0 à 100, pression disque « some » sur 60 s ;
  absent, la pression disque n'est pas contrôlée ;
- `verrou` : chemin **absolu** du fichier de jeton. Sans elle, le fichier est
  `${XDG_STATE_HOME:-~/.local/state}/plans-notion/lourd.lock`. Avec la clé, le
  dossier parent **n'est pas créé** : absent, c'est une erreur ;
- les clés `seconde_place_*` : voir « La seconde place, sous condition » plus bas.

Une clé inconnue, une valeur du mauvais type, un JSON invalide, ou une variable
qui pointe vers un fichier absent : erreur, code 2, sur toutes les commandes, avec
un message `profil machine : <fichier> : …`. Pas de repli silencieux. Dans
`sous-jeton.sh`, ce code 2 fait sortir la commande en 75, sans la jouer.

Le **verrou** (le fichier de jeton) répond en **code 5** quand il est inaccessible :
ouverture, lecture ou écriture refusée, dossier parent absent avec la clé `verrou`.
Le message part sur la sortie d'erreur, sans trace. `sous-jeton.sh` sort alors en 75
lui aussi. Le relevé, lui, ne sort jamais en 5 : un verrou illisible ne compte aucun
détenteur.

Exemple, le Mac (POC du 2026-10-16 : suite pytest lourde, 52 s seule, 214 s par
instance avec quatre en parallèle, aucun échec nouveau ; sonde
`plans-notion:sondeur` a25e4515bc8cecb21) :

```json
{"machine": "mac-m1max-64go", "places_lourdes": 4}
```

Sur macOS, `/proc` n'existe pas : le jeton (heure de démarrage du détenteur) et les
familles lourdes (suite de tests, `claude plugin eval`…) se lisent par `ps`. Limite à
garder en tête : la pression CPU et la mémoire ne se lisent pas, donc le relevé ne
rend jamais `saturée` et ne rend `chargée` que sur une famille lourde active. Le
profil du Mac règle le **nombre de places** du jeton, pas la mesure de charge.

## La seconde place, sous condition

Le VPS n'a qu'une place. Une machine peut en ouvrir une seconde dans son profil, avec
les clés `seconde_place_seuil_io_some_avg60`, `seconde_place_seuil_mem_full_avg60`,
`seconde_place_mem_disponible_ko`, et le couple `seconde_place_cgroup` (chemin
absolu) et `seconde_place_cgroup_part_max` (0 à 1, qui vont ensemble). Ces clés ne
jouent que si l'accord serait la seconde place ou plus, donc avec un détenteur vivant.
Une clé posée refuse si sa mesure est illisible, ou si le seuil est atteint, seuil
inclus. Pour le cgroup, `memory.max` à `max` veut dire sans plafond.

Un refus ne sort pas tout de suite : l'appelant reste en file, puis sort en code 3 à la
fin de son attente, avec la mesure en cause. La première place ne dépend jamais de ces
clés.

Une commande qui ne doit jamais prendre la seconde place passe `prendre
--premiere-place` : elle n'est accordée que sans détenteur vivant, mais une autre peut
ensuite la rejoindre. `sous-jeton.sh` la demande pour une commande `docker`, et le hook
pour une session dont le dossier est sous `/srv/data` (un `cd` dans la commande ne
compte pas). Une commande lancée sous un ancêtre qui tient déjà le jeton hérite de sa
place.

## Machine `chargée`

Le jeton est pris, ou on l'attend, mais **quelqu'un d'autre fait déjà
travailler la machine**. On prévient, on attend par paliers, on avance :

1. **Annoncer.** `ListAgents`, filtré sur les sessions de **cette machine** à
   l'état `busy`, puis un `SendMessage` court à chacune : « je dois lancer
   <action> pour <plan>, durée estimée <n> min ; préviens-moi si tu lances une
   action lourde ».
2. **Attendre par paliers.** Un nouveau relevé **toutes les 2 minutes**, pas en
   boucle serrée. Pendant ce temps, **continuer le léger** : les étapes qui ne
   chargent pas la machine (preuves ciblées, rédaction, journal, relectures).
3. **Au-delà de 30 minutes**, ne rien forcer : l'écrire au journal et le dire à
   Benjamin, avec ce qui bloque (`etat-machine.py qui`).

## Machine `saturée`

La mémoire est au bord : lancer quoi que ce soit risque de tuer un processus
d'une autre session. Pour le **geste manuel** : **pas d'attente en boucle**. Prévenir
Benjamin tout de suite (verdict et causes du relevé), noter au journal, continuer le
léger. `prendre` refuse d'ailleurs de lui-même (code 4).

L'**enveloppeur** `sous-jeton.sh` ne fait pas pareil, et c'est voulu : sur un code 4,
il dort `PLANS_NOTION_ATTENTE_SATUREE` secondes (15 s par défaut) et rejoue la prise
jusqu'au plafond d'attente. Ensuite il sort en **code 75**, sans jouer la commande,
avec le détenteur. Une suite lourde lancée sous le jeton attend donc la fin de la
saturation, dans la limite du plafond, puis échoue proprement. Une session qui voit
un 75 doit le dire à Benjamin, pas relancer en boucle.

## La file de la machine : ci, session et planifie

Quand le jeton est tenu, une prise attend dans une **file** inscrite dans le fichier
d'état, à côté des détenteurs (`etat-machine.py`, liste `attente`). Chaque entrée
porte une **classe** :

- `ci` : une action lancée pour la CI ;
- `session` : une action lancée par une session de plan ;
- `planifie` : une tâche planifiée (cron, veille), servie après les deux autres.

Une place libre va au plus ancien `ci`, puis au plus ancien `session`, puis au plus
ancien `planifie`. Une session attend donc derrière une entrée `ci` déjà en file, et une
tâche planifiée attend derrière une entrée `ci` ou `session`. Une tâche `planifie` ne
préempte jamais un détenteur : elle n'entre que dans une place libre, et ne retire
personne. Un appelant qui n'est pas en tête ne prend pas la place : il reçoit le code 3
à l'expiration de son attente. Le
rang tient à la date d'arrivée, et un appelant qui rappelle garde sa place. Une
entrée retient les autres tant qu'elle a été revue depuis 90 secondes ; plus
ancienne, elle reste inscrite sans rien retenir. Une entrée disparaît à l'accord,
à `rendre`, ou quand son porteur meurt. Un demandeur qui abandonne alors que son porteur
reste vivant retire son entrée par `etat-machine.py rendre --pid <porteur>` ; sinon elle
retient la file 90 secondes après sa dernière visite, puis reste inscrite sans retenir
personne tant que son porteur vit.

La classe se choisit à la prise : `etat-machine.py prendre … --classe ci|session|planifie`.
Sans l'option, c'est `session`, et `sous-jeton.sh` prend toujours en `session`.
**Aucun appelant du dépôt ne passe encore `--classe ci` ni `--classe planifie`** : les
classes existent, rien ne les pose. Les files ci et planifie ne sont donc pas encore
alimentées.

## Plusieurs plans

Le plan maître porte une section **« File des actions lourdes »**. Le pilote y
range les suites, e2e et évals de **tous** les plans et les prend dans l'ordre
de la file, chacune avec son jeton : **au plus autant** qu'il y a de places (une
seule sur le VPS) tiennent le jeton à la fois. Le parallèle reste la règle pour tout le reste :
la file ne concerne que ce qui est lourd.
