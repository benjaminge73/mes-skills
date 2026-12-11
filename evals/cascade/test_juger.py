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

# Ce que le juge ne doit jamais recevoir : un nom de bras, de modèle, d'agent, ou une attribution.
PROHIBE = re.compile(r"\b(?:cascade|seul|opus|sonnet|haiku|fable)\b|claude-|plans-notion:|"
                     r"Co-Authored-By|Claude-Session|plan-test", re.IGNORECASE)
FICHIERS_DU_JUGE = {"plan.md", "reference.diff", "bugs-connus.json", "X.diff", "Y.diff"}

# Une garde qui échoue si le module porte le marqueur CASSE : la suite du bras peut rougir sans que base rougisse.
FAUX_CI = """#!/usr/bin/env bash
# Faux ci_locale des tests : la garde échoue si scripts/module.py contient CASSE.
if [ "$1" != garde ]; then exit 64; fi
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
BON_CASCADE = {"scripts/module.py": MODULE_OK, "scripts/test_nouveau.py": TEST_NOUVEAU}
BON_SEUL = {"scripts/module.py": MODULE_OK + "# variante\n", "scripts/test_nouveau.py": TEST_NOUVEAU}
CASSE = {"scripts/module.py": MODULE_OK + "# CASSE\n", "scripts/test_nouveau.py": TEST_NOUVEAU}
NOTES_AVEC_ATTRIBUTION = (
    "Relu.\n"
    "Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>\n"
    "Claude-Session: https://claude.ai/code/session_xyz\n"
    "Modèle claude-sonnet-5-5, agent plans-notion:executant, relu par opus.\n"
)
LIGNE_AVEC_NOMS = "Relire avec opus, modèle claude-sonnet-5-5, agent plans-notion:executant.\n"

# Faux claude : journalise son invocation et son dossier courant, rend un verdict au format de claude -p.
# Par défaut le verdict ne voit aucun défaut ; FAKE_VERDICT=penalise_Y pénalise toujours l'étiquette Y
# (deux défauts majeurs) et dit « X » : un juge qui préfère toujours le premier diff présenté.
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

    def bras(self, sortie: Path, plan: str, bras: str, diff: str, cout: float = 1.0) -> None:
        dossier = sortie / plan / bras
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "diff.patch").write_text(diff, encoding="utf-8")
        mesure = {"plan": plan, "bras": bras, "commit_plugin": "0123456789ab", "cout_usd": cout,
                  "par_role": {"executant": {"usd": cout * 0.8, "modeles": []},
                               "relecteur": {"usd": cout * 0.2, "modeles": []}},
                  "valide": True, "raisons_invalide": []}
        (dossier / "mesure.json").write_text(json.dumps(mesure), encoding="utf-8")

    def lancer(self, sortie: Path, *, verdict: str = "neutre", demande: bool = True):
        obs = Path(tempfile.mkdtemp(prefix="juger-test-obs-", dir=self.tmp))
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "EVALS_DEMANDE_PAR_BENJAMIN")}
        if demande:
            env["EVALS_DEMANDE_PAR_BENJAMIN"] = "1"
        env.update(FAKE_OBS=str(obs), FAKE_VERDICT=verdict)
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
        # Panne : le juge reçoit un nom de bras, de modèle, d'agent ou une ligne d'attribution, dans un
        # argument, la consigne, le chemin de son dossier ou un fichier qu'on lui fournit.
        diff_c = self.diff({**BON_CASCADE, "docs/notes.md": NOTES_AVEC_ATTRIBUTION})
        diff_s = self.diff(BON_SEUL)
        self.fixture(NOM_PLAN, reference=diff_c, extra=LIGNE_AVEC_NOMS,
                     bugs=[{"sha": "a" * 40, "date": "2026-11-30T00:00:00Z",
                            "sujet": "fix : relu avec claude-sonnet-5-5", "fichiers": []}])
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
                self.assertFalse(PROHIBE.search(contenu), f"{nom} contient un nom ou une attribution")
            self.assertIn("[masqué]", appel["fichiers"]["plan.md"])
            self.assertIn("[masqué]", appel["fichiers"]["bugs-connus.json"])
            self.assertIn("[masqué]", appel["fichiers"]["X.diff"] + appel["fichiers"]["Y.diff"])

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
