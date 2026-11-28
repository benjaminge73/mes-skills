"""Tests de ``restes-sans-ligne.py`` : une panne nommée, un test.

Les pages et les exports sont écrits dans chaque test (dossier temporaire). Le script
tourne en sous-processus, comme ``test_preuves_des_etapes.py`` : le contrat testé est
son code retour et sa sortie, pas sa structure interne.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SCRIPT = RACINE / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts" / "restes-sans-ligne.py"

ENTETE = (
    "# Plan de test\n\n## Cartes\n\n- une carte\n\n"
    "## Journal d'exécution\n\n### Ouverture\n\n- **Date** : 2026-11-16.\n\n"
)
URL_LIGNE = "https://app.notion.com/p/3f2a8c1d9b7e4a60a5c1e2d4f6b8a901"
URL_PLAN_DE_SUITE = "https://app.notion.com/p/9c0d1e2f3a4b45c6d7e8f9a0b1c2d3e4"
RESTE = "Benjamin tranche la question Q3 sur le format de sortie"


def page(*etat_final):
    """Page de plan : le H3 « État final » porte les lignes données."""
    corps = "".join(f"{ligne}\n" for ligne in etat_final)
    return ENTETE + "### État final\n\n" + corps + "\n"


def ligne(reste, url=URL_LIGNE):
    """Une ligne de l'export de la base « Restes », au format de restes.md."""
    return {
        "Reste": reste,
        "Pour": "Benjamin",
        "État": "ouvert",
        "Plan d'origine": "https://app.notion.com/p/0a1b2c3d4e5f60718293a4b5c6d7e8f9",
        "url": url,
    }


