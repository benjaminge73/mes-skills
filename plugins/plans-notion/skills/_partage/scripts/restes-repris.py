#!/usr/bin/env python3
"""Garde des restes repris : chaque ligne ouverte des dépôts du plan est citée sur la page.

Pourquoi un script : à l'ouverture d'un plan, les lignes ouvertes de la base « Restes » de
ses dépôts doivent être relevées et tranchées (`_partage/restes.md`, règle 7). Une ligne
oubliée dort, et « laissée ouverte » sans raison ressemble à une décision. Le passage à
`en revue` est bloqué tant que le chapitre `Restes` ne cite pas chaque ligne. Un
plan reprend chaque ligne par défaut : les autres sont citées « laissée ouverte » avec une
lettre de la liste fermée et une raison. Le script ne juge pas la raison, il vérifie que
chaque ligne a été jugée, et que chaque puce est rangée sous la bonne partie du chapitre.

Usage : restes-repris.py <page.md> --lignes <export> [--depots owner/repo,...]

<page.md> : miroir local de la page du plan (sortie de ``notion-fetch``, en forme markdown
  ou en forme du connecteur de l'app, comme ``restes-sans-ligne.py``).
  Dépôts du plan : ``--depots`` s'il est donné ; sinon les valeurs de la propriété ``Repo``
  du miroir (ligne ``**Repo** : owner/repo``, ou ligne de tableau ``| Repo | … |``), séparées
  par des virgules. Aucun dépôt lisible : code 2.
  Chapitre : le H2 « Restes » (l'ancien titre « Restes repris », suivi ou non d'un suffixe, est
  encore lu ; le titre neuf se lit exact) et ses H3 (un par dépôt, si le plan en touche
  plusieurs). Il porte deux intertitres en gras : « Repris dans le plan » (les reprises) puis
  « Non repris dans le plan » (les « laissée ouverte »). Une puce « laissée ouverte » rangée sous
  « Repris dans le plan », ou une reprise rangée sous « Non repris dans le plan », rend 1. Une
  puce placée avant le premier intertitre de son dépôt (son H3) rend 1 (« puce hors
  intertitre »), si ce dépôt porte un intertitre. Le rangement se contrôle dépôt par dépôt :
  un dépôt sans aucun intertitre n'est pas contrôlé, même à côté d'un dépôt qui en porte.
  Chaque puce de premier niveau est un bloc avec ses lignes de suite. Une
  ligne ouverte est citée par un bloc qui porte son identifiant Notion (dans le lien vers
  sa page) ou son titre exact (texte visible). Une citation hors du chapitre ne compte pas.
  Un bloc qui dit « laissée ouverte » ne reprend pas la ligne : il doit porter, juste après
  la mention, la lettre de sa raison dans la liste fermée de `restes.md` (règle 7) : (a) à
  (e), ou (p), puis la raison (« — laissée ouverte (d) : contredit le sujet, Benjamin tranche »).
  Lettre absente, hors liste, ou raison vide : la ligne est oubliée (« raison hors liste »).
  Plafond : plus de 10 puces reprises rendent 1. Un (p) ne passe sous ce plafond que sur une
  ligne dont le champ facultatif ``Type`` de l'export vaut ``décision`` ; une fois le plafond
  atteint (10 reprises), (p) passe sur n'importe quelle ligne.

<export> : sortie de ``restes_lignes.py lire`` : une ligne JSON par reste (JSON-lines), ou un
  tableau JSON. Clés lues, toutes en texte : ``Reste`` (titre), ``Repo`` (``owner/repo``),
  ``État``, ``id`` (identifiant de la page, tirets ou non), et ``Type`` (facultatif : ``geste``,
  ``vérification``, ``décision``, ``suivi`` ; absent ou autre, la ligne n'est pas une décision).
  Seules les lignes ``État`` = ``ouvert`` dont ``Repo`` est un dépôt du plan sont contrôlées. Un
  fichier vide est illisible : une base sans ligne ouverte s'écrit ``[]``, pour distinguer un
  export vide d'une sortie de commande cassée.

  Comptage des reprises : une puce de premier niveau du chapitre compte comme une reprise si
  elle ne dit pas « laissée ouverte » et qu'elle porte un lien (http, mention de page comprise)
  ou cite le titre ou l'id d'une ligne ouverte de l'export. Le compte ne se fait pas sur
  l'export seul : à la création d'un plan, une ligne reprise passe ``repris`` et n'y figure
  plus. Ce compte sert au plafond et à l'acceptation de (p).

Codes : 0 chaque ligne ouverte des dépôts du plan est reprise, ou laissée ouverte avec une
lettre de la liste fermée et une raison, et le plafond tient ; 1 au moins un défaut, une ligne
par défaut sur la sortie standard : ligne oubliée (avec le titre, le dépôt et l'identifiant),
raison hors liste, puce mal rangée sous son intertitre ou placée avant le premier intertitre, plafond dépassé (« plafond dépassé :
<n> reprises »), ou (p) refusé sous le plafond ; 2 illisible (page ou export absent ou cassé, dépôts non
déterminés) : un message sur la sortie d'erreur.
Bibliothèque standard uniquement.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

# Le connecteur de l'app rend le gras en <b>, le code en <code>, et un lien de page en
# <mention-page>. On ramène tout aux formes markdown avant toute lecture.
GRAS_HTML = re.compile(r"<(b|strong)>(.*?)</\1>", re.S)
CODE_HTML = re.compile(r"<code>(.*?)</code>", re.S)
MENTION_HTML = re.compile(r'<mention-page\s+url="([^"]*)"\s*>(.*?)</mention-page>', re.S)

LIEN = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
URL = re.compile(r"https?://[^\s)\"<>]+")
# 32 hexadécimaux qui ne sont pas suivis d'un autre : le dernier bloc d'une URL « titre-<id> ».
ID_NOTION = re.compile(r"[0-9a-f]{32}(?![0-9a-f])")
# « ## Restes », ou l'ancien « ## Restes repris », éventuellement sous un <span> de couleur
# (règle du bleu des retouches).
# L'ancien titre « Restes repris » peut porter un suffixe (« (plan du 2026-11-20) », « — suite ») ;
# le titre neuf « Restes » se lit exact.
TITRE_CHAPITRE = re.compile(
    r"^##[ \t]+(?:<span[^>]*>[ \t]*)*restes(?:[ \t]+repris\b.*|[ \t]*(?:</span>)?[ \t]*)$",
    re.IGNORECASE)
# Les deux intertitres en gras du chapitre (pas des titres : la garde réserve H3 aux dépôts).
# La retouche en bleu les enveloppe de balises (span, p) dans un ordre variable : on les ôte
# avant de lire l'intertitre (``BALISE``), sans toucher aux puces.
BALISE = re.compile(r"<[^>]*>")
INTERTITRE_REPRIS = re.compile(
    r"^[ \t]*\*\*[ \t]*repris dans le plan[ \t]*:?[ \t]*\*\*[ \t]*:?[ \t]*$", re.IGNORECASE)
INTERTITRE_NON_REPRIS = re.compile(
    r"^[ \t]*\*\*[ \t]*non repris dans le plan[ \t]*:?[ \t]*\*\*[ \t]*:?[ \t]*$", re.IGNORECASE)
FIN_CHAPITRE = re.compile(r"^#{1,2}[ \t]")
TITRE_SOUS_CHAPITRE = re.compile(r"^#{3,6}[ \t]")
PUCE = re.compile(r"^(?P<indent>[ \t]*)[-*][ \t]+")
# La propriété Repo, en puce, en clé gras ou en ligne de tableau.
REPO_LIGNE = re.compile(r"^[ \t]*(?:[-*|][ \t]*)?\**Repo\**[ \t]*[:|][ \t]*(?P<valeur>.*)$")
DEPOT = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
# « laissée ouverte » ou, au masculin, « laissé ouvert » ; la lettre suit la mention.
# Le participe seul : « laissée » / « laissé » / « laissee » ouvert(e). Le présent « laisse
# ouverte » (« on laisse ouverte la variante ») n'est pas la mention, c'est une reprise.
LAISSEE = re.compile(r"laiss(?:ée?|ee)\s+ouverte?", re.IGNORECASE)
LETTRE = re.compile(r"\s*\(([a-z])\)")
# Liste fermée des raisons de laisser une ligne ouverte (règle 7 de restes.md).
LETTRES = frozenset("abcdep")
PLAFOND = 10
CHAMPS_LIGNE = ("Reste", "Repo", "État", "id")


class Illisible(Exception):
    """Entrée qui ne permet pas de contrôler (code 2)."""


def normaliser(texte: str) -> str:
    """Miroir du connecteur → formes markdown : gras, code, lien de page."""
    texte = GRAS_HTML.sub(lambda m: f"**{m.group(2)}**", texte)
    texte = CODE_HTML.sub(lambda m: f"`{html.unescape(m.group(1))}`", texte)
    return MENTION_HTML.sub(lambda m: f"[{m.group(2)}]({m.group(1)})", texte)


def visible(texte: str) -> str:
    """Texte lu par Benjamin : sans liens (le texte reste), sans URL nue, sans balisage."""
    texte = LIEN.sub(lambda m: m.group(1), texte)
    texte = URL.sub("", texte)
    texte = re.sub(r"\*\*|`", "", texte)
    texte = re.sub(r"^[ \t]*[-*][ \t]+", "", texte, flags=re.M)
    return " ".join(texte.split())


def _cle(texte: str) -> str:
    """Forme de comparaison : visible, sans casse, sans ponctuation de bord."""
    return visible(texte).casefold().strip(" .;:—–-")


def _identifiant(url: str) -> str | None:
    """Identifiant Notion d'une URL : son dernier bloc de 32 hexadécimaux, tirets ôtés."""
    trouves = ID_NOTION.findall(url.split("?")[0].replace("-", "").lower())
    return trouves[-1] if trouves else None


