"""Tests de bout en bout : une page de chaque format passe les gardes de la préparation et de la clôture.

Le contrat testé est le code retour de chaque script, joué en sous-processus sur la page
(``scripts/fixtures_plans/nouveau-format.md`` pour le format neuf, une copie transformée
en ancien format pour le second cas). Un script qui refuse la page au nouveau format
(titre ``## Restes`` non lu, Relecture introuvable dans le tableau de tête) fait échouer
le test, en nommant le script et sa sortie.

Pannes nommées :
- une page au nouveau format (Récap en premier H2, ``## Restes`` en deux parties, étapes
  à quatre champs, corps repliés) est refusée par une des sept gardes ;
- une page au format d'avant (``## Cartes``, ``## Restes repris``, pas de table des matières,
  puces « laissée ouverte » rangées sans intertitre) est refusée par une des sept gardes :
  la migration casserait les plans déjà écrits.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
GARDES = RACINE / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts"
FIXTURE = RACINE / "scripts" / "fixtures_plans" / "nouveau-format.md"
DEPOT = "benjaminge73/mes-skills"

# Deux lignes de la base « Restes » du dépôt : l'une citée par la reprise, l'autre laissée
# ouverte avec sa raison. Forme de l'export de ``restes_lignes.py lire`` (tableau JSON).
LIGNES = [
    {
        "Reste": "Hal relance la CI de mes-skills",
        "Repo": DEPOT,
        "Type": "geste",
        "Pour": "Hal",
        "Plan d'origine": "",
        "Repris par": "",
        "Échéance": "",
        "État": "ouvert",
        "Condition": "la CI repasse au vert",
        "Contexte": "",
        "Journal": "",
        "id": "3f2a8c1d-9b7e-4a60-a5c1-e2d4f6b8a901",
        "url": "https://app.notion.com/p/3f2a8c1d9b7e4a60a5c1e2d4f6b8a901",
    },
    {
        "Reste": "Relancer le banc de mes-skills",
        "Repo": DEPOT,
        "Type": "geste",
        "Pour": "Benjamin",
        "Plan d'origine": "",
        "Repris par": "",
        "Échéance": "",
        "État": "ouvert",
        "Condition": "une demande explicite",
        "Contexte": "",
        "Journal": "",
        "id": "7d1e0f2a-3b4c-4d5e-8f6a-0b1c2d3e4f50",
        "url": "https://app.notion.com/p/7d1e0f2a3b4c4d5e8f6a0b1c2d3e4f50",
    },
]

# Les sept gardes, avec les arguments qu'un pilote leur donne sur une page de plan. Le
# script ``restes-repris`` lit la propriété Repo de la page (pas d'option --depots).
GARDES_DE_PAGE = {
    "restes-repris.py": lambda page, lignes: [str(page), "--lignes", lignes],
    "restes-sans-ligne.py": lambda page, lignes: [str(page), "--lignes", lignes],
    "preparation-prete.py": lambda page, lignes: [str(page), "--depot", DEPOT],
    "vagues.py": lambda page, lignes: [str(page), "--comparer"],
    "preuves-des-etapes.py": lambda page, lignes: [str(page), "--avant"],
    "doc-de-cloture.py": lambda page, lignes: ["--porte", str(page)],
    "compter-cases.py": lambda page, lignes: [str(page)],
}


def ancien_format(texte: str) -> str:
    """La même page, à l'ancien format : pas de table des matières, un chapitre « Cartes »,
    le titre « Restes repris » sans intertitres, une étape à l'ancien format (puces Relecture,
    Impact fonctionnel, Test attendu, insérées après la puce « Fichiers touchés » de la première
    étape), « Contraintes techniques vérifiées » au lieu de « Ce qu'il faut savoir », et l'Ouverture
    dépliée. Les puces « laissée ouverte » restent, rangées sous ce titre sans intertitre, comme
    l'ancien chapitre les rangeait.

    Chaque remplacement doit trouver sa cible : une page transformée à vide passerait pour
    une page à l'ancien format alors qu'elle n'en serait pas une.
    """
    remplacements = [
        ("<table-of-contents />\n\n", ""),
        ("## Critères de réussite", "## Cartes\n\n- une carte\n\n## Critères de réussite"),
        ("## Restes\n\n**Repris dans le plan**\n\n", "## Restes repris\n\n"),
        ("**Non repris dans le plan**\n\n", ""),
        ("- <b>Fichiers touchés</b> : `scripts/fixtures_plans/nouveau-format.md` (créé).\n",
         "- <b>Fichiers touchés</b> : `scripts/fixtures_plans/nouveau-format.md` (créé).\n"
         "- <b>Relecture</b> : étape\n- <b>Impact fonctionnel</b> : Rien.\n- <b>Test attendu</b> : —\n"),
        ("## Ce qu'il faut savoir", "## Contraintes techniques vérifiées"),
    ]
    for ancien, nouveau in remplacements:
        if ancien not in texte:
            raise AssertionError(f"transformation sans cible : {ancien[:40]!r}")
        texte = texte.replace(ancien, nouveau, 1)
    # L'Ouverture repliée (corps en <toggle>, puces tabulées) redevient une Ouverture non repliée.
    texte, depliees = re.subn(
        r"(### Ouverture\n\n)<toggle>Préparation\n((?:\t- .*\n)+)</toggle>\n",
        lambda m: m.group(1) + re.sub(r"^\t", "", m.group(2), flags=re.M), texte)
    if depliees != 1:
        raise AssertionError("transformation sans cible : Ouverture repliée")
    return texte


class _Gardes(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dossier = Path(self._tmp.name)

    def ecrire_lignes(self, lignes: list[dict]) -> Path:
        f = self.dossier / "lignes.json"
        f.write_text(json.dumps(lignes, ensure_ascii=False), encoding="utf-8")
        return f

    def jouer_les_gardes(self, page: Path, lignes: Path) -> None:
        for nom, arguments in GARDES_DE_PAGE.items():
            with self.subTest(garde=nom):
                argv = [sys.executable, str(GARDES / nom)] + arguments(page, str(lignes))
                if nom == "compter-cases.py":
                    # Sans --releve, la sortie standard est le relevé JSON des cases.
                    r = subprocess.run(argv, capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, f"{nom} : {r.stdout}{r.stderr}")
                    self.assertEqual(json.loads(r.stdout), {"Q1": 1}, r.stdout)
                    continue
                r = subprocess.run(argv, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f"{nom} a refusé la page :\n{r.stdout}{r.stderr}")


class PageNouveauFormat(_Gardes):
    def test_page_au_nouveau_format_passe_les_sept_gardes(self):
        # Panne : le format neuf (titre « ## Restes » en deux parties, Relecture dans le tableau
        # de tête, étapes à quatre champs, corps repliés) est refusé par une des gardes.
        self.assertTrue(FIXTURE.is_file(), f"fixture absente : {FIXTURE}")
        self.jouer_les_gardes(FIXTURE, self.ecrire_lignes(LIGNES))


class PageAncienFormat(_Gardes):
    def test_page_a_l_ancien_format_passe_les_sept_gardes(self):
        # Panne : la migration fait refuser les pages déjà écrites à l'ancien format
        # (« Restes repris », chapitre « Cartes », pas de table des matières).
        page = self.dossier / "ancien-format.md"
        page.write_text(ancien_format(FIXTURE.read_text(encoding="utf-8")), encoding="utf-8")
        # L'ancien chapitre rangeait aussi les puces « laissée ouverte », sans intertitres :
        # la seconde ligne doit donc être citée, et la garde doit la compter comme jugée.
        self.jouer_les_gardes(page, self.ecrire_lignes(LIGNES))


class JournalReplie(_Gardes):
    """Le journal replié (corps en <toggle>, tabulé) et l'« État final » replié, lus par leurs gardes."""

    def copie(self, texte: str) -> Path:
        page = self.dossier / "journal-replie.md"
        page.write_text(texte, encoding="utf-8")
        return page

    def lancer(self, nom: str, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(GARDES / nom), *arguments],
                              capture_output=True, text=True)

    def avec_impact(self, texte: str) -> str:
        """La fixture sans puce d'impact (le nouveau format l'omet quand rien ne change à l'écran),
        avec la puce « Impact fonctionnel : Rien » dans chaque étape du chapitre. Transformation de
        cette copie seulement : la fixture reste telle quelle.

        Sans cette puce, la Relecture vaut « étape » par défaut et la colonne du tableau ne décide
        de rien. Avec elle, la colonne est seule à dire « étape » (la puce de l'étape est absente).
        """
        texte, ajoutees = re.subn(r"^(- <b>Fichiers touchés</b> : .*)$",
                                  r"\1\n- <b>Impact fonctionnel</b> : Rien.", texte, flags=re.M)
        if ajoutees != 2:
            raise AssertionError("transformation sans cible : Fichiers touchés des deux étapes")
        return texte

    def test_la_relecture_du_tableau_est_lue_dans_le_journal_replie(self):
        # Panne : preuves-des-etapes.py --apres ne lisait pas la colonne « Relecture » du tableau de
        # tête : une étape « étape » sans ligne Revue passait. Chaque étape vaut « étape » au tableau
        # et porte un impact « Rien » : sans la colonne, aucune revue n'est exigée, et la page sans
        # Revue passerait à tort. Le test rougit donc si la colonne n'est plus lue.
        texte = self.avec_impact(FIXTURE.read_text(encoding="utf-8"))
        avec_revue = self.lancer("preuves-des-etapes.py", str(self.copie(texte)), "--apres")
        self.assertEqual(avec_revue.returncode, 0, f"{avec_revue.stdout}{avec_revue.stderr}")
        sans_revue, retirees = re.subn(r"^\t- <b>Revue</b> :.*\n", "", texte, flags=re.M)
        self.assertEqual(retirees, 2, "transformation sans cible : les deux lignes Revue")
        r = self.lancer("preuves-des-etapes.py", str(self.copie(sans_revue)), "--apres")
        self.assertEqual(r.returncode, 1, f"{r.stdout}{r.stderr}")
        self.assertIn("Étape 1 : Relecture « étape » sans ligne Revue", r.stdout)
        self.assertIn("Étape 2 : Relecture « étape » sans ligne Revue", r.stdout)

    def test_l_etat_final_replie_exige_la_ligne_de_son_reste(self):
        # Panne : le reste d'un « État final » replié n'était pas lu : sans ligne dans la base,
        # il passait sans rien dire.
        page = self.copie(FIXTURE.read_text(encoding="utf-8"))
        avec_ligne = self.lancer("restes-sans-ligne.py", str(page), "--lignes",
                                 str(self.ecrire_lignes(LIGNES)))
        self.assertEqual(avec_ligne.returncode, 0, f"{avec_ligne.stdout}{avec_ligne.stderr}")
        sans_ligne = self.lancer("restes-sans-ligne.py", str(page), "--lignes",
                                 str(self.ecrire_lignes([])))
        self.assertEqual(sans_ligne.returncode, 1, f"{sans_ligne.stdout}{sans_ligne.stderr}")
        self.assertIn("Reste sans ligne dans la base : Hal relance la CI de mes-skills", sans_ligne.stdout)


if __name__ == "__main__":
    unittest.main()
