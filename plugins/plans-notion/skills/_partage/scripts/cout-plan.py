#!/usr/bin/env python3
"""Coût réel d'un plan Notion : les sessions qui le citent, leurs tokens, leurs dollars.

Usage : cout-plan.py (--page <identifiant Notion> | --sessions <id>[,<id>...])
        [--par-role | --json] [--projets <dossier>] [--grille <json>]

1. Les sessions du plan : les journaux ``<projets>/**/*.jsonl`` qui écrivent la
   page, tirets facultatifs. Une écriture vise la page si son ``page_id`` la désigne :
   l'outil du connecteur Notion (``notion-update-page``, ``notion-create-comment``),
   ou ``composio execute NOTION_UPDATE_PAGE[_MARKDOWN]`` par Bash, le ``page_id``
   étant lu dans la commande ou dans le fichier d'arguments (``-d @fichier``) créé
   plus tôt dans la même session. Une session qui ne fait que lire la page (fetch,
   recherche, ``NOTION_GET_PAGE_MARKDOWN``), qui ne cite la page que dans le texte
   d'une autre écriture, ou qui la nomme dans le brief d'un sous-agent, n'est pas
   comptée. Un journal de sous-agent (``<session>/subagents/*.jsonl``) compte pour
   sa session. Une mention dans un résultat d'outil ne compte pas. ``--sessions``
   prend la liste donnée à la place de cette recherche (le harnais de rejeu mesure
   ainsi ses propres sessions, sans page).
2. Les tokens : ``ccusage session --json``, sous-agents compris, filtré sur ces
   sessions. Le ``cost`` de ccusage n'est pas repris : les dollars se recalculent.
3. Les dollars : les tokens de chaque modèle multipliés par ``grille-tarifs.json``.
   Les écritures de cache se chiffrent à la part 1 h mesurée par modèle dans les
   journaux des sessions retenues (``ventilation_des_ecritures``). Un modèle sans
   ventilation dans les journaux reste au tarif 5 min, et sa ligne le dit.
   Un modèle absent de la grille est listé à part, « non chiffré », et exclu du
   total : jamais un zéro silencieux.
4. Par rôle (``--par-role``, ``--json``) : les tokens sont lus message par message
   dans les journaux (ccusage ne sépare pas les sous-agents), un message compté une
   fois par ``message.id``, toutes sessions confondues. Rôles : ``pilote-conception``
   (transcript principal servi en Opus), ``pilote-execution`` (principal en Sonnet),
   ``relecteur``, ``preparateur``, ``executant-haiku`` et ``executant-sonnet``
   (l'``executant`` coupé selon le modèle servi), ``autres``. Le rôle d'un sous-agent
   vient de son ``agentType`` (fichier ``.meta.json`` à côté de son journal). Le total
   est la somme des rôles ; le total de ccusage, sans rôles, sert de référence et
   l'écart est dit.

Limites du repérage (étape 1 du plan « cascade-cout-par-plan ») : un fichier
d'arguments dont le nom est construit par une variable n'est relié à sa page que
s'il existe encore sur le disque au moment de la mesure, qu'il est absolu, et
qu'il n'a pas été réécrit plus de 10 minutes après la ligne du journal (sinon une
autre session l'a modifié après l'appel, et il ne dit plus sa page) ; un ``page_id`` calculé
(variable, concaténation) n'est pas lu ; une substitution de commande ``$(…)``
qui porte le ``page_id`` n'est pas suivie.

Codes de sortie : 0 rendu ; 1 aucune session n'écrit la page (ou aucune session
donnée), ou aucune n'a de tokens chez ccusage ; 2 ccusage, la grille ou le dossier
de journaux indisponible (message sur stderr, pas de trace Python).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

CCUSAGE_VERSION = "20.0.30"
# Marge entre l'horodatage d'une ligne de journal et la date de modification d'un fichier
# d'arguments relu sur le disque : une commande Bash qui écrit ce fichier pendant son appel
# le modifie après la ligne. 10 minutes au plus ; au-delà, le fichier a été réécrit après l'appel.
MARGE_DISQUE_SECONDES = 600
GRILLE_PAR_DEFAUT = Path(__file__).resolve().parent / "grille-tarifs.json"
PROJETS_PAR_DEFAUT = Path.home() / ".claude" / "projects"

# ccusage ne sépare pas l'écriture de cache 5 min de celle de 1 h (sortie de
# `ccusage session --json`, vérifiée le 2026-10-12). Les journaux, eux, la
# ventilent (champ `cache_creation` de chaque message assistant). Mesuré le
# 2026-10-12 sur les journaux des 30 derniers jours : les sessions pilotes
# écrivent 100 % en 1 h, les sous-agents 100 % en 5 min, quel que soit le
# modèle. D'où une part 1 h mesurée par modèle sur les sessions retenues, et
# appliquée aux écritures de ccusage (les tokens restent ceux de ccusage).
TARIF_5_MIN = "ecriture_cache_5m"
TARIF_1_H = "ecriture_cache_1h"

# (champ de modelBreakdowns dans ccusage, champ de prix dans la grille, libellé d'affichage)
# Les écritures de cache ont un champ de tokens, mais pas de prix propre : leur
# prix se mélange selon la part 1 h (voir prix_ecriture).
COLONNES = [
    ("inputTokens", "entree", "entrée"),
    ("outputTokens", "sortie", "sortie"),
    ("cacheReadTokens", "lecture_cache", "lecture cache"),
    ("cacheCreationTokens", "ecriture_cache", "écriture cache"),
]
CHAMPS_PRIX = ["entree", "sortie", "lecture_cache", TARIF_5_MIN, TARIF_1_H]

# Les rôles d'un plan, dans l'ordre de leur affichage (voir ventilation_par_role).
ROLES = ["pilote-conception", "pilote-execution", "relecteur",
         "executant-haiku", "executant-sonnet", "preparateur", "autres"]

ID_NOTION = re.compile(r"^[0-9a-f]{32}$")

# Les écritures qui comptent : le connecteur Notion (nom de l'outil qui finit ainsi,
# cible dans ``page_id``), et ``composio execute NOTION_UPDATE_PAGE[_MARKDOWN]`` par Bash.
ECRITURES_MCP = ("notion-update-page", "notion-create-comment")
ECRITURE_COMPOSIO = re.compile(r"composio\s+execute\s+NOTION_UPDATE_PAGE(?:_MARKDOWN)?\b")
# Un journal ne peut porter une écriture que s'il a un de ces indices : seules ces lignes sont lues.
INDICE_ECRITURE = re.compile(r"NOTION_UPDATE_PAGE|notion-update-page|notion-create-comment|composio|page_id")
# La clé ``page_id`` et sa valeur (JSON, Python ou shell) : un identifiant, ou une URL qui le porte.
PAGE_ID_CLE = re.compile(r"page_id[\"']?\s*:\s*[\"']?([^\"'\s,}\]]+)")
# Un identifiant Notion dans une valeur : 32 hexadécimaux, ou la forme à tirets.
ID_DANS_VALEUR = re.compile(
    r"(?<![0-9a-fA-F])(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})(?![0-9a-fA-F])")
FICHIER_JSON = re.compile(r"[\w.$~{}/-]+\.json\b")
# Un fichier d'arguments passé à Composio : ``-d @fichier`` ou ``-d @"$S/fichier"``.
FICHIER_ARGS = re.compile(r"@[\"']?([\w.$~{}/-]+\.json)\b")
# Un heredoc ouvert : ``<<'E'``, ``<<E``, ``<<-E``.
HEREDOC = re.compile(r"<<-?\s*[\"']?([A-Za-z_]\w*)[\"']?")


def erreur(message: str, code: int) -> None:
    print(message, file=sys.stderr)
    sys.exit(code)


def identifiant(valeur: str) -> str:
    nu = valeur.replace("-", "").lower()
    if not ID_NOTION.match(nu):
        raise argparse.ArgumentTypeError(
            f"« {valeur} » n'est pas un identifiant Notion (32 caractères hexadécimaux, "
            "tirets facultatifs)")
    return nu


def liste_de_sessions(valeur: str) -> list[str]:
    ids = [s.strip() for s in valeur.split(",") if s.strip()]
    if not ids:
        raise argparse.ArgumentTypeError("--sessions : au moins un identifiant de session")
    return ids


def page_nu_de(valeur: object) -> str | None:
    """L'identifiant de page d'une valeur, normalisé (32 hexadécimaux, sans tirets), ou None.

    Une URL (``https://…/Titre-<identifiant>?v=…``) donne l'identifiant placé avant son
    ``?`` ou son ``#`` : le dernier de cette partie, car un titre peut le précéder.
    """
    if not isinstance(valeur, str):
        return None
    partie = re.split(r"[?#]", valeur, maxsplit=1)[0]
    trouves = ID_DANS_VALEUR.findall(partie)
    if not trouves:
        return None
    nu = trouves[-1].replace("-", "").lower()
    return nu if ID_NOTION.match(nu) else None


def pages_ecrites_dans(texte: str) -> list[tuple[int, str]]:
    """Les ``page_id`` d'un texte (commande, contenu de fichier), avec leur position.

    Seule la valeur de la clé ``page_id`` compte : un identifiant cité dans un
    markdown, ou dans le texte d'un autre champ, ne désigne pas la cible.
    """
    trouvees = []
    for m in PAGE_ID_CLE.finditer(texte):
        nu = page_nu_de(m.group(1))
        if nu:
            trouvees.append((m.start(), nu))
    return trouvees


def fichiers_crees(texte: str) -> dict[str, str]:
    """Les fichiers ``.json`` qu'un texte crée avec un ``page_id``, nom -> page.

    Un fichier reçoit le ``page_id`` écrit le plus près de son nom dans le texte.
    Une référence (``@fichier``, lue par Composio) ne crée rien.
    """
    pages = pages_ecrites_dans(texte)
    crees: dict[str, str] = {}
    if not pages:
        return crees
    for m in FICHIER_JSON.finditer(texte):
        avant = texte[max(0, m.start() - 2):m.start()]
        if re.search(r"@[\"']?$", avant):
            continue
        proche = min(pages, key=lambda p: abs(p[0] - m.start()))
        crees[m.group(0).split("/")[-1]] = proche[1]
    return crees


def fin_du_heredoc(texte: str, debut: int, delimiteur: str) -> int:
    """La position du saut de ligne qui clôt la ligne ``delimiteur`` d'un heredoc, ou la fin du texte."""
    i = debut
    while i < len(texte):
        fin_ligne = texte.find("\n", i)
        if fin_ligne == -1:
            return len(texte)
        if texte[i:fin_ligne].strip() == delimiteur:
            return fin_ligne
        i = fin_ligne + 1
    return len(texte)


def decoupe_commande(texte: str) -> list[str]:
    """Les appels d'une commande Bash, coupés sur ``;``, ``&&``, ``||`` et les sauts de ligne.

    Les séparateurs qui sont dans des guillemets ne coupent pas (un ``;`` dans un
    markdown). Un ``|`` reste dans son appel. Le corps d'un heredoc (``<<'E'`` …
    ``E``) reste dans l'appel qui l'ouvre : c'est là que vit le JSON de ``-d -``.
    Un commentaire (``#`` en début de mot, hors guillemets) va jusqu'à la fin de sa
    ligne : son texte sort de l'appel, et ses guillemets ne comptent pas (une
    apostrophe dans « # lecture d'abord » n'ouvre aucune chaîne). Une here-string
    (``<<<``) n'ouvre pas de heredoc.
    """
    appels: list[str] = []
    debut = 0
    attente: list[str] = []  # délimiteurs des heredocs ouverts sur la ligne en cours
    guillemet: str | None = None
    utile = list(texte)  # le texte, où chaque commentaire est remplacé par des espaces
    i = 0
    while i < len(texte):
        c = texte[i]
        if guillemet:
            if c == guillemet:
                guillemet = None
            elif c == "\\" and guillemet == '"':
                i += 1
        elif c in "'\"":
            guillemet = c
        elif c == "\\":
            i += 1
        elif c == "#" and (i == 0 or texte[i - 1] in " \t\n;&|("):
            fin = texte.find("\n", i)
            fin = len(texte) if fin == -1 else fin
            utile[i:fin] = " " * (fin - i)
            i = fin
            continue
        elif texte.startswith("<<<", i):
            i += 3
            continue
        elif c == "<" and (m := HEREDOC.match(texte, i)):
            attente.append(m.group(1))
            i = m.end()
            continue
        elif texte.startswith("&&", i) or texte.startswith("||", i):
            appels.append("".join(utile[debut:i]))
            i += 2
            debut = i
            continue
        elif c == ";" or (c == "\n" and not attente):
            appels.append("".join(utile[debut:i]))
            debut = i + 1
        elif c == "\n":
            # le corps de chaque heredoc ouvert sur cette ligne fait partie de l'appel
            i += 1
            for delimiteur in attente:
                i = fin_du_heredoc(texte, i, delimiteur)
            attente = []
            continue
        i += 1
    appels.append("".join(utile[debut:]))
    return appels


def horodatage_de(valeur: object) -> float | None:
    """L'instant (secondes depuis l'epoch) d'un ``timestamp`` de journal (ISO 8601, suffixe « Z »), ou None."""
    if not isinstance(valeur, str):
        return None
    try:
        return datetime.fromisoformat(valeur.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def fichier_cible(chemin: str, fichiers: dict[str, str], horodatage: float | None = None) -> str | None:
    """Le page_id d'un fichier d'arguments : celui que le journal lui a donné, sinon celui du disque.

    Un nom construit par une variable (``args-{nom}.json``) n'est pas relié par le
    journal. Le disque n'est alors lu que si le fichier peut dire ce que l'appel a
    visé : chemin absolu (un chemin relatif dépend du dossier où l'on mesure, pas de
    celui de la session, donc il n'est pas lu), horodatage de la ligne connu, et date
    de modification qui ne dépasse pas cet horodatage de plus de
    ``MARGE_DISQUE_SECONDES`` (une commande peut écrire son fichier pendant son appel).
    Un fichier réécrit plus tard, par une autre session, ne dit plus la page de
    l'appel : il est ignoré, et l'appel ne compte pour aucune page.
    """
    nom = chemin.split("/")[-1]
    if nom in fichiers:
        return fichiers[nom]
    if horodatage is None:
        return None
    reel = os.path.expanduser(os.path.expandvars(chemin))
    if not os.path.isabs(reel):
        return None
    try:
        if Path(reel).stat().st_mtime > horodatage + MARGE_DISQUE_SECONDES:
            return None
        objet = json.loads(Path(reel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return page_nu_de(objet.get("page_id")) if isinstance(objet, dict) else None


def vise_la_page(nom: str, entree: dict, page_nu: str, fichiers: dict[str, str],
                 horodatage: float | None = None) -> bool:
    """Vrai si cet appel d'outil écrit dans la page ``page_nu``.

    ``fichiers`` (nom de fichier -> ``page_id``) garde les fichiers d'arguments
    créés plus tôt dans le journal. Un appel qui en crée ou en réécrit met cette
    table à jour avant qu'un appel plus loin ne la lise. ``horodatage`` est celui
    de la ligne du journal (voir ``fichier_cible``).
    """
    if nom == "Write":
        contenu = str(entree.get("content", ""))
        chemin = str(entree.get("file_path", ""))
        # Un script qui écrit des fichiers d'arguments porte leurs page_id dans son texte.
        fichiers.update(fichiers_crees(contenu))
        if chemin.endswith(".json"):
            nom_fichier = chemin.split("/")[-1]
            premiere = pages_ecrites_dans(contenu)
            if premiere:
                fichiers[nom_fichier] = premiere[0][1]
            else:
                fichiers.pop(nom_fichier, None)
        return False
    if nom == "Bash":
        commande = str(entree.get("command", ""))
        fichiers.update(fichiers_crees(commande))
        for appel in decoupe_commande(commande):
            if not ECRITURE_COMPOSIO.search(appel):
                continue
            cibles = {nu for _, nu in pages_ecrites_dans(appel)}
            for m in FICHIER_ARGS.finditer(appel):
                cible = fichier_cible(m.group(1), fichiers, horodatage)
                if cible:
                    cibles.add(cible)
            if page_nu in cibles:
                return True
        return False
    if nom.endswith(ECRITURES_MCP):
        return page_nu_de(entree.get("page_id")) == page_nu
    if "composio" in nom.lower():
        texte = json.dumps(entree, ensure_ascii=False)
        if "NOTION_UPDATE_PAGE" in texte:
            return page_nu in {nu for _, nu in pages_ecrites_dans(texte)}
    return False


def cite_dans_un_appel(ligne: str, page_nu: str, fichiers: dict[str, str]) -> bool:
    """Vrai si une ligne de journal contient un appel d'outil qui écrit la page ``page_nu``."""
    try:
        objet = json.loads(ligne)
    except ValueError:
        return False
    if not isinstance(objet, dict):
        return False
    contenu = (objet.get("message") or {}).get("content")
    if not isinstance(contenu, list):
        return False
    horodatage = horodatage_de(objet.get("timestamp"))
    for morceau in contenu:
        if not (isinstance(morceau, dict) and morceau.get("type") == "tool_use"):
            continue
        entree = morceau.get("input")
        if not isinstance(entree, dict):
            entree = {}
        if vise_la_page(str(morceau.get("name", "")), entree, page_nu, fichiers, horodatage):
            return True
    return False


def session_du_journal(chemin: Path) -> str:
    if chemin.parent.name == "subagents":
        return chemin.parent.parent.name
    return chemin.stem


def sessions_qui_ecrivent(projets: Path, page_nu: str) -> set[str]:
    """Les sessions dont un journal écrit la page ``page_nu`` (identifiant normalisé)."""
    trouvees: set[str] = set()
    for chemin in sorted(projets.rglob("*.jsonl")):
        fichiers: dict[str, str] = {}
        with chemin.open(encoding="utf-8", errors="replace") as h:
            for ligne in h:
                if '"tool_use"' not in ligne:
                    continue
                if "page_id" not in ligne and not INDICE_ECRITURE.search(ligne):
                    continue
                if cite_dans_un_appel(ligne, page_nu, fichiers):
                    trouvees.add(session_du_journal(chemin))
                    break
    return trouvees


def ventilation_des_ecritures(projets: Path, sessions: set[str]) -> dict[str, dict[str, int]]:
    """Par modèle, les écritures de cache 5 min (« 5m ») et 1 h (« 1h ») des journaux des ``sessions``.

    Un message écrit plusieurs fois dans un journal (une ligne par bloc de
    contenu) compte une fois, par ``message.id`` : même règle que le barème.
    Un modèle n'apparaît que si un de ses messages porte un des deux champs.
    """
    vus: set[tuple[str, str]] = set()
    sommes: dict[str, dict[str, int]] = {}
    for chemin in sorted(projets.rglob("*.jsonl")):
        session = session_du_journal(chemin)
        if session not in sessions:
            continue
        with chemin.open(encoding="utf-8", errors="replace") as h:
            for ligne in h:
                if "cache_creation" not in ligne:
                    continue
                try:
                    objet = json.loads(ligne)
                except ValueError:
                    continue
                message = objet.get("message") if isinstance(objet, dict) else None
                if not isinstance(message, dict):
                    continue
                usage = message.get("usage")
                cache = usage.get("cache_creation") if isinstance(usage, dict) else None
                modele = message.get("model")
                if not isinstance(cache, dict) or not isinstance(modele, str):
                    continue
                cinq = cache.get("ephemeral_5m_input_tokens")
                heure = cache.get("ephemeral_1h_input_tokens")
                if cinq is None and heure is None:
                    continue
                ident = message.get("id")
                if ident is not None:
                    if (session, ident) in vus:
                        continue
                    vus.add((session, ident))
                t = sommes.setdefault(modele, {"5m": 0, "1h": 0})
                t["5m"] += int(cinq or 0)
                t["1h"] += int(heure or 0)
    return sommes


def part_une_heure(ventilation: dict[str, int] | None) -> float | None:
    """La part 1 h des écritures d'un modèle, ou None si les journaux ne la donnent pas."""
    if not ventilation:
        return None
    total = ventilation["5m"] + ventilation["1h"]
    if total <= 0:
        return None
    return ventilation["1h"] / total


def prix_ecriture(tarifs_modele: dict[str, float], part: float | None) -> float:
    """Le prix du million d'écritures de cache : le mélange des deux tarifs selon la part 1 h."""
    p5 = tarifs_modele[TARIF_5_MIN]
    if part is None:
        return p5
    return part * tarifs_modele[TARIF_1_H] + (1 - part) * p5


def cout_tokens(tarifs_modele: dict[str, float], t: dict[str, int], part: float | None) -> float:
    """Le coût en dollars d'un modèle : chaque nature de token à son prix, écritures de cache selon la part 1 h."""
    return (sum(t[champ] * tarifs_modele[champ] for champ in ("entree", "sortie", "lecture_cache"))
            + t["ecriture_cache"] * prix_ecriture(tarifs_modele, part)) / 1_000_000


def type_de_sous_agent(chemin: Path) -> str | None:
    """L'``agentType`` d'un journal de sous-agent (``agent-<id>.meta.json`` à côté), ou None."""
    meta = chemin.with_name(chemin.stem + ".meta.json")
    try:
        objet = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    valeur = objet.get("agentType") if isinstance(objet, dict) else None
    return valeur if isinstance(valeur, str) else None


def role_du_message(sous_agent: bool, agent_type: str | None, modele: str) -> str:
    """Le rôle d'un message, d'après son journal (principal ou sous-agent) et le modèle qui l'a servi.

    Un pilote se range par modèle. Un sous-agent par son ``agentType`` sans son préfixe de
    plugin (``plans-notion:relecteur`` → ``relecteur``) ; l'``executant`` se coupe selon le
    modèle servi. Un ``executant`` servi par un autre modèle que Haiku ou Sonnet va dans « autres ».
    """
    nom = modele.lower()
    if not sous_agent:
        if "opus" in nom:
            return "pilote-conception"
        if "sonnet" in nom:
            return "pilote-execution"
        return "autres"
    if agent_type is None:
        return "autres"
    agent = agent_type.rsplit(":", 1)[-1]
    if agent == "executant":
        if "haiku" in nom:
            return "executant-haiku"
        if "sonnet" in nom:
            return "executant-sonnet"
        return "autres"
    if agent in ("relecteur", "preparateur"):
        return agent
    return "autres"


def ventilation_par_role(projets: Path, sessions: set[str], grille: dict) -> dict[str, dict]:
    """Le coût de chaque rôle d'un plan, lu message par message dans les journaux des ``sessions``.

    ``grille`` est le JSON de ``grille-tarifs.json`` déjà chargé. Un message compté une
    fois par ``message.id``, toutes sessions confondues (une reprise recopie les
    messages d'un journal à l'autre). Renvoie les sept rôles de ``ROLES``, chacun avec
    ``usd`` (somme des modèles chiffrés) et ``modeles`` : par modèle, ``entree``,
    ``sortie``, ``lecture_cache``, ``ecriture_cache`` (tokens), ``part_une_heure``
    (None si les journaux ne la donnent pas) et ``usd`` (None si le modèle est hors
    grille, exclu de la somme).
    """
    tarifs = tarifs_de(grille)
    vus: set[str] = set()
    tokens: dict[tuple[str, str], dict[str, int]] = {}
    ventilations: dict[tuple[str, str], dict[str, int]] = {}
    for chemin in sorted(projets.rglob("*.jsonl")):
        session = session_du_journal(chemin)
        if session not in sessions:
            continue
        sous_agent = chemin.parent.name == "subagents"
        agent_type = type_de_sous_agent(chemin) if sous_agent else None
        with chemin.open(encoding="utf-8", errors="replace") as h:
            for ligne in h:
                if '"usage"' not in ligne:
                    continue
                try:
                    objet = json.loads(ligne)
                except ValueError:
                    continue
                message = objet.get("message") if isinstance(objet, dict) else None
                if not isinstance(message, dict):
                    continue
                usage = message.get("usage")
                modele = message.get("model")
                if not isinstance(usage, dict) or not isinstance(modele, str):
                    continue
                ident = message.get("id")
                if isinstance(ident, str):
                    if ident in vus:
                        continue
                    vus.add(ident)
                cle = (role_du_message(sous_agent, agent_type, modele), modele)
                t = tokens.setdefault(cle, {"entree": 0, "sortie": 0, "lecture_cache": 0, "ecriture_cache": 0})
                t["entree"] += int(usage.get("input_tokens") or 0)
                t["sortie"] += int(usage.get("output_tokens") or 0)
                t["lecture_cache"] += int(usage.get("cache_read_input_tokens") or 0)
                t["ecriture_cache"] += int(usage.get("cache_creation_input_tokens") or 0)
                cache = usage.get("cache_creation")
                if isinstance(cache, dict) and (cache.get("ephemeral_5m_input_tokens") is not None
                                                or cache.get("ephemeral_1h_input_tokens") is not None):
                    v = ventilations.setdefault(cle, {"5m": 0, "1h": 0})
                    v["5m"] += int(cache.get("ephemeral_5m_input_tokens") or 0)
                    v["1h"] += int(cache.get("ephemeral_1h_input_tokens") or 0)
    roles: dict[str, dict] = {role: {"usd": 0.0, "modeles": {}} for role in ROLES}
    for (role, modele), t in sorted(tokens.items()):
        part = part_une_heure(ventilations.get((role, modele)))
        usd = cout_tokens(tarifs[modele], t, part) if modele in tarifs else None
        roles[role]["modeles"][modele] = {**t, "part_une_heure": part, "usd": usd}
        if usd is not None:
            roles[role]["usd"] += usd
    return roles


def commande_ccusage() -> list[str]:
    exe = shutil.which("ccusage")
    if exe:
        return [exe]
    if shutil.which("npx"):
        return ["npx", "-y", f"ccusage@{CCUSAGE_VERSION}"]
    erreur("cout-plan : ccusage est absent du PATH. L'installer avec "
           f"« npm i -g ccusage@{CCUSAGE_VERSION} ».", 2)
    raise SystemExit(2)  # inatteignable : erreur() sort ; garde pour le lecteur


def sessions_ccusage() -> list[dict]:
    cmd = [*commande_ccusage(), "session", "--json"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        erreur("cout-plan : ccusage n'a pas répondu en 10 minutes.", 2)
    except OSError as e:
        erreur(f"cout-plan : impossible de lancer ccusage ({e}).", 2)
    if r.returncode != 0:
        derniere = (r.stderr.strip().splitlines() or ["(pas de message)"])[-1]
        erreur(f"cout-plan : ccusage a échoué (code {r.returncode}) : {derniere}", 2)
    try:
        return json.loads(r.stdout)["session"]
    except (ValueError, KeyError, TypeError):
        erreur("cout-plan : la sortie de ccusage n'est pas le JSON attendu (clé « session » absente).", 2)
    raise SystemExit(2)


def tarifs_de(grille: dict) -> dict[str, dict[str, float]]:
    """Les prix par modèle et par champ, extraits du JSON de la grille (``KeyError`` si mal formé)."""
    return {nom: {champ: float(prix[champ]["prix"]) for champ in CHAMPS_PRIX}
            for nom, prix in grille["modeles"].items()}


def charger_grille(chemin: Path) -> tuple[dict, dict, str]:
    """La grille brute, ses tarifs par modèle, et la date du relevé."""
    try:
        grille = json.loads(chemin.read_text(encoding="utf-8"))
        tarifs = tarifs_de(grille)
        return grille, tarifs, str(grille.get("releve", "date inconnue"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        erreur(f"cout-plan : grille illisible ({chemin}) : {e}", 2)
    raise SystemExit(2)


def fmt_tokens(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def fmt_usd(x: float) -> str:
    return f"{x:,.4f}".replace(",", " ").replace(".", ",") + " $"


def fmt_pourcent(x: float) -> str:
    return f"{x * 100:.1f}".replace(".", ",") + " %"


def ligne_de_tokens(nom: str, t: dict) -> str:
    return f"  {nom} | " + " | ".join(
        f"{libelle} {fmt_tokens(t[champ])}" for _, champ, libelle in COLONNES)


def sortie_par_role(entete: str, lignes_sessions: list[str], sans_donnees: list[str], roles: dict[str, dict],
                    releve: str, total_roles: float, reference: float) -> list[str]:
    sortie = [entete, "Sessions retenues (sous-agents compris) :", *lignes_sessions]
    sortie.extend(f"  {sid} | sans donnée ccusage (non comptée)" for sid in sans_donnees)
    sortie.append(f"Par rôle (journaux, grille du {releve}, dollars par million de tokens) :")
    for role in ROLES:
        sortie.append(f"  {role} : {fmt_usd(roles[role]['usd'])}")
        if not roles[role]["modeles"]:
            sortie.append("    (aucun message)")
        for modele, t in sorted(roles[role]["modeles"].items()):
            if t["usd"] is None:
                statut = "non chiffré"
            elif t["part_une_heure"] is None:
                statut = "écriture cache au tarif 5 min, ventilation absente"
            else:
                statut = f"part 1 h {fmt_pourcent(t['part_une_heure'])}"
            montant = "" if t["usd"] is None else f" | {fmt_usd(t['usd'])}"
            sortie.append("  " + ligne_de_tokens(modele, t) + f" | {statut}" + montant)
    sortie.append(f"Total chiffré | {fmt_usd(total_roles)}")
    sortie.append(f"Référence ccusage, sans rôles (mêmes sessions) | {fmt_usd(reference)} "
                  f"| écart rôles - ccusage | {fmt_usd(total_roles - reference)}")
    return sortie


def objet_json(releve: str, avec_tokens: set[str], sans_donnees: list[str], roles: dict[str, dict],
               total_roles: float, reference: float) -> dict:
    """La mesure en un objet : sessions, total (somme des rôles), référence ccusage, par rôle, par modèle."""
    par_modele: dict[str, dict] = {}
    for role in ROLES:
        for modele, t in roles[role]["modeles"].items():
            agg = par_modele.setdefault(modele, {
                "entree": 0, "sortie": 0, "lecture_cache": 0, "ecriture_cache": 0,
                "usd": None if t["usd"] is None else 0.0})
            for _, champ, _ in COLONNES:
                agg[champ] += t[champ]
            if agg["usd"] is not None:
                agg["usd"] += t["usd"]
    return {
        "releve": releve,
        "sessions": sorted(avec_tokens),
        "sans_donnees": sans_donnees,
        "total_usd": total_roles,
        "reference_ccusage_usd": reference,
        "ecart_usd": total_roles - reference,
        "par_role": {role: {"usd": roles[role]["usd"], "modeles": roles[role]["modeles"]} for role in ROLES},
        "par_modele": par_modele,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Coût réel d'un plan Notion (sessions, tokens, dollars).")
    cible = parser.add_mutually_exclusive_group(required=True)
    cible.add_argument("--page", type=identifiant,
                       help="identifiant Notion de la page du plan (tirets facultatifs)")
    cible.add_argument("--sessions", type=liste_de_sessions,
                       help="identifiants de session séparés par des virgules, à la place de --page")
    parser.add_argument("--projets", type=Path, default=PROJETS_PAR_DEFAUT,
                        help="dossier des journaux (défaut : ~/.claude/projects)")
    parser.add_argument("--grille", type=Path, default=GRILLE_PAR_DEFAUT,
                        help="grille de tarifs (défaut : grille-tarifs.json à côté du script)")
    parser.add_argument("--par-role", action="store_true",
                        help="ajouter la ventilation par rôle (pilotes, sous-agents, exécutant par modèle)")
    parser.add_argument("--json", action="store_true",
                        help="rendre la mesure en un objet JSON (sessions, total, par rôle, par modèle)")
    args = parser.parse_args(argv)

    grille, tarifs, releve = charger_grille(args.grille)
    if not args.projets.is_dir():
        erreur(f"cout-plan : dossier de journaux absent ({args.projets}).", 2)

    if args.page:
        citantes = sessions_qui_ecrivent(args.projets, args.page)
        if not citantes:
            erreur(f"cout-plan : aucune session n'écrit la page {args.page} dans {args.projets}.", 1)
    else:
        citantes = set(args.sessions)

    retenues = [s for s in sessions_ccusage() if s.get("period") in citantes]
    avec_tokens = {s["period"] for s in retenues}
    if not avec_tokens:
        if args.page:
            erreur(f"cout-plan : {len(citantes)} session(s) écrivent la page, aucune n'a de tokens chez ccusage.", 1)
        erreur(f"cout-plan : {len(citantes)} session(s) demandée(s), aucune n'a de tokens chez ccusage.", 1)

    totaux: dict[str, dict[str, int]] = {}
    lignes_sessions = []
    for s in sorted(retenues, key=lambda s: str(s.get("period"))):
        modeles = set()
        for b in s.get("modelBreakdowns") or []:
            nom = str(b.get("modelName", "?"))
            modeles.add(nom)
            t = totaux.setdefault(nom, {champ: 0 for _, champ, _ in COLONNES})
            for cle_ccusage, champ, _ in COLONNES:
                t[champ] += int(b.get(cle_ccusage) or 0)
        activite = str((s.get("metadata") or {}).get("lastActivity", ""))[:10] or "date inconnue"
        lignes_sessions.append(
            f"  {s['period']} | dernière activité {activite} | modèles : {', '.join(sorted(modeles)) or 'aucun'}")
    sans_donnees = sorted(citantes - avec_tokens)

    chiffres = {nom: t for nom, t in totaux.items() if nom in tarifs}
    hors_grille = {nom: t for nom, t in totaux.items() if nom not in tarifs}
    ventilations = ventilation_des_ecritures(args.projets, avec_tokens)
    total = 0.0
    lignes_modeles = []
    for nom in sorted(chiffres):
        t = chiffres[nom]
        part = part_une_heure(ventilations.get(nom))
        cout = cout_tokens(tarifs[nom], t, part)
        total += cout
        if part is None:
            statut = "écriture cache au tarif 5 min, ventilation absente"
        else:
            statut = f"part 1 h {fmt_pourcent(part)}"
        lignes_modeles.append(ligne_de_tokens(nom, t) + f" | {statut} | {fmt_usd(cout)}")

    entete = (f"Plan {args.page} : {len(citantes)} session(s) écrivent la page, {len(avec_tokens)} avec des tokens chez ccusage."
              if args.page else
              f"Sessions données : {len(citantes)}, {len(avec_tokens)} avec des tokens chez ccusage.")

    if args.par_role or args.json:
        roles = ventilation_par_role(args.projets, avec_tokens, grille)
        total_roles = sum(roles[role]["usd"] for role in ROLES)
        if args.json:
            print(json.dumps(objet_json(releve, avec_tokens, sans_donnees, roles, total_roles, total),
                             ensure_ascii=False, indent=2))
        else:
            print("\n".join(sortie_par_role(entete, lignes_sessions, sans_donnees, roles,
                                            releve, total_roles, total)))
        return 0

    sortie = [
        entete,
        "Sessions retenues (sous-agents compris) :",
        *lignes_sessions,
    ]
    for sid in sans_donnees:
        sortie.append(f"  {sid} | sans donnée ccusage (non comptée)")
    sortie.append(f"Par modèle (grille du {releve}, dollars par million de tokens) :")
    sortie.extend(lignes_modeles or ["  (aucun modèle chiffrable)"])
    if hors_grille:
        sortie.append("Modèles hors grille (non chiffrés, exclus du total) :")
        for nom in sorted(hors_grille):
            sortie.append(ligne_de_tokens(nom, hors_grille[nom]) + " | non chiffré")
    sortie.append(f"Total chiffré | {fmt_usd(total)}")
    print("\n".join(sortie))
    return 0


if __name__ == "__main__":
    sys.exit(main())