def _largeur(indentation: str) -> int:
    return len(indentation.expandtabs(4))


def depots_du_plan(texte: str) -> list[str]:
    """Dépôts lus dans les lignes « Repo » du miroir, sans doublon, dans l'ordre."""
    depots: list[str] = []
    for ligne in texte.splitlines():
        m = REPO_LIGNE.match(ligne)
        if not m:
            continue
        for jeton in re.split(r"[\s,;|]+", m.group("valeur")):
            jeton = jeton.strip("`*")
            if DEPOT.fullmatch(jeton) and jeton.casefold() not in {d.casefold() for d in depots}:
                depots.append(jeton)
    return depots


def _depots(option: str | None, texte: str) -> list[str]:
    if option is not None:
        depots = [d.strip() for d in option.split(",") if d.strip()]
        if not depots or not all(DEPOT.fullmatch(d) for d in depots):
            raise Illisible(f"--depots « {option} » : attendu owner/repo, séparés par des virgules")
        return depots
    depots = depots_du_plan(texte)
    if not depots:
        raise Illisible("dépôts indéterminables : ni --depots, ni propriété Repo lisible "
                        "dans le miroir (owner/repo)")
    return depots


def _corps_chapitre(texte: str) -> list[str] | None:
    """Lignes du H2 « Restes » jusqu'au titre suivant ; ``None`` si le chapitre est absent."""
    lignes = texte.splitlines()
    debut = next((i for i, ligne in enumerate(lignes) if TITRE_CHAPITRE.match(ligne)), None)
    if debut is None:
        return None
    corps: list[str] = []
    for ligne in lignes[debut + 1:]:
        if FIN_CHAPITRE.match(ligne):
            break
        corps.append(ligne)
    return corps


