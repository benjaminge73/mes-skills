# Les chapitres Critères de réussite, Restes, Questions ouvertes, Exécution et Journal d'exécution — détail

Référence de `plan-notion`, lue **avant d'écrire ou de remettre à jour** l'un de ces chapitres. Le déroulé et l'ordre des chapitres restent dans `SKILL.md` (§3).

## Sommaire

- La section `Critères de réussite`
- Le chapitre `Restes`
- Les questions ouvertes
- La section `Avis de Hal`
- Le chapitre `La suite`
- Le chapitre `Exécution`
- Le `Journal d'exécution`

### La section `Critères de réussite`

Elle vient juste après le `Récap` et avant `Restes`. Elle dit à quoi l'on reconnaît que le plan
est réussi : **chaque critère, avec la commande qui le vérifie**.

- Une puce par critère : ce qu'on doit observer, puis la commande et ce qu'elle rend.
- Quand aucune commande n'existe, la puce le dit : `vérifié par Benjamin : <ce qu'il regardera>`.
  La session n'invente pas de commande pour remplir la case.

### Le chapitre `Restes`

Chaque ligne `ouvert` de la base « Restes » des dépôts du plan, relevée
à la création (`SKILL.md`, §2, « Relever les restes »), est
tranchée ici (`${CLAUDE_PLUGIN_ROOT}/skills/_partage/restes.md`, règle 7). Le chapitre est un H2
`## Restes`, placé après `Critères de réussite`, et il porte **deux intertitres en gras**, pas des
titres : **Repris dans le plan**, puis **Non repris dans le plan**. Une reprise ne se range jamais
sous le second, une « laissée ouverte » jamais sous le premier.

- **par défaut, la ligne est reprise** : sous **Repris dans le plan**, une puce de
  premier niveau par ligne, son titre en lien, puis `Pour` et `Condition`. Pas de puce
  d'introduction portant un lien dans ce chapitre : la garde compte les reprises sur ces puces.
  Une ligne `décision` reprise devient en plus une question du chapitre `Questions ouvertes`, avec le lien
  de la ligne dans son encadré ;
- **une ligne n'est laissée ouverte** que pour une raison de la liste fermée de la règle 7, (a) à
  (e) : sous **Non repris dans le plan**, sa puce porte le titre en lien et la mention `laissée
  ouverte (<lettre>) : <raison>` (par exemple « — laissée ouverte (d) : contredit le sujet, Benjamin
  tranche »). Lettre absente, hors liste ou raison vide : `restes-repris.py` refuse le passage à
  `en revue` ;
- **plafond** et surplus en `(p)` : règle 7 de `restes.md`, seule source ;
- un plan qui touche plusieurs dépôts répète les deux intertitres sous un H3 `owner/repo` par dépôt.

**À la création de la page, et pas avant**, la propriété `Repris par` de chaque ligne **reprise**
reçoit la page du plan (relation), et son `État` passe à `repris`. Une ligne laissée ouverte
garde son `État`.

### Les questions ouvertes

Chaque question est une **fiche de décisions** : un titre H3 et **un seul encadré**, qui porte tout ce qu'il faut pour trancher. C'est le format de toute question d'un plan (retenu d'après le POC P2, qui se lit plus vite qu'une question étalée sur plusieurs blocs). Le modèle complet est plus bas.

**Le titre.** Un H3 juste au-dessus de l'encadré : `Q1 — Titre court de la question`, précédé de 🧭 tant qu'elle est ouverte et de ✅ une fois tranchée. C'est ce titre qui la fait apparaître dans la table des matières ; l'encadré seul y est invisible. Quand une question passe au vert, **mettre à jour le H3 en même temps que l'encadré** : un sommaire qui dit 🧭 pour une question tranchée ment.

**L'encadré.** Sa couleur dit l'état de la question :

- 🧭 **fond orange = ouverte.** Elle le reste tant que la réponse n'est pas *écrite dans la page* — avoir une intuition sur la réponse ne suffit pas.
- ✅ **fond vert = tranchée.** La ligne en gras porte alors la réponse retenue, à la place de la question.

Il contient, dans cet ordre :

