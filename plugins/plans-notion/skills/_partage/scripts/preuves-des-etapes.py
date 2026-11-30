#!/usr/bin/env python3
"""Porte des preuves d'un plan : chaque étape du chapitre « Exécution » est prouvée.

Pourquoi un script : la règle « une étape sans preuve n'est pas finie » ne tenait
que par la discipline du pilote. Une étape sans « Preuve de fin », ou une étape
dont le journal n'a pas de preuve rejouée, passait jusqu'au push et à la PR sans
que rien ne le voie. Le script relit la page (miroir Notion) et rend un défaut par
étape non prouvée.

Usage : preuves-des-etapes.py <page.md> (--avant | --apres)
  --avant : entre « valide » et la première étape. Chaque étape du chapitre
    « Exécution » porte une « Preuve de fin » non vide, qui n'est pas une coquille
    (« — », « - », « aucune », « à définir », « à voir », casse ignorée).
    Une étape ``C<n>`` (cron lancé à la main) peut porter son « Critère de succès »
    à la place.
  --apres : avant le push et l'ouverture de la PR. Chaque étape a une entrée du
    « Journal d'exécution » portant « Preuve », « Commit(s) » et « Découvertes »
    non vides, et un « Verdict » : ``verified``, ou ``unverifiable — <raison>``.
    « Preuve » refuse les coquilles de « --avant » ; « Commit(s) » et « Découvertes »
    refusent seulement le vide et le tiret (« aucun » ou « aucune » y est valide).
Une étape écrite deux fois dans le chapitre est un défaut dans les deux modes.
Les deux formats de miroir sont lus : celui de ``composio execute
NOTION_GET_PAGE_MARKDOWN`` (``**gras**``, accents graves) et celui de l'outil
``notion-fetch`` du connecteur de l'app (``<b>gras</b>``, ``<code>…</code>``).
Codes : 0 conforme ; 1 au moins un défaut, un par ligne sur la sortie standard
(les défauts d'abord) ; 3 (--apres seulement) aucun défaut mais une étape
``unverifiable``, une ligne « non prouvée : Étape N — <raison> » par étape ;
2 entrée illisible (page, chapitre ou journal absent, aucune étape trouvée).
--apres exige aussi, pour une étape dont la Relecture du chapitre vaut
« étape » (relue seule, revue.md), une puce « **Revue** » (ou l'ancienne « Revue — ») dans son entrée de journal.
Cette puce annonce au plus cinq tours (la borne de revue.md, « La borne ») : « N tour(s) » avec N
au-delà de cinq est refusé, à la ligne de l'étape.
La Relecture se lit dans la puce de l'étape, à défaut dans la colonne « Relecture » du tableau de tête (en barres, ou en HTML tel que le rend notion-fetch) ;
une étape sans l'une ni l'autre, ni puce « Impact fonctionnel » (ou « Affichage »), vaut « étape » par défaut.
Une étape « lot » n'est pas contrôlée sur ce point.
De même, une étape dont « Impact fonctionnel » (ou « Affichage », chapitre « Exécution ») n'est pas « Rien… » doit
porter une puce « **Maquette** » dans son entrée de journal (le rendu de l'écran) ; une étape à
impact « Rien », ou sans puce d'impact, n'est pas contrôlée sur ce point.
La puce « **Effets** » (ce que le changement touche ailleurs, pièce 5 du rapport) est exigée à partir
de la première étape, dans l'ordre du journal, qui la porte, et à toutes les suivantes : « aucun »
est admis. Les étapes antérieures ne sont pas contrôlées (adoption progressive : plans clos, fixtures).
Une étape écartée (jamais jouée : verdict ``unverifiable`` et « écartée » dans son entrée) est
exemptée de la ligne Revue, de la Maquette et de la puce Effets (revue.md, « Journal »).
Bibliothèque standard uniquement.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

# « ### Étape 4 — titre », « ### Étape D1 — titre », « ### Étape C1 — titre » (un cron lancé
# à la main, cron-a-la-main.md : sans le C, ces étapes passaient la porte sans être vues). Le numéro n'exige aucune frontière
# après lui : « Étape 3bis » reste l'étape 3, et non une section ignorée sans bruit.
# Un titre retouché en bleu s'écrit « ### <span color="blue">Étape 3 — …</span> » (règle
# « Le bleu des retouches », ecrire-dans-notion.md) : les <span> ouvrants entre ### et Étape
# sont tolérés, et le numéro capturé ne change pas.
# Un « ### Étape » glissé dans un bloc dépliable arrive indenté d'une tabulation (le contenu d'un
# <toggle> s'indente ainsi, schemas.md) : l'indentation est tolérée. Le recommandé reste le ### hors
# du bloc (Q3 (a)) : un titre replié sort de la table des matières (réserve R5 de Hal).
ETAPE = re.compile(r"^\t*###[ \t]+(?:<span[^>]*>[ \t]*)*étape[ \t]+([CD]?\d+)", re.IGNORECASE)
PREUVE_DE_FIN = re.compile(r"^[ \t]*[-*][ \t]+\*\*Preuve de fin\*\*[ \t]*:[ \t]*(.*)$")
# Une étape C<n> porte son « Critère de succès » à la place (modèle de cron-a-la-main.md).
CRITERE = re.compile(r"^[ \t]*[-*][ \t]+\*\*Crit[èe]re de succ[èe]s\*\*[ \t]*:[ \t]*(.*)$")
# Une clé de champ du journal : au début de la puce, ou après un point (« … . **Commit** : »).
# « Commit », « Commits » ou « Commit(s) » : le « (s) » est dans le gras, donc dans la clé.
CHAMP = re.compile(
    r"(?:^[ \t]*[-*][ \t]+|\.[ \t]+)\*\*(Preuve|Commit(?:s|\(s\))?|D[ée]couvertes|Verdict)\*\*"
    r"[ \t]*(?:\([^)]*\)[ \t]*)?:")
# La puce « Relecture » d'une étape du chapitre (revue.md) : « étape » (relue seule) ou « lot ».
RELECTURE = re.compile(r"^[ \t]*[-*][ \t]+\*\*Relecture\*\*[ \t]*:[ \t]*(.*)$")
# La puce « Impact fonctionnel » du chapitre (ce que l'utilisateur voit changer) : libellé en gras
# ou non. « Affichage » (partie de la maquette, plan Q2) en est l'alias. Une valeur qui commence
# par « Rien » dispense l'étape du rendu de l'écran.
IMPACT = re.compile(
    r"^[ \t]*[-*][ \t]+(?:\*\*)?(?:Impact fonctionnel|Affichage)(?:\*\*)?[ \t]*:[ \t]*(.*)$")
# La puce « Maquette » de l'entrée de journal d'une étape : le rendu de l'écran (apres-chaque-etape.md).
# Ce n'est pas la puce « Maquette » de l'entrée Ouverture (ouverture.md), qui ne vit pas dans une étape.
MAQUETTE = re.compile(r"^[ \t]*[-*][ \t]+(?:\*\*)?Maquette(?:\*\*)?[ \t]*:")
# La puce « Effets » de l'entrée de journal : ce que le changement touche ailleurs (pièce 5 du
# rapport, « effet sur »). Présence seulement : « aucun » est une valeur admise.
EFFETS = re.compile(r"^[ \t]*[-*][ \t]+(?:\*\*)?Effets(?:\*\*)?[ \t]*:")
RIEN = re.compile(r"rien(?!\w)")
# Les balises d'une retouche en bleu (« <span color="blue">étape</span> ») : retirées avant lecture.
SPAN = re.compile(r"</?span[^>]*>")
# La puce « Revue » du journal (revue.md, « Journal ») : forme en gras, en tête de puce ; ou
# l'ancienne forme « Revue — N tour(s) », sans gras, avec ou sans tiret (plans écrits avant).
REVUE = re.compile(r"^[ \t]*(?:[-*][ \t]+\*\*Revue\*\*|(?:[-*][ \t]+)?Revue[ \t]*—)")
# La borne de la boucle de relecture d'étape (revue.md, « La borne ») : cinq appels au relecteur au
# plus, le premier compris. Le nombre de tours se lit juste après le libellé de la puce « Revue » ;
# « Revue — avec le lot (étapes N à M) » n'annonce aucun tour et n'est pas lu.
BORNE_TOURS = 5
TOURS = re.compile(
    r"^[ \t]*(?:[-*][ \t]+\*\*Revue\*\*[ \t]*:|(?:[-*][ \t]+)?Revue[ \t]*—)[ \t*]*(\d+)[ \t]+tours?(?!\w)")
VALEURS_VIDES = {"", "—", "-", "aucune", "à définir", "à voir"}
# Commit et Découvertes : « aucun » ou « aucune » sont des valeurs légitimes (étape sans
# fichier, rien à signaler) ; seul le vide ou le tiret seul est une coquille.
TIRETS_VIDES = {"", "—", "-"}
VERDICT = re.compile(r"\s*`?(verified|unverifiable)(?![\w-])`?(.*)$")
TIRET = re.compile(r"\s*[—–-]+\s*(.*)$")
# « écartée » dans l'entrée d'une étape jamais jouée, lu sans accents ni majuscules (voir ecartee).
ECARTEE = re.compile(r"\becartee\b")


# Le connecteur Notion de l'app (notion-fetch) rend le gras en <b>…</b> et le code en
# <code>…</code>, là où composio rend **…** et des accents graves. Constaté le 2026-11-12 :
# sur ce format, chaque étape était « sans preuve de fin ». On ramène le premier au second
# avant toute lecture, pour que les expressions ci-dessus n'aient qu'un format à connaître.
GRAS_HTML = re.compile(r"<(b|strong)>(.*?)</\1>", re.S)
CODE_HTML = re.compile(r"<code>(.*?)</code>", re.S)
# Le tableau de tête tel que le rend ``notion-fetch`` : des <table>, <tr>, <td> (et non des barres).
# Même découpage que ``vagues.py`` (``_tableaux_html``), qui lit déjà les deux formats.
TABLE_HTML = re.compile(r"<table[^>]*>(.*?)</table>", re.S)
LIGNE_HTML = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
CELLULE_HTML = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
BALISE = re.compile(r"<[^>]+>")


def normaliser(texte: str) -> str:
    """Miroir ``notion-fetch`` → miroir ``composio`` : ``<b>x</b>`` → ``**x**``, ``<code>x</code>`` → `` `x` ``."""
    texte = GRAS_HTML.sub(lambda m: f"**{m.group(2)}**", texte)
    return CODE_HTML.sub(lambda m: f"`{html.unescape(m.group(1))}`", texte)


class Illisible(Exception):
    """Entrée qui ne permet pas de contrôler (code 2)."""


def _titre(ligne: str) -> str:
    return ligne[3:].strip().replace("’", "'").lower()


def _section(texte: str, titre: str, nom: str) -> list[str]:
    """Lignes du chapitre H2 dont le titre commence par ``titre``, jusqu'au H2 suivant."""
    lignes: list[str] = []
    trouvee = dedans = False
    for ligne in texte.splitlines():
        if ligne.startswith("## "):
            dedans = _titre(ligne).startswith(titre)
            trouvee = trouvee or dedans
            continue
        if dedans:
            lignes.append(ligne)
    if not trouvee:
        raise Illisible(f"chapitre « {nom} » absent")
    return lignes


