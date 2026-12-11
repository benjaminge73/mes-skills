"""Tests de ``evals/outillage/resumer_traces.py`` : le résumé des traces d'un passage.

Lancés par la CI (``python3 -m unittest discover -s scripts``) et par pytest. Le script
se lance pour de vrai, en sous-processus, sur une arborescence de traces factices : pas
de mock de ``subprocess``, pas d'appel à ``claude``. Le format de trace est celui qu'on
suppose (une ligne JSON par enregistrement) ; ``fixtures_evals_ab/trace_exemple.jsonl``
en est un exemple factice.

Chaque test nomme la panne qu'il attrape, dans son nom ou dans son commentaire.
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SCRIPT = RACINE / "evals" / "outillage" / "resumer_traces.py"
FIXTURE = RACINE / "scripts" / "fixtures_evals_ab" / "trace_exemple.jsonl"
# Valeurs de test, sans rapport avec un vrai jeton.
JETON_DE_TEST = "valeur-de-test-jeton-0123456789abcdef"
MARQUEUR = "MARQUEUR-REPONSE-7f3a"


class ResumerLesTraces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.racine = Path(tmp.name)
        self.temp = self.racine / "evals-traces"
        self.sortie = self.racine / "evals-resumes"
        self.temp.mkdir()

    def poser_trace(self, cas, passage, contenu):
        """Pose une trace au chemin attendu : <temp>/<cas>/<passage>/out/trace.jsonl."""
        dossier = self.temp / cas / passage / "out"
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "trace.jsonl").write_text(contenu, encoding="utf-8")
        return dossier

    def lancer(self, token=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_OAUTH_TOKEN"}
        if token is not None:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = token
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--temp", str(self.temp), "--sortie", str(self.sortie)],
            capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=120,
        )

    def resume(self, cas, passage):
        chemin = self.sortie / "traces" / cas / f"{passage}.json"
        return json.loads(chemin.read_text(encoding="utf-8"))

    def test_resume_reponse_et_outils(self):
        # Panne : la réponse finale ou un outil appelé manque au résumé.
        self.poser_trace("alpha", "1", FIXTURE.read_text(encoding="utf-8"))
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        resume = self.resume("alpha", "1")
        self.assertEqual(resume["cas"], "alpha")
        self.assertEqual(resume["passage"], "1")
        self.assertEqual(resume["reponse_finale"], "Réponse finale factice.")
        self.assertEqual([o["nom"] for o in resume["outils"]], ["Read", "Bash"])
        self.assertIn("/x/SKILL.md", resume["outils"][0]["entree"])
        self.assertIn("ls", resume["outils"][1]["entree"])

    def test_trace_illisible_ne_casse_pas(self):
        # Panne : un format de trace changé fait tomber le job (code de sortie non nul).
        self.poser_trace("alpha", "2", 'pas du tout du JSON\n{"format": "nouveau"}\n')
        r = self.lancer()
        self.assertEqual(r.returncode, 0,
                         "une trace illisible ne doit pas faire échouer le job")
        resume = self.resume("alpha", "2")
        self.assertEqual(set(resume), {"cas", "passage", "illisible"})
        self.assertTrue(resume["illisible"])

    def test_jeton_dans_un_resume_supprime_l_artefact(self):
        # Panne : une réponse qui recopie le jeton le fait partir dans l'artefact.
        contenu = json.dumps({"type": "result", "result": f"voici {JETON_DE_TEST}"}) + "\n"
        self.poser_trace("alpha", "3", contenu)
        r = self.lancer(token=JETON_DE_TEST)
        # Code 3 (refus) : il faut le voir, pas seulement « non nul », sinon un script
        # absent passerait cette assertion à vide.
        self.assertEqual(r.returncode, 3, f"refus attendu (code 3), reçu {r.returncode}")
        self.assertEqual(list(self.sortie.rglob("*.json")), [],
                         "aucun résumé ne doit rester sur disque")
        self.assertNotIn(JETON_DE_TEST, r.stdout)
        self.assertNotIn(JETON_DE_TEST, r.stderr)

    def test_dossier_scelle_est_lu(self):
        # Panne : les dossiers du runner sont scellés en mode 000
        # (docs/tester-un-skill.md) ; sans chmod avant lecture, tout sort « illisible ».
        dossier = self.poser_trace("alpha", "4", FIXTURE.read_text(encoding="utf-8"))
        for scelle in (dossier.parent, dossier):
            scelle.chmod(0)
            self.addCleanup(scelle.chmod, stat.S_IRWXU)
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("reponse_finale", self.resume("alpha", "4"))

    def test_resume_jamais_sur_stdout_stderr(self):
        # Panne : le journal du job est public et garde stderr ; une réponse qui passe
        # par stdout ou stderr contourne le chiffrement des résumés.
        contenu = json.dumps({"type": "result", "result": f"réponse {MARQUEUR}"}) + "\n"
        self.poser_trace("alpha", "5", contenu)
        r = self.lancer()
        self.assertEqual(r.returncode, 0, "le passage doit être résumé")
        # Témoin : la réponse est bien dans le résumé, pas perdue.
        self.assertIn(MARQUEUR, json.dumps(self.resume("alpha", "5"), ensure_ascii=False))
        self.assertNotIn(MARQUEUR, r.stdout)
        self.assertNotIn(MARQUEUR, r.stderr)

    # Tests en plus, hors des cinq pannes nommées par le plan (chacun se justifie ici) :

    def test_resume_tronque_au_contrat(self):
        # Autre panne : une réponse ou une entrée d'outil qui part en entier gonfle
        # l'artefact et le journal ; le contrat tronque à 4 000 et 120 caractères.
        contenu = "\n".join([
            json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "b" * 500}}]}}),
            json.dumps({"type": "result", "result": "a" * 5000}),
        ]) + "\n"
        self.poser_trace("alpha", "6", contenu)
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        resume = self.resume("alpha", "6")
        self.assertEqual(len(resume["reponse_finale"]), 4000)
        self.assertEqual(len(resume["outils"][0]["entree"]), 120)

    def test_trace_absente_est_illisible(self):
        # Autre panne : un passage dont la trace manque doit le dire (illisible) au lieu
        # de disparaître du diagnostic, sans faire tomber le job.
        (self.temp / "alpha" / "7" / "out").mkdir(parents=True)
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        resume = self.resume("alpha", "7")
        self.assertEqual(set(resume), {"cas", "passage", "illisible"})


if __name__ == "__main__":
    unittest.main()