def _partie_de_intertitre(ligne: str) -> str | None:
    """``"repris"`` ou ``"non"`` si la ligne est un intertitre du chapitre, sinon ``None``."""
    nue = BALISE.sub("", ligne)
    if INTERTITRE_REPRIS.match(nue):
        return "repris"
    if INTERTITRE_NON_REPRIS.match(nue):
        return "non"
    return None


def _sections_depot(corps: list[str]) -> list[list[str]]:
    """Lignes du chapitre découpées à chaque H3 (un par dépôt). La première section est ce qui
    précède le premier H3 (vide si le chapitre ouvre par un H3) ; le H3 lui-même n'y figure pas."""
    sections: list[list[str]] = [[]]
    for ligne in corps:
        if TITRE_SOUS_CHAPITRE.match(ligne):
            sections.append([])
        else:
            sections[-1].append(ligne)
    return sections


def _blocs_de_section(lignes: list[str], niveau: int) -> list[tuple[str | None, str]]:
    """Blocs d'une section de dépôt, chacun avec sa partie. La partie part de ``None`` : une
    section neuve ne reprend pas l'intertitre de la précédente."""
    blocs: list[tuple[str | None, list[str]]] = []
    courant: list[str] | None = None
    partie: str | None = None
    for ligne in lignes:
        intitre = _partie_de_intertitre(ligne)
        if intitre is not None:
            courant, partie = None, intitre
            continue
        p = PUCE.match(ligne)
        if p and _largeur(p.group("indent")) == niveau:
            courant = [ligne]
            blocs.append((partie, courant))
        elif courant is not None:
            courant.append(ligne)
    return [(partie, "\n".join(bloc)) for partie, bloc in blocs]


