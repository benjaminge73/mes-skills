#!/usr/bin/env python3
"""Hook PreToolUse (Bash) : refuse toute commande ``git stash``, sous aucune forme.

La pile de stash est partagée entre toutes les sessions et tous les worktrees
du poste : un ``pop`` malheureux récupère le travail d'une autre session. Le
hook refuse donc ``git stash`` (``push``, ``pop``, ``apply``, ``list``…), y
compris derrière ``git -C <chemin>``, après un ``&&``, sur une ligne suivante,
et derrière un mot de tête qui ne change pas la commande : chemin absolu
(``/usr/bin/git``), affectation (``GIT_DIR=x``), ``command``, ``env``, ``sudo``,
``time``, ``nohup``, ``exec``, ``xargs``, ``then``, ``do``, ``else``, ``if``,
``elif``, ``while``, ``until``, ``{``, ``!``, ``timeout DURÉE``, et la forme à
tiret ``git-stash``.

Le hook lit sur stdin le JSON de Claude Code (``tool_name``, ``tool_input``).
Refus : code 2 et motif sur stderr. Permis : code 0, sans sortie.

La lecture complète (``segments_a_juger``) est celle des deux gardes git : elle lit
ce que bash exécute dans la commande. Le corps d'un heredoc n'est pas lu quand la
commande qui le porte lit du texte (``cat``, ``git commit -F -``…) ; ``bash <<EOF`` et
``node <<EOF`` exécutent leur corps, qui est lu à part. Le terminateur d'un heredoc
se repère sur la ligne brute, comme le fait bash. Une barre oblique suivie d'un saut
de ligne est une continuation, effacée dans le texte lu comme le fait bash. Les
substitutions ``$(…)``, ``<(…)``, ``>(…)`` et les apostrophes inverses sont lues à
part, même entre guillemets, car ``shlex`` y voit un seul mot. Une redirection
(``2>/dev/null``) n'est ni une commande ni une sous-commande : sa cible est sautée.
Un texte qui ne se découpe pas ne fait pas passer les autres : il est relu ligne à
ligne, et seules les lignes illisibles sont ignorées.

Le découpage ``_segments(…)`` et ``_analysable(…)`` appelés sans drapeau gardent le
comportement d'avant l'étape 4 : ``jeton_lourd.py`` s'en sert, et ne doit pas changer.

Et la forme ANSI-C ``$'…'`` de bash, que ``shlex`` ne lit pas, est décodée avant le
découpage : ``$'git' stash`` est donc refusé comme ``git stash``. Un commentaire
(``#`` en début de mot, hors citation) est effacé avant le découpage, jusqu'au saut
de ligne, qui reste : ``echo x # y`` puis ``git stash`` sur la ligne suivante refuse.
Dans une substitution par apostrophes inverses, le commentaire s'arrête à la fermeture
de celle-ci : ``echo `x #`; git stash`` refuse, comme dans bash.

Limites, écrites ici parce que c'est un garde-fou, pas un pare-feu :
- non vu : un contournement par ``bash -c "git stash"``, ``eval``, un alias,
  une fonction du shell, ou une option qui prend une valeur après un préfixe
  (``sudo -u root git stash``) ;
- le balayage d'une substitution ``$( … )`` ne gère pas le ``)`` d'un ``case … in x)`` :
  son corps s'arrête alors trop tôt ;
- le balayage des substitutions ne connaît pas la forme ``$'…'`` : une apostrophe qu'elle
  contient (``echo $'\\'' "$(git stash)"``) le fait se tromper de citation, et la substitution
  qui suit n'est pas vue ;
- une substitution vide en guise de sous-commande (``git $() stash``, ``git $() commit -n``)
  n'est pas refusée : git, puis rien, puis la sous-commande ;
- un heredoc jamais terminé avale le reste du texte : rien n'est refusé après lui ;
- au moindre doute (JSON ou commande illisible), le hook laisse passer plutôt que
  de bloquer une session.
"""
from __future__ import annotations

import importlib.util
import json
import posixpath
import re
import shlex
import sys
from pathlib import Path

