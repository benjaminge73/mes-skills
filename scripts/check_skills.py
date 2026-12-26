#!/usr/bin/env python3
"""Les règles de forme des skills et des agents, jouées pour tous les plugins.

Chaque règle ci-dessous est un correctif du 2026-09-30 qui a reçu un garde : un
défaut qu'on avait corrigé une fois ne doit pas pouvoir revenir sans que la CI
le voie. Le registre ``docs/garde-fous.md`` dit d'où vient chaque règle ; ce
script est le garde de celles qui portent sur les fichiers de plugin — et,
aussi, le garde **du registre lui-même** (voir « Le registre », plus bas).

Les règles, et le fait de doc qui fonde chacune (voir ``docs/veille.md``) :

(a) ``description`` + ``when_to_use`` ≤ 1 536 caractères, par skill et par
    agent : au-delà, Claude Code tronque la fin de la description dans la
    liste des skills — les phrases de déclenchement qu'on y avait mises en
    dernier disparaissent sans un mot.
(b) Taille des ``SKILL.md`` **à cliquet** : un plafond par fichier dans
    ``scripts/limites.json``, qui ne peut que baisser. La CI compare avec le
    ``limites.json`` de la base (``git show <base>:scripts/limites.json``) et
    refuse une hausse ; absent de la base, il est accepté. Le plafond de départ
    est la taille du jour (lignes et octets) : on ne juge pas le passé, on
    interdit d'aggraver.
(c) Un bloc d'invariants dans les 60 premières lignes et sous 5 000 jetons
    estimés (octets / 4), exigé seulement des skills que ``limites.json``
    marque (``invariants_en_tete``) : à la compaction, Claude Code ne garde que
    les 5 000 premiers jetons d'un skill invoqué.
(d) Chaque agent de ``agents/`` est cité dans la ``description`` de
    ``plugin.json`` : c'est ce qu'un lecteur du manifeste voit du plugin.
(e) Chaque fichier de ``skills/_partage/`` est cité par au moins un skill ou un
    agent, et la liste « Ses compagnons sont les fichiers partagés … » d'un
    skill contient **tous** les fichiers ``_partage/`` que ce skill cite : une
    liste incomplète dit à un lecteur qu'il n'a pas besoin d'un fichier dont
    le skill dépend.
(f) Pas de ``hooks``, ``mcpServers`` ni ``permissionMode`` dans un agent de
    plugin : Claude Code ignore ces champs pour un agent de plugin, ils
    tromperaient le lecteur sur ce qui est réellement appliqué.
(g) Un agent qui s'interdit Write ou Edit n'a pas de ``memory`` : activer la
    mémoire active Read, Write et Edit d'office, et défait l'interdit.
(h) Aucun dossier ``.claude/agent-memory*`` dans le dépôt : la mémoire d'un
    agent est de l'état personnel, pas du code à versionner.
(i) Pour chaque plugin qui a un banc ``evals/<plugin>/`` : chaque cas (un dossier
    avec ``prompt.md`` ou ``case.yaml``) est dans au moins une catégorie de
    ``evals/categories.json``, chaque cas cité existe, chaque catégorie a au
    moins un cas, et chaque chemin qu'une catégorie « exerce » existe sous
    ``plugins/<plugin>/``. Sans cela, un cas qu'aucune catégorie ne nomme ne
    serait jamais joué par une PR qui choisit ses catégories, et une catégorie
    qui pointe dans le vide ferait croire qu'un skill est couvert. Sens inverse
    (étape D5) : chaque fichier sous ``skills/`` (``_partage/`` compris) et
    ``agents/`` d'un plugin qui a un banc doit être couvert par au moins un
    préfixe ``exerce`` ; sinon le fichier est refusé, nommé, avec la consigne de
    le déclarer dans ``evals/categories.json``. Un nouveau fichier oblige donc à
    dire, dans sa PR, quel cas le teste.
(j) Pour chaque plugin qui a un banc ``evals/<plugin>/`` : chaque cas déclare son
    nombre de tours maximal, ``execution.max_turns`` dans ``case.yaml`` ou
    ``max_turns`` dans le frontmatter de ``prompt.md``. Sans lui, ``claude plugin
    eval`` applique en silence son défaut de 10 tours (et 300 s) : une session
    qui en a besoin de 11 finit en erreur, et la fumée entière conclut « non
    concluant, à relancer ». Payé du 2026-10-14 au 2026-10-15 : quatre fumées
    perdues par `cloture-ouvre-la-pr`, seul cas sans limite.
(k) Chaque agent de ``agents/`` (tous les plugins) fixe ``maxTurns`` (entier positif)
    dans son frontmatter : sans lui, un sous-agent bavard n'a pas de limite de tours.
    Si un plugin a un agent ``executant``, ``skills/executer-plan-notion/etapes.md``
    garde en plus la règle « Un arrêt par `maxTurns` n'est pas un échec » : sans elle,
    un arrêt par la limite est lu comme un échec au lieu d'une sortie partielle
    reprenable (plan du 2026-10-16, escalade bornée).
(l) Pour chaque plugin qui a un banc ``evals/<plugin>/`` et une fiche
    ``skills/_partage/outils-connecteurs-et-evals.md`` (fiche « claude plugin eval »,
    découpée du registre ``outils-et-quotas.md``) : le tableau de la section « Fiche —
    claude plugin eval » compte les cas de chaque catégorie de
    ``evals/categories.json`` (colonne « Cas au … », une ligne par catégorie, et
    une ligne « tout le banc » égale au nombre de cas distincts du plugin). Écrit
    le 2026-10-16 : le tableau comptait 16 cas pour un banc de 24 (avant la PR #63),
    qui l'a porté à 26, sans qu'aucune garde ne rougisse. Les coûts de ce tableau
    restent des mesures datées, que la règle ne contrôle pas.
(m) Chaque agent de ``agents/`` fixe ``model`` **et** ``effort`` dans son frontmatter,
    et, si un plugin a un agent ``preparateur``, ``skills/executer-plan-notion/ouverture.md``
    le nomme (``plans-notion:preparateur``) et interdit le ``general-purpose`` pour la
    préparation. Un agent sans ``model`` hérite du modèle de la session (Opus, Sonnet
    ou autre selon le poste), un appel qui ne nomme aucun agent aussi : le 2026-10-16, la
    préparation d'un plan Vahiny (§2) est partie à un sous-agent écrit à la main, sur le
    modèle de la session, faute d'agent ni de règle qui la couvre.
(n) Aucun fichier ``skills/**/*.md`` (``_partage/`` compris) n'écrit ``{color=``,
    ``<details>`` ni ``<summary>`` : le connecteur Notion de claude.ai affiche
    ``{color=…}`` comme texte visible et convertit ``<details>`` en ``<toggle>``
    avec l'avertissement « legacy Markdown » (mesuré le 2026-10-21, voir
    ``docs/veille.md``). La couleur passe par l'attribut d'une balise.
(o) La ``description`` de chaque ``SKILL.md`` et de chaque agent ``agents/*.md``
    tient sous son plafond de ``longueur_description`` dans ``scripts/limites.json``,
    à cliquet comme la règle (b) : un plafond ne peut que baisser, et un fichier
    absent de la table est refusé. Chaque description est lue dans la liste des
    skills et des agents de toutes les sessions ; sans ce garde, elle regrossit
    sans que personne le voie.
(p) Chaque agent de ``agents/`` déclare sa surface d'outils : ``tools`` (liste fermée)
    ou ``disallowedTools`` (liste de retrait). Un agent qui n'en a aucune reçoit tous
    les outils de la session, MCP compris, et son frontmatter ne dit pas ce qu'il peut
    faire. Le ``preparateur`` a tourné ainsi depuis sa création, sans que personne le voie.
(q) Budget de taille en caractères : un ``SKILL.md`` tient sous 25 000 caractères,
    un fichier de ``skills/_partage/`` sous 30 000 (``len(texte)``, pas les octets).
    Chaque session de plan charge ces fichiers : leur croissance se paie à chaque
    session. Une exception datée (``budget_caracteres.exceptions`` de
    ``scripts/limites.json``, une par fichier, avec son plafond en caractères)
    couvre le fichier jusqu'à ce plafond ; le cliquet l'empêche de monter, et la
    table ne peut que se vider. Une exception dont le fichier passe sous le seuil,
    ou n'est plus soumis, est périmée et refusée.
    Extension de la règle (q) : un fichier Markdown de plugin qu'un ``SKILL.md``
    désigne comme à lire (renvoi ``📄 `${CLAUDE_PLUGIN_ROOT}/…` ``, ou la même
    désignation en backticks sans « 📄 ») tient sous
    25 000 **octets** (``len(texte.encode())``), sauf exception datée
    (``taille_fichier_lu`` de ``scripts/limites.json``, plafond = taille du jour).
    Le texte lu en route se paie à chaque passage d'une exécution, d'où ce seuil.
(s) Un fichier de référence (un ``.md`` sous ``skills/`` autre que ``SKILL.md``, ``_partage/``
    compris) de plus de 100 lignes porte un sommaire dans ses 20 premières lignes : un titre
    « ## Sommaire » (tout niveau de titre) ou une ligne « Sommaire : ». Sans lui, un lecteur
    qui ouvre le fichier pour une section ne sait pas ce qu'il contient d'autre. Une exception
    datée (``sommaire`` de ``scripts/limites.json``, une par fichier) couvre le fichier sans
    sommaire ; elle est périmée si le fichier tient sous le seuil, porte son sommaire, ou n'est
    plus une référence.
(t) Un ``SKILL.md`` ne déclare pas ``allowed-tools`` dans son frontmatter : le champ
    accorde des outils au skill sans que la CI le voie, et aucun skill du dépôt ne le
    porte. Une exception datée (``exceptions`` de ``scripts/limites.json``, règle ``t``)
    couvre le fichier qui le porte.
(u) Une clé du frontmatter d'un ``SKILL.md`` ou d'un agent ``agents/*.md`` que Claude Code
    ne lit pas (hors ``CLES_SKILL`` et ``CLES_AGENT``, d'après la doc) : il l'ignore sans
    erreur, et le réglage ne prend pas effet. Une clé qui ne diffère d'une clé lue que par
    la casse (``maxturns`` pour ``maxTurns``) nomme cette clé probable.

Exceptions datées
-----------------
Un défaut connu qu'on ne corrige pas dans la PR courante se déclare dans
``scripts/limites.json`` (``exceptions``) avec ``regle``, ``cible``, ``date``,
``raison`` et ``levee_par`` (l'étape qui la lève). Une exception ne bloque pas,
mais elle est **affichée à chaque passage** : possible, jamais silencieuse. Une
exception qui ne correspond plus à aucun défaut est refusée (elle est
périmée : on la retire). ``--sans-exceptions`` les ignore toutes, pour voir
l'état réel.

Le registre
-----------
``docs/garde-fous.md`` liste chaque règle avec le garde qui la tient. Ce
script contrôle que chaque garde qu'il cite comme **en place** existe : un
fichier de script, un job de ``ci.yml`` (``ci.yml#<job>``) ou un cas d'éval
(``evals/<plugin>/<cas>``). Un garde « prévu — étape X » ou « manquant » n'est
pas vérifié, mais doit dire son statut.

Codes de sortie : ``0`` tout est cohérent, ``1`` au moins une règle violée,
``2`` panne (base illisible, ``limites.json`` illisible).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[1]

PLAFOND_DESCRIPTION = 1536
LIGNES_INVARIANTS = 60
JETONS_INVARIANTS = 5000
OCTETS_PAR_JETON = 4
CHAMPS_IGNORES_POUR_UN_AGENT_DE_PLUGIN = ("hooks", "mcpServers", "permissionMode", "initialPrompt")
# Les clés du frontmatter que Claude Code lit, d'après la doc officielle (skills.md et
# sub-agents.md, relues le 2026-12-15). Une clé absente de ces tuples est ignorée sans erreur :
# la règle (u) la refuse. Une clé ici n'est pas une approbation : `allowed-tools` et les
# champs ignorés d'un agent de plugin ont leur propre règle (t, f).
CLES_SKILL = (
    "name", "description", "when_to_use", "argument-hint", "arguments",
    "disable-model-invocation", "user-invocable", "allowed-tools", "disallowed-tools",
    "model", "effort", "context", "agent", "background", "hooks", "paths", "shell",
    "license", "metadata", "compatibility",
)
CLES_AGENT = (
    "name", "description", "tools", "disallowedTools", "model", "permissionMode", "maxTurns",
    "autoCompactWindow", "skills", "mcpServers", "hooks", "memory", "background",
    "omitClaudeMd", "effort", "isolation", "color", "initialPrompt", "experimental",
)
CHAMPS_D_UNE_EXCEPTION = ("regle", "cible", "date", "raison", "levee_par")
PLAFOND_CARACTERES_SKILL = 25_000
PLAFOND_CARACTERES_PARTAGE = 30_000
CHAMPS_D_UNE_EXCEPTION_BUDGET = ("date", "raison", "levee_par")
PLAFOND_OCTETS_FICHIER_LU = 25_000
CHAMPS_D_UNE_EXCEPTION_LU = ("date", "raison", "levee_par")
# Renvoi à lire : « 📄 » devant, ou la désignation nue en backticks (les deux sont lus en route).
_RENVOI_LU = re.compile(r"(?:📄 )?`\$\{CLAUDE_PLUGIN_ROOT\}/([^`\s]+)`")
SEUIL_LIGNES_REFERENCE = 100
FENETRE_SOMMAIRE = 20
CHAMPS_D_UNE_EXCEPTION_SOMMAIRE = ("date", "raison", "levee_par")
# Un titre « ## Sommaire » (tout niveau de titre) ou une ligne « Sommaire : » ; un mot « sommaire »
# dans une phrase ne compte pas.
_SOMMAIRE = re.compile(r"^(#{1,6}\s+Sommaire\s*$|Sommaire\s*:)")


class BaseIndisponible(RuntimeError):
    """La base de comparaison n'a pas pu être lue : ni vert ni rouge, une panne."""