def blocs_par_partie(texte: str) -> list[tuple[str | None, bool, str]]:
    """Blocs du H2 « Restes » : une puce de premier niveau et ses lignes de suite, chacun avec
    la partie où il se trouve (``"repris"``, ``"non"``, ou ``None`` avant le premier intertitre
    de son dépôt) et le drapeau « son dépôt porte un intertitre ».

    Un H3 (un par dépôt) ouvre une section neuve : sa partie repart de ``None``, et le rangement
    se contrôle dépôt par dépôt. Un intertitre ferme le bloc en cours et fixe la partie des puces
    qui suivent. Chapitre absent : aucun bloc.
    """
    corps = _corps_chapitre(texte)
    if corps is None:
        return []
    puces = [_largeur(PUCE.match(l).group("indent")) for l in corps if PUCE.match(l)]
    if not puces:
        return []
    niveau = min(puces)
    resultat: list[tuple[str | None, bool, str]] = []
    for section in _sections_depot(corps):
        avec_intertitres = any(_partie_de_intertitre(l) for l in section)
        for partie, bloc in _blocs_de_section(section, niveau):
            resultat.append((partie, avec_intertitres, bloc))
    return resultat


def chapitre_repris(texte: str) -> list[str]:
    """Blocs du chapitre « Restes », sans leur partie (voir ``blocs_par_partie``)."""
    return [bloc for _, _, bloc in blocs_par_partie(texte)]


def _citee(bloc: str, identifiant: str, titre: str) -> bool:
    ids_cites = {_identifiant(u) for u in URL.findall(bloc)} - {None}
    if identifiant in ids_cites:
        return True
    return bool(titre) and titre in _cle(bloc)


def _laissee(bloc: str) -> tuple[bool, str, str]:
    """(le bloc dit « laissée ouverte », la lettre qui suit la mention, la raison après la
    lettre). Lettre absente : chaîne vide. Sans lettre, la raison n'est pas lue."""
    m = LAISSEE.search(bloc)
    if not m:
        return False, "", ""
    reste = visible(bloc[m.end():])
    lettre = LETTRE.match(reste)
    if not lettre:
        return True, "", ""
    return True, lettre.group(1), reste[lettre.end():].strip(" :—–-.;,")


def _statut(blocs: list[str], identifiant: str, titre: str) -> tuple[str, str]:
    """(statut, précision) d'une ligne ouverte.

    ``("reprise", "")`` : un bloc du chapitre la reprend. ``("laissee", lettre)`` : tous ses
    blocs la laissent ouverte, et l'un porte une lettre de la liste fermée avec une raison.
    ``("defaut", motif)`` : motif ``non_cite`` (aucun bloc ne la cite) ou ``raison_hors_liste``
    (lettre absente, hors liste, ou raison vide).
    """
    cites = [b for b in blocs if _citee(b, identifiant, titre)]
    if not cites:
        return "defaut", "non_cite"
    if any(not _laissee(b)[0] for b in cites):
        return "reprise", ""
    for bloc in cites:
        _, lettre, raison = _laissee(bloc)
        if lettre in LETTRES and raison:
            return "laissee", lettre
    return "defaut", "raison_hors_liste"


def _reprend(bloc: str, ouvertes: list[tuple[str, str]]) -> bool:
    """Une puce de premier niveau compte comme une reprise : elle ne dit pas « laissée ouverte »,
    et elle porte un lien (http, mention de page comprise) ou cite le titre ou l'id d'une ligne
    ouverte (``ouvertes`` : couples (id sans tirets, titre normalisé))."""
    if LAISSEE.search(bloc):
        return False
    if URL.search(bloc):
        return True
    return any(_citee(bloc, identifiant, titre) for identifiant, titre in ouvertes)


def lire_lignes(chemin: str) -> list[dict]:
    try:
        texte = Path(chemin).read_text(encoding="utf-8")
    except (OSError, ValueError) as e:
        raise Illisible(f"export « {chemin} » : {e}") from e
    if not texte.strip():
        raise Illisible(f"export « {chemin} » vide : une base sans ligne ouverte s'écrit « [] »")
    if texte.lstrip().startswith("["):
        try:
            donnees = json.loads(texte)
        except ValueError as e:
            raise Illisible(f"export « {chemin} » : JSON cassé ({e})") from e
        if not isinstance(donnees, list):
            raise Illisible("l'export n'est pas une liste de lignes")
    else:
        donnees = []
        for n, ligne in enumerate(texte.splitlines(), 1):
            if not ligne.strip():
                continue
            try:
                donnees.append(json.loads(ligne))
            except ValueError as e:
                raise Illisible(f"export « {chemin} », ligne {n} : JSON cassé ({e})") from e
    for n, ligne in enumerate(donnees, 1):
        if not isinstance(ligne, dict):
            raise Illisible(f"ligne {n} : pas un objet")
        absents = [c for c in CHAMPS_LIGNE if c not in ligne]
        if absents:
            raise Illisible(f"ligne {n} : champ(s) absent(s) : {', '.join(absents)}")
        for champ in CHAMPS_LIGNE:
            if not isinstance(ligne[champ], str):
                raise Illisible(f"ligne {n} : « {champ} » n'est pas un texte")
    return donnees


