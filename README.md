# mes-skills — la marketplace Claude Code `atelier` de benjaminge73

Les plugins Claude Code qui doivent être chargés **partout** : sur tous les
dépôts, en local comme en session cloud, et mis à jour tout seuls.

| Plugin | Ce qu'il apporte |
|---|---|
| `plans-notion` | Écrit, exécute et fait évoluer des plans de travail dans Notion plutôt que dans le chat. Skills, agents et hooks : voir [`plugin.json`](plugins/plans-notion/.claude-plugin/plugin.json) et le dossier [`plugins/plans-notion/`](plugins/plans-notion/). |
| `methode-de-travail` | Skills `brainstorming`, `systematic-debugging`, `verification-before-completion`, `connecteurs-timeout`, `doc-vivante`. Agents : voir le dossier [`plugins/methode-de-travail/agents/`](plugins/methode-de-travail/agents/). Dialoguer avant de créer, avec l'outil de question natif, chercher la cause racine avant de corriger, prouver avant d'annoncer que c'est fini : `brainstorming` route désormais chaque demande en Spike / Bounded / Architectural et proportionne la sortie — réponse dans le chat, page de plan allégée, ou page complète ; `verification-before-completion` exige la preuve du rouge sur un test de fonctionnalité neuve, vu échouer avant le code et inchangé jusqu'au vert. |
| `voyages` | Skill `organiser-voyage`. La méthode pour organiser un voyage : qualifier les mails de réservation, récupérer les billets quel que soit leur support (PDF joint, lien de téléchargement, QR code dans le corps du mail), les nommer et les ranger sans jamais écraser un fichier existant, et rappeler chaque visite 30 minutes avant. Les scripts sont testés hors ligne. Aucune donnée personnelle dans le dépôt, un garde de la CI y veille : la configuration de chaque voyage vit chez l'appelant. |
| `nommage-sessions` | Hooks `UserPromptSubmit` et `PostToolUse` qui nomment chaque session « [Projet - Lieu] sujet ». Projet = nom du dépôt GitHub (remote `origin`) du dossier **que la session a fini par choisir**, pas celui du lancement (racine du VPS ou dossier parent des projets) : le hook `PostToolUse` repère le premier dossier de projet touché, et le titre est corrigé au message suivant (seuls `UserPromptSubmit` et `SessionStart` peuvent poser un titre). Tant qu'aucun dossier n'est repéré, le crochet porte un sujet de 3 mots au plus : « [Trois mots - Lieu] ». Un alias facultatif, dans `alias.json` du dossier de données, ex. `{"hermes-custom": "Hermes"}` : il remplace le nom du dépôt. Ce dossier est `~/.claude/nommage-sessions/`, sauf si la variable d'environnement `CLAUDE_PLUGIN_DATA` est posée et non vide : elle le remplace, et l'état de chaque session y est écrit aussi. Lieu = `Cloud` (`CLAUDE_CODE_REMOTE=true`), `Mac` (macOS) ou `VPS` (tout autre poste) ; la variable `NOMMAGE_SESSIONS_LIEU`, si elle est posée et non vide, impose sa propre valeur et court-circuite ces trois cas. Sujet = titre de 2 à 6 mots demandé à Haiku (`claude -p`) au premier message ; si la CLI n'est pas connectée (cas de l'app desktop), le titre natif est utilisé au message suivant. Un titre qui commence par « [ » sans être notre préfixe n'est jamais touché. |

`voyages` ne figure pas dans les commandes d'installation ci-dessous : il sert un usage précis et non toutes les sessions, `claude plugin install voyages@atelier` l'installe là où on le veut.

## Pourquoi ce dépôt est public

Pas par vocation à être partagé : par contrainte technique, et c'est la raison
d'être de ce dépôt séparé.

Dans une session cloud Claude Code, le proxy GitHub n'accorde de credentials
qu'aux **dépôts attachés à la session**. Une marketplace hébergée dans un dépôt
privé est donc inatteignable depuis une session ouverte sur un *autre* dépôt :
le clone échoue sur `could not read Username`. Un dépôt public se clone sans
credentials, depuis n'importe quelle session.

C'est ce qui permet à l'installation ci-dessous de tenir sur **tous** les
dépôts sans rien configurer dépôt par dépôt. Le contenu ici est donc,
délibérément, de la méthode de travail — jamais de la configuration
d'infrastructure, qui reste dans les dépôts privés.

## Installation

### En local — une fois par machine, pas par dépôt

```bash
claude plugin marketplace add benjaminge73/mes-skills
claude plugin install plans-notion@atelier
claude plugin install methode-de-travail@atelier
claude plugin install nommage-sessions@atelier
```

Le scope par défaut est `user` : la marketplace est enregistrée dans
`~/.claude/settings.json` et **s'applique à tous les projets** de la machine.

⚠️ Ne pas déclarer cette marketplace dans le `.claude/settings.json` d'un
dépôt : Claude Code refuse une source réseau déclarée en scope projet — *« a
marketplace on a network location must be declared under
`extraKnownMarketplaces` in USER or managed settings (project/local scope
cannot vouch for it) »*. La déclaration existe, elle n'enregistre rien.

### En session cloud — une fois par environnement, pas par dépôt

Les sessions cloud repartent d'une VM neuve : `~/.claude/` n'y survit pas d'une
session à l'autre, et ni les skills ni les plugins de tes réglages utilisateur
n'y arrivent. Le seul levier par compte et inter-dépôts est le **setup script**
de l'environnement cloud, sur [claude.ai/code](https://claude.ai/code) →
sélecteur d'environnement → **Setup script** :

```bash
#!/bin/bash
claude plugin marketplace add benjaminge73/mes-skills || echo "!! marketplace add : ECHEC"
claude plugin install plans-notion@atelier          || echo "!! install plans-notion : ECHEC"
claude plugin install methode-de-travail@atelier    || echo "!! install methode-de-travail : ECHEC"
claude plugin install nommage-sessions@atelier      || echo "!! install nommage-sessions : ECHEC"
```

**Ne jamais laisser une de ces lignes sortir non-zéro** : un setup script qui
échoue fait **échouer le démarrage de la session**. Chaque ligne est donc
rattrapée — `echo` rend 0, exactement comme `|| true`.

⚠️ **Mais `|| true` seul est un piège**, et c'est la leçon du 2026-09-11 : si
`marketplace add` échoue (réseau, dépôt injoignable), les trois `install`
échouent avec lui, **silencieusement**, et la session démarre sans plugin de
méthode sans qu'un mot n'apparaisse dans le log. Le `echo` ne change rien au
comportement et rend l'échec lisible — c'est toute la différence, et elle vaut
la peine.

Le script tourne à la première session de l'environnement, puis son résultat
est capturé dans un instantané de filesystem que les sessions suivantes
réutilisent — c'est ce qui fait survivre `~/.claude/plugins/` alors que rien
d'autre ne survit. L'instantané se reconstruit quand tu changes le script ou
au bout d'une semaine environ.

### La mise à jour automatique

Sans elle, l'installation ci-dessus gèle la version au jour où elle a tourné —
et en cloud, l'instantané la gèle jusqu'à sa péremption. Ajouter `autoUpdate`
à l'entrée de marketplace dans `~/.claude/settings.json` :

```json
{
  "extraKnownMarketplaces": {
    "atelier": {
      "source": { "source": "github", "repo": "benjaminge73/mes-skills" },
      "autoUpdate": true
    }
  }
}
```

> *« Whether to automatically update this marketplace and its installed plugins
> on startup »*

Le défaut, pour une marketplace GitHub tierce, est **`false`**. Il n'y a pas
d'option en ligne de commande : cette clé s'écrit dans le fichier. En cloud,
la faire écrire par le setup script, après les installations :

```bash
python3 - <<'PY' || echo "!! autoUpdate : ECHEC"
import json, pathlib
p = pathlib.Path.home() / ".claude" / "settings.json"
d = json.loads(p.read_text()) if p.exists() else {}
entry = d.setdefault("extraKnownMarketplaces", {}).setdefault("atelier", {})
entry.setdefault("source", {"source": "github", "repo": "benjaminge73/mes-skills"})
entry["autoUpdate"] = True
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(d, indent=2) + "\n")
PY
```

La ligne `entry.setdefault("source", …)` n'est pas de la ceinture-bretelles.
Normalement `marketplace add` a déjà écrit la `source`, et ce `setdefault` ne
fait rien. Mais si cette commande a échoué, la version d'avant écrivait
`{"atelier": {"autoUpdate": true}}` — une entrée de marketplace **sans
source**, donc irrésoluble : elle a l'air déclarée et ne pointe nulle part.

Une session cloud repart d'une VM neuve : elle n'hérite ni de
`~/.claude/settings.json`, ni des hooks du poste. Le setup script est donc
aussi le **seul** levier qui atteint le cloud pour désactiver un instantané
`@inline` qui masquerait `plans-notion@atelier` (voir plus bas, « Les trois
copies du même plugin », pour ce que ça neutralise et ce que ça ne fait pas).
L'écrire à la suite de l'`autoUpdate` ci-dessus, dans le même setup script :

```bash
python3 - <<'PY' || echo "!! enabledPlugins plans-notion@inline : ECHEC"
import json, pathlib
p = pathlib.Path.home() / ".claude" / "settings.json"
d = json.loads(p.read_text()) if p.exists() else {}
d.setdefault("enabledPlugins", {})["plans-notion@inline"] = False
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text(json.dumps(d, indent=2) + "\n")
PY
```

Cette écriture est idempotente — rejouer le setup script réécrit `False` sur
`False`, sans effet de bord — et suit le même schéma lire-modifier-écrire que
le bloc `autoUpdate` ci-dessus, pour ne pas écraser le reste du fichier.

Enfin, **finir le setup script par une vérification**. Sans elle, rien ne dit
jamais si tout ce qui précède a abouti :

```bash
echo "== plugins réellement installés =="
claude plugin list || true
```

Le log du setup devient alors la preuve, au lieu d'une suite de commandes dont
on ne saura jamais le sort. ⚠️ Attention à la façon de lire sa sortie.
`claude plugin list` a **trois** sections, et celle qui montre les copies
poussées par `--plugin-dir` — `Session-only plugins` — n'apparaît **que dans
une invocation qui en a elle-même reçu**. Lancée depuis un setup script qui
n'en reçoit aucun, elle est absente, et la liste paraît saine alors qu'une
copie figée peut masquer la version installée (voir plus bas, « Les trois
copies du même plugin »).

## Les trois copies du même plugin

Un plugin installé depuis cette marketplace n'est **pas forcément** celui
qui pilote une session donnée. Trois copies peuvent coexister, jamais
garanties identiques :

| Copie | Où elle vit | Son canal de mise à jour | Comment savoir si c'est elle qui gagne |
|---|---|---|---|
| **installée** (`@atelier`) | `~/.claude/plugins/cache/atelier/<plugin>/<version>/`, déclarée dans `~/.claude/plugins/installed_plugins.json` | la marketplace `atelier`, avec `autoUpdate: true` dans `~/.claude/settings.json` — elle se met à jour seule | `claude plugin list`, section `Installed plugins` |
| **instantané** (`@inline`) | `~/.claude/remote/plugins/<hash>/` ou `<hash>/<hash>/` | **aucun** — le lanceur `~/.claude/remote/ccd-cli/<version>` la repousse telle quelle à chaque démarrage via des arguments `--plugin-dir`. Supprimer le dossier ne sert à rien, il revient | `claude plugin list`, section `Session-only plugins`, qui **n'apparaît que dans une invocation ayant elle-même reçu des `--plugin-dir`** |
| **synchronisée** (`@synced`) | `~/.claude/plugins/synced/<bucket>/`, pilotée par un `manifest.json` | `claude.ai` | `claude plugin list`, section `Synced from claude.ai` |

`@inline` est le nom d'une **marketplace synthétique** : celle des plugins
passés en ligne de commande par `--plugin-dir` (`@skills-dir`, pour
l'auto-chargement de `~/.claude/skills/`, en est une autre du même genre —
pas une marketplace installée). Ces `--plugin-dir` sont passés par la
surface `claude.ai` / Claude Code Desktop : le lanceur
`~/.claude/remote/ccd-cli/` démarre avec un `--plugin-dir` répété une
quinzaine de fois, un par instantané — aucun ne pointe vers un arbre de
travail.

**Le fait central** : quand deux copies portent le **même nom de plugin**,
l'instantané masque l'installée. Mesuré le 2026-09-22 : trois instantanés
`plans-notion` **0.3.0** masquent la **0.11.0** installée — une version qui
n'a jamais existé dans ce dépôt (il démarre le plugin à 0.7.0), héritée de
l'historique de `hermes-custom` d'avant la scission (voir `docs/instantanes.md`,
« D'où vient un instantané, et pourquoi rien ne le rattrape »).

### Le diagnostic en une commande

```bash
python3 scripts/copies_installees.py
```

Il réunit, en lecture seule, les trois vues qu'aucun outil existant ne
montre d'un coup : les plugins `atelier` installés, tous les instantanés
`@inline` trouvés sous `~/.claude/remote/plugins/` avec leur version, et les
`--plugin-dir` réellement passés aux processus `claude` vivants (lus dans
`/proc`). Il sort en **code 1** dès qu'un instantané masque une copie
installée à une version différente — le cas qui masque silencieusement une
mise à jour — et en **0** sinon, y compris quand rien n'a été trouvé du
tout.

### Le levier qui neutralise un instantané

Une ligne dans `~/.claude/settings.json` suffit à désactiver un instantané :

```json
"enabledPlugins": { "plans-notion@inline": false }
```

Elle est en scope utilisateur, donc elle vaut pour toutes les sessions
locales. ⚠️ Elle **désactive**, elle ne **supprime** pas : l'instantané
continue d'être retéléchargé à chaque démarrage, il n'est simplement plus
chargé. La clé est **exacte**, pas un motif : un instantané qui reviendrait
sous un autre nom passerait au travers. Et seule la valeur `false` est
honorée depuis des réglages **utilisateur** : activer un plugin par cette
clé exige des réglages administrateur.

En session cloud, `~/.claude/settings.json` ne survit pas d'une VM à
l'autre — c'est le setup script (« Installation → En session cloud »
ci-dessus) qui doit écrire cette ligne à chaque démarrage d'environnement ;
le bloc exact est reproduit là-bas, à la suite de l'`autoUpdate`.

### Comment le repérer autrement

**Laquelle gagne, et comment le savoir — le geste le plus fiable** : les
`SKILL.md` qui portent en tête une section « Suis-je la bonne version ? »
y font apparaître le chemin depuis lequel le skill a été
chargé. C'est le seul endroit où la réponse est factuelle :

- chemin sous `~/.claude/plugins/cache/atelier/` → copie installée ;
- chemin sous `~/.claude/remote/plugins/` → instantané `@inline` ;
- chemin dans un dépôt de travail → arbre de travail (le cas d'un
  contributeur de ce dépôt, pas d'un usage normal du plugin).

**`ListPlugins` ne peut pas répondre à cette question.** Il n'interroge que
les plugins côté `claude.ai`, jamais un instantané `@inline` ni une
marketplace GitHub installée sur la machine. Seul
`~/.claude/plugins/installed_plugins.json` fait foi pour la copie installée
— et il ne connaît pas les instantanés. **Aucun outil ne montre les trois
copies d'un coup** — c'est pour ça que `scripts/copies_installees.py`
existe.

**Les compteurs d'usage n'aident pas à trancher quelle version est à jour**
— ce sont des totaux de vie, jamais remis à zéro — mais ils disent sans
ambiguïté **qui a gouverné les sessions passées**. `~/.claude.json` (clé
`pluginUsage`) a porté `plans-notion@inline` à 47 usages alors que cet
instantané n'existait déjà plus sur le disque. Et relevé du 2026-09-11 sur
un compte où les deux copies coexistaient : `plans-notion@inline` à **3**
usages, `plans-notion@atelier` à **0** — la copie correctement installée
depuis la marketplace n'avait jamais servi une seule fois, masquée par
collision de nom à chaque démarrage.

### Incidents mesurés

- **2026-09-08** : une session a travaillé un plan entier sur une copie
  périmée (copie installée contre arbre de travail, pour un contributeur de
  ce dépôt).
- **2026-09-10** : un skill s'est chargé depuis
  `~/.claude/remote/plugins/f06304eb81541a26/skills/plan-notion` — un
  instantané `@inline`, déjà purgé du disque dans la même session sans que
  ça change quoi que ce soit : le registre des skills est construit au
  démarrage, la purge ne l'invalide pas — et son texte prescrivait encore un
  nom de sous-agent corrigé la veille sur la copie installée. L'instantané
  gagnait quand même.
- **2026-09-11** : un plan de neuf étapes a été exécuté **en entier** sur
  l'instantané `plans-notion` **0.3.0**, alors que la **0.9.0** était
  installée — six mineures de règles en arrière, dont la garde « Suis-je la
  bonne version ? » qui aurait justement attrapé le cas. C'est un contrôle
  d'hygiène écrit à la dernière étape de ce même plan qui l'a signalé.

## Skills du VPS : la liste se règle sur claude.ai

Une session lancée sur le VPS a des skills `anthropic-skills:…` (fiches de méthode
que Claude charge à la demande). Ils ne viennent pas du dépôt : ils sont copiés
depuis le compte claude.ai de Benjamin dans `~/.claude/skills/synced/`. Pour changer
la liste, on règle claude.ai (menu Customize > Skills, appelé « Plugins » à partir du
30 novembre 2026), **pas** `~/.claude/settings.json` : aucune clé `syncClaudeAiSkills`
n'y est posée, volontairement (décision de Benjamin du 2026-11-28).

Pourquoi : des profils de l'agent Hermes (l'autre agent du VPS) lisent aussi
`~/.claude/skills` (réglage `external_dirs`). La préférence est que tout skill de ce
dossier leur arrive tout seul, sans réglage par profil.

- Éteindre un skill sur claude.ai vaut pour toutes les surfaces (Mac, claude.ai, VPS).
  `pdf` et `xlsx` ne s'éteignent pas.
- Retour arrière : rallumer l'interrupteur du skill sur claude.ai.

## Contribuer

### La règle qui compte : bouger la version

**Toute PR qui touche un fichier sous `plugins/<nom>/` doit faire changer la
`version` de `plugins/<nom>/.claude-plugin/plugin.json`.**

Ce que Claude Code compare pour décider qu'un plugin a changé, c'est cette
chaîne — jamais le contenu des fichiers. Sans bump, `plugin update` répond
« already at the latest version » et aucune session ne voit le travail.
La panne est muette des deux côtés : la CI est verte, la mise à jour annonce
un succès, et rien n'a bougé. `scripts/plugin_version_guard.py` la refuse en
CI ; il vient de `hermes-custom`, où le mode de défaillance a coûté six jours
et quatre PR invisibles.

Deux cas seulement n'exigent aucun bump : un plugin qui naît (pas de version
de base à dépasser) et un plugin qui disparaît.

### La CI, et pourquoi il n'y a pas de CD

`.github/workflows/ci.yml` joue un job de contrôle, `validation`, en deux steps qui
appellent `scripts/ci_locale.sh`, la liste unique des contrôles (voir « Vérifier avant de
pousser »). Le step des gardes (`garde`) tient les invariants du dépôt : la marketplace et le disque
concordent, la version d'un plugin touché a bougé (la règle ci-dessus), les
règles de forme des skills et le registre des garde-fous
([docs/garde-fous.md](docs/garde-fous.md)) sont respectés, une leçon ajoutée à un
skill a son cas d'éval, aucune donnée personnelle ne se glisse sous `plugins/voyages/`
ni `evals/voyages/`, la dernière passe de veille a moins de 30 jours quand un skill
change, et les `CLAUDE.md` ne grossissent pas au-delà de 200 lignes (cliquet).
`validation` fait valider chaque manifeste par la CLI Claude Code elle-même
(`claude plugin validate`), joue les tests des scripts de garde et ceux des plugins,
et attrape les renvois `${CLAUDE_PLUGIN_ROOT}/…` pointant dans
le vide, ainsi que les frontmatters incomplets ou mal nommés.

Le banc d'évals a ses propres jobs, et il ne joue plus sur chaque PR : il part
à la demande. `evals-portee` (« Portée des évals », gratuit) décide si la PR
touche un plugin à évaluer, et ferme la voie aux forks. `evals` (« Évals
(<plugin>) », **payant**, il tourne sur le runner GitHub) joue les cas du
dossier `evals/` en A/B (la tête contre sa base), seulement si la PR porte le
label `evals`. Sans ce label, rien n'est exigé dans le corps de la PR (depuis le
2026-10-16 : `Eval-cas:`, trailer de commit, est l'unique garde qui tient
« cette leçon a son cas », pour éviter deux gardes jumelles sur la même
omission) ; `Evals: aucun — <raison>` reste une façon acceptée de le documenter.
La fumée, elle, ne part que sur le label `fumee` (décision du 2026-10-27, qui
remplace celle du 2026-10-16 : elle partait sans label). Elle passe alors par le job
`fumee` : la tête seule, en un passage, sur les catégories que ses fichiers exercent,
jugée sur des planchers par catégorie (`evals/categories.json`). Elle coûte du temps de
runner (Actions) par plugin et des jetons Claude : les mesures datées sont dans
[docs/tester-un-skill.md](docs/tester-un-skill.md), et le banc grandit (`evals/categories.json` en tient
le compte). Le label `evals` la remplace par l'A/B. Pour la demander : ouvrir la PR en
brouillon avec le label `fumee`, puis la passer prête (détail dans
[docs/tester-un-skill.md](docs/tester-un-skill.md)).

