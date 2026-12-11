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
# Shells qui exécutent le corps d'un heredoc (« bash <<EOF ») : ce corps est une commande.
SHELLS = {"bash", "sh", "zsh", "dash"}


def _alimente_un_shell(ligne: str, garde) -> bool:
    """Vrai si la commande qui porte un « << » de cette ligne est un shell (bash <<EOF, bash -e <<EOF…)."""
    try:
        segments = garde._segments(ligne)
    except ValueError:  # guillemets fermés sur une autre ligne : on retire le corps, comme avant
        return False
    for segment in segments:
        if "<<" not in segment:
            continue
        i = garde._index_de_la_commande(segment)  # saute préfixes, affectations, options
        if i < len(segment) and posixpath.basename(segment[i]) in SHELLS:
            return True
    return False


def _analysable(commande: str, garde) -> str:
    """Commande prête à découper : ``$'…'`` décodé, corps de heredoc retiré sauf s'il est donné à un shell.

    Le corps d'un heredoc est du texte (un fichier, un message) : il est retiré, comme dans
    ``garde._analysable``. Mais le corps donné à ``bash``, ``sh``, ``zsh`` ou ``dash`` est une
    suite de commandes : il reste, pour être lu.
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
        lu = bool(ouverts) and _alimente_un_shell(ligne, garde)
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
        # $'…' décodé, et corps de heredoc retirés (_analysable), sauf le corps donné à un
        # shell : un « git commit --no-verify » cité dans un message ou un fichier ne compte pas,
        # mais celui qu'un « bash <<EOF » exécute, si.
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
