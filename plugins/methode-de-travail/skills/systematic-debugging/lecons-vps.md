# Leçons du VPS : écart d'environnement, bombe à retardement, test lié à la machine

Complément de `SKILL.md`, qui y renvoie deux fois : depuis l'étape 2 « Reproduire à coup sûr » de « L'enquête
avant le correctif » (« Pièges (environnement, test) »), et depuis l'étape 1 « Le test d'abord » de « Le correctif
et sa preuve » (« Pièges du poste »). Chacune des deux sections ci-dessous répond à un de ces renvois. Ces
leçons étaient écrites sur le disque du VPS, jamais remontées dans la source ; elles sont reportées
ici telles quelles.

## Étape 2 de « L'enquête avant le correctif » : deux pièges de reproduction

- **Écart d'environnement (vert chez moi, rouge ailleurs)** : reproduis la *condition* manquante, pas le symptôme. Changer `HOME` ou de venv ne suffit pas si un `conftest` a déjà importé le module — `sys.modules` le garde ; purge-le et bloque l'import par `sys.meta_path`.
- **Bombe à retardement** : un test qui date ses propres fixtures mais laisse lire l'horloge réelle rougit seul le jour où la fenêtre de lecture par défaut (`-Nd`) les dépasse, sans qu'une ligne de production ait bougé. Rejoue le même relevé avec l'instant injecté (`maintenant=…`) avant de toucher au produit : si l'état attendu revient, le défaut est dans le test, pas dans le code qu'on soupçonnait. Et le correctif est de classe : le helper de test qui accepte un instant doit le recevoir partout où les fixtures sont datées à la main, pas seulement dans le test qui a rougi.

## Étape 1 de « Le correctif et sa preuve » : un test lié à la machine

- Un test qui n'est vert que sur une machine où l'application est installée est lui-même le défaut : corrige le test (faux injecté par fixture), pas l'environnement de CI.
