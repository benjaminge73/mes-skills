#!/usr/bin/env python3
"""Gardes du workflow de la campagne cascade (.github/workflows/cascade.yml).

La campagne est payante : ces tests tiennent les pannes qui la rendraient dépensière, sans
confirmation, ou fausse. Ils lisent les clés du YAML (déclencheurs, permissions, jetons, chaînage
des jobs) et exécutent le seul calcul du workflow, le budget par bras, sur des mesures de fixture.

Lancer, depuis la racine du dépôt : python3 -m unittest scripts.test_cascade
"""
from __future__ import annotations

import itertools
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[1]
WORKFLOW = RACINE / ".github" / "workflows" / "cascade.yml"
CI_LOCALE = RACINE / "scripts" / "ci_locale.sh"
PLANS = ("ombre-sonnet-semaine", "optimiser-enquete-checklist", "traiter-passif-restes")
BRAS = ("cascade", "seul")
ACTEURS = ("benjaminge73", "hal-vps-benjaminge73[bot]")
SIX_HEURES_EN_MINUTES = 360
SECRET = "secrets.CLAUDE_CODE_OAUTH_TOKEN"


def _doc() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _pas_de_secret(texte: str) -> bool:
    return "secrets." not in texte


class Declenchement(unittest.TestCase):
    def test_seul_workflow_dispatch_declenche(self):
        # Panne : un push ou une PR lancerait une campagne payante que Benjamin n'a pas demandée.
        # PyYAML lit la clé « on » comme le booléen True (YAML 1.1).
        self.assertEqual(list(_doc()[True]), ["workflow_dispatch"])

    def test_confirmation_obligatoire(self):
        # Panne : un lancement sans texte de confirmation passerait la garde.
        entrees = _doc()[True]["workflow_dispatch"]["inputs"]
        self.assertIs(entrees["confirmation"]["required"], True)

    def test_garde_d_acteur(self):
        # Panne : quelqu'un d'autre que Benjamin, ou le bot de la session, lance une campagne.
        condition = _doc()["jobs"]["valider"]["if"]
        for acteur in ACTEURS:
            self.assertIn(f"github.actor == '{acteur}'", condition)


class Dependance(unittest.TestCase):
    def test_go_de_benjamin_avant_toute_depense(self):
        # Panne : un job de rejeu ou le juge partirait sans passer par la confirmation.
        jobs = _doc()["jobs"]
        for nom, job in jobs.items():
            if nom == "valider":
                continue
            self.assertIn("valider", job.get("needs", []), f"le job « {nom} » ne dépend pas de valider")
        # La confirmation est comparée au texte exact, dans un pas de valider.
        textes = [s.get("run", "") for s in jobs["valider"]["steps"]]
        self.assertTrue(any("go de Benjamin" in t for t in textes), "valider ne compare pas le go exact")

    def test_bras_en_chaine_sans_concurrence(self):
        # Panne : deux bras en parallèle dépensent à deux sur le même abonnement, et le budget
        # de l'un ne voit pas la dépense de l'autre.
        jobs = _doc()["jobs"]
        rejeux = [f"rejeu-{i}" for i in range(1, 7)]
        self.assertTrue(all(r in jobs for r in rejeux), "il faut six jobs de rejeu rejeu-1 à rejeu-6")
        for precedent, suivant in zip(rejeux, rejeux[1:]):
            self.assertIn(precedent, jobs[suivant].get("needs", []), f"{suivant} ne suit pas {precedent}")
        self.assertTrue(set(rejeux) <= set(jobs["juge"].get("needs", [])), "le juge ne attend pas tous les bras")

    def test_une_campagne_a_la_fois(self):
        # Panne : deux campagnes lancées ensemble tirent sur le même quota, et l'arrêt d'une ne retient pas l'autre.
        concurrence = _doc()["concurrency"]
        self.assertIs(concurrence["cancel-in-progress"], False)


