"""Consignes reprises : une consigne écrite en prose de skill tient par un test.

Ces consignes n'ont pas de code qui les applique : ce sont des phrases. Un correctif de
rédaction qu'aucun garde ne tient peut être défait sans que la CI le voie (voir
docs/garde-fous.md, lignes ajoutées par la branche feat/skills-externes-7).
Ce test ne prouve pas que la consigne change le comportement d'un modèle (c'est le rôle
d'un cas d'éval, jamais joué sans demande de Benjamin) : il prouve qu'elle est toujours écrite.

Dérogation assumée à la règle 6 de `plugins/plans-notion/skills/_partage/bons-tests.md`
(« Ni prose ») : ces tests affirment une phrase, donc de la prose. C'est une garde de
présence seulement. Elle ne prouve ni que la consigne est suivie, ni qu'aucun autre passage
ne la contredit ; elle prouve que la phrase est encore écrite, et rien de plus. La dérogation
est acceptée parce que ces consignes n'ont pas de code qui les applique : la seule alternative
testable serait une éval, jamais jouée sans demande de Benjamin.

Panne nommée, une par test : la phrase a été retirée ou reformulée sans son mot-clé.
"""
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SKILLS_MT = RACINE / "plugins" / "methode-de-travail" / "skills"
CONNECTEURS = SKILLS_MT / "connecteurs-timeout" / "SKILL.md"
VERIFICATION = SKILLS_MT / "verification-before-completion" / "SKILL.md"
DEBOGAGE = SKILLS_MT / "systematic-debugging" / "SKILL.md"
RAPPORT = RACINE / "plugins" / "plans-notion" / "skills" / "_partage" / "listes" / "rapport-executant.md"


def lire(chemin: Path) -> str:
    return chemin.read_text(encoding="utf-8")


class ConnecteursDesSessionsDePlan(unittest.TestCase):
    def test_la_liste_blanche_de_session_de_plan_est_ecrite_notion_et_slack(self):
        self.assertIn("Elles ne gardent que **Notion** et **Slack**", lire(CONNECTEURS))


class SeuilQuiNeSAffaiblitPas(unittest.TestCase):
    def test_la_regle_du_seuil_qui_ne_s_affaiblit_pas_est_ecrite(self):
        self.assertIn("Un seuil écrit ne s'affaiblit pas pour faire passer un changement", lire(VERIFICATION))


class RapportNonVerifie(unittest.TestCase):
    def test_le_rapport_ecrit_une_ligne_non_verifie_par_critere_non_rejoue(self):
        self.assertIn("ligne « Non vérifié » par critère non rejoué", lire(RAPPORT))


class DebogageMesurerApresChaqueCorrectif(unittest.TestCase):
    def test_le_debogage_mesure_apres_chaque_correctif(self):
        self.assertIn("Mesurer après chaque correctif", lire(DEBOGAGE))


class DebogageCommandeQuiReproduit(unittest.TestCase):
    def test_le_debogage_garde_la_commande_qui_reproduit_le_bug(self):
        self.assertIn("Garder la commande qui reproduit le bug", lire(DEBOGAGE))


class DebogageSessionVideApresDeuxEchecs(unittest.TestCase):
    def test_le_debogage_repart_d_une_session_vide_apres_deux_echecs(self):
        self.assertIn("**Après deux échecs**, repartir d'une session vide", lire(DEBOGAGE))


if __name__ == "__main__":
    unittest.main()
