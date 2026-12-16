#!/usr/bin/env python3
"""Hook PreToolUse (Bash) : prend le jeton des actions lourdes avant une suite lourde.

Une commande lourde (suite de tests complète, Playwright, ``claude plugin eval``,
``docker run``, ``npm test``…) est réécrite par ``updatedInput`` : elle ne part
plus telle quelle, elle passe par l'enveloppeur ``skills/_partage/scripts/sous-jeton.sh``,
qui prend le jeton de la machine (``etat-machine.py``) puis joue la commande.
Aucune décision de permission n'est posée : la réécriture ne contourne rien.

Exception, depuis la consigne de Benjamin du 2026-11-27 : une suite unitaire COMPLÈTE
(pytest, vitest, jest, ``npm test``… sans fichier ciblé, y compris sous ``sous-jeton.sh``,
``bash -c`` ou ``timeout``) n'est plus mise sous jeton, elle est REFUSÉE (permissionDecision
deny, code 0, motif en français). Playwright, ``docker run``, ``claude plugin eval`` et les
scripts e2e restent sous jeton. Seul l'interrupteur d'urgence laisse partir une suite.

Une preuve ciblée (un fichier de test, ``-k``, ``::``, ``--version``…) et une
commande qui ne lance pas de suite passent sans sortie. ``lancer.sh …`` ne lance pas de suite lui-même, donc passe ; ``bash sous-jeton.sh '…'``
et ``bash -c '…'`` sont jugés sur leur contenu ; une suite enchaînée après ``&&``, ``;``
ou ``|`` est jugée de même. Citer
le nom dans un commentaire ou une chaîne ne fait pas passer une suite.

Pour la commande intérieure, ``rtk rewrite`` est appliqué lui-même (délai 2 s) :
Claude Code lance les hooks d'un même événement en parallèle et ne dit pas quel
``updatedInput`` gagne, donc la compression rtk est gardée ici (plan, D7).

Le délai de l'outil Bash : 600000 ms en avant-plan, avec un plafond d'attente de
300 s ; en arrière-plan, le délai de l'appelant reste intact et le plafond est de
1800 s. Le hook ne force pas l'arrière-plan.

Refus : toute exception (entrée illisible, module cassé…) sort en code 2 avec le
motif sur stderr, et la commande ne part pas. Exception : une commande que shlex ne
découpe pas (``$'…'``) passe, sauf si son texte brut porte un marqueur de suite lourde
(analyse grossière, ``_marqueur_lourd``). Un outil autre que Bash sort en code 0 sans
sortie.

Interrupteur d'urgence : si ``/etc/jeton-lourd/hors-service`` existe, une commande
lourde part sans jeton et l'avertissement sort sur stderr, y compris sur une
exception (code 0). Le chemin est une constante, jamais une variable : une session
ne doit pas pouvoir s'en dispenser elle-même.

Première place : une session dont le ``cwd`` est sous ``/srv/data`` (liens résolus)
voit sa commande réécrite avec ``PLANS_NOTION_PREMIERE_PLACE=1``, que
``sous-jeton.sh`` traduit en ``prendre --premiere-place``. Une commande docker, elle,
est reconnue par ``sous-jeton.sh`` lui-même : la réécriture ne change pas de forme
pour elle (``test_jeton_lourd`` fige cette forme).
"""
from __future__ import annotations

import importlib.util
import json
import os
import posixpath
import re
import shlex
import subprocess
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parent
PLUGIN = HOOKS.parent
SOUS_JETON = PLUGIN / "skills" / "_partage" / "scripts" / "sous-jeton.sh"
ETAT_MACHINE = PLUGIN / "skills" / "_partage" / "scripts" / "etat-machine.py"

DELAI_AVANT_PLAN_MS = 600000
ATTENTE_AVANT_PLAN_S = 300
ATTENTE_ARRIERE_PLAN_S = 1800

