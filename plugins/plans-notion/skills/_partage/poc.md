# Le POC et la répétition à blanc

Fichier **partagé**, lu par `plan-notion` à la conception (avant de passer un
plan à `valide`) et par `executer-plan-notion` à l'exécution, pour noter au
journal l'écart entre ce que le POC avait mesuré et ce que l'exécution a
trouvé. Comme `vagues.md` et `preuve-du-rouge.md`, il vit à un seul endroit
pour que les skills gardent leur taille : la règle ne se duplique pas, elle se
référence. Écarté : écrire ce gabarit dans `plan-notion/SKILL.md`, qui pèse déjà
près de 800 lignes.

Sommaire :

- Pourquoi ce fichier
- La répétition à blanc
- Le POC de décision : le gabarit en douze points
- La preuve de chaque réponse
- Qui joue le POC
- La frontière : ce qui est un POC, ce qui est une étape
- Le code jetable

Il ne dit pas *comment* découper un plan en étapes ni *quand* les paralléliser
(`${CLAUDE_PLUGIN_ROOT}/skills/_partage/vagues.md`), ni *comment* prouver qu'un
test a mordu (`${CLAUDE_PLUGIN_ROOT}/skills/_partage/preuve-du-rouge.md`).
Il dit *quoi* vérifier **avant** de valider un plan, pour que la première
surprise n'arrive pas en pleine exécution : une répétition à blanc de ce qui
est déjà écrit, et, quand une option du plan repose sur une incertitude
mesurable, un POC (preuve de concept : une mesure jetable, faite avant de
choisir) qui la lève.

## Pourquoi ce fichier

Le relevé des 43 plans exécutés du 2026-09-08 au 2026-09-28, en cinq lignes :

- **632 surprises relevées** dans ces 43 plans : un fait que le plan ne
  connaissait pas et que l'exécution a découvert.
- **Le ratio « trouvable » n'a pas bougé** : 74,6 % (235 surprises sur 315
  libellées) contre 78,6 % au rétex précédent. Environ les trois quarts de
  ce qui surprend auraient pu être vus avant, et cette part ne recule pas.
- **La moitié des surprises n'a pas de libellé** (317 sur 632) : personne n'a
  écrit ce qui avait manqué, donc personne ne peut le prévenir la fois
  suivante.
- **Le remède le moins cher** : lire le code, 43 % des cas ; le POC, 20 % ;
  compter sur les données réelles, 13 %.
- **Un POC l'aurait aussi attrapée** dans 48 % des cas (58 % en comptant les
  cas où il l'aurait attrapée en partie), et il est **seul efficace** sur
  quatre angles : l'outil (ce qu'il fait vraiment), l'environnement, les
  données, le quota. Lire le code ne dit rien de ces quatre-là.

Le POC ne remplace donc pas l'enquête : il prend le relais là où lire ne
suffit plus.

## La répétition à blanc

**Systématique, avant de passer un plan à `valide`.** Elle se joue dans un
worktree **détaché** sur `origin/main`, jamais sur une branche de travail ni
dans le checkout principal, et retiré dans la même passe :

```bash
git worktree add --detach <chemin> origin/main
# ... les quatre gestes ci-dessous ...
git worktree remove --force <chemin>
```

Les quatre gestes, dans cet ordre :

1. **Jouer chaque commande de preuve écrite au plan**, telle quelle, à
   l'endroit où l'exécution la jouera. Une commande qu'on n'a jamais lancée est
   une hypothèse : elle peut sortir en code 2 faute d'entrée, ou porter un
   `--check` qui exige un zéro impossible à son rang dans le plan.
2. **Lire l'état de départ sur la CI de `main`, sans jouer la suite complète sur
   le serveur** (`gh run list --branch main --limit 1`). Une suite déjà rouge sur
   `main` se voit ici, en une minute, et non à la troisième étape en cherchant ce
   que l'étape a cassé. **Inventorier aussi
   les garde-fous** du dépôt (hooks, CI, protections de branche) : ce sont eux
   qui refusent un geste que le plan croyait permis.