class Depense(unittest.TestCase):
    def test_chaque_appel_rejouer_porte_commit_et_plafond(self):
        # Panne : un bras sans commit fixe charge un autre plugin ; sans plafond, il dépense sans borne.
        appels = [s["run"] for j in _doc()["jobs"].values() for s in j.get("steps", [])
                  if "rejouer.py" in s.get("run", "")]
        self.assertEqual(len(appels), 6)
        for appel in appels:
            self.assertIn("--plugin-commit", appel)
            self.assertIn("--plafond", appel)

    def test_six_bras_couvrent_trois_plans_et_deux_bras(self):
        # Panne : un plan ou un bras manquant dans la campagne, donc un juge qui compare des pommes et des poires.
        couples = set()
        for job in _doc()["jobs"].values():
            for step in job.get("steps", []):
                run = step.get("run", "")
                if "rejouer.py" in run:
                    plan = re.search(r"--plan\s+evals/cascade/plans/(\S+)", run).group(1)
                    bras = re.search(r"--bras\s+(\w+)", run).group(1)
                    couples.add((plan, bras))
        self.assertEqual(couples, set(itertools.product(PLANS, BRAS)))

    def test_jeton_seulement_aux_pas_qui_lancent(self):
        # Panne : le jeton part dans un pas qui ne lance rien, ou en argument (visible dans la liste des processus).
        for nom, job in _doc()["jobs"].items():
            self.assertTrue(_pas_de_secret(str(job.get("env", {}))), f"secret au niveau du job « {nom} »")
            for step in job.get("steps", []):
                run = step.get("run", "")
                self.assertTrue(_pas_de_secret(run), f"secret dans un run de « {nom} » : {step.get('name')}")
                self.assertTrue(_pas_de_secret(str(step.get("with", {}))), f"secret dans with de « {nom} »")
                lance = "rejouer.py" in run or "juger.py" in run
                avec_jeton = SECRET in str(step.get("env", {}))
                self.assertEqual(lance, avec_jeton, f"jeton et lancement disjoints dans « {nom} » : {step.get('name')}")

    def test_budget_du_bras_par_le_calcul_du_workflow(self):
        # Panne : un bras dépasse la part de la campagne (plafond par bras, réserve du juge, dépense déjà
        # constatée) ou compte un coût non mesuré pour zéro. On exécute le calcul du pas « budget ».
        pas = next(s for s in _doc()["jobs"]["rejeu-1"]["steps"] if s.get("id") == "budget")
        morceau = re.search(r"<<'PY'\n(.*?)\nPY", pas["run"], re.S)
        self.assertIsNotNone(morceau, "le budget n'est plus un script Python en here-doc")
        env_doc = _doc()["env"]
        cas = [
            # (mesures déjà écrites, plafond total, attendu : lance, plafond, arrêt)
            ([], "300", ("1", "50.00", "0")),
            ([{"cout_usd": 240.0, "plafond": 50}], "300", ("1", "30.00", "0")),
            ([{"cout_usd": 270.0, "plafond": 50}], "300", ("0", None, "0")),
            ([{"cout_usd": None, "plafond": 50}], "100", ("1", "20.00", "0")),
            ([{"cout_usd": 1.0, "plafond": 50}], "300", ("1", "50.00", "0")),
        ]
        for mesures, total, attendu in cas:
            with self.subTest(mesures=mesures, total=total):
                with tempfile.TemporaryDirectory() as tmp:
                    campagne = Path(tmp) / "campagne"
                    for i, mesure in enumerate(mesures):
                        dossier = campagne / PLANS[0] / f"bras{i}"
                        dossier.mkdir(parents=True)
                        (dossier / "mesure.json").write_text(json.dumps(mesure), encoding="utf-8")
                    script = Path(tmp) / "budget.py"
                    script.write_text(morceau.group(1) + "\n", encoding="utf-8")
                    env = {"RESERVE_JUGE": str(env_doc["RESERVE_JUGE"]),
                          "PLAFOND_PAR_BRAS": str(env_doc["PLAFOND_PAR_BRAS"])}
                    r = subprocess.run([sys.executable, str(script), str(campagne), total],
                                       capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stderr)
                sortie = dict(ligne.split("=", 1) for ligne in r.stdout.split())
                self.assertEqual(sortie["lance"], attendu[0])
                if attendu[1] is not None:
                    self.assertEqual(sortie["plafond"], attendu[1])
                self.assertEqual(sortie["arret"], attendu[2])

    def test_arret_de_quota_se_propage_aux_bras_suivants(self):
        # Panne : après un refus de quota (code 3), un bras suivant repart quand même et repaie.
        pas = next(s for s in _doc()["jobs"]["rejeu-1"]["steps"] if s.get("id") == "budget")
        morceau = re.search(r"<<'PY'\n(.*?)\nPY", pas["run"], re.S).group(1)
        env_doc = _doc()["env"]
        with tempfile.TemporaryDirectory() as tmp:
            campagne = Path(tmp) / "campagne"
            campagne.mkdir()
            (campagne / "etat-rejeu-1").write_text("arret\n", encoding="utf-8")
            script = Path(tmp) / "budget.py"
            script.write_text(morceau + "\n", encoding="utf-8")
            env = {"RESERVE_JUGE": str(env_doc["RESERVE_JUGE"]),
                  "PLAFOND_PAR_BRAS": str(env_doc["PLAFOND_PAR_BRAS"])}
            r = subprocess.run([sys.executable, str(script), str(campagne), "300"],
                               capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        sortie = dict(ligne.split("=", 1) for ligne in r.stdout.split())
        self.assertEqual(sortie["lance"], "0")
        self.assertEqual(sortie["arret"], "1")


class Bornes(unittest.TestCase):
    def test_permissions_en_lecture_seule(self):
        # Panne : un job reçoit une écriture (contenu, PR, Actions) qu'un bras n'a pas à avoir.
        doc = _doc()
        self.assertEqual(doc["permissions"], {"contents": "read"})
        for nom, job in doc["jobs"].items():
            for droit, niveau in job.get("permissions", {}).items():
                self.assertEqual(niveau, "read", f"« {nom} » demande {droit}: {niveau}")

    def test_chaque_job_a_un_timeout_sous_six_heures(self):
        # Panne : un job sans borne, ou au-delà des 6 h qu'un runner GitHub accorde à un job.
        for nom, job in _doc()["jobs"].items():
            minutes = job.get("timeout-minutes")
            self.assertIsInstance(minutes, int, f"« {nom} » n'a pas de timeout-minutes")
            self.assertTrue(0 < minutes <= SIX_HEURES_EN_MINUTES, f"« {nom} » : {minutes} minutes")


class CiLocale(unittest.TestCase):
    def test_les_tests_de_la_campagne_tournent_en_ci(self):
        # Garde de texte, demandée par le brief : sans cette ligne, les tests du harnais et du juge ne
        # tournent nulle part. Ce test lit ci_locale.sh au lieu de le jouer, faute de moyen plus léger.
        texte = CI_LOCALE.read_text(encoding="utf-8")
        self.assertTrue("evals.cascade.test_rejouer" in texte, "ci_locale.sh ne joue pas test_rejouer")
        self.assertTrue("evals.cascade.test_juger" in texte, "ci_locale.sh ne joue pas test_juger")


if __name__ == "__main__":
    unittest.main()