# Mots de tête qui précèdent le programme sans le changer : on les saute.
TETES = {"command", "env", "time", "nohup", "exec", "sudo", "rtk", "npx", "xvfb-run",
         "nice", "then", "do", "else", "{", "!"}
# Options de tête qui prennent une valeur dans le mot suivant (nice -n 5, timeout -s KILL).
OPTIONS_TETE_AVEC_VALEUR = {"-n", "-s", "-k", "--signal", "--kill-after"}
AFFECTATION = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
DUREE = re.compile(r"\d+(\.\d+)?[smhd]?$")
# L'interrupteur d'urgence. Constante écrite en dur : aucune variable ne le déplace.
INTERRUPTEUR = Path("/etc/jeton-lourd/hors-service")
# Dossier dont une session prend la première place (voir l'en-tête).
RACINE_PREMIERE_PLACE = "/srv/data"

# Options de pytest et de jest dont le mot suivant est une valeur, pas une cible.
OPTIONS_AVEC_VALEUR = {"-c", "--config", "--ignore", "--deselect", "--rootdir",
                       "-n", "-p", "-m", "-o", "-r", "-W", "--tb", "--maxfail",
                       "--junitxml", "--durations", "--basetemp",
                       "--reporter", "--project"}  # vitest
# Caractères d'un opérateur de redirection (« 2>&1 » est lexé « 2 », « >& », « 1 »).
CARACTERES_REDIRECTION = set("<>&")
# Sous-commande de vitest (« vitest run fichier ») : ce n'est pas une cible.
SOUS_COMMANDES = {"run"}
# Options d'information : rien ne tourne, la commande est libre.
OPTIONS_INFORMATION = {"--version", "--help", "-h", "--collect-only", "--co"}
# Options de filtrage par nom de test : une preuve ciblée, donc libre.
OPTIONS_FILTRE = {"-k", "-t", "--testNamePattern"}
EXTENSIONS_FICHIER_TEST = (".py", ".ts", ".tsx", ".js", ".mjs")