def _blocs_etapes(lignes: list[str]) -> list[tuple[str, list[str]]]:
    """Découpe les sections « ### Étape <N> » ; tout autre H3 ferme la section en cours."""
    blocs: list[tuple[str, list[str]]] = []
    courant: list[str] | None = None
    for ligne in lignes:
        m = ETAPE.match(ligne)
        if m:
            courant = []
            blocs.append((m.group(1).upper(), courant))
        elif ligne.startswith("### "):
            courant = None
        elif courant is not None:
            courant.append(ligne)
    return blocs


def lire_chapitre(texte: str) -> list[tuple[str, list[str]]]:
    blocs = _blocs_etapes(_section(texte, "exécution", "Exécution"))
    if not blocs:
        raise Illisible("aucune étape trouvée sous « Exécution »")
    return blocs


def lire_journal(texte: str) -> dict[str, list[list[str]]]:
    entrees: dict[str, list[list[str]]] = {}
    lignes = _section(texte, "journal d'exécution", "Journal d'exécution")
    for numero, bloc in _blocs_etapes(lignes):
        entrees.setdefault(numero, []).append(bloc)
    return entrees


def _vide(valeur: str) -> bool:
    v = valeur.strip().strip("`*").strip().rstrip(".").strip().lower()
    return v in VALEURS_VIDES