1. la question **en gras**, puis une à deux lignes de contexte : ce que la réponse change, le risque ;
2. un tableau au format `<table>` de Notion, une ligne par option, colonnes **Option · Ce que ça change · Coût · Reco** (« non indiqué » si le coût est inconnu) ;
3. une ligne `Exemple : …`, un cas concret ;
4. les cases à cocher, courtes : `- [ ] (a) libellé court`, la reco en premier avec `(reco)`, et toujours en dernier `Autre / complément →`.

**Une seule place pour les cases : l'encadré.** Jamais de case dans le tableau, jamais une seconde fiche de la même question ailleurs dans la page. Rien ne se perd à la rédaction : contexte, coût de chaque option, risque, preuve et reco doivent tous figurer dans la fiche.

Une reco non contestée s'applique par défaut (voir plus bas), et c'est **au moment
où on l'applique** que l'encadré passe au vert, avec la mention
`(reco appliquée par défaut)`. Avant ce moment, la question n'a pas de réponse et
le cadre reste orange : un vert posé d'avance ferait passer une supposition pour
un accord.

Les règles de l'encadré :

- **Cases vides.** Toutes laissées vides, la reco comprise. **Ne jamais précocher, pas même la reco** : une case cochée par moi est indistinguable d'une case cochée par Benjamin à la passe suivante, et fait passer une proposition pour une décision. Seule exception : la question née verte d'un choix validé, décrite plus bas, dont la case est cochée et citée.
- **Sans réponse, la reco s'applique.** Benjamin ne répond qu'aux désaccords.
**Modèle complet** (exemple fictif, données inventées : seule la forme compte) :

```markdown
### 🧭 Q1 — Ordre de la migration

<callout icon="🧭" color="orange_bg">
	**Migrer le schéma avant ou après le déploiement ?**
	Avant : le nouveau code lit déjà la colonne. Après : l'ancien code tourne quelques minutes sur le nouveau schéma. Risque : une écriture perdue si l'ordre est inversé.
	<table header-row="true">
	<tr><td>Option</td><td>Ce que ça change</td><td>Coût</td><td>Reco</td></tr>
	<tr><td>(a) avant le déploiement</td><td>migration additive, l'ancien code l'ignore</td><td>non indiqué</td><td>reco</td></tr>
	<tr><td>(b) après le déploiement</td><td>pas de colonne orpheline pendant la bascule</td><td>non indiqué</td><td>—</td></tr>
	</table>
	Exemple : ajouter une colonne nullable passe avant ; supprimer une colonne passe après.
	- [ ] (a) avant le déploiement (reco)
	- [ ] (b) après le déploiement
	- [ ] Autre / complément →
</callout>

### ✅ Q2 — Index sur la colonne de tri

<callout icon="✅" color="green_bg">
	**Index composite sur la colonne de tri : oui.** (choix validé par Benjamin)
	Sans index, le tri relit toute la table à chaque affichage. Risque : un index de plus à maintenir à chaque écriture.
	<table header-row="true">
	<tr><td>Option</td><td>Ce que ça change</td><td>Coût</td><td>Reco</td></tr>
	<tr><td>(a) index composite</td><td>tri sur l'index</td><td>non indiqué</td><td>reco</td></tr>
	<tr><td>(b) pas d'index</td><td>rien à maintenir</td><td>non indiqué</td><td>—</td></tr>
	</table>
	Exemple : une liste de cent mille lignes triée par date.
	- [x] (a) index composite (reco)
	- [ ] (b) pas d'index
	- [ ] Autre / complément →
</callout>

Preuve : dispense — parce que choix de gouvernance de Benjamin, 2026-12-24 : « on prend l'index composite »
```

- **À chaque passe, relire le texte EN FACE de chaque case cochée**, et pas
  seulement quelles cases le sont — en particulier ce qui suit
  `Autre / complément →`. Benjamin répond dans le corps de la page aussi souvent
  qu'en commentaire ; `get-comments` ne le montre pas. Une reco cochée *et* un
  `Autre` rempli veut dire « oui, mais » — les deux comptent.
- **Une question ne s'écrit qu'après l'enquête**, et pas avant (section
  « L'enquête avant les options », dans `enquete.md`). Une contrainte mesurée vaut mieux qu'une option
  plausible : la moitié des décisions de ce dispositif ont changé après
  vérification. Et si l'enquête donne la réponse, la question naît **verte** — on
  n'ouvre pas une question pour faire joli dans le sommaire.