class Anomalie(NamedTuple):
    regle: str
    cible: str
    message: str


@dataclass
class Resultat:
    refus: list[Anomalie] = field(default_factory=list)
    excusees: list[tuple[Anomalie, dict]] = field(default_factory=list)
    plugins: int = 0
    skills: int = 0
    agents: int = 0

    @property
    def ok(self) -> bool:
        return not self.refus


# --------------------------------------------------------------------------
# Lecture du frontmatter — sans PyYAML, pour les formes que ce dépôt emploie
# --------------------------------------------------------------------------

_CLE = re.compile(r"^([A-Za-z_][\w-]*):(?:[ \t]+(.*))?$")


def _sans_guillemets(valeur: str) -> str:
    valeur = valeur.strip()
    if len(valeur) >= 2 and valeur[0] == valeur[-1] == '"':
        return valeur[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if len(valeur) >= 2 and valeur[0] == valeur[-1] == "'":
        return valeur[1:-1].replace("''", "'")
    return valeur


def _bloc(lignes: list[str], style: str) -> str:
    """Corps d'un scalaire de bloc (``>``, ``>-``, ``|``, ``|-``) déjà découpé."""
    non_vides = [ligne for ligne in lignes if ligne.strip()]
    if not non_vides:
        return ""
    indent = min(len(ligne) - len(ligne.lstrip(" ")) for ligne in non_vides)
    contenu = [ligne[indent:] if ligne.strip() else "" for ligne in lignes]
    while contenu and contenu[-1] == "":
        contenu.pop()
    if style.startswith("|"):
        texte = "\n".join(contenu)
    else:
        morceaux: list[str] = []
        for ligne in contenu:
            if ligne == "":
                morceaux.append("\n")
            elif morceaux and morceaux[-1] != "\n":
                morceaux.append(" " + ligne)
            else:
                morceaux.append(ligne)
        texte = "".join(morceaux)
    return texte if style.endswith("-") else texte + "\n"


def lire_frontmatter(texte: str) -> dict:
    """Les champs de premier niveau du frontmatter : ``str`` ou ``list[str]``.

    Couvre les formes du dépôt : scalaire nu ou entre guillemets, bloc replié
    ou littéral, liste en tirets, liste en ligne ``[a, b]``. Un fichier sans
    frontmatter rend ``{}``.
    """
    lignes = texte.splitlines()
    if not lignes or lignes[0].strip() != "---":
        return {}
    fin = next((i for i in range(1, len(lignes)) if lignes[i].strip() == "---"), None)
    if fin is None:
        return {}
    corps = lignes[1:fin]

    champs: dict = {}
    i = 0
    while i < len(corps):
        m = _CLE.match(corps[i])
        if not m:
            i += 1
            continue
        cle, valeur = m.group(1), (m.group(2) or "").strip()
        i += 1
        suite: list[str] = []
        while i < len(corps) and (not corps[i].strip() or corps[i][0] in " \t-"):
            if _CLE.match(corps[i]):
                break
            suite.append(corps[i])
            i += 1
        if valeur[:1] in (">", "|"):
            champs[cle] = _bloc(suite, valeur)
        elif valeur.startswith("["):
            champs[cle] = [_sans_guillemets(x) for x in valeur.strip("[]").split(",") if x.strip()]
        elif valeur:
            champs[cle] = _sans_guillemets(valeur)
        else:
            items = [ligne.strip()[1:].strip() for ligne in suite if ligne.strip().startswith("-")]
            if items:
                champs[cle] = [_sans_guillemets(x) for x in items]
            else:
                champs[cle] = " ".join(ligne.strip() for ligne in suite if ligne.strip())
    return champs


def _texte(champs: dict, cle: str) -> str:
    valeur = champs.get(cle, "")
    return valeur if isinstance(valeur, str) else " ".join(valeur)


def _liste(champs: dict, cle: str) -> list[str] | None:
    valeur = champs.get(cle)
    if valeur is None:
        return None
    return [valeur] if isinstance(valeur, str) else list(valeur)


# --------------------------------------------------------------------------
# Les règles
# --------------------------------------------------------------------------

def _rel(racine: Path, chemin: Path) -> str:
    return chemin.relative_to(racine).as_posix()


def _milliers(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _regle_a(cible: str, champs: dict) -> list[Anomalie]:
    longueur = len(_texte(champs, "description").rstrip("\n")) + len(
        _texte(champs, "when_to_use").rstrip("\n"))
    if longueur <= PLAFOND_DESCRIPTION:
        return []
    return [Anomalie("a", cible, (
        f"`description` + `when_to_use` font {longueur} caractères, au-dessus de "
        f"{_milliers(PLAFOND_DESCRIPTION)} : Claude Code tronque la fin dans "
        "la liste des skills. Raccourcir (de "
        f"{longueur - PLAFOND_DESCRIPTION} caractères au moins) en mettant les phrases "
        "de déclenchement d'abord et le détail dans le corps du fichier."))]


def _taille(chemin: Path) -> tuple[int, int]:
    brut = chemin.read_bytes()
    return len(brut.decode("utf-8", errors="replace").splitlines()), len(brut)


def _regle_b(cible: str, chemin: Path, limites: dict) -> list[Anomalie]:
    plafonds = limites.get("taille_skill_md", {}).get(cible)
    if not isinstance(plafonds, dict):
        return [Anomalie("b", cible, (
            "aucun plafond de taille dans scripts/limites.json (`taille_skill_md`). "
            "Ajouter une entrée avec la taille actuelle : "
            f"{{\"lignes\": {_taille(chemin)[0]}, \"octets\": {_taille(chemin)[1]}}}."))]
    lignes, octets = _taille(chemin)
    anomalies = []
    for unite, valeur in (("lignes", lignes), ("octets", octets)):
        plafond = plafonds.get(unite)
        if plafond is not None and valeur > plafond:
            anomalies.append(Anomalie("b", cible, (
                f"{valeur} {unite}, au-dessus du plafond de {plafond} posé dans "
                "scripts/limites.json. Réduire le fichier (déplacer du détail dans "
                "`_partage/`) : le plafond ne peut que baisser, jamais monter.")))
    return anomalies


_TITRE_INVARIANTS = re.compile(r"^(#{1,6})\s+.*\binvariants?\b", re.IGNORECASE)


def _regle_c(cible: str, texte: str) -> list[Anomalie]:
    lignes = texte.splitlines()
    debut = next((i for i, ligne in enumerate(lignes[:LIGNES_INVARIANTS])
                  if _TITRE_INVARIANTS.match(ligne)), None)
    if debut is None:
        return [Anomalie("c", cible, (
            f"ce skill est marqué dans limites.json (`invariants_en_tete`) mais n'a pas de "
            f"bloc « Invariants » (un titre) dans ses {LIGNES_INVARIANTS} premières lignes. "
            "Ajouter le bloc en tête : à la compaction, seuls les "
            f"{_milliers(JETONS_INVARIANTS)} premiers jetons du skill survivent."))]
    niveau = len(_TITRE_INVARIANTS.match(lignes[debut]).group(1))
    fin = len(lignes)
    for j in range(debut + 1, len(lignes)):
        m = re.match(r"^(#{1,6})\s", lignes[j])
        if m and len(m.group(1)) <= niveau:
            fin = j
            break
    octets = len("\n".join(lignes[:fin]).encode("utf-8"))
    jetons = math.ceil(octets / OCTETS_PAR_JETON)
    if jetons > JETONS_INVARIANTS:
        return [Anomalie("c", cible, (
            f"le bloc « Invariants » se termine vers {jetons} jetons estimés, au-delà des "
            f"{_milliers(JETONS_INVARIANTS)} premiers jetons que la compaction conserve. "
            "Raccourcir le bloc ou le remonter."))]
    return []


def _regle_o(cible: str, champs: dict, limites: dict) -> list[Anomalie]:
    """La ``description`` d'un SKILL.md ou d'un agent tient sous son plafond de ``limites.json``.

    La longueur se mesure comme la preuve de l'étape : ``_texte`` du champ, sans
    rognage, ce qui compte le saut de ligne d'un bloc replié. Un fichier absent de
    la table est refusé, comme pour la règle (b).
    """
    plafond = limites.get("longueur_description", {}).get(cible)
    longueur = len(_texte(champs, "description"))
    if not isinstance(plafond, dict) or not isinstance(plafond.get("caracteres"), int):
        return [Anomalie("o", cible, (
            "aucun plafond de longueur de `description` dans scripts/limites.json "
            "(`longueur_description`). Ajouter une entrée avec la longueur actuelle : "
            f"{{\"caracteres\": {longueur}}}."))]
    maximum = plafond["caracteres"]
    if longueur <= maximum:
        return []
    return [Anomalie("o", cible, (
        f"`description` fait {_milliers(longueur)} caractères, au-dessus du plafond de "
        f"{_milliers(maximum)} posé dans scripts/limites.json. Raccourcir la description : "
        "les phrases de déclenchement d'abord, le détail dans le corps du fichier. "
        "Le plafond ne peut que baisser, jamais monter."))]


def _regle_t(cible: str, champs: dict) -> list[Anomalie]:
    """Le frontmatter d'un SKILL.md ne déclare pas ``allowed-tools`` (sauf exception datée)."""
    if "allowed-tools" not in champs:
        return []
    return [Anomalie("t", cible, (
        "le frontmatter de ce skill déclare `allowed-tools`, que le dépôt ne porte sur aucun "
        "skill : le retirer. Une exception datée (`exceptions` de scripts/limites.json, règle "
        "`t`) est la seule porte de sortie."))]


def _regle_u(cible: str, champs: dict, cles_lues: tuple[str, ...], qualif: str) -> list[Anomalie]:
    """Une clé du frontmatter que Claude Code ne lit pas : il l'ignore sans un mot."""
    anomalies = []
    for cle in champs:
        if cle in cles_lues:
            continue
        probable = next((c for c in cles_lues if c.lower() == cle.lower()), None)
        indice = f" La clé lue est `{probable}`." if probable else ""
        anomalies.append(Anomalie("u", cible, (
            f"la clé `{cle}` n'existe pas dans le frontmatter {qualif} : Claude Code l'ignore "
            "sans erreur, et le réglage ne prend pas effet." + indice
            + " Corriger l'écriture de la clé, ou la retirer.")))
    return anomalies


def _regle_d(racine: Path, plugin: Path) -> list[Anomalie]:
    agents = sorted(p.stem for p in (plugin / "agents").glob("*.md"))
    if not agents:
        return []
    manifeste = plugin / ".claude-plugin" / "plugin.json"
    try:
        description = str(json.loads(manifeste.read_text(encoding="utf-8")).get("description", ""))
    except (OSError, json.JSONDecodeError):
        description = ""
    absents = [a for a in agents
               if not re.search(rf"(?<![\w-]){re.escape(a)}(?![\w-])", description)]
    if not absents:
        return []
    return [Anomalie("d", _rel(racine, manifeste), (
        "la `description` de plugin.json ne cite pas ces agents de `agents/` : "
        + ", ".join(absents) + ". Les ajouter à la description (c'est ce que "
        "voit un lecteur du manifeste) — attention : toucher plugin.json exige de "
        "monter la version du plugin."))]


_RENVOI_PARTAGE = re.compile(r"_partage/([\w-]+(?:\.[\w-]+)*)")


def _compagnons(texte: str) -> set[str] | None:
    """Fichiers ``_partage/`` de la liste « Ses compagnons sont … » (jusqu'à la ligne vide)."""
    lignes = texte.splitlines()
    for i, ligne in enumerate(lignes):
        if re.search(r"compagnons sont", ligne, re.IGNORECASE):
            paragraphe = []
            for suite in lignes[i:]:
                if not suite.strip():
                    break
                paragraphe.append(suite)
            return set(_RENVOI_PARTAGE.findall("\n".join(paragraphe)))
    return None


def _regles_e(racine: Path, plugin: Path) -> list[Anomalie]:
    partage = plugin / "skills" / "_partage"
    fichiers = sorted(p.name for p in partage.glob("*") if p.is_file()) if partage.is_dir() else []
    skills = sorted(plugin.glob("skills/*/SKILL.md"))
    agents = sorted(plugin.glob("agents/*.md"))
    anomalies: list[Anomalie] = []

    cites: set[str] = set()
    par_skill: dict[Path, set[str]] = {}
    for source in skills + agents:
        trouves = set(_RENVOI_PARTAGE.findall(source.read_text(encoding="utf-8"))) & set(fichiers)
        cites |= trouves
        par_skill[source] = trouves

    for nom in fichiers:
        if nom not in cites:
            anomalies.append(Anomalie("e", _rel(racine, partage / nom), (
                f"`_partage/{nom}` n'est cité par aucun skill ni agent : il est livré "
                "avec le plugin sans que personne ne le lise. Le citer là où il sert, "
                "ou le supprimer.")))

    for skill in skills:
        cites_ici = par_skill[skill]
        if not cites_ici:
            continue
        liste = _compagnons(skill.read_text(encoding="utf-8"))
        cible = _rel(racine, skill)
        if liste is None:
            anomalies.append(Anomalie("e", cible, (
                "ce skill cite des fichiers de `_partage/` mais n'a pas de liste « Ses "
                "compagnons sont les fichiers partagés … » : en ajouter une, complète.")))
            continue
        manquants = sorted(cites_ici - liste)
        if manquants:
            anomalies.append(Anomalie("e", cible, (
                "la liste des compagnons du skill oublie des fichiers `_partage/` qu'il cite : "
                + ", ".join(manquants) + ". Les ajouter à la liste « Ses compagnons sont … » "
                "(toucher un skill exige de monter la version du plugin).")))
    return anomalies


def _regles_agent(cible: str, champs: dict) -> list[Anomalie]:
    anomalies = []
    for champ in CHAMPS_IGNORES_POUR_UN_AGENT_DE_PLUGIN:
        if champ in champs:
            anomalies.append(Anomalie("f", cible, (
                f"le champ `{champ}` est ignoré pour un agent de plugin : il tromperait "
                "le lecteur sur ce qui est appliqué. Le retirer (ou copier l'agent dans "
                ".claude/agents/ s'il en faut vraiment un).")))
    if "memory" in champs:
        interdit = _liste(champs, "disallowedTools") or []
        autorise = _liste(champs, "tools")
        lecture_seule = bool({"Write", "Edit"} & set(interdit)) or (
            autorise is not None and not ({"Write", "Edit"} & set(autorise)))
        if lecture_seule:
            anomalies.append(Anomalie("g", cible, (
                "cet agent s'interdit Write/Edit mais déclare `memory` : la mémoire active "
                "Read, Write et Edit d'office et défait l'interdit. Retirer `memory`.")))
    return anomalies


def _regle_p(cible: str, champs: dict) -> list[Anomalie]:
    """Un agent déclare ``tools`` ou ``disallowedTools`` : sans l'un des deux, il a tout."""
    if "tools" in champs or "disallowedTools" in champs:
        return []
    return [Anomalie("p", cible, (
        "cet agent ne déclare ni `tools` ni `disallowedTools` : sans liste, il reçoit tous les "
        "outils de la session, MCP compris, et son frontmatter ne dit pas ce qu'il peut faire. "
        "Lui donner `tools:` (la liste fermée de ce qu'il utilise), ou `disallowedTools:` pour "
        "un agent qui doit garder presque tout."))]


def _regle_h(racine: Path) -> list[Anomalie]:
    trouves = []
    for chemin in sorted(racine.rglob("agent-memory*")):
        if chemin.parent.name == ".claude" and ".git" not in chemin.relative_to(racine).parts:
            trouves.append(chemin)
    return [Anomalie("h", _rel(racine, c), (
        "dossier de mémoire d'agent dans le dépôt : c'est de l'état personnel, pas du code. "
        "Le supprimer et ne jamais le versionner.")) for c in trouves]


def _dossiers_de_cas(evals_plugin: Path) -> list[str]:
    return sorted(d.name for d in evals_plugin.iterdir()
                  if d.is_dir() and ((d / "prompt.md").is_file() or (d / "case.yaml").is_file()))


def _fichiers_a_exercer(plugin: Path) -> list[str]:
    """Chemins (relatifs au plugin) des fichiers sous ``skills/`` et ``agents/``.

    Énumérés sur le disque, comme les règles d et e : les tests posent un dépôt
    jetable qui n'est pas un dépôt git. Les caches de Python sont ignorés.
    """
    trouves = []
    for dossier in ("skills", "agents"):
        for chemin in sorted((plugin / dossier).rglob("*")):
            if chemin.is_file() and "__pycache__" not in chemin.parts and chemin.suffix != ".pyc":
                trouves.append(chemin.relative_to(plugin).as_posix())
    return trouves


def _categories_du_plugin(racine: Path, plugin: Path) -> tuple[dict | None, list[Anomalie]]:
    """Les catégories de ``evals/categories.json`` pour ``plugin``, ou la panne.

    Rend ``(categories, [])`` quand le fichier se lit et porte une entrée
    exploitable pour le plugin, ``(None, [anomalie])`` sinon. L'anomalie est
    celle de la règle (i) : la règle (l), qui lit le même fichier, s'en remet à
    celle-ci et ne la double pas.
    """
    fichier = racine / "evals" / "categories.json"
    cible = _rel(racine, fichier)
    qui = f"le plugin `{plugin.name}` a un banc `evals/{plugin.name}/`"
    if not fichier.is_file():
        return None, [Anomalie("i", cible, (
            f"{qui} mais `evals/categories.json` n'existe pas : le créer, avec une entrée "
            f"`\"{plugin.name}\"` qui classe chaque cas dans au moins une catégorie."))]
    try:
        brut = json.loads(fichier.read_text(encoding="utf-8"))
        categories = brut[plugin.name]
        if not isinstance(categories, dict) or not all(
                isinstance(c, dict) and isinstance(c.get("cas"), list)
                and isinstance(c.get("exerce"), list) for c in categories.values()):
            raise TypeError("catégories mal formées")
    except (OSError, json.JSONDecodeError):
        return None, [Anomalie("i", cible, "`evals/categories.json` n'est pas du JSON lisible : le corriger.")]
    except (KeyError, TypeError):
        return None, [Anomalie("i", cible, (
            f"{qui} mais `evals/categories.json` n'a pas d'entrée exploitable `\"{plugin.name}\"` : "
            "un objet {catégorie: {\"exerce\": [chemins], \"cas\": [noms]}}."))]
    return categories, []


def _regle_i(racine: Path, plugin: Path) -> list[Anomalie]:
    evals_plugin = racine / "evals" / plugin.name
    if not evals_plugin.is_dir():
        return []
    categories, pannes = _categories_du_plugin(racine, plugin)
    if categories is None:
        return pannes
    cible = _rel(racine, racine / "evals" / "categories.json")

    anomalies: list[Anomalie] = []
    cas_du_banc = _dossiers_de_cas(evals_plugin)
    classes = {c for cat in categories.values() for c in cat["cas"]}
    for cas in cas_du_banc:
        if cas not in classes:
            anomalies.append(Anomalie("i", cible, (
                f"le cas `{cas}` (evals/{plugin.name}/{cas}) n'est dans aucune catégorie : "
                "l'ajouter au `cas` d'une catégorie de `evals/categories.json`, faute de quoi "
                "une PR qui choisit ses catégories ne le jouera jamais.")))
    for nom, cat in sorted(categories.items()):
        if not cat["cas"]:
            anomalies.append(Anomalie("i", cible, (
                f"la catégorie `{nom}` n'a aucun cas : lui en donner un, ou la supprimer de "
                "`evals/categories.json`.")))
        for cas in cat["cas"]:
            if cas not in cas_du_banc:
                anomalies.append(Anomalie("i", cible, (
                    f"la catégorie `{nom}` cite le cas `{cas}`, qui n'existe pas dans "
                    f"`evals/{plugin.name}/` : corriger le nom ou créer le cas.")))
        for chemin in cat["exerce"]:
            if not (plugin / str(chemin)).exists():
                anomalies.append(Anomalie("i", cible, (
                    f"la catégorie `{nom}` dit exercer `{chemin}`, qui n'existe pas sous "
                    f"`plugins/{plugin.name}/` : corriger le chemin (relatif au plugin), "
                    "ou retirer la ligne.")))

    # Sens inverse : chaque fichier de skills/ et agents/ est exercé par une catégorie.
    prefixes = [str(c) for cat in categories.values() for c in cat["exerce"]]
    for relatif in _fichiers_a_exercer(plugin):
        if not any(relatif.startswith(p) for p in prefixes):
            anomalies.append(Anomalie("i", f"plugins/{plugin.name}/{relatif}", (
                f"le fichier `plugins/{plugin.name}/{relatif}` n'est exercé par aucune catégorie : "
                "le déclarer dans la liste `exerce` d'une catégorie de `evals/categories.json` "
                "(chemin relatif au plugin) — celle dont un cas le teste. Sans cela, une PR qui le "
                "touche ne sait pas quoi jouer.")))
    return anomalies


_MAX_TURNS_EXECUTION = re.compile(r"^execution:[ \t]*\n(?:(?:[ \t]+.*|[ \t]*)\n)*?[ \t]+max_turns:[ \t]*\S", re.M)


def _declare_max_turns(cas: Path) -> bool:
    """Le cas fixe-t-il ses tours : ``max_turns`` dans ``prompt.md`` ou sous ``execution:``
    dans ``case.yaml`` ? Les deux fichiers fusionnent au lancement : un seul suffit."""
    prompt = cas / "prompt.md"
    if prompt.is_file() and lire_frontmatter(prompt.read_text(encoding="utf-8")).get("max_turns"):
        return True
    case = cas / "case.yaml"
    return case.is_file() and bool(_MAX_TURNS_EXECUTION.search(case.read_text(encoding="utf-8") + "\n"))


def _regle_j(racine: Path, plugin: Path) -> list[Anomalie]:
    evals_plugin = racine / "evals" / plugin.name
    if not evals_plugin.is_dir():
        return []
    return [Anomalie("j", f"evals/{plugin.name}/{cas}", (
        f"le cas `{cas}` ne déclare aucun nombre de tours maximal : `claude plugin eval` lui "
        "applique alors son défaut de 10 tours, et une session qui en demande plus finit en "
        "erreur, ce qui rend toute la fumée non concluante. Ajouter `execution: max_turns: <n>` "
        "à son `case.yaml` (ou `max_turns: <n>` au frontmatter de son `prompt.md`), "
        "sur le modèle des cas voisins de sa catégorie."))
        for cas in _dossiers_de_cas(evals_plugin) if not _declare_max_turns(evals_plugin / cas)]


PHRASE_MAX_TURNS = "Un arrêt par `maxTurns` n'est pas un échec"


def _regle_k(racine: Path, plugin: Path) -> list[Anomalie]:
    """Chaque agent fixe ``maxTurns`` ; l'``executant``, en plus, a sa phrase dans ``etapes.md``."""
    anomalies = []
    for agent in sorted(plugin.glob("agents/*.md")):
        cible = _rel(racine, agent)
        valeur = str(lire_frontmatter(agent.read_text(encoding="utf-8")).get("maxTurns", "")).strip()
        if not re.fullmatch(r"[1-9]\d*", valeur):
            anomalies.append(Anomalie("k", cible, (
                "cet agent ne fixe pas `maxTurns` (entier positif) dans son frontmatter : sans lui, "
                "un sous-agent bavard n'a pas de limite de tours. Le fixer.")))
    if not (plugin / "agents" / "executant.md").is_file():
        return anomalies
    etapes = plugin / "skills" / "executer-plan-notion" / "etapes.md"
    if etapes.is_file() and PHRASE_MAX_TURNS not in etapes.read_text(encoding="utf-8"):
        anomalies.append(Anomalie("k", _rel(racine, etapes), (
            f"la règle « {PHRASE_MAX_TURNS} » a disparu : un arrêt par la limite de tours serait "
            "lu comme un échec au lieu d'une sortie partielle reprenable.")))
    return anomalies


PHRASE_PREPARATEUR = "plans-notion:preparateur"
PHRASE_PAS_DE_GENERAL_PURPOSE = "jamais un `general-purpose`"


def _regle_m(racine: Path, plugin: Path) -> list[Anomalie]:
    """Chaque agent fixe ``model`` et ``effort`` ; ``ouverture.md`` nomme le ``preparateur``."""
    anomalies = []
    for agent in sorted(plugin.glob("agents/*.md")):
        champs = lire_frontmatter(agent.read_text(encoding="utf-8"))
        manquants = [c for c in ("model", "effort") if not _texte(champs, c).strip()]
        if manquants:
            anomalies.append(Anomalie("m", _rel(racine, agent), (
                "cet agent ne fixe pas " + " ni ".join(f"`{c}`" for c in manquants)
                + " dans son frontmatter : appelé sans paramètre, il hérite du modèle (et de "
                "l'effort) de la session, Opus ou Sonnet selon le poste. Les fixer.")))
    if (plugin / "agents" / "preparateur.md").is_file():
        ouverture = plugin / "skills" / "executer-plan-notion" / "ouverture.md"
        if ouverture.is_file():
            texte = ouverture.read_text(encoding="utf-8")
            if PHRASE_PREPARATEUR not in texte or PHRASE_PAS_DE_GENERAL_PURPOSE not in texte:
                anomalies.append(Anomalie("m", _rel(racine, ouverture), (
                    f"`ouverture.md` doit nommer `{PHRASE_PREPARATEUR}` et dire « "
                    f"{PHRASE_PAS_DE_GENERAL_PURPOSE} » pour la préparation : sans cette règle, "
                    "un pilote délègue le §2 à un sous-agent écrit à la main, sur le modèle de "
                    "la session.")))
    return anomalies


# Syntaxes qu'un skill n'écrit pas : le connecteur Notion de claude.ai les rend mal.
_SYNTAXES_NOTION_INTERDITES = re.compile(r"\{color=|<(?:details|summary)[\s>/]", re.IGNORECASE)


def _regle_n(racine: Path, plugin: Path) -> list[Anomalie]:
    """Aucun ``skills/**/*.md`` n'écrit ``{color=``, ``<details>`` ni ``<summary>``."""
    anomalies = []
    for fichier in sorted(plugin.glob("skills/**/*.md")):
        cible = _rel(racine, fichier)
        lignes = fichier.read_text(encoding="utf-8").splitlines()
        for numero, ligne in enumerate(lignes, start=1):
            for trouve in _SYNTAXES_NOTION_INTERDITES.finditer(ligne):
                syntaxe = trouve.group(0)
                anomalies.append(Anomalie("n", cible, (
                    f"ligne {numero} : `{syntaxe}` n'est pas rendu par le connecteur Notion "
                    "de claude.ai (texte visible, ou `<toggle>` avec l'avertissement « legacy "
                    "Markdown ») : la couleur s'écrit par l'attribut d'une balise, comme "
                    "`<span color=\"blue\">`, et le repliable est à reprendre (voir "
                    "docs/veille.md, journal du 2026-10-21).")))
    return anomalies


_FICHE_EVALS = "## Fiche — claude plugin eval"


def _lire_compte(texte: str) -> int | None:
    """Un compte de cas écrit en chiffres seuls ; ``None`` pour tout autre texte."""
    return int(texte.strip()) if re.fullmatch(r"\d+", texte.strip()) else None


def _tableau_de_la_fiche(texte: str) -> list[list[str]] | None:
    """Les lignes du premier tableau de la section « Fiche — claude plugin eval ».

    Chaque ligne rend ses cellules découpées, séparateur d'en-tête exclu. ``None``
    si la section n'existe pas ou ne contient aucun tableau.
    """
    lignes = texte.splitlines()
    debut = next((i for i, ligne in enumerate(lignes) if ligne.strip() == _FICHE_EVALS), None)
    if debut is None:
        return None
    tableau: list[list[str]] = []
    for ligne in lignes[debut + 1:]:
        if ligne.startswith("## "):
            break
        if ligne.lstrip().startswith("|"):
            cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
            if set("".join(cellules)) <= set("-: "):
                continue
            tableau.append(cellules)
        elif tableau:
            break
    return tableau or None


def _regle_l(racine: Path, plugin: Path) -> list[Anomalie]:
    if not (racine / "evals" / plugin.name).is_dir():
        return []
    fiche = plugin / "skills" / "_partage" / "outils-connecteurs-et-evals.md"
    if not fiche.is_file():
        return []
    categories, _ = _categories_du_plugin(racine, plugin)
    if categories is None:
        return []
    cible = _rel(racine, fiche)

    tableau = _tableau_de_la_fiche(fiche.read_text(encoding="utf-8"))
    if tableau is None:
        return [Anomalie("l", cible, (
            f"la section « {_FICHE_EVALS[3:]} » ne contient pas de tableau : y écrire le "
            "tableau des comptes de cas (une ligne par catégorie de `evals/categories.json`, "
            "puis « tout le banc »)."))]
    entete = tableau[0]
    colonne = next((i for i, c in enumerate(entete) if c.startswith("Cas au")), None)
    if colonne is None:
        return [Anomalie("l", cible, (
            "le tableau de la fiche n'a pas de colonne dont l'en-tête commence par « Cas au » : "
            "la rétablir, c'est elle que la règle compare à `evals/categories.json`."))]

    anomalies: list[Anomalie] = []
    vues: set[str] = set()
    total: str | None = None
    for cellules in tableau[1:]:
        premiere = cellules[0]
        compte = cellules[colonne] if colonne < len(cellules) else ""
        if re.sub(r"\*", "", premiere).strip() == "tout le banc":
            total = compte
            continue
        noms = re.findall(r"`([^`]+)`", premiere)
        if not noms:
            anomalies.append(Anomalie("l", cible, (
                f"la ligne « {premiere} » ne nomme aucune catégorie entre backticks : écrire "
                "le nom de la catégorie de `evals/categories.json` entre backticks, ou "
                "retirer la ligne.")))
            continue
        nom = noms[0]
        if nom not in categories:
            anomalies.append(Anomalie("l", cible, (
                f"la fiche a une ligne pour la catégorie `{nom}`, qui n'existe pas dans "
                "`evals/categories.json` : corriger le nom, ou retirer la ligne.")))
            continue
        vues.add(nom)
        attendu = len(categories[nom]["cas"])
        lu = _lire_compte(compte)
        if lu is None:
            anomalies.append(Anomalie("l", cible, (
                f"la ligne de `{nom}` n'a pas un compte entier dans la colonne « {entete[colonne]} » "
                f"(« {compte} ») : y écrire le nombre de cas de la catégorie.")))
        elif lu != attendu:
            anomalies.append(Anomalie("l", cible, (
                f"la catégorie `{nom}` compte {lu} cas dans la colonne « {entete[colonne]} » "
                f"de la fiche, et {attendu} dans `evals/categories.json` : corriger la cellule.")))

    for nom in sorted(set(categories) - vues):
        anomalies.append(Anomalie("l", cible, (
            f"la catégorie `{nom}` n'a pas de ligne dans le tableau de la fiche : l'ajouter, "
            "avec son nombre de cas.")))

    distincts = len({c for cat in categories.values() for c in cat["cas"]})
    if total is None:
        anomalies.append(Anomalie("l", cible, (
            "le tableau de la fiche n'a pas de ligne « **tout le banc** » : l'ajouter, avec "
            f"le nombre de cas distincts du plugin ({distincts}).")))
    else:
        lu = _lire_compte(total)
        if lu is None:
            anomalies.append(Anomalie("l", cible, (
                f"la ligne « tout le banc » n'a pas un compte entier (« {total} ») : y écrire "
                f"le nombre de cas distincts du plugin ({distincts}).")))
        elif lu != distincts:
            anomalies.append(Anomalie("l", cible, (
                f"la ligne « tout le banc » donne {lu} cas, et le plugin en compte {distincts} "
                "distincts dans `evals/categories.json` : corriger la cellule.")))
    return anomalies


def _plugins(racine: Path) -> list[Path]:
    """Les dossiers de ``plugins/`` qu'on contrôle (un nom en ``.`` n'en est pas)."""
    plugins_dir = racine / "plugins"
    if not plugins_dir.is_dir():
        return []
    return [p for p in sorted(plugins_dir.iterdir()) if p.is_dir() and not p.name.startswith(".")]


def _soumis_au_budget(racine: Path) -> list[tuple[Path, int]]:
    """Chaque ``SKILL.md`` (seuil des skills) et chaque fichier de ``skills/_partage/`` (seuil partagé)."""
    soumis: list[tuple[Path, int]] = []
    for plugin in _plugins(racine):
        soumis += [(s, PLAFOND_CARACTERES_SKILL) for s in sorted(plugin.glob("skills/*/SKILL.md"))]
        partage = plugin / "skills" / "_partage"
        if partage.is_dir():
            soumis += [(f, PLAFOND_CARACTERES_PARTAGE)
                       for f in sorted(partage.iterdir()) if f.is_file()]
    return soumis


def _regle_q(racine: Path, limites: dict,
             sans_exceptions: bool = False) -> tuple[list[Anomalie], list[tuple[Anomalie, dict]]]:
    """Budget de caractères (règle q) : rend ``(refus, excusées)``.

    Une exception (``budget_caracteres.exceptions``, une par fichier) couvre le fichier
    jusqu'à son plafond ``caracteres``. Elle doit dire ``date``, ``raison`` et ``levee_par`` ;
    une exception incomplète ne couvre rien. Elle est périmée si le fichier tient sous son
    seuil ou n'est plus soumis : la retirer est le geste de l'étape qui la lève.
    ``sans_exceptions`` ignore la table : chaque fichier est jugé au seuil (``--sans-exceptions``).
    """
    exceptions: dict = ({} if sans_exceptions
                        else limites.get("budget_caracteres", {}).get("exceptions", {}))
    refus: list[Anomalie] = []
    excusees: list[tuple[Anomalie, dict]] = []
    vues: set[str] = set()

    for chemin, seuil in _soumis_au_budget(racine):
        cible = _rel(racine, chemin)
        vues.add(cible)
        longueur = len(chemin.read_text(encoding="utf-8"))
        exc = exceptions.get(cible)
        if exc is not None:
            manquants = [c for c in CHAMPS_D_UNE_EXCEPTION_BUDGET if not exc.get(c)]
            if manquants or not isinstance(exc.get("caracteres"), int):
                refus.append(Anomalie("q", cible, (
                    "exception incomplète dans scripts/limites.json (`budget_caracteres`) : il manque "
                    + ", ".join(manquants or ["caracteres (un entier)"]) + ". Une exception dit sa "
                    "date, sa raison et l'étape qui la lève.")))
                exc = None
        if longueur <= seuil:
            if exc is not None:
                refus.append(Anomalie("q", cible, (
                    "exception datée périmée : le fichier tient sous son seuil "
                    f"({_milliers(longueur)} caractères). La retirer de scripts/limites.json "
                    "(`budget_caracteres`).")))
            continue
        if exc is None:
            refus.append(Anomalie("q", cible, (
                f"{_milliers(longueur)} caractères, au-dessus du plafond de {_milliers(seuil)} : "
                "découper le fichier (le détail va dans un autre fichier de `_partage/`). Une "
                "exception datée dans scripts/limites.json (`budget_caracteres`) ne sert que de "
                "passif connu, et son plafond ne peut que baisser.")))
        elif longueur > exc["caracteres"]:
            refus.append(Anomalie("q", cible, (
                f"{_milliers(longueur)} caractères, au-dessus du plafond d'exception de "
                f"{_milliers(exc['caracteres'])} posé dans scripts/limites.json : une exception "
                "ne laisse pas grossir le fichier. Le découper.")))
        else:
            excusees.append((Anomalie("q", cible, (
                f"{_milliers(longueur)} caractères, au-dessus de {_milliers(seuil)} : couvert par "
                f"l'exception datée jusqu'à {_milliers(exc['caracteres'])}.")), exc))

    for cible in sorted(set(exceptions) - vues):
        refus.append(Anomalie("q", cible, (
            "exception datée périmée : ce fichier n'est plus soumis à la règle (absent, ou "
            "hors skills/ et skills/_partage/). La retirer de scripts/limites.json "
            "(`budget_caracteres`).")))
    return refus, excusees


# --------------------------------------------------------------------------
# Fichiers lus en route (règle q, extension)
# --------------------------------------------------------------------------

def _fichiers_lus(racine: Path) -> list[Path]:
    """Les fichiers Markdown de plugin qu'un ``SKILL.md`` désigne comme à lire.

    Un renvoi « 📄 » et une désignation nue en backticks comptent pareil. Dédoublonnés, triés.
    Un renvoi vers un fichier absent n'est pas ici (le garde des renvois,
    ``check_references.py``, le refuse). Un renvoi vers un ``.py`` ou un ``.sh`` n'est pas du
    texte lu en route : il est écarté. Un fichier désigné seulement par un autre fichier que
    ``SKILL.md`` reste hors de cette mesure.
    """
    trouves: set[Path] = set()
    for plugin in _plugins(racine):
        for skill in plugin.glob("skills/*/SKILL.md"):
            for relatif in _RENVOI_LU.findall(skill.read_text(encoding="utf-8")):
                cible = plugin / relatif
                if cible.suffix == ".md" and cible.is_file():
                    trouves.add(cible)
    return sorted(trouves)


def _regle_q_lus(racine: Path, limites: dict,
                 sans_exceptions: bool = False) -> tuple[list[Anomalie], list[tuple[Anomalie, dict]]]:
    """Fichiers lus en route (règle q, extension) : rend ``(refus, excusees)``.

    Même patron que ``_regle_q`` : une exception datée (``taille_fichier_lu.exceptions``, une
    par fichier) couvre le fichier jusqu'à son ``plafond`` en octets ; elle doit dire ``date``,
    ``raison`` et ``levee_par``. Elle est périmée si le fichier tient sous le seuil ou n'est
    plus désigné par un SKILL.md. ``sans_exceptions`` juge chaque fichier au seuil.
    """
    lus = limites.get("taille_fichier_lu", {})
    seuil = lus.get("plafond_octets", PLAFOND_OCTETS_FICHIER_LU)
    exceptions: dict = {} if sans_exceptions else lus.get("exceptions", {})
    refus: list[Anomalie] = []
    excusees: list[tuple[Anomalie, dict]] = []
    vues: set[str] = set()

    for chemin in _fichiers_lus(racine):
        cible = _rel(racine, chemin)
        vues.add(cible)
        octets = len(chemin.read_bytes())
        exc = exceptions.get(cible)
        if exc is not None:
            manquants = [c for c in CHAMPS_D_UNE_EXCEPTION_LU if not exc.get(c)]
            if manquants or not isinstance(exc.get("plafond"), int):
                refus.append(Anomalie("q", cible, (
                    "exception incomplète dans scripts/limites.json (`taille_fichier_lu`) : il manque "
                    + ", ".join(manquants or ["plafond (un entier)"]) + ". Une exception dit sa "
                    "date, sa raison et l'étape qui la lève.")))
                continue  # une seule anomalie par fichier : l'exception incomplète ne couvre rien
        if octets <= seuil:
            if exc is not None:
                refus.append(Anomalie("q", cible, (
                    "exception datée périmée : le fichier tient sous son seuil "
                    f"({_milliers(octets)} octets). La retirer de scripts/limites.json "
                    "(`taille_fichier_lu`).")))
            continue
        if exc is None:
            refus.append(Anomalie("q", cible, (
                f"{_milliers(octets)} octets, au-dessus du plafond de {_milliers(seuil)} : fichier "
                "lu en route par un SKILL.md, payé à chaque passage d'une exécution. Le découper "
                "(la partie lue à chaque passage reste ici, le détail va ailleurs). Une exception "
                "datée dans scripts/limites.json (`taille_fichier_lu`) ne sert que de passif "
                "connu, et son plafond ne peut que baisser.")))
        elif octets > exc["plafond"]:
            refus.append(Anomalie("q", cible, (
                f"{_milliers(octets)} octets, au-dessus du plafond d'exception de "
                f"{_milliers(exc['plafond'])} posé dans scripts/limites.json : une exception ne "
                "laisse pas grossir le fichier. Le découper.")))
        else:
            excusees.append((Anomalie("q", cible, (
                f"{_milliers(octets)} octets, au-dessus de {_milliers(seuil)} : couvert par "
                f"l'exception datée jusqu'à {_milliers(exc['plafond'])}.")), exc))

    for cible in sorted(set(exceptions) - vues):
        refus.append(Anomalie("q", cible, (
            "exception datée périmée : ce fichier n'est plus désigné à lire par un SKILL.md "
            "(absent, ou renvoi retiré). La retirer de scripts/limites.json (`taille_fichier_lu`).")))
    return refus, excusees


# --------------------------------------------------------------------------
# Sommaire des fichiers de référence (règle s)
# --------------------------------------------------------------------------

def _references(racine: Path) -> list[Path]:
    """Les fichiers Markdown sous ``skills/`` de chaque plugin, ``SKILL.md`` écartés."""
    trouves: list[Path] = []
    for plugin in _plugins(racine):
        trouves += [f for f in sorted(plugin.glob("skills/**/*.md"))
                    if f.name != "SKILL.md" and f.is_file()]
    return trouves


def _a_un_sommaire(texte: str) -> bool:
    """Un sommaire dans les ``FENETRE_SOMMAIRE`` premières lignes (la dernière incluse)."""
    return any(_SOMMAIRE.match(ligne.strip())
               for ligne in texte.splitlines()[:FENETRE_SOMMAIRE])


def _regle_s(racine: Path, limites: dict,
             sans_exceptions: bool = False) -> tuple[list[Anomalie], list[tuple[Anomalie, dict]]]:
    """Sommaire des références (règle s) : rend ``(refus, excusees)``.

    Un fichier de référence de plus de ``SEUIL_LIGNES_REFERENCE`` lignes porte un sommaire dans
    ses premières lignes. Une exception datée (``sommaire`` de ``scripts/limites.json``, une par
    fichier) couvre le fichier sans sommaire. Elle est périmée si le fichier tient sous le seuil,
    porte son sommaire, ou n'est plus une référence. ``sans_exceptions`` ignore la table.
    """
    exceptions: dict = ({} if sans_exceptions
                        else limites.get("sommaire", {}).get("exceptions", {}))
    refus: list[Anomalie] = []
    excusees: list[tuple[Anomalie, dict]] = []
    vues: set[str] = set()

    for chemin in _references(racine):
        cible = _rel(racine, chemin)
        vues.add(cible)
        texte = chemin.read_text(encoding="utf-8")
        lignes = len(texte.splitlines())
        exc = exceptions.get(cible)
        if exc is not None:
            manquants = [c for c in CHAMPS_D_UNE_EXCEPTION_SOMMAIRE if not exc.get(c)]
            if manquants:
                refus.append(Anomalie("s", cible, (
                    "exception incomplète dans scripts/limites.json (`sommaire`) : il manque "
                    + ", ".join(manquants) + ". Une exception dit sa date, sa raison et l'étape "
                    "qui la lève.")))
                continue  # une seule anomalie par fichier : l'exception incomplète ne couvre rien
        if lignes <= SEUIL_LIGNES_REFERENCE or _a_un_sommaire(texte):
            if exc is not None:
                refus.append(Anomalie("s", cible, (
                    f"exception datée périmée : le fichier n'a plus besoin d'exception ({lignes} "
                    f"lignes ; ou sommaire dans les {FENETRE_SOMMAIRE} premières lignes). La "
                    "retirer de scripts/limites.json (`sommaire`).")))
            continue
        if exc is None:
            refus.append(Anomalie("s", cible, (
                f"{lignes} lignes, au-dessus de {SEUIL_LIGNES_REFERENCE} sans sommaire dans les "
                f"{FENETRE_SOMMAIRE} premières lignes : ajouter un titre « ## Sommaire » (ou une "
                "ligne « Sommaire : ») en tête. Une exception datée dans scripts/limites.json "
                "(`sommaire`) ne sert que de passif connu.")))
        else:
            excusees.append((Anomalie("s", cible, (
                f"{lignes} lignes, sans sommaire en tête : couvert par l'exception datée.")), exc))

    for cible in sorted(set(exceptions) - vues):
        refus.append(Anomalie("s", cible, (
            "exception datée périmée : ce fichier n'est plus une référence sous skills/ (absent, "
            "ou hors skills/). La retirer de scripts/limites.json (`sommaire`).")))
    return refus, excusees


# --------------------------------------------------------------------------
# Contrôle d'ensemble, exceptions, cliquet, registre
# --------------------------------------------------------------------------

def controler(racine: Path, limites: dict, sans_exceptions: bool = False) -> Resultat:
    resultat = Resultat()
    anomalies: list[Anomalie] = []
    marques = set(limites.get("invariants_en_tete", []))

    plugins = _plugins(racine)
    resultat.plugins = len(plugins)

    for plugin in plugins:
        for skill in sorted(plugin.glob("skills/*/SKILL.md")):
            resultat.skills += 1
            cible = _rel(racine, skill)
            texte = skill.read_text(encoding="utf-8")
            anomalies += _regle_a(cible, lire_frontmatter(texte))
            anomalies += _regle_b(cible, skill, limites)
            anomalies += _regle_o(cible, lire_frontmatter(texte), limites)
            anomalies += _regle_t(cible, lire_frontmatter(texte))
            anomalies += _regle_u(cible, lire_frontmatter(texte), CLES_SKILL, "d'un skill")
            if cible in marques:
                anomalies += _regle_c(cible, texte)
        for agent in sorted(plugin.glob("agents/*.md")):
            resultat.agents += 1
            cible = _rel(racine, agent)
            champs = lire_frontmatter(agent.read_text(encoding="utf-8"))
            anomalies += _regle_a(cible, champs)
            anomalies += _regles_agent(cible, champs)
            anomalies += _regle_p(cible, champs)
            anomalies += _regle_o(cible, champs, limites)
            anomalies += _regle_u(cible, champs, CLES_AGENT, "d'un agent")
        anomalies += _regle_d(racine, plugin)
        anomalies += _regles_e(racine, plugin)
        anomalies += _regle_i(racine, plugin)
        anomalies += _regle_j(racine, plugin)
        anomalies += _regle_k(racine, plugin)
        anomalies += _regle_l(racine, plugin)
        anomalies += _regle_m(racine, plugin)
        anomalies += _regle_n(racine, plugin)
    anomalies += _regle_h(racine)

    exceptions = [] if sans_exceptions else list(limites.get("exceptions", []))
    utilisees: set[int] = set()
    for anomalie in anomalies:
        excuse = next(
            (k for k, exc in enumerate(exceptions)
             if exc.get("regle") == anomalie.regle and exc.get("cible") == anomalie.cible
             and all(exc.get(c) for c in CHAMPS_D_UNE_EXCEPTION)), None)
        if excuse is None:
            resultat.refus.append(anomalie)
        else:
            utilisees.add(excuse)
            resultat.excusees.append((anomalie, exceptions[excuse]))

    for k, exc in enumerate(exceptions):
        manquants = [c for c in CHAMPS_D_UNE_EXCEPTION if not exc.get(c)]
        cible = str(exc.get("cible", "?"))
        if manquants:
            resultat.refus.append(Anomalie("exception", cible, (
                "exception incomplète dans limites.json, il manque : " + ", ".join(manquants)
                + ". Une exception dit sa date, sa raison et l'étape qui la lève.")))
        elif k not in utilisees:
            resultat.refus.append(Anomalie("exception", cible, (
                f"exception ({exc['regle']}) périmée : plus aucun défaut ne lui correspond. "
                "La retirer de scripts/limites.json.")))
    budget_refus, budget_excusees = _regle_q(racine, limites, sans_exceptions)
    resultat.refus += budget_refus
    resultat.excusees += budget_excusees
    lus_refus, lus_excusees = _regle_q_lus(racine, limites, sans_exceptions)
    resultat.refus += lus_refus
    resultat.excusees += lus_excusees
    sommaire_refus, sommaire_excusees = _regle_s(racine, limites, sans_exceptions)
    resultat.refus += sommaire_refus
    resultat.excusees += sommaire_excusees
    return resultat


def verifier_cliquet(limites: dict, limites_base: dict | None) -> list[Anomalie]:
    """Les plafonds de ``limites.json`` ne peuvent que baisser par rapport à la base."""
    if limites_base is None:
        return []
    anomalies: list[Anomalie] = []
    for fichier, ancien in limites_base.get("longueur_description", {}).items():
        nouveau = limites.get("longueur_description", {}).get(fichier)
        if nouveau is None:
            anomalies.append(Anomalie("o", fichier, (
                "le plafond de description de ce fichier a disparu de limites.json : retirer un "
                "plafond revient à le relever à l'infini. Le remettre.")))
            continue
        if nouveau.get("caracteres", math.inf) > ancien.get("caracteres", math.inf):
            anomalies.append(Anomalie("o", fichier, (
                f"plafond de description relevé de {ancien.get('caracteres')} à "
                f"{nouveau.get('caracteres')} caractères dans limites.json : un plafond ne peut "
                "que baisser. Raccourcir la description au lieu de relever le plafond.")))
    for fichier, ancien in limites_base.get("taille_skill_md", {}).items():
        nouveau = limites.get("taille_skill_md", {}).get(fichier)
        if nouveau is None:
            anomalies.append(Anomalie("b", fichier, (
                "le plafond de ce fichier a disparu de limites.json : retirer un plafond "
                "revient à le relever à l'infini. Le remettre.")))
            continue
        for unite in ("lignes", "octets"):
            if nouveau.get(unite, math.inf) > ancien.get(unite, math.inf):
                anomalies.append(Anomalie("b", fichier, (
                    f"plafond de {unite} relevé de {ancien.get(unite)} à {nouveau.get(unite)} "
                    "dans limites.json : un plafond ne peut que baisser. Réduire le fichier "
                    "au lieu de relever le plafond.")))
    # Table de la règle (q) : absente de la base, elle entre avec cette PR (intérim, comme
    # limites.json absent). Présente en base, elle ne fait que se vider : une exception
    # nouvelle, ou un plafond qui monte, est refusé ; un retrait est le but, il passe.
    budget_base = limites_base.get("budget_caracteres")
    if budget_base is not None:
        # Retirer la clé entière relèverait la table à l'infini : sans cette garde, une PR la
        # retire, la suivante la réintroduit avec une exception neuve (la base n'a plus la clé,
        # donc l'intérim la laisse passer). Vider `exceptions` à `{}` reste le geste permis.
        if "budget_caracteres" not in limites:
            anomalies.append(Anomalie("q", "scripts/limites.json", (
                "la clé `budget_caracteres` a disparu de scripts/limites.json alors que la base "
                "la porte : retirer la table revient à l'effacer sans la vider. La remettre, avec "
                "`exceptions` à `{}` si elle est vide.")))
        anciennes = budget_base.get("exceptions", {})
        nouvelles = limites.get("budget_caracteres", {}).get("exceptions", {})
        for fichier, nouvelle in nouvelles.items():
            if fichier not in anciennes:
                anomalies.append(Anomalie("q", fichier, (
                    "exception nouvelle dans scripts/limites.json (`budget_caracteres`) : depuis "
                    "la base, cette table ne fait que se vider. Découper le fichier au lieu de "
                    "l'exempter.")))
            elif nouvelle.get("caracteres", math.inf) > anciennes[fichier].get("caracteres", math.inf):
                anomalies.append(Anomalie("q", fichier, (
                    f"plafond d'exception relevé de {anciennes[fichier].get('caracteres')} à "
                    f"{nouvelle.get('caracteres')} caractères dans limites.json : un plafond ne peut "
                    "que baisser. Découper le fichier au lieu de relever le plafond.")))
    # Fichiers lus en route (règle q, extension) : même patron que budget_caracteres. Le plafond
    # par défaut et le plafond de chaque exception ne montent pas ; une exception neuve ne
    # s'ajoute pas une fois la clé en base ; la clé ne disparaît pas. Absente de la base, elle
    # entre avec cette PR (intérim).
    lus_base = limites_base.get("taille_fichier_lu")
    if lus_base is not None:
        lus = limites.get("taille_fichier_lu")
        if lus is None:
            anomalies.append(Anomalie("q", "scripts/limites.json", (
                "la clé `taille_fichier_lu` a disparu de scripts/limites.json alors que la base "
                "la porte : retirer la table revient à l'effacer sans la vider. La remettre, avec "
                "`exceptions` à `{}` si elle est vide.")))
        else:
            if lus.get("plafond_octets", math.inf) > lus_base.get("plafond_octets", math.inf):
                anomalies.append(Anomalie("q", "scripts/limites.json", (
                    f"plafond des fichiers lus relevé de {lus_base.get('plafond_octets')} à "
                    f"{lus.get('plafond_octets')} octets dans limites.json : un plafond ne peut que "
                    "baisser. Découper le fichier au lieu de relever le plafond.")))
            anciennes = lus_base.get("exceptions", {})
            for fichier, nouvelle in lus.get("exceptions", {}).items():
                if fichier not in anciennes:
                    anomalies.append(Anomalie("q", fichier, (
                        "exception nouvelle dans scripts/limites.json (`taille_fichier_lu`) : depuis "
                        "la base, cette table ne fait que se vider. Découper le fichier au lieu de "
                        "l'exempter.")))
                elif nouvelle.get("plafond", math.inf) > anciennes[fichier].get("plafond", math.inf):
                    anomalies.append(Anomalie("q", fichier, (
                        f"plafond d'exception relevé de {anciennes[fichier].get('plafond')} à "
                        f"{nouvelle.get('plafond')} octets dans limites.json : un plafond ne peut "
                        "que baisser. Découper le fichier au lieu de relever le plafond.")))
    # Table de la règle (s), même patron que budget_caracteres : absente de la base, elle entre
    # avec cette PR ; présente, elle ne fait que se vider (une exception neuve est refusée).
    sommaire_base = limites_base.get("sommaire")
    if sommaire_base is not None:
        sommaire = limites.get("sommaire")
        if sommaire is None:
            anomalies.append(Anomalie("s", "scripts/limites.json", (
                "la clé `sommaire` a disparu de scripts/limites.json alors que la base la porte : "
                "retirer la table revient à l'effacer sans la vider. La remettre, avec "
                "`exceptions` à `{}` si elle est vide.")))
        else:
            anciennes = sommaire_base.get("exceptions", {})
            for fichier in sommaire.get("exceptions", {}):
                if fichier not in anciennes:
                    anomalies.append(Anomalie("s", fichier, (
                        "exception nouvelle dans scripts/limites.json (`sommaire`) : depuis la base, "
                        "cette table ne fait que se vider. Ajouter le sommaire au fichier au lieu "
                        "de l'exempter.")))
    ancien = limites_base.get("veille_jours_max")
    nouveau = limites.get("veille_jours_max")
    if ancien is not None and (nouveau is None or nouveau > ancien):
        anomalies.append(Anomalie("veille", "scripts/limites.json", (
            f"le seuil `veille_jours_max` passe de {ancien} à {nouveau} : il ne peut que baisser.")))
    return anomalies


def lire_limites_base(racine: Path, base: str) -> dict | None:
    """``scripts/limites.json`` tel que la base l'a ; ``None`` s'il n'y existait pas."""
    connu = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], cwd=racine,
                           capture_output=True, text=True)
    if connu.returncode != 0:
        raise BaseIndisponible(f"la base `{base}` est introuvable dans ce clone "
                               "(faire `git fetch origin main`, ou passer --base / BASE_REF)")
    lu = subprocess.run(["git", "show", f"{base}:scripts/limites.json"], cwd=racine,
                        capture_output=True, text=True)
    if lu.returncode != 0:
        return None
    try:
        return json.loads(lu.stdout)
    except json.JSONDecodeError as erreur:
        raise BaseIndisponible(f"limites.json de `{base}` est illisible ({erreur})") from erreur