SEPARATEURS = {"&&", "||", ";", "|", "&", "\n", "(", ")"}
# Ce qui précède un « # » pour qu'il ouvre un commentaire, comme dans bash : un blanc, un
# saut de ligne ou un métacaractère. Partagée par les trois passes qui lisent les commentaires
# (heredocs, $'…', découpage) : une liste différente de l'une à l'autre laisse passer une
# ligne que bash tient pour un commentaire. Pas de « \r » : pour bash, ce n'est pas un blanc.
AVANT_UN_COMMENTAIRE = " \t\n;&|()<>"
# Options de git qui prennent une valeur dans le mot suivant (git -C dir stash).
OPTIONS_GIT_AVEC_VALEUR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path",
                           "--attr-source"}
# Mots de tête qui précèdent la vraie commande sans la changer : on les saute.
PREFIXES = {"command", "env", "sudo", "time", "nohup", "exec", "xargs",
            "then", "do", "else", "if", "elif", "while", "until", "{", "!"}
# « timeout [option…] DURÉE commande » : la durée est un argument positionnel, à sauter.
OPTIONS_TIMEOUT_AVEC_VALEUR = {"-k", "-s", "--kill-after", "--signal"}
# Consommateurs de texte connus : leur heredoc est un fichier ou un message, pas une suite de
# commandes. Tout autre programme (shell, ssh, timeout, ksh, un inconnu) lit le corps.
CONSOMMATEURS = {"cat", "tee", "git", "gh", "python", "python3", "jq", "grep", "sed", "awk"}
AFFECTATION = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
# « <<MOT », « <<-MOT », « <<'MOT' », « <<"MOT" » : le mot est le terminateur du corps.
DEBUT_HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
# Échappements de la forme ANSI-C « $'…' » de bash (shlex ne la connaît pas).
ECHAPPEMENT_ANSI_C = re.compile(r"\\(x[0-9A-Fa-f]{1,2}|[0-7]{1,3}|u[0-9A-Fa-f]{1,4}"
                                r"|U[0-9A-Fa-f]{1,8}|.)", re.DOTALL)
ECHAPPEMENTS_SIMPLES = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f",
                        "n": "\n", "r": "\r", "t": "\t", "v": "\v", "\\": "\\",
                        "'": "'", '"': '"', "?": "?"}

MOTIF = ("Refusé : `git stash` est interdit sous toutes ses formes. La pile de stash est "
         "partagée entre tous les worktrees et toutes les sessions du poste : un autre "
         "exécutant peut la dépiler et emporter ton travail, ou récupérer le sien à ta place. "
         "Pour mettre du travail de côté, fais un commit WIP (`git commit -m \"WIP: …\"`) ; "
         "pour voir un état antérieur sans toucher au tien, `git worktree add --detach "
         "<tmp> <sha>`.")


def _fin_du_commentaire(commande: str, i: int, bq: bool) -> int:
    """Index où s'arrête le commentaire commencé en ``i`` (ce caractère n'est pas consommé).

    C'est le saut de ligne. Mais un ``#`` situé dans une substitution par apostrophes
    inverses ouverte avant lui ne commente que jusqu'à la fermeture de celle-ci : bash
    lit la commande qui suit. ``bq`` dit si cette substitution est ouverte.
    """
    fins = [f for f in (commande.find("\n", i), commande.find("`", i) if bq else -1) if f >= 0]
    return min(fins) if fins else len(commande)


def _fin_de_larithmetique(ligne: str, j: int) -> int:
    """Index juste après la parenthèse qui ferme « (( » ou « $(( » ouvert en ``j``.

    Entre ces parenthèses, « << » est un décalage (``$((1<<n))``), pas un heredoc. Sans
    fermeture sur la ligne, la fin de la ligne.
    """
    k = j + 1 if ligne[j] == "$" else j  # le premier « ( » de « (( »
    profondeur = 0
    while k < len(ligne):
        if ligne[k] == "(":
            profondeur += 1
        elif ligne[k] == ")":
            profondeur -= 1
            if profondeur == 0:
                return k + 1
        k += 1
    return len(ligne)


