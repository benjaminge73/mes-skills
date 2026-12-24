# Tester un skill avant de le publier

Ce dépôt est public et ses plugins partent dans **toutes** les sessions de
Benjamin dès le merge (voir `CLAUDE.md`, « Ouvrir une PR ici, c'est demander la
publication »). La CI vérifie des manifestes, des renvois et un numéro de
version ; elle ne dit **rien de la justesse d'une consigne**. Ce document dit
comment on la prouve.

> ⚠️ **Rien de ce qui suit ne se lance sans demande explicite de Benjamin** dans son
> message courant (décision du 2026-10-16) : une éval coûte des jetons et du temps.
> Hors CI, `evals/outillage/lancer.sh` refuse (code 64) sans `EVALS_DEMANDE_PAR_BENJAMIN=1`,
> variable à ne poser que sur cette demande. Le pré-vol et `--estimer` sont gratuits.
> Une seule exception datée.
> Exception tranchée par Benjamin le 2026-11-24 : le cron de la boucle de la liste de relecture
> (`evals/banc-relecture/boucle_liste.py`, créé par Hal) mesure sans demande dans le message courant, dans un
> plafond d'environ 5 dollars par mois. Il n'appelle pas `lancer.sh` : la variable ne s'y pose pas.
> Campagne close, plus une exception : l'ombre d'une semaine (`evals/banc-relecture/ombre_semaine.py --cron`,
> décision de Benjamin du 2026-11-28) a fini le 2026-12-05, et son cron est retiré. Relancer une campagne
> demande l'accord de Benjamin dans son message. Hors de l'exception ci-dessus, la règle tient telle quelle.
> En CI, le banc (A/B) ne part que sur le label `evals` ou en lancement manuel ; la **fumée**
> (la tête seule, quelques dollars) ne part que sur le label `fumee`, à la demande : elle ne
> part plus seule sur une PR qui touche un skill (décision du 2026-10-27, qui remplace celle du
> 2026-10-16, qui la gardait sans label). [La fumée](#la-fumée--ce-quelle-voit-ce-quelle-ne-voit-pas) dit comment la demander.

La règle vit ici, à la racine, et non dans un plugin : elle concerne qui
**modifie** un skill de ce dépôt, pas qui s'en sert ailleurs. Un fichier
`_partage/` l'aurait envoyée chez tous les utilisateurs et aurait exigé une
montée de version à chaque retouche.

- [Deux paliers](#deux-paliers)
- [La veille avant la PR](#la-veille-avant-la-pr)
- [Écrire un cas](#écrire-un-cas)
- [Le format d'un cas](#le-format-dun-cas)
- [Mesurer le bruit avant de fixer un seuil](#mesurer-le-bruit-avant-de-fixer-un-seuil)
- [Comparer deux versions](#comparer-deux-versions)
- [La forme de la consigne et les micro-tests de formulation](#la-forme-de-la-consigne-et-les-micro-tests-de-formulation)
- [Choisir les évals d'une PR](#choisir-les-évals-dune-pr)
- [Lancer une évaluation](#lancer-une-évaluation)
- [La fumée : ce qu'elle voit, ce qu'elle ne voit pas](#la-fumée--ce-quelle-voit-ce-quelle-ne-voit-pas)
- [Rejeu réel : quand et combien](#rejeu-réel--quand-et-combien)
- [Ce que la méthode interdit](#ce-que-la-méthode-interdit)
- [Où tourne quoi](#où-tourne-quoi)
- [Le jeton de CI](#le-jeton-de-ci)

## Deux paliers

| Palier | Où | Quand | Ce qu'il prouve |
|---|---|---|---|
| **Cas simulés**, publics | `evals/<plugin>/` dans ce dépôt | joués en CI **à la demande** (label `evals`, [voir plus bas](#choisir-les-évals-dune-pr)) ; une [fumée](#la-fumée--ce-quelle-voit-ce-quelle-ne-voit-pas) part aussi à la demande, sur le label `fumee`, pour une PR qui touche `skills/`, `agents/`, un hook ou `_partage/` | qu'une consigne produit le bon état final sur une situation inventée |
| **Cas réels**, privés | `bancs/skills/` dans le dépôt privé `hermes-custom` | rejoués **en local** pour tout changement de doctrine | que la consigne tient sur de vraies situations, qu'on ne publie pas |

Le second palier est privé parce que les cas réels contiennent des noms de
dépôts, de plans et de pages Notion. Le premier est le filet de tous les jours ;
le second est celui qu'on rejoue quand la **doctrine** bouge (une règle qui
change de sens, pas une reformulation).

Les cas simulés sont joués par `claude plugin eval` (natif Claude Code), qui
lit `evals/<cas>/case.yaml` — ou `prompt.md` plus `graders/*.md` — et joue
**3 passages par cas**. Ils vivent à la racine du dépôt et non dans les
plugins : `experimental.evals` hors de la racine du plugin est ignoré, et
`scripts/evals_ab.py` les assemble donc dans une copie temporaire du plugin au
moment de jouer.

## Écrire un cas

**Un juge se prouve avant de juger.** Pour chaque cas, avant de le garder :

1. **un oracle** — une sortie écrite à la main, qu'on sait bonne — **passe** ;
2. **un témoin nul** — une sortie vide, ou l'état de départ sans rien faire —
   **échoue**.

Un cas dont le témoin nul passe ne mesure rien : il est trop indulgent. Un cas
dont l'oracle échoue mesure autre chose que ce qu'on croit.

**Ordre.** On écrit le cas, on vérifie son oracle et son témoin nul, avant la consigne longue.
Un cas se relit dans une session qui n'a pas écrit la consigne : celle qui l'a écrite ne voit plus ce qui manque.

Ensuite :

- **Juger l'état final** — un fichier écrit, un commit fait, une commande
  lancée — **jamais le récit** que le modèle en fait. Un modèle raconte très bien
  ce qu'il n'a pas fait.
- **Des cas négatifs** : la situation où le skill ne doit **pas** se déclencher,
  ou doit refuser. Un banc fait de seuls cas positifs récompense un skill qui
  se déclenche sur tout. Compter 15 à 100 cas au total, dont des négatifs.
- **Les juges gratuits d'abord** : `regex`, `tool_used`, `file_exists`. Le juge
  `llm` coûte et bruite sur les longs fichiers ; on préfère un `regex` sur un
  bloc court et structuré. Un `regex` sur un fichier se déclare
  `target: {source: file, path: …}` et lit le disque **en fin de passage** : un
  fichier créé, modifié **ou préexistant**. `file_exists`, lui, ne voit que les
  fichiers **créés pendant le passage**.
- **`tool_used` : `min` vaut 1 par défaut.** « Jamais appelé » s'écrit donc
  `min: 0` **et** `max: 0` ; avec `max: 0` seul, le juge échoue toujours. Et
  pour qu'un skill de plugin puisse être appelé, `Skill` doit figurer dans
  `allowed_tools`. Un cas dont un juge ne peut pas passer avec les outils
  accordés émet un avertissement au chargement : le lire.
- **Les tags filtrent avec `--tag`**, qu'ils soient posés dans le frontmatter de
  `prompt.md` ou dans `case.yaml` (`tags: [lecture]`). Un cas qui a besoin de
  Bash n'a simplement pas le tag `lecture` : il ne se joue alors que sur le
  runner GitHub (voir [Où tourne quoi](#où-tourne-quoi)).
- **Un cas qui ne se charge pas** fait sortir `claude plugin eval` en **code 1**,
  le même code qu'un score sous le seuil. Le code de sortie seul ne distingue
  donc pas une panne d'un mauvais score : lire la sortie. Seule une erreur de
  syntaxe YAML a été vue rejetée au chargement ; un type de juge inconnu ou une
  regex invalide ne l'ont pas été lors d'un essai, et c'est pourquoi le pré-vol
  de `evals_ab.py` (sans modèle, sans coût) compte. Pour vérifier gratuitement
  que la suite se charge : `--tag inexistant` sort proprement (« No eval cases
  found »).
- **Toute leçon ajoutée à un skill arrive avec son cas.** Pas de règle nouvelle
  dans un `SKILL.md`, un agent ou un `_partage/` sans le cas qui la prouve dans
  la même PR.

## Le format d'un cas

Ce que le lanceur charge tient dans un format précis. Un cas est un dossier
`evals/<plugin>/<cas>/` qui porte un `case.yaml`, un `prompt.md` (frontmatter
plus consigne), ou les deux.

- **`case.yaml`** exige `schema_version: "1.1"` et `name`.
- **Le frontmatter de `prompt.md`** n'accepte que : `schema_version`, `name`,
  `description`, `tags`, `plugins`, `runs`, `expected_outcome`, `model`,
  `max_turns`, `timeout_seconds`, `allowed_tools`, `artifact_publish`,
  `growthbook_overrides`, `append_system_prompt`, `env`. Toute autre clé, dont
  `context`, est une erreur.
- **Quand les deux fichiers coexistent, ils fusionnent** : `prompt.md` gagne sur
  les clés de haut niveau et sur `execution`, les `graders` s'additionnent.
  C'est la forme à utiliser dès qu'un cas a besoin d'un scaffold, puisque
  `context.scaffold_script` ne va que dans `case.yaml`.
- **Le scaffold** (`context.scaffold_script`, chemin relatif au dossier du cas)
  prépare l'état de départ. Il n'est joué qu'avec `--scaffold`, en bash, **hors
  bac à sable et sous le compte de l'utilisateur**, dans le répertoire de travail
  de l'agent : un dossier vide sous le `TMPDIR` de l'éval, avec `HOME`
  redéfini et un environnement minimal. Il dispose de 120 s ; un échec donne un
  score de 0. Comme il n'est pas isolé, la règle est qu'**un `fixture.sh`
  n'écrit que dans son répertoire courant**.
- **Les motifs `regex` s'évaluent en JavaScript** dans `claude plugin eval`,
  mais avec le module `re` de **Python** dans le pré-vol d'`evals_ab.py` : les
  deux ne se valent pas. Par exemple `clé\b` : en Python `é` est une lettre, en
  JavaScript sans le drapeau `u` non, donc un motif peut passer le pré-vol et se
  comporter autrement en vrai. Écrire des motifs qui ont le même sens des deux
  côtés : `(?!\w)` plutôt que `\b` après une lettre accentuée, pas de syntaxe
  propre à Python (`(?P<nom>…)`, drapeaux en ligne `(?i)`), et passer par
  `flags:` pour les drapeaux.
- **Le modèle** : jouer les cas avec un modèle de taille courante, pas un petit
  modèle. La CI joue **Sonnet (`claude-sonnet-5-5`) en effort `high`**, fixés par
  `EVALS_MODELE` et `EVALS_EFFORT` dans le job `evals` de `ci.yml` (le lanceur
  `evals/outillage/lancer.sh` a les mêmes défauts, et exporte l'effort en
  `CLAUDE_CODE_EFFORT_LEVEL`, la variable que `claude plugin eval` lit ; en local,
  le même lanceur pose aussi deux gardes avant de jouer, dites dans
  [Où tourne quoi](#où-tourne-quoi)). Mesuré sur
  le cas `hook-claude` (3 passages) : Sonnet appelle le skill 3 fois sur 3 et
  obtient 90 %, contre 95 % pour Opus ; l'effort `high` fait réfléchir 4 800 à
  7 800 jetons, contre 350 à 550 en `low`. Au passage de fumée, haiku n'a pas
  appelé l'outil `Skill` : il a écrit « à la manière » du skill, ce qui ne prouve
  rien. Un petit modèle ne sert qu'à vérifier un format. Un skill délégué à un autre modèle se mesure aussi sur ce modèle (`EVALS_MODELE`), à la demande seulement.
- **Aucun hook git ne tourne pendant un cas.** `claude plugin eval` les coupe à
  chaque passage, sans option pour les rétablir
  ([doc officielle](https://code.claude.com/docs/en/plugin-evals.md), « For each
  run, Claude Code switches off git hooks »). Une fixture qui compte sur un hook
  (journal `.evals/commits.log` écrit par `post-commit`, refus d'un `pre-commit`)
  produit un cas impossible à réussir : constaté au diagnostic du 2026-12-14
  ([`evals/RESULTATS.md`](../evals/RESULTATS.md)). Aucun cas neuf ne s'appuie sur
  un hook git ; les cas existants restent à reconstruire.

## Mesurer le bruit avant de fixer un seuil

Un modèle ne rend pas deux fois la même chose : le score d'un cas varie d'un
passage à l'autre. Un écart de score ne veut donc rien dire tant qu'on ne sait
pas de combien un skill **identique à lui-même** varie.

**Le seuil se fixe d'après le bruit mesuré, jamais avant.** On le mesure en
**A/A** : la même version contre elle-même.

```bash
python3 scripts/evals_ab.py --plugin <nom> --mode aa --tete <ref> \
    --sortie-bruit <fichier> -- --runs 3
```

En mode `aa`, seule la tête est jouée (deux fois) : `--base` n'y sert à rien.
Tout ce qui suit `--` est transmis tel quel au lanceur (`--runs 3` : trois
passages par cas) ; `--runs` n'est pas une option d'`evals_ab.py`. Le mode `aa`
affiche son coût (les deux passages joués). **Si un des deux jeux a des sessions
en erreur, il rend le code 4 et n'écrit aucun fichier de bruit** : un bruit
mesuré sur une panne serait trop large, et toute A/B qui le lirait jugerait avec
un seuil faux. Il faut alors rejouer la mesure.

Ordre de grandeur, pour savoir à quoi s'attendre, tant qu'aucune mesure
n'existe. L'intervalle de confiance à 95 % d'**une** moyenne vaut environ
`1/√(n·R)` pour `n` cas et `R` passages. Mais on compare **deux** moyennes, la
base et la tête, qui portent chacune leur bruit : leurs variances
s'additionnent, et l'écart est `√2` fois plus incertain qu'une moyenne seule.
`evals_ab.py` estime donc le bruit d'un écart à `√2/√(n·R)` en moyenne
globale, et à `√2/√R` par cas. Avec 18 cas et 3 passages,
`√2/√54 ≈ 0,19` : **± 19 points** sur la moyenne, et `√2/√3 ≈ 0,82` :
± 82 points par cas. Un écart de 8 points entre deux versions ne prouve rien à
cette taille ; prendre `1/√(n·R)` (≈ 0,14) ferait passer pour un signal ce
qui n'est que du hasard.

Cette estimation n'est qu'un **repli**. Dès que l'A/A a été joué avec
`--sortie-bruit <fichier>`, on la remplace par le bruit **mesuré** en passant ce
fichier à `--bruit` lors de la comparaison : c'est lui la référence, il dépend
des cas réels et non d'une formule.

**Le seuil par cas est plus large que l'intervalle d'un cas**, et c'est voulu.
Tester chaque cas à 95 % revient, sur `n` cas, à une probabilité
`1 − 0,95ⁿ` qu'**au moins un** dépasse par pur hasard (≈ 60 % pour 18 cas) :
la règle « un cas au-delà du bruit suffit » ferait échouer la CI une fois sur
deux sans aucun changement (comparaisons multiples ; A/A réel du 2026-09-30,
9 cas, où un cas a bougé de −10 pts alors que les deux jeux étaient
identiques). `evals_ab.py` corrige donc le seuil par cas par Bonferroni :
`z_n × rms`, avec `z_n = 1,96` pour un cas, ≈ 2,77 pour 9 cas, **≈ 2,99 pour
18 cas** (rms de 0,0390 : ± 12 pts par cas au lieu de ± 7,6). Le seuil sur la
moyenne ne change pas : c'est une seule comparaison. Les `demi_largeur_ic95_*`
du fichier de bruit restent des mesures brutes, pas les seuils appliqués.

## Comparer deux versions

```bash
python3 scripts/evals_ab.py --plugin <nom> --mode ab --base <ref> --tete <ref> \
    [--prive <chemin-vers-bancs/skills>] [--bruit <fichier>] [--journal] \
    -- --runs 3
```

`evals_ab.py` assemble, pour chaque référence git, une copie temporaire du
plugin avec les cas de `evals/<plugin>/`, joue les deux bras et compare. Avec
`--prive`, il ajoute les cas réels du dépôt privé ; c'est le geste du second
palier. Le script est la source de ses propres options ; ce document ne
recopie que celles qui évitent de payer pour rien. Les résultats se consignent
dans `evals/RESULTATS.md`.

- **`--cas <nom>`** ne joue que ce cas ; l'option se répète
  (`--cas a --cas b`), elle ne prend pas de liste séparée par des virgules. Un nom
  inconnu est un refus avant tout jeu.
- **`--base-rapport <json>`** (ou `--reference`) ne rejoue pas la base : elle est
  lue dans un rapport déjà joué, dont `--base-rapport` extrait les cas choisis
  même s'il porte tout le banc. Un cas absent du rapport est un refus. C'est ce
  que fait la CI avec la base de son cache
  ([plus bas](#choisir-les-évals-dune-pr)).
- **`--estimer`** annonce le coût **avant** de payer, puis s'arrête sans rien
  jouer. Le montant est lu dans le rapport de `--base-rapport` ou `--reference` ;
  seul le bras de tête est compté, multiplié par le `--runs` passé après `--`.
  Sans rapport, c'est un refus : jamais un « 0 $ » qui dirait gratuit. Le geste
  complet est dans [Lancer une évaluation](#lancer-une-évaluation).
- **`--fumee`** joue la tête seule, en un passage : voir
  [La fumée](#la-fumée--ce-quelle-voit-ce-quelle-ne-voit-pas).

**En local, `evals_ab.py` ne prend pas le jeton de la machine lui-même.** C'est
`lancer.sh`, qu'il appelle une fois par bras, qui le prend puis le rend à chaque
appel ([Où tourne quoi](#où-tourne-quoi)). Prendre le jeton à la main avant un
A/B local est donc une erreur : la prise du lanceur trouverait le jeton tenu,
attendrait 300 s (`EVALS_ATTENDRE`), puis refuserait (code 75).

**Le verdict se lit dans `evals_ab.py`, pas dans le code de sortie brut de
`claude plugin eval`.** Ce dernier rend 1 aussi bien pour un cas sous le seuil
que pour un cas qui ne se charge pas, et le lanceur passe `--threshold 0` : le
seuil de l'outil ne juge rien ici. Le script, lui, distingue : `0` pas de recul
au-delà du bruit, `1` recul, `2` erreur d'usage, `3` refus (pré-vol, rapport
partiel, lanceur en échec, donnée illisible), `4` **non concluant**. Le `4` veut
dire qu'un bras a des sessions en erreur (limite de session, délai dépassé) : une
session en erreur n'a rien mesuré du plugin, son score est celui d'une panne.
C'est « panne d'infrastructure, à relancer », jamais un recul ; le `4` prime sur
le `1`, en A/B comme en A/A et en fumée. Sans lui, le rapport d'une tête qui avait
perdu 21 sessions sur 48 à une limite de session se serait lu comme un plugin qui
régresse. Depuis l'étape 1, `evals_ab.py` relance une fois, seuls et dans le même
job, les cas qui portent une session en erreur : le `4` ne sort plus que si cette
relance casse aussi (double panne), et c'est alors seulement qu'on relance le job
à la main.

**Les traces brutes se lisent après un `chmod`.** Le lanceur passe `--keep-temp`, qui
garde les dossiers de passage, mais **scellés** (mode `000`) : pour les lire,
`chmod 700 <dossier> <dossier>/sealed`. La trace d'un passage se trouve ensuite
dans `<TMPDIR>/claude-eval-*/out/trace.jsonl`.

**Lire les résumés (`evals-traces-<plugin>`).** Après chaque run (`ab`, `aa` ou
`diag`), `evals/outillage/resumer_traces.py` écrit un résumé par cas et par passage :
`traces/<cas>/<passage>.json`, avec la réponse finale (4 000 caractères au plus : son
début et sa fin sont conservés, un marqueur `[…coupé…]` remplace le milieu, et la fin
porte le bloc `DECOUVERTES:`) et la liste des outils appelés (entrée tronquée à
120 caractères). En `diag`, le tableau par cas est aussi écrit dans le journal du job :
`gh run view <id> --log` le montre, sans passer par le web. Une trace absente ou
illisible donne un fichier `{"cas", "passage", "illisible"}` : le job ne tombe pas
pour autant.

`<passage>` s'écrit `<bras>-<n>` : `tete-1`, `tete-2`… et `base-1`… En `diag`, seule la
tête est jouée. En `aa`, `base` désigne le premier passage de la tête et `tete` le
second. En `ab` avec la base reprise du cache, la base n'est pas rejouée : seuls les
résumés `tete-*` existent. Le nom d'un dossier `claude-eval-*` ne dit ni le cas ni le
passage : c'est le rapport JSON du lanceur (`cases[].arms.with[].tracePath`), gardé
par `evals_ab.py --conserver`, qui rattache chaque trace.

Le dossier est chiffré avec la partie publique de la clé du VPS
(empreinte `4E70480AE64D523B24AE6E87EDA0EC14F7ADDD57`, fichier
`evals/outillage/evals-traces.pub`) et téléversé 14 jours. Depuis le VPS, dans un
dossier jetable (`~/brouillons/mes-skills/<sujet>/`) :

    gh run download <id-du-run> -n evals-traces-<plugin> -D <dossier>
    gpg --decrypt <dossier>/resumes-<plugin>.tar.gpg | tar -C <dossier> -xf -
    cat <dossier>/traces/<cas>/<passage>.json

`gpg --decrypt` lit la clé privée du trousseau du VPS, sans phrase secrète. La clé
privée ne quitte pas le VPS. Le téléchargement et la lecture ne jouent aucune éval.

**Un changement par tour.** Deux retouches dans la même comparaison, et on ne
sait plus laquelle a bougé le score.

**Un tirage de confirmation** quand l'écart est à la limite du bruit mesuré :
on rejoue, on ne tranche pas sur un seul tirage.

**Lire au moins trois transcriptions par passe**, pas seulement les scores. Un
score identique peut cacher un cas gagné pour la mauvaise raison ; un score en
baisse peut venir d'un juge trop strict. Les transcriptions sont ce qui le dit.
Les résumés de `evals-traces-<plugin>` donnent la réponse finale et les outils de
chaque passage ; la trace brute reste sur le runner, et le résumé suffit pour cette
lecture.

### Les scripts de `_partage`, entre deux versions

Un script de `plugins/<p>/skills/_partage/scripts/` change la sortie de toutes
les sessions qui l'appellent, et aucune éval de skill ne le voit à coup sûr.
`scripts/comparer_versions.py --base <réf>` le vérifie sans rien payer : il extrait
la base par `git archive`, puis rejoue chaque script sur chaque plan de référence
(`scripts/fixtures_plans/`), côté base puis côté tête (`HEAD`, le commit : le travail
non commité n'est pas vu). Chaque couple est joué deux fois de chaque côté. Un écart est une sortie qui
change (code de retour, sortie standard ou d'erreur) ; il refuse la PR, sauf s'il
est déclaré dans un commit de la PR :

    Ecart-admis: <script> — <raison>

Le nom du script peut être donné court (`vagues`) ou complet. La raison est
obligatoire : sans elle, la ligne refuse. Un script dont la sortie varie d'une
exécution à l'autre sur la même version (horodatage, hasard) est listé à part, sans
verdict : il n'est pas comparable. `scripts/ci_locale.sh` joue ce contrôle, dans
le bloc qui a besoin d'une base.

**Le plan est passé comme dernier argument, après les arguments de la table
`ARGUMENTS_PAR_SCRIPT`** (dans `scripts/comparer_versions.py`) : aujourd'hui
`doc-de-cloture.py --porte`, `preparation-prete.py --depot .`,
`preuves-des-etapes.py --apres`. Un script qui n'a pas d'entrée et qui exige une
option ou une sous-commande ne fait que rendre son message d'usage des deux côtés :
il est listé « usage seul », sans compter comme comparé. Le rapport dit combien de
scripts ont été réellement joués, et liste ceux qui ne l'ont pas été. Ajouter une
entrée à la table suppose de vérifier que le script sort de son usage avec elle.

**Limites à connaître** : une entrée qui fait sortir un script de son usage peut
le faire tomber sur « entrée illisible » (chapitre absent d'un plan) : il est alors
compté comme comparé, mais sa logique ne l'est pas. Un changement dans le
chapitre « Exécution », comme celui de `preuves-des-etapes.py --apres`, ne se voit que
sur un plan qui porte ce chapitre. `scripts/fixtures_plans/plan_avec_chapitre.md` en
porte un, mais `preuves-des-etapes.py --apres` y rend le code 1 (message :
`Étape 1 : Relecture « étape » sans ligne Revue`) à la fois sur `origin/main` et sur la
tête : cette fixture ne montre donc pas de passage du code 0 au code 1 entre les deux.
`scripts/fixtures_plans/nouveau-format.md` porte aussi un chapitre « Exécution », et
`scripts/fixtures_plans/questions_ouvertes.md` n'en porte pas.

## La forme de la consigne et les micro-tests de formulation

Cette section reprend deux points du skill `writing-skills` de
[obra/superpowers](https://github.com/obra/superpowers) (MIT, Jesse Vincent / Prime Radiant), « Match the Form to the Failure » et « Micro-Test Wording », adaptés à ce dépôt.

**La forme se choisit selon le type d'échec.** Avant de réécrire une consigne,
dire ce qui a échoué, puis choisir la forme :

- **une règle violée** (le modèle a fait ce qu'il ne fallait pas) → une
  **interdiction explicite**, écrite en toutes lettres : « Ne jamais lancer
  `claude plugin eval` sans `--no-publish` ».
- **une sortie mal formée** (le fond passe, la forme non) → une **recette** : le
  format exact, et un exemple complet à recopier, par exemple
  `Evals: decouvertes — <raison>` pour la ligne `Evals:` de la
  [PR](#choisir-les-évals-dune-pr).
- **un oubli** (une information manque, sans que le modèle le signale) → un
  **champ obligatoire**, que le format rend impossible à omettre. Exemple dans
  le dépôt : le trailer `Eval-cas:` que `scripts/check_lecon_a_son_cas.py` exige.
  Une PR qui touche un skill sans ce trailer ni un fichier de `evals/<nom>/` est
  rouge.

Une forme se prouve comme un cas : un oracle qui passe, un témoin nul qui échoue
(voir [Écrire un cas](#écrire-un-cas)). Pour une sortie mal formée, un juge
`regex` sur la sortie suffit.

**Micro-tests de formulation.** Pour départager deux formulations d'une même
consigne, on ne tranche pas à l'œil : un micro-test joue une situation fixe avec
chaque formulation, et avec un **témoin sans consigne** (la même situation, rien
d'ajouté). Le témoin dit ce que le modèle fait de lui-même ; sans lui, on ne sait
pas si la formulation corrige quelque chose.

- **Au moins 5 passages par variante**, témoin compris. Cinq passages sont un
  plancher, pas une garantie : un écart d'un passage sur cinq (20 points) ne
  tranche rien à lui seul.
- **Le seuil se fixe d'après le bruit mesuré, jamais avant.** On mesure le bruit
  d'abord, en jouant une variante contre elle-même (le principe de l'A/A de
  [Mesurer le bruit](#mesurer-le-bruit-avant-de-fixer-un-seuil)) ; un écart entre
  deux formulations ne compte que s'il dépasse ce bruit.
- **Un micro-test est une éval.** Comme toute éval, il ne se joue que sur
  **demande explicite de Benjamin dans son message courant** (décision du
  2026-10-16, `CLAUDE.md` du dépôt) : il s'écrit sans se jouer.

## Choisir les évals d'une PR

Jouer tout le banc à chaque PR coûte cher et n'apprend rien quand la PR ne
touche qu'un skill : le banc est donc **découpé en catégories**, et la PR dit
lesquelles jouer. Le plan choisit, la CI tient un plancher.

**Les catégories** vivent dans `evals/categories.json`, plugin par plugin ; c'est
la **seule** liste (les cas n'ont pas d'étiquette). Chaque catégorie nomme les
cas qu'elle regroupe et les fichiers qu'elle exerce. Pour `plans-notion` :

| Catégorie | Skills et agents exercés |
|---|---|
| `existant` | `skills/plan-notion/`, `agents/chercheur.md`, `agents/sondeur.md` |
| `bruit` | `skills/plan-notion/` |
| `etat-de-depart` | `skills/plan-notion/`, `agents/enqueteur.md`, `agents/lecteur.md` |
| `maquette` | `skills/plan-notion/` |
| `decouvertes` | `skills/executer-plan-notion/`, `agents/executant.md`, `agents/relecteur.md`, `agents/cloturier.md` |
| `perimetre` | `skills/executer-plan-notion/`, `agents/executant.md` |
| `revue-hors-plan` | `skills/executer-plan-notion/`, `agents/relecteur.md` |
| `escalade-bornee` | `skills/executer-plan-notion/`, `agents/executant.md`, `skills/deleguer-a-haiku/` |
| `delegation` | `skills/deleguer-a-haiku/`, `agents/executant.md` |
| `preuves` | `agents/evaluateur.md` |

La colonne « Skills et agents exercés » ne nomme que les skills et les agents, et aucun cas : les cas de chaque catégorie se lisent dans `evals/categories.json`, clé `cas`. Les fichiers de `skills/_partage/` qu'une catégorie exerce (consignes et scripts partagés, par exemple `cron-a-la-main.md` pour `preuves`) ne sont pas recopiés ici : ils changent presque à chaque PR, et la clé `exerce` de `evals/categories.json` les donne, elle seule.

`preuves` n'a pas de plancher : la fumée la nomme sans la juger, comme le dit
« Une catégorie sans plancher est écartée, et nommée » plus bas.

**Les évals se jouent à la demande, et l'A/B est l'exception.** La CI ne joue
l'A/B que si la PR porte le label `evals`. Sans ce label, rien ne se joue (hors
fumée, qui ne part que sur le label `fumee`) quels que soient les fichiers touchés : `evals_selection.py` ne refuse
plus une PR pour son silence (2026-10-16), pour ne pas tomber à deux reprises sur
la même omission avec « Une leçon a son cas » (`Eval-cas:`, voir plus bas), qui
elle reste contraignante. `Evals: aucun — <raison>` documente le choix si on le
veut. Choisir des catégories implique le label ; `aucun` ne le pose pas.

**Le défaut est `Evals: aucun — <raison>`.** Sans label, rien ne part sur la PR.
Pour un signal franc sur les catégories touchées, il y a la [fumée](#la-fumée--ce-quelle-voit-ce-quelle-ne-voit-pas),
qui se demande par le label `fumee` (quelques dollars, et elle voit un recul franc).
Des catégories (donc le label `evals`) ne se choisissent que sur
demande de Benjamin, et seulement pour deux cas :

- **un changement de règle de comportement** dans un skill, un agent ou un
  `_partage/` : une consigne ajoutée, retirée ou inversée, dont l'effet se mesure
  en points et non en panne ;
- **un changement de modèle ou d'effort d'un agent** (le champ `model` ou
  `effort` de son frontmatter) : c'est exactement ce qu'un recul fin cache.

Une reformulation, une doc, un renvoi corrigé ou un exemple ne méritent pas
l'A/B. **Le coût est annoncé avant de poser le label** : pour tout le banc de `plans-notion`, environ 115 $ par bras (coût par cas du 2026-12-10), soit environ 230 $ pour base et tête. Par catégorie : 3 à 14 $ par catégorie (base et tête), contre 0,54 à 2,38 $ par
catégorie pour la fumée. Ces chiffres sont mesurés le 2026-09-30 sur un banc de 16 cas, non remesurés : le banc compte 26 cas au 2026-10-16 (voir la fiche « claude plugin eval » de `plugins/plans-notion/skills/_partage/outils-connecteurs-et-evals.md`). L'A/B reste le seul juge d'un recul fin ; on ne le
supprime pas, on le garde pour ce qui le justifie.

**Le label est lu par l'API, et le poser lance la CI.** `evals-portee` relit les
labels par `gh api`, comme le corps de la PR, et non dans l'événement : un
« Re-run » rejoue l'événement d'origine, dont les labels sont périmés. Le type
`labeled` fait partie des déclencheurs de `ci.yml`, pour que poser `evals` lance le
banc sans rien pousser. **Un label étranger ne relance ni le banc ni la fumée** :
poser `review-required` sur une PR qui porte déjà `evals` ne doit pas payer un
second banc. `fumee` n'est pas étranger : il lance la fumée seule, et ne relance
rien sur une PR qui porte déjà `evals`. Le contrôle « label ou `aucun` » tourne quand même sur ce run, mais
le verdict n'y est pas rendu à la légère : voir plus bas.

**La ligne `Evals:` du corps de la PR** porte le choix :
`Evals: <catégories séparées par des virgules> — <raison>`, `Evals: tout`, ou
`Evals: aucun — <raison>`. Elle vient de la ligne « Évals à jouer » du chapitre
`Exécution` du plan (`plan-notion` l'écrit, `executer-plan-notion` la recopie et
ne pose le label que si des catégories sont choisies). **Avec le label et sans
cette ligne, la CI joue tout le banc.**

**Le plancher** (`scripts/evals_selection.py`, job `evals-portee`) : chaque
fichier touché sous `skills/` ou `agents/` d'un plugin doit être exercé par au
moins une catégorie choisie, sinon le job est rouge et nomme le fichier. Le
choix reste libre au-dessus du plancher. Un fichier de `skills/_partage/` suit
la même règle qu'un skill : `evals/categories.json` dit, dans la liste `exerce`
de chaque catégorie, quels fichiers partagés elle teste, et la PR choisit parmi
elles. Et le banc entier est joué, quelle que soit la ligne, si la PR touche
`hooks/`, le banc lui-même (`evals/<plugin>/`, `evals/outillage/`,
`evals/categories.json`), `scripts/evals_ab.py`, `scripts/evals_selection.py`,
`ci.yml`, ou un fichier qu'aucune catégorie n'exerce : dans tous ces cas, une
sélection partielle ne prouverait rien. Ce dernier cas ne doit pas arriver :
`scripts/check_skills.py` (règle i) refuse tout fichier de `skills/` ou
`agents/` d'un plugin qui a un banc qu'aucune catégorie n'exerce, donc un
nouveau fichier se déclare dans `evals/categories.json` dans sa propre PR.

**Le job de verdict** s'appelle `Verdict des évals`, nom fixe : c'est lui que
le verrou de `main` exigera, quelle que soit la sélection (les jobs joués
changent d'une PR à l'autre, pas lui). Il compte la portée, les bras de l'A/B
**et la [fumée](#la-fumée--ce-quelle-voit-ce-quelle-ne-voit-pas)** : un job rouge
ou annulé, et il est rouge. **Sur un run déclenché par un label étranger**, tous
les jobs sont sautés et leur « vert » ne dit rien du SHA : le verdict **recopie le
dernier verdict terminé de ce SHA** (lu dans les check-runs, d'où la permission
`checks: read`), et il est rouge s'il n'y en a aucun ou si le dernier était rouge.
Sans cela, poser un label étranger rendrait vert un SHA dont les évals étaient
rouges.

**Éditer le corps de la PR, puis relancer le run.** Le job `evals-portee` relit
le corps de la PR par l'API GitHub à chaque run (et non dans le payload de
l'événement, périmé dès qu'on rejoue un run). Ajouter ou corriger la ligne
`Evals:` demande donc de **relancer le run** (« Re-run all jobs ») ou de pousser
un commit ; c'est aussi ce que dit le message de refus du plancher. `ci.yml`
n'écoute pas `edited` : une édition de titre rejouerait une CI où `evals` est
sauté, et son « Verdict des évals » serait vert sur un commit dont les évals
étaient rouges. Si l'appel API échoue, le job est rouge : il ne se replie jamais
sur « tout » ni sur une sélection vide. Un lancement manuel `ab` ou `aa` a son
propre groupe de concurrence (le mode en fait partie) : un `ab` n'annule plus un
`aa` en cours.

**Un seul banc à la fois, sans annulation.** Les jobs `evals` et `fumee` d'un
plugin partagent le groupe de concurrence `evals-<plugin>`, avec
`cancel-in-progress: false` : tous les bancs puisent dans la limite de débit d'un
même abonnement, et trois bancs simultanés (le 2026-09-30) ont rendu des mesures
inexploitables. Le second run attend donc la fin du premier, et ne l'annule pas. **Une exception,
pour les runs d'une même PR** : ils partagent le groupe de concurrence du workflow
(`concurrency:` en tête de `ci.yml`, `cancel-in-progress: true`), et le run le plus
récent arrête celui qui tourne. Avant le 2026-10-28, c'était le job `annuler-perimes`,
qui coûtait une minute d'Actions par run. Un push rend périmé le run du commit précédent ; avant, sa
fumée (15 à 18 min) gardait le groupe pendant que celle du nouveau commit attendait
derrière (14 min d'attente le 2026-10-15). Un run plus récent n'est jamais annulé, un
label étranger a son propre groupe (il recopie le verdict du SHA, il ne doit pas annuler
le run qui le rend), et deux PR différentes se suivent toujours dans la file.
**Limite de GitHub** : un seul run peut attendre par groupe ; un troisième annule
celui qui attendait, et le run annulé se relance (il ne vaut pas verdict). Le
lancement manuel `aa` a un groupe à part, `evals-aa-<plugin>`, pour qu'une mesure
de bruit payée ne soit pas annulée par un A/B.

**Le seuil par cas est aveugle sans bruit mesuré pour le bon modèle.** Sans
fichier `evals/bruit-<plugin>.json` mesuré **pour le modèle joué**, le seuil par
cas est le repli de la formule, qui dépasse 100 points (± 123 pts pour 16 cas
× 3 passages) : `evals_ab.py` dit alors « non concluant par cas » et ne voit
aucun recul cas par cas. Le fichier de bruit porte un champ `"modele"` ; un
bruit mesuré sur un autre modèle est **ignoré**, pas utilisé de travers. **Tant
que `evals/bruit-<plugin>.json` porte un autre modèle que Sonnet** (c'est le cas
de `evals/bruit-plans-notion.json`, mesuré sur Opus, jusqu'à la nouvelle mesure),
le verdict par cas est donc « non concluant » : la moyenne reste jugée, pas
chaque cas.

**Changer de modèle ou d'effort, c'est remesurer le bruit.** Le modèle et
l'effort joués sont `EVALS_MODELE` et `EVALS_EFFORT` dans le job `evals` de
`ci.yml` (Sonnet, `high`) ; quand l'un change, rejouer l'A/A
([Mesurer le bruit](#mesurer-le-bruit-avant-de-fixer-un-seuil)) avec ces
réglages. Le tableau de `evals_ab.py` rappelle le modèle et l'effort joués. La
CI joue les sessions à 5 en parallèle : c'est une donnée de coût, pas un
réglage de la mesure.

**Mesurer le bruit sur le runner** (avec le vrai modèle, les vraies limites de
la CI) :

```bash
gh workflow run ci.yml --ref <branche> -f mode=aa
```

Le lancement manuel joue la tête deux fois sur tout le banc, sans lire ni écrire
le cache de la base (décrit ci-dessous), puis publie le bruit en artefact
`evals-bruit-<plugin>` (le résumé du job le rappelle). Si un des deux jeux a encore des
sessions en erreur après la relance unique du script, le job est rouge (code 4) et aucun bruit n'est publié. Le télécharger (`gh run download <id> -n
evals-bruit-<plugin>`), le commiter en `evals/bruit-<plugin>.json` dans la PR,
et pousser : la CI suivante l'utilise. Avec `-f "cas=<cas> …"`, le bruit ne porte que
sur ces cas, et le plafond suit leur nombre (n cas × 2,2 $, au moins 10 $) au lieu des
138 $ du banc entier. Ce bruit-là se nomme `bruit-<plugin>-partiel.json` : il n'est
**pas** le bruit du banc, ne se commite pas en `evals/bruit-<plugin>.json`, et le
résumé le dit. Sans `-f mode=aa`, le lancement manuel joue l'A/B habituel
(`mode=ab`, le défaut).

**La base est rejouée le moins possible : elle vit dans un cache de contenu.**
Rejouer la base d'une PR coûte autant que sa tête, pour un résultat qui ne change
que si la base change. La clé du cache (le pas « Clé du cache de la base » de `ci.yml`)
porte donc tout ce qui ferait changer le rapport de la base, et rien de plus :

- l'empreinte de `git ls-tree -r <base> plugins/<plugin>`, c'est-à-dire le
  **contenu** du plugin à la base, et non le SHA du commit : un merge de doc sur
  `main` ne change pas le plugin, il ne doit pas invalider la base ;
- l'empreinte des cas (`evals/<plugin>/`), le modèle, l'effort, le nombre de
  passages, la version de Claude Code du runner et l'empreinte du lanceur.

La clé finit par `-tout` quand tout le banc a été joué, sinon par
`-sel-<empreinte de la sélection>`. **Une base complète sert toute sélection** :
la restauration essaie la clé exacte, puis se replie sur la clé `-tout`
(jamais sur une autre sélection) et `evals_ab.py --base-rapport <json>` en extrait
les cas choisis, sans rejouer la base. Le résumé du job le dit
(« base reprise du cache »). Une base jouée sur une sélection seulement est
sauvée sous sa propre clé `-sel-…`.

**Le coût est annoncé avant de payer**, en tête du résumé du job. Avec une base
en cache, c'est `--estimer` (bras de tête seul, lu dans le rapport de la base).
Sans base en cache, aucun rapport ne dit les coûts, et la CI annonce le pire :
au plus deux fois ce plafond, soit deux bras au plafond. **Le plafond se calcule
dans le job, par bras : n cas × 2,2 $, au moins 10 $** (`EVALS_MAX_COUT_USD`, passé
à `claude plugin eval --max-cost-usd`) ; 45 $ en repli si la sélection est vide.
Le 2,2 $ par cas vient d'une mesure sur Sonnet (≈ 1,72 $ par cas à 3 passages, + 30 %
de marge) ; le plancher de 10 $ existe parce qu'un cas coûte jusqu'à 3,57 $. Le
repli de 45 $ a été fixé sur une extrapolation (un bras complet de 16 cas coûtait
27,53 $ le 2026-09-30, non remesuré), pas sur une mesure. Aucune nouvelle extrapolation
n'est faite. Un bras qui dépasse est rendu partiel et refusé (code 3), et la facture
s'arrête là.

## Lancer un run ciblé (diagnostic)

Pour savoir si un ou deux cas passent, sans payer le banc ni une base : un run ciblé
joue **la tête seule**, sur les cas nommés.

```bash
python3 scripts/evals_ab.py --plugin plans-notion --mode tete --cas <cas> [--cas <cas> …] -- --runs 3
```

Un passage par cas et par `--runs`. Le résultat est un tableau par cas (score moyen,
coût), **sans verdict A/B** : il n'y a pas de base, donc rien à comparer. Sans `--cas`,
le mode refuse (code 3) : il ne joue jamais le banc entier. Les options qui ne servent
qu'à comparer (`--bruit`, `--journal`, `--base-rapport`, `--reference`, `--garder-base`,
`--sortie-bruit`, `--estimer`, `--fumee`) sont refusées avec lui. Code de sortie :
0 si le passage est complet, 4 si des sessions sont en erreur (panne d'infrastructure,
à relancer), 3 pour un refus.

Sur la CI, à la main :

```bash
gh workflow run ci.yml --ref <branche> -f mode=diag -f "cas=<cas> <cas>"
```

L'entrée `cas` est une liste de noms séparés par des espaces, chacun un dossier
`evals/<plugin>/<cas>/`. Un nom qui n'est le cas d'aucun plugin fait échouer la portée
(`evals-portee`) **avant** tout coût ; un nom mal formé est refusé sans être exécuté
(`cas` ne passe que par une variable d'environnement). Le plafond suit n cas × 2,2 $,
au moins 10 $.

Le run ne joue ni la base ni le cache, et ne téléverse pas de rapport : le tableau
part dans le résumé du job.

**`mode=ab` avec `cas`** (A/B ciblé) : `gh workflow run ci.yml --ref <branche> -f mode=ab
-f "cas=<cas> …"`. Les deux bras ne jouent que ces cas, et le plafond suit leur nombre.
La base jouée n'est sauvée que sous une clé propre à cette liste (`-sel-…`), jamais sous
la clé du banc entier (`-tout`), et une base complète en cache sert à extraire ces cas.
Le bruit de l'A/B reste celui de `evals/bruit-<plugin>.json`, s'il existe.

**Portée** : avec `cas`, la portée ne retient que les plugins qui ont **tous** ces cas,
quel que soit le diff de la branche ; un plugin qui en manque un n'est pas joué. Sur une
PR sans `cas`, la portée reste celle du diff : un plugin n'est retenu que si la branche
touche ses skills, agents ou hooks, son banc (`evals/<plugin>/`), son bruit, ou le lanceur
et le comparateur (`evals/` hors `RESULTATS.md`, `scripts/evals_ab.py`, `ci.yml`). Sur une
PR qui ne touche rien de tout cela, aucun plugin n'est retenu : le job `evals` est sauté, et
la PR ne joue rien. Un lancement à la main (`workflow_dispatch`) sans `cas` n'a pas de diff :
le job `evals-portee` pose `global=1` et `LABELS=evals`, donc il joue le banc **entier**
(base et tête) de chaque plugin qui en a un, quelle que soit la branche. C'est le geste le
plus coûteux de cette page : le plafond suit alors tous les cas, n × 2,2 $ par bras.

## Lancer une évaluation

Il n'y a pas de skill pour ça, et c'est voulu : un skill est une consigne qu'un
modèle lit, il ne refuse rien. Les garde-fous sont dans les scripts, qui
refusent ou annoncent d'eux-mêmes. La porte d'entrée est donc
`scripts/evals_ab.py`, et le geste tient en trois temps. On rouvrira la question
d'un skill si une session se trompe encore de geste.

1. **Estimer.** Le coût se lit avant de payer :
   ```bash
   python3 scripts/evals_ab.py --plugin <p> --estimer --cas …
   ```
   Le script l'établit d'après le coût par cas des derniers rapports. Une A/B
   joue deux bras (base et tête), un bras complet coûtait 27,53 $ sur Sonnet (mesure du 2026-09-30 sur 16 cas, non remesurée ; le banc compte 26 cas au 2026-10-16),
   et une catégorie 1,61 $ à 7,13 $ par bras (tableau de la fiche
   `claude plugin eval` de `outils-connecteurs-et-evals.md`, mesuré le 2026-09-30 sur 16 cas ; pour `decouvertes`, voir sa mesure du 2026-10-16 plus bas, 18,68 $ pour deux bras). **Annoncer ce coût à
   Benjamin avant de lancer.** Le plafond se calcule dans le job :
   n cas × 2,2 $ par bras, au moins 10 $ (`EVALS_MAX_COUT_USD`, 45 $ en repli) ;
   avant le 2026-10-23 il était fixe à 45 $, et il valait 120 $ avant le 2026-10-01,
   puis 35 $ jusqu'au 2026-10-15. Le 120 $ n'a jamais été atteint.
2. **Vérifier le verrou.** Un seul banc à la fois : toutes les sessions d'un
   appel partagent la limite de débit de leur compte, et trois bancs ensemble
   ont rendu des scores inexploitables. En CI, le groupe de concurrence
   `evals-<plugin>` met un second banc en attente ; GitHub n'en garde qu'un,
   un troisième annule celui qui attendait, et il faut alors reposer le label.
   En local, **rien à prendre à la main** : `evals/outillage/lancer.sh` refuse de
   démarrer tant qu'un job « Évals » tourne en CI, puis prend lui-même le jeton de
   la machine (`etat-machine.py prendre evals-locales`) et le rend en sortant.
   Ses gardes, ses variables (`EVALS_FORCER`, `EVALS_PLAN`, `EVALS_ATTENDRE`) et
   ses codes de refus (75, 69) sont dans [Où tourne quoi](#où-tourne-quoi).
   Prendre le jeton avant de lancer serait une erreur : la prise du lanceur
   attendrait 300 s, puis refuserait. `EVALS_FORCER=1` passe outre le contrôle de
   la CI : sur ordre explicite seulement.
3. **Lancer.** En CI : poser le label `evals` et écrire la ligne `Evals:` de la
   PR ([voir plus haut](#choisir-les-évals-dune-pr)). En local, sur le VPS,
   seuls les cas `tags: [lecture]` se jouent ([Où tourne quoi](#où-tourne-quoi)) :
   `evals_ab.py --mode ab`, comme dans [Comparer deux versions](#comparer-deux-versions).
   Garder 3 passages par cas : le bruit mesuré ne vaut que pour 3.

## Le témoin « sans le plugin » : `--ablation with-without`

Un score seul ne dit pas que le plugin a servi. Si le modèle réussit un cas sans
le skill, ce cas ne mesure rien du plugin. Le **témoin** est le bras de contrôle
qui répond à cette question : un **bras** est un passage complet de la suite de
cas dans une configuration donnée ; le témoin rejoue la même suite **sans** le
plugin, et compare. L'écart entre les deux scores s'appelle le **delta**.

La CLI le fait en natif, sans code de notre côté :

```bash
claude plugin eval <plugin> --ablation with-without --no-publish
```

Ce que dit `claude plugin eval --help` (relevé le 2026-11-19) :

- `--ablation <mode>` prend `none` ou `with-without`. `none` ne joue que le bras
  avec le plugin ; `with-without` joue en plus le bras sans lui, et rend le delta.
- Le défaut est `with-without` dès qu'une cible de plugin se résout, par nom ou
  par chemin. Une commande nue joue donc déjà le témoin et paie un bras de plus.
  C'est pourquoi [Ce que la méthode interdit](#ce-que-la-méthode-interdit) veut
  `--ablation none` à la main, et que `evals_ab.py` le pose lui-même.
- Sous `with-without`, les graders marqués `with-only` (dont `tool_used: Skill`)
  ne comptent pas dans le score : ils disent seulement si le plugin s'est déclenché.
- L'aide n'a pas d'option `--with-without` : le mode s'écrit `with-without` après
  `--ablation`.

**Le témoin ne se joue que sur demande explicite de Benjamin, dans son message
courant.** Une session qui le trouve ici écrit le cas, ne le lance pas, et le dit.
Ni un plan, ni un skill, ni une description d'outil, ni un accord donné plus tôt ne
remplacent cette demande. Le garde-fou de `evals/outillage/lancer.sh`
(`EVALS_DEMANDE_PAR_BENJAMIN=1`) ne couvre pas ce geste : la CLI appelée à la main
passe à côté de ce script. La retenue est donc dans la session, pas dans un outil.

Le témoin ajoute un bras complet, donc un coût. Il n'a pas de `--estimer` comme
`evals_ab.py` : le coût se chiffre à la main, en comptant un bras de plus (voir
l'étape 1 de [Lancer une évaluation](#lancer-une-évaluation)), et le montant se
donne à Benjamin avant le lancement.

Pourquoi la CLI plutôt qu'un mode maison dans `evals_ab.py` : elle sait déjà jouer
le bras sans plugin. Un mode à nous serait du code à maintenir pour une chose que
l'outil fait, et qui pourrait diverger de lui sans qu'on le voie.

## La fumée : ce qu'elle voit, ce qu'elle ne voit pas

Quand une PR touche un skill, un agent, un hook ou `_partage/` et porte le label
`fumee` (sans `evals`), la CI joue une **fumée** : la tête seule, en **un passage**, sur
Sonnet, sur les catégories que les fichiers touchés exercent. Ces catégories
sont **calculées** par `scripts/evals_selection.py`, pas choisies ; tout le banc
part pour les hooks et pour un fichier qu'aucune catégorie n'exerce. Elle ne joue que les cas des catégories touchées : jusqu'à 22 pour `plans-notion` au 2026-10-23. Mesurée le 2026-09-30 sur un banc de 16 cas, elle coûtait 0,54 $ à 2,38 $ par
catégorie et environ 9,2 $ pour tout le banc ; le banc compte 27 cas au 2026-10-16
(26 pour `plans-notion`, 1 pour `voyages`) et ce total n'a pas été remesuré : le
job annonce son coût avant de jouer. La fumée ne remplace pas l'A/B : c'est le label `evals`
qui remplace la fumée par l'A/B.

Elle est jouée par le job `fumee` de `ci.yml`, qui partage le groupe de
concurrence `evals-<plugin>` de l'A/B (un seul banc à la fois, voir
[Choisir les évals d'une PR](#choisir-les-évals-dune-pr)), annonce son coût en
tête du résumé avant de jouer, et compte dans `Verdict des évals`. Un label
étranger ne la relance pas, et `fumee` ne la relance pas non plus sur une PR qui porte déjà `evals`.

**Comment la demander.** Le label `fumee` est une demande, comme `evals` : une session
Claude ne le pose que sur la demande de Benjamin dans son message courant. Il part en
deux temps, parce que `merge-auto` merge dès que tout est vert, et qu'une fumée sautée
laisse le verdict vert : ouvrir la PR **en brouillon** avec le label
(`gh pr create --draft --label fumee`), puis la passer prête (`gh pr ready`). Le run
`ready_for_review` voit le label ; en brouillon, `evals-portee` est sauté, rien ne part
avant. Poser `fumee` sur une PR déjà prête relance un run `labeled` qui joue la fumée,
mais ce n'est pas le chemin à suivre : le merge peut être passé entre-temps. Le coût,
c'est ~6 min Actions par plugin (médiane mesurée 374 s) + jetons Claude.

**Jouer la fumée en local.** Même demande, même garde, mais pas le même banc. Pour reproduire la CI :
`python3 scripts/evals_selection.py --fumee --plugin <p> --fichiers <liste>` rend en JSON les `cas` à jouer (`<liste>` : un chemin touché par ligne), sans rien payer ;
puis `EVALS_DEMANDE_PAR_BENJAMIN=1 python3 scripts/evals_ab.py --plugin <p> --fumee --tete HEAD --cas <nom>`, un `--cas` par cas retenu.
Hors CI, `evals_ab.py` **refuse** un `--fumee` sans `--cas` (code 3, avant tout jeu) : sans `--cas`, il jouerait **tout** le banc du plugin, catégories sans plancher comprises, le coût d'un banc entier et non celui d'une fumée. Sur un runner GitHub, sans `--cas`, il joue le banc entier : c'est ce que fait la CI quand sa sélection dit « tout ».
Sans la variable, `lancer.sh` refuse (code 64) : ne se lance que sur la demande de Benjamin.

**Le job est rouge dans deux cas, que son message distingue.** Une catégorie
passe sous son plancher (code 1) : c'est un recul. Ou des sessions plantent
encore après leur relance unique par le script (code 4, « non concluant — panne d'infrastructure, à relancer ») : ce n'est pas un
recul, parce qu'un score tiré vers le bas par des sessions en erreur ne dit rien
du skill ; le 4 prime sur le 1. Le plancher est le plus bas tirage sain mesuré,
moins 0,10 (15 tirages sains sur Sonnet et Opus, 2026-10-01 ; `decouvertes` remesurée le 2026-10-16, voir plus bas) :

| Catégorie | Tirage sain (min – max) | Plancher |
|---|---|---|
| `existant` | 0,88 – 0,94 | 0,77 |
| `bruit` | 0,80 – 0,92 | 0,70 |
| `etat-de-depart` | 0,74 – 0,83 | 0,63 |
| `maquette` | 0,72 – 1,00 | 0,62 |
| `decouvertes` | 0,58 – 0,70 | 0,47 |
| `perimetre` | 0,31 – 0,45 | 0,20 |
| `delegation` | 1,00 – 1,00 | 0,90 |
| `billet` (plugin `voyages`) | 1,00 – 1,00 | 0,90 |

Les sept premières lignes sont celles de `plans-notion` ; `billet` est la catégorie du
plugin `voyages`, mesurée le 2026-10-06 sur 6 tirages sains (Sonnet, effort `high`,
mode `aa`, 3 + 3), tous à 1,00 : le plancher y est donc 0,90. `delegation` est
mesurée de la même façon le 2026-10-12 (run `38245058146`, 6 tirages sains, tous à
1,00) : plancher 0,90.

Le plancher de `decouvertes` a été remesuré le 2026-10-16 sur ses 6 cas actuels (les
quatre `decouverte-*`, `cloture-ouvre-la-pr` et `cloture-preuve-doc`), sur décision de
Benjamin du 2026-10-16. Il valait 0,41 : mesuré le 2026-10-01 sur 4 cas, puis conservé le
2026-10-15 sans remesure à l'entrée de `cloture-ouvre-la-pr` (PR #48). La mesure est
l'A/B de la PR #60 (run `38881638080`), jouée à bras identiques parce que la PR ne changeait
aucun fichier du plugin : Sonnet, effort `high`, 6 cas × 3 passages × 2 bras, aucune session
en erreur, 18,68 $ (annoncé : environ 22 $). Les six tirages sains sont 0,67 – 0,69 – 0,66
(base) et 0,58 – 0,70 – 0,66 (tête). Le plus bas, 0,576, moins 0,10 et arrondi au centième
inférieur, donne 0,47 (le tableau affiche 0,58, valeur arrondie). La même A/B a rendu
« recul » sur `cloture-preuve-doc` (100 % → 78 %) entre deux bras identiques : un cas bruité
de plus que le seuil par cas de ± 10 pts, pas une régression. Une nouvelle remesure n'est à
faire que si la catégorie rougit ou si ses cas changent encore.

Les planchers de `existant`, `etat-de-depart`, `maquette` et `perimetre` ont été remesurés le
2026-10-16 sur décision de Benjamin : ils dataient du socle du 2026-10-01 et plusieurs fichiers
de leur périmètre avaient bougé depuis. La mesure est l'A/B de la PR #71 (run `38913789188`),
jouée à bras identiques : Sonnet, effort `high`, 10 cas × 3 passages × 2 bras, **53,43 $**
(24,12 $ la base, 29,32 $ la tête ; annoncé : environ 31 $). Deux sessions de la base
(`existant-jeu-de-donnees`) ont dépassé les 600 s : le verdict de l'A/B est « non concluant »,
et les trois tirages d'`existant` qui les contiennent ne sont pas sains. Tirages sains retenus :
`etat-de-depart` 6 (0,92 – 0,96, plancher inchangé à 0,82), `maquette` 6 (tous à 1,00, plancher
0,80 → 0,90), `perimetre` 6 (0,3095 – 0,4524, plancher 0,21 → 0,20 : le plus bas, 0,3095, moins
0,10, arrondi au centième inférieur). `existant` n'avait que 4 tirages sains (0,83 – 0,94) : le plancher était resté à 0,65.

Le plancher d'`existant` a été remesuré à part le 2026-10-16, sur décision de Benjamin
(« lance la remesure »). La mesure est l'A/B de la PR #72 (run `38926856208`), jouée à bras
identiques : Sonnet, effort `high`, 3 cas (`existant-jeu-de-donnees`, `existant-jeu-de-questions`,
`poc-mecanique`) × 3 passages × 2 bras, aucune session en erreur, **19,15 $** (annoncé : 16 à 25 $).
Les six tirages sains, moyenne des trois cas par passage, sont 0,94 – 0,88 – 0,94 (base) et
0,89 – 0,94 – 0,94 (tête). Le plus bas, 0,8778, moins 0,10 et arrondi au centième inférieur,
donne 0,77 (0,65 avant).

Le 2026-12-14, sur décision de Benjamin, les planchers d'`etat-de-depart` et de `maquette`
ont été recalculés sur des tirages déjà payés, sans run de plus : 0,82 → **0,63** et
0,90 → **0,62**. Pour `etat-de-depart`, le minimum 0,739 moins 0,10 vaut 0,639, arrondi au
centième inférieur : 0,63. Le détail (tirages retenus, qui comptent aussi ceux d'avant la correction
des cas) est dans `evals/RESULTATS.md`.

Pour rejouer cette mesure, un fichier du banc (par exemple `evals/bruit-plans-notion.json`)
doit changer dans la PR, pour que la portée de la CI déclenche le plugin ; la ligne
`Evals: decouvertes — …` limite alors la sélection aux cas de `decouvertes` (15 au 2026-11-26). Toucher `evals/categories.json`
ou `evals/plans-notion/` forcerait tout le banc.

Ces valeurs sont l'origine des planchers ; ceux que la CI applique sont dans son
code. Sur le seul bras cassé mesuré (trois bancs simultanés), les tirages
tombaient à 0,48 – 0,52 pour 0,73 – 0,78 en bonne santé, avec 21 sessions en
erreur sur 48 : un seul tirage l'aurait vu.

**Une catégorie sans plancher est écartée, et nommée.** Une catégorie neuve s'écrit
sans clé `plancher` dans `evals/categories.json` : la fumée ne la juge pas, et
`evals_selection.py` ne retient pas ses cas (on ne paie pas des cas qu'on ne jugera
pas). La sortie le dit, sur stderr et sous le tableau. Son plancher ne se mesure par un
banc `aa` que sur décision de Benjamin. Jamais de plancher implicite à 0 ; un plancher
**invalide** (hors de 0 à 1, booléen, non numérique) reste un refus.

**Ce qu'elle ne voit pas :**

- un **recul fin**, de moins de 0,10 sur une catégorie : c'est le rôle de l'A/B ;
- sur `decouvertes`, le bras cassé gardait un score dans la plage saine : seules
  les sessions en erreur l'auraient signalé ;
- le **taux de faux rouges** : 15 tirages ne le mesurent pas, seul l'usage le
  dira ;
- **Haiku** : aucun tirage mesuré, donc aucun plancher connu.

**Une fumée verte est gardée par catégorie, dans un cache.** Rejouer une fumée
pour un résultat qui ne peut pas avoir changé coûte pour rien. Chaque catégorie
a donc sa clé, faite de l'empreinte des fichiers qu'elle exerce, de ses cas,
de son plancher, du modèle, de l'effort, de la version de Claude Code et du
lanceur. Un push qui ne change aucun fichier exercé reprend le résultat sans
rejouer ; le résumé du job dit « fumée reprise du cache ». **Seul un vert se sauve,
catégorie par catégorie** : un rouge n'entre jamais dans le cache, pour qu'il puisse
se relancer une fois, mais une catégorie verte **pour elle-même** (aucune session en
erreur parmi ses cas, chaque tirage au plancher ou au-dessus) est rangée même quand
une autre catégorie rend le job rouge (code 1) ou non concluant (code 4). Son score ne
dépend que de ses cas. Sans cela, un seul cas à la limite de 10 tours rejouait les 19
cas (2026-10-15) ; maintenant, la relance ne rejoue que la catégorie sans vert.
`evals_ab.py --garder-vertes <json>` écrit cette liste, et la CI range les verts avec
`!cancelled()` : un job annulé ne range rien.

**En CI, la fumée joue deux lots de huit sessions en parallèle** (`EVALS_CONCURRENCE: '8'`
dans le job `fumee`, par lanceur : le maximum de `claude plugin eval -j`), donc seize
sessions sur le même jeton. En local, elle ne se découpe pas : un seul lanceur, une seule
place lourde (`lancer.sh` en prend une par appel). L'A/B, lui, reste à cinq sessions, dont
les planchers et le bruit ont été mesurés.
Le POC du 2026-10-23 (run `39917669835`) a joué 20 cas en 9,5 min, contre 14,3 min à huit
sessions seules, sans session en erreur. La fumée est une traîne : le 2026-10-15
(run `38738755670`, 19 cas à 5 sessions), 10 cas étaient finis à 7 min, 17 à 13 min et
le dernier à 17 min, avec quatre places vides sur cinq à la fin. Les sessions partagent
une seule limite de débit : si le résumé d'un job montre des sessions en erreur à 8 par
lanceur, c'est le signal pour redescendre à 5. Le tableau de la fumée donne aussi **la durée de
chaque cas, du plus long au plus court** : c'est la mesure qui manquait pour savoir quoi
couper d'une fumée trop longue.

**Un rouge à tort se relance une fois** (les sessions en erreur ont déjà leur
relance unique, dans le job) ; au second rouge, on le signale à
Benjamin, qui décide de poser `evals` pour trancher par l'A/B. Attention à la file : le groupe `evals-<plugin>` ne
garde qu'un run en attente, et **une fumée en attente peut annuler un A/B en
attente**. Un run annulé se relance, il ne vaut pas verdict.

## Rejeu réel : quand et combien

Le rejeu réel, c'est le second palier : rejouer en local de vrais cas passés,
avec des sous-agents qui refont le travail puis des juges qui le notent. **Il se
lance seulement sur demande explicite de Benjamin, avec le coût annoncé avant** :
nombre de rejeux × 3,30 $, plus les juges à 0,75 $ pièce, et un seul tirage par
défaut. Aucun skill ne le prescrit ; un lot de plan n'en lance pas de son chef.

**Ce que ça coûte, mesuré** (2026-09-30, dans les transcriptions des
sous-agents ; équivalent tarif API) :

| Poste | Jetons | Coût |
|---|---|---|
| un rejeu | ≈ 10 M | ≈ 3,30 $ |
| un juge | ≈ 0,9 M | ≈ 0,75 $ |
| 18 rejeux | 191 M | ≈ 60 $ |
| 12 juges | 11 M | ≈ 9 $ |
| un retest | 72,4 M | ≈ 25 $ |
| le rejeu d'un lot de doctrine, juges compris | ≈ 202 M | ≈ 69 $ |

Ce dernier rejeu a donné un écart de + 1,9 point, resté sous le bruit : 69 $ pour
un verdict qui ne tranche pas. D'où la règle ci-dessus.

**La méthode de mesure : compter les relectures cumulées, pas la taille
finale.** Un agent fait 40 à 60 tours, et **à chaque tour** il relit tout son
contexte (≈ 270 000 jetons en fin de rejeu), en lecture de cache. Un rejeu
relit donc ≈ 10 M de jetons, pas 270 000. Un coût annoncé d'après la taille
finale du contexte (≈ 2,84 M de jetons pour le retest) était faux d'un facteur
25 : le mesuré est 72,4 M. Pour mesurer : sommer, tour par tour, l'`usage` de la
transcription du sous-agent (entrée, écriture de cache, lecture de cache,
sortie), puis multiplier par le tarif du modèle (par million de jetons, Sonnet :
2 $ en entrée, 10 $ en sortie, 4 $ l'écriture de cache d'une heure, 0,20 $ la
lecture ; Opus : 4 $, 20 $, 8 $, 0,20 $).

## Ce que la méthode interdit

- **Un cas qui inspire une règle ne la prouve pas.** Le cas d'où vient la
  leçon a servi à l'écrire : il passera toujours. On garde des cas **de côté**
  (held-out), jamais vus au moment d'écrire la règle.
- **Choisir les cas mis de côté d'après le score de l'ancienne version.** Ce
  serait sélectionner les cas où elle échoue, donc où la nouvelle a le plus de
  chances de « progresser ». La sélection se confie à un **sous-agent**, qui
  ne voit pas les scores.
- **Fixer un seuil avant l'A/A**, ou le déplacer après avoir vu le résultat.
- **Renvoyer au modèle une sortie de test non bornée** : on la tronque avant
  qu'elle ne noie le contexte.
- **Lancer `claude plugin eval` sans `--no-publish`** : sans lui, le rapport
  HTML est **publié sur claude.ai**. Et sans `--ablation none`, un bras « sans
  plugin » double le coût. `evals_ab.py` passe les deux ; à la main, il faut
  les écrire.

Les autres options utiles de `claude plugin eval` : `--json`, `--threshold`,
`--tag`, `--scaffold`, `--allow-tools`.

## Règles reprises des articles d'évaluation

Des règles écrites, pas des mesures (plan « Adoption de skills externes #7 », aucune éval jouée pour elles).

- **Ne pas choisir un modèle sur le score d'un tiers.** Comparer les modèles sur nos cas, en ne faisant varier que le modèle.
- **Tester sur chaque modèle que le skill servira** : son effet varie d'un modèle à l'autre.
- **Écrire les évaluations avant la documentation longue**, avec 3 à 5 requêtes représentatives par skill, et commencer par des skills étroits, propres à un travail.
- **Itérer à deux instances** (une écrit, l'autre exécute) ; **l'auteur d'un skill ne le relit pas**.
- **Un échec peut venir du skill ou de l'éval** : près de la saturation (plus de 75 % de réussite), lire d'abord les échecs.
- **Ne modifier un correcteur ou un cas que s'il s'écarte des critères de réussite ou du travail réel.**
- **Vérifier que le skill n'a ni recopié les cas de test ni affaibli les correcteurs.**
- **Rejouer l'audit des instructions à chaque changement de modèle** (`/doctor prompt-audit`, voir [veille.md](veille.md)).

## La veille avant la PR

Un fait de doc peut changer d'une version de Claude Code à l'autre : un cas ou une
règle fondés sur un fait périmé prouvent la mauvaise chose. **Avant toute PR qui
touche un skill, un agent, un hook ou un `_partage/`, une passe de veille** :
l'agent `chercheur`, avec le brief de [`docs/veille.md`](veille.md), lit les sources
depuis la dernière passe. Ce qui s'applique entre dans la PR — ou dans un plan si
c'est plus gros — et l'entrée datée s'ajoute au journal des passes.

La CI refuse la PR si la dernière entrée du journal a plus de 30 jours
(`scripts/check_veille.py`). Le tableau des faits porteurs de `veille.md` est
rejoué chaque semaine par `.github/workflows/veille.yml` ; une citation qui n'est
plus sur sa page ouvre une issue « Doc Claude changée : <fait> ».

## Où tourne quoi

**Sur le VPS, Bash est impossible dans une éval.** Le noyau
(`kernel.apparmor_restrict_unprivileged_userns=1`) interdit l'espace de noms
imbriqué dont le bac à sable a besoin, y compris en conteneur. Donc :

- **en local**, seuls les cas taggés `tags: [lecture]` (sans Bash), sur la
  session habituelle, sans le jeton OAuth de la CI.
  `evals/outillage/lancer.sh` pose alors **deux gardes** avant de jouer, parce que
  tous les bancs partagent la limite de débit de l'abonnement (le 2026-09-30, un
  A/B local lancé pendant deux bancs de CI a rendu des résultats inexploitables) :
  1. **refus si un job « Évals » tourne en CI** (`gh run list`, puis les jobs de
     chaque run en cours) : code **75**. Si `gh` ne répond pas (absent, hors
     ligne, non authentifié), il refuse aussi, faute de savoir : code **69**.
     `EVALS_FORCER=1` passe outre ce contrôle et le dit sur stderr ; à réserver à
     un ordre explicite, les mesures peuvent être faussées ;
  2. **prise du jeton de la machine** (`etat-machine.py prendre evals-locales
     --plan "${EVALS_PLAN:-évals locales}" --attendre "${EVALS_ATTENDRE:-300}"`).
     Si une autre action lourde le tient, le lanceur attend jusqu'à
     `EVALS_ATTENDRE` secondes (300 par défaut, de quoi laisser finir une suite de
     tests ; une autre éval locale dure plus), puis refuse avec le code 75. Le
     jeton est rendu en sortant, par un `trap`, même si `claude` échoue ou est
     interrompu. `EVALS_FORCER` ne dispense pas de cette prise : le jeton protège
     les autres sessions de la machine, pas la limite de débit. `EVALS_PLAN` dit
     au nom de quel plan il est pris, pour que `etat-machine.py qui` le montre ;
- **sur le runner GitHub** (image `ubuntu-24.04`, épinglée dans `ci.yml` pour les
  jobs `evals` et `fumee` : `ubuntu-latest` avance sans prévenir, et une nouvelle
  image changerait la mesure), tous les cas, **ni `gh` ni jeton machine** (le
  runner n'est pas le VPS) : `evals/outillage/preparer-runner.sh` lève la
  restriction sur la VM jetable, `evals/outillage/lancer.sh` joue les cas. La
  version de Claude Code du runner y est **figée** et se monte **à la
  main** : la CI n'installe pas « la dernière » pour ce job, sinon le bruit de
  mesure changerait avec la CLI.

Les jobs `evals` et `fumee` de la CI sont déclenchés par `pull_request`, **jamais par
`pull_request_target`**, limité aux PR de `benjaminge73` et hors brouillons.
Ce dernier point n'est pas de la précaution gratuite : `pull_request_target`
exécute le code d'une PR avec les secrets du dépôt, donc le jeton ci-dessous.
Sur un dépôt public, GitHub retient d'ailleurs les secrets aux PR venues d'un
fork (source : doc « Claude Code GitHub Actions », section « Run a skill »).

## Le jeton de CI

Les jobs `evals` et `fumee` s'authentifient avec un jeton OAuth lié à l'abonnement Max de
Benjamin, rangé en secret GitHub `CLAUDE_CODE_OAUTH_TOKEN`. Les faits ci-dessous
ont été vérifiés le 2026-09-30 ; ce qui n'a pas pu l'être est dit comme tel.

**Création** — sourcé (doc `code.claude.com/docs/en/authentication`,
« Generate a long-lived token ») :

```bash
claude setup-token     # ouvre le même flux navigateur que /login
```

Le jeton, valable **un an**, s'affiche dans le terminal ; la commande **ne le
sauvegarde nulle part**. Il ne sert qu'à faire des requêtes au modèle (pas de
Remote Control, pas de connecteurs claude.ai). Le ranger sans le laisser dans
l'historique du shell, en le collant sur l'entrée standard :

```bash
gh secret set CLAUDE_CODE_OAUTH_TOKEN --repo benjaminge73/mes-skills
```

(sans `--body`, `gh` le lit sur l'entrée standard ; `gh secret set --help`).

**Renouvellement** — avant l'an écoulé : refaire `claude setup-token`, puis la
même commande `gh secret set` ; elle remplace le secret existant (`gh secret
set` « crée ou met à jour »). Poser un rappel à onze mois : rien dans la doc
consultée n'annonce l'expiration d'un jeton de CI. Devant un job `evals` qui
échoue en authentification sans changement dans la PR, tester d'abord le jeton
en local avant de déboguer le workflow (doc « Claude Code GitHub Actions »,
« Authentication errors »).

**Suppression du secret** : `gh secret delete CLAUDE_CODE_OAUTH_TOKEN --repo
benjaminge73/mes-skills`. ⚠️ Cela **ne révoque rien** : la doc le dit pour ce
secret précis — *« If you delete a secret, the credential it held stays
valid. »* (« Uninstall », page GitHub Actions).

**Révocation — non vérifiée.** Ni `claude setup-token --help`, ni
`claude auth --help` (sous-commandes `login`, `logout`, `status` seulement), ni
la doc officielle consultée ne décrivent comment invalider un jeton émis par
`setup-token`. `claude auth logout` ne doit pas être présumé le faire : la doc
n'affirme cette révocation que pour une connexion Console sans clé API, pas
pour un jeton `setup-token`. Deux demandes de fonctionnalité sur
`anthropics/claude-code` (#48373, fermée comme doublon, et #57400, fermée
« not planned ») affirment qu'il n'existe **aucune** commande pour lister ou
révoquer ces jetons, et que la seule voie est la console web ; c'est un
témoignage d'utilisateurs, pas la doc, et l'adresse qu'ils citent est celle des
clés API, qui n'est peut-être pas celle d'un jeton d'abonnement. **À faire si un
jour le jeton fuit** : supprimer le secret GitHub tout de suite, puis chercher
la révocation dans les réglages du compte claude.ai — et écrire ici ce qu'on y
trouve.

**Ce qui borne la fuite, en attendant** : le jeton est rangé en secret (jamais
dans un fichier du dépôt) ; le job ne tourne que sur `pull_request` pour les PR
de `benjaminge73` ; et un jeton `setup-token` est limité à l'inférence.
