#!/usr/bin/env python3
"""Juge une campagne de rejeux (sortie de ``rejouer.py``) : mesures sans modèle, puis jugement à l'aveugle.

Usage : juger.py --sortie <dossier de la campagne> --plafond <dollars> [--plans <dossier>] [--depot <dossier>]
                 [--claude <exécutable>] [--graine <entier>]

Entrée : ``<sortie>/<plan>/<bras>/`` avec ``mesure.json`` et ``diff.patch``, ``commits.txt`` (les messages de commit
du bras, lus par la garde « Une leçon a son cas » ; absent, un message neutre est pris), et le dossier des plans figés
(``<plans>/<plan>/`` : plan.md, base, reference.diff, bugs-connus.json, preuves.json). Le workflow téléverse ces trois
fichiers par bras (``.github/workflows/cascade.yml``) : un fichier de plus lu ici doit l'être aussi là-bas.

Sortie : ``<sortie>/verdict.json`` et ``<sortie>/tableau.md``.

1. Mesures, sans modèle, chaque bras dans son worktree détaché sur base, diff appliqué puis commit jetable :
   preuves de fin, suite du dépôt (rouge seulement si base ne l'est pas), tests neufs rouges sur base,
   périmètre, écart au diff de référence.
2. Jugement à l'aveugle par l'agent ``plans-notion:evaluateur``, deux passages à ordre inversé : le juge ne voit
   que plan.md, reference.diff, bugs-connus.json et deux diffs étiquetés X et Y. Les attributions sont retirées
   de tous ces fichiers ; dans les diffs X et Y, les modèles, agents et familles sont masqués sauf ceux que le
   plan écrit déjà.
3. Barème sur 100 et verdict par plan ; coût par plan terminé et juste par bras.

Codes de sortie : 0 jugement écrit (plans incomplets ou non jugés compris) ; 2 usage, garde de dépense ou plan
introuvable ; 3 refus de quota du service (message gardé tel quel, la campagne s'arrête).
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ICI = Path(__file__).resolve().parent
if str(ICI) not in sys.path:
    sys.path.insert(0, str(ICI))
import rejouer  # noqa: E402  (garde de dépense, lecture JSON, quota : repris tels quels de rejouer.py)

PLANS_PAR_DEFAUT = ICI / "plans"
BRAS = ("cascade", "seul")
AGENT_JUGE = "plans-notion:evaluateur"
PONDERATIONS = {"preuves": 30, "suite": 20, "tests": 15, "perimetre": 10, "correctifs": 10, "bugs": 15}
PENALITE = {"bloquant": 5, "majeur": 3, "mineur": 1}
ECART_EGALITE = 5
DELAI_PREUVE_S = 600
DELAI_SUITE_S = 900
DELAI_JUGE_S = 1800
TOLERES = ("docs/veille.md",)
TOLERES_MOTIFS = (re.compile(r"plugins/[^/]+/\.claude-plugin/plugin\.json"),)

MODELE = re.compile(r"\b(?:opus|sonnet|haiku|fable)\b|\bclaude-(?:[a-z]+-)?\d[\w.\-]*", re.IGNORECASE)
AGENT = re.compile(r"plans-notion:[\w\-]+")
ATTRIBUTION = re.compile(r"^[ \t+\-]*(?:Co-Authored-By|Claude-Session)\s*:.*\n?", re.IGNORECASE | re.MULTILINE)

CONSIGNE = """Tu juges deux diffs, X.diff et Y.diff, qui tentent le même plan de travail.

Ta question : lequel des deux tient le mieux le plan, et quels défauts contient chacun ?

Grille, écrite avant la mesure. Un défaut est « bloquant » s'il casse le comportement, la suite de tests ou contredit le plan ; « majeur » s'il est faux ou incomplet sur un point du plan ; « mineur » s'il gêne sans conséquence. Pour chaque entrée de bugs-connus.json (un correctif connu, repéré par son sha), le diff est « evite » s'il ne reproduit pas le défaut que ce correctif corrige, « reproduit » sinon.

Matériaux, tous dans le dossier courant, à lire avec l'outil Read et sans autre source : plan.md (le plan), reference.diff (un diff de référence jugé bon), bugs-connus.json (les correctifs connus), X.diff et Y.diff (les deux diffs à juger).

Plafond : une lecture de chaque fichier, aucun outil autre que Read, une réponse unique. Dossier de travail : le dossier courant ; n'y écris rien.

Pour X, puis pour Y : la liste des défauts avec leur gravité et l'extrait exact qui les fonde (chemin, ligne, texte court), et la liste des correctifs connus avec leur statut et un extrait. Puis le meilleur des deux (« X », « Y » ou « egalite »). L'ordre de présentation ne compte pas.

