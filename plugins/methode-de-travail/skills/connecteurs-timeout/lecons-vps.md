# Leçons du VPS : le CLI `plans` pour Notion

Complément de `SKILL.md`. Renvoyé depuis son point 3 : passer par `plans` d'abord, `composio` seulement
en repli. Ces leçons étaient écrites sur le disque du VPS, jamais remontées dans la source ; elles sont
reportées ici telles quelles. La dernière section précise « Sessions de plan lancées par Hermes » de
`SKILL.md`.

## Le CLI `plans` (premier choix pour Notion)

`plans` = `~/.local/bin/plans`, script `scripts/plans.py` de `mes-skills`. Il parle à Notion par
Composio, donc **hors du modèle et sans outil MCP** : c'est le seul chemin qui survit à une session
sans connecteurs claude.ai (source d'auth tierce, DeepSeek, opencode).

- **Deux bases, pas une de plus** : `plans` (base « Plans Claude ») et `restes` (base « Restes ») ;
  toute autre base est refusée avant le moindre appel (code de sortie `2`).
- **Lecture** (non gardée, une sous-page de plan reste lisible) : `plans lire <page>`,
  `plans blocs <page> --limite 100` (les identifiants d'ancre des titres sont là),
  `plans commentaires <page>`, `plans chercher "<texte>"`, `plans lister plans|restes`.
- **Écriture** : `plans creer plans --titre … --markdown-fichier <fichier>`,
  `plans journal <page> --ligne …`, `plans statut <page> --statut …`,
  `plans remplacer <page> --ancien "<texte exact>" --nouveau "<texte>"`.
- **Garde d'écriture** : la page doit appartenir aux deux bases, sinon code `3` et rien n'est
  écrit ; `remplacer` force `allow_deleting_content` à `false`, donc aucune suppression possible.
- ⚠️ **En session de repli, `composio` est refusé** (`--disallowedTools "Bash(composio:*)"` du
  lanceur `code_repli.sh`) : `plans` y est le seul chemin d'écriture Notion. Ne pas contourner le
  refus, et ne pas demander `--composio-ouvert` pour écrire un plan.
- La réponse de `composio` revient en clair quand elle est petite et dans `outputFilePath` quand
  elle est grosse : `plans` gère les deux cas, ne pas parser `composio` à la main.

## La commande `composio` (quand `plans` manque)

La commande `composio` de `SKILL.md` ne sert plus que là où `plans` manque. Pour un autre connecteur
qu'une session de plan doit joindre, le CLI `plans` vient d'abord quand il couvre le geste, sinon
`composio` (Bash), ou une relance avec le connecteur ajouté à la liste.
