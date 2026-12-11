#!/usr/bin/env python3
"""Hook PostToolUse (Read|Bash|Grep|notion-fetch) : signale au pilote une lecture trop grosse.

Le pilote relit son contexte à chaque tour : une sortie d'outil de plus de
``SEUIL_CARACTERES`` caractères doit être déléguée à un sous-agent. Le hook rappelle
ce geste par ``hookSpecificOutput.additionalContext``, sans jamais bloquer.

- Le pilote se reconnaît à l'absence de la clé ``agent_id`` dans l'entrée : un
  sous-agent la porte. Dans un sous-agent : silence.
- Taille : le nombre de caractères du texte rendu au pilote, pas l'enveloppe JSON.
  Un Read de texte compte le ``content`` du fichier, Bash ``stdout`` et ``stderr``, un résultat
  MCP le ``text`` de ses blocs ; une forme inconnue (un notebook, sans ``content``) compte
  tout le texte qu'elle porte.
- Une image lue, ou une sortie Bash d'image (``isImage``), ne rappelle pas, ni un Read d'un
  fichier sous ``~/.claude/plugins/``.
- Entrée illisible ou sans ``tool_response`` : code 0 et sortie vide.

Le hook ne bloque jamais.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

# 2026-10-12 : première valeur, à revoir sur mesure (indicateur « La suite »).
SEUIL_CARACTERES = 20000
RAPPEL = ("Lecture de {n} caractères dans le contexte du pilote : elle sera relue à chaque tour. "
          "Délègue la suivante (`_partage/lecture-deleguee.md`).")


def _taille(reponse) -> int:
    """Nombre de caractères de texte rendu : l'enveloppe JSON (clés, guillemets, drapeaux) ne compte pas."""
    if isinstance(reponse, str):
        return len(reponse)
    if isinstance(reponse, list):  # liste de blocs d'un résultat MCP
        return sum(_taille(bloc) for bloc in reponse)
    if isinstance(reponse, dict):
        if reponse.get("type") == "image" or reponse.get("isImage") is True:  # une image rend du base64, pas du texte
            return 0
        if reponse.get("type") == "text" and isinstance(reponse.get("text"), str):  # bloc MCP
            return len(reponse["text"])
        if isinstance(reponse.get("file"), dict) and "content" in reponse["file"]:  # Read texte : son contenu
            return _taille(reponse["file"]["content"])
        if "stdout" in reponse or "stderr" in reponse:  # Bash : les deux sorties
            return _taille(reponse.get("stdout")) + _taille(reponse.get("stderr"))
        # forme inconnue : tout son texte, sauf le « base64 » d'un fichier binaire (PDF, image) : du
        # codage, pas du texte rendu au pilote
        return sum(_taille(valeur) for cle, valeur in reponse.items() if cle != "base64")
    return 0  # nombre, booléen, null : aucun texte


def _lecture_des_plugins(donnees) -> bool:
    """Vrai pour un Read d'un fichier sous ~/.claude/plugins/ (décidé au plan, étape 6) : pas de rappel."""
    entree = donnees.get("tool_input")
    if donnees.get("tool_name") != "Read" or not isinstance(entree, dict):
        return False
    chemin = entree.get("file_path")
    if not isinstance(chemin, str) or not chemin:
        return False
    racine = (Path.home() / ".claude" / "plugins").resolve()
    return Path(chemin).expanduser().resolve().is_relative_to(racine)


def _journaliser(decision: str, motif: str, entree) -> None:
    """Écrit la décision au journal des hooks. Une panne du journal ne change ni le code ni le message."""
    try:
        spec = importlib.util.spec_from_file_location(
            "journal_hooks",
            Path(__file__).resolve().parents[1] / "skills" / "_partage" / "scripts" / "journal-hooks.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.journaliser("signaler_lecture_pilote", "PostToolUse", decision, motif, entree)
    except Exception:  # journal absent ou cassé : le rappel part tel quel
        return


def main() -> int:
    try:
        donnees = json.load(sys.stdin)
        if "agent_id" in donnees:  # un sous-agent porte la clé : pas le pilote
            return 0
        if "tool_response" not in donnees:
            return 0
        if _lecture_des_plugins(donnees):
            return 0
        n = _taille(donnees["tool_response"])
    except Exception:  # entrée illisible : on ne rend rien, on ne bloque rien
        return 0
    if n <= SEUIL_CARACTERES:
        return 0
    _journaliser("rappel", "lecture longue dans le contexte du pilote", donnees)
    sortie = {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                     "additionalContext": RAPPEL.format(n=n)}}
    print(json.dumps(sortie, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
