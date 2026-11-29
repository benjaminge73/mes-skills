#!/usr/bin/env python3
"""Hook PreToolUse (Bash) : prend le jeton des actions lourdes avant une suite lourde.

Une commande lourde (suite de tests complète, Playwright, ``claude plugin eval``,
``docker run``, ``npm test``…) est réécrite par ``updatedInput`` : elle ne part
plus telle quelle, elle passe par l'enveloppeur ``skills/_partage/scripts/sous-jeton.sh``,
qui prend le jeton de la machine (``etat-machine.py``) puis joue la commande.
Aucune décision de permission n'est posée : la réécriture ne contourne rien.

Une preuve ciblée (un fichier de test, ``-k``, ``::``, ``--version``…) et une
commande qui ne lance pas de suite passent sans sortie. Une commande n'est
épargnée que si elle COMMENCE par ``sous-jeton.sh`` ou ``lancer.sh`` (après des
affectations ``VAR=x`` et un éventuel ``bash``/``sh``) : une suite enchaînée
après ``&&``, ``;`` ou ``|`` est encore réécrite. Citer le nom ne suffit pas.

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
"""
from __future__ import annotations

import importlib.util
import json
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
# Une commande qui COMMENCE par l'un de ces noms est déjà sous jeton, ou le prend elle-même.
ENVELOPPEURS = ("sous-jeton.sh", "lancer.sh")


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


def _commande_lourde(argv: list[str], etat) -> bool:
    """Une commande jugée sur son programme et ses arguments, sans gestionnaire de paquets."""
    famille = etat.familles_de(argv)
    if etat.CLAUDE_PLUGIN_EVAL in famille:
        return True
    if etat.SUITE_DE_TESTS in famille:
        return not _preuve_ciblee(argv[1:])
    return False


def _segment_lourd(mots: list[str], etat) -> bool:
    argv = _programme(_sans_redirections(mots))
    if not argv:
        return False
    prog = posixpath.basename(argv[0])
    args = argv[1:]
    if prog == "docker":
        return args[:1] == ["run"]
    if prog in ("npm", "pnpm", "yarn", "bun"):
        # « test », ou le raccourci sans « run » (« pnpm test:unit », « yarn e2e »).
        if args[:1] == ["test"] or (args and args[0].startswith(("test:", "e2e"))):
            return True
        if args[:1] == ["run"]:
            # « run <script> » : lourd si le script est une suite, sinon (build…) libre.
            return len(args) > 1 and args[1].startswith(("test", "e2e"))
        # Sinon les arguments sont la commande lancée (« pnpm vitest run… ») ; install, add : libres.
        return _commande_lourde(args, etat)
    if prog == "playwright":
        # Playwright est lourd dès qu'on lance ses tests, même sur un seul fichier.
        return args[:1] == ["test"]
    return _commande_lourde(argv, etat)


def _en_tete_enveloppeur(mots: list[str]) -> bool:
    """Vrai si le premier segment COMMENCE par l'enveloppeur ou lancer.sh.

    Des affectations ``VAR=x`` et un éventuel ``bash``/``sh`` peuvent précéder le nom.
    Le nom est comparé à son dernier composant, pour un chemin quelconque.
    """
    i = 0
    while i < len(mots) and AFFECTATION.match(mots[i]):
        i += 1
    if i < len(mots) and mots[i] in ("bash", "sh"):
        i += 1
    return i < len(mots) and posixpath.basename(mots[i]) in ENVELOPPEURS


def _lourde(commande: str, garde, etat) -> bool:
    segments = garde._segments(garde._sans_corps_de_heredoc(commande))
    # Une commande qui commence par l'enveloppeur est épargnée, sauf pour ce qui suit
    # son premier segment : « && pytest » reste une suite lourde à réécrire.
    if segments and _en_tete_enveloppeur(segments[0]):
        segments = segments[1:]
    return any(_segment_lourd(s, etat) for s in segments)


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


def _refus_ou_passage(motif: str) -> int:
    """Refus de code 2 sur stderr, sauf interrupteur levé : la commande part alors sans jeton."""
    if _interrupteur_leve():
        print(f"jeton_lourd : {motif} — interrupteur présent ({INTERRUPTEUR}), commande laissée "
              "passer sans jeton.", file=sys.stderr)
        return 0
    print(f"jeton_lourd : refus, {motif}. Interrupteur d'urgence : {INTERRUPTEUR} (à créer en "
          "root) laisse passer les commandes lourdes sans jeton.", file=sys.stderr)
    return 2


def main() -> int:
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
                                     "suite lourde")
        if not lourde:
            return 0
        if _interrupteur_leve():
            print(f"jeton_lourd : interrupteur présent ({INTERRUPTEUR}) — commande lourde "
                  "laissée passer sans jeton.", file=sys.stderr)
            return 0
        interieur = _commande_interieure(commande)
        maj = dict(entree)
        if bool(entree.get("run_in_background")):
            attente = ATTENTE_ARRIERE_PLAN_S  # le délai de l'appelant reste intact
        else:
            attente = ATTENTE_AVANT_PLAN_S
            maj["timeout"] = DELAI_AVANT_PLAN_MS
        maj["command"] = (f"PLANS_NOTION_ATTENTE_MAX={attente} bash "
                          f"{shlex.quote(str(SOUS_JETON))} {shlex.quote(interieur)}")
        sortie = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": maj}}
        print(json.dumps(sortie, ensure_ascii=False))
        return 0
    except Exception as erreur:  # garde-fou cassé : refus, sauf interrupteur levé
        return _refus_ou_passage(f"exception ({type(erreur).__name__}: {erreur})")


if __name__ == "__main__":
    sys.exit(main())