3. **Faire un appel d'essai par outil externe** que le plan utilise, dans la
   limite du registre des quotas (`${CLAUDE_PLUGIN_ROOT}/skills/_partage/outils-et-quotas.md`) : un seul
   appel, pour voir la forme de la réponse, le coût réel et les droits du
   compte, jamais un lot.
4. **Refaire les comptages avec le chargeur réel du dépôt**, sur tout le
   corpus concerné, jamais avec un parseur écrit pour l'occasion : un parseur
   de circonstance lit le corpus comme son auteur l'imagine, le chargeur du
   dépôt le lit comme l'exécution le lira.

**Pour un lot** (le même geste sur beaucoup d'éléments), l'exécution commence par trois éléments : on corrige la consigne sur ce qu'ils montrent, puis seulement on traite le reste.

Un plan `Bounded` (périmètre fermé, sans outil externe) ne joue que les gestes
1 et 2 : il n'y a rien à essayer chez un tiers, et le corpus, s'il y en a un,
est celui que la suite complète charge déjà.

**Un script plutôt qu'une liste à suivre.** Ce qui se calcule se scripte : le
geste 2 et l'inventaire des garde-fous se jouent d'un coup avec
`${CLAUDE_PLUGIN_ROOT}/skills/_partage/scripts/etat-de-depart.sh --sans-repetition [<dépôt>]`, qui
rend un bloc court prêt à recopier. Il ne modifie rien dans le dépôt inspecté :
`--sans-repetition` nomme la suite sans la jouer (sans l'option, il la joue dans
une copie jetable de `HEAD`, et le plan ne le demande pas sur le serveur). L'`enqueteur` (`agents/enqueteur.md`, case C3) en cite le
bloc dans sa fiche ; la liste à suivre à la main dépendait de la mémoire de
celui qui l'appliquait, et un hook redécouvert en trois plans en est la preuve.

**Le résultat va dans les preuves repliées de `Ce qu'il faut savoir`**, sous un
intertitre « État de départ » : les commandes jouées, leurs sorties, le décompte de la
suite, les comptages. Seule sa conclusion reste parmi les dix lignes. Un plan `valide` sans cette section n'a pas eu sa
répétition.

Ce que la répétition a déjà attrapé, anonymisé :

- une commande de preuve qui sortait en code 2 quand on la lançait sans
  entrée ;
- un `--check` censé rendre 0 alors que l'étape qui le fait passer venait plus
  tard dans le plan ;
- une suite déjà rouge sur `main`, découverte en route, alors qu'on la
  croyait verte ;
- un hook de dépôt (un garde-fou qui refuse certains gestes au commit)
  redécouvert, à chaque fois en cours d'exécution, dans trois plans distincts :
  `etat-de-depart.sh` l'aurait nommé (`core.hooksPath`, `.pre-commit-config.yaml`,
  `.husky/`) avant `valide`.

## Le POC de décision : le gabarit en douze points

Quand une option du plan **dépend d'une incertitude mesurable** — le taux de
réussite d'un outil, le volume réel d'une population, le coût d'un appel — le
plan ne tranche pas sur une impression : il fait un POC, avant `valide`. Le
gabarit tient en douze points, tous à remplir, même par « sans objet, parce
que… » :

1. **Question et décision pilotée.** La question s'écrit en une phrase et
   nomme la décision qu'elle commande : « si la mesure dit X, l'option A ; si
   elle dit Y, l'option B ». Un POC sans décision au bout est de la curiosité.
2. **Population réelle recomptée.** Le nombre d'éléments sur lesquels la
   décision portera, recompté par commande, pas repris d'un plan précédent ni
   d'une estimation. Un volume repris de mémoire s'est trouvé faux de 80 %.
3. **Jeux nommés, lus séparément, taille minimale justifiée.** Au moins un jeu
   tiré au hasard (le taux moyen), un jeu de vérité humaine (ce qu'une
   personne a déjà tranché), un jeu de cas durs (le pire cas). Chacun se lit
   à part, jamais fondu dans une moyenne, et sa taille se justifie : pourquoi
   ce nombre suffit à distinguer les deux options.
4. **Seuil de décision et seuil d'arrêt, écrits avant la mesure.** Le seuil
   dit à partir de quand l'option est retenue ; l'arrêt dit à partir de quand
   on cesse de mesurer et on écarte. Les deux s'écrivent avant de voir un
   seul chiffre.
