# Plan témoin au nouveau format

<table-of-contents />

<b>Repo</b> : benjaminge73/mes-skills

## Récap

- <b>Objectif</b> : une page de test au nouveau format passe toutes les gardes.
- <b>À trancher</b> : rien.
- <b>Coût</b> : une étape, quelques minutes.
- <b>Risque</b> : faible, la page sert de fixture.
- <b>État</b> : prêt à être exécuté.

## Critères de réussite

- Les sept gardes rendent 0 sur cette page.

## Restes

**Repris dans le plan**

- [Hal relance la CI de mes-skills](https://app.notion.com/p/3f2a8c1d9b7e4a60a5c1e2d4f6b8a901) — reprise, Pour Hal.

**Non repris dans le plan**

- [Relancer le banc de mes-skills](https://app.notion.com/p/7d1e0f2a3b4c4d5e8f6a0b1c2d3e4f50) — laissée ouverte (d) : contredit le sujet du plan, Benjamin tranche.

## Besoins

- Aucun accès externe : la page n'appelle aucun service.

## Maquette

Pas de maquette — fixture de test, aucun écran n'est décrit.

## Ce qu'il faut savoir

<toggle>Preuves repliées
	- <b>Preuve</b> : la commande `python3 -m unittest scripts.test_format_de_page` rend OK.
	- <b>Source</b> : la suite de tests du dépôt mes-skills.
</toggle>

## Questions ouvertes

### ✅ Q1 — Faut-il une page par format ?

<callout icon="✅" color="green_bg">
	<b>Faut-il une page par format ?</b> → <b>Une seule fixture suffit.</b>
	- [x] (reco) <b>Une seule fixture suffit.</b> Elle porte toutes les sections du nouveau format.
	Preuve : commande — `python3 -m unittest scripts.test_format_de_page` rend OK.
	- [ ] Autre / complément →
</callout>

## Avis de Hal

<toggle>Avis
	Aucune réserve sur ce plan : il sert de fixture et ne touche aucun script.
</toggle>

## Exécution

| Étape | Fichiers touchés | Dépend de | Vague | Relecture |
|---|---|---|---|---|
| 1 | `scripts/fixtures_plans/nouveau-format.md` (créé) | — | 1 | étape |
| 2 | `scripts/test_format_de_page.py` (créé) | 1 | 2 | étape |

### Étape 1 — Écrire la fixture

- <b>Résultat attendu</b> : une page au nouveau format, qui passe les sept gardes.
- <b>Fichiers touchés</b> : `scripts/fixtures_plans/nouveau-format.md` (créé).
- <b>Impact fonctionnel</b> : Rien — la fixture n'affiche aucun écran.
- <b>Preuve de fin</b> : `python3 -m unittest scripts.test_format_de_page` → OK
- <b>Dépend de</b> : —

### Étape 2 — Écrire le test

- <b>Résultat attendu</b> : le test passe la page dans les sept gardes, et l'ancien format aussi.
- <b>Fichiers touchés</b> : `scripts/test_format_de_page.py` (créé).
- <b>Impact fonctionnel</b> : Rien — aucun écran.
- <b>Preuve de fin</b> : `python3 -m unittest scripts.test_format_de_page` → OK
- <b>Dépend de</b> : 1

## Journal d'exécution

### Ouverture

<toggle>Préparation
	- <b>Relecture</b> : étape, relue par le relecteur.
	- <b>Questions</b> : Q1 tranchée, aucune question ouverte.
	- <b>Preuves</b> : chaque étape a sa preuve de fin.
	- <b>Répétition</b> : preuves rejouées à blanc.
	- <b>Maquette</b> : pas de maquette, dispense écrite.
	- <b>CI</b> : relevée, verte.
	- <b>Vagues</b> : 1, 2.
	- <b>Pilote</b> : Sonnet `medium`.
	- <b>Branche</b> : plan/format-test.
	- <b>Orchestration</b> : sans objet — aucun plan maître.
	- <b>Prérequis</b> : aucun, la fixture n'appelle aucun service.
	- <b>Preuve de l'étape 1</b> : `python3 -m unittest scripts.test_format_de_page` → OK
	- <b>Preuve de l'étape 2</b> : `python3 -m unittest scripts.test_format_de_page` → OK
</toggle>

### Étape 1 — Écrire la fixture

<toggle>Journal de l'étape 1
	- <b>Preuve</b> : `python3 -m unittest scripts.test_format_de_page` → OK, la page passe les gardes.
	- <b>Commit(s)</b> : aucun, la fixture est lue en place.
	- <b>Découvertes</b> : aucune.
	- <b>Effets</b> : aucun.
	- <b>Revue</b> : relue par le relecteur, un tour.
	- <b>Verdict</b> : verified
</toggle>

### Étape 2 — Écrire le test

<toggle>Journal de l'étape 2
	- <b>Preuve</b> : `python3 -m unittest scripts.test_format_de_page` → OK, les deux pages passent les gardes.
	- <b>Commit(s)</b> : aucun, le test est lu en place.
	- <b>Découvertes</b> : aucune.
	- <b>Effets</b> : aucun.
	- <b>Revue</b> : relue par le relecteur, un tour.
	- <b>Verdict</b> : verified
</toggle>

### État final

<toggle>Bilan
	- <b>Reste à faire</b> : [Hal relance la CI de mes-skills](https://app.notion.com/p/3f2a8c1d9b7e4a60a5c1e2d4f6b8a901) — ouvert, Hal le relance.
</toggle>
