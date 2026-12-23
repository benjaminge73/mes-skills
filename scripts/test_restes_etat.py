"""Tests de ``restes.md`` : la base « Restes » nomme chaque valeur d'``État`` que le juge lit.

Pourquoi ce test : la passe du juge des écritures (dépôt hermes-custom) lit la valeur
``accepté`` posée sur une ligne ``hermes/juge-des-ecritures`` pour accepter une écriture.
Une session qui consulte ``restes.md`` pour savoir ce que veut dire l'``État`` doit trouver
cette valeur, dans le schéma comme dans le paragraphe des valeurs. Le test lit le texte du
fichier : c'est son contrat, la base Notion elle-même n'est pas joignable d'ici.
"""
from __future__ import annotations

import unittest
from pathlib import Path

RESTES = (
    Path(__file__).resolve().parent.parent
    / "plugins" / "plans-notion" / "skills" / "_partage" / "restes.md"
)

VALEURS = ("ouvert", "repris", "fait", "caduc", "écarté", "en cours", "accepté")


def ligne_etat(texte: str) -> str:
    """La ligne du tableau de schéma dont la propriété est ``État``, ou ``""``."""
    for ligne in texte.splitlines():
        if ligne.startswith("| `État` |"):
            return ligne
    return ""


def paragraphe_des_valeurs(texte: str) -> str:
    """Le paragraphe « Valeurs d'``État`` », jusqu'à la ligne vide suivante, ou ``""``."""
    debut = texte.find("Valeurs d'`État`")
    if debut < 0:
        return ""
    fin = texte.find("\n\n", debut)
    return texte[debut:] if fin < 0 else texte[debut:fin]


class ValeursDEtatDocumentees(unittest.TestCase):
    def setUp(self) -> None:
        self.texte = RESTES.read_text(encoding="utf-8")

    def test_la_ligne_etat_du_schema_nomme_chaque_valeur_y_compris_accepte(self) -> None:
        # Panne : `accepté` (valeur lue par le juge) absente du schéma : une session qui lit
        # la table ne sait pas qu'elle existe, et la base diverge de ce que le juge applique.
        ligne = ligne_etat(self.texte)
        self.assertTrue(ligne, "la ligne « État » du tableau de schéma est introuvable")
        for valeur in VALEURS:
            with self.subTest(valeur=valeur):
                self.assertIn(f"`{valeur}`", ligne)

    def test_le_paragraphe_des_valeurs_definit_accepte(self) -> None:
        # Panne : `accepté` nommée au schéma mais sans définition : le sens (accepter
        # l'écriture du juge) n'est écrit nulle part, et « repris » ou « écarté » restent
        # seuls à porter une lecture pour le juge.
        paragraphe = paragraphe_des_valeurs(self.texte)
        self.assertTrue(paragraphe, "le paragraphe « Valeurs d'`État` » est introuvable")
        self.assertIn("`accepté` =", paragraphe)


PLAN_DE_SUITE = RESTES.parent / "plan-de-suite.md"


def passage(texte: str, debut: str, fin: str) -> str:
    """Le texte entre deux repères, blancs réduits à une espace, ou ``""``."""
    plat = " ".join(texte.split())
    i = plat.find(debut)
    j = plat.find(fin, i + 1)
    return plat[i:j] if 0 <= i < j else ""


class QuiAgitRenvoieALaRegle8(unittest.TestCase):
    def test_la_regle_8_reserve_benjamin_a_l_effet_reserve(self) -> None:
        # Panne : la règle 8 ne nomme plus l'effet réservé : le renvoi de plan-de-suite
        # pointe alors sur une règle qui ne dit plus quand une ligne va à Benjamin.
        regle = passage(RESTES.read_text(encoding="utf-8"), "8. **Qui agit.**", "9. **Champ obligatoire.**")
        self.assertIn("effet réservé", regle)

    def test_plan_de_suite_renvoie_a_la_regle_8_la_ou_il_attribue_pour(self) -> None:
        # Panne : plan-de-suite attribue `Pour` avec son propre critère (Benjamin d'office
        # pour une décision sans réponse, ou sinon que Hal), et contredit la règle 8.
        texte = PLAN_DE_SUITE.read_text(encoding="utf-8")
        passages = {
            "décision sans réponse": passage(texte, "**Pas de réponse**", "**C'est du travail qui reste**"),
            "Pour proposé": passage(texte, "**Il attend un événement**", "Chaque ligne de reste à faire de"),
        }
        for nom, bloc in passages.items():
            with self.subTest(passage=nom):
                self.assertTrue(bloc, "passage introuvable")
                self.assertIn("`restes.md`, règle 8", bloc)



DEMANDER_A_HAL = RESTES.parent / "demander-a-hal.md"


class UnGesteFaitSeClotAvecSaPreuve(unittest.TestCase):
    def test_restes_dit_qui_clot_un_geste_de_benjamin_et_ce_qui_reste_a_lui(self) -> None:
        # Panne : la case de « Tes gestes » est cochée, mais la ligne Restes du même geste
        # reste `ouvert` parce que rien ne dit que Hal la clôt (relevé du 2026-12-23).
        regle = passage(RESTES.read_text(encoding="utf-8"), "8. **Qui agit.**", "9. **Champ obligatoire.**")
        self.assertIn("--etat fait --preuve-geste", regle)
        self.assertIn("`Type` = `geste`", regle)
        self.assertIn("une décision ou un suivi de Benjamin reste à lui", regle)

    def test_demander_a_hal_renvoie_a_la_regle_8_pour_la_ligne_du_geste(self) -> None:
        # Panne : la règle des cases ne parle pas de la ligne Restes, et les deux divergent.
        bloc = passage(DEMANDER_A_HAL.read_text(encoding="utf-8"), "**C'est l'agent qui coche**", "Pourquoi : le 2026-12-08")
        self.assertIn("`restes.md`, règle 8", bloc)


if __name__ == "__main__":
    unittest.main()
