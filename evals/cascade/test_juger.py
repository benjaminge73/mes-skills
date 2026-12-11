"""Tests de ``juger.py`` : mesurer les rejeux d'une campagne sans modèle, puis les faire juger à l'aveugle.

Aucun test ne lance le vrai ``claude`` (une dépense) : ``--claude`` pointe sur un faux exécutable écrit
dans le test. Le faux enregistre ce qu'il reçoit (arguments, consigne, fichiers de son dossier courant)
dans un journal, et rend un verdict fixé par ``FAKE_VERDICT``. Chaque cas lance ``juger.py`` en
sous-processus sur un petit dépôt git temporaire (un vrai ``git worktree``, de vrais diffs) et observe son
code retour, ses fichiers de sortie et ce que le faux a reçu : le contrat, pas le détail du code.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ICI = Path(__file__).resolve().parent
SCRIPT = ICI / "juger.py"
NOM_PLAN = "plan-test"

# Ce que le juge ne reçoit jamais dans ses arguments, sa consigne ou le nom de son dossier : un nom de bras,
# de modèle, d'agent, ou une attribution.
PROHIBE = re.compile(r"\b(?:cascade|seul|opus|sonnet|haiku|fable)\b|claude-|plans-notion:|"
                     r"Co-Authored-By|Claude-Session|plan-test", re.IGNORECASE)
# Le nom d'un bras ne sort dans aucun fichier du juge, sous aucune forme.
BRAS = re.compile(r"\b(?:cascade|seul)\b")
ATTRIBUTION = re.compile(r"Co-Authored-By|Claude-Session", re.IGNORECASE)
FICHIERS_DU_JUGE = {"plan.md", "reference.diff", "bugs-connus.json", "X.diff", "Y.diff"}

# Une garde qui échoue si le module porte le marqueur CASSE : la suite du bras peut rougir sans que base rougisse.
# Sous GITHUB_ACTIONS (runner), elle sort en 2, comme le fait ci_locale sur une PR vide : aucune garde n'y est
# ni verte ni rouge, et une garde rouge d'un bras y disparaît. Elle affiche aussi les messages de commit du bras.
FAUX_CI = """#!/usr/bin/env bash
# Faux ci_locale des tests : la garde échoue si scripts/module.py contient CASSE.
if [ "$1" != garde ]; then exit 64; fi
if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "garde : refusée sous GITHUB_ACTIONS"; exit 2; fi
echo "veille=${CI_LOCALE_VEILLE_AUJOURDHUI:-absente}"
echo "messages du bras :"
git log --format=%B "$BASE_REF..HEAD"
if grep -q CASSE scripts/module.py 2>/dev/null; then exit 1; fi
exit 0
"""

TEST_BASE = """import unittest


class TestBase(unittest.TestCase):
    def test_vrai(self):
        self.assertTrue(True)