def _heredocs_ouverts(ligne: str, etat: dict, complet: bool = False) -> list[tuple[str, bool, bool]]:
    """Heredocs ouverts par la ligne, hors guillemets et hors commentaire.

    Rend ``(terminateur, tirets, cite)`` dans l'ordre ; ``cite`` dit si le délimiteur est cité. ``etat`` porte l'état des
    guillemets d'une ligne à l'autre, car un message peut couvrir plusieurs lignes.
    ``complet`` : dans ``$((…))`` et ``((…))``, « << » est un décalage, pas un heredoc.
    Sans ce drapeau, le comportement d'avant l'étape 4, que ``jeton_lourd.py`` garde.
    """
    ouverts = []
    j = 0
    while j < len(ligne):
        c = ligne[j]
        if etat["simple"]:
            etat["simple"] = c != "'"
            j += 1
        elif c == "\\":
            j += 2
        elif etat["double"]:
            etat["double"] = c != '"'
            j += 1
        elif c == "#" and (j == 0 or ligne[j - 1] in AVANT_UN_COMMENTAIRE):
            if not etat["bq"]:
                break  # commentaire : le reste de la ligne n'ouvre rien
            j = _fin_du_commentaire(ligne, j, True)  # dans une substitution : jusqu'à la fermeture
        elif c == "`":
            etat["bq"] = not etat["bq"]
            j += 1
        elif c == "'":
            etat["simple"] = True
            j += 1
        elif c == '"':
            etat["double"] = True
            j += 1
        elif complet and (ligne.startswith("$((", j) or ligne.startswith("((", j)):
            j = _fin_de_larithmetique(ligne, j)
        elif ligne.startswith("<<<", j):  # here-string, pas un heredoc
            j += 3
        elif ligne.startswith("<<", j):
            m = DEBUT_HEREDOC.match(ligne, j)
            if m:
                ouverts.append((m.group(3), m.group(1) == "-", m.group(2) != ""))
                j = m.end()
            else:
                j += 2
        else:
            j += 1
    return ouverts


def _sans_corps_de_heredoc(commande: str) -> str:
    """Commande sans les lignes de corps de heredoc (la ligne d'ouverture reste). Avant l'étape 4."""
    lignes = commande.split("\n")
    gardees = []
    etat = {"simple": False, "double": False, "bq": False}
    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        gardees.append(ligne)
        i += 1
        for terminateur, tirets, _cite in _heredocs_ouverts(ligne, etat):
            while i < len(lignes):
                corps = lignes[i]
                i += 1
                if (corps.lstrip("\t") if tirets else corps) == terminateur:
                    break
    return "\n".join(gardees)


def _sequences(ligne: str) -> list[tuple[list[str], bool]]:
    """Séquences d'une ligne : (mots, suivie d'un tube ``|``). Lève ValueError si le découpage échoue."""
    lexer = shlex.shlex(_sans_commentaires(ligne), posix=True, punctuation_chars="();<>&|\n")
    lexer.whitespace_split = True
    lexer.whitespace = " \t\r"
    lexer.commenters = ""
    sequences, courant = [], []
    for mot in lexer:
        if mot in ("|", "|&"):
            sequences.append((courant, True))
            courant = []
        elif mot in SEPARATEURS or (mot and set(mot) <= set("&|;()\n")):
            sequences.append((courant, False))
            courant = []
        else:
            courant.append(mot)
    sequences.append((courant, False))
    return [(mots, tube) for mots, tube in sequences if mots]


def _consommateur(mots: list[str]) -> bool:
    i = _index_de_la_commande(mots)  # saute préfixes, affectations, options
    return i < len(mots) and posixpath.basename(mots[i]) in CONSOMMATEURS


def _lu_le_corps(ligne: str) -> bool:
    """Vrai si le corps du heredoc ouvert sur cette ligne est lu. Défaut : lu.

    Il n'est retiré que si la commande qui porte le « << » est un consommateur connu, et
    si sa sortie ne va pas par tube vers autre chose. Doute (découpage en erreur, « << »
    introuvable sur la ligne) : lu.
    """
    try:
        sequences = _sequences(ligne)
    except ValueError:  # guillemets fermés sur une autre ligne : le corps est lu
        return True
    portent = [k for k, (mots, _) in enumerate(sequences) if "<<" in mots]
    if not portent:
        return True
    for k in portent:
        mots, tube = sequences[k]
        if not _consommateur(mots):
            return True
        if tube and (k + 1 >= len(sequences) or not _consommateur(sequences[k + 1][0])):
            return True  # la sortie du consommateur part vers un autre programme
    return False