5. **Rejeu de stabilité.** Rejouer le même jeu une seconde fois : un résultat
   qui change d'un passage à l'autre ne tranche rien, et il vaut mieux le
   savoir avant de bâtir dessus.
6. **Anti-biais.** Jugement à l'aveugle quand un humain ou un modèle note ;
   rien du banc d'essai dans la consigne de l'outil mesuré ; **jamais de
   rejeu sur les cas qui ont servi à corriger** l'outil, sans quoi on mesure
   ce qu'on a appris et non ce qu'il sait faire.
7. **Coût et quota lus au registre.** Le coût d'un appel et le quota se lisent
   dans `${CLAUDE_PLUGIN_ROOT}/skills/_partage/outils-et-quotas.md`, jamais de mémoire. Un appel d'essai
   précède tout lot, et le lot porte un plafond écrit (`--max-appels` ou
   l'équivalent) qui coupe la mesure au lieu de la laisser courir.
   Qui joue l'appel d'essai et le lot : voir « Qui joue le POC » plus bas.
8. **Chiffres fondateurs vérifiés par commande.** Chaque chiffre sur lequel
   repose la question (volume, coût unitaire, taux de départ) est recalculé
   par une commande dont la sortie est recopiée. Un chiffre non vérifié ne
   fonde rien.
9. **Ce que le POC ne mesure pas.** Une ligne honnête sur ses angles morts :
   la population qu'il n'a pas couverte, le cas qu'il n'a pas pu simuler.
   Elle empêche d'étendre la conclusion au-delà de ce qui a été vu.
10. **Critère coût / bénéfice.** Ce que la mesure coûte (appels, temps de
    pilotage, quota) comparé à ce que l'erreur de décision coûterait. Un POC
    qui coûte plus cher que l'erreur qu'il évite ne se fait pas : on tranche
    avec le doute écrit.
11. **Écart POC / exécution, noté au journal.** Pour chaque étape qui repose
    sur le POC, `executer-plan-notion` écrit dans l'entrée de cette étape du
    journal une ligne au format « POC : 8, exécuté : 39 » : ce que la mesure
    avait annoncé, ce que l'exécution a trouvé, avec un renvoi à ce fichier.
    C'est ce qui permet de savoir, plan après plan, si les POC sont fiables.
12. **Coût de pilotage chiffré, à côté de chaque option.** Chaque option du
    plan porte, à côté de sa description, ce que sa mise en œuvre coûte à
    piloter (nombre d'étapes, de sous-agents, d'appels, de relectures). Une
    option moins chère à construire et plus chère à surveiller ne se voit
    qu'avec ce chiffre.

Exemples réels, anonymisés, de ce qui a marché :

- **Un seuil écrit avant la mesure, avec son « arrêt si ».** « Si l'agent dit
  oui à confiance ≥ 0,80 à plus de 2 de ces 19 propositions, la publication
  automatique reste fermée. » La raison, donnée dans le plan : « écrire la
  règle avant de voir les chiffres empêche de choisir un gagnant puis de lui
  trouver des raisons. »
- **Des jeux nommés et séparés** : 73 corrections humaines (la vérité), 360
  cas tirés au hasard (le taux moyen), 80 cas sans sous-catégorie (le cas
  dur). Chaque jeu s'est lu à part, sans être fondu dans une moyenne.
- **Une stabilité rejouée** : 498 résultats identiques sur 503 au second
  passage.
- **Un plafond d'appels écrit avant** : 1 500 prévus, 430 réels.
- **Un abandon prévu d'avance** : le plan disait à quel chiffre l'option serait
  écartée.

Exemples réels, anonymisés, de ce qui a manqué — chacun avec **la vérification
qui l'aurait attrapé**, une commande ou un contrôle à jouer avant `valide` :

- **Une mesure renvoyée à l'exécution** : la question a été posée au plan, mais
  sa mesure a été remise à une étape, donc après le choix de l'option.
  *Vérification* : relire la page dans l'ordre et chercher la ligne de
  résultat de la mesure **avant** la ligne qui tranche l'option ; si elle
  n'est que dans une étape, le POC n'a pas eu lieu.
- **Un jeu biaisé** : 19 cas durs présentés comme un taux, alors qu'ils
  donnaient le pire cas, pas la moyenne. *Vérification* : pour chaque jeu, la
  commande qui le tire et son effectif (`wc -l`) ; un jeu qui n'est pas tiré
  au hasard ne s'annonce jamais comme un taux.
- **Un POC hors population réelle** : mesuré sur des exemples choisis à la
  main, pas sur ce que le traitement recevrait. *Vérification* : tirer
  l'échantillon par une commande sur les données réelles (`shuf -n`), et
  comparer une de ses caractéristiques (taille, source) à celle de la
  population recomptée au point 2.
- **Des chiffres fondateurs faux** : un coût de vision mesuré à 27,5 $ par
  guide contre 1,04 $ estimé. *Vérification* : un appel d'essai unique (geste 3
  de la répétition), puis la multiplication écrite — coût unitaire mesuré
  × volume recompté — avant tout lot.