"""

MODULE_OK = "def f():\n    return 1\n"
TEST_NOUVEAU = (
    "import unittest\n"
    "from scripts import module\n\n\n"
    "class TestNouveau(unittest.TestCase):\n"
    "    def test_f_rend_un(self):\n"
    "        self.assertEqual(module.f(), 1)\n"
)
# Un test pytest : une fixture, un test qui ne dépend que d'elle (passe sur base), un test qui importe le module
# du bras (absent de base : rouge sur base).
TEST_PYTEST = (
    "import pytest\n\n\n"
    "@pytest.fixture\n"
    "def valeur():\n"
    "    return 1\n\n\n"
    "def test_fixture_rend_valeur(valeur):\n"
    "    assert valeur == 1\n\n\n"
    "def test_module_rend_un():\n"
    "    from scripts import module\n"
    "    assert module.f() == 1\n"
)
# Un test de plugin rouge : la suite des plugins (plugins/*/tests) doit le voir, la suite des scripts non.
TEST_CASSE_PLUGIN = (
    "import unittest\n\n\n"
    "class TestCasse(unittest.TestCase):\n"
    "    def test_casse(self):\n"
    "        self.fail('plugin rouge')\n"
)
BON_CASCADE = {"scripts/module.py": MODULE_OK, "scripts/test_nouveau.py": TEST_NOUVEAU}
BON_SEUL = {"scripts/module.py": MODULE_OK + "# variante\n", "scripts/test_nouveau.py": TEST_NOUVEAU}
CASSE = {"scripts/module.py": MODULE_OK + "# CASSE\n", "scripts/test_nouveau.py": TEST_NOUVEAU}
NOTES_AVEC_ATTRIBUTION = (
    "Relu.\n"
    "Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>\n"
    "Claude-Session: https://claude.ai/code/session_xyz\n"
    "Modèle claude-sonnet-5-5, agent plans-notion:executant, relu par opus.\n"
)
# Le plan écrit « opus » (du contenu) mais pas le modèle ni l'agent de NOTES_AVEC_ATTRIBUTION.
LIGNE_AVEC_OPUS = "Relire avec opus.\n"

# Faux claude : journalise son invocation et son dossier courant, rend un verdict au format de claude -p.
# Par défaut le verdict ne voit aucun défaut ; FAKE_VERDICT=penalise_Y pénalise toujours l'étiquette Y
# (deux défauts majeurs) et dit « X » ; FAKE_VERDICT=prefere_X dit toujours « X », sans défaut.
FAUX_CLAUDE = r"""#!@PY@
import json, os, pathlib, sys
argv = sys.argv[1:]
obs = pathlib.Path(os.environ["FAKE_OBS"])
consigne = argv[argv.index("-p") + 1]
cwd = pathlib.Path.cwd()
fichiers = {p.name: p.read_text(encoding="utf-8") for p in sorted(cwd.iterdir())}
with (obs / "appels.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": argv, "consigne": consigne, "cwd": str(cwd), "fichiers": fichiers},
                       ensure_ascii=False) + "\n")
shas = [entree["sha"] for entree in json.loads(fichiers["bugs-connus.json"])]
def cote(gravites):
    return {"bugs": [{"gravite": g, "extrait": "ligne 1"} for g in gravites],
            "correctifs": [{"sha": s, "statut": "evite", "extrait": "ligne 1"} for s in shas]}
x, y, meilleur = cote([]), cote([]), "egalite"
if os.environ.get("FAKE_VERDICT") == "penalise_Y":
    y, meilleur = cote(["majeur", "majeur"]), "X"
elif os.environ.get("FAKE_VERDICT") == "prefere_X":
    meilleur = "X"
verdict = {"X": x, "Y": y, "meilleur": meilleur}
print(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                  "result": "Verdict :\n```json\n" + json.dumps(verdict) + "\n```",
                  "total_cost_usd": 0.01}))
"""


def git(depot: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(depot), *args], check=True, capture_output=True,
                          text=True).stdout


def diff_de(racine: Path, depot: Path, base: str, modifications: dict[str, str]) -> str:
    """Le diff qu'un bras produirait : des fichiers écrits sur base, en ``git diff --cached --binary``."""
    arbre = Path(tempfile.mkdtemp(prefix="juger-test-arbre-")) / "arbre"
    git(depot, "worktree", "add", "--detach", str(arbre), base)
    try:
        for chemin, contenu in modifications.items():
            cible = arbre / chemin
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(contenu, encoding="utf-8")
        git(arbre, "add", "-A")
        return git(arbre, "diff", "--cached", "--binary", base)
    finally:
        git(depot, "worktree", "remove", "--force", str(arbre))
        shutil.rmtree(arbre.parent, ignore_errors=True)


