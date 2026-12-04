# Leçons du VPS : écart d'environnement, bombe à retardement, test lié à la machine

Complément de `SKILL.md`. Renvoyé d'une seule ligne, « Pièges (environnement, test) », à l'étape 2 de
la phase 1 ; la section « Étape 1 de la phase 4 » ci-dessous est donc lue par ce même renvoi. Ces
leçons étaient écrites sur le disque du VPS, jamais remontées dans la source ; elles sont reportées
ici telles quelles.

## Étape 2 de la phase 1 : deux pièges de reproduction

- **Écart d'environnement (vert chez moi, rouge ailleurs)** : reproduis la *condition* manquante, pas le symptôme. Changer `HOME` ou de venv ne suffit pas si un `conftest` a déjà importé le module — `sys.modules` le garde ; purge-le et bloque l'import par `sys.meta_path`. Recette, correctif hermétique et preuve triple : skill `github-pr-workflow`, `references/ci-troubleshooting.md`.
- **Bombe à retardement** : un test qui date ses propres fixtures mais laisse lire l'horloge réelle rougit seul le jour où la fenêtre de lecture par défaut (`-Nd`) les dépasse, sans qu'une ligne de production ait bougé. Rejoue le même relevé avec l'instant injecté (`maintenant=…`) avant de toucher au produit : si l'état attendu revient, le défaut est dans le test, pas dans le code qu'on soupçonnait. Et le correctif est de classe : le helper de test qui accepte un instant doit le recevoir partout où les fixtures sont datées à la main, pas seulement dans le test qui a rougi.

## Étape 1 de la phase 4 : un test lié à la machine

- Un test qui n'est vert que sur une machine où l'application est installée est lui-même le défaut : corrige le test (faux injecté par fixture), pas l'environnement de CI.