_STATUTS = ("en place", "réglage", "prévu", "manquant")


def _jeton_verifiable(jeton: str) -> bool:
    return "#" in jeton or "/" in jeton or jeton.endswith((".py", ".sh", ".yml", ".yaml", ".json", ".md"))


def _garde_existe(racine: Path, jeton: str) -> tuple[bool, str]:
    if "#" in jeton:
        fichier, job = jeton.split("#", 1)
        chemin = racine / (fichier if "/" in fichier else f".github/workflows/{fichier}")
        if not chemin.is_file():
            return False, f"`{jeton}` : le workflow {chemin.relative_to(racine).as_posix()} n'existe pas"
        if not re.search(rf"^  {re.escape(job)}:\s*$", chemin.read_text(encoding="utf-8"), re.MULTILINE):
            return False, f"`{jeton}` : aucun job `{job}` dans {chemin.name}"
        return True, ""
    if "/" in jeton:
        chemin = racine / jeton
    elif jeton.endswith((".py", ".sh")):
        chemin = racine / "scripts" / jeton
    elif jeton.endswith((".yml", ".yaml")):
        chemin = racine / ".github" / "workflows" / jeton
    else:
        chemin = racine / jeton
    if not chemin.exists():
        return False, f"`{jeton}` n'existe pas"
    return True, ""


