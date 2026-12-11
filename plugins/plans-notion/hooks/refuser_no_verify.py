#!/usr/bin/env python3
"""Hook PreToolUse (Bash) : refuse un ``git commit`` lancé avec ``--no-verify`` ou ``-n``.

Le hook lit sur stdin le JSON de Claude Code (``tool_name``, ``tool_input``).
Refus : code 2 et motif sur stderr. Permis : code 0, sans sortie.

L'option n'est cherchée que parmi les arguments du ``git commit`` lui-même
(commande découpée avec ``shlex``) : ni le texte d'un message, ni ``git log -n``
ne comptent. C'est un garde-fou, pas un pare-feu : au moindre doute (JSON ou
commande illisible), le hook laisse passer plutôt que de bloquer une session.
"""
from __future__ import annotations

import importlib.util
import json
import posixpath
import shlex
import sys
from pathlib import Path

# Options de git qui prennent une valeur dans le mot suivant (git -C dir commit).
OPTIONS_GIT_AVEC_VALEUR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
# Options de commit qui prennent une valeur : « -nm "x" » ou « -m -n » (message « -n »).
# -S / --gpg-sign : valeur facultative, collée ou après « = », jamais dans le mot suivant.
COURTES_AVEC_VALEUR = set("mFCc")
LONGUES_AVEC_VALEUR = {"--message", "--file", "--author", "--date", "--reuse-message",
                       "--reedit-message", "--fixup", "--squash", "--template",
                       "--cleanup", "--trailer"}

MOTIF = ("Refusé : `git commit` avec `--no-verify` (ou `-n`) contourne les hooks de "
         "pré-commit. Relance le commit sans cette option ; si un hook échoue, corrige "
         "la cause plutôt que de le sauter.")
# Consommateurs de texte connus : leur heredoc est un fichier ou un message, pas une suite de
# commandes. Tout autre programme (shell, ssh, timeout, ksh, un inconnu) lit le corps.
CONSOMMATEURS = {"cat", "tee", "git", "gh", "python", "python3", "jq", "grep", "sed", "awk"}


def _sequences(ligne: str, garde) -> list[tuple[list[str], bool]]:
    """Séquences d'une ligne : (mots, suivie d'un tube ``|``). Lève ValueError si le découpage échoue."""
    lexer = shlex.shlex(garde._sans_commentaires(ligne), posix=True, punctuation_chars="();<>&|\n")
    lexer.whitespace_split = True
    lexer.whitespace = " \t\r"
    lexer.commenters = ""
    sequences, courant = [], []
    for mot in lexer:
        if mot in ("|", "|&"):
            sequences.append((courant, True))
            courant = []
        elif mot in garde.SEPARATEURS or (mot and set(mot) <= set("&|;()\n")):
            sequences.append((courant, False))
            courant = []
        else:
            courant.append(mot)
    sequences.append((courant, False))
    return [(mots, tube) for mots, tube in sequences if mots]


def _consommateur(mots: list[str], garde) -> bool:
    i = garde._index_de_la_commande(mots)  # saute préfixes, affectations, options
    return i < len(mots) and posixpath.basename(mots[i]) in CONSOMMATEURS


def _lu_le_corps(ligne: str, garde) -> bool:
    """Vrai si le corps du heredoc ouvert sur cette ligne est lu. Défaut : lu.

    Il n'est retiré que si la commande qui porte le « << » est un consommateur connu, et
    si sa sortie ne va pas par tube vers autre chose. Doute (découpage en erreur, « << »
    introuvable sur la ligne) : lu.
    """
    try:
        sequences = _sequences(ligne, garde)
    except ValueError:  # guillemets fermés sur une autre ligne : le corps est lu
        return True
    portent = [k for k, (mots, _) in enumerate(sequences) if "<<" in mots]
    if not portent:
        return True
    for k in portent:
        mots, tube = sequences[k]
        if not _consommateur(mots, garde):
            return True
        if tube and (k + 1 >= len(sequences) or not _consommateur(sequences[k + 1][0], garde)):
            return True  # la sortie du consommateur part vers un autre programme
    return False