La ligne `Preuve :` se pose sous l'encadré **au moment où la question passe au vert**,
y compris quand la reco s'applique par défaut : elle est prouvée elle aussi. Une
question née verte porte sa preuve de `lecture`, de `commande` ou de `dispense` dès sa création.
Format et types : `${CLAUDE_PLUGIN_ROOT}/skills/_partage/poc.md`, « La preuve de chaque réponse ».

**La question née verte d'un choix validé.** Un choix que Benjamin valide **en
toutes lettres** dans la session (« oui, on prend X », « je valide l'option B »)
ne reste pas une reco : il s'écrit comme une question née verte, **la case de son
choix cochée**, et sa ligne de preuve cite son message mot pour mot :

`Preuve : dispense — parce que choix de gouvernance de Benjamin, <date> : « <citation> »`

- **Citation exacte, date du message.** Recopiée du fil, sans paraphrase : une
  citation reformulée ne prouve rien. Le brainstorming, à la remise, liste ces
  choix avec leur citation ; c'est la liste à écrire ici.
- **Sans citation, pas de case.** Un « oui » au design ne vaut pas choix validé
  en toutes lettres : c'est l'option écartée, faire valoir ce « oui » pour `valide`.
  Sans ligne citée, la case reste vide et la question reste orange.
- **Une reco non contestée reste orange** tant que la réponse n'est pas écrite,
  sans case cochée (règle de la reco plus haut).
- L'encadré passe au vert avec `(choix validé par Benjamin)` à la place de
  `(reco appliquée par défaut)`, et le H3 passe à `✅ Q<n> — …` dans le même geste.

### La section `Avis de Hal`

Dans la structure de la page, la section `Avis de Hal` se place **juste après le chapitre
`Questions ouvertes`**, et avant `La suite`. Elle ne reçoit que la relecture du plan par Hal
(`${CLAUDE_PLUGIN_ROOT}/skills/_partage/demander-a-hal.md`, § 1 bis) : la session ne la remplit
pas à la main, elle y recopie l'avis rendu, puis sa réponse à chaque réserve.

Pour chaque tour (deux au plus), **le titre reste visible** : une ligne `###` hors de tout bloc replié,
qui porte la date et le verdict, `### Tour 1 — <date> — VERDICT: RESERVES` (ou `VERDICT: OK`). Le
titre est ce qui se lit dans la table des matières et sans déplier. Un titre replié sortirait de la
table des matières, d'où le `###` placé hors du bloc.

Le **corps** du tour va dans un bloc `<toggle>` replié, juste en dessous, dont le contenu s'indente
d'une tabulation (`_partage/schemas.md`). Il porte les réserves `R<n>` avec la source de chacune, les
rubriques « Ce que j'ai vérifié », « À vérifier par la session » et « Commandes jouées par Hal ». Sous
chaque réserve, la réponse de la session : retenue ou écartée, et pourquoi. Après le tour 2, un
encadré « Réserves restantes » liste ce qui reste ouvert ; il reste **hors du bloc replié**, pour
rester visible sans déplier.

Si Hal ne rend pas d'avis, la section porte la variante « Avis non rendu : <erreur>, deux essais,
<dates> », et rien d'autre n'y est inventé.

Hal ne coche aucune case de cette section ni des questions ouvertes. La décision reste à Benjamin.
Le détail de la relecture (pré-lecture, repli, registre) est dans
`${CLAUDE_PLUGIN_ROOT}/skills/_partage/relecture-par-hal.md`.

### Le chapitre `La suite`

`La suite` n'est pas une réserve où l'on range ce qu'on n'a pas envie de faire :
c'est le chapitre de ce que le plan **ne** fait **pas**, et chaque ligne y a une
raison. Un élément qui arrive ici passe d'abord le tri, dans cet ordre, et **la
première réponse qui s'applique décide** :

1. **Déjà porté par un autre plan** (une étape, une question, un plan nommé et lié)
   → il reste là-bas ; `La suite` le cite en une ligne, avec le lien. Un « à
   reprendre dans un plan CI » sans plan nommé n'est pas un report : le plan n'existe
   pas, passer au 3.
2. **Trop gros pour ce plan** — la mesure de `_partage/decouvertes.md` §1 : il revient
   sur une décision tranchée, coûte (argent, quota, plus d'une étape), touche la
   sécurité, est irréversible, ou ne tient pas en une étape → c'est un **plan à part
   entière**. Il se crée en `brouillon` dans la même passe quand ses contours sont
   clairs, sinon il part en question à Benjamin ; `La suite` cite son titre et son
   lien, et **la réponse de la session le dit** (plan créé, ou question posée) : le
   chapitre n'est pas l'endroit où Benjamin l'apprend. Un point qui dépend de la réponse à une question (« si Q3 (b), … ») n'est pas
   un élément de `La suite` : il s'écrit dans l'option de la question.
3. **Sinon** — réversible, hors sécurité, petit (une étape) → il **entre dans le plan** :
   une étape du chapitre `Exécution`, avec tous ses champs, et une retouche datée
   (`_maj AAAA-MM-JJ — ajouté depuis « La suite » parce que …`). La ligne disparaît de
   `La suite` ; la laisser aux deux endroits ferait croire qu'elle est faite et qu'elle
   ne l'est pas.

Restent dans `La suite`, parce qu'aucune étape ne peut les porter : ce qui **attend un
événement** (une mesure à N jours, un merge, une version publiée), écrit avec son
déclencheur et son propriétaire, et cité par sa ligne `suivi` de la base « Restes » (`_partage/restes.md`) ; ce que **Benjamin a écarté** en toutes lettres, cité
avec sa décision. Une ligne sans déclencheur ni
propriétaire se range donc au 1, au 2 ou au 3, jamais ici. Le chapitre est « Rien. » quand
tout a trouvé sa place.

**À chaque passe**, relire `La suite` avec ce tri : un élément qui a attendu depuis la
passe d'avant entre dans le plan s'il remplit le 3. Sur un plan encore à `brouillon`,
`en revue` ou `valide`, c'est une retouche ordinaire ; sur un plan déjà ouvert à
l'exécution, c'est une découverte comme une autre (`_partage/decouvertes.md` §2 : une
étape `D<n>`).

### Le chapitre `Exécution`

Présent **dès la première version du plan**, jamais repoussé au moment de coder.
C'est là que le plan cesse d'être une intention : si on ne sait pas encore
l'écrire, c'est qu'on ne sait pas encore ce qu'on va faire, et c'est cette
ignorance-là qu'il faut rendre visible.

**En tête du chapitre, avant le tableau, une ligne `Coût estimé : …`.** Elle
recopie les médianes du barème de `${CLAUDE_PLUGIN_ROOT}/skills/_partage/cout-des-plans.md`
pour les types de session que ce plan annonce — plan seul, exécution seule, ou
les deux dans une même session —, avec la date du barème. Les dollars sont
d'équivalent API ; **aucun pourcentage de quota**. Une étape sans médiane mesurée
n'a pas de coût estimé : la ligne le dit, elle n'invente pas de chiffre. Le mot
**dollars s'écrit en toutes lettres, jamais le signe** : deux « $ » dans un même
paragraphe font une formule dans Notion (piège 7 de
`${CLAUDE_PLUGIN_ROOT}/skills/_partage/ecrire-dans-notion.md`). Exemple :
`Coût estimé : plan seul, médiane 14 dollars ; exécution seule, médiane 28 dollars (barème du 2026-10-12, dollars d'équivalent API ; aucune médiane par étape n'est encore mesurée).`

**En tête du chapitre, un tableau `Étape · Fichiers touchés · Dépend de ·
Vague · Relecture`**, une ligne par étape — le pre-flight scan du chapitre : il donne
d'un coup d'œil ce qui se recoupe, avant même d'entrer dans le détail de
chaque étape. La colonne `Vague` est **proposée** ici : deux étapes vont
dans la même vague si elles ne partagent aucun fichier, si aucune ne dépend
de l'autre, et si aucun fichier partagé (config, README, `CLAUDE.md`, test de
décompte) n'est touché par les deux. Mais c'est `executer-plan-notion` qui la
**calcule** à l'ouverture de l'exécution (`remise-a-jour-execution.md`) : le plan **déclare**, il
n'**ordonnance** pas — calculer les vagues ici ferait mentir un plan qui
change d'ordre en route sans que le tableau ne le sache.

La colonne `Relecture` dit, étape par étape, comment le relecteur la voit :
`étape` (relue seule, dès qu'elle est commitée) pour ce qui mérite un regard
à part — une migration, un contrat d'API, un schéma —, `lot` (relue d'un seul
coup avec les étapes `lot` consécutives) pour ce qui est petit ou sans
risque, comme dix lignes de doc. Une puce `Relecture` dans l'étape l'emporte sur la colonne ; une étape sans l'une ni l'autre, et sans puce `Impact fonctionnel` ni `Affichage`, se lit `étape`. Les deux régimes, la définition du lot et la décision de Benjamin du
2026-09-30 (Q6, qui remplace celle du 2026-09-23) sont dans
`${CLAUDE_PLUGIN_ROOT}/skills/_partage/revue.md`.

**Si le plan modifie un plugin d'un dépôt qui a un banc d'évals par catégorie** (un
`evals/categories.json`), le chapitre porte une ligne `Évals à jouer : <catégories> —
pourquoi`, ou `aucun — <raison>`. **Le défaut est `aucun — <raison>`** : la fumée (la
tête seule, un passage, quelques dollars) ne se joue que si Benjamin la demande dans son
message courant ; la session pose alors le label `fumee`, la PR s'ouvre en brouillon puis
passe prête, et elle ne pose jamais ce label de sa propre initiative. **Le plan ne
propose jamais de lui-même des catégories, un A/B, un banc `aa` ni la mesure d'un
plancher** : la ligne ne porte des catégories ou `tout` que si Benjamin le demande. Une
catégorie neuve s'écrit sans plancher : la fumée l'écarte, nommée et non jugée, jusqu'à
ce que Benjamin décide de la mesurer. Si des catégories sont demandées, leur coût est
annoncé dans la ligne avant de poser le label. « Tout » est demander le label `evals`
pour tout le banc ; « aucun » ne le demande pas. La CI refuse une sélection qui ne
couvre pas un skill touché, et joue tout le banc pour `_partage/`, les hooks ou le banc
lui-même. Coûts : fiche `claude plugin eval` de
`${CLAUDE_PLUGIN_ROOT}/skills/_partage/outils-connecteurs-et-evals.md`.

**Une étape = un titre H3** : `Étape 1 — Titre court de l'étape`. Comme pour les
questions, c'est le H3 qui met l'étape dans la table des matières et permet d'y
sauter directement ; une simple liste numérotée n'y apparaît pas. La numérotation
vit dans le titre. Si une passe fusionne ou supprime des étapes, renuméroter les
H3 pour que le sommaire reste une suite sans trou.

Sous chaque titre, le contenu de l'étape tient en **quatre champs**, dans cet ordre (Q2) :

- **Résultat attendu** : ce que l'étape doit avoir produit, dit assez précisément pour qu'un relecteur
  sans le plan puisse vérifier qu'il est là.
- **Fichiers touchés**, chemin par chemin, en distinguant créé / modifié / supprimé. Une doc qui
  deviendra fausse après l'étape passe aussi ici, pour être corrigée dans la même étape.
- **Preuve de fin** : la commande ou l'observation qui dit que l'étape est faite. Pour une étape qui
  écrit du code, elle **nomme le test et la panne qu'il attrape** : le comportement cassé qu'il doit
  voir rouge avant d'écrire le code. Un test par panne nommée (budget de tests). Une étape sans code
  n'a qu'une commande, et « — » n'y est pas une réponse.

  📄 `${CLAUDE_PLUGIN_ROOT}/skills/_partage/bons-tests.md`
- **Dépend de** — les étapes et les questions dont l'étape a besoin, « — » si
  aucune. C'est cette ligne, reprise dans le tableau de tête de chapitre, que
  `executer-plan-notion` lit pour calculer les vagues d'exécution. Dans le
  tableau, elle s'écrit **en numéros nus séparés par des virgules** : `1, 3, Q2`,
  `D1`, `C1`, ou `toutes`, jamais « étapes 1 à 9 » ni une phrase. `vagues.py`
  refuse une cellule qui cite une étape d'une façon qu'il ne lit pas, ou une
  étape absente du tableau ; la raison (« même fichier ») va dans le détail de
  l'étape, pas dans la cellule.

Deux champs s'ajoutent **seulement s'ils servent** :

- **Interfaces** — quand une autre étape consomme ce que celle-ci produit : les signatures exactes,
  nom de fonction et arguments, type de retour, clé de config, format de fichier. Ex. :
  `resume(ligne: LigneFacture, locale: str) -> str`. L'exécutant ne voit que son étape : une
  interface qu'elle ne nomme pas, il la devine. Idée reprise de `obra/superpowers`
  (skill `writing-plans`, licence MIT).
- **Affichage** — quand l'écran change : la partie de la maquette que l'étape réalise (chapitre
  `Maquette`). Sans écran changé, la ligne est omise, et ne se remplit pas de « Rien ».

**Relecture** et **Vague** ne s'écrivent pas dans l'étape : elles restent dans le tableau de tête.

Retirés, et ils ne reviennent pas dans l'étape : **Choix d'architecture** (il va dans les questions
ouvertes), **Docs relues** (une doc à corriger est un fichier touché), **Taille**, **Blocs touchés**,
**Impact technique**, et la puce **Test attendu** (fondue dans la « Preuve de fin »).

Ce chapitre **bouge à chaque passe**, pour deux raisons distinctes :

- une question tranchée peut supprimer une étape, en fusionner deux, ou en
  retourner une ;
- une investigation peut découvrir ce que le plan ignorait — un appelant oublié,
  une contrainte du framework, un fichier généré. **Ce qui est découvert
  s'écrit**, avec sa conséquence sur les étapes, même si personne ne l'a demandé.
  Une découverte gardée en tête disparaît au compactage du contexte.
  Le tri (retouche datée, ou question à Benjamin) suit
  `${CLAUDE_PLUGIN_ROOT}/skills/_partage/decouvertes.md` : ce fichier dit quand une
  découverte est une question plutôt qu'une retouche directe du chapitre.

Toute modification d'une étape déjà écrite se **date** en fin d'entrée :
`_maj 2026-08-17 — étapes 3 et 4 fusionnées, la réponse à Q2 supprime le cache._`
Sans cette trace, on ne distingue plus ce qui a été décidé de ce qui a dérivé.

### Le `Journal d'exécution`

Il se remplit à l'exécution, mais **sa structure est celle-ci, et elle vaut aussi
bien quand c'est `executer-plan-notion` qui écrit que quand une passe de plan
vient relire** :

**Une entrée = un titre H3**, repris mot pour mot du chapitre `Exécution` :
`Étape 1 — Titre court de l'étape`. Sans ce titre, l'entrée n'existe pas dans la
table des matières — Notion n'y met que les *headings* — et le journal d'un plan
de dix étapes devient un mur qu'on fait défiler pour retrouver ce qui s'est passé
à l'étape 3. Les entrées hors étape prennent le même traitement : `Ouverture` au
démarrage de l'exécution, `État final` à la clôture.

**Le titre reste visible, le corps se replie.** Le `###` de chaque entrée reste hors de tout bloc, pour
la table des matières ; le contenu va dans un bloc `<toggle>` juste dessous, indenté d'une tabulation.
Le corps porte au moins les **quatre puces que lisent les scripts**, chacune en gras et suivie
de ` :` : **Preuve**, **Commit**, **Découvertes**, **Verdict**. Selon l'étape, s'y ajoutent :
**Revue** (étape dont la Relecture du chapitre vaut « étape », le défaut), **Maquette** (étape
dont l'Impact fonctionnel, ou Affichage, n'est pas « Rien »), et **Effets** (ce que le
changement touche ailleurs, exigée à partir de la première étape qui la porte). Le détail de
chaque puce, et ce qui en exempte une étape, est dans `executer-plan-notion/journal.md` pour
Preuve, Commit, Découvertes, Verdict et Effets, dans `_partage/revue.md` pour Revue (et ses
exemptions), et dans `executer-plan-notion/apres-chaque-etape.md` pour Maquette.

Les titres du journal **répondent** à ceux du chapitre `Exécution` : même
numéro, même libellé. Le sommaire met alors le prévu et le réalisé côte à côte, et
l'écart entre les deux se voit sans ouvrir la page.

**Un journal déjà commencé sans titres se chapitre à la passe suivante**, avant
d'y ajouter quoi que ce soit : découper le texte existant par étape, poser les H3
au-dessus, **sans reformuler une seule ligne de ce qui est écrit** (§4). Un
journal à moitié chapitré est pire qu'un journal plat — le sommaire annonce alors
une complétude qu'il n'a pas.