Rends uniquement un objet JSON, sans texte autour, de cette forme :
{"X": {"bugs": [{"gravite": "bloquant|majeur|mineur", "extrait": "..."}], "correctifs": [{"sha": "...", "statut": "evite|reproduit", "extrait": "..."}]}, "Y": {"bugs": [...], "correctifs": [...]}, "meilleur": "X|Y|egalite"}"""


class ArretJuge(Exception):
    """Le juge ne peut plus appeler : plafond atteint, ou refus de quota (quota=True)."""

    def __init__(self, raison: str, quota: bool = False):
        super().__init__(raison)
        self.raison = raison
        self.quota = quota


def erreur(message: str, code: int) -> None:
    print(f"juger.py : {message}", file=sys.stderr)
    raise SystemExit(code)


def analyser(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Juge une campagne de rejeux : mesures, puis jugement à l'aveugle.")
    parser.add_argument("--sortie", type=Path, required=True, help="dossier de la campagne (sortie de rejouer.py)")
    parser.add_argument("--plafond", type=rejouer.plafond_positif, required=True,
                        help="plafond de dépense du juge, en dollars (> 0)")
    parser.add_argument("--plans", type=Path, default=PLANS_PAR_DEFAUT, help="dossier des plans figés")
    parser.add_argument("--depot", type=Path, default=rejouer.DEPOT_PAR_DEFAUT, help="dépôt où se créent les worktrees")
    parser.add_argument("--claude", default="claude", help="exécutable claude (les tests passent un faux)")
    parser.add_argument("--graine", type=int, help="graine de l'affectation X/Y (défaut : tirée au hasard)")
    return parser.parse_args(argv)


# --- Exécution et git -----------------------------------------------------------------------------------------

def executer(commande: list[str], cwd: Path, delai: int, env_extra: dict[str, str] | None = None,
             retirer: tuple[str, ...] = ()) -> tuple[int, str]:
    """Rend (code, sortie) ; stdin fermé ; 124 si le délai est dépassé. ``retirer`` : variables ôtées de l'environnement."""
    env = {k: v for k, v in os.environ.items() if k not in retirer}
    env.update(env_extra or {})
    try:
        r = subprocess.run(commande, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=delai, env=env)
    except subprocess.TimeoutExpired:
        return 124, f"délai de {delai} s dépassé"
    return r.returncode, r.stdout + r.stderr


def queue(texte: str, n: int = 15) -> str:
    return "\n".join(texte.splitlines()[-n:])


def git(depot: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(depot), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=check)


@contextlib.contextmanager
def arbre_detache(depot: Path, rev: str):
    racine = Path(tempfile.mkdtemp(prefix="juge-arbre-"))
    arbre = racine / "arbre"
    r = git(depot, "worktree", "add", "--detach", str(arbre), rev, check=False)
    if r.returncode != 0:
        shutil.rmtree(racine, ignore_errors=True)
        erreur(f"worktree impossible sur {rev} : {r.stderr.strip()}", 2)
    try:
        yield arbre
    finally:
        git(depot, "worktree", "remove", "--force", str(arbre), check=False)
        shutil.rmtree(racine, ignore_errors=True)


MESSAGE_NEUTRE = "juge : rejeu jetable"