def _charger(nom: str, chemin: Path):
    """Module chargé depuis son fichier ; le nom du module ne sert qu'à l'import."""
    spec = importlib.util.spec_from_file_location(nom, chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _programme(mots: list[str]) -> list[str]:
    """Les mots à partir du programme lui-même, après les têtes qui ne le changent pas."""
    i = 0
    while i < len(mots):
        m = mots[i]
        if m == "timeout":
            i += 1
            while i < len(mots) and mots[i].startswith("-"):
                i += 2 if mots[i] in OPTIONS_TETE_AVEC_VALEUR else 1
            if i < len(mots) and DUREE.match(mots[i]):
                i += 1
        elif m == "uv" and i + 1 < len(mots) and mots[i + 1] == "run":
            i += 2
        elif m == "pnpm" and i + 1 < len(mots) and mots[i + 1] == "exec":
            # Seul « pnpm exec » est sauté : « pnpm run test » nomme le script lancé.
            i += 2
        elif m.startswith("-") and m != "-":
            i += 2 if m in OPTIONS_TETE_AVEC_VALEUR else 1
        elif AFFECTATION.match(m) or m in TETES:
            i += 1
        else:
            break
    return mots[i:]


def _sans_redirections(mots: list[str]) -> list[str]:
    """Les mots sans les redirections : l'opérateur, sa cible, et le numéro de fd qui le précède."""
    gardes = []
    i = 0
    while i < len(mots):
        m = mots[i]
        if m and set(m) <= CARACTERES_REDIRECTION:
            i += 2  # l'opérateur (« > », « 2>&1 » lexé « >& ») et le mot qui le suit
            continue
        if m.isdigit() and i + 1 < len(mots) and mots[i + 1] \
                and set(mots[i + 1]) <= CARACTERES_REDIRECTION:
            i += 1  # le fd (« 2 ») : l'opérateur qui suit est traité au tour suivant
            continue
        gardes.append(m)
        i += 1
    return gardes


def _cibles(args: list[str]) -> list[str]:
    """Les mots qui désignent ce que la suite lance : ni options, ni valeurs d'option, ni sous-commande."""
    positionnels = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in OPTIONS_AVEC_VALEUR:
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        positionnels.append(a)
        i += 1
    if positionnels and positionnels[0] in SOUS_COMMANDES:
        positionnels = positionnels[1:]
    return positionnels


def _preuve_ciblee(args: list[str]) -> bool:
    """Vrai si la suite n'est lancée que sur des fichiers, ou une option d'information.

    Une cible qui n'est ni un fichier de test (extension, ou ``::``) ni une option est
    un dossier : la suite entière part, même avec un fichier à côté.
    """
    if any(a in OPTIONS_INFORMATION or a in OPTIONS_FILTRE or a.startswith("--testNamePattern=")
           for a in args):
        return True
    cibles = _cibles(args)
    return bool(cibles) and all("::" in c or c.endswith(EXTENSIONS_FICHIER_TEST) for c in cibles)


LOURD = "lourd"  # sous jeton : Playwright, docker run, claude plugin eval, script de test ciblé
SUITE = "suite"  # suite unitaire complète : refusée
MOTIF_SUITE_COMPLETE = ("Suite complète refusée sur le VPS (consigne de Benjamin) : lance seulement "
                        "les fichiers de tests touchés, ex. pytest -q tests/test_x.py ; la CI fait "
                        "la preuve complète.")
SHELLS = {"bash", "sh", "zsh", "dash"}


def _commande_lourde(argv: list[str], etat) -> str | None:
    """Une commande jugée sur son programme et ses arguments, sans gestionnaire de paquets."""
    famille = etat.familles_de(argv)
    if etat.CLAUDE_PLUGIN_EVAL in famille:
        return LOURD
    if etat.SUITE_DE_TESTS in famille and not _preuve_ciblee(argv[1:]):
        return SUITE
    return None


def _script_de_test(args: list[str], script: str) -> str:
    """Un script de test d'un gestionnaire de paquets : e2e sous jeton, ciblé sous jeton, sinon refus."""
    if "e2e" in script:
        return LOURD  # navigateur : lourd, mais pas une suite unitaire
    return LOURD if _preuve_ciblee(args) else SUITE


def _enveloppe_shell(args: list[str], garde, etat) -> str | None:
    """``bash sous-jeton.sh '…'`` ou ``bash -c '…'`` : la commande intérieure est jugée.

    Seule une suite unitaire complète compte ici : le reste (lancer.sh, un script) passe,
    comme avant, car l'enveloppeur ne lance pas de suite par lui-même.
    """
    interieur = None
    if "-c" in args and args.index("-c") + 1 < len(args):
        interieur = args[args.index("-c") + 1]
    else:
        for i, a in enumerate(args):
            if posixpath.basename(a) == "sous-jeton.sh":
                reste = args[i + 1:]
                interieur = reste[0] if len(reste) == 1 else shlex.join(reste)
                break
    if not interieur:
        return None
    return SUITE if _nature(interieur, garde, etat) == SUITE else None


def _nature_segment(mots: list[str], garde, etat) -> str | None:
    argv = _programme(_sans_redirections(mots))
    if not argv:
        return None
    prog = posixpath.basename(argv[0])
    args = argv[1:]
    if prog == "docker":
        return LOURD if args[:1] == ["run"] else None
    if prog in ("npm", "pnpm", "yarn", "bun"):
        # « test », ou le raccourci sans « run » (« pnpm test:unit », « yarn e2e »).
        if args[:1] == ["test"]:
            return _script_de_test(args[1:], "test")
        if args and args[0].startswith(("test:", "e2e")):
            return _script_de_test(args[1:], args[0])
        if args[:1] == ["run"]:
            # « run <script> » : lourd si le script est une suite, sinon (build…) libre.
            if len(args) > 1 and args[1].startswith(("test", "e2e")):
                return _script_de_test(args[2:], args[1])
            return None
        # Sinon les arguments sont la commande lancée (« pnpm vitest run… ») ; install, add : libres.
        return _commande_lourde(args, etat)
    if prog == "playwright":
        # Playwright est lourd dès qu'on lance ses tests, même sur un seul fichier.
        return LOURD if args[:1] == ["test"] else None
    if prog in SHELLS:
        return _enveloppe_shell(args, garde, etat)
    return _commande_lourde(argv, etat)


def _segments_executes(commande: str, garde) -> list[list[str]]:
    """Segments de la commande et de ses substitutions (``$(…)``, accents graves, ``<(…)``), que bash exécute.

    Les corps de heredoc restent retirés (``_analysable``), à chaque niveau. Une substitution qui ne se
    découpe pas est ignorée ; la commande elle-même garde son erreur, traitée par l'appelant.
    """
    texte = garde._analysable(commande)
    segments = garde._segments(texte)
    for sous in garde._substitutions(texte):
        try:
            segments += _segments_executes(sous, garde)
        except ValueError:  # shlex : un guillemet ne se ferme pas dans cette substitution
            continue
    return segments


def _nature(commande: str, garde, etat) -> str | None:
    """SUITE si un segment lance une suite unitaire complète, sinon LOURD si l'un est lourd."""
    segments = _segments_executes(commande, garde)
    natures = [_nature_segment(s, garde, etat) for s in segments]
    if SUITE in natures:
        return SUITE
    return LOURD if LOURD in natures else None


def _lourde(commande: str, garde, etat) -> str | None:
    # Un segment qui commence par lancer.sh n'est pas lourd par lui-même : son programme ne
    # lance pas de suite. L'enveloppeur sous-jeton.sh et ``bash -c`` sont jugés sur leur contenu.
    return _nature(commande, garde, etat)


def _commande_interieure(commande: str) -> str:
    """La commande jouée sous jeton : sa réécriture rtk si rtk en rend une, sinon l'original."""
    try:
        r = subprocess.run(["rtk", "rewrite", commande], capture_output=True, text=True,
                           timeout=2)
    except (OSError, subprocess.SubprocessError):
        return commande
    sortie = r.stdout.rstrip("\n")
    if sortie.strip() and r.returncode in (0, 3):
        return sortie
    return commande


def _sous_racine_premiere_place(cwd) -> bool:
    """Vrai si le dossier de la session est sous ``/srv/data``, liens symboliques résolus.

    Comparaison par composants de chemin : ``/srv/database`` n'est pas sous ``/srv/data``.
    """
    if not isinstance(cwd, str) or not cwd:
        return False
    racine = Path(os.path.realpath(RACINE_PREMIERE_PLACE))
    dossier = Path(os.path.realpath(cwd))
    # Pas de is_relative_to : il n'existe qu'en Python 3.9, et une erreur ici refuserait tout.
    return dossier == racine or racine in dossier.parents


def _interrupteur_leve() -> bool:
    """Vrai si l'interrupteur existe. Une lecture impossible compte comme « pas levé »."""
    try:
        return INTERRUPTEUR.exists()
    except OSError:
        return False


def _marqueur_lourd(commande: str, etat) -> bool:
    """Analyse grossière, sans shlex, pour une commande que la segmentation ne découpe pas.

    Un mot du texte brut qui lance une famille lourde (mêmes familles que la détection
    normale, sur une fenêtre de quatre mots), ou un gestionnaire de paquets, un
    navigateur ou un conteneur nommé. Plus large que la détection normale, exprès :
    ce cas est rare, et un faux positif coûte moins qu'une suite sans jeton.
    """
    mots = [m for m in re.split(r"[\s;&|()<>'\"`$=]+", commande) if m]
    for i, mot in enumerate(mots):
        if etat.familles_de(mots[i:i + 4]):
            return True
        if posixpath.basename(mot) in ("npm", "pnpm", "yarn", "bun", "playwright", "docker"):
            return True
    return False


def _journaliser(decision: str, motif: str, entree) -> None:
    """Écrit la décision au journal des hooks. Une panne du journal ne change ni le refus ni la réécriture."""
    try:
        spec = importlib.util.spec_from_file_location(
            "journal_hooks", PLUGIN / "skills" / "_partage" / "scripts" / "journal-hooks.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.journaliser("jeton_lourd", "PreToolUse", decision, motif, entree)
    except Exception:  # journal absent ou cassé : le hook garde son code et son message
        return


def _refus_ou_passage(motif: str, donnees, motif_journal: str) -> int:
    """Refus de code 2 sur stderr, sauf interrupteur levé : la commande part alors sans jeton."""
    if _interrupteur_leve():
        print(f"jeton_lourd : {motif} — interrupteur présent ({INTERRUPTEUR}), commande laissée "
              "passer sans jeton.", file=sys.stderr)
        return 0
    print(f"jeton_lourd : refus, {motif}. Interrupteur d'urgence : {INTERRUPTEUR}, à Benjamin : "
          "une session ne le pose pas. Levé, il laisse passer les commandes lourdes sans jeton.",
          file=sys.stderr)
    _journaliser("refus", motif_journal, donnees)
    return 2


def main() -> int:
    donnees = None  # l'exception peut survenir avant la lecture de l'entrée : le journal reçoit null
    try:
        donnees = json.load(sys.stdin)
        if donnees.get("tool_name") != "Bash":
            return 0
        entree = donnees["tool_input"]
        commande = entree["command"]
        if not isinstance(commande, str):
            return 0
        garde = _charger("refuser_git_stash", HOOKS / "refuser_git_stash.py")
        etat = _charger("etat_machine", ETAT_MACHINE)
        try:
            lourde = _lourde(commande, garde, etat)
        except ValueError as erreur:  # shlex ne découpe pas (ex. $'…') : pas de segmentation
            if not _marqueur_lourd(commande, etat):
                return 0
            return _refus_ou_passage(f"commande non découpable ({erreur}) qui porte une "
                                     "suite lourde", donnees,
                                     "commande non découpable qui porte une suite lourde")
        if not lourde:
            return 0
        if _interrupteur_leve():
            print(f"jeton_lourd : interrupteur présent ({INTERRUPTEUR}) — commande lourde "
                  "laissée passer sans jeton.", file=sys.stderr)
            return 0
        if lourde == SUITE:
            _journaliser("refus", "suite complète refusée sur le VPS", donnees)
            sortie ={"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": MOTIF_SUITE_COMPLETE}}
            print(json.dumps(sortie, ensure_ascii=False))
            return 0
        interieur = _commande_interieure(commande)
        maj = dict(entree)
        if bool(entree.get("run_in_background")):
            attente = ATTENTE_ARRIERE_PLAN_S  # le délai de l'appelant reste intact
        else:
            attente = ATTENTE_AVANT_PLAN_S
            maj["timeout"] = DELAI_AVANT_PLAN_MS
        # Hors de /srv/data, la forme de la réécriture ne change pas (contrat des tests).
        premiere = "PLANS_NOTION_PREMIERE_PLACE=1 " if _sous_racine_premiere_place(donnees.get("cwd")) else ""
        maj["command"] = (f"PLANS_NOTION_ATTENTE_MAX={attente} {premiere}bash "
                          f"{shlex.quote(str(SOUS_JETON))} {shlex.quote(interieur)}")
        _journaliser("reecriture", "commande lourde mise sous jeton", donnees)
        sortie = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": maj}}
        print(json.dumps(sortie, ensure_ascii=False))
        return 0
    except Exception as erreur:  # garde-fou cassé : refus, sauf interrupteur levé
        return _refus_ou_passage(f"exception ({type(erreur).__name__}: {erreur})", donnees,
                                 "exception pendant l'analyse de la commande")


if __name__ == "__main__":
    sys.exit(main())
