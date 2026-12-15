"""Deux consignes écrites en prose ne disparaissent pas sans qu'un test rougisse.

Ces consignes sont des phrases d'un skill ou d'une liste de relecture, sans code qui les applique :
un correctif de rédaction qu'aucun garde ne tient peut être défait en silence (voir
``docs/garde-fous.md``, lignes des étapes 3 et 5 du plan « Adoption de skills externes #6 »).
Ce test ne prouve pas que la consigne change le comportement d'un modèle (c'est le rôle d'un cas
d'éval, jamais joué sans demande de Benjamin) : il prouve qu'elle est toujours écrite.

Panne nommée, une par test : la phrase a été retirée ou reformulée sans son mot-clé.
"""
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
LISTE_RELECTURE = RACINE / "plugins/plans-notion/skills/_partage/listes/relecture-code.md"
DEBOGAGE = RACINE / "plugins/methode-de-travail/skills/systematic-debugging/SKILL.md"


class ConsignesEcrites(unittest.TestCase):
    def test_la_case_g_controle_l_echec_ouvert_et_la_liste_contournee(self):
        texte = LISTE_RELECTURE.read_text(encoding="utf-8")
        self.assertIn("Échec ouvert :", texte)
        self.assertIn("Liste contournée par les arguments :", texte)

    def test_le_debogage_ecrit_cause_non_confirmee(self):
        texte = DEBOGAGE.read_text(encoding="utf-8")
        self.assertIn("« cause non confirmée »", texte)


if __name__ == "__main__":
    unittest.main()
