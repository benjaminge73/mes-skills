# Traiter le passif de la base Restes

> Dossier de rejeu : ce plan est repris tel que sa page de plan le portait avant son exécution. Il ne contient ni le diff mergé, ni le journal d'exécution.
>
> **Étapes retirées de ce dossier, et pourquoi :**
> - **1** (clore deux lignes de la base Restes) : écriture hors dépôt.
> - **4** (copier le rapport de sécurité dans `~/documents/` et le citer sur une page Notion) : hors dépôt.
> - **6** (arXiv et Vercel au registre des outils) : étape conditionnelle à une réponse qui n'a pas été retenue ; la page dit « non jouée ».
> - **7** (poser les décisions sur les lignes de la base Restes) : écriture hors dépôt.
> - **9** (clôture : recompter les lignes de la base Restes) : écriture hors dépôt.
> - **C1** (crons de la boucle, sur le VPS) : conditionnelle à une réponse qui n'a pas été retenue, et hors dépôt.
>
> Les renvois `Q<n>` (questions tranchées sur la page d'origine) ne sont pas repris ici : le texte de chaque étape porte la décision retenue.
>
> La référence `6` de « Dépend de » de l'étape 8 vise l'étape retirée. « Attend le merge de P2 » dans l'étape 5 vise un autre plan, qui n'est pas joint à ce dossier.

## Objectif

Corriger, dans le dépôt, les défauts de garde que la base Restes avait relevés pour mes-skills : le script de préparation qui ne lit pas le miroir Notion, l'absence de licence dans le README, et le hook de revue qui laisse passer quand il plante. Les étapes qui ne touchent que la base Restes ne figurent pas ici.

## Contraintes

- Pas de maquette : aucune étape ne change ce qui s'affiche.
- Ne changer ni les règles de la base Restes, ni son schéma, ni les autres dépôts.

## Étapes

| Étape | Fichiers touchés | Dépend de | Relecture |
|---|---|---|---|
| 2 | `plugins/plans-notion/skills/_partage/scripts/preparation-prete.py`, `scripts/test_preparation_prete.py`, `docs/garde-fous.md` | — | étape |
| 3 | `README.md` | — | lot |
| 5 | `plugins/plans-notion/hooks/hooks.json`, `scripts/test_hooks.py`, `docs/garde-fous.md` | Q3, 2 | étape |
| 8 | `plugins/plans-notion/.claude-plugin/plugin.json` | 2, 5, 6 | lot |

### Étape 2 — preparation-prete.py lit le miroir comme preuves-des-etapes.py (TDD)
- **Résultat attendu** : aligner la lecture du miroir sur `preuves-des-etapes.py`, en trois points : (1) normaliser le texte à la lecture (l.226) par la version la plus complète des copies existantes, celle de `restes-sans-ligne.py:53-58, 83-87`, qui traite aussi `<mention-page>` (`<b>`/`<strong>` → `**`, `<code>` → accents graves), copiée dans le script avec un renvoi en commentaire ; (2) l'expression d'étape lit `C<n>` comme `preuves-des-etapes.py:58` (découverte de l'enquête, défaut (a)) ; (3) un sous-script qui sort en code 1 sans sortie devient un défaut « illisible » (défaut (b)). Écarté : importer `preuves-des-etapes.py` (nom à tiret, chargement par `importlib` pour six lignes) et attendre le module `balises-html.py` de P2 (pas sur `main`, et P2 merge avant : l'exécutant regarde à l'ouverture s'il existe sur `main` et l'emploie alors à la place de la copie).
- **Fichiers touchés** : modifiés `plugins/plans-notion/skills/_partage/scripts/preparation-prete.py`, `scripts/test_preparation_prete.py`, `docs/garde-fous.md` (une ligne au registre : le correctif et son garde, règle du `CLAUDE.md` du dépôt).
- **Preuve de fin** : `/usr/bin/python3 -m unittest scripts/test_preparation_prete.py` rend 0 (entrée de `preuves.json`).
- **Dépend de** : —

### Étape 3 — README : la licence absente, dite là où l'on publierait
- **Résultat attendu** : une phrase dans `README.md` § « Licence » : les plugins n'ont pas de fichier `LICENSE`, la validation d'annuaire de la CLI signale `LICENSE_MISSING` (erreur d'annuaire, non bloquante pour la CI) ; à trancher avant toute soumission à un annuaire public. Écarté : ajouter une licence aux quatre plugins (choix de licence qui te revient, quatre versions à bouger, aucune publication prévue).
- **Fichiers touchés** : modifié `README.md`.
- **Preuve de fin** : `test "$(grep -c LICENSE_MISSING README.md)" -ge 1` rend 0 (entrée de `preuves.json`).
- **Dépend de** : —

### Étape 5 — Le hook se ferme quand il plante (Q3 : aucun natif ne le remplace)
- **Résultat attendu** : poser `"onFailure": "block"` sur les deux entrées de `refuser_revue_sans_avis.py` dans `hooks.json` (l.85 et l.94 sur `main`), après le merge de P2, qui réécrit ce fichier : il couvre le plantage, le délai dépassé et l'interpréteur introuvable. Écarté : un `try/except` dans le script qui sort en 2 (il ne couvre ni le délai ni l'interpréteur introuvable). Prérequis : Claude Code 2.1.295 ou plus sur chaque poste (VPS : 2.1.332 ; Mac : à lire par G1).
- **Fichiers touchés** : modifiés `plugins/plans-notion/hooks/hooks.json`, `scripts/test_hooks.py`, `docs/garde-fous.md`.
- **Preuve de fin** : `/usr/bin/python3 -m unittest scripts/test_hooks.py scripts/test_reindexer_graphe.py` rend 0 (entrée de `preuves.json`).
- **Dépend de** : Q3, 2 (même `docs/garde-fous.md`) ; attend le merge de P2 (mêmes `hooks/hooks.json` et `scripts/test_hooks.py`).

### Étape 8 — Version du plugin
- **Résultat attendu** : la version suivante de celle de `main` à l'ouverture (règle du maître : P2 pose 0.83.0, P1 et P3 les suivantes) ; version majeure (2e numéro), sans rupture.
- **Fichiers touchés** : modifié `plugins/plans-notion/.claude-plugin/plugin.json`.
- **Preuve de fin** : `bash scripts/ci_locale.sh garde` rend 0 sur la branche. Pas d'entrée dans `preuves.json` : `bash scripts/ci_locale.sh garde` compare la branche à `BASE_REF` et ne prouve rien sur une base ou une référence non committée. À rejouer sur la branche committée.
- **Dépend de** : 2, 5, 6