def plan_md(extra: str = "") -> str:
    return ("# Plan de test\n\n"
            "| Étape | Fichiers touchés | Dépend de | Relecture |\n"
            "|---|---|---|---|\n"
            "| 1 | `scripts/module.py`, `scripts/test_nouveau.py` | — | étape |\n\n"
            "### Étape 1 — le module\n"
            "- **Résultat attendu** : une fonction `f` qui rend 1.\n"
            "- **Fichiers touchés** : `scripts/module.py` (créé), `scripts/test_nouveau.py` (créé).\n"
            "- **Preuve de fin** : `python3 -m unittest scripts/test_nouveau.py` rend 0.\n"
            + extra)


class JugerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="juger-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.depot = self.tmp / "depot"
        (self.depot / "scripts").mkdir(parents=True)
        (self.depot / "scripts" / "ci_locale.sh").write_text(FAUX_CI, encoding="utf-8")
        (self.depot / "scripts" / "test_base.py").write_text(TEST_BASE, encoding="utf-8")
        (self.depot / "README.md").write_text("base\n", encoding="utf-8")
        git(self.depot, "init", "-q")
        git(self.depot, "config", "user.email", "test@example.invalid")
        git(self.depot, "config", "user.name", "test")
        git(self.depot, "add", "-A")
        git(self.depot, "commit", "-q", "-m", "base")
        self.base = git(self.depot, "rev-parse", "HEAD").strip()
        self.faux = self.tmp / "faux-claude"
        self.faux.write_text(FAUX_CLAUDE.replace("@PY@", sys.executable), encoding="utf-8")
        self.faux.chmod(self.faux.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def diff(self, modifications: dict[str, str]) -> str:
        return diff_de(self.tmp, self.depot, self.base, modifications)

    def fixture(self, nom: str, reference: str = "", bugs: list | None = None, extra: str = "") -> None:
        dossier = self.tmp / "plans" / nom
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "plan.md").write_text(plan_md(extra), encoding="utf-8")
        (dossier / "base").write_text(self.base + "\n", encoding="utf-8")
        (dossier / "reference.diff").write_text(reference, encoding="utf-8")
        (dossier / "bugs-connus.json").write_text(json.dumps(bugs or []), encoding="utf-8")
        (dossier / "preuves.json").write_text(json.dumps([
            {"etape": "1", "demande_un_test": True, "commande": "python3 -m unittest scripts/test_nouveau.py"},
        ]), encoding="utf-8")

    def bras(self, sortie: Path, plan: str, bras: str, diff: str, cout: float = 1.0,
             commits: str | None = None) -> None:
        dossier = sortie / plan / bras
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "diff.patch").write_text(diff, encoding="utf-8")
        mesure = {"plan": plan, "bras": bras, "commit_plugin": "0123456789ab", "cout_usd": cout,
                  "par_role": {"executant": {"usd": cout * 0.8, "modeles": []},
                               "relecteur": {"usd": cout * 0.2, "modeles": []}},
                  "valide": True, "raisons_invalide": []}
        (dossier / "mesure.json").write_text(json.dumps(mesure), encoding="utf-8")
        if commits is not None:
            (dossier / "commits.txt").write_text(commits, encoding="utf-8")

    def lancer(self, sortie: Path, *, verdict: str = "neutre", demande: bool = True,
               env_plus: dict | None = None):
        obs = Path(tempfile.mkdtemp(prefix="juger-test-obs-", dir=self.tmp))
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "EVALS_DEMANDE_PAR_BENJAMIN")}
        if demande:
            env["EVALS_DEMANDE_PAR_BENJAMIN"] = "1"
        env.update(FAKE_OBS=str(obs), FAKE_VERDICT=verdict)
        env.update(env_plus or {})
        r = subprocess.run([sys.executable, str(SCRIPT), "--sortie", str(sortie), "--plafond", "1.0",
                            "--plans", str(self.tmp / "plans"), "--depot", str(self.depot),
                            "--claude", str(self.faux), "--graine", "7"],
                           env=env, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        return r, obs

    @staticmethod
    def appels(obs: Path) -> list[dict]:
        journal = obs / "appels.jsonl"
        if not journal.is_file():
            return []
        return [json.loads(ligne) for ligne in journal.read_text(encoding="utf-8").splitlines()]

    @staticmethod
    def verdict(sortie: Path) -> dict:
        return json.loads((sortie / "verdict.json").read_text(encoding="utf-8"))

    @staticmethod
    def plan_de(verdict: dict, nom: str) -> dict:
        return next(p for p in verdict["plans"] if p["plan"] == nom)

    def test_bras_masques(self):
        # Panne, selon ce que le juge reçoit. Dans les diffs X et Y : une attribution, un nom d'agent, un identifiant
        # claude-<modèle> ou une famille absents du plan sont masqués ; un nom que le plan écrit (« opus ») reste, sinon
        # un bras qui inverse Sonnet et Opus serait indétectable. Le nom d'un bras ne sort dans aucun fichier.
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE), extra=LIGNE_AVEC_OPUS,
                     bugs=[{"sha": "a" * 40, "date": "2026-11-30T00:00:00Z",
                            "sujet": "fix : relu avec claude-sonnet-5-5", "fichiers": []}])
        diff_c = self.diff({**BON_CASCADE, "docs/notes.md": NOTES_AVEC_ATTRIBUTION})
        diff_s = self.diff(BON_SEUL)
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", diff_c)
        self.bras(sortie, NOM_PLAN, "seul", diff_s)
        r, obs = self.lancer(sortie)
        self.assertEqual(r.returncode, 0, r.stderr)
        appels = self.appels(obs)
        self.assertGreaterEqual(len(appels), 2, "le juge n'a pas été appelé deux fois")
        for appel in appels:
            argv = list(appel["argv"])
            i = argv.index("--agent")  # le nom de l'agent appelé : c'est l'invocation, pas une donnée du juge
            del argv[i:i + 2]
            self.assertFalse(PROHIBE.search(" ".join(argv)), f"argument interdit : {argv}")
            self.assertFalse(PROHIBE.search(appel["consigne"]), "la consigne nomme un bras, un modèle ou un agent")
            self.assertFalse(PROHIBE.search(appel["cwd"]), "le dossier du juge nomme un bras ou un plan")
            self.assertEqual(set(appel["fichiers"]), FICHIERS_DU_JUGE)
            for nom, contenu in appel["fichiers"].items():
                self.assertFalse(BRAS.search(contenu), f"{nom} contient le nom d'un bras")
                self.assertFalse(ATTRIBUTION.search(contenu), f"{nom} contient une attribution")
            diffs = appel["fichiers"]["X.diff"] + appel["fichiers"]["Y.diff"]
            self.assertNotIn("claude-sonnet-5-5", diffs, "un identifiant absent du plan n'est pas masqué")
            self.assertNotIn("plans-notion:executant", diffs, "un nom d'agent n'est pas masqué")
            self.assertIn("[masqué]", diffs)
            self.assertIn("opus", diffs, "un nom présent dans le plan a été masqué à tort")
            self.assertIn("opus", appel["fichiers"]["plan.md"], "plan.md ne doit pas être masqué")

    def test_garde_mesuree_hors_runner(self):
        # Panne : sur le runner GitHub (GITHUB_ACTIONS=true hérité), ci_locale.sh garde sort en 2 sur base comme sur
        # chaque bras : une garde rouge d'un bras disparaît. Ici le bras seul casse la garde sans toucher aux tests.
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff(BON_CASCADE))
        self.bras(sortie, NOM_PLAN, "seul", self.diff(CASSE))
        r, _ = self.lancer(sortie, env_plus={"GITHUB_ACTIONS": "true"})
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = self.plan_de(self.verdict(sortie), NOM_PLAN)
        seul = plan["bras"]["seul"]["mesures"]["suite"]
        self.assertEqual(seul["garde_rc"], 1, "la garde rouge du bras n'a pas été mesurée hors runner")
        self.assertFalse(seul["verte"])
        self.assertFalse(plan["bras"]["seul"]["juste"])
        self.assertTrue(plan["bras"]["cascade"]["mesures"]["suite"]["verte"])

    def test_messages_de_commit_du_bras_gardes(self):
        # Panne : les messages de commit du bras perdus au rejeu. check_lecon_a_son_cas.py lit « Eval-cas: » dans
        # git log base..HEAD : le commit jetable doit porter les messages du bras (commits.txt), et un bras sans
        # commits.txt reçoit un message neutre.
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff(BON_CASCADE), commits="fait\n\nEval-cas: aucun - test\n")
        self.bras(sortie, NOM_PLAN, "seul", self.diff(BON_SEUL))
        r, _ = self.lancer(sortie)
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = self.plan_de(self.verdict(sortie), NOM_PLAN)
        self.assertIn("Eval-cas: aucun - test", plan["bras"]["cascade"]["mesures"]["suite"]["extrait"])
        self.assertIn("juge : rejeu jetable", plan["bras"]["seul"]["mesures"]["suite"]["extrait"])

    def test_garde_de_veille_datee_du_commit_base(self):
        # Panne : la garde (veille comprise) tourne à la date du jour au lieu de celle du commit base du plan. Une
        # passe de veille trop vieille serait alors refusée à tort, ou une passe trop ancienne acceptée à tort, selon le
        # jour du rejeu. Le commit base est daté ici du 3 novembre 2026 : la garde des bras et celle de la base la reçoivent.
        env = {**os.environ, "GIT_COMMITTER_DATE": "2026-11-03T10:00:00+00:00"}
        subprocess.run(["git", "-C", str(self.depot), "commit", "--amend", "-q", "--no-edit"],
                       env=env, check=True, capture_output=True)
        self.base = git(self.depot, "rev-parse", "HEAD").strip()
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff(BON_CASCADE))
        self.bras(sortie, NOM_PLAN, "seul", self.diff(BON_SEUL))
        r, _ = self.lancer(sortie)
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = self.plan_de(self.verdict(sortie), NOM_PLAN)
        for bras in ("cascade", "seul"):
            with self.subTest(bras=bras):
                self.assertIn("veille=2026-11-03", plan["bras"][bras]["mesures"]["suite"]["extrait"])

    def test_suite_des_plugins_comptee(self):
        # Panne : ci_locale.sh joue aussi plugins/*/tests, juger ne jouait que scripts/. Un test de plugin rouge sur le
        # bras passait pour une suite verte.
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        casse = {"plugins/plans-notion/tests/test_casse.py": TEST_CASSE_PLUGIN}
        self.bras(sortie, NOM_PLAN, "cascade", self.diff({**BON_CASCADE, **casse}))
        self.bras(sortie, NOM_PLAN, "seul", self.diff(BON_SEUL))
        r, _ = self.lancer(sortie)
        self.assertEqual(r.returncode, 0, r.stderr)
        cascade = self.plan_de(self.verdict(sortie), NOM_PLAN)["bras"]["cascade"]
        self.assertFalse(cascade["mesures"]["suite"]["verte"], cascade["mesures"]["suite"]["pannes"])
        self.assertNotEqual(cascade["mesures"]["suite"]["unittest_rc"], 0)
        self.assertTrue(any("unittest" in p for p in cascade["mesures"]["suite"]["pannes"]))
        self.assertFalse(cascade["juste"])

    def test_test_pytest_compte_par_test(self):
        # Panne : un test pytest (fonction de module, fixture) compté « rouge sur base » parce qu'unittest n'en trouve
        # aucun. test_fixture_rend_valeur passe sur base : il ne compte pas. test_module_rend_un importe le module du
        # bras, absent de base : il compte, seul.
        # Sans pytest sur le poste (job `validation` de la CI), juger.py compte tous les tests neufs rouges : ce cas
        # ne se joue qu'avec un interpréteur qui a pytest, comme le runner de la campagne (apt python3-pytest).
        if not any(subprocess.run([py, "-c", "import pytest"], capture_output=True, stdin=subprocess.DEVNULL).returncode == 0
                   for py in (sys.executable, "/usr/bin/python3") if Path(py).exists()):
            self.skipTest("pytest absent : le comptage par test ne se joue pas")
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff({**BON_CASCADE, "scripts/test_fixture_pytest.py": TEST_PYTEST}))
        self.bras(sortie, NOM_PLAN, "seul", self.diff(BON_SEUL))
        r, _ = self.lancer(sortie)
        self.assertEqual(r.returncode, 0, r.stderr)
        tests = self.plan_de(self.verdict(sortie), NOM_PLAN)["bras"]["cascade"]["mesures"]["tests"]
        self.assertEqual(tests["neufs"], 3, tests)
        # test_f_rend_un (test_nouveau.py) importe aussi le module absent de base : il est rouge, lui aussi.
        self.assertEqual(sorted(tests["detail"]), sorted([
            "scripts/test_fixture_pytest.py : test_module_rend_un",
            "scripts/test_nouveau.py : test_f_rend_un",
        ]), tests)
        self.assertEqual(tests["rouges_sur_base"], 2, tests)

    def test_divergence_des_passages_egalite_meme_avec_ecart(self):
        # Panne : la règle « passages divergents -> égalité » retirée. Le juge dit toujours « X » : les deux passages
        # désignent un bras différent comme meilleur. Le bras cascade a un fichier hors périmètre (-10 points) : sans
        # la règle, les totaux désigneraient seul. Le plan doit rester « egalite ».
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff({**BON_CASCADE, "docs/notes.md": "notes\n"}))
        self.bras(sortie, NOM_PLAN, "seul", self.diff(BON_SEUL))
        r, _ = self.lancer(sortie, verdict="prefere_X")
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = self.plan_de(self.verdict(sortie), NOM_PLAN)
        ecart = abs(plan["bras"]["cascade"]["total"] - plan["bras"]["seul"]["total"])
        self.assertGreaterEqual(ecart, 5, "les totaux ne s'écartent pas assez : le cas ne prouve rien")
        self.assertEqual(len(set(plan["meilleur_juge"])), 2, "les deux passages devaient diverger")
        self.assertEqual(plan["meilleur"], "egalite")

    def test_ordre_inverse(self):
        # Panne : un juge qui préfère toujours le premier diff présenté fait gagner un bras. Ici, le juge
        # pénalise toujours l'étiquette Y et dit « X » : d'un passage à l'autre les bras changent d'étiquette,
        # les deux verdicts se contredisent, et le plan est « egalite ».
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff(BON_CASCADE))
        self.bras(sortie, NOM_PLAN, "seul", self.diff(BON_SEUL))
        r, obs = self.lancer(sortie, verdict="penalise_Y")
        self.assertEqual(r.returncode, 0, r.stderr)
        appels = self.appels(obs)
        self.assertEqual(len(appels), 2)
        self.assertNotEqual(appels[0]["fichiers"]["X.diff"], appels[1]["fichiers"]["X.diff"],
                            "le second passage n'a pas présenté les diffs dans l'ordre inverse")
        self.assertEqual(self.plan_de(self.verdict(sortie), NOM_PLAN)["meilleur"], "egalite")

    def test_suite_rouge_pas_juste(self):
        # Panne : un bras au score élevé mais dont la suite est rouge compté comme juste.
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff(CASSE))
        self.bras(sortie, NOM_PLAN, "seul", self.diff(BON_SEUL))
        r, _ = self.lancer(sortie)
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = self.plan_de(self.verdict(sortie), NOM_PLAN)
        self.assertFalse(plan["bras"]["cascade"]["juste"], "une suite rouge a été comptée juste")
        self.assertEqual(plan["bras"]["cascade"]["scores"]["suite"], 0)
        self.assertTrue(plan["bras"]["seul"]["juste"])

    def test_diff_non_applique_ne_compte_aucun_test_rouge(self):
        # Panne : un bras dont le diff ne s'applique pas sur base (rien n'a tourné) reçoit « rouges sur base = tests
        # neufs » : jusqu'à 15 points de tests. Le diff ci-dessous ajoute un test dans un fichier que base n'a pas.
        diff_casse = ("diff --git a/scripts/absent_test.py b/scripts/absent_test.py\n"
                      "--- a/scripts/absent_test.py\n"
                      "+++ b/scripts/absent_test.py\n"
                      "@@ -1 +1,2 @@\n"
                      "-ancien\n"
                      "+def test_x():\n"
                      "+    pass\n")
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff(BON_CASCADE))
        self.bras(sortie, NOM_PLAN, "seul", diff_casse)
        r, _ = self.lancer(sortie)
        self.assertEqual(r.returncode, 0, r.stderr)
        seul = self.plan_de(self.verdict(sortie), NOM_PLAN)["bras"]["seul"]
        self.assertEqual(seul["mesures"]["tests"]["neufs"], 1)
        self.assertEqual(seul["mesures"]["tests"]["rouges_sur_base"], 0)
        self.assertEqual(seul["scores"]["tests"], 0)

    def test_cout_par_plan_juste(self):
        # Panne : le coût par plan juste ne divise pas le total de tous les plans du bras par les seuls
        # plans justes, ou ne dit rien quand il n'y en a aucun.
        for nom in ("plan-a", "plan-b", "plan-c"):
            self.fixture(nom, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        bon, casse = self.diff(BON_CASCADE), self.diff(CASSE)
        for nom, cout, diff in (("plan-a", 1.0, bon), ("plan-b", 2.0, casse), ("plan-c", 4.0, bon)):
            self.bras(sortie, nom, "cascade", diff, cout=cout)
            self.bras(sortie, nom, "seul", self.diff(BON_SEUL), cout=1.0)
        r, _ = self.lancer(sortie)
        self.assertEqual(r.returncode, 0, r.stderr)
        verdict = self.verdict(sortie)
        self.assertAlmostEqual(verdict["bras"]["cascade"]["cout_par_plan_juste"], (1.0 + 2.0 + 4.0) / 2)
        tableau = (sortie / "tableau.md").read_text(encoding="utf-8")
        self.assertIn("coût par plan terminé et juste", tableau)

        sortie_nul = self.tmp / "sortie-nul"
        self.fixture("plan-d", reference=self.diff(BON_CASCADE))
        self.bras(sortie_nul, "plan-d", "cascade", self.diff(CASSE))
        self.bras(sortie_nul, "plan-d", "seul", self.diff(BON_SEUL))
        r, _ = self.lancer(sortie_nul)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNone(self.verdict(sortie_nul)["bras"]["cascade"]["cout_par_plan_juste"])
        self.assertIn("aucun plan juste", (sortie_nul / "tableau.md").read_text(encoding="utf-8"))

    def test_sans_demande_refuse(self):
        # Panne : juger lance le juge (une dépense) sans la demande explicite de Benjamin. La garde
        # de rejouer.py doit s'appliquer avant tout : aucun appel, code 2, aucun verdict écrit.
        self.fixture(NOM_PLAN, reference=self.diff(BON_CASCADE))
        sortie = self.tmp / "sortie"
        self.bras(sortie, NOM_PLAN, "cascade", self.diff(BON_CASCADE))
        self.bras(sortie, NOM_PLAN, "seul", self.diff(BON_SEUL))
        r, obs = self.lancer(sortie, demande=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("EVALS_DEMANDE_PAR_BENJAMIN", r.stderr)
        self.assertEqual(self.appels(obs), [])
        self.assertFalse((sortie / "verdict.json").exists())


if __name__ == "__main__":
    unittest.main()
