# Rapport d'exécutant à cases

Ce fichier dit comment un rapport d'exécutant se coche, champ par champ, et ce que
`verifier-rapport.py` refuse. Il sert à l'exécutant pour écrire son rapport et au pilote pour
le contrôler. L'état (`DONE`, `DONE_WITH_CONCERNS`, `BLOCKED`, `NEEDS_CONTEXT`) reste une ligne à
part, en tête : il n'est pas une case.

## Des champs de l'étape aux cases

Chaque puce `- **Champ** : valeur` du brief devient une case du rapport, dans le même ordre,
sauf les champs que tient le pilote (ci-dessous).

Une case prouvée s'écrit sur une seule ligne :

```
- [x] <champ> — preuve : <la preuve>
```

Une case non prouvée reste `- [ ] <champ>` ou disparaît. Une case cochée sans preuve (`- [x] <champ>`
seul, ou avec une preuve faite de tirets) compte comme non prouvée. La preuve se lit sur la ligne :
une sortie bornée, une commande suivie de son résultat, une référence précise (fichier:ligne, pièce
du rapport). « Les tests passent » ne prouve rien.

Preuve attendue selon le champ :

- **Résultat attendu** : la sortie qui montre le résultat, ou la référence précise (fichier:ligne)
  où il se lit.
- **Fichiers touchés** : la sortie de `git diff --name-only <base>..HEAD`.
- **Preuve de fin** : la sortie bornée de la commande, telle quelle (pièce 3 du rapport). Quand
  elle nomme un test, la preuve est sa sortie rouge puis sa sortie verte, et le test rouge rend la
  panne que le brief nomme.
- **Interfaces** : la commande jouée et les codes de sortie observés.
- **Affichage** : ce qui se voit changer, ou « rien », avec la commande qui le montre.
- Tout autre champ du brief : la preuve qui le montre, sur la même ligne.

## Les champs que tient le pilote

Ces deux champs ne deviennent pas des cases, et l'exécutant ne les coche pas : `Dépend de` et
`Relecture`. Le pilote les tient dans le journal du plan.

## Non joué

Une vérification que l'exécutant n'a pas jouée se range ici, et nulle part ailleurs : une
ligne « Non vérifié » par critère non rejoué, avec sa raison.

```
- <vérification non jouée> — raison : <pourquoi elle n'a pas été jouée>
```

Une vérification non jouée ne se coche jamais : sa case reste `- [ ]` ou disparaît (voir plus
haut). Typiquement : une preuve lourde qu'on ne lance pas (navigateur, conteneur, plus de deux
minutes, cf. `NEEDS_CONTEXT`), une commande qui manque d'outil, ou un test qu'on n'a pas pu
faire tourner. Rien à signaler : écrire `aucune`, pour que le silence ne se lise pas comme un
oubli.

## Le contrôle

```
python3 plugins/plans-notion/skills/_partage/scripts/verifier-rapport.py --brief <brief> --rapport <rapport>
```

- code 0 : chaque champ de l'étape a une case cochée avec une preuve ;
- code 1 : une ligne par défaut sur la sortie standard, la case nommée :
  `case manquante : <champ>`, `case non cochée : <champ>` ou `case sans preuve : <champ>` ;
- code 2 : usage (fichier illisible, brief sans champ).

Le script vérifie la présence et la forme de la preuve, pas sa vérité : il ne rejoue rien. Le
pilote rejoue la preuve de fin de son côté, comme pour le rapport libre.

## Exemple

Brief (extrait) :

```
- **Preuve de fin** : `pytest tests/test_rapport.py -q` ; le test `test_rejette_case_vide` attrape la
  panne « une case vide passe pour cochée ».
- **Dépend de** : Q3
```

Rapport refusé (code 1, `case sans preuve : Preuve de fin`) :

```
**État** : DONE

- [x] Preuve de fin
```

Rapport accepté (code 0) :

```
**État** : DONE

- [x] Preuve de fin — preuve : rouge `1 failed` (sortie jointe), vert `4 passed` (sortie jointe)
```
