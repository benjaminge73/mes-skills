"""Le hook de projet joue « Une leçon a son cas » avant `git push`, pas seulement en CI.

Panne fermée : six PR rouges en CI faute de ligne `Eval-cas:` (cause 2c7e94c59453) ; la garde lit les messages de
commit, et rien ne la jouait entre le commit et le push.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
HOOK = RACINE / "scripts" / "hook_push_lecon.py"


class HookPush(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.depot = Path(tmp.name)
        (self.depot / "scripts").mkdir()
        for nom in ("check_lecon_a_son_cas.py", "hook_push_lecon.py"):
            shutil.copy(RACINE / "scripts" / nom, self.depot / "scripts")
        self._git("init", "-q")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "base")
        self._git("update-ref", "refs/remotes/origin/main", "HEAD")

    def _git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=self.depot, check=True, capture_output=True)

    def _skill(self, message=None):
        dossier = self.depot / "plugins" / "p" / "skills" / "s"
        dossier.mkdir(parents=True)
        (dossier / "SKILL.md").write_text("x\n", encoding="utf-8")
        if message:
            self._git("add", "-A")
            self._git("commit", "-q", "-m", message)

    def _jouer(self, commande, cwd=None):
        entree = {"tool_name": "Bash", "cwd": str(cwd or self.depot), "tool_input": {"command": commande}}
        return subprocess.run([sys.executable, str(self.depot / "scripts" / HOOK.name)], input=json.dumps(entree), text=True, capture_output=True)

    def test_un_push_sans_eval_cas_est_refuse(self):
        self._skill("skill")
        for commande in ("git push -u origin b", "rtk git push", f"git -C {self.depot} push",
                         "git status && git push"):
            with self.subTest(commande=commande):
                res = self._jouer(commande)
                self.assertEqual(res.returncode, 2, res.stderr)
                self.assertIn("Eval-cas:", res.stderr)

    def test_un_push_avec_eval_cas_passe(self):
        self._skill("skill\n\nEval-cas: aucun — test")
        self.assertEqual(self._jouer("git push").returncode, 0)

    def test_commit_et_push_dans_la_meme_commande(self):
        self._skill()  # pas encore committé : le hook ne pourrait rien lire
        self.assertEqual(self._jouer("git add -A && git commit -m x && git push").returncode, 2)
        self.assertEqual(self._jouer("git commit -m 'x\n\nEval-cas: aucun — r' && git push").returncode, 0)

    def test_les_autres_commandes_passent(self):
        self._skill("skill")
        for commande in ("git status", "git log --grep push", "echo 'git push'", "git commit -m 'git push'"):
            with self.subTest(commande=commande):
                self.assertEqual(self._jouer(commande).returncode, 0)

    def test_un_autre_depot_n_est_pas_juge(self):
        self._skill("skill")
        with tempfile.TemporaryDirectory() as ailleurs:
            self.assertEqual(self._jouer(f"cd {ailleurs} && git push").returncode, 0)

    def _consigne(self, test="points-de-cloture.md", attendu="ancienne", nom="points-de-cloture.md"):
        """Une consigne changée, lue par un test de scripts/ qui porte un autre nom qu'elle."""
        dossier = self.depot / "plugins" / "p" / "skills" / "s"
        dossier.mkdir(parents=True)
        (dossier / nom).write_text("nouvelle\n", encoding="utf-8")
        (self.depot / "scripts" / "test_gestes.py").write_text(
            "import pathlib, unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_regle(self):\n"
            f"        f = pathlib.Path(__file__).parents[1] / 'plugins/p/skills/s/{nom}'\n"
            f"        self.assertIn({attendu!r}, f.read_text(), 'lit {test}')\n", encoding="utf-8")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "consigne\n\nEval-cas: aucun — test")

    def test_un_push_est_refuse_si_un_test_qui_lit_la_consigne_changee_echoue(self):
        self._consigne()
        res = self._jouer("git push")
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertIn("test_gestes", res.stderr)

    def test_un_push_passe_si_le_test_qui_lit_la_consigne_passe(self):
        self._consigne(attendu="nouvelle")
        res = self._jouer("git push")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_un_skill_md_est_relie_au_test_qui_nomme_son_skill(self):
        self._consigne(test="skills/s/SKILL.md", nom="SKILL.md")
        (self.depot / "scripts" / "test_autre.py").write_text(
            "raise RuntimeError('SKILL.md d un autre skill : ne doit pas être joué')\n", encoding="utf-8")
        res = self._jouer("git push")
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertNotIn("test_autre", res.stderr)

    def test_un_push_est_refuse_si_les_regles_de_forme_sont_violees(self):
        (self.depot / "scripts" / "check_skills.py").write_text(
            "print('(q) fichier au-dessus du plafond')\nraise SystemExit(1)\n", encoding="utf-8")
        self._skill("skill\n\nEval-cas: aucun — test")
        res = self._jouer("git push")
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertIn("au-dessus du plafond", res.stderr)

    def test_le_hook_est_declare_dans_les_reglages_du_projet(self):
        reglages = json.loads((RACINE / ".claude" / "settings.json").read_text(encoding="utf-8"))
        commandes = [h["command"] for bloc in reglages["hooks"]["PreToolUse"] if bloc["matcher"] == "Bash"
                     for h in bloc["hooks"]]
        self.assertTrue(any("hook_push_lecon.py" in c for c in commandes))


if __name__ == "__main__":
    unittest.main()
