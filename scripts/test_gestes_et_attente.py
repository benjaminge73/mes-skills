"""Garde : `## Tes gestes` n'est qu'à Benjamin, l'agent le coche, et `en attente` exige qu'il ne reste rien de jouable.

Incident du 2026-12-08 : un travail d'agent rangé dans les gestes de Benjamin, et un plan `en attente`
alors que des étapes étaient jouables.
"""
import pathlib
import re
import unittest

PLUGIN = pathlib.Path(__file__).resolve().parent.parent / "plugins/plans-notion"
SK = PLUGIN / "skills"
DEMANDER = SK / "_partage/demander-a-hal.md"
ENTETE = (
    "Ce que seul Benjamin peut faire. L'agent coche chaque case dès que l'action est faite "
    "ou que Benjamin dit l'avoir faite."
)
# Une interdiction de cocher qui ne dit pas qu'elle vise les questions couvre aussi les gestes.
INTERDICTION = re.compile(
    r"(ne\s+(jamais\s+)?coche[rz]?s?\b[^.]{0,40}?\b(aucune|une)\s+case"
    r"|jamais\s+cocher\s+(une|la)\s+case"
    r"|^-\s+cocher\s+une\s+case"
    r"|aucune\s+case\s+n['’]est\s+cochée"
    r"|à\s+cocher\s+par\s+Benjamin"
    r"|Benjamin\s+coche\s+ses\s+gestes)",
    re.IGNORECASE,
)


def paragraphes(texte: str):
    """Les paragraphes et puces : une puce ne prête pas son mot « question » à sa voisine."""
    for bloc in re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.)\s)", texte):
        yield " ".join(bloc.split())


def lire(chemin: pathlib.Path) -> str:
    return " ".join(chemin.read_text(encoding="utf-8").split())


class TesGestes(unittest.TestCase):
    def test_aucune_interdiction_de_cocher_ne_deborde_des_questions(self):
        fautes = []
        for f in sorted(PLUGIN.rglob("*.md")):
            for p in paragraphes(f.read_text(encoding="utf-8")):
                m = INTERDICTION.search(p)
                if m and (not re.search(r"question", p, re.IGNORECASE)
                          or re.search(r"à cocher par|coche ses gestes", m[0], re.IGNORECASE)):
                    fautes.append(f"{f.relative_to(PLUGIN)} : {m[0]!r}")
        self.assertEqual(fautes, [], "interdiction de cocher non limitée aux questions")

    def test_la_regle_de_la_section_est_ecrite(self):
        t = lire(DEMANDER)
        for m in (ENTETE, "Pourquoi toi", "porté par Hal", "cochée par <session|Hal>", "2026-12-08"):
            self.assertTrue(m in t, f"demander-a-hal.md ne dit pas « {m} »")

    def test_chaque_endroit_qui_consigne_un_geste_porte_la_regle(self):
        for nom in ("plan-notion/SKILL.md", "executer-plan-notion/etapes.md",
                    "_partage/plan-de-suite.md", "executer-plan-notion/cloture.md",
                    "_partage/listes/relecture-plan.md"):
            t = lire(SK / nom)
            self.assertTrue("seul Benjamin peut faire" in t, f"{nom} ne borne pas les gestes")
            self.assertTrue("demander-a-hal.md" in t, f"{nom} ne renvoie pas à demander-a-hal.md § 4")


class EnAttente(unittest.TestCase):
    def test_en_attente_exige_qu_aucune_etape_ne_soit_jouable(self):
        t = lire(SK / "executer-plan-notion/points-de-cloture.md")
        for m in ("plus aucune étape n'est jouable", "liste les étapes encore jouables",
                  "Hal, dès", "le plan reste `en cours` et la session la joue", "2026-12-08"):
            self.assertTrue(m in t, f"points-de-cloture.md ne dit pas « {m} »")

    def test_la_mise_en_attente_renvoie_a_la_regle(self):
        t = (SK / "executer-plan-notion/ouverture.md").read_text(encoding="utf-8")
        section = t.split("### Mettre le plan en attente", 1)[1].split("\n### ", 1)[0]
        section = " ".join(section.split())
        self.assertTrue("plus aucune étape n'est jouable" in section)
        self.assertTrue("points-de-cloture.md" in section)


class Geste(unittest.TestCase):
    """Le statut `geste` (2026-12-14) : une pause que seul Benjamin peut débloquer."""

    def test_la_regle_de_pause_nomme_geste_et_sa_case(self):
        t = lire(SK / "executer-plan-notion/points-de-cloture.md")
        for m in ("dès qu'un geste de Benjamin, fait maintenant, débloque au moins une étape",
                  "une case ouverte dans « ## Tes gestes »", "sinon `en attente`"):
            self.assertTrue(m in t, f"points-de-cloture.md ne dit pas « {m} »")

    def test_bloque_par_les_seuls_gestes_le_plan_reste_ouvert(self):
        t = lire(SK / "_partage/plan-de-suite.md")
        section = t.split("### Un plan bloqué par les seuls gestes de Benjamin", 1)[1]
        self.assertTrue("reste ouvert, en `geste`" in section)
        self.assertTrue("la session s'arrête là" in lire(SK / "executer-plan-notion/cloture.md"),
                        "cloture.md laisse dérouler la clôture d'un plan bloqué par les gestes")
        self.assertTrue("le plan reste ouvert, en `geste`" in lire(SK / "executer-plan-notion/etapes.md"),
                        "etapes.md clôt encore un plan bloqué par les gestes")

    def test_les_statuts_cites_comptent_geste(self):
        # Attrape : `geste` retiré de la liste des statuts d'un SKILL.md, seule liste qu'une session lit au chargement.
        for nom in ("executer-plan-notion/SKILL.md", "plan-notion/SKILL.md"):
            self.assertTrue("`en attente`, `geste`, `a merger`" in lire(SK / nom), nom)


if __name__ == "__main__":
    unittest.main()