def _analysable(commande: str, garde) -> str:
    """Commande prête à découper : ``$'…'`` décodé, corps de heredoc retiré sauf s'il est lu.

    Le corps d'un heredoc est du texte (un fichier, un message) : il est retiré quand la
    commande qui le porte est un consommateur de texte connu (``_lu_le_corps``). Partout ailleurs
    il reste, pour être lu comme une suite de commandes.
    """
    lignes = garde._sans_dollar_apostrophe(commande).split("\n")
    gardees = []
    etat = {"simple": False, "double": False, "bq": False}
    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        gardees.append(ligne)
        i += 1
        ouverts = garde._heredocs_ouverts(ligne, etat)
        lu = bool(ouverts) and _lu_le_corps(ligne, garde)
        for terminateur, tirets in ouverts:
            while i < len(lignes):
                corps = lignes[i]
                i += 1
                if (corps.lstrip("\t") if tirets else corps) == terminateur:
                    break
                if lu:
                    gardees.append(corps)
    return "\n".join(gardees)


def _garde_git_stash():
    """Le module frère refuser_git_stash.py : son découpage (commentaires, ``$'…'``) sert ici.

    Même démarche que jeton_lourd : le plugin livre les deux fichiers ensemble. Un
    découpage partagé évite deux lectures de bash qui divergent (c'est le défaut D2).
    """
    spec = importlib.util.spec_from_file_location(
        "refuser_git_stash", Path(__file__).with_name("refuser_git_stash.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _commit_sans_verification(mots: list[str], garde) -> bool:
    # Mêmes préfixes que refuser_git_stash (affectation, chemin absolu, command, env…) :
    # le premier mot qui n'en est pas un doit être git, quel que soit son chemin.
    i = garde._index_de_la_commande(mots)
    if i >= len(mots) or posixpath.basename(mots[i]) != "git":
        return False
    i += 1
    while i < len(mots) and mots[i].startswith("-"):
        i += 2 if mots[i] in OPTIONS_GIT_AVEC_VALEUR else 1
    if i >= len(mots) or mots[i] != "commit":
        return False
    args = mots[i + 1:]
    saute = False
    for mot in args:
        if saute:
            saute = False
            continue
        if mot == "--":
            break
        if mot == "--no-verify":
            return True
        if mot.startswith("--"):
            saute = mot in LONGUES_AVEC_VALEUR
        elif mot.startswith("-") and len(mot) > 1:
            for k, lettre in enumerate(mot[1:], start=1):
                if lettre == "n":
                    return True
                if lettre == "S":
                    break  # la suite du mot est le keyid ; le mot suivant n'est pas sa valeur
                if lettre in COURTES_AVEC_VALEUR:
                    saute = k == len(mot) - 1  # valeur dans le mot suivant
                    break
    return False


def _journaliser(decision: str, motif: str, entree) -> None:
    """Écrit la décision au journal des hooks. Une panne du journal ne change ni le code ni le message."""
    try:
        spec = importlib.util.spec_from_file_location(
            "journal_hooks",
            Path(__file__).resolve().parents[1] / "skills" / "_partage" / "scripts" / "journal-hooks.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.journaliser("refuser_no_verify", "PreToolUse", decision, motif, entree)
    except Exception:  # journal absent ou cassé : le refus part tel quel
        return


def main() -> int:
    try:
        donnees = json.load(sys.stdin)
        if donnees.get("tool_name") != "Bash":
            return 0
        commande = donnees["tool_input"]["command"]
        garde = _garde_git_stash()
        # $'…' décodé, et corps de heredoc retirés (_analysable) quand la commande qui les porte
        # est un consommateur de texte connu : un « git commit --no-verify » cité dans un message
        # ou un fichier ne compte pas, celui qu'un « bash <<EOF » (ou tout autre programme) exécute, si.
        segments = garde._segments(_analysable(commande, garde))
        refus = any(_commit_sans_verification(s, garde) for s in segments)
    except Exception as erreur:  # garde-fou cassé : on ne bloque rien
        print(f"refuser_no_verify : entrée ignorée ({type(erreur).__name__}: {erreur})",
              file=sys.stderr)
        return 0
    if refus:
        _journaliser("refus", "git commit avec --no-verify ou -n", donnees)
        print(MOTIF, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
