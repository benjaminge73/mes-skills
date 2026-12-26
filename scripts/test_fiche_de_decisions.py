"""Le format « fiche de décisions » des questions ouvertes, lu par les scripts du plugin.

Le chapitre `plan-notion/chapitres-questions-execution.md` décrit une question comme une fiche : un H3, un encadré,
un tableau, des cases. Ce test prend le modèle écrit dans le chapitre (le bloc markdown sous « Modèle complet »), le
pose sous « ## Questions ouvertes » d'une page de plan, et fait tourner les scripts qui lisent cette section.

Pannes nommées :
- `compter-cases.py` ne rend pas le bon compte de cases sur la fiche (une case du tableau, ou une case d'une question
  voisine, compte pour la mauvaise question) ;
- `preparation-prete.py` ne voit pas la question ouverte (le 🧭 du H3) ou prend la tranchée pour une ouverte ;
- `verifier-preuves.py` ne contrôle pas la ligne `Preuve :` posée sous l'encadré d'une question tranchée, ou
  contrôle une question encore ouverte.
"""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
CHAPITRE = RACINE / "plugins" / "plans-notion" / "skills" / "plan-notion" / "chapitres-questions-execution.md"
SCRIPTS = RACINE / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts"


def modele() -> str:
    """Le bloc markdown du « Modèle complet » du chapitre : la forme que les scripts doivent lire."""
    texte = CHAPITRE.read_text(encoding="utf-8")
    m = re.search(r"Modèle complet.*?```markdown\n(.*?)```", texte, re.S)
    if m is None:
        raise AssertionError("le chapitre ne porte plus de « Modèle complet » en bloc markdown")
    return m.group(1)


def page(questions: str) -> str:
    return "# Plan de test\n\n## Questions ouvertes\n\n" + questions


def charger(nom: str):
    """Le script a un tiret dans son nom : on le charge par son chemin, comme un module."""
    spec = importlib.util.spec_from_file_location(nom.replace("-", "_"), SCRIPTS / f"{nom}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def jouer(script: str, *args) -> tuple[int, str, str]:
    r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)],
                       capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout, r.stderr


class FicheDeDecisions(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dossier = Path(self._tmp.name)
        self.exemple = modele()
        self.chemin = self.dossier / "plan.md"
        self.chemin.write_text(page(self.exemple), encoding="utf-8")

    def test_le_modele_du_chapitre_porte_une_question_ouverte_et_une_tranchee_avec_une_case(self):
        # Garde de l'exemple lui-même : le reste du test n'a de sens que si le modèle a bien cette forme.
        self.assertIn("### 🧭 Q1", self.exemple)
        self.assertIn("### ✅ Q2", self.exemple)
        self.assertEqual(self.exemple.count("- [x]"), 1)
        self.assertIn('<table header-row="true">', self.exemple)

    def test_compter_cases_rend_zero_pour_la_question_ouverte_et_un_pour_la_tranchee(self):
        code, sortie, erreur = jouer("compter-cases.py", self.chemin)
        self.assertEqual(code, 0, erreur)
        self.assertEqual(json.loads(sortie), {"Q1": 0, "Q2": 1})

    def test_preparation_prete_voit_la_question_ouverte_et_pas_la_tranchee(self):
        pp = charger("preparation-prete")
        lignes = pp.questions_ouvertes(page(self.exemple))
        self.assertTrue(any("Q1" in ligne for ligne in lignes), lignes)
        self.assertFalse(any("Q2" in ligne for ligne in lignes), lignes)

    def test_verifier_preuves_ignore_la_question_ouverte_et_controle_la_tranchee(self):
        code, sortie, erreur = jouer("verifier-preuves.py", self.chemin)
        self.assertEqual(code, 0, sortie + erreur)
        self.assertIn("conforme : 1 réponse(s) contrôlée(s)", sortie)

    def test_verifier_preuves_passe_quand_les_deux_questions_sont_tranchees(self):
        tranchee = self.exemple.replace("### 🧭 Q1", "### ✅ Q1").replace(
            '<callout icon="🧭" color="orange_bg">', '<callout icon="✅" color="green_bg">')
        tranchee = tranchee.replace(
            "</callout>\n\n### ✅ Q2",
            "</callout>\n\nPreuve : dispense — parce que choix de gouvernance de Benjamin, 2026-12-24 : « on garde l'option (a) »"
            "\n\n### ✅ Q2", 1)
        self.assertEqual(tranchee.count("Preuve :"), 2)
        self.chemin.write_text(page(tranchee), encoding="utf-8")
        code, sortie, erreur = jouer("verifier-preuves.py", self.chemin)
        self.assertEqual(code, 0, sortie + erreur)
        self.assertIn("conforme : 2 réponse(s) contrôlée(s)", sortie)

    def test_une_question_tranchee_sans_ligne_preuve_est_refusee(self):
        # Panne nommée : la ligne Preuve, retirée de la fiche, doit faire tomber la question tranchée.
        sans_preuve = re.sub(r"\nPreuve :[^\n]*\n", "\n", self.exemple)
        self.assertNotIn("Preuve :", sans_preuve)
        self.chemin.write_text(page(sans_preuve), encoding="utf-8")
        code, sortie, _ = jouer("verifier-preuves.py", self.chemin)
        self.assertEqual(code, 1)
        self.assertIn("Q2 : sans ligne Preuve", sortie)


if __name__ == "__main__":
    unittest.main()
