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


if __name__ == "__main__":
    unittest.main()