def controler(texte: str, lignes: list[dict], depots: list[str]) -> tuple[list[str], int]:
    """(défauts, nombre de lignes ouvertes contrôlées) ; un défaut par ligne en faute, et un
    défaut pour le plafond. Le (p) sous le plafond se refuse sauf sur une ligne ``décision``."""
    voulus = {d.casefold() for d in depots}
    parties = blocs_par_partie(texte)
    blocs = [bloc for _, _, bloc in parties]
    ouvertes = [l for l in lignes if l["État"] == "ouvert" and l["Repo"].casefold() in voulus]
    refs = [(l["id"].replace("-", "").lower(), _cle(l["Reste"])) for l in ouvertes]
    # Le compte des reprises se fait sur les puces, pas sur l'export : une ligne reprise passe
    # « repris » à la création de la page et n'est plus exportée.
    reprises = sum(1 for bloc in blocs if _reprend(bloc, refs))
    defauts = []
    laissees = []
    for ligne in ouvertes:
        titre = _cle(ligne["Reste"])
        identifiant = ligne["id"].replace("-", "").lower()
        statut, precision = _statut(blocs, identifiant, titre)
        nom = " ".join(ligne["Reste"].split())
        ou = f"({ligne['Repo']}, id {ligne['id']})"
        if statut == "reprise":
            pass  # couverte ; comptée sur les puces plus haut
        elif statut == "laissee":
            laissees.append((ligne, precision))
        elif precision == "non_cite":
            defauts.append(f"Reste ouvert non cité dans « Restes » : « {nom} » {ou}")
        else:
            defauts.append(f"raison hors liste : « {nom} » {ou} (lettre (a) à (e) ou (p), "
                           "puis une raison)")
    # Le rangement : une reprise ne va pas sous « Non repris », une « laissée ouverte » ne va
    # pas sous « Repris ». Le contrôle se fait dépôt par dépôt (H3) : un dépôt sans intertitre
    # ne se contrôle pas ; dans un dépôt qui en porte, une puce avant le premier intertitre rend 1.
    for partie, avec_intertitres, bloc in parties:
        if partie is None and avec_intertitres:
            defauts.append("puce hors intertitre : « " + visible(bloc) + " » placée avant le "
                           "premier intertitre (« Repris dans le plan » ou « Non repris dans le "
                           "plan ») ; la ranger sous l'un des deux")
        elif partie == "repris" and LAISSEE.search(bloc):
            defauts.append("puce « laissée ouverte » rangée sous « Repris dans le plan » : "
                           f"« {visible(bloc)} »")
        elif partie == "non" and _reprend(bloc, refs):
            defauts.append("reprise rangée sous « Non repris dans le plan » : "
                           f"« {visible(bloc)} »")
    if reprises > PLAFOND:
        defauts.append(f"plafond dépassé : {reprises} reprises (maximum {PLAFOND}) ; "
                       "le surplus se laisse en (p)")
    for ligne, lettre in laissees:
        if lettre != "p" or reprises >= PLAFOND:
            continue
        tipe = ligne.get("Type")
        if isinstance(tipe, str) and tipe.strip().casefold() == "décision":
            continue
        nom = " ".join(ligne["Reste"].split())
        ou = f"({ligne['Repo']}, id {ligne['id']})"
        defauts.append(f"(p) refusé sous le plafond ({reprises} reprises, Type non « décision ») : "
                       f"« {nom} » {ou}")
    return defauts, len(ouvertes)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("page")
    ap.add_argument("--lignes", required=True, help="export JSON-lines des lignes de la base")
    ap.add_argument("--depots", help="dépôts du plan, owner/repo séparés par des virgules "
                                     "(défaut : la propriété Repo du miroir)")
    a = ap.parse_args(argv)
    try:
        texte = normaliser(Path(a.page).read_text(encoding="utf-8"))
        lignes = lire_lignes(a.lignes)
        depots = _depots(a.depots, texte)
        defauts, n = controler(texte, lignes, depots)
    except (OSError, ValueError, Illisible) as e:
        print(f"illisible : {e}", file=sys.stderr)
        return 2
    for defaut in defauts:
        print(defaut)
    if defauts:
        return 1
    if n:
        print(f"restes repris : {n} ligne(s) ouverte(s) sur {len(depots)} dépôt(s), toutes citées")
    else:
        print(f"restes repris : aucune ligne ouverte sur {len(depots)} dépôt(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