def _decoder_ansi_c(brut: str) -> str:
    """Contenu d'un ``$'…'`` décodé comme bash le fait (``\\'``, ``\\n``, ``\\x41``…)."""
    def remplacer(m: re.Match) -> str:
        s = m.group(1)
        if s[0] in "xuU" and len(s) > 1:
            return chr(int(s[1:], 16))
        if s[0] in "01234567":
            return chr(int(s, 8))
        return ECHAPPEMENTS_SIMPLES.get(s, "\\" + s)
    return ECHAPPEMENT_ANSI_C.sub(remplacer, brut)


def _fin_de_citation_ansi_c(commande: str, j: int) -> int | None:
    """Index du ``'`` qui ferme un ``$'…'`` commencé avant ``j``, ou None si jamais fermé."""
    while j < len(commande):
        if commande[j] == "\\":
            j += 2
        elif commande[j] == "'":
            return j
        else:
            j += 1
    return None


def _sans_dollar_apostrophe(commande: str) -> str:
    """Commande où chaque ``$'…'`` devient une chaîne ``'…'`` que shlex lit comme bash.

    shlex ne connaît pas cette forme : son ``\\'`` ferme la citation trop tôt et le
    découpage lève ValueError (le hook passait alors avec le code 0). Hors citation,
    ``#`` en début de mot ouvre un commentaire, comme dans ``_heredocs_ouverts``.
    Une forme jamais fermée est laissée telle quelle.
    """
    sortie, etat = [], {"simple": False, "double": False, "bq": False}
    i = 0
    while i < len(commande):
        c = commande[i]
        if etat["simple"]:
            etat["simple"] = c != "'"
            sortie.append(c)
            i += 1
        elif c == "\\":
            sortie.append(commande[i:i + 2])
            i += 2
        elif etat["double"]:
            etat["double"] = c != '"'
            sortie.append(c)
            i += 1
        elif c == "#" and (i == 0 or commande[i - 1] in AVANT_UN_COMMENTAIRE):
            fin = _fin_du_commentaire(commande, i, etat["bq"])
            sortie.append(commande[i:fin])
            i = fin
        elif c == "`":
            etat["bq"] = not etat["bq"]
            sortie.append(c)
            i += 1
        elif commande.startswith('$"', i):
            # « $"…" » est « "…" » pour bash (traduction de chaîne) : le « $ » tombe, la
            # citation double reste, et shlex la lit comme bash.
            i += 1
        elif commande.startswith("$'", i) and (fin := _fin_de_citation_ansi_c(commande, i + 2)) is not None:
            try:
                contenu = _decoder_ansi_c(commande[i + 2:fin])
            except (ValueError, OverflowError):  # point de code hors Unicode : on garde le brut
                contenu = commande[i + 2:fin]
            sortie.append(shlex.quote(contenu))
            i = fin + 1
        else:
            if c == "'":
                etat["simple"] = True
            elif c == '"':
                etat["double"] = True
            sortie.append(c)
            i += 1
    return "".join(sortie)


def _sans_commentaires(commande: str) -> str:
    """Commande où chaque commentaire est effacé, son saut de ligne conservé.

    Un commentaire commence à un ``#`` en début de mot, hors citation (après un
    caractère de ``AVANT_UN_COMMENTAIRE``, ou en tête de commande), comme dans bash.
    Un ``#`` collé à un mot (``a#b``) n'en est pas un.
    shlex, lui, ouvre un commentaire dès un ``#`` dans un mot et avale la fin de la
    ligne, saut de ligne compris : ``echo a#b; git stash`` perdait le ``git stash``.
    """
    sortie, etat = [], {"simple": False, "double": False, "bq": False}
    i = 0
    while i < len(commande):
        c = commande[i]
        if etat["simple"]:
            etat["simple"] = c != "'"
            sortie.append(c)
            i += 1
        elif c == "\\":
            sortie.append(commande[i:i + 2])
            i += 2
        elif etat["double"]:
            etat["double"] = c != '"'
            sortie.append(c)
            i += 1
        elif c == "#" and (i == 0 or commande[i - 1] in AVANT_UN_COMMENTAIRE):
            # Le saut de ligne reste, il sépare ; la fermeture d'une substitution aussi.
            i = _fin_du_commentaire(commande, i, etat["bq"])
        elif c == "`":
            etat["bq"] = not etat["bq"]
            sortie.append(c)
            i += 1
        else:
            if c == "'":
                etat["simple"] = True
            elif c == '"':
                etat["double"] = True
            sortie.append(c)
            i += 1
    return "".join(sortie)


