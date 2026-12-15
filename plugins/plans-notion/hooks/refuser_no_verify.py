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
OPTIONS_GIT_AVEC_VALEUR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path",
                           "--attr-source"}
# Options de commit qui prennent une valeur : « -nm "x" » ou « -m -n » (message « -n »).
# -S / --gpg-sign et -u / --untracked-files : valeur facultative, collée ou après « = »,
# jamais dans le mot suivant ; la suite du mot est leur valeur (« -uno » : mode « no »).
COURTES_AVEC_VALEUR = set("mFCc")
LONGUES_AVEC_VALEUR = {"--message", "--file", "--author", "--date", "--reuse-message",
                       "--reedit-message", "--fixup", "--squash", "--template",
                       "--cleanup", "--trailer"}

MOTIF = ("Refusé : `git commit` avec `--no-verify` (ou `-n`) contourne les hooks de "
         "pré-commit. Relance le commit sans cette option ; si un hook échoue, corrige "
         "la cause plutôt que de le sauter.")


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
        # git accepte tout préfixe non ambigu de --no-verify, à partir de « --no-veri » (« --no-ver »
        # est ambigu avec --no-verbose, et rejeté) : « --no-veri », « --no-verif »… sont --no-verify.
        if mot.startswith("--no-veri") and "--no-verify".startswith(mot):
            return True
        if mot.startswith("--"):
            saute = mot in LONGUES_AVEC_VALEUR
        elif mot.startswith("-") and len(mot) > 1:
            for k, lettre in enumerate(mot[1:], start=1):
                if lettre == "n":
                    return True
                if lettre in "Su":
                    break  # valeur facultative et collée : la suite du mot est son keyid ou son mode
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
        # Chaque texte à lire : la commande, puis ses substitutions $(…) et `…` (_textes_a_lire),
        # dont le $'…' est décodé et le corps de heredoc retiré quand la commande qui le porte est
        # un consommateur de texte connu (_analysable). Un « git commit --no-verify » cité dans un
        # message ou un fichier ne compte pas ; celui qu'un « bash <<EOF » ou un « $(…) » exécute, si.
        refus = any(_commit_sans_verification(s, garde)
                    for t in garde._textes_a_lire(commande)
                    for s in garde._segments(garde._analysable(t)))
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
