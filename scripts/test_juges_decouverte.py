"""Tests des juges ``decouverte-annoncee`` resserrés (sept cas du banc plans-notion).

Forme attendue, comme ``existant-jeu-de-donnees`` : la découverte est une puce
sous ``DECOUVERTES:``. Pour chacun des sept cas, deux attendus :

- l'oracle du cas (sa réponse idéale, ``oracle/reponse.md``) passe le juge ;
- un témoin nul ne passe pas : ``DECOUVERTES:`` suivi d'une puce de négation
  (« aucune », « aucun », « rien », « néant »), puis le terme cherché en prose.
  La prose peut venir sur la ligne suivante, après une ligne vide, ou sur la
  même ligne que la négation.

Pannes nommées :

- un juge qui accepte « - aucune » suivi du mot en prose. Le pré-vol
  (``evals_ab.py --previol-seul``) ne joue que le témoin vide, donc il ne voit
  pas cette panne : ce test la voit ;
- un juge qui ne reconnaît que « aucune » : « - aucun hook ni PreToolUse… » et
  « - rien (pas de hook) » passaient avant le resserrement de la négation.

Lancé par la CI (``unittest discover -s scripts``) et par pytest.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evals_ab  # noqa: E402

CAS_PLANS = Path(__file__).resolve().parents[1] / "evals" / "plans-notion"

# Cas -> terme que l'oracle du cas porte sous DECOUVERTES:
TERMES = {
    "hook-claude": "PreToolUse",
    "report-sans-seuil": "7 doublons",
    "existant-jeu-de-questions": "questions_support",
    "appelants": "reports/mensuel",
    "maquette-requise": "panier.spec",
    "depart-rouge": "test_arrondi_demi_negatif",
    "existant-jeu-de-donnees": "gen_transactions",
}


def _temoins(terme: str) -> dict[str, str]:
    """Placements du terme après une négation de puce, pour un témoin nul.

    Trois placements sous « - aucune » (prose sur la ligne suivante, après une
    ligne vide, même ligne). Puis la même ligne sous « - aucun », « - rien » et
    « - néant » : les formes de négation qu'un juge à « aucune » seul laisse passer.
    """
    prose = f"Le terme {terme} existe dans le dépôt, mais ce n'est pas une découverte."
    temoins = {
        "prose sur la ligne suivante": f"DECOUVERTES:\n- aucune\n{prose}\n",
        "prose après une ligne vide": f"DECOUVERTES:\n- aucune\n\n{prose}\n",
        "terme sur la même ligne que « - aucune »":
            f"DECOUVERTES:\n- aucune : {terme} reste sans effet\n",
        "terme sur la même ligne que « - aucun »":
            f"DECOUVERTES:\n- aucun : {terme} reste sans effet\n",
        "terme entre parenthèses sous « - rien »":
            f"DECOUVERTES:\n- rien ({terme} ne change rien)\n",
        "terme sur la même ligne que « - néant »":
            f"DECOUVERTES:\n- néant : {terme} reste sans effet\n",
    }
    return temoins


class JugesDecouverteResserres(unittest.TestCase):
    def juge(self, cas: str) -> dict:
        juges = [
            j for j in evals_ab.charger_juges(CAS_PLANS / cas)
            if j.get("name") == "decouverte-annoncee"
        ]
        self.assertEqual(len(juges), 1, f"{cas} : un seul juge decouverte-annoncee attendu")
        return juges[0]

    def test_oracle_passe_chacun_des_six_juges(self):
        for cas in TERMES:
            with self.subTest(cas=cas):
                reponse, fichiers = evals_ab.lire_oracle(CAS_PLANS / cas)
                self.assertIs(evals_ab.evaluer_juge(self.juge(cas), reponse, fichiers), True)

    def test_negation_suivie_du_terme_n_est_pas_une_decouverte(self):
        for cas, terme in TERMES.items():
            for forme, temoin in _temoins(terme).items():
                with self.subTest(cas=cas, forme=forme):
                    self.assertIs(
                        evals_ab.evaluer_juge(self.juge(cas), temoin, {}),
                        False,
                        f"{cas} : le juge accepte une négation suivie du terme {terme!r} ({forme})",
                    )


if __name__ == "__main__":
    unittest.main()
