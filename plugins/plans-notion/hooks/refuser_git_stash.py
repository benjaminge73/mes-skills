#!/usr/bin/env python3
"""Hook PreToolUse (Bash) : refuse toute commande ``git stash``, sous aucune forme.

La pile de stash est partagée entre toutes les sessions et tous les worktrees
du poste : un ``pop`` malheureux récupère le travail d'une autre session. Le
hook refuse donc ``git stash`` (``push``, ``pop``, ``apply``, ``list``…), y
compris derrière ``git -C <chemin>``, après un ``&&``, sur une ligne suivante,
et derrière un mot de tête qui ne change pas la commande : chemin absolu
(``/usr/bin/git``), affectation (``GIT_DIR=x``), ``command``, ``env``, ``sudo``,
``time``, ``nohup``, ``exec``, ``xargs``, ``then``, ``do``, ``else``, ``{``, ``!``.

Le hook lit sur stdin le JSON de Claude Code (``tool_name``, ``tool_input``).
Refus : code 2 et motif sur stderr. Permis : code 0, sans sortie.

Le découpage reprend celui de ``refuser_no_verify.py`` (commande découpée avec
``shlex``, segments séparés par les opérateurs), avec deux différences. Un saut
de ligne sépare aussi deux commandes, ce que ``shlex`` seul ne fait pas. Et le
corps d'un heredoc (``<<MOT`` … ligne ``MOT``, ``<<-MOT`` admis avec tabulations
de tête) n'est pas lu comme une commande : c'est du texte, un fichier ou un message.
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
OPTIONS_GIT_AVEC_VALEUR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
# Mots de tête qui précèdent la vraie commande sans la changer : on les saute.
PREFIXES = {"command", "env", "sudo", "time", "nohup", "exec", "xargs",
            "then", "do", "else", "{", "!"}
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


def _heredocs_ouverts(ligne: str, etat: dict) -> list[tuple[str, bool]]:
    """Heredocs ouverts par la ligne, hors guillemets et hors commentaire.

    Rend ``(terminateur, tirets)`` dans l'ordre. ``etat`` porte l'état des
    guillemets d'une ligne à l'autre, car un message peut couvrir plusieurs lignes.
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
        elif ligne.startswith("<<<", j):  # here-string, pas un heredoc
            j += 3
        elif ligne.startswith("<<", j):
            m = DEBUT_HEREDOC.match(ligne, j)
            if m:
                ouverts.append((m.group(3), m.group(1) == "-"))
                j = m.end()
            else:
                j += 2
        else:
            j += 1
    return ouverts


def _sans_corps_de_heredoc(commande: str) -> str:
    """Commande sans les lignes de corps de heredoc (la ligne d'ouverture reste)."""
    lignes = commande.split("\n")
    gardees = []
    etat = {"simple": False, "double": False, "bq": False}
    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        gardees.append(ligne)
        i += 1
        for terminateur, tirets in _heredocs_ouverts(ligne, etat):
            while i < len(lignes):
                corps = lignes[i]
                i += 1
                if (corps.lstrip("\t") if tirets else corps) == terminateur:
                    break
    return "\n".join(gardees)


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
    """Commande prête à découper : ``$'…'`` décodé, corps de heredoc retiré.

    C'est l'entrée de ``_segments`` pour tout appelant : le décodage doit précéder le
    découpage, sans quoi ``$''pnpm`` lit « $ » puis « pnpm » comme le mot « $pnpm ».
    """
    return _sans_corps_de_heredoc(_sans_dollar_apostrophe(commande))


def _segments(commande: str) -> list[list[str]]:
    # Le saut de ligne est un séparateur de commandes : il est donc lexé comme
    # ponctuation, et non comme un blanc ignoré par shlex. Les chevrons « <> » sont
    # aussi ponctuation : sans eux, « git stash>/dev/null » ne fait qu'un seul mot.
    # Les commentaires sont effacés avant (``_sans_commentaires``) : le « # » de shlex
    # est donc désactivé, il avalerait sinon le saut de ligne ou le reste de la commande.
    lexer = shlex.shlex(_sans_commentaires(commande), posix=True, punctuation_chars="();<>&|\n")
    lexer.whitespace_split = True
    lexer.whitespace = " \t\r"
    lexer.commenters = ""
    segments, courant = [], []
    for mot in lexer:
        if mot in SEPARATEURS or (mot and set(mot) <= set("&|;()\n")):
            segments.append(courant)
            courant = []
        else:
            courant.append(mot)
    segments.append(courant)
    return [s for s in segments if s]


def _index_de_la_commande(mots: list[str]) -> int:
    """Index du premier mot qui n'est ni un préfixe, ni une affectation, ni une option."""
    i = 0
    while i < len(mots) and (mots[i] in PREFIXES or mots[i].startswith("-")
                             or AFFECTATION.match(mots[i])):
        i += 1
    return i


def _est_un_git_stash(mots: list[str]) -> bool:
    i = _index_de_la_commande(mots)
    # Le nom de base compte : « /usr/bin/git » est git.
    if i >= len(mots) or posixpath.basename(mots[i]) != "git":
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
        refus = any(_est_un_git_stash(s) for s in _segments(_analysable(commande)))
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