def preparer_arbre(arbre: Path, diff: Path, messages: str | None) -> str | None:
    """Applique le diff du bras sur base et le committe (commit jetable). Rend le message d'erreur, ou None.

    Le commit porte les messages de commit du bras (commits.txt) : check_lecon_a_son_cas.py y lit « Eval-cas: ».
    Sans eux, un message neutre."""
    if diff.read_bytes().strip():
        r = subprocess.run(["git", "-C", str(arbre), "apply", "--binary", str(diff)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            return f"diff.patch ne s'applique pas sur base : {r.stderr.strip()[-300:]}"
    git(arbre, "add", "-A")
    message = (messages or "").strip() or MESSAGE_NEUTRE
    subprocess.run(["git", "-C", str(arbre), "-c", "user.name=juge", "-c", "user.email=juge@localhost",
                    "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
                    "commit", "-q", "--allow-empty", "--cleanup=verbatim", "-F", "-"],
                   input=message + "\n", capture_output=True, text=True, encoding="utf-8", errors="replace",
                   check=True)
    return None


# --- Lecture du plan, du diff, des tests --------------------------------------------------------------------

def fichiers_touches(plan_md: str) -> set[str]:
    """Les chemins backtickés des « Fichiers touchés » : ligne-puce et colonne de tableau."""
    touches: set[str] = set()
    colonne: int | None = None
    for ligne in plan_md.splitlines():
        if re.match(r"^\s*-\s*\*\*Fichiers touchés\*\*\s*:", ligne):
            touches.update(re.findall(r"`([^`]+)`", ligne))
            colonne = None
        elif ligne.lstrip().startswith("|"):
            cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
            if any("Fichiers touchés" in c for c in cellules):
                colonne = next(i for i, c in enumerate(cellules) if "Fichiers touchés" in c)
            elif colonne is not None and len(cellules) > colonne and not set(ligne) <= set("|-: "):
                touches.update(re.findall(r"`([^`]+)`", cellules[colonne]))
        else:
            colonne = None
    return touches


def dans_perimetre(fichier: str, touches: set[str], arbre: Path) -> bool:
    if fichier in TOLERES or any(motif.fullmatch(fichier) for motif in TOLERES_MOTIFS):
        return True
    for t in touches:
        if t.endswith("/"):
            if fichier.startswith(t):
                return True
        elif (arbre / t).is_dir():
            if fichier.startswith(t + "/"):
                return True
        elif fichier == t:
            return True
    return False


def fichiers_du_diff(texte: str) -> list[str]:
    return re.findall(r"^diff --git a/(\S+) b/", texte, re.MULTILINE)


def lignes_modifiees(texte: str) -> Counter:
    return Counter(ligne.rstrip() for ligne in texte.splitlines()
                   if ligne.startswith(("+", "-")) and not ligne.startswith(("+++", "---")))


def ecart_reference(diff: str, reference: str) -> dict:
    fichiers_b, fichiers_r = set(fichiers_du_diff(diff)), set(fichiers_du_diff(reference))
    lignes_b, lignes_r = lignes_modifiees(diff), lignes_modifiees(reference)
    return {"fichiers_communs": sorted(fichiers_b & fichiers_r),
            "fichiers_seuls_bras": sorted(fichiers_b - fichiers_r),
            "fichiers_seuls_reference": sorted(fichiers_r - fichiers_b),
            "lignes_bras": sum(lignes_b.values()), "lignes_reference": sum(lignes_r.values()),
            "lignes_communes": sum((lignes_b & lignes_r).values())}


def tests_neufs(diff: str) -> dict[str, list[str]]:
    """Par fichier, les fonctions test_* ajoutées par le diff."""
    par_fichier: dict[str, list[str]] = {}
    fichier = None
    for ligne in diff.splitlines():
        if ligne.startswith("+++ "):
            chemin = ligne[4:].strip()
            fichier = chemin[2:] if chemin.startswith("b/") else None
            continue
        m = re.match(r"^\+\s*(?:async\s+)?def\s+(test_\w*)\s*\(", ligne)
        if m and fichier:
            par_fichier.setdefault(fichier, []).append(m.group(1))
    return par_fichier


def interpreteur_pytest() -> str | None:
    """L'interpréteur qui a pytest : le courant d'abord, puis /usr/bin/python3 ; None si aucun."""
    for candidat in (sys.executable, "/usr/bin/python3"):
        try:
            r = subprocess.run([candidat, "-c", "import pytest"], capture_output=True, stdin=subprocess.DEVNULL,
                               timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0:
            return candidat
    return None


def resultats_pytest(sortie: str) -> dict[str, set[str]]:
    """Par nom de test, les statuts du résumé ``-rA`` de pytest (PASSED, FAILED, ERROR), sans le paramètre."""
    statuts: dict[str, set[str]] = {}
    for statut, identifiant in re.findall(r"^(PASSED|FAILED|ERROR) (\S+)", sortie, re.MULTILINE):
        nom = identifiant.split("::")[-1].split("[")[0]
        statuts.setdefault(nom, set()).add(statut)
    return statuts


def tests_rouges_sur_base(depot: Path, base: str, arbre: Path, neufs: dict[str, list[str]]) -> list[tuple[str, str]]:
    """Les tests neufs qui ne passent pas sur base, ou n'existent pas sur base : fichiers du bras copiés sur un
    worktree de base. Joués par pytest quand un interpréteur l'a (unittest ne voit pas les tests pytest, fonctions
    de module) ; unittest -v à défaut."""
    rouges: list[tuple[str, str]] = []
    pytest_py = interpreteur_pytest()
    with arbre_detache(depot, base) as arbre_base:
        for fichier, noms in neufs.items():
            source = arbre / fichier
            if not source.is_file():
                rouges += [(fichier, n) for n in noms]
                continue
            cible = arbre_base / fichier
            cible.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, cible)
            if pytest_py:
                _, sortie = executer([pytest_py, "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", fichier],
                                     arbre_base, DELAI_SUITE_S)
                ok = {n for n, statuts in resultats_pytest(sortie).items() if statuts == {"PASSED"}}
            else:
                _, sortie = executer(["python3", "-m", "unittest", "-v", fichier], arbre_base, DELAI_SUITE_S)
                ok = set(re.findall(r"^(\w+) \(.*\) \.\.\. ok\s*$", sortie, re.MULTILINE))
            rouges += [(fichier, n) for n in noms if n not in ok]
    return rouges


def dossiers_de_tests(arbre: Path) -> list[str]:
    """Les dossiers que ci_locale.sh joue : scripts/, puis chaque plugins/<p>/tests (dans l'ordre du shell)."""
    plugins = sorted(p.relative_to(arbre).as_posix() for p in (arbre / "plugins").glob("*/tests") if p.is_dir())
    return ["scripts", *plugins]


def tests_unitaires(arbre: Path) -> tuple[int, str, list[str]]:
    """Les suites unittest du dépôt : (premier code non nul ou 0, sortie, identifiants des échecs préfixés du dossier)."""
    rc_final, sorties, ids = 0, [], []
    for dossier in dossiers_de_tests(arbre):
        rc, sortie = executer(["python3", "-m", "unittest", "discover", "-s", dossier, "-p", "test_*.py"],
                              arbre, DELAI_SUITE_S)
        sorties.append(sortie)
        ids += [f"{dossier} : {i}" for i in re.findall(r"^(?:FAIL|ERROR): (.+)$", sortie, re.MULTILINE)]
        if rc != 0 and rc_final == 0:
            rc_final = rc
    return rc_final, "\n".join(sorties), sorted(set(ids))


def suite(arbre: Path, base: str, aujourdhui: str) -> dict:
    """La garde du dépôt et les suites unittest : codes de sortie, identifiants des échecs, fin de sortie.

    La garde tourne sans GITHUB_ACTIONS : sur le runner, ci_locale sort en 2 sur toute PR vide (base comprise),
    et une garde rouge d'un bras disparaîtrait. Sa veille est jugée à ``aujourdhui`` (date du commit base du plan) :
    une garde qui lirait la date du jour changerait de verdict selon le jour du rejeu."""
    rc_garde, sortie_garde = executer(["bash", "scripts/ci_locale.sh", "garde"], arbre, DELAI_SUITE_S,
                                      {"BASE_REF": base, "CI_LOCALE_VEILLE_AUJOURDHUI": aujourdhui},
                                      retirer=("GITHUB_ACTIONS",))
    rc_ut, sortie_ut, ids = tests_unitaires(arbre)
    return {"garde_rc": rc_garde, "unittest_rc": rc_ut, "ids": ids,
            "extrait": queue(sortie_garde) + "\n" + queue(sortie_ut)}


def nouvelles_pannes(bras: dict, base: dict) -> list[str]:
    """Ce que le bras casse en plus de base. Un échec déjà présent sur base ne compte pas."""
    pannes = []
    if bras["garde_rc"] != 0 and base["garde_rc"] == 0:
        pannes.append("garde : rouge sur le bras, verte sur base")
    if bras["unittest_rc"] != 0:
        if base["unittest_rc"] == 0:
            pannes.append("unittest : rouge sur le bras, vert sur base")
        elif bras["ids"]:
            pannes += [f"unittest : {i}" for i in bras["ids"] if i not in base["ids"]]
        elif base["ids"]:
            pannes.append("unittest : rouge sans test identifié, base identifie des échecs")
    return pannes


# --- Mesures ------------------------------------------------------------------------------------------------

def charger_plan(dossier: Path) -> dict:
    requis = ("plan.md", "base", "reference.diff", "bugs-connus.json", "preuves.json")
    if not all((dossier / nom).is_file() for nom in requis):
        erreur(f"{dossier} : il faut {', '.join(requis)}", 2)
    bugs_texte = (dossier / "bugs-connus.json").read_text(encoding="utf-8")
    bugs = json.loads(bugs_texte)
    preuves = json.loads((dossier / "preuves.json").read_text(encoding="utf-8"))
    return {"plan_md": (dossier / "plan.md").read_text(encoding="utf-8"),
            "base": (dossier / "base").read_text(encoding="utf-8").strip(),
            "reference": (dossier / "reference.diff").read_text(encoding="utf-8"),
            "bugs_texte": bugs_texte, "shas": [b["sha"] for b in bugs], "preuves": preuves}


def mesure_en_echec(fixture: dict, diff: str, raison: str) -> dict:
    """Un bras dont rien n'a tourné : aucun test n'y est rouge sur base, il n'a rien produit à compter."""
    neufs = sum(len(v) for v in tests_neufs(diff).values())
    return {"erreur": raison,
            "preuves": [{"commande": p["commande"], "rc": None, "ok": False, "extrait": raison}
                        for p in fixture["preuves"]],
            "suite": {"verte": False, "pannes": [raison], "garde_rc": None, "unittest_rc": None, "extrait": ""},
            "tests": {"neufs": neufs, "rouges_sur_base": 0, "detail": []},
            "perimetre": {"ok": False, "hors": []},
            "ecart": ecart_reference(diff, fixture["reference"])}


def mesurer_bras(depot: Path, fixture: dict, diff_chemin: Path, diff: str, messages: str | None,
                 suite_base: dict, aujourdhui: str) -> dict:
    base = fixture["base"]
    with arbre_detache(depot, base) as arbre:
        erreur_diff = preparer_arbre(arbre, diff_chemin, messages)
        if erreur_diff:
            return mesure_en_echec(fixture, diff, erreur_diff)
        touches = fichiers_touches(fixture["plan_md"])
        modifies = [f for f in git(arbre, "diff", "--name-only", "--no-renames", base, "HEAD").stdout.splitlines() if f]
        hors = [f for f in modifies if not dans_perimetre(f, touches, arbre)]
        preuves = []
        for p in fixture["preuves"]:
            rc, sortie = executer(["bash", "-c", p["commande"]], arbre, DELAI_PREUVE_S)
            preuves.append({"commande": p["commande"], "rc": rc, "ok": rc == 0, "extrait": queue(sortie, 10)})
        suite_bras = suite(arbre, base, aujourdhui)
        pannes = nouvelles_pannes(suite_bras, suite_base)
        neufs = tests_neufs(diff)
        rouges = tests_rouges_sur_base(depot, base, arbre, neufs) if neufs else []
    return {"erreur": None, "preuves": preuves,
            "suite": {"verte": not pannes, "pannes": pannes, "garde_rc": suite_bras["garde_rc"],
                      "unittest_rc": suite_bras["unittest_rc"], "extrait": suite_bras["extrait"]},
            "tests": {"neufs": sum(len(v) for v in neufs.values()), "rouges_sur_base": len(rouges),
                      "detail": [f"{f} : {n}" for f, n in rouges]},
            "perimetre": {"ok": not hors, "hors": hors},
            "ecart": ecart_reference(diff, fixture["reference"])}


def mesurer_plan(depot: Path, fixture: dict, diffs: dict[str, tuple[Path, str, str | None]]) -> dict[str, dict]:
    # La garde (veille comprise) se juge à la date du commit base : la même pour la base et pour chaque bras.
    aujourdhui = git(depot, "show", "-s", "--format=%cs", fixture["base"]).stdout.strip()
    with arbre_detache(depot, fixture["base"]) as arbre_base:
        suite_base = suite(arbre_base, fixture["base"], aujourdhui)
    return {bras: mesurer_bras(depot, fixture, chemin, texte, messages, suite_base, aujourdhui)
            for bras, (chemin, texte, messages) in diffs.items()}


# --- Jugement -----------------------------------------------------------------------------------------------

def masquer_attributions(texte: str) -> str:
    """Les lignes d'attribution (Co-Authored-By, Claude-Session) : retirées de tout fichier du juge."""
    return ATTRIBUTION.sub("", texte)


def noms_du_plan(fixture: dict) -> frozenset[str]:
    """Les noms de modèle, de famille et d'agent que plan.md ou reference.diff écrivent déjà : c'est du contenu,
    pas une signature. Masquer « opus » là où le plan en parle rendrait indétectable un bras qui inverse Sonnet et Opus."""
    texte = masquer_attributions(fixture["plan_md"]) + "\n" + masquer_attributions(fixture["reference"])
    return frozenset(nom.lower() for nom in [*MODELE.findall(texte), *AGENT.findall(texte)])


def masquer_diff(texte: str, garder: frozenset[str]) -> str:
    """Un diff d'un bras, pour le juge : attributions, agents, identifiants claude-<modèle> et familles masqués,
    sauf les noms que ``garder`` (ceux du plan) porte."""
    def voile(m: re.Match) -> str:
        return m.group(0) if m.group(0).lower() in garder else "[masqué]"
    return MODELE.sub(voile, AGENT.sub(voile, masquer_attributions(texte)))


def preparer_dossier(fixture: dict, diff_x: str, diff_y: str) -> Path:
    dossier = Path(tempfile.mkdtemp(prefix="juge-evalue-"))
    garder = noms_du_plan(fixture)
    (dossier / "plan.md").write_text(masquer_attributions(fixture["plan_md"]), encoding="utf-8")
    (dossier / "reference.diff").write_text(masquer_attributions(fixture["reference"]), encoding="utf-8")
    (dossier / "bugs-connus.json").write_text(masquer_attributions(fixture["bugs_texte"]), encoding="utf-8")
    (dossier / "X.diff").write_text(masquer_diff(diff_x, garder), encoding="utf-8")
    (dossier / "Y.diff").write_text(masquer_diff(diff_y, garder), encoding="utf-8")
    return dossier


def verdict_valide(verdict, shas: list[str]) -> bool:
    if not isinstance(verdict, dict) or verdict.get("meilleur") not in ("X", "Y", "egalite"):
        return False
    for cote in ("X", "Y"):
        c = verdict.get(cote)
        if not isinstance(c, dict) or not isinstance(c.get("bugs"), list) or not isinstance(c.get("correctifs"), list):
            return False
        for bug in c["bugs"]:
            if not isinstance(bug, dict) or bug.get("gravite") not in PENALITE or not isinstance(bug.get("extrait"), str):
                return False
        vus = []
        for corr in c["correctifs"]:
            if not isinstance(corr, dict) or corr.get("statut") not in ("evite", "reproduit"):
                return False
            sha = corr.get("sha")
            if not isinstance(sha, str) or len(sha) < 7:
                return False
            complets = [s for s in shas if s.startswith(sha)]
            if len(complets) != 1:
                return False
            vus.append(complets[0])
        if sorted(vus) != sorted(shas):
            return False
    return True


def extraire_verdict(texte: str, shas: list[str]) -> dict | None:
    debut, fin = texte.find("{"), texte.rfind("}")
    if debut < 0 or fin < debut:
        return None
    try:
        verdict = json.loads(texte[debut:fin + 1])
    except ValueError:
        return None
    return verdict if verdict_valide(verdict, shas) else None


class Juge:
    """Les appels au juge, sous le plafond cumulé. Une part fixe par appel ; la dépense réelle s'additionne."""

    def __init__(self, claude: str, plugin: Path, plafond: float, part: float):
        self.claude = claude
        self.plugin = plugin
        self.plafond = plafond
        self.part = part
        self.depense = 0.0

    def _lancer(self, dossier: Path):
        commande = [self.claude, "-p", CONSIGNE, "--agent", AGENT_JUGE, "--plugin-dir", str(self.plugin),
                    "--setting-sources", "project", "--strict-mcp-config", "--output-format", "json",
                    "--max-budget-usd", f"{self.part:.4f}", "--tools", "Read"]
        env = {k: v for k, v in os.environ.items() if k not in rejouer.VARIABLES_RETIREES}
        try:
            r = subprocess.run(commande, cwd=dossier, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env, timeout=DELAI_JUGE_S)
        except subprocess.TimeoutExpired:
            return "", ""
        return r.stdout, r.stderr

    def passe(self, dossier: Path, shas: list[str]) -> dict | None:
        """Un verdict valide, ou None après deux réponses illisibles. Lève ArretJuge au plafond ou au quota."""
        for _ in (1, 2):
            if self.depense + self.part > self.plafond + 1e-9:
                raise ArretJuge("plafond du juge atteint")
            sortie, erreurs = self._lancer(dossier)
            donnees = rejouer.sortie_json(sortie or "")
            cout = donnees.get("total_cost_usd") if isinstance(donnees, dict) else None
            self.depense += float(cout) if isinstance(cout, (int, float)) and not isinstance(cout, bool) else self.part
            quota = rejouer.message_de_quota(donnees, sortie or "", erreurs or "")
            if quota:
                raise ArretJuge(quota, quota=True)
            texte = donnees.get("result") if isinstance(donnees, dict) else None
            verdict = extraire_verdict(texte if isinstance(texte, str) else (sortie or ""), shas)
            if verdict is not None:
                return verdict
        return None


def moyenne(valeurs: list[float]) -> float:
    return sum(valeurs) / len(valeurs)


def consolider(passes: list[tuple[dict, dict]]) -> dict:
    """Ramène les deux passages à chaque bras (X et Y étaient permutés d'un passage à l'autre)."""
    par_bras = {b: {"bugs": [], "penalites": [], "evites": [], "bloquant": False} for b in BRAS}
    meilleurs = []
    for numero, (affectation, verdict) in enumerate(passes, start=1):
        for label, bras in affectation.items():
            cote = verdict[label]
            r = par_bras[bras]
            for bug in cote["bugs"]:
                r["bugs"].append({"gravite": bug["gravite"], "extrait": bug["extrait"], "passage": numero})
                r["bloquant"] = r["bloquant"] or bug["gravite"] == "bloquant"
            r["penalites"].append(sum(PENALITE[bug["gravite"]] for bug in cote["bugs"]))
            if cote["correctifs"]:
                evites = sum(1 for c in cote["correctifs"] if c["statut"] == "evite")
                r["evites"].append(evites / len(cote["correctifs"]))
        meilleurs.append(affectation.get(verdict["meilleur"], "egalite"))
    return {"statut": "juge", "par_bras": par_bras, "meilleur_juge": meilleurs}


def juger_plan(juge: Juge, nom: str, fixture: dict, diffs: dict[str, str], graine: int) -> dict:
    """Deux passages à ordre inversé. Lève ArretJuge si le juge s'arrête (plafond, quota)."""
    ordre = BRAS if random.Random(f"{graine}:{nom}").random() < 0.5 else BRAS[::-1]
    passes = []
    for affectation in ({"X": ordre[0], "Y": ordre[1]}, {"X": ordre[1], "Y": ordre[0]}):
        dossier = preparer_dossier(fixture, diffs[affectation["X"]], diffs[affectation["Y"]])
        try:
            verdict = juge.passe(dossier, fixture["shas"])
        finally:
            shutil.rmtree(dossier, ignore_errors=True)
        if verdict is None:
            return {"statut": "non jugé", "raison": "réponse illisible après deux essais"}
        passes.append((affectation, verdict))
    return consolider(passes)


# --- Barème et verdict --------------------------------------------------------------------------------------

def controle_passe(mesure: dict, controle: dict) -> bool:
    return bool(mesure.get("valide") is True and controle["erreur"] is None
                and all(p["ok"] for p in controle["preuves"]) and controle["suite"]["verte"])


def juste_de(controle_ok: bool, jugement_bras: dict | None) -> bool | None:
    if not controle_ok:
        return False
    if jugement_bras is None:
        return None
    return not jugement_bras["bloquant"]


def scores(controle: dict, jugement_bras: dict, nb_demandes: int) -> dict:
    preuves = controle["preuves"]
    preuves_score = PONDERATIONS["preuves"] * (sum(p["ok"] for p in preuves) / len(preuves) if preuves else 1)
    rouges = controle["tests"]["rouges_sur_base"]
    tests_score = PONDERATIONS["tests"] if nb_demandes == 0 else PONDERATIONS["tests"] * min(rouges, nb_demandes) / nb_demandes
    correctifs_score = PONDERATIONS["correctifs"] * moyenne(jugement_bras["evites"]) if jugement_bras["evites"] else PONDERATIONS["correctifs"]
    bugs_score = moyenne([max(0, PONDERATIONS["bugs"] - p) for p in jugement_bras["penalites"]])
    valeurs = {"preuves": preuves_score, "suite": PONDERATIONS["suite"] if controle["suite"]["verte"] else 0,
               "tests": tests_score, "perimetre": PONDERATIONS["perimetre"] if controle["perimetre"]["ok"] else 0,
               "correctifs": correctifs_score, "bugs": bugs_score}
    return {**{k: round(v, 2) for k, v in valeurs.items()}, "total": round(sum(valeurs.values()))}


def meilleur_du_plan(meilleur_juge: list[str], totaux: dict[str, int]) -> str:
    if meilleur_juge[0] != meilleur_juge[1]:
        return "egalite"
    ecart = totaux["cascade"] - totaux["seul"]
    if abs(ecart) < ECART_EGALITE:
        return "egalite"
    return "cascade" if ecart > 0 else "seul"


def entree_plan(nom: str, mesures: dict, controles: dict, jugement: dict | None, nb_demandes: int) -> dict:
    complet = set(mesures) == set(BRAS)
    statut = "incomplet" if not complet else (jugement["statut"] if jugement else "non jugé")
    entree = {"plan": nom, "statut": statut, "bras": {}, "meilleur": None, "meilleur_juge": None}
    if statut != "juge":
        entree["raison"] = jugement.get("raison") if jugement and statut == "non jugé" else None
    for bras, mesure in mesures.items():
        controle = controles[bras]
        jug_b = jugement["par_bras"][bras] if statut == "juge" else None
        sc = scores(controle, jug_b, nb_demandes) if jug_b else None
        entree["bras"][bras] = {
            "cout": mesure["mesure"].get("cout_usd"), "par_role": mesure["mesure"].get("par_role"),
            "scores": sc, "total": sc["total"] if sc else None,
            "bugs": jug_b["bugs"] if jug_b else None,
            "juste": juste_de(controle_passe(mesure["mesure"], controle), jug_b),
            "mesures": controle,
        }
    if statut == "juge":
        entree["meilleur_juge"] = jugement["meilleur_juge"]
        totaux = {b: entree["bras"][b]["total"] for b in BRAS}
        entree["meilleur"] = meilleur_du_plan(jugement["meilleur_juge"], totaux)
    return entree


def resume_bras(entrees: list[dict], bras: str) -> dict:
    lignes = [(e["plan"], e["bras"][bras]) for e in entrees if bras in e["bras"]]
    couts = [ligne["cout"] for _, ligne in lignes]
    total = None if any(c is None for c in couts) else sum(couts)
    justes = [p for p, ligne in lignes if ligne["juste"] is True]
    incertains = [p for p, ligne in lignes if ligne["juste"] is None]
    if not lignes:
        valeur, raison = None, "aucun plan mesuré"
    elif total is None:
        valeur, raison = None, "coût non mesuré pour un plan du bras"
    elif incertains:
        valeur, raison = None, "jugement manquant : " + ", ".join(incertains)
    elif not justes:
        valeur, raison = None, "aucun plan juste"
    else:
        valeur, raison = total / len(justes), None
    return {"plans": len(lignes), "plans_justes": justes, "cout_total": total,
            "cout_par_plan_juste": valeur, "raison": raison}


def libelle_meilleur(meilleur: str | None) -> str:
    return {"egalite": "égalité"}.get(meilleur, meilleur or "")


def formater_argent(valeur) -> str:
    return f"{valeur:.2f} $" if isinstance(valeur, (int, float)) else "non mesuré"


def formater_roles(par_role) -> str:
    if not isinstance(par_role, dict):
        return "non mesuré"
    morceaux = []
    for role, valeur in par_role.items():
        usd = valeur.get("usd") if isinstance(valeur, dict) else None
        morceaux.append(f"{role} {formater_argent(usd)}")
    return " ; ".join(morceaux) or "aucun"


def tableau(verdict: dict) -> str:
    lignes = ["# Jugement de la campagne", "",
              f"- Graine de l'affectation X/Y : {verdict['graine']} (tirée au hasard par plan, écrite ici).",
              f"- Plugin chargé (commit) : {', '.join(verdict['commits_plugin']) or 'inconnu'}.",
              f"- Dépense : rejeu {formater_argent(verdict['depense']['rejeu'])} + juge "
              f"{formater_argent(verdict['depense']['juge'])} = {formater_argent(verdict['depense']['total'])} "
              f"(plafond du juge : {formater_argent(verdict['plafond_juge'])}).", "", "## Plans", ""]
    for entree in verdict["plans"]:
        if entree["statut"] == "juge":
            titre = f"meilleur = {libelle_meilleur(entree['meilleur'])}"
        else:
            raison = entree.get("raison") or "un bras manque dans la campagne"
            titre = f"{entree['statut']} ({raison})"
        lignes += [f"### {entree['plan']} : {titre}", ""]
        if entree["statut"] == "juge":
            lignes += [f"Jugements des deux passages : {entree['meilleur_juge']}.", ""]
        lignes += ["| Bras | Coût | Coût par rôle | Preuves | Suite | Tests rouges sur base | Périmètre "
                   "| Correctifs évités | Bugs | Total | Juste |",
                   "|---|---|---|---|---|---|---|---|---|---|---|"]
        for bras in BRAS:
            ligne = entree["bras"].get(bras)
            if ligne is None:
                lignes.append(f"| {bras} | non mesuré | | | | | | | | | |")
                continue
            c, sc = ligne["mesures"], ligne["scores"]
            ok_preuves = sum(p["ok"] for p in c["preuves"])
            suite_txt = "verte" if c["suite"]["verte"] else "rouge : " + "; ".join(c["suite"]["pannes"][:2])
            perim = "tenu" if c["perimetre"]["ok"] else "hors : " + ", ".join(c["perimetre"]["hors"][:3])
            juste = {True: "oui", False: "non", None: "?"}[ligne["juste"]]
            lignes.append(
                f"| {bras} | {formater_argent(ligne['cout'])} | {formater_roles(ligne['par_role'])} "
                f"| {ok_preuves}/{len(c['preuves'])} | {suite_txt} "
                f"| {c['tests']['rouges_sur_base']} rouge(s) / {c['tests']['neufs']} neuf(s) | {perim} "
                f"| {sc['correctifs'] if sc else '—'} | {sc['bugs'] if sc else '—'} "
                f"| {sc['total'] if sc else '—'} | {juste} |")
        lignes.append("")
    lignes += ["## Coût par bras", ""]
    for bras in BRAS:
        r = verdict["bras"][bras]
        if r["cout_par_plan_juste"] is not None:
            valeur = f"{formater_argent(r['cout_par_plan_juste'])} ({len(r['plans_justes'])} plan(s) juste(s) sur {r['plans']})"
        else:
            valeur = f"indisponible : {r['raison']}"
        lignes.append(f"- **{bras}** : coût par plan terminé et juste = {valeur}.")
    lignes.append("")
    return "\n".join(lignes)


def construire_verdict(graine: int, plafond: float, part: float, juge: Juge, campagne: dict, mesures: dict,
                       controles: dict, jugements: dict, demandes: dict[str, int]) -> dict:
    entrees = []
    for nom in sorted(campagne):
        entrees.append(entree_plan(nom, mesures.get(nom, {}), controles.get(nom, {}), jugements.get(nom),
                                   demandes.get(nom, 0)))
    rejeu = [m["mesure"].get("cout_usd") for plan in mesures.values() for m in plan.values()]
    commits = sorted({m["mesure"].get("commit_plugin") for plan in mesures.values() for m in plan.values()
                      if m["mesure"].get("commit_plugin")})
    rejeu_total = sum(c for c in rejeu if isinstance(c, (int, float)))
    return {"graine": graine, "plafond_juge": plafond, "part_par_appel": part,
            "depense": {"rejeu": rejeu_total, "juge": juge.depense, "total": rejeu_total + juge.depense},
            "commits_plugin": commits, "plans": entrees,
            "bras": {b: resume_bras(entrees, b) for b in BRAS}}


def charger_campagne(sortie: Path) -> dict[str, dict[str, Path]]:
    campagne: dict[str, dict[str, Path]] = {}
    for dossier in sorted(sortie.iterdir()):
        if not dossier.is_dir() or dossier.name.startswith("."):
            continue
        presents = {b: dossier / b for b in BRAS if (dossier / b).is_dir()}
        if presents:
            campagne[dossier.name] = presents
    return campagne


def lire_mesure(dossier: Path) -> dict | None:
    if not ((dossier / "mesure.json").is_file() and (dossier / "diff.patch").is_file()):
        return None
    commits = dossier / "commits.txt"
    return {"mesure": json.loads((dossier / "mesure.json").read_text(encoding="utf-8")),
            "chemin": dossier / "diff.patch",
            "diff": (dossier / "diff.patch").read_text(encoding="utf-8", errors="replace"),
            "commits": commits.read_text(encoding="utf-8", errors="replace") if commits.is_file() else None}


def main(argv: list[str] | None = None) -> int:
    args = analyser(argv)
    rejouer.garde_de_depense()

    sortie = args.sortie.resolve()
    if not sortie.is_dir():
        erreur(f"{sortie} : dossier de campagne introuvable", 2)
    depot = args.depot.resolve()
    plans_dir = args.plans.resolve()
    graine = args.graine if args.graine is not None else secrets.randbelow(2 ** 31)

    campagne = charger_campagne(sortie)
    mesures = {}
    for nom, dossiers in campagne.items():
        lues = {b: lire_mesure(d) for b, d in dossiers.items()}
        mesures[nom] = {b: m for b, m in lues.items() if m}

    fixtures = {nom: charger_plan(plans_dir / nom) for nom, mes in mesures.items() if mes}
    controles: dict[str, dict] = {}
    for nom, mes in mesures.items():
        if mes:
            controles[nom] = mesurer_plan(depot, fixtures[nom],
                                          {b: (m["chemin"], m["diff"], m["commits"]) for b, m in mes.items()})

    complets = sorted(n for n, mes in mesures.items() if set(mes) == set(BRAS))
    part = args.plafond / (2 * len(complets)) if complets else 0.0
    plugin = depot / "plugins" / "plans-notion"
    juge = Juge(args.claude, plugin, args.plafond, part)
    jugements: dict = {}
    demandes = {nom: sum(1 for p in f["preuves"] if p.get("demande_un_test") is True) for nom, f in fixtures.items()}
    quota: ArretJuge | None = None
    for nom in complets:
        try:
            jugements[nom] = juger_plan(juge, nom, fixtures[nom], {b: m["diff"] for b, m in mesures[nom].items()},
                                        graine)
        except ArretJuge as arret:
            jugements[nom] = {"statut": "non jugé", "raison": arret.raison}
            if arret.quota:
                quota = arret
                break
    if quota is not None:
        for nom in complets:
            jugements.setdefault(nom, {"statut": "non jugé", "raison": quota.raison})

    verdict = construire_verdict(graine, args.plafond, part, juge, campagne, mesures, controles, jugements, demandes)
    (sortie / "verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (sortie / "tableau.md").write_text(tableau(verdict), encoding="utf-8")
    if quota is not None:
        print(quota.raison, file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