class _Dossier(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dossier = Path(self._tmp.name)

    def ecrire(self, nom, texte):
        f = self.dossier / nom
        f.write_text(texte, encoding="utf-8")
        return f

    def ecrire_lignes(self, lignes, nom="lignes.json"):
        return self.ecrire(nom, json.dumps(lignes, ensure_ascii=False))

    def jouer(self, page_fichier, lignes_fichier):
        r = subprocess.run(
            [sys.executable, str(SCRIPT), str(page_fichier), "--lignes", str(lignes_fichier)],
            capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr


class RestesSansLigne(_Dossier):
    def test_reste_qui_attend_un_evenement_sans_ligne_est_signale(self):
        # Panne : un reste en attente, sans ligne dans la base, passe le garde.
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            f"  - {RESTE} : sa réponse gèle le travail.",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertIn(f"Reste sans ligne dans la base : {RESTE}", sortie)

    def test_reste_deja_porte_par_un_plan_de_suite_n_est_pas_manquant(self):
        # Panne : un reste repris par une « Reprise du plan #N » est compté comme manquant.
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            f"  - {RESTE}, repris par [Reprise du plan #4]({URL_PLAN_DE_SUITE}).",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 0, sortie)

    def test_miroir_du_connecteur_en_html_est_lu(self):
        # Panne : le miroir du connecteur (<b>, <code>) n'est pas lu : la rubrique est
        # introuvable (code 2) ou le reste disparaît (code 0). Un reste doit sortir en 1.
        p = self.ecrire("page.md", page(
            "- <b>Reste à faire</b> :",
            "  - Hal relance <b>la CI</b> de <code>mes-skills</code> : attend un événement.",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertIn("Reste sans ligne dans la base : Hal relance la CI de mes-skills", sortie)

    def test_reste_qui_cite_le_lien_de_sa_ligne_est_satisfait(self):
        # Panne : un reste qui cite sa ligne par lien est signalé manquant. Deux formes de
        # lien : markdown, et mention de page du connecteur.
        liens = {
            "markdown": f"[la ligne]({URL_LIGNE})",
            "mention": f'<mention-page url="{URL_LIGNE}">la ligne</mention-page>',
        }
        for forme, lien in liens.items():
            with self.subTest(forme=forme):
                p = self.ecrire("page.md", page(
                    "- **Reste à faire** :",
                    f"  - {RESTE}, voir {lien}.",
                ))
                code, sortie, _ = self.jouer(p, self.ecrire_lignes([ligne(RESTE)]))
                self.assertEqual(code, 0, sortie)

    def test_lien_avec_titre_finissant_par_un_hexadecimal_donne_le_bon_identifiant(self):
        # Panne : dans une URL à titre (« …-passe-en-revue-<id> »), le « e » final du titre,
        # tirets ôtés, forme 33 hexadécimaux d'affilée ; l'identifiant lu est décalé d'un
        # caractère et le reste qui cite sa ligne est signalé manquant.
        identifiant = "41db8cc8aa1d81799c3ddaf9ee778ce9"
        url_titre = f"https://app.notion.com/p/Titre-passe-en-revue-{identifiant}"
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            f"  - Hal relance la revue du titre, voir [la ligne]({url_titre}).",
        ))
        lignes = self.ecrire_lignes([ligne("Autre texte que celui du reste",
                                           url=f"https://app.notion.com/p/{identifiant}")])
        code, sortie, _ = self.jouer(p, lignes)
        self.assertEqual(code, 0, sortie)

    def test_reste_deja_verse_sans_lien_est_satisfait_par_son_texte(self):
        # Panne : un reste déjà versé dans la base, écrit sans lien, est signalé manquant.
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            f"  - {RESTE} : attend sa réponse.",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([ligne(RESTE)]))
        self.assertEqual(code, 0, sortie)

    def test_page_sans_reste_rend_zero(self):
        # Panne : une page sans reste en attente est refusée.
        p = self.ecrire("page.md", page("- **Reste à faire** : rien"))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 0, sortie)

    def test_puce_d_une_autre_rubrique_n_est_pas_prise_pour_un_reste(self):
        # Panne : la rubrique « Reste à faire » ne s'arrête pas à la clé suivante, et une
        # « Découvertes » de l'« État final » devient un reste manquant.
        p = self.ecrire("page.md", page(
            "- **Reste à faire** : rien",
            "- **Découvertes** : 2 découvertes, la seconde attend Benjamin.",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 0, sortie)

    def test_aucun_replie_dans_un_toggle_rend_zero(self):
        # Panne : la ligne « </toggle> » collée à la puce « aucun. » faisait sortir un faux
        # reste « aucun. </toggle> » : la clôture d'un plan sans reste était refusée à tort.
        p = self.ecrire("page.md", page(
            "<toggle>Résumé",
            "\t- **Reste à faire** : aucun.",
            "</toggle>",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 0, sortie)

    def test_reste_reel_replie_rend_un_dont_le_message_ne_porte_aucune_balise(self):
        # Panne : un vrai reste sans ligne, replié, sort avec la balise de fermeture dans son
        # message (« …format de sortie. </toggle> »). Il doit rendre 1, message sans balise.
        p = self.ecrire("page.md", page(
            "<toggle>Résumé",
            "\t- **Reste à faire** :",
            f"\t\t- {RESTE}.",
            "</toggle>",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), [f"Reste sans ligne dans la base : {RESTE}."])

    def test_puce_posee_apres_la_fermeture_du_bloc_n_est_pas_perdue(self):
        # Panne : une fermeture qui coupe la rubrique fait perdre en silence la puce posée
        # après « </toggle> » (rend 0, rien dit). Le faux reste « aucun. » est aussi écarté ici.
        apres = "Hal relance la CI après la fermeture du bloc"
        p = self.ecrire("page.md", page(
            "<toggle>Résumé",
            "\t- **Reste à faire** : aucun.",
            "</toggle>",
            f"- {apres}",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), [f"Reste sans ligne dans la base : {apres}"])

    def test_rubrique_suivante_dans_un_second_bloc_n_est_pas_avalee(self):
        # Panne : une rubrique « Découvertes » posée dans un second bloc <toggle>, sous une
        # rubrique « Reste à faire » non repliée, était avalée : sa puce indentée passait pour
        # un reste sans ligne.
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            f"\t- {RESTE}.",
            "<toggle>Détails",
            "\t- **Découvertes** : une découverte, sans reste.",
            "</toggle>",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), [f"Reste sans ligne dans la base : {RESTE}."])

    def test_puces_d_un_bloc_replie_et_puce_apres_fermeture_restent_separees(self):
        # Panne : les puces d'un bloc replié se fondaient en un seul reste, le niveau étant pris
        # sur toute la rubrique (la puce posée après « </toggle> » est au niveau 0). « Benjamin
        # tranche Q3 » disparaissait alors sous « Hal relance la CI », que l'export satisfait.
        p = self.ecrire("page.md", page(
            "<toggle>Résumé",
            "\t- **Reste à faire** :",
            "\t\t- Hal relance la CI.",
            "\t\t- Benjamin tranche Q3.",
            "</toggle>",
            "- Hal purge le cache",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([ligne("Hal relance la CI")]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), [
            "Reste sans ligne dans la base : Benjamin tranche Q3.",
            "Reste sans ligne dans la base : Hal purge le cache",
        ])

    def test_aucun_colle_a_la_balise_de_fermeture_rend_zero(self):
        # Panne : sans le retrait de la balise de bloc dans le texte lu, « aucun.</toggle> »
        # n'est plus reconnu comme vide et sort en faux reste. Cas du « aucun. » replié, la balise
        # collée en fin de la même ligne (pas une ligne de fermeture à part).
        p = self.ecrire("page.md", page(
            "<toggle>Résumé",
            "\t- **Reste à faire** : aucun.</toggle>",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 0, sortie)

    def test_sous_puce_apres_un_bloc_imbrique_dans_un_reste_reste_rattachee(self):
        # Panne : la fermeture d'un bloc imbriqué DANS un reste ouvre un morceau neuf, et la
        # sous-puce qui suit sort comme reste à part, sans ligne (rend 1 au lieu de 0).
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            "\t- Hal relance la CI.",
            "\t\t<toggle>Détail",
            "\t\t\t- log joint",
            "\t\t</toggle>",
            "\t\t- après le run de nuit",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([ligne("Hal relance la CI.")]))
        self.assertEqual(code, 0, sortie)

    def test_reste_replie_au_niveau_de_la_cle_n_est_pas_avale(self):
        # Panne : une ouverture de bloc au niveau de la clé termine la rubrique même quand le
        # bloc ne porte aucune autre rubrique : le reste replié sort en silence (rend 0).
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            "<toggle>Les restes",
            "\t- Hal relance la CI",
            "</toggle>",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), ["Reste sans ligne dans la base : Hal relance la CI"])

    def test_balise_de_bloc_citee_entre_accents_graves_reste_dans_le_message(self):
        # Panne : la lecture visible retire « <details> » même entre accents graves ; le reste
        # devient « Retirer les du lecteur » et son message perd la balise citée.
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            "  - Retirer les `<details>` du lecteur.",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), [
            "Reste sans ligne dans la base : Retirer les <details> du lecteur."])

    def test_bloc_imbrique_plus_profond_que_la_cle_laisse_sortir_ses_restes(self):
        # Branche (a), en plus des pannes du brief : un bloc plus profond que la clé ne doit ni
        # ouvrir ni fermer la rubrique. Panne attrapée : un correctif qui arrêterait la rubrique
        # à toute ouverture de bloc perdrait « Benjamin » et « Hal » en silence (rend 0).
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            "\t<toggle>Détail",
            "\t- Benjamin tranche Q3.",
            "\t</toggle>",
            "\t- Hal purge le cache",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), [
            "Reste sans ligne dans la base : Benjamin tranche Q3.",
            "Reste sans ligne dans la base : Hal purge le cache",
        ])

    def test_ligne_vide_avant_une_fermeture_garde_la_puce_qui_suit(self):
        # Branche (b), en plus des pannes du brief : une ligne vide avant « </toggle> » ne doit
        # pas couper la rubrique. Panne attrapée : une ligne vide lue comme fin de rubrique (un
        # paragraphe après une ligne vide) perdrait la puce posée après la fermeture (rend 0).
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            "\t<toggle>Détail",
            "\t- Hal relance la CI.",
            "",
            "\t</toggle>",
            "\t- Benjamin tranche Q3.",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), [
            "Reste sans ligne dans la base : Hal relance la CI.",
            "Reste sans ligne dans la base : Benjamin tranche Q3.",
        ])

    def test_reste_replie_qui_commence_par_du_gras_n_est_pas_pris_pour_une_cle(self):
        # Panne : un reste replié qui commence par du gras (« **Hal** relance… ») passe pour la
        # clé de la rubrique suivante : la clôture rend « aucun reste en attente » (code 0).
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            "<toggle>Les restes",
            "\t- **Hal** relance la CI",
            "</toggle>",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), ["Reste sans ligne dans la base : Hal relance la CI"])

    def test_rubrique_voisine_toute_en_gras_sans_deux_points_n_est_pas_avalee(self):
        # Panne : une rubrique voisine « - **Découvertes** » (gras sur toute la puce, sans
        # deux-points) est avalée comme un reste : la clôture d'un plan sans reste est refusée.
        cas = {
            "non replié": (
                "- **Reste à faire** : rien",
                "- **Découvertes**",
                "\t- une découverte, sans reste.",
            ),
            "replié": (
                "<toggle>Résumé",
                "\t- **Reste à faire** : rien",
                "\t- **Découvertes**",
                "\t\t- une découverte, sans reste.",
                "</toggle>",
            ),
            "balise de fermeture collée": (
                "<toggle>Résumé",
                "\t- **Reste à faire** : rien",
                "\t- **Découvertes**</toggle>",
            ),
        }
        for nom, lignes_page in cas.items():
            with self.subTest(nom):
                p = self.ecrire("page.md", page(*lignes_page))
                code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
                self.assertEqual(code, 0, sortie)

    def test_restes_a_des_retraits_differents_ne_se_fondent_pas(self):
        # Panne : le niveau des restes est le plus petit retrait de la rubrique ; les puces plus
        # profondes qui précèdent se fondent, et « Benjamin » disparaît sous « Hal », satisfait.
        p = self.ecrire("page.md", page(
            "- **Reste à faire** :",
            "\t- Hal relance la CI.",
            "\t- Benjamin tranche Q3.",
            "- Purge le cache",
        ))
        code, sortie, _ = self.jouer(p, self.ecrire_lignes([ligne("Hal relance la CI")]))
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.splitlines(), [
            "Reste sans ligne dans la base : Benjamin tranche Q3.",
            "Reste sans ligne dans la base : Purge le cache",
        ])

    def test_fichier_illisible_rend_2(self):
        # Panne : un fichier absent ou cassé passe pour une page ou un export conforme.
        bonne_page = self.ecrire("page.md", page("- **Reste à faire** : rien"))
        sans_url = {cle: val for cle, val in ligne(RESTE).items() if cle != "url"}
        cas = {
            "page absente": (self.dossier / "absente.md", self.ecrire_lignes([])),
            "export non JSON": (bonne_page, self.ecrire("cassé.json", "[{")),
            "export sans champ url": (bonne_page, self.ecrire_lignes([sans_url], "sans-url.json")),
        }
        for nom, (p, lignes) in cas.items():
            with self.subTest(nom):
                code, sortie, _ = self.jouer(p, lignes)
                self.assertEqual(code, 2, sortie)

    def test_page_sans_etat_final_ou_sans_rubrique_rend_2(self):
        # Panne : une page sans H3 « État final », ou sans rubrique « Reste à faire », donne
        # zéro reste et passe pour conforme.
        cas = {
            "sans H3 État final": ENTETE,
            "sans rubrique Reste à faire": page("- **Découvertes** : aucune"),
        }
        for nom, texte in cas.items():
            with self.subTest(nom):
                p = self.ecrire("page.md", texte)
                code, sortie, _ = self.jouer(p, self.ecrire_lignes([]))
                self.assertEqual(code, 2, sortie)


if __name__ == "__main__":
    unittest.main()