def _tiret_ou_vide(valeur: str) -> bool:
    """Vide ou tiret seul : la seule coquille de « Commit » et de « Découvertes »."""
    v = valeur.strip().strip("`*").strip().rstrip(".").strip()
    return v in TIRETS_VIDES


def preuve_de_fin(bloc: list[str], numero: str = "") -> str:
    motifs = (PREUVE_DE_FIN, CRITERE) if numero.startswith("C") else (PREUVE_DE_FIN,)
    for ligne in bloc:
        for motif in motifs:
            m = motif.match(ligne)
            if m and not _vide(m.group(1)):
                return m.group(1)
    return ""


def relecture(bloc: list[str]) -> str:
    """Valeur de la puce « Relecture » de l'étape, en minuscules ; vide si la puce est absente."""
    for ligne in bloc:
        m = RELECTURE.match(ligne)
        if m:
            valeur = SPAN.sub("", m.group(1))
            return valeur.strip().strip("`*").strip().rstrip(".").strip().lower()
    return ""


def relectures_du_tableau(lignes: list[str]) -> dict[str, str]:
    """Relecture de chaque étape, lue dans le tableau de tête (« Étape | … | Relecture », plan Q2).

    Chaque table du chapitre dont l'en-tête porte les colonnes « Étape » et « Relecture » est lue ;
    une table sans ces deux colonnes est ignorée. Si une étape figure dans plusieurs tables lues,
    c'est la première valeur rencontrée qui l'emporte. Les valeurs sont rendues comme celles de la
    puce, en minuscules.
    """
    valeurs: dict[str, str] = {}
    colonne = None
    for ligne in lignes:
        if not ligne.lstrip().startswith("|"):
            colonne = None
            continue
        cellules = [SPAN.sub("", c).strip().strip("`*").strip().lower()
                    for c in ligne.strip().strip("|").split("|")]
        if colonne is None:
            if "étape" in cellules and "relecture" in cellules:
                colonne = cellules.index("relecture")
            continue
        if set(ligne.replace("|", "").strip()) <= set("-: "):
            continue  # ligne de séparation de l'en-tête
        if cellules[0] and len(cellules) > colonne:
            valeurs.setdefault(cellules[0].upper(), cellules[colonne].rstrip(".").strip())
    return valeurs