def verifier_registre(racine: Path) -> list[Anomalie]:
    """Chaque garde que le registre dit « en place » existe ; les autres disent leur statut."""
    registre = racine / "docs" / "garde-fous.md"
    cible = "docs/garde-fous.md"
    if not registre.is_file():
        return [Anomalie("registre", cible, "le registre des garde-fous est absent : le créer.")]

    anomalies: list[Anomalie] = []
    lignes = 0
    for numero, ligne in enumerate(registre.read_text(encoding="utf-8").splitlines(), start=1):
        if not ligne.lstrip().startswith("|"):
            continue
        cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
        if set("".join(cellules)) <= set("-: ") or cellules[0].lower().startswith("règle"):
            continue
        lignes += 1
        if len(cellules) != 6:
            anomalies.append(Anomalie("registre", f"{cible}:{numero}", (
                f"{len(cellules)} colonnes au lieu de 6 (Règle, Ce qu'elle protège, Origine, "
                "Garde, Où il tourne, Statut).")))
            continue
        nom, garde, statut = cellules[0], cellules[3], cellules[5].lower()
        lieu = f"{cible}:{numero}"
        if not statut.startswith(_STATUTS):
            anomalies.append(Anomalie("registre", lieu, (
                f"« {nom} » : statut « {cellules[5]} » inconnu. Attendu : "
                + ", ".join(_STATUTS) + " (« prévu — étape X »).")))
        elif statut.startswith("prévu") and "étape" not in statut:
            anomalies.append(Anomalie("registre", lieu, (
                f"« {nom} » : un garde prévu dit son étape (« prévu — étape B5 »).")))
        elif statut.startswith("en place"):
            jetons = [j for j in re.findall(r"`([^`]+)`", garde) if _jeton_verifiable(j)]
            if not jetons:
                anomalies.append(Anomalie("registre", lieu, (
                    f"« {nom} » est « en place » mais cite aucun garde vérifiable (script, "
                    "`ci.yml#job`, cas d'éval) : citer le garde en code, ou changer le statut.")))
            for jeton in jetons:
                existe, raison = _garde_existe(racine, jeton)
                if not existe:
                    anomalies.append(Anomalie("registre", lieu, f"« {nom} » cite un garde inexistant : {raison}."))
    if lignes == 0:
        anomalies.append(Anomalie("registre", cible, "aucune ligne de règle dans le registre : un registre vide ne protège rien."))
    return anomalies