- **Un masque de champs d'API laissé par défaut** : l'outil rendait moins
  que ce que le plan supposait, et personne ne l'avait regardé.
  *Vérification* : dans l'appel d'essai, lister les clés de la réponse
  (`jq 'keys'`) et les comparer une à une aux champs dont le plan a besoin.
- **Un volume faux de 80 %**, repris d'un plan précédent sans recomptage.
  *Vérification* : la commande de comptage du point 2, rejouée avec le
  chargeur du dépôt (geste 4) et sa sortie recopiée.
- **Un POC sans critère d'arrêt** : 115 requêtes lancées pour deux trouvailles,
  faute d'avoir écrit à partir de quand s'arrêter. *Vérification* : le plan
  porte un seuil d'arrêt chiffré et un plafond d'appels (`--max-appels` ou
  l'équivalent) **avant** le lot ; sans eux, le lot ne part pas.

**Une leçon arrive avec son cas.** Ce qu'on ajoute ici comme « ce qui a manqué »
sans qu'un cas rejouable l'attrape reste une opinion : la leçon s'écrit avec la
vérification ci-dessus **et** son cas d'éval, celui qui échoue quand la leçon
est oubliée. La façon de l'écrire vit dans `docs/tester-un-skill.md`, hors
plugin — un renvoi en texte, pas un chemin que le skill chargerait.

## La preuve de chaque réponse

Chaque question tranchée (✅) d'un plan Notion, et chaque décision `D<n>` d'un
plan natif, porte une ligne `Preuve : <type> — <détail>`. Elle se place **avant**
`valide` pour un plan Notion, et avant `ExitPlanMode` pour un plan natif. Le
pourquoi tient en une phrase : une réponse sans preuve est une opinion, et un
choix qu'on peut vérifier aujourd'hui ne se reporte pas à l'exécution, où le
vérifier coûte une étape cassée ou un POC refait.

Les quatre types, un par puce, au format exact :

- **`POC`** — `Preuve : POC — agent plans-notion:<sondeur|evaluateur> · <agentId> · <modèle servi> (résultat en une phrase)`.
  `<agentId>` est celui que l'outil `Agent` rend à l'appel. `<modèle servi>` se
  relève par `python3 "${CLAUDE_PLUGIN_ROOT}/skills/_partage/scripts/modele-sous-agent.py" <agentId> --agent plans-notion:<agent>`,
  jamais recopié de mémoire. Le modèle servi doit être celui que déclare la
  définition de l'agent (`plugins/plans-notion/agents/<agent>.md`), Opus compris :
  un agent qui a hérité du modèle de la session sert un autre modèle que le sien, et
  un relevé qui s'en écarte ne vaut pas preuve. Seule une montée de l'escalade bornée
  (`executer-plan-notion/etapes.md`, « L'escalade bornée ») fait exception : la ligne
  la nomme en écrivant « escalade bornée » dans son résultat, sans négation (« sans »,
  « pas de », « pas d' », « aucune » juste devant). Le modèle servi doit alors être le
  palier au-dessus de celui de la définition (haiku → sonnet, sonnet → opus) ; une
  définition déjà en Opus n'a pas de montée, et une ligne qui la nomme est refusée.
- **`commande`** — `Preuve : commande — <commande> → <ce qu'elle a rendu>` : une
  commande de lecture rapide (grep, ls, wc, git log), sans appel d'outil externe
  et sans dépense. Ce qui appelle un outil externe, coûte, ou mesure un volume
  réel dont dépend l'option est un POC, et se délègue. Compter les lignes d'un
  fichier du dépôt reste une lecture ; compter le corpus réel qui tranche ne l'est pas.
- **`lecture`** — `Preuve : lecture — <chemin>:<ligne> (ce que le passage dit)` :
  un fichier du dépôt ou une doc installée, lu pour de bon, et non repéré par une
  recherche qui le mentionne. Hors dépôt (doc installée, page web, autre dépôt) :
  le chemin commence par `~` ou `/`, est une URL, un domaine suivi d'une barre, ou
  la mention « hors dépôt » le précède ; pas de `:<ligne>`, mais un détail, par
  exemple `lecture — ~/.hermes/docs/x.md (ce que dit la section)`. Un chemin du
  dépôt exige `:<ligne>`, par exemple `lecture — skills/_partage/poc.md:217 (la règle)`,
  et le script ne vérifie son existence que si on lui passe `--depot`.
- **`dispense`** — `Preuve : dispense — parce que <raison>` : un choix de
  préférence ou de gouvernance, qui ne dépend d'aucun comportement mesurable. La
  raison est obligatoire : une dispense sans « parce que » n'est pas une dispense.

Une reco appliquée par défaut (aucune case cochée) porte aussi sa preuve :
l'absence de réponse n'est pas l'absence de preuve. Une reco qu'on applique sans
l'avoir vérifiée passe dans le plan comme une décision, et personne ne la rouvre.

Une question née verte (l'enquête avait déjà donné la réponse avant qu'on la
pose) porte la preuve de ce qui l'a tranchée : une `lecture` ou une `commande`
le plus souvent, un `POC` si la réponse venait d'une mesure. Une question verte
n'a jamais été ouverte, donc personne n'a regardé d'où venait sa réponse.

Un choix que Benjamin valide en toutes lettres dans la session naît lui aussi vert :
sa preuve est une `dispense` qui cite sa phrase mot pour mot, avec sa date (voir
`plan-notion/chapitres-questions-execution.md`, « La question née verte d'un choix validé »).
La règle de fréquence reste telle quelle : une dispense qui recopie une phrase de Benjamin n'est pas un contournement.

Non rétroactif : la règle vaut pour tout passage à `valide` à partir de la
version 0.26.0 du plugin. Un plan déjà `valide` n'est pas recontrôlé : on ne
réécrit pas une décision au regard d'une règle qui n'existait pas quand elle a
été prise.

La fréquence des dispenses se surveille : si plus de la moitié des réponses d'un
plan sont des dispenses, la règle est contournée.

## Qui joue le POC

**Le pilote ne joue jamais la mesure lui-même.** Il conçoit le POC, écrit le
brief, lit le résultat et conclut ; il ne compte pas, n'essaie pas l'outil, ne
note pas. Le pourquoi : le pilote tourne sur le modèle de sa session, qui est
cher, et mesurer soi-même mêle conception et mesure. Ce qui garantit le bon
modèle, c'est l'agent nommé, pas la discipline ; ce qui prouve que la mesure a
été déléguée, c'est la trace : la ligne `Preuve : POC` cite l'`agentId` et le
modèle relevé (voir « La preuve de chaque réponse » plus haut).

Il délègue le geste de mesure seulement, et à l'un de deux agents selon la nature
de la question.

- **POC mécanique → agent `sondeur`** (`subagent_type: "plans-notion:sondeur"`).
  La réponse sort d'une commande : compter des entrées, voir la forme d'une
  réponse d'outil, lire le coût ou le droit d'un compte. L'agent porte son
  modèle et son effort dans son frontmatter.
  Définition : `${CLAUDE_PLUGIN_ROOT}/agents/sondeur.md`.
- **POC de jugement → agent `evaluateur`** (`subagent_type: "plans-notion:evaluateur"`),
  jamais un `general-purpose`. Le jugement, c'est rejouer un skill ou une tâche,
  noter, transcrire, comparer des variantes. Pour un POC de jugement, le brief
  contient la grille écrite **avant** la mesure. L'agent porte Sonnet et
  l'effort high dans sa définition : `${CLAUDE_PLUGIN_ROOT}/agents/evaluateur.md`.

Pour les deux agents, **aucun paramètre `model` ni `effort` à l'appel, sauf une montée de l'escalade bornée** (`executer-plan-notion/etapes.md`, « L'escalade bornée »).
Le paramètre `model` de l'appel l'emporte sur le frontmatter de l'agent, qui
passe avant la variable `CLAUDE_CODE_SUBAGENT_MODEL` et le modèle de la session :
un paramètre ajouté écrase donc le modèle que la définition fixe. À l'inverse,
un agent non nommé, comme un `general-purpose`, tourne sur le modèle de la
session. Dans les deux cas, la mesure ne tourne pas sur le modèle prévu.

Règle de tri : la question est **mécanique** si le brief demande de jouer des
commandes, de compter ou de mesurer une grandeur vérifiable ; elle est de
**jugement** si le brief demande de rejouer un skill ou une tâche, de noter, de
transcrire ou de comparer des variantes. Une question qui mêle les deux se
découpe : la partie mesurable part au `sondeur`, le reste à l'`evaluateur`.

Pourquoi ce partage. Le `sondeur` a une liste d'outils fermée, donc un contexte
de départ bas, et c'est ce qui le rend moins cher qu'un agent hérité. Sur six
tâches mécaniques à vérité connue (POC P1 du 2026-10-09), Haiku `high` a
répondu juste six fois sur six, comme Sonnet `high`. Cette mesure ne porte que
sur du mécanique : elle ne dit rien du jugement, d'où Sonnet pour l'agent de
jugement, l'`evaluateur`.

La conclusion ne se délègue jamais. Ni le `sondeur` ni l'`evaluateur` ne disent
quelle option retenir : le premier rend les commandes jouées, leurs sorties et
les chiffres demandés ; le second rend les notes et les extraits qui les fondent.
Le pilote lit, conclut, et écrit la ligne de décision dans le plan. Un `sondeur`
qui reçoit une question de jugement rend `BLOCKED` : c'est voulu, la question
repart vers l'`evaluateur`. L'`evaluateur` fait de même devant un fait mécanique,
qui repart vers le `sondeur`.

Un plan sans incertitude mesurable ne lance aucun de ces deux agents. Sans POC,
il n'y a rien à déléguer.

## La frontière : ce qui est un POC, ce qui est une étape

Un POC **tranche une option** ; il se joue **avant `valide`**, et son résultat
va dans le plan. Un banc d'essai qui **est le livrable** — l'outil de mesure
que Benjamin veut garder, rejouer, faire évoluer — n'est pas un POC : c'est
une étape d'exécution, avec sa liste de fichiers, ses tests et sa preuve.

Le test pour trancher : « si je supprime ce code après avoir lu son résultat,
le plan y perd-il quelque chose ? » Non : c'est un POC. Oui : c'est une étape.

## Le code jetable

Le code d'un POC est **jetable**, et il se traite comme tel :

- **Dans le scratchpad seulement**, jamais dans le dépôt : pas de commit, pas
  de branche, pas de fichier « temporaire » qui traîne dans l'arbre.
- **Supprimé dès que son résultat est sur la page** du plan : le chiffre y est,
  le script n'a plus de raison d'exister.
- **Un `du -sh` du scratchpad en fin de passe**, pour vérifier que rien n'y
  reste. Décision de Benjamin : « il faut systématiquement le nettoyer pour ne
  pas perdre de place sur le VPS ». Le scratchpad d'une seule session a pesé
  336 Mo, avec un disque déjà à 83 %.
- **Un script qui mérite de survivre devient une étape d'exécution**, réécrit
  avec ses tests (`${CLAUDE_PLUGIN_ROOT}/skills/_partage/bons-tests.md`,
  `${CLAUDE_PLUGIN_ROOT}/skills/_partage/preuve-du-rouge.md`) : on ne garde pas
  un brouillon de mesure au motif qu'il a servi.