def _analysable(commande: str) -> str:
    """Commande prête à découper, comme avant l'étape 4 : ``$'…'`` décodé, corps de heredoc retiré.

    C'est ce que lit ``jeton_lourd.py``, sans argument. Les gardes passent par
    ``segments_a_juger``, qui lit aussi les corps et les substitutions. Le décodage doit
    précéder le découpage, sans quoi ``$''pnpm`` lit « $ » puis « pnpm » comme le mot « $pnpm ».
    """
    return _sans_corps_de_heredoc(_sans_dollar_apostrophe(commande))


def _sans_continuation(texte: str) -> str:
    """Texte où « barre oblique + saut de ligne » est effacé, comme bash le fait.

    Hors apostrophes simples, et hors commentaire : dans un commentaire, la barre oblique
    n'a aucun effet pour bash, le saut de ligne qui suit termine le commentaire.
    """
    sortie, simple, double, i = [], False, False, 0
    while i < len(texte):
        c = texte[i]
        if simple:
            simple = c != "'"
            sortie.append(c)
            i += 1
        elif c == "\\" and texte.startswith("\n", i + 1):
            i += 2  # continuation : ni caractère, ni séparateur
        elif c == "\\":
            sortie.append(texte[i:i + 2])
            i += 2
        elif double:
            double = c != '"'
            sortie.append(c)
            i += 1
        elif c == "#" and (i == 0 or texte[i - 1] in AVANT_UN_COMMENTAIRE):
            fin = _fin_du_commentaire(texte, i, False)
            sortie.append(texte[i:fin])
            i = fin
        else:
            if c == "'":
                simple = True
            elif c == '"':
                double = True
            sortie.append(c)
            i += 1
    return "".join(sortie)


def _barre_de_continuation(ligne: str) -> bool:
    """Vrai si la ligne finit par une barre oblique non échappée, donc suivie d'une continuation."""
    return (len(ligne) - len(ligne.rstrip("\\"))) % 2 == 1


def _lecture_complete(texte: str) -> tuple[str, list[str], list[str]]:
    """Texte déjà décodé, séparé en ce qu'il exécute : le texte lu, les corps de heredoc lus, les corps développés.

    Un corps « développé » est celui d'un heredoc au délimiteur non cité que la commande ne lit
    pas comme une commande (``cat <<EOF``) : bash n'y lance rien, sauf ses ``$(…)`` et ses
    apostrophes inverses. Un corps au délimiteur cité n'est que du texte : il n'est rendu nulle part.

    Les terminateurs se repèrent sur les lignes brutes, comme bash : une barre oblique en fin
    de corps ne recolle pas le terminateur. Un corps n'est lu que si la commande qui le porte
    n'est pas un consommateur de texte (``_lu_le_corps``) ; il se lit alors à part, comme une
    commande. La continuation n'est effacée que dans le texte lu, corps lus compris.
    """
    lignes = texte.split("\n")
    principal, corps, developpes = [], [], []
    etat = {"simple": False, "double": False, "bq": False}
    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        principal.append(ligne)
        i += 1
        ouverts = _heredocs_ouverts(ligne, etat, complet=True)
        lu = bool(ouverts) and _lu_le_corps(ligne)
        for terminateur, tirets, cite in ouverts:
            bloc = []
            while i < len(lignes):
                ligne_corps = lignes[i]
                i += 1
                # Délimiteur non cité : bash recolle « \⏎ » avant de comparer le terminateur.
                # Cité : le terminateur est la ligne brute.
                while not cite and _barre_de_continuation(ligne_corps) and i < len(lignes):
                    ligne_corps = ligne_corps[:-1] + lignes[i]
                    i += 1
                if (ligne_corps.lstrip("\t") if tirets else ligne_corps) == terminateur:
                    break
                bloc.append(ligne_corps)
            if lu:
                corps.append("\n".join(bloc))
            elif not cite:
                developpes.append("\n".join(bloc))
    return _sans_continuation("\n".join(principal)), corps, developpes


