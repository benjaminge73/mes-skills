"""Tests de ``restes-repris.py`` : une panne nommée, un test.

Les pages et les exports sont écrits dans chaque test (dossier temporaire). Le script
tourne en sous-processus, comme ``test_restes_sans_ligne.py`` : le contrat testé est son
code retour et sa sortie, pas sa structure interne.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SCRIPT = RACINE / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts" / "restes-repris.py"

DEPOT = "benjaminge73/mes-skills"
AUTRE_DEPOT = "benjaminge73/hermes-custom"
NON_NOMME = "benjaminge73/vahiny"
ID_A = "3f2a8c1d-9b7e-4a60-a5c1-e2d4f6b8a901"   # export : id avec tirets, comme Notion
URL_A = "https://app.notion.com/p/3f2a8c1d9b7e4a60a5c1e2d4f6b8a901"
ID_B = "7d1e0f2a-3b4c-4d5e-8f6a-0b1c2d3e4f50"
URL_B = "https://app.notion.com/p/7d1e0f2a3b4c4d5e8f6a0b1c2d3e4f50"
ID_C = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
URL_C = "https://app.notion.com/p/a1b2c3d4e5f64a7b8c9d0e1f2a3b4c5d"
TITRE_A = "Hal relance la CI de mes-skills"
TITRE_B = "Benjamin tranche le format de sortie du garde"
TITRE_C = "Relancer le banc de vahiny"


def ligne(titre, depot=DEPOT, id_=ID_A, etat="ouvert"):
    """Une ligne de l'export de ``restes_lignes.py lire``, aux clés de restes.md."""
    return {
        "Reste": titre,
        "Repo": depot,
        "Type": "geste",
        "Pour": "Hal",
        "Plan d'origine": "",
        "Repris par": "",
        "Échéance": "",
        "État": etat,
        "Condition": "la CI repasse au vert",
        "Contexte": "",
        "Journal": "",
        "id": id_,
    }


def page(chapitre=None, repo=DEPOT):
    """Miroir d'une page de plan : une propriété Repo, et le H2 « Restes repris » s'il est donné."""
    texte = "# Plan de test\n\n"
    if repo is not None:
        texte += f"**Repo** : {repo}\n\n"
    texte += "## Cartes\n\n- une carte\n\n"
    if chapitre is not None:
        texte += "## Restes repris\n\n" + "".join(f"{puce}\n" for puce in chapitre) + "\n"
    return texte


def page_en_parties(repris, non_repris, repo=DEPOT):
    """Miroir d'une page au chapitre « Restes » : deux intertitres en gras, sous le H2."""
    texte = f"# Plan de test\n\n**Repo** : {repo}\n\n## Cartes\n\n- une carte\n\n"
    texte += "## Restes\n\n**Repris dans le plan**\n\n"
    texte += "".join(f"{puce}\n" for puce in repris) + "\n"
    texte += "**Non repris dans le plan**\n\n"
    texte += "".join(f"{puce}\n" for puce in non_repris) + "\n"
    return texte


def page_restes(corps):
    """Miroir d'une page au chapitre « Restes » : ``corps`` est donné tel quel, intertitres compris."""
    return f"# Plan de test\n\n**Repo** : {DEPOT}\n\n## Cartes\n\n- une carte\n\n## Restes\n\n{corps}\n"


def formes_intertitre(titre):
    """Un intertitre en gras, retouché en bleu comme le fait l'app (trois formes)."""
    return {
        "span autour du gras": f'<span color="blue">**{titre}**</span>',
        "gras autour du span": f'**<span color="blue">{titre}</span>**',
        "paragraphe p": f'<p color="blue">**{titre}**</p>',
    }


def reprises(n):
    """``n`` puces de reprise, chacune avec le lien de sa page, pour des lignes qui ne sont
    plus dans l'export : à la création d'un plan, une ligne reprise passe ``repris``, et
    ``restes_lignes.py lire`` n'exporte que ``ouvert``. Le plafond se compte sur ces puces."""
    puces = []
    for k in range(1, n + 1):
        id_ = f"00000000-0000-4000-8000-{k:012d}"
        titre = f"Reste numéro {k:02d} du plan de test"
        url = "https://app.notion.com/p/" + id_.replace("-", "")
        puces.append(f"- [{titre}]({url}) — reprise.")
    return puces