Le banc est sobre. Un seul banc tourne par plugin à la fois
(`concurrency: evals-<plugin>`), et un push sur une PR arrête les runs non finis
de ses commits précédents (groupe `concurrency` de la PR) au lieu de les attendre. La
fumée joue deux lots de huit sessions en parallèle (en CI) et range au cache chaque catégorie verte
même quand le job est rouge : une relance ne rejoue que les autres. Le rapport de la base est repris du cache selon
son contenu (`--base-rapport`) au lieu d'être rejoué. Le coût est annoncé avant
de jouer (`--estimer`), avec un plafond calculé dans le job : n cas × 2,2 $, au moins 10 $ (45 $ de repli). Des sessions en erreur
rendent « non concluant » (code 4), jamais un recul. Un label étranger ajouté à
la PR ne relance rien et ne blanchit pas le verdict (« Verdict des évals »).
`scripts/ci_locale.sh` ne joue ni `evals` ni `fumee`. Côté poste,
`evals/outillage/lancer.sh` refuse une éval locale si un banc tourne en CI et
prend lui-même le jeton de la machine (voir `_partage/machine-partagee.md`). La
méthode est dans [docs/tester-un-skill.md](docs/tester-un-skill.md), les
résultats comparés dans [evals/RESULTATS.md](evals/RESULTATS.md).

