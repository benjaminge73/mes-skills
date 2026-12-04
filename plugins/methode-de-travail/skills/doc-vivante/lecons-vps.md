# Leçons du VPS : clôture, ancre, entrée et garde `Eval-cas:`

Complément de `SKILL.md`. Renvoyé depuis « Ce qu'on fait ». Ces leçons étaient écrites sur le
disque du VPS, jamais remontées dans la source ; elles sont reportées ici telles quelles.

## Une clôture est toujours complète, et ne se demande pas

Consigne de Benjamin : passer le statut à `execute` n'est pas clore. Dans la même séance, sans lui
demander s'il faut finir : État final à la fin du Journal, fiche de journal pour chaque étape restée
en suspens (preuve fraîche sur `main` ou verdict `unverifiable` + lien du reste), Récap **réécrit**
pour la fin (un Récap de première livraison ne compte pas : titre, PR, statut, « Reste à faire » en
liens vers la base Restes), entrée de Changelog, ligne d'historique des fiches, coût réel. Vaut aussi
quand Hal clôt seul, sans session (travail fait par une autre PR, p.ex. une réparation native : la
citer dans le Récap, le Changelog et la propriété PR).

## Méthode qui tient pour clore à la main

Récupérer la page en markdown dans un miroir local, construire toutes les retouches en paires
`old_str`/`new_str` (chaque `old_str` unique, vérifié), jouer les gardes du plugin sur le miroir
modifié (`preuves-des-etapes.py --apres`, `doc-de-cloture.py --porte`, `controle-changelog.py`,
`restes-sans-ligne.py --lignes`), envoyer le tout en **un seul** `NOTION_UPDATE_PAGE_MARKDOWN`, puis
**relire la page et rejouer les gardes sur la relecture** : c'est elle qui fait foi. Une étape
volontairement non faite reste « non prouvée » pour `preuves-des-etapes.py` (code 3) : recevable si
chaque cas a sa ligne Restes, le dire dans le bilan. `controle-changelog.py` refuse une ligne de
Changelog sans source en fin de ligne (`(étape N)` ou `(preuve : …)`).

## L'ancre du `Doc :` : où la prendre

- Si la lecture de `NOTION_FETCH_BLOCK_CONTENTS` n'est pas disponible, l'id du H2 sort aussi dans la
  réponse de l'ajout de contenu (`ADD_MULTIPLE_PAGE_CONTENT`) : le garder tout de suite, c'est
  l'ancre.
- **L'id de la page du Changelog se reprend dans une PR déjà mergée du même dépôt**, pas dans une
  recherche Notion : `gh pr list --state merged --limit 10 --json body -q '.[] | .body' | grep -o "Doc : [^|]*"`
  donne l'adresse que Benjamin utilise déjà, et la forme exacte de l'entrée. La recherche Notion par
  titre, elle, rend des objets entiers pour plusieurs Changelogs homonymes (dizaines de Ko dans un
  spillover) et ne dit pas lequel est le bon.

## Écrire l'entrée sans tirer tout le Changelog

Un Changelog qui vit depuis des mois pèse des centaines de Ko : `GET_PAGE_MARKDOWN` part en
spillover (fichier sur disque), et le relire en entier coûte le contexte pour rien. Les entrées
s'ajoutent **à la fin de la page** : la plus récente est la dernière.

1. Lis le fichier de spillover, pas la page : relève les titres qui commencent par `## <date> · `
   (les entrées portent aussi des sous-titres `## 🐛 Corrigé` / `## 🔧 Amélioré` — ne les prends pas
   pour des entrées), et garde les derniers.
2. Recopie la **forme de l'entrée la plus récente du même dépôt** : elle dérive d'un dépôt et d'une
   période à l'autre (titre `## <date> · <dépôt> - Hors plan : …`, une phrase, et la source en fin de
   ligne entre parenthèses). Un gabarit de mémoire produit une entrée d'un ancien format.
3. Ajoute la nouvelle entrée **en fin de page** (`parent_block_id` = page, sans `after`), garde l'id du
   bloc H2 rendu par l'ajout : c'est l'ancre du `Doc :`.

## La garde voisine : `Eval-cas:` pour un dépôt qui porte un banc

Toucher `plugins/<p>/` d'un dépôt à évals (mes-skills) déclenche une seconde garde, qui lit le
**message de commit**, jamais la description : sans un trailer `Eval-cas: <cas existant>` ou
`Eval-cas: aucun — <raison>`, la PR rouge. Un `Eval-cas: aucun — …` est recevable quand le geste ne
change que le texte des agents ou du registre et qu'aucun cas ne simule la condition.
⚠️ Lancer `ci_locale.sh` **avant** de committer ne la voit pas (le message n'existe pas encore) :
écrire le trailer dès le premier message de commit, ou corriger par `git commit --amend` puis
repousser — sinon c'est un run de CI perdu.
