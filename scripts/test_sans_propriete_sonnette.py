"""La propriété Notion `Sonnette` est retirée de la base « Plans Claude » : aucun texte de plugins/ ne la nomme.

Panne attrapée : une mention de la propriété (une consigne « écris la valeur dans la propriété
`Sonnette` », ou un docstring qui liste « Session, Sonnette ») reste après son retrait, et une
session la suit à la lettre et tente d'écrire un champ qui n'existe plus.

Ce qui est permis : le champ local minuscule `sonnette` (la fiche locale, l'argument
`--sonnette`). Le mot avec majuscule, lui, ne désigne que la propriété.
"""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

# Le nom de la propriété, sensible à la casse.
FORME = re.compile(r"\bSonnette\b")


def mentions(racine: Path) -> list[str]:
    """Lignes sous ``racine/plugins`` qui nomment la propriété ``Sonnette``, « fichier:ligne: texte »."""
    trouvees = []
    for chemin in sorted((racine / "plugins").rglob("*")):
        if not chemin.is_file() or "__pycache__" in chemin.parts:
            continue
        try:
            texte = chemin.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # fichier binaire : pas de texte à lire
        for numero, ligne in enumerate(texte.splitlines(), start=1):
            if FORME.search(ligne):
                trouvees.append(f"{chemin.relative_to(racine)}:{numero}: {ligne.strip()}")
    return trouvees


class SansProprieteSonnette(unittest.TestCase):
    def test_aucun_texte_de_plugins_ne_nomme_la_propriete_sonnette(self):
        self.assertEqual(mentions(RACINE), [])

    def test_le_balayage_voit_une_mention_de_la_propriete_et_laisse_passer_le_reste(self):
        # Témoin du balayage lui-même : sans lui, « aucune mention » pourrait venir d'un balayage
        # qui ne lit rien. Le nom de la propriété est vu, avec ou sans backticks ; le champ
        # minuscule ne l'est pas.
        with tempfile.TemporaryDirectory() as d:
            racine = Path(d)
            dossier = racine / "plugins" / "p"
            dossier.mkdir(parents=True)
            (dossier / "a.md").write_text(
                "Écrire la valeur dans la propriété `Sonnette`.\n"
                "Le champ local `sonnette` reste permis.\n"
                "Écrire aussi la propriété Sonnette.\n", encoding="utf-8")
            trouvees = mentions(racine)
        self.assertEqual(len(trouvees), 2, trouvees)
        self.assertIn("a.md:1:", trouvees[0])
        self.assertIn("a.md:3:", trouvees[1])


if __name__ == "__main__":
    unittest.main()