def _lire(texte: str) -> tuple[list[str], list[str]]:
    """Ce qu'un texte décodé fait exécuter : ses textes lus (le texte, puis chaque corps lu, récursivement)
    et ses corps développés (``_lecture_complete``)."""
    principal, corps, developpes = _lecture_complete(texte)
    textes = [principal]
    for bloc in corps:
        sous_textes, sous_developpes = _lire(bloc)
        textes += sous_textes
        developpes += sous_developpes
    return textes, developpes


def _fin_de_la_citation_double(commande: str, j: int) -> int:
    """Index juste après le « " » qui ferme une citation double ouverte juste avant ``j``."""
    while j < len(commande):
        c = commande[j]
        if c == "\\":
            j += 2
        elif c == '"':
            return j + 1
        elif commande.startswith("$(", j):
            j = _fin_de_la_substitution(commande, j + 2) + 1
        else:
            j += 1
    return len(commande)


def _fin_de_la_substitution(commande: str, j: int) -> int:
    """Index du « ) » qui ferme une substitution ``$(`` (ou ``<(``, ``>(``) ouverte juste avant ``j``.

    Un « # » en début de mot commente jusqu'au saut de ligne, « ) » compris, comme dans bash et
    comme ``_sans_commentaires`` : les deux balayages doivent trouver la même fin. Fin du texte
    si la substitution ne se ferme jamais.
    """
    profondeur = 1
    while j < len(commande):
        c = commande[j]
        if c == "\\":
            j += 2
        elif c == "'":
            fin = commande.find("'", j + 1)
            if fin < 0:
                return len(commande)
            j = fin + 1
        elif c == '"':
            j = _fin_de_la_citation_double(commande, j + 1)
        elif c == "#" and commande[j - 1] in AVANT_UN_COMMENTAIRE:
            j = _fin_du_commentaire(commande, j, False)  # commentaire : le « ) » qu'il cite ne ferme rien
        elif c == "(":
            profondeur += 1
            j += 1
        elif c == ")":
            profondeur -= 1
            if profondeur == 0:
                return j
            j += 1
        else:
            j += 1
    return len(commande)


def _substitutions(commande: str, heredoc: bool = False) -> list[str]:
    """Corps des substitutions de ``commande`` de premier niveau : ``$(…)``, ``<(…)``, ``>(…)``, apostrophes inverses.

    shlex lit ``"…"`` comme un seul mot : un ``$(git stash)`` entre guillemets n'apparaît
    dans aucun segment, alors que bash l'exécute. Chaque corps est donc rendu à part. Entre
    apostrophes simples, rien n'est une substitution ; entre guillemets doubles, ``<(`` et
    ``>(`` sont du texte. Les imbriquées se trouvent en relisant chaque corps (``_textes_a_lire``).
    ``heredoc`` : le texte est le corps d'un heredoc non cité, où les guillemets et les apostrophes
    sont du texte ordinaire, comme entre guillemets doubles sans qu'aucun ne les ferme.
    """
    corps, simple, double, i = [], False, heredoc, 0
    while i < len(commande):
        c = commande[i]
        if simple:
            simple = c != "'"
            i += 1
        elif c == "\\":
            i += 2
        elif c == '"' and not heredoc:
            double = not double
            i += 1
        elif c == "'" and not double:
            simple = True
            i += 1
        elif c == "#" and not double and (i == 0 or commande[i - 1] in AVANT_UN_COMMENTAIRE):
            i = _fin_du_commentaire(commande, i, False)  # commentaire : ce qu'il cite n'est pas lancé
        elif c in "<>" and not double and commande.startswith("(", i + 1):
            fin = _fin_de_la_substitution(commande, i + 2)
            corps.append(commande[i + 2:fin])
            i = fin + 1
        elif commande.startswith("$(", i) and not commande.startswith("$((", i):
            fin = _fin_de_la_substitution(commande, i + 2)
            corps.append(commande[i + 2:fin])
            i = fin + 1
        elif c == "`":
            fin = commande.find("`", i + 1)
            if fin < 0:
                fin = len(commande)
            corps.append(commande[i + 1:fin])
            i = fin + 1
        else:
            i += 1
    return corps


