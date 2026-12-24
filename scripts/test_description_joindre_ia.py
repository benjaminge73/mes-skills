"""La description d'un skill le charge : une IA absente de la description ne déclenche pas le skill.

Ce test lit le vrai SKILL.md, pas un dépôt fabriqué : c'est le contrat du skill lui-même. La liste des
destinataires est lue dans la section « À qui » du corps, jamais recopiée ici, pour suivre le skill quand
il change. Lancé par ``python3 -m unittest discover -s scripts -p 'test_*.py'``, sans dépendance.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

SKILL = (Path(__file__).resolve().parent.parent
         / "plugins/methode-de-travail/skills/joindre-les-autres-ia/SKILL.md")


def _description(texte: str) -> str:
    """Le champ description du frontmatter, replié en une seule ligne (bloc `>-` ou ligne simple)."""
    fm = texte.split("---", 2)[1]
    lignes = fm.split("\n")
    debut = next(i for i, ligne in enumerate(lignes) if ligne.startswith("description:"))
    morceaux = []
    entete = lignes[debut][len("description:"):].strip()
    if entete and entete not in (">", ">-", "|", "|-"):
        morceaux.append(entete)
    for ligne in lignes[debut + 1:]:
        if not (ligne.startswith(" ") and ligne.strip()):
            break
        morceaux.append(ligne.strip())
    return " ".join(morceaux)


def _destinataires(texte: str) -> list[str]:
    """Le premier mot de chaque puce en gras de la section « À qui » du corps (Hal, Franz, …)."""
    section = texte.split("## À qui", 1)[1].split("\n## ", 1)[0]
    return [m.group(1).split()[0] for m in re.finditer(r"^- \*\*([^*]+)\*\*", section, re.M)]


class RoutageDeJoindreLesAutresIa(unittest.TestCase):
    def test_chaque_destinataire_de_la_section_a_qui_est_nomme_dans_la_description(self):
        # Panne : le corps décrit François le Français, mais la description, seul texte qui charge
        # le skill, ne le nomme pas : Benjamin demande de le joindre et le skill ne se charge pas.
        texte = SKILL.read_text(encoding="utf-8")
        description = _description(texte)
        destinataires = _destinataires(texte)
        # Garde contre le faux vert : une section mal lue donnerait une liste vide, donc rien à vérifier.
        self.assertGreaterEqual(len(destinataires), 4, destinataires)
        manquants = [nom for nom in destinataires if nom not in description]
        self.assertEqual(manquants, [], f"absents de la description : {manquants}")