def relectures_du_tableau_html(texte: str) -> dict[str, str]:
    """Relecture de chaque étape, lue dans un tableau HTML de tête (même règle que ``relectures_du_tableau``).

    Les balises restantes d'une cellule (``<span>``, par exemple) sont retirées avant lecture ; le gras
    ``<b>`` et le code ``<code>`` ont déjà été ramenés au format composio par ``normaliser``.
    """
    valeurs: dict[str, str] = {}
    for table in TABLE_HTML.findall(texte):
        lignes = [[html.unescape(BALISE.sub("", c)).strip().strip("`*").strip().lower()
                   for c in CELLULE_HTML.findall(r)]
                  for r in LIGNE_HTML.findall(table)]
        if not lignes or "étape" not in lignes[0] or "relecture" not in lignes[0]:
            continue
        colonne = lignes[0].index("relecture")
        for cellules in lignes[1:]:
            if cellules and cellules[0] and len(cellules) > colonne:
                valeurs.setdefault(cellules[0].upper(), cellules[colonne].rstrip(".").strip())
    return valeurs


def lire_tableau(texte: str) -> dict[str, str]:
    section = _section(texte, "exécution", "Exécution")
    valeurs = relectures_du_tableau(section)
    for numero, valeur in relectures_du_tableau_html("\n".join(section)).items():
        valeurs.setdefault(numero, valeur)
    return valeurs


def _relue_seule(valeur: str) -> bool:
    """Vrai pour « étape », « étape (relue seule) »… ; faux pour « lot » et pour une valeur vide."""
    return re.match(r"étape(?!\w)", valeur) is not None


def a_impact(bloc: list[str]) -> bool:
    """Vrai si l'étape porte une puce « Impact fonctionnel » (ou « Affichage »), quelle que soit sa valeur."""
    return any(IMPACT.match(SPAN.sub("", ligne)) for ligne in bloc)


