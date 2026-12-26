#!/usr/bin/env python3
"""Garde : la règle des commandes données à Benjamin (compte `benjamin`) reste écrite et appelée."""
import pathlib
import unittest

SKILLS = pathlib.Path(__file__).resolve().parent.parent / "plugins"
PLANS = SKILLS / "plans-notion" / "skills"


class CommandesPourBenjamin(unittest.TestCase):
    def test_la_regle(self):
        texte = (PLANS / "_partage" / "commandes-pour-benjamin.md").read_text(encoding="utf-8")
        for attendu in ("compte `benjamin`", "sudo -iu ubuntu", "/home/ubuntu/.local/bin/hermes", "absolus"):
            self.assertIn(attendu, texte)

    def test_les_renvois(self):
        for fichier in ("executer-plan-notion/etapes.md", "_partage/demander-a-hal.md",
                        "_partage/plan-de-suite.md", "_partage/cron-a-la-main.md"):
            self.assertIn("commandes-pour-benjamin.md", (PLANS / fichier).read_text(encoding="utf-8"), fichier)

    def test_hors_des_plans(self):
        texte = (SKILLS / "methode-de-travail" / "skills" / "verification-before-completion"
                 / "SKILL.md").read_text(encoding="utf-8")
        for attendu in ("compte\n`benjamin`", "sudo -iu ubuntu", "absolus"):
            self.assertIn(attendu, texte)


if __name__ == "__main__":
    unittest.main()
