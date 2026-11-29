"""La propriété Notion `Sonnette` est retirée de la base « Plans Claude » : aucun texte de plugins/ ne la nomme.

Panne attrapée : une mention de la propriété (une consigne « écris la valeur dans la propriété
`Sonnette` », ou un docstring qui liste « Session, Sonnette ») reste après son retrait, et une
session la suit à la lettre et tente d'écrire un champ qui n'existe plus.

Ce qui est permis : le champ local minuscule `sonnette` (la fiche locale, l'argument
`--sonnette`), et une phrase en prose qui commence par « Sonnette » : aucune de ces formes ne
désigne la propriété, et le test ne les vise pas.
"""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

# Les trois formes qui nomment la propriété, et seulement elles.
FORMES = (re.compile(r"propriété `Sonnette`"), re.compile(r"`Sonnette`"), re.compile(r"Session, Sonnette"))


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
            if any(forme.search(ligne) for forme in FORMES):
                trouvees.append(f"{chemin.relative_to(racine)}:{numero}: {ligne.strip()}")
    return trouvees


class SansProprieteSonnette(unittest.TestCase):
    def test_aucun_texte_de_plugins_ne_nomme_la_propriete_sonnette(self):
        self.assertEqual(mentions(RACINE), [])

    def test_le_balayage_voit_une_mention_de_la_propriete_et_laisse_passer_le_reste(self):
        # Témoin du balayage lui-même : sans lui, « aucune mention » pourrait venir d'un balayage
        # qui ne lit rien. La mention de la propriété est vue ; le champ minuscule et la prose
        # qui commence par « Sonnette » ne le sont pas.
        with tempfile.TemporaryDirectory() as d:
            racine = Path(d)
            dossier = racine / "plugins" / "p"
            dossier.mkdir(parents=True)
            (dossier / "a.md").write_text(
                "Écrire la valeur dans la propriété `Sonnette`.\n"
                "Le champ local `sonnette` reste permis.\n"
                "Sonnette ouvre la session au réveil.\n", encoding="utf-8")
            trouvees = mentions(racine)
        self.assertEqual(len(trouvees), 1, trouvees)
        self.assertIn("a.md:1:", trouvees[0])


if __name__ == "__main__":
    unittest.main()