def exige_maquette(bloc: list[str]) -> bool:
    """Vrai si l'« Impact fonctionnel » de l'étape est une valeur réelle qui n'est pas « Rien… ».

    Une puce absente, vide ou à tiret ne dit rien de l'écran : l'étape n'est pas exigée.
    """
    for ligne in bloc:
        m = IMPACT.match(SPAN.sub("", ligne))
        if m:
            valeur = m.group(1).strip().strip("`*").strip().rstrip(".").strip().lower()
            return not _vide(valeur) and RIEN.match(valeur) is None
    return False


def a_maquette(entree: list[str]) -> bool:
    """Vrai si l'entrée de journal de l'étape porte sa puce « Maquette » (le rendu de l'écran)."""
    return any(MAQUETTE.match(SPAN.sub("", ligne)) for ligne in entree)


def a_effets(entree: list[str]) -> bool:
    """Vrai si l'entrée de journal de l'étape porte sa puce « Effets » (ce qu'elle touche ailleurs)."""
    return any(EFFETS.match(SPAN.sub("", ligne)) for ligne in entree)


def _nom_champ(brut: str) -> str:
    if brut.startswith("Commit"):
        return "Commit"
    if brut.startswith("D"):
        return "Découvertes"
    return brut


def champs(bloc: list[str]) -> dict[str, str]:
    """Valeur de chaque champ du journal (première occurrence) ; une valeur va jusqu'à la clé suivante."""
    trouves: dict[str, str] = {}
    for ligne in bloc:
        cles = list(CHAMP.finditer(ligne))
        for i, m in enumerate(cles):
            fin = cles[i + 1].start() if i + 1 < len(cles) else len(ligne)
            trouves.setdefault(_nom_champ(m.group(1)), ligne[m.end():fin].strip())
    return trouves


def verdict(valeur: str) -> tuple[str | None, str]:
    """(mot, raison) : mot vaut « verified », « unverifiable », ou None (absent, hors vocabulaire)."""
    m = VERDICT.match(valeur)
    if m is None:
        return None, ""
    tiret = TIRET.match(m.group(2))
    return m.group(1), (tiret.group(1).strip() if tiret else "")


def tours_annonces(entree: list[str]) -> list[int]:
    """Nombres de tours annoncés par les puces « Revue » de l'entrée (forme en gras ou ancienne)."""
    return [int(m.group(1)) for m in (TOURS.match(SPAN.sub("", ligne)) for ligne in entree) if m]


def _sans_accents(texte: str) -> str:
    """Minuscules sans accents : « écartée » et « ecartee » se comparent de la même façon."""
    decompose = unicodedata.normalize("NFD", texte.lower())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def ecartee(entree: list[str]) -> bool:
    """Vrai si l'étape a été écartée, jamais jouée : verdict « unverifiable » et « écartée » dans l'entrée.

    Le verdict seul ne suffit pas : une étape non prouvée pour une autre raison reste contrôlée.
    """
    mot, _ = verdict(champs(entree).get("Verdict", ""))
    return mot == "unverifiable" and ECARTEE.search(_sans_accents("\n".join(entree))) is not None


def _etiquette(numero: str) -> str:
    return f"Étape {numero}"


def _doublons(blocs: list[tuple[str, list[str]]]) -> list[str]:
    compte = Counter(numero for numero, _ in blocs)
    return [f"{_etiquette(n)} : en double dans « Exécution » ({c} fois)"
            for n, c in compte.items() if c > 1]


def controler_avant(texte: str) -> tuple[list[str], list[str], int]:
    blocs = lire_chapitre(texte)
    defauts = [f"{_etiquette(n)} : pas de preuve de fin"
               for n, bloc in blocs if _vide(preuve_de_fin(bloc, n))]
    defauts += _doublons(blocs)
    return defauts, [], len(dict.fromkeys(n for n, _ in blocs))


