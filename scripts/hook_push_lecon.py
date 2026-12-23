#!/usr/bin/env python3
"""Hook PreToolUse (Bash) du projet : joue « Une leçon a son cas » avant `git push`.

La garde lit les messages de commit : jouée avant le commit, elle ne voit rien, et sans rappel elle n'était
découverte qu'en CI. Refus : code 2 et motif sur stderr. Au moindre doute (entrée illisible, autre dépôt, base
absente), le hook laisse passer : la CI reste le juge.
"""
from __future__ import annotations

import json
import posixpath
import re
import shlex
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
OPTIONS_GIT_AVEC_VALEUR = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def _git(dossier: Path, *args: str) -> str:
    res = subprocess.run(["git", "-C", str(dossier), *args], capture_output=True, text=True, timeout=20)
    return res.stdout if res.returncode == 0 else ""


def _sous_commandes_git(commande: str, dossier: Path):
    """Rend (sous-commande git, dossier) pour chaque `git …` de la ligne, en suivant `cd` et `-C`."""
    lexeur = shlex.shlex(commande.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexeur.whitespace_split = True
    mots: list[str] = []
    for mot in [*lexeur, ";"]:
        if not set(mot) <= set(";&|()"):
            mots.append(mot)
            continue
        if mots[:1] == ["rtk"]:
            mots = mots[1:]
        if len(mots) > 1 and mots[0] == "cd":
            dossier = dossier / mots[1]
        elif mots and posixpath.basename(mots[0]) == "git":
            i, ici = 1, dossier
            while i < len(mots) and mots[i].startswith("-"):
                if mots[i] == "-C" and i + 1 < len(mots):
                    ici = ici / mots[i + 1]
                i += 2 if mots[i] in OPTIONS_GIT_AVEC_VALEUR else 1
            if i < len(mots):
                yield mots[i], ici
        mots = []


def motif_de_refus(commande: str, cwd: Path) -> str | None:
    commandes = list(_sous_commandes_git(commande, cwd))
    pousses = [d for nom, d in commandes if nom == "push"]
    commun = _git(RACINE, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not pousses or _git(pousses[0], "rev-parse", "--path-format=absolute", "--git-common-dir") != commun:
        return None
    depot = Path(_git(pousses[0], "rev-parse", "--show-toplevel").strip())
    garde = [sys.executable, str(RACINE / "scripts" / "check_lecon_a_son_cas.py"),
             "--racine", str(depot), "--base", "origin/main"]
    if any(nom == "commit" for nom, _ in commandes):
        # Le commit n'existe pas encore : seule la commande peut porter la ligne.
        touche = _git(depot, "diff", "--name-only", "origin/main...HEAD") + _git(
            depot, "status", "--porcelain", "--untracked-files=all")
        if re.search(r"plugins/[^/]+/(skills|agents|hooks)/", touche) and "Eval-cas:" not in commande:
            return ("Commit et push dans la même commande, sans ligne `Eval-cas:` : la garde ne peut rien lire. "
                    "Committer d'abord (avec `Eval-cas: <cas>` ou `Eval-cas: aucun — <raison>`), puis pousser.")
        return None
    res = subprocess.run(garde, capture_output=True, text=True, timeout=30)
    return res.stderr.strip() if res.returncode == 1 else None


def main() -> int:
    try:
        entree = json.load(sys.stdin)
        motif = motif_de_refus(entree["tool_input"]["command"], Path(entree["cwd"]))
    except Exception:  # noqa: BLE001 : une panne du hook ne bloque pas la session, la CI juge
        return 0
    if motif:
        print(motif, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