def _textes_a_lire(commande: str) -> list[str]:
    """Chaque texte que bash exécute dans ``commande`` : le texte lu, ses corps lus, ses substitutions.

    Une substitution se lit à son tour comme une commande, avec les mêmes règles.
    """
    textes = _lire(_sans_dollar_apostrophe(commande))[0]
    # Les substitutions se cherchent dans le texte lu et les corps développés, jamais dans le corps
    # d'un heredoc cité : « <<'EOF' » ne fait rien développer, et une apostrophe d'un corps ne doit
    # pas fermer ce que le texte autour ouvre.
    lus, developpes = _lire(commande)
    for lu in lus:
        for sous in _substitutions(lu):
            textes += _textes_a_lire(sous)
    for developpe in developpes:
        for sous in _substitutions(developpe, heredoc=True):
            textes += _textes_a_lire(sous)
    return textes


def _sans_processus(texte: str) -> str:
    """Texte où chaque substitution de processus non citée (« <(…) », « >(…) ») devient le mot ``_PROC_``.

    Son corps ne se lit pas dans ce texte : il se lit à part (``_substitutions``). Le mot reste à sa
    place, d'argument ou de cible : dans « git < <(echo) stash », « stash » reste la sous-commande.
    Une ouverture jamais fermée reste telle quelle : elle n'avale pas le reste du texte (un
    « <( » dans des apostrophes inverses ne ferme jamais, et le texte qui suit doit rester lu).
    Un bloc entre apostrophes inverses fermées est recopié tel quel, sans chercher de « <( » dedans :
    son contenu est lu à part (``_substitutions``), et un « ) » après le backtick ne ferme pas une
    substitution ouverte à l'intérieur.
    """
    sortie, simple, double, i = [], False, False, 0
    while i < len(texte):
        c = texte[i]
        if simple:
            simple = c != "'"
            sortie.append(c)
            i += 1
        elif c == "\\":
            sortie.append(texte[i:i + 2])
            i += 2
        elif c == "`" and texte.find("`", i + 1) >= 0:  # bloc lu à part : recopié, sans « <( » à remplacer
            fin = texte.find("`", i + 1)
            sortie.append(texte[i:fin + 1])
            i = fin + 1
        elif double:
            double = c != '"'
            sortie.append(c)
            i += 1
        elif c == '"':
            double = True
            sortie.append(c)
            i += 1
        elif c == "'":
            simple = True
            sortie.append(c)
            i += 1
        elif c in "<>" and texte.startswith("(", i + 1):
            fin = _fin_de_la_substitution(texte, i + 2)
            if fin == len(texte):  # jamais fermée : ni remplacée, ni avalant le texte qui suit
                sortie.append(c)
                i += 1
            else:
                sortie.append(" _PROC_ ")
                i = fin + 1
        else:
            sortie.append(c)
            i += 1
    return "".join(sortie)


def _segments(commande: str, complet: bool = False) -> list[list[str]]:
    """Segments de ``commande`` séparés par les opérateurs, chacun en mots.

    ``complet`` : lecture des gardes (cible de redirection sautée, substitution de processus
    remplacée par un mot). Sans ce drapeau, le découpage d'avant l'étape 4 que
    ``jeton_lourd.py`` garde.
    """
    # Le saut de ligne est un séparateur de commandes : il est donc lexé comme
    # ponctuation, et non comme un blanc ignoré par shlex. Les chevrons « <> » sont
    # aussi ponctuation : sans eux, « git stash>/dev/null » ne fait qu'un seul mot.
    # Les commentaires sont effacés avant (``_sans_commentaires``) : le « # » de shlex
    # est donc désactivé, il avalerait sinon le saut de ligne ou le reste de la commande.
    texte = _sans_commentaires(commande)
    if complet:
        texte = _sans_processus(texte)
    lexer = shlex.shlex(texte, posix=True, punctuation_chars="();<>&|\n")
    lexer.whitespace_split = True
    lexer.whitespace = " \t\r"
    lexer.commenters = ""
    segments, courant = [], []
    if not complet:
        for mot in lexer:
            if mot in SEPARATEURS or (mot and set(mot) <= set("&|;()\n")):
                segments.append(courant)
                courant = []
            else:
                courant.append(mot)
    else:
        cible_attendue = False
        for mot in lexer:
            if cible_attendue and not _ponctuation(mot):
                # Cible d'une redirection (« > fichier ») : un nom de fichier, jamais une commande.
                cible_attendue = False
                continue
            cible_attendue = False
            if not _ponctuation(mot):
                courant.append(mot)
            elif "<" not in mot and ">" not in mot:
                segments.append(courant)
                courant = []
            else:
                # Redirection, éventuellement collée à un séparateur (« ;> »). « &> » est une
                # redirection, pas un « & » suivi de « > ».
                debut = 0 if mot[:2] in ("&>", "&<") else len(mot) - len(mot.lstrip("&|;()\n"))
                if debut:
                    segments.append(courant)
                    courant = []
                if courant and courant[-1].isdigit():  # le « 2 » de « 2> » : shlex l'a détaché
                    courant.pop()
                cible_attendue = True
    segments.append(courant)
    return [s for s in segments if s]