def controler_apres(texte: str) -> tuple[list[str], list[str], int]:
    blocs = lire_chapitre(texte)
    journal = lire_journal(texte)
    defauts = _doublons(blocs)
    non_prouvees: list[str] = []
    numeros = list(dict.fromkeys(n for n, _ in blocs))
    # Adoption progressive : la puce « Effets » n'est exigée qu'à partir de la première étape,
    # dans l'ordre du journal, qui la porte, et pour toutes les suivantes. Les étapes jouées avant
    # l'adoption ne sont pas contrôlées : on ne remplit pas après coup des « aucun » jamais vérifiés.
    rangs = {n: i for i, n in enumerate(journal)}
    premier_effets = min((rangs[n] for n, entrees_ in journal.items()
                          if any(a_effets(b) for b in entrees_)), default=None)
    # Première occurrence de chaque étape, comme pour le journal : la Relecture lue dans le chapitre
    # (une étape écrite deux fois est déjà un défaut, _doublons). Elle vient de la puce de l'étape,
    # à défaut du tableau de tête (Q2). Sans l'une ni l'autre et sans puce d'impact, la valeur est
    # « étape » : la revue est exigée par défaut, le contrôle ne s'éteint pas sans rien dire.
    tableau = lire_tableau(texte)
    relues = {}
    for n, bloc in blocs:
        valeur = relecture(bloc) or tableau.get(n, "")
        if not valeur and not a_impact(bloc):
            valeur = "étape"
        relues.setdefault(n, valeur)
    # Même règle pour l'« Impact fonctionnel » : un écart d'impact à l'écran exige une Maquette.
    ecran = {}
    for n, bloc in blocs:
        ecran.setdefault(n, exige_maquette(bloc))
    for numero in numeros:
        etiq = _etiquette(numero)
        entrees = journal.get(numero, [])
        if not entrees:
            defauts.append(f"{etiq} : pas d'entrée de journal")
            continue
        if len(entrees) > 1:
            defauts.append(f"{etiq} : deux entrées de journal")
        val = champs(entrees[0])
        for nom, coquille in (("Preuve", _vide), ("Commit", _tiret_ou_vide),
                              ("Découvertes", _tiret_ou_vide)):
            if coquille(val.get(nom, "")):
                defauts.append(f"{etiq} : pas de {nom}")
        # Une étape écartée (jamais jouée) n'a ni revue, ni rendu d'écran, ni effet à déclarer.
        est_ecartee = ecartee(entrees[0])
        for tours in tours_annonces(entrees[0]):
            if tours > BORNE_TOURS:
                defauts.append(f"{etiq} : Revue annonce {tours} tours, au-delà de la borne de "
                               f"{BORNE_TOURS} (revue.md, « La borne »)")
        if (_relue_seule(relues.get(numero, "")) and not est_ecartee
                and not any(REVUE.match(l) for l in entrees[0])):
            defauts.append(f"{etiq} : Relecture « étape » sans ligne Revue")
        if ecran.get(numero) and not est_ecartee and not a_maquette(entrees[0]):
            defauts.append(f"{etiq} : impact à l'écran sans puce Maquette")
        if (premier_effets is not None and rangs[numero] >= premier_effets
                and not est_ecartee and not a_effets(entrees[0])):
            defauts.append(f"{etiq} : pas de puce Effets")
        mot, raison = verdict(val.get("Verdict", ""))
        if mot is None:
            defauts.append(f"{etiq} : Verdict absent ou hors vocabulaire")
        elif mot == "unverifiable":
            if re.search(r"\w", raison):
                non_prouvees.append(f"non prouvée : {etiq} — {raison}")
            else:
                defauts.append(f"{etiq} : unverifiable sans raison")
    return defauts, non_prouvees, len(numeros)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("page")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--avant", action="store_true",
                      help="chaque étape a une preuve de fin")
    mode.add_argument("--apres", action="store_true",
                      help="chaque étape a une entrée de journal prouvée")
    a = ap.parse_args(argv)
    try:
        texte = normaliser(Path(a.page).read_text(encoding="utf-8"))
        if a.avant:
            defauts, non_prouvees, n = controler_avant(texte)
        else:
            defauts, non_prouvees, n = controler_apres(texte)
    except (OSError, ValueError, Illisible) as e:
        print(f"illisible : {e}", file=sys.stderr)
        return 2
    for ligne in [*defauts, *non_prouvees]:
        print(ligne)
    if defauts:
        return 1
    if non_prouvees:
        return 3
    if a.avant:
        print(f"avant : {n} étape(s), toutes ont une preuve de fin")
    else:
        print(f"apres : {n} étape(s), toutes verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