Il n'y a pas de job de déploiement (CD, *continuous delivery*) parce qu'il n'y
a rien à déployer : ce dépôt n'est pas un service qui tourne quelque part, il
est tiré directement par les clients (`claude plugin update`, ou l'`autoUpdate`
de la marketplace décrit plus haut). Le point 4 bis de
`plugins/plans-notion/skills/_partage/remontee-sur-main.md` fait cette mise à
jour du poste juste après le merge. Le bump de version *est* la mise à
disposition — dès qu'il est sur `main`, le plugin est disponible.

Un détail à connaître avant de chercher une régression dans son propre diff :
l'étape « Installer la CLI Claude Code » du job `validation` installe la
version `CLAUDE_CODE_VERSION` épinglée dans `evals/outillage/preparer-runner.sh`,
la même que celle des évals (voir `.github/workflows/ci.yml`, même étape). Une
CLI du poste plus récente peut valider autre chose que la CI : un écart de
version se regarde d'abord là.

### Vérifier avant de pousser

```bash
scripts/ci_locale.sh garde
```

Avant de pousser, on joue les gardes légers (`garde`) et les tests des fichiers
touchés ; pour une consigne de `plugins/`, le hook de pré-push joue les tests de
`scripts/` qui la nomment. Ce script est la **seule** liste des contrôles : c'est ce que la CI joue
dans son job `validation`, en deux steps : la validation, puis les gardes (sections
`validation` et `garde`). La section `validation` (validation par la CLI, tests
unitaires des scripts et des plugins, renvois) tourne en CI, qui fait foi : en local,
on ne la relance pas. Rien à énumérer ici —
un contrôle ajouté au dépôt s'ajoute dans ce script, et la CI comme les
contributeurs le reprennent. Il ne joue ni le job `evals`, payant, ni `fumee` : ils tournent
sur le runner GitHub. Sur une branche de PR il compare à `origin/main` (une
autre base : `BASE_REF=<réf>`) ; la CLI `claude` doit être installée, et un `.venv-plugins` (le script affiche la commande pour le créer) évite qu'il manque PyMuPDF aux tests des plugins.

Les règles que ces contrôles tiennent, et d'où elles viennent, sont dans
[docs/garde-fous.md](docs/garde-fous.md) ; la méthode pour prouver un skill, dans
[docs/tester-un-skill.md](docs/tester-un-skill.md).

Pour essayer une version en cours sans la publier :

```bash
claude --plugin-dir ./plugins/<nom>
```

## Licence

`plugins/methode-de-travail/skills/` dérive de
[obra/superpowers](https://github.com/obra/superpowers) (MIT) — voir
`plugins/methode-de-travail/LICENSE-SUPERPOWERS.txt`.

Les plugins n'ont pas de fichier `LICENSE` propre. La validation d'annuaire de la CLI Claude Code signale donc `LICENSE_MISSING` : c'est une erreur d'annuaire, non bloquante pour la CI de ce dépôt, mais à trancher avant toute soumission d'un plugin à un annuaire public.