# --------------------------------------------------------------------------
# Programme
# --------------------------------------------------------------------------

def _afficher_exceptions(resultat: Resultat) -> None:
    for anomalie, exc in resultat.excusees:
        print(f"EXCEPTION ({anomalie.regle}) {anomalie.cible} — depuis {exc['date']} — "
              f"{exc['raison']} — levée par : {exc['levee_par']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--racine", type=Path, default=REPO_ROOT)
    parser.add_argument("--limites", type=Path, default=None,
                        help="fichier de plafonds et d'exceptions (défaut : "
                             "<racine>/scripts/limites.json)")
    parser.add_argument("--base", default=os.environ.get("BASE_REF", "origin/main"),
                        help="référence git dont on lit limites.json pour le cliquet "
                             "(défaut : $BASE_REF, sinon origin/main)")
    parser.add_argument("--sans-base", action="store_true",
                        help="sauter le cliquet (aucune base disponible)")
    parser.add_argument("--sans-exceptions", action="store_true",
                        help="ignorer les exceptions datées : montre l'état réel")
    args = parser.parse_args(argv)

    chemin_limites = args.limites or args.racine / "scripts" / "limites.json"
    try:
        limites = json.loads(chemin_limites.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as erreur:
        print(f"check_skills : {chemin_limites} illisible ({erreur}).", file=sys.stderr)
        return 2

    resultat = controler(args.racine, limites, sans_exceptions=args.sans_exceptions)
    resultat.refus += verifier_registre(args.racine)
    if not args.sans_base:
        try:
            resultat.refus += verifier_cliquet(limites, lire_limites_base(args.racine, args.base))
        except BaseIndisponible as panne:
            print(f"check_skills : cliquet impossible — {panne}.", file=sys.stderr)
            return 2

    _afficher_exceptions(resultat)
    if resultat.refus:
        for a in resultat.refus:
            print(f"({a.regle}) {a.cible} — {a.message}", file=sys.stderr)
        print(f"check_skills : {len(resultat.refus)} règle(s) violée(s).", file=sys.stderr)
        return 1
    print(f"check_skills : {resultat.plugins} plugin(s), {resultat.skills} skill(s), "
          f"{resultat.agents} agent(s) contrôlés ; {len(resultat.excusees)} exception(s) datée(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