class _Dossier(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dossier = Path(self._tmp.name)

    def ecrire(self, nom, texte):
        f = self.dossier / nom
        f.write_text(texte, encoding="utf-8")
        return f

    def ecrire_export(self, lignes, nom="lignes.json"):
        """Export en JSON-lines, la forme que rend ``restes_lignes.py lire``."""
        return self.ecrire(nom, "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes))

    def jouer(self, page_fichier, lignes_fichier, depots=None):
        argv = [sys.executable, str(SCRIPT), str(page_fichier), "--lignes", str(lignes_fichier)]
        if depots is not None:
            argv += ["--depots", depots]
        r = subprocess.run(argv, capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr


class RestesRepris(_Dossier):
    def test_ligne_ouverte_absente_du_chapitre_rend_1_et_la_nomme(self):
        # Panne : une ligne ouverte du dépôt, oubliée par le plan, passe le garde.
        p = self.ecrire("page.md", page(chapitre=["- [" + TITRE_B + "](" + URL_B + ") — reprise."]))
        lignes = self.ecrire_export([ligne(TITRE_A)])
        code, sortie, _ = self.jouer(p, lignes)
        self.assertEqual(code, 1, sortie)
        self.assertIn(TITRE_A, sortie)
        self.assertIn(DEPOT, sortie)
        self.assertIn(ID_A, sortie)

    def test_ligne_ouverte_citee_dans_le_chapitre_rend_0(self):
        # Panne : une ligne reprise, citée par son lien ou par son titre seul, est signalée
        # oubliée. Un export en tableau JSON, accepté aussi, doit rendre le même verdict.
        citations = {
            "par le lien de la ligne": f"- [{TITRE_A}]({URL_A}) — reprise, Pour Hal.",
            "par le titre seul": f"- {TITRE_A} — reprise, Pour Hal.",
        }
        for forme, puce in citations.items():
            with self.subTest(forme=forme):
                p = self.ecrire("page.md", page(chapitre=[puce]))
                code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
                self.assertEqual(code, 0, sortie)
        p = self.ecrire("page.md", page(chapitre=[f"- [{TITRE_A}]({URL_A}) — reprise."]))
        tableau = self.ecrire("tableau.json", json.dumps([ligne(TITRE_A)], ensure_ascii=False))
        code, sortie, _ = self.jouer(p, tableau)
        self.assertEqual(code, 0, sortie)

    def test_laissee_ouverte_sans_raison_rend_1(self):
        # Panne : une ligne « laissée ouverte » sans raison passe comme si elle était reprise
        # (ou comme si elle avait une raison). Avec une raison, la même puce rend 0.
        sans_raison = {
            "tiret seul": f"- [{TITRE_A}]({URL_A}) — laissée ouverte",
            "deux-points vide": f"- [{TITRE_A}]({URL_A}) — laissée ouverte :",
        }
        for forme, puce in sans_raison.items():
            with self.subTest(forme=forme):
                p = self.ecrire("page.md", page(chapitre=[puce]))
                code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
                self.assertEqual(code, 1, sortie)
                self.assertIn(TITRE_A, sortie)
        # La raison seule ne suffit plus : la lettre (d) de la liste fermée la range (étape 2).
        avec_raison = f"- [{TITRE_A}]({URL_A}) — laissée ouverte (d) : hors sujet, Benjamin tranche."
        p = self.ecrire("page.md", page(chapitre=[avec_raison]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 0, sortie)

    def test_second_depot_non_cite_rend_1_quel_que_soit_le_mode_de_lecture(self):
        # Panne : un plan à deux dépôts ne contrôle que le premier : la ligne ouverte du
        # second, absente du chapitre, passe. Les dépôts viennent de --depots, ou de la
        # propriété Repo quand --depots est absent.
        p = self.ecrire("page.md", page(
            chapitre=[f"- [{TITRE_A}]({URL_A}) — reprise."],
            repo=f"{DEPOT}, {AUTRE_DEPOT}"))
        lignes = self.ecrire_export([ligne(TITRE_A), ligne(TITRE_B, AUTRE_DEPOT, ID_B)])
        for mode, depots in {"--depots": f"{DEPOT},{AUTRE_DEPOT}", "propriété Repo": None}.items():
            with self.subTest(mode=mode):
                code, sortie, _ = self.jouer(p, lignes, depots)
                self.assertEqual(code, 1, sortie)
                self.assertIn(TITRE_B, sortie)
                self.assertIn(AUTRE_DEPOT, sortie)
                self.assertNotIn(TITRE_A, sortie)

    def test_ligne_d_un_depot_non_nomme_est_ignoree(self):
        # Panne : une ligne ouverte d'un dépôt que le plan ne touche pas bloque le garde.
        p = self.ecrire("page.md", page(chapitre=[f"- [{TITRE_A}]({URL_A}) — reprise."]))
        lignes = self.ecrire_export([ligne(TITRE_A), ligne(TITRE_C, NON_NOMME, ID_C)])
        code, sortie, _ = self.jouer(p, lignes)
        self.assertEqual(code, 0, sortie)

    def test_laissee_sans_lettre_rend_1_raison_hors_liste(self):
        # Panne : une ligne « laissée ouverte » sans lettre de la liste fermée passe. La raison
        # libre ne se juge pas ; c'est la lettre qui la range dans la liste.
        p = self.ecrire("page.md", page(chapitre=[
            f"- [{TITRE_A}]({URL_A}) — laissée ouverte : hors sujet, Benjamin tranche."]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 1, sortie)
        self.assertIn("raison hors liste", sortie)
        self.assertIn(TITRE_A, sortie)

    def test_laissee_lettre_hors_liste_rend_1(self):
        # Panne : une lettre absente de la liste fermée (ici (z)) passe comme une raison valide.
        p = self.ecrire("page.md", page(chapitre=[
            f"- [{TITRE_A}]({URL_A}) — laissée ouverte (z) : hors sujet, Benjamin tranche."]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 1, sortie)
        self.assertIn("raison hors liste", sortie)

    def test_laissee_lettre_sans_raison_rend_1(self):
        # Panne : une lettre valide sans aucune raison après elle passe pour une décision motivée.
        p = self.ecrire("page.md", page(chapitre=[
            f"- [{TITRE_A}]({URL_A}) — laissée ouverte (a)"]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 1, sortie)
        self.assertIn("raison hors liste", sortie)
        self.assertIn(TITRE_A, sortie)

    def test_laisse_au_masculin_avec_lettre_et_raison_rend_0(self):
        # Panne : la forme au masculin « laissé ouvert (a) : … » est refusée alors qu'elle porte
        # sa lettre et sa raison ; la ligne serait comptée oubliée à tort.
        p = self.ecrire("page.md", page(chapitre=[
            f"- [{TITRE_A}]({URL_A}) — laissé ouvert (a) : échéance 2026-12-09 non atteinte."]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 0, sortie)

    def test_onze_reprises_rend_1_plafond_depasse(self):
        # Panne : un plan qui reprend plus de 10 lignes passe le garde : le plafond de la règle 7
        # n'est jamais contrôlé.
        # Export réel : aucune ligne ouverte (« [] »), les onze reprises ne figurent plus dans l'export.
        p = self.ecrire("page.md", page(chapitre=reprises(11)))
        code, sortie, _ = self.jouer(p, self.ecrire("ouvert.json", "[]"))
        self.assertEqual(code, 1, sortie)
        self.assertIn("plafond dépassé", sortie)
        self.assertIn("11 reprises", sortie)

    def test_p_sous_plafond_sur_une_ligne_non_decision_rend_1(self):
        # Panne : une ligne « au-delà du plafond » (p) posée sur un geste, alors que le plafond
        # n'est pas atteint, passe le garde. La règle ne l'accepte que pour une décision.
        p = self.ecrire("page.md", page(chapitre=[
            f"- [{TITRE_A}]({URL_A}) — laissée ouverte (p) : au-delà du plafond."]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 1, sortie)
        self.assertIn(TITRE_A, sortie)

    def test_p_au_dela_du_plafond_rend_0(self):
        # Panne : une ligne (p) posée une fois les 10 reprises atteintes est refusée. Le plafond
        # est atteint : le surplus reste ouvert pour un plan suivant, c'est la règle.
        # Export réel : seule la ligne (p) est ouverte ; les dix reprises n'y figurent plus.
        puces = reprises(10)
        puces.append(f"- [{TITRE_B}]({URL_B}) — laissée ouverte (p) : au-delà du plafond.")
        p = self.ecrire("page.md", page(chapitre=puces))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_B, id_=ID_B)]))
        self.assertEqual(code, 0, sortie)

    def test_p_sur_une_decision_sous_plafond_rend_0(self):
        # Panne : une décision posée en (p) sous le plafond est refusée alors que la règle
        # l'accepte : seule une ligne de Type « décision » peut porter (p) sous 10 reprises.
        # La reprise A n'est plus dans l'export ; seule la décision B y est ouverte.
        decision = dict(ligne(TITRE_B, id_=ID_B), Type="décision")
        p = self.ecrire("page.md", page(chapitre=[
            f"- [{TITRE_A}]({URL_A}) — reprise.",
            f"- [{TITRE_B}]({URL_B}) — laissée ouverte (p) : au-delà du plafond."]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([decision]))
        self.assertEqual(code, 0, sortie)

    def test_on_laisse_ouverte_la_variante_est_une_reprise_rend_0(self):
        # Panne : le présent « on laisse ouverte la variante » passe pour une ligne laissée
        # ouverte (le motif accepte « laisse ouverte »), alors que la puce reprend la ligne.
        p = self.ecrire("page.md", page(chapitre=[
            f"- [{TITRE_A}]({URL_A}) — on laisse ouverte la variante, reprise."]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 0, sortie)

    def test_export_illisible_rend_2(self):
        # Panne : un export cassé ou incomplet passe pour une base sans ligne ouverte (code 0).
        # Un fichier vide compte aussi : une sortie de commande vide peut être un échec muet.
        p = self.ecrire("page.md", page(chapitre=[]))
        sans_id = {cle: val for cle, val in ligne(TITRE_A).items() if cle != "id"}
        cas = {
            "export absent": self.dossier / "absent.json",
            "JSON cassé": self.ecrire("casse.json", '{"Reste": "' + "\n"),
            "ligne sans id": self.ecrire_export([sans_id], "sans-id.json"),
            "fichier vide": self.ecrire("vide.json", ""),
        }
        for nom, lignes in cas.items():
            with self.subTest(nom):
                code, sortie, erreur = self.jouer(p, lignes)
                self.assertEqual(code, 2, sortie)
                self.assertIn("illisible", erreur)

    def test_sans_depot_lisible_rend_2(self):
        # Panne : ni --depots ni propriété Repo : le garde rend 0 et ne contrôle rien. Test
        # au-delà du budget de la fiche (règle 7) : c'est la seule voie où le contrôle se
        # tait sans bruit, et le relecteur doit la voir.
        p = self.ecrire("page.md", page(chapitre=[], repo=None))
        code, sortie, erreur = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 2, sortie)
        self.assertIn("dépôt", erreur)

    def test_chapitre_restes_en_deux_parties_rend_0(self):
        # Panne : le garde ne lit que le titre « Restes repris » : sous « ## Restes », la ligne
        # reprise et la ligne laissée ouverte sont signalées oubliées (rend 1). Le chapitre est
        # lu, les deux lignes sont jugées à leur place : rend 0.
        p = self.ecrire("page.md", page_en_parties(
            repris=[f"- [{TITRE_A}]({URL_A}) — reprise."],
            non_repris=[f"- [{TITRE_B}]({URL_B}) — laissée ouverte (a) : échéance 2026-12-09 non atteinte."]))
        lignes = self.ecrire_export([ligne(TITRE_A), ligne(TITRE_B, id_=ID_B)])
        code, sortie, _ = self.jouer(p, lignes)
        self.assertEqual(code, 0, sortie)

    def test_laissee_ouverte_rangee_sous_repris_rend_1(self):
        # Panne : une puce « laissée ouverte » posée sous « Repris dans le plan » passe : elle est
        # comptée comme une ligne jugée alors qu'elle est rangée du mauvais côté.
        p = self.ecrire("page.md", page_en_parties(
            repris=[f"- [{TITRE_A}]({URL_A}) — laissée ouverte (a) : échéance 2026-12-09 non atteinte."],
            non_repris=[]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 1, sortie)
        self.assertIn("Repris dans le plan", sortie)
        self.assertIn(TITRE_A, sortie)

    def test_reprise_rangee_sous_non_repris_rend_1(self):
        # Panne : une ligne reprise posée sous « Non repris dans le plan » passe : le plan la
        # compte comme laissée ouverte alors qu'elle est reprise.
        p = self.ecrire("page.md", page_en_parties(
            repris=[],
            non_repris=[f"- [{TITRE_A}]({URL_A}) — reprise."]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 1, sortie)
        self.assertIn("Non repris dans le plan", sortie)
        self.assertIn(TITRE_A, sortie)

    def test_intertitre_non_repris_retouche_en_bleu_est_reconnu_rend_0(self):
        # Panne : un intertitre « Non repris dans le plan » retouché en bleu (balise span ou p)
        # n'est pas reconnu : la puce laissée ouverte qui le suit reste sous « Repris » et le
        # garde la refuse (faux refus). Le même test couvre les trois formes de retouche.
        for forme, intertitre in formes_intertitre("Non repris dans le plan").items():
            with self.subTest(forme=forme):
                corps = ("**Repris dans le plan**\n\n"
                         f"- [{TITRE_A}]({URL_A}) — reprise.\n\n"
                         f"{intertitre}\n\n"
                         f"- [{TITRE_B}]({URL_B}) — laissée ouverte (a) : échéance 2026-12-09 non atteinte.\n")
                p = self.ecrire("page.md", page_restes(corps))
                lignes = self.ecrire_export([ligne(TITRE_A), ligne(TITRE_B, id_=ID_B)])
                code, sortie, _ = self.jouer(p, lignes)
                self.assertEqual(code, 0, sortie)

    def test_intertitre_repris_retouche_en_bleu_range_la_laissee_rend_1(self):
        # Panne : sous un intertitre « Repris dans le plan » retouché en bleu, le rangement n'est
        # plus contrôlé : une puce laissée ouverte rangée sous « Repris » passe (rend 0).
        for forme, intertitre in formes_intertitre("Repris dans le plan").items():
            with self.subTest(forme=forme):
                corps = (f"{intertitre}\n\n"
                         f"- [{TITRE_B}]({URL_B}) — laissée ouverte (a) : échéance 2026-12-09 non atteinte.\n\n"
                         "**Non repris dans le plan**\n")
                p = self.ecrire("page.md", page_restes(corps))
                code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_B, id_=ID_B)]))
                self.assertEqual(code, 1, sortie)
                self.assertIn("Repris dans le plan", sortie)
                self.assertIn(TITRE_B, sortie)

    def test_reprise_sous_non_repris_retouche_en_bleu_rend_1(self):
        # Panne : une reprise rangée sous un intertitre « Non repris dans le plan » retouché en
        # bleu passe : la partie reste « Repris » et le rangement n'est pas contrôlé (rend 0).
        for forme, intertitre in formes_intertitre("Non repris dans le plan").items():
            with self.subTest(forme=forme):
                corps = ("**Repris dans le plan**\n\n"
                         f"{intertitre}\n\n"
                         f"- [{TITRE_A}]({URL_A}) — reprise.\n")
                p = self.ecrire("page.md", page_restes(corps))
                code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
                self.assertEqual(code, 1, sortie)
                self.assertIn("Non repris dans le plan", sortie)
                self.assertIn(TITRE_A, sortie)

    def test_ancien_titre_restes_repris_toujours_lu(self):
        # Panne : l'ancien titre « Restes repris », encore présent dans les pages déjà ouvertes,
        # n'est plus lu après la modification : la ligne citée passe pour oubliée. Ce test passe
        # déjà avant le code (l'ancien titre est lu) : il garde la compatibilité, il ne peut pas
        # être vu rouge.
        p = self.ecrire("page.md", page(chapitre=[f"- [{TITRE_A}]({URL_A}) — reprise."]))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 0, sortie)

    def test_puce_avant_le_premier_intertitre_rend_1(self):
        # Panne : une puce posée avant « Repris dans le plan », dans un chapitre qui porte des
        # intertitres, passe : sa partie est « aucune », et son rangement n'est jamais contrôlé.
        # Le chapitre sans intertitre reste toléré (test_ligne_ouverte_citee_dans_le_chapitre_rend_0).
        corps = (f"- [{TITRE_A}]({URL_A}) — reprise.\n\n"
                 "**Repris dans le plan**\n\n"
                 "**Non repris dans le plan**\n")
        p = self.ecrire("page.md", page_restes(corps))
        code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
        self.assertEqual(code, 1, sortie)
        self.assertIn("intertitre", sortie)
        self.assertIn(TITRE_A, sortie)

    def test_puce_du_second_depot_avant_son_intertitre_rend_1(self):
        # Panne : au H3 du second dépôt, la partie du premier (« Repris ») reste en vigueur : la
        # puce posée avant les intertitres du second passe comme reprise sous « Repris », alors
        # qu'aucun intertitre de son dépôt ne la range (rend 0 au lieu de 1).
        corps = ("### mes-skills\n\n"
                 "**Repris dans le plan**\n\n"
                 f"- [{TITRE_A}]({URL_A}) — reprise.\n\n"
                 "### hermes-custom\n\n"
                 f"- [{TITRE_C}]({URL_C}) — reprise.\n\n"
                 "**Repris dans le plan**\n\n"
                 "**Non repris dans le plan**\n")
        p = self.ecrire("page.md", page_restes(corps))
        lignes = self.ecrire_export([ligne(TITRE_A), ligne(TITRE_C, depot=AUTRE_DEPOT, id_=ID_C)])
        code, sortie, _ = self.jouer(p, lignes, depots=f"{DEPOT},{AUTRE_DEPOT}")
        self.assertEqual(code, 1, sortie)
        self.assertIn("intertitre", sortie)
        self.assertIn(TITRE_C, sortie)

    def test_depot_sans_intertitre_a_cote_d_un_depot_qui_en_porte_rend_0(self):
        # Panne : la partie « Non repris » du premier dépôt reste en vigueur dans le H3 voisin, qui
        # n'a aucun intertitre : sa reprise y est rangée sous « Non repris » à tort (rend 1).
        corps = ("### mes-skills\n\n"
                 "**Repris dans le plan**\n\n"
                 f"- [{TITRE_A}]({URL_A}) — reprise.\n\n"
                 "**Non repris dans le plan**\n\n"
                 f"- [{TITRE_B}]({URL_B}) — laissée ouverte (a) : échéance 2026-12-09 non atteinte.\n\n"
                 "### hermes-custom\n\n"
                 f"- [{TITRE_C}]({URL_C}) — reprise.\n")
        p = self.ecrire("page.md", page_restes(corps))
        lignes = self.ecrire_export([ligne(TITRE_A), ligne(TITRE_B, id_=ID_B),
                                     ligne(TITRE_C, depot=AUTRE_DEPOT, id_=ID_C)])
        code, sortie, _ = self.jouer(p, lignes, depots=f"{DEPOT},{AUTRE_DEPOT}")
        self.assertEqual(code, 0, sortie)

    def test_ancien_titre_suivi_d_un_suffixe_toujours_lu_rend_0(self):
        # Panne : l'ancien titre suivi d'un suffixe (« ## Restes repris (plan du 2026-11-20) »,
        # « ## Restes repris — suite »), encore présent dans des pages ouvertes, n'est plus lu :
        # la ligne citée passe pour oubliée (rend 1).
        for titre in ("Restes repris (plan du 2026-11-20)", "Restes repris — suite"):
            with self.subTest(titre=titre):
                texte = (f"# Plan de test\n\n**Repo** : {DEPOT}\n\n## Cartes\n\n- une carte\n\n"
                         f"## {titre}\n\n- [{TITRE_A}]({URL_A}) — reprise.\n")
                p = self.ecrire("page.md", texte)
                code, sortie, _ = self.jouer(p, self.ecrire_export([ligne(TITRE_A)]))
                self.assertEqual(code, 0, sortie)


if __name__ == "__main__":
    unittest.main()