def _ponctuation(mot: str) -> bool:
    """Vrai pour un jeton fait de ponctuation shell (séparateur ou chevron), et non d'un mot."""
    return bool(mot) and set(mot) <= set("&|;()<>\n")


def segments_a_juger(commande: str) -> list[list[str]]:
    """Tous les segments que bash exécute dans ``commande``, lus en entier (``_textes_a_lire``).

    Un texte qui ne se découpe pas ne fait pas passer les autres : il est relu ligne à ligne,
    et seules les lignes qui ne se découpent pas sont ignorées.
    """
    segments = []
    for texte in _textes_a_lire(commande):
        try:
            segments += _segments(texte, complet=True)
        except ValueError:  # shlex : un guillemet ne se ferme pas dans ce texte
            for ligne in texte.split("\n"):
                try:
                    segments += _segments(ligne, complet=True)
                except ValueError:
                    continue
    return segments


def _apres_timeout(mots: list[str], i: int) -> int:
    """Index de la commande que lance le « timeout » en ``i`` : ses options, puis sa durée."""
    i += 1
    while i < len(mots) and mots[i].startswith("-"):
        i += 2 if mots[i] in OPTIONS_TIMEOUT_AVEC_VALEUR else 1
    return min(i + 1, len(mots))


def _index_de_la_commande(mots: list[str]) -> int:
    """Index du premier mot qui n'est ni un préfixe, ni une affectation, ni une option."""
    i = 0
    while i < len(mots):
        if posixpath.basename(mots[i]) == "timeout":
            i = _apres_timeout(mots, i)
        elif mots[i] in PREFIXES or mots[i].startswith("-") or AFFECTATION.match(mots[i]):
            i += 1
        else:
            break
    return i


def _est_un_git_stash(mots: list[str]) -> bool:
    i = _index_de_la_commande(mots)
    if i >= len(mots):
        return False
    # « git-stash » est la forme à tiret de « git stash ». Le nom de base compte : « /usr/bin/git » est git.
    if posixpath.basename(mots[i]) == "git-stash":
        return True
    if posixpath.basename(mots[i]) != "git":
        return False
    i += 1
    while i < len(mots) and mots[i].startswith("-"):
        i += 2 if mots[i] in OPTIONS_GIT_AVEC_VALEUR else 1
    return i < len(mots) and mots[i] == "stash"


def _journaliser(decision: str, motif: str, entree) -> None:
    """Écrit la décision au journal des hooks. Une panne du journal ne change ni le code ni le message."""
    try:
        spec = importlib.util.spec_from_file_location(
            "journal_hooks",
            Path(__file__).resolve().parents[1] / "skills" / "_partage" / "scripts" / "journal-hooks.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.journaliser("refuser_git_stash", "PreToolUse", decision, motif, entree)
    except Exception:  # journal absent ou cassé : le refus part tel quel
        return


def main() -> int:
    try:
        donnees = json.load(sys.stdin)
        if donnees.get("tool_name") != "Bash":
            return 0
        commande = donnees["tool_input"]["command"]
        refus = any(_est_un_git_stash(s) for s in segments_a_juger(commande))
    except Exception as erreur:  # garde-fou cassé : on ne bloque rien
        print(f"refuser_git_stash : entrée ignorée ({type(erreur).__name__}: {erreur})",
              file=sys.stderr)
        return 0
    if refus:
        _journaliser("refus", "git stash sous une forme refusée", donnees)
        print(MOTIF, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
