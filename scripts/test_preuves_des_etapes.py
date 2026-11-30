"""Tests de ``preuves-des-etapes.py`` : une panne nommée, un test.

Les pages sont des chaînes écrites dans chaque test (pas de fixture sur disque) :
le format du chapitre « Exécution » et du « Journal d'exécution » tient en
quelques lignes, et c'est ce format qui est testé. Le script tourne en
sous-processus, comme ``test_verifier_preuves.py``, et l'on observe sa sortie
et son code retour.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SCRIPT = RACINE / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts" / "preuves-des-etapes.py"

ENTETE = "# Plan de test\n\n## Cartes\n\n- une carte\n\n"
PREUVE_DE_FIN = "- **Preuve de fin** : `pytest -q` → tout vert"
RELECTURE_ETAPE = "- **Relecture** : étape"
RELECTURE_LOT = "- **Relecture** : lot"
# La puce « Relecture » retouchée en bleu (règle « Le bleu des retouches ») : la valeur est
# enveloppée d'un <span>, que le script doit retirer avant de lire « étape ».
RELECTURE_ETAPE_BLEUE = '- **Relecture** : <span color="blue">étape</span>'
# La puce « Affichage » : partie de la maquette, lue comme « Impact fonctionnel » (plan Q2).
AFFICHAGE_ECRAN = "- **Affichage** : le menu change de place."
# Le tableau de tête du chapitre « Exécution » (plan Q2) : la Relecture y vit, une ligne par étape.
TABLEAU_TETE = (
    "| Étape | Fichiers touchés | Dépend de | Vague | Relecture |\n"
    "| --- | --- | --- | --- | --- |\n"
    "| 1 | `a.py` | — | 1 | lot |\n"
    "| 2 | `b.py` | 1 | 2 | étape |\n\n")
# Le même tableau de tête tel que le rend ``notion-fetch`` : en HTML, l'en-tête en <b> et une
# cellule enveloppée d'un <span> (le bleu des retouches). L'étape 1 est « lot », l'étape 2 « étape ».
TABLEAU_TETE_HTML = (
    '<table header-row="true">\n'
    "<tr>\n<td><b>Étape</b></td>\n<td><b>Relecture</b></td>\n</tr>\n"
    '<tr>\n<td>1</td>\n<td><span color="blue">lot</span></td>\n</tr>\n'
    "<tr>\n<td>2</td>\n<td>étape</td>\n</tr>\n"
    "</table>\n\n")
# L'ancienne forme de la puce « Revue » du journal : sans gras, sans tiret (évals/…/journal.md).
REVUE_ANCIENNE = "Revue — 1 tour : [Découverte hors plan] src/autre.py:6 — traitée en découverte (étape D1)."
# La puce « Impact fonctionnel » du chapitre « Exécution » : ce que l'utilisateur voit changer.
IMPACT_ECRAN = "- **Impact fonctionnel** : le menu change de place."
IMPACT_RIEN = "- **Impact fonctionnel** : Rien à l'écran."
# Le même « Rien », retouché en bleu : la valeur est enveloppée d'un <span>, à retirer avant lecture.
IMPACT_RIEN_BLEU = '- **Impact fonctionnel** : <span color="blue">Rien à l\'écran.</span>'
# La puce « Maquette » de l'entrée de journal d'une étape : le rendu de l'écran (etapes.md).
MAQUETTE = "- **Maquette** : rendu de l'écran, aucun écart."
# La puce « Effets » de l'entrée de journal : ce que le changement touche ailleurs (pièce 5 du
# rapport, « effet sur »). « aucun » est une valeur légitime. La version bleue enveloppe le
# libellé et la valeur dans un <span>, à retirer avant lecture comme pour les puces voisines.
EFFETS_AUCUN = "- **Effets** : aucun."
EFFETS_BLEU = '- <span color="blue">**Effets** : aucun.</span>'
# Une étape écartée (jamais jouée) : sa preuve et son verdict le disent, « écartée » compris (revue.md).
PREUVE_ECARTEE = "- **Preuve** : sans objet — étape écartée"
VERDICT_ECARTEE = "- **Verdict** : unverifiable — étape écartée"

# Les quatre champs d'une entrée de journal conforme, dans l'ordre de la page.
CHAMPS_OK = {
    "Preuve": "- **Preuve** (rejouée par le pilote) : `pytest -q` → 12 passés",
    "Commit": "- **Commit** : `abc1234`. **Modèle** : claude-haiku-5-5",
    "Découvertes": "- **Découvertes** : aucune",
    "Verdict": "- **Verdict** : verified",
}


def jouer(*args):
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                       capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def chapitre(*etapes):
    return "## Exécution\n\n" + "".join(etapes)


def etape(numero, *puces):
    corps = "".join(f"{p}\n" for p in puces)
    return f"### Étape {numero} — Un titre\n\n{corps}\n"


def journal(*blocs):
    ouverture = "### Ouverture\n\n- **Date** : 2026-10-14.\n\n"
    return "## Journal d'exécution\n\n" + ouverture + "".join(blocs)


def entree(numero, sans=(), remplace=None):
    champs = dict(CHAMPS_OK)
    champs.update(remplace or {})
    for cle in sans:
        champs.pop(cle, None)
    corps = "".join(f"{ligne}\n" for ligne in champs.values())
    return f"### Étape {numero} — Un titre\n\n{corps}\n"


def chapitre_ok(*numeros):
    # Chaque étape porte « Relecture : lot » : sans puce, la règle par défaut (« étape ») exigerait
    # une ligne Revue au journal, que ces fixtures ne visent pas.
    return chapitre(*(etape(n, PREUVE_DE_FIN, RELECTURE_LOT) for n in numeros))


def journal_ok(*numeros):
    return journal(*(entree(n) for n in numeros))


def page_ok(numeros=("1", "2", "3")):
    return ENTETE + chapitre_ok(*numeros) + journal_ok(*numeros)


class _Dossier(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dossier = Path(self._tmp.name)

    def ecrire(self, nom, texte):
        f = self.dossier / nom
        f.write_text(texte, encoding="utf-8")
        return f


class PorteAvant(_Dossier):
    def test_etape_sans_preuve_de_fin_est_nommee_et_refusee(self):
        # Panne : une étape sans « Preuve de fin » passe la porte d'avant.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN), etape("4", "- **Autre** : rien")))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 4 : pas de preuve de fin", sortie)
        self.assertNotIn("Étape 1 :", sortie)

    def test_preuve_de_fin_coquille_est_refusee(self):
        # Panne : une valeur qui ne prouve rien (tiret, « aucune », etc.) est acceptée.
        for coquille in ("—", "-", "Aucune", "à définir", "À voir"):
            with self.subTest(coquille=coquille):
                p = self.ecrire("p.md", ENTETE + chapitre(
                    etape("4", f"- **Preuve de fin** : {coquille}")))
                code, sortie, _ = jouer(p, "--avant")
                self.assertEqual(code, 1, sortie)
                self.assertIn("Étape 4 : pas de preuve de fin", sortie)

    def test_toutes_les_preuves_de_fin_presentes_rendent_zero(self):
        # Panne : la porte d'avant refuse un plan entièrement prouvé.
        p = self.ecrire("p.md", page_ok())
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 0, sortie)
        self.assertIn("avant : 3 étape(s), toutes ont une preuve de fin", sortie)

    def test_etape_D1_est_reconnue(self):
        # Panne : une étape à numéro « D<n> » est ignorée, donc sa preuve n'est jamais lue.
        p = self.ecrire("p.md", ENTETE + chapitre(etape("1", PREUVE_DE_FIN), etape("D1")))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape D1 : pas de preuve de fin", sortie)

    def test_etape_C1_sans_critere_est_refusee(self):
        # Panne : la regex ne voyait que N et D<n>, une étape C1 passait la porte sans être vue.
        p = self.ecrire("p.md", ENTETE + chapitre(etape("1", PREUVE_DE_FIN), etape("C1")))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape C1 : pas de preuve de fin", sortie)

    def test_etape_C1_avec_critere_de_succes_est_comptee(self):
        critere = "- **Critère de succès** : code de retour 0, ligne `ok` sur la sortie"
        p = self.ecrire("p.md", ENTETE + chapitre(etape("1", PREUVE_DE_FIN), etape("C1", critere)))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 0, sortie)
        self.assertIn("2 étape(s)", sortie)

    def test_critere_de_succes_ne_remplace_pas_la_preuve_d_une_etape_ordinaire(self):
        critere = "- **Critère de succès** : code de retour 0"
        p = self.ecrire("p.md", ENTETE + chapitre(etape("1", critere)))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : pas de preuve de fin", sortie)

    def test_titre_etape_colore_sans_preuve_de_fin_est_refuse(self):
        # Panne : un titre « ### <span color="blue">Étape 2 … </span> » (retouche bleue de
        # ecrire-dans-notion.md) n'est plus repéré ; l'étape 2 sans preuve passe au vert.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN),
            '### <span color="blue">Étape 2 — retouchée</span>\n\n- **Preuve de fin** : —\n\n'))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : pas de preuve de fin", sortie)

    def test_titre_etape_colore_avec_preuve_de_fin_est_compte(self):
        # Panne : l'étape colorée est absente du compte ; le plan de deux étapes en rend une.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN),
            '### <span color="blue">Étape 2 — retouchée</span>\n\n' + PREUVE_DE_FIN + "\n\n"))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 0, sortie)
        self.assertIn("avant : 2 étape(s), toutes ont une preuve de fin", sortie)

    def test_etape_en_double_dans_le_chapitre_est_refusee(self):
        # Panne : deux sections « Étape 4 » passent pour une seule étape, dans les deux portes.
        for mode in ("--avant", "--apres"):
            with self.subTest(mode=mode):
                p = self.ecrire("p.md", ENTETE + chapitre(
                    etape("4", PREUVE_DE_FIN), etape("4", PREUVE_DE_FIN)) + journal_ok("4"))
                code, sortie, _ = jouer(p, mode)
                self.assertEqual(code, 1, sortie)
                self.assertIn("Étape 4 : en double", sortie)

    # Panne : un « ### Étape » placé dans un bloc dépliable est écrit indenté d'une tabulation (le
    # contenu d'un <toggle> s'indente ainsi, schemas.md). La regex qui ancre le ### en début de
    # ligne ne le voit pas : l'étape 2 n'existe pas pour la porte, et sa « Preuve de fin » vide
    # passe au compte de l'étape 1. Le titre glissé dans le bloc est toléré, pas recommandé.
    def test_etape_glissee_dans_un_bloc_deplie_est_lue(self):
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN),
            "<toggle>Détail\n\t### Étape 2 — Titre glissé dans le bloc\n"
            "\t- **Preuve de fin** : —\n</toggle>\n\n"))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : pas de preuve de fin", sortie)

    # Panne : un titre « ### Étape » indenté d'espaces (un exemple de code de quatre espaces) est lu
    # comme une étape. Seule la tabulation (bloc dépliable) est voulue : l'exemple ci-dessous n'est
    # pas une étape, il n'a pas de « Preuve de fin », et la porte ne doit pas le compter.
    def test_titre_etape_indente_d_espaces_n_est_pas_lu(self):
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN),
            "Exemple de code :\n\n    ### Étape 9 — Titre dans un exemple\n\n"))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 0, sortie)
        self.assertNotIn("Étape 9", sortie)

    def test_page_sans_chapitre_execution_rend_deux(self):
        # Panne : une page sans chapitre « Exécution » passe pour un plan sans étape.
        p = self.ecrire("p.md", ENTETE + "## Questions ouvertes\n\n- rien\n")
        code, sortie, erreur = jouer(p, "--avant")
        self.assertEqual(code, 2, erreur)
        self.assertIn("Exécution", erreur)

    def test_chapitre_sans_etape_rend_deux(self):
        # Panne : un chapitre « Exécution » vide rend zéro étape, donc une porte verte.
        p = self.ecrire("p.md", ENTETE + "## Exécution\n\nDes mots, pas d'étape.\n")
        code, sortie, erreur = jouer(p, "--avant")
        self.assertEqual(code, 2, erreur)
        self.assertIn("aucune étape", erreur)


class PorteApres(_Dossier):
    def test_journal_complet_rend_zero(self):
        # Panne : la porte d'après refuse un journal entièrement vérifié.
        p = self.ecrire("p.md", page_ok())
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("apres : 3 étape(s), toutes verified", sortie)

    def test_etape_C1_sans_entree_de_journal_est_nommee(self):
        page = ENTETE + chapitre_ok("1", "C1") + journal_ok("1")
        p = self.ecrire("p.md", page)
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape C1 : pas d'entrée de journal", sortie)

    def test_etape_sans_entree_de_journal_est_nommee(self):
        # Panne : une étape sans entrée de journal passe la porte d'après.
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal_ok("1", "3"))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : pas d'entrée de journal", sortie)

    def test_etape_relue_seule_sans_ligne_revue_est_refusee(self):
        # Panne : une étape dont « Relecture » vaut « étape » passe la porte d'après sans sa
        # ligne « Revue » : la relecture seule n'est jamais tracée au journal, et le verdict
        # du relecteur ne compte pas avant « fait ».
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_ETAPE),
            etape("2", PREUVE_DE_FIN, RELECTURE_ETAPE)) + journal(
            entree("1", remplace={"Revue": "- **Revue** : 1 tour(s)"}), entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : Relecture « étape » sans ligne Revue", sortie)
        self.assertNotIn("Étape 1", sortie)

    # Test en plus, hors liste du brief : une étape « lot » ne porte pas de ligne Revue
    # propre (sa revue se trace sous la dernière étape du lot, revue.md). Panne : la règle
    # s'étend aux étapes « lot » et refuse un plan conforme.
    def test_etape_lot_sans_ligne_revue_passe(self):
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_LOT),
            etape("2", PREUVE_DE_FIN, RELECTURE_ETAPE)) + journal(
            entree("1"), entree("2", remplace={"Revue": "- **Revue** : 1 tour(s)"})))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)

    def test_relecture_etape_en_span_bleu_sans_ligne_revue_est_refusee(self):
        # Panne : une puce « Relecture » en bleu (<span color="blue">étape</span>) n'est pas
        # lue comme « étape ». L'étape relue seule passe alors la porte d'après sans sa ligne
        # « Revue » (rc 0 au lieu de 1) : la relecture n'est jamais tracée.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_ETAPE_BLEUE)) + journal(entree("1")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : Relecture « étape » sans ligne Revue", sortie)

    def test_ancienne_forme_revue_sans_gras_est_acceptee(self):
        # Panne : l'ancienne puce « Revue — N tour(s) » (sans gras ni tiret, écrite par les plans
        # d'avant la forme en gras) est refusée (rc 1 « sans ligne Revue ») : un plan en cours
        # ne peut pas passer la porte d'après.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_ETAPE)) + journal(
            entree("1", remplace={"Revue": REVUE_ANCIENNE})))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("apres : 1 étape(s), toutes verified", sortie)

    def test_revue_au_dela_de_cinq_tours_est_refusee(self):
        # Panne : une boucle de relecture sans borne. Une ligne « Revue » qui annonce six tours
        # (un sixième appel au relecteur) passe la porte d'après : la boucle repart sans fin, et
        # rien au journal ne dit qu'elle a dépassé la borne de cinq (revue.md, « La borne »).
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_ETAPE)) + journal(
            entree("1", remplace={"Revue": "- **Revue** : 6 tour(s)"})))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : Revue annonce 6 tours", sortie)

    def test_revue_a_cinq_tours_est_acceptee(self):
        # Panne : une borne posée trop bas (à quatre, par exemple) refuse une boucle qui tient sa
        # borne exactement. Cinq appels sont permis : c'est après le cinquième rapport que l'étape
        # passe, ses remarques restantes consignées au journal (revue.md, « La borne »).
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_ETAPE)) + journal(
            entree("1", remplace={"Revue": "- **Revue** : 5 tour(s)"})))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("apres : 1 étape(s), toutes verified", sortie)

    def test_etape_d_ecran_sans_maquette_au_journal_est_refusee(self):
        # Panne : une étape dont l'« Impact fonctionnel » n'est pas « Rien » passe la porte
        # d'après sans la puce « Maquette » au journal : le rendu de l'écran n'est jamais noté.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, IMPACT_ECRAN), etape("2", PREUVE_DE_FIN, RELECTURE_LOT)) + journal(
            entree("1"), entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : impact à l'écran sans puce Maquette", sortie)
        self.assertNotIn("Étape 2", sortie)

    def test_etape_a_impact_rien_sans_maquette_passe(self):
        # Panne : la porte exige une « Maquette » de toute étape, même à impact « Rien » : un
        # plan sans écran touché serait refusé à tort.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, IMPACT_RIEN), etape("2", PREUVE_DE_FIN, IMPACT_RIEN)) + journal(
            entree("1"), entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)

    def test_etape_d_ecran_avec_maquette_au_journal_passe(self):
        # Panne : une étape à impact à l'écran qui porte sa « Maquette » au journal est refusée.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, IMPACT_ECRAN), etape("2", PREUVE_DE_FIN, RELECTURE_LOT)) + journal(
            entree("1", remplace={"Maquette": MAQUETTE}), entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)

    def test_impact_rien_en_span_bleu_ne_demande_pas_de_maquette(self):
        # Panne : un « Rien » retouché en bleu (<span color="blue">Rien…</span>) n'est pas lu
        # comme « Rien » : l'étape passe pour un impact à l'écran et la porte exige une
        # « Maquette » qu'elle n'a pas lieu d'avoir.
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, IMPACT_RIEN_BLEU)) + journal(entree("1")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)

    # Panne : une étape sans puce « Effets » passe la porte d'après dans un journal qui en porte
    # déjà une à une autre étape : l'effet de bord de cette étape n'est jamais noté. Le cas
    # d'un journal sans aucune puce « Effets » passe (adoption progressive, plans clos et
    # fixtures) ; le test « Effets : aucun » de l'étape 1 garde la valeur admise, car un refus
    # de cette étape écrirait « Étape 1 : pas de puce Effets ».
    def test_etape_sans_puce_effets_dans_un_journal_qui_en_porte_est_refusee(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
            entree("1", remplace={"Effets": EFFETS_AUCUN}), entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : pas de puce Effets", sortie)
        self.assertNotIn("Étape 1", sortie)

    # Panne : une puce « Effets » retouchée en bleu (« - <span color="blue">…</span> ») n'est pas
    # vue : l'étape porte pourtant sa puce, et la porte la refuse à tort.
    def test_puce_effets_en_span_bleu_est_vue(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
            entree("1", remplace={"Effets": EFFETS_BLEU}),
            entree("2", remplace={"Effets": EFFETS_AUCUN})))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)

    # Étape écartée (jamais jouée) : son entrée porte « Preuve : sans objet — étape écartée » et
    # « Verdict : unverifiable — étape écartée ». Panne : la porte la refuse « Relecture « étape »
    # sans ligne Revue » alors qu'il n'y a rien à relire. Elle passe avec le verdict non prouvé
    # (code 3), et la ligne « non prouvée » reste la seule trace.
    def test_etape_ecartee_relue_seule_passe_sans_ligne_revue(self):
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_ETAPE)) + journal(entree("1", remplace={
                "Preuve": PREUVE_ECARTEE, "Verdict": VERDICT_ECARTEE})))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 3, sortie)
        self.assertIn("non prouvée : Étape 1 — étape écartée", sortie)
        self.assertNotIn("Revue", sortie)

    # Panne : une étape unverifiable qui n'est pas écartée (la raison ne dit pas « écartée ») est
    # exemptée à tort de la ligne Revue : le « écartée » du texte est la seule clé de l'exemption.
    def test_etape_non_ecartee_unverifiable_sans_ligne_revue_est_refusee(self):
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_ETAPE)) + journal(entree("1", remplace={
                "Preuve": "- **Preuve** : sans objet — poste sans navigateur",
                "Verdict": "- **Verdict** : unverifiable — poste sans navigateur"})))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : Relecture « étape » sans ligne Revue", sortie)

    # Panne : une étape écartée qui suit la première étape à puce Effets est refusée « pas de
    # puce Effets » : une étape jamais jouée n'a aucun effet à déclarer. Elle est exemptée.
    def test_etape_ecartee_sans_puce_effets_passe(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1", remplace={"Effets": EFFETS_AUCUN}),
            entree("2", remplace={"Effets": EFFETS_AUCUN}),
            entree("3", remplace={"Preuve": PREUVE_ECARTEE, "Verdict": VERDICT_ECARTEE})))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 3, sortie)
        self.assertNotIn("pas de puce Effets", sortie)

    # Panne : la puce Effets était exigée à toutes les étapes d'un journal qui en porte une ; les
    # étapes jouées avant son adoption ne peuvent pas la porter. Elle n'est exigée qu'à partir de
    # la première étape (dans l'ordre du journal) qui la porte, et pour toutes les suivantes.
    def test_effets_exigee_seulement_a_partir_de_la_premiere_etape_qui_la_porte(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1"),
            entree("2", remplace={"Effets": EFFETS_AUCUN}),
            entree("3")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 3 : pas de puce Effets", sortie)
        self.assertNotIn("Étape 1", sortie)

    # Panne : la Relecture est lue dans la puce de l'étape seulement. Quand la puce manque, le
    # tableau de tête porte la valeur (« étape » pour l'étape 2) : sans cette lecture, l'étape 2
    # passe la porte d'après sans sa ligne Revue.
    def test_relecture_lue_dans_le_tableau_de_tete_quand_la_puce_manque(self):
        p = self.ecrire("p.md", ENTETE + chapitre(
            TABLEAU_TETE, etape("1", PREUVE_DE_FIN), etape("2", PREUVE_DE_FIN)) + journal(
            entree("1"), entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : Relecture « étape » sans ligne Revue", sortie)
        self.assertNotIn("Étape 1", sortie)

    # Panne : le tableau de tête rendu en HTML (notion-fetch) n'est pas lu. Son étape « lot » tombe
    # sur le défaut « étape » et la porte refuse à tort faute de ligne Revue. L'en-tête et une
    # cellule portent des balises (<b>, <span>), comme le rend le connecteur.
    def test_relecture_lue_dans_le_tableau_html_de_tete(self):
        p = self.ecrire("p.md", ENTETE + chapitre(
            TABLEAU_TETE_HTML, etape("1", PREUVE_DE_FIN), etape("2", PREUVE_DE_FIN)) + journal(
            entree("1"), entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : Relecture « étape » sans ligne Revue", sortie)
        self.assertNotIn("Étape 1", sortie)

    # Panne : « Affichage », partie de la maquette (plan Q2), n'est pas lu comme « Impact
    # fonctionnel » : l'écran change sans que la porte exige la maquette au journal.
    def test_affichage_vaut_impact_fonctionnel(self):
        p = self.ecrire("p.md", ENTETE + chapitre(
            etape("1", PREUVE_DE_FIN, RELECTURE_LOT, AFFICHAGE_ECRAN),
            etape("2", PREUVE_DE_FIN, RELECTURE_LOT)) + journal(entree("1"), entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : impact à l'écran sans puce Maquette", sortie)
        self.assertNotIn("Étape 2", sortie)

    # Panne : une étape sans puce Relecture, sans tableau de tête et sans Impact fonctionnel ne
    # demande aucune revue : le contrôle s'éteint sans rien dire. La valeur par défaut est « étape ».
    def test_etape_sans_relecture_ni_impact_exige_revue_par_defaut(self):
        p = self.ecrire("p.md", ENTETE + chapitre(etape("1", PREUVE_DE_FIN)) + journal(entree("1")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : Relecture « étape » sans ligne Revue", sortie)

    def test_entree_sans_preuve_est_refusee(self):
        # Panne : une entrée sans « Preuve » (ni rejouée) passe.
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1"), entree("2", sans=("Preuve",)), entree("3")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : pas de Preuve", sortie)

    def test_entree_sans_commit_est_refusee(self):
        # Panne : une entrée sans commit, donc sans trace de ce qui a été livré, passe.
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1"), entree("2", sans=("Commit",)), entree("3")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : pas de Commit", sortie)

    def test_entree_sans_decouvertes_est_refusee(self):
        # Panne : une entrée sans ligne « Découvertes » passe.
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1"), entree("2", sans=("Découvertes",)), entree("3")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : pas de Découvertes", sortie)

    def test_verdict_hors_vocabulaire_ou_absent_est_refuse(self):
        # Panne : un verdict « partial » ou absent passe pour une étape vérifiée.
        for ecart in ({"remplace": {"Verdict": "- **Verdict** : partial"}},
                      {"sans": ("Verdict",)}):
            with self.subTest(ecart=ecart):
                p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
                    entree("1"), entree("2", **ecart), entree("3")))
                code, sortie, _ = jouer(p, "--apres")
                self.assertEqual(code, 1, sortie)
                self.assertIn("Étape 2 : Verdict absent ou hors vocabulaire", sortie)

    def test_unverifiable_sans_raison_est_refuse(self):
        # Panne : « unverifiable » sans raison après le tiret passe pour une non-preuve motivée.
        for verdict in ("- **Verdict** : unverifiable", "- **Verdict** : unverifiable —"):
            with self.subTest(verdict=verdict):
                p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
                    entree("1"), entree("2", remplace={"Verdict": verdict}), entree("3")))
                code, sortie, _ = jouer(p, "--apres")
                self.assertEqual(code, 1, sortie)
                self.assertIn("Étape 2 : unverifiable sans raison", sortie)

    def test_unverifiable_avec_raison_rend_trois_et_la_ligne_non_prouvee(self):
        # Panne : une étape non vérifiable avec sa raison est refusée au lieu d'être signalée.
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1"),
            entree("2", remplace={"Verdict": "- **Verdict** : unverifiable — pas de moyen de rejouer ici"}),
            entree("3")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 3, sortie)
        self.assertIn("non prouvée : Étape 2 — pas de moyen de rejouer ici", sortie)
        self.assertNotIn("Étape 1", sortie)
        self.assertNotIn("Étape 3", sortie)

    def test_defaut_et_unverifiable_rendent_un_les_defauts_d_abord(self):
        # Panne : un défaut et une non-preuve dans le même plan rendent 3 au lieu de 1,
        # ou sortent dans le mauvais ordre.
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1"),
            entree("2", remplace={"Verdict": "- **Verdict** : unverifiable — trop long à rejouer"}),
            entree("3", sans=("Preuve",))))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        lignes = sortie.splitlines()
        defaut = next(i for i, l in enumerate(lignes) if "Étape 3 : pas de Preuve" in l)
        non_prouvee = next(i for i, l in enumerate(lignes) if "non prouvée : Étape 2" in l)
        self.assertLess(defaut, non_prouvee, sortie)

    # Test en plus, hors liste du brief : le titre coloré d'une entrée de journal passe par la
    # même regex que celui d'une étape. Panne : l'entrée colorée de l'étape 2 est ignorée, et
    # la porte rend « pas d'entrée de journal » au lieu de « pas de Preuve ».
    def test_entree_de_journal_coloree_est_lue(self):
        sans_preuve = "".join(f"{CHAMPS_OK[c]}\n" for c in ("Commit", "Découvertes", "Verdict"))
        colore = '### <span color="blue">Étape 2 — Un titre</span>\n\n' + sans_preuve + "\n"
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1"), colore, entree("3")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 2 : pas de Preuve", sortie)

    def test_page_sans_journal_rend_deux(self):
        # Panne : une page sans « Journal d'exécution » passe pour un journal vide et conforme.
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1"))
        code, sortie, erreur = jouer(p, "--apres")
        self.assertEqual(code, 2, erreur)
        self.assertIn("Journal", erreur)

    # Test en plus, hors liste du brief : un titre « ### Ouverture » ou « ### État final »
    # du journal, qui n'est pas une étape, ne doit pas absorber la ligne « Commit » qui le
    # suit. Panne attrapée : le bloc de l'étape 2 s'étend jusqu'à « État final » et y
    # trouve un commit, donc la porte passe à tort.
    def test_titres_hors_etape_du_journal_ne_comptent_pas(self):
        texte = (ENTETE + chapitre_ok("1", "2")
                 + "## Journal d'exécution\n\n### Ouverture\n\n- **Commit** : `aaaaaaa`\n\n"
                 + entree("1") + entree("2", sans=("Commit",))
                 + "### État final\n\n- **Commit** : `ccccccc`\n- **Verdict** : verified\n")
        p = self.ecrire("p.md", texte)
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertEqual(sortie.strip(), "Étape 2 : pas de Commit")

    # Test en plus, hors liste du brief : deux entrées de journal pour une même étape
    # (décision du script, non prévue par le brief). Panne : la seconde entrée, vide ou
    # périmée, passe inaperçue derrière la première.
    def test_entree_de_journal_en_double_est_refusee(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2", "3") + journal(
            entree("1"), entree("1", sans=("Preuve",)), entree("2"), entree("3")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : deux entrées de journal", sortie)

    # Test en plus, hors liste du brief : les deux formes que le brief admet pour le
    # commit (clé après un point, pluriel « Commits »). Panne : une seule forme lue passe
    # pour « pas de Commit » sur une entrée pourtant conforme.
    def test_commit_apres_un_point_et_au_pluriel_sont_lus(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
            entree("1", remplace={"Commit": "- **Modèle** : claude-haiku-5-5. **Commits** : `abc1234`, `def5678`"}),
            entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)

    # Panne : le champ « **Commit(s)** » n'est pas lu (le « (s) » sépare le mot du « ** »
    # fermant), donc une entrée conforme passe pour « pas de Commit », et le code 3 (étape
    # non prouvée) n'est jamais atteint pour elle.
    def test_commit_avec_parentheses_s_est_lu(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
            entree("1", remplace={
                "Commit": "- **Commit(s)** : `abc1234`. **Modèle** : claude-haiku-5-5",
                "Verdict": "- **Verdict** : unverifiable — pas de moyen de rejouer ici"}),
            entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 3, sortie)
        self.assertIn("non prouvée : Étape 1 — pas de moyen de rejouer ici", sortie)

    # Panne : « Preuve » rempli d'une coquille (tiret, « aucune », « à voir ») passe la porte
    # d'après, comme une preuve rejouée.
    def test_preuve_coquille_au_journal_est_refusee(self):
        for coquille in ("—", "-", "aucune", "à voir"):
            with self.subTest(coquille=coquille):
                p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
                    entree("1", remplace={"Preuve": f"- **Preuve** (rejouée par le pilote) : {coquille}"}),
                    entree("2")))
                code, sortie, _ = jouer(p, "--apres")
                self.assertEqual(code, 1, sortie)
                self.assertIn("Étape 1 : pas de Preuve", sortie)

    # Panne : « Commit » rempli d'un tiret seul passe la porte d'après, et l'étape paraît
    # livrée sans trace de commit.
    def test_commit_tiret_seul_est_refuse(self):
        for coquille in ("—", "-"):
            with self.subTest(coquille=coquille):
                p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
                    entree("1", remplace={"Commit": f"- **Commit** : {coquille}"}),
                    entree("2")))
                code, sortie, _ = jouer(p, "--apres")
                self.assertEqual(code, 1, sortie)
                self.assertIn("Étape 1 : pas de Commit", sortie)

    # Panne : « Découvertes » rempli d'un tiret seul passe la porte d'après.
    def test_decouvertes_tiret_seul_est_refuse(self):
        for coquille in ("—", "-"):
            with self.subTest(coquille=coquille):
                p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
                    entree("1", remplace={"Découvertes": f"- **Découvertes** : {coquille}"}),
                    entree("2")))
                code, sortie, _ = jouer(p, "--apres")
                self.assertEqual(code, 1, sortie)
                self.assertIn("Étape 1 : pas de Découvertes", sortie)

    # Garde contre une correction trop large : « Découvertes : aucune » est la valeur que le
    # SKILL écrit quand il n'y a rien à signaler. Panne : un correctif qui réutilise la liste
    # de « Preuve » (où « aucune » est une coquille) la refuserait à tort.
    def test_decouvertes_aucune_est_acceptee(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
            entree("1", remplace={"Découvertes": "- **Découvertes** : aucune"}),
            entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)

    # Garde contre une correction trop large : « Commit : aucun (lecture seule) » est une
    # étape sans fichier, légitime. Panne : « aucun » traité comme une coquille, et une étape
    # de lecture seule refusée à tort.
    def test_commit_aucun_pour_une_etape_sans_fichier_est_accepte(self):
        p = self.ecrire("p.md", ENTETE + chapitre_ok("1", "2") + journal(
            entree("1", remplace={"Commit": "- **Commit** : aucun (lecture seule)"}),
            entree("2")))
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)

    # Test en plus, hors liste du brief : les deux modes sont exclusifs et l'un des deux est
    # obligatoire (argparse). Panne : un mode est choisi en silence, l'autre ignoré.
    def test_avant_et_apres_exclusifs_ou_aucun_rendent_deux(self):
        p = self.ecrire("p.md", page_ok())
        code, _, erreur = jouer(p, "--avant", "--apres")
        self.assertEqual(code, 2, erreur)
        self.assertIn("not allowed", erreur)
        code, _, erreur = jouer(p)
        self.assertEqual(code, 2, erreur)
        self.assertIn("required", erreur)

    # Test en plus, hors liste du brief : page illisible (fichier absent) rend 2, comme les
    # autres pannes d'entrée. Panne : un fichier absent passe pour une page vide et conforme.
    def test_page_illisible_rend_deux(self):
        code, _, erreur = jouer(self.dossier / "absent.md", "--apres")
        self.assertEqual(code, 2, erreur)
        self.assertIn("illisible", erreur)


class FormatReel(_Dossier):
    # Non-régression sur un vrai format : une page fabriquée comme celle d'un plan, avec
    # une puce « Preuve de fin » indentée par tabulation, une entrée qui porte
    # « Preuve (rejouée par le pilote) » et une ligne « Commit » suivie de « Modèle ».
    # Panne : un changement de format qui casse la lecture d'une page réelle.
    def test_format_reel_de_la_page_passe_les_deux_portes(self):
        page = (
            "# Plan réel\n\n## Cartes\n\n- une carte\n\n"
            "## Exécution\n\n"
            "Coût estimé : exécution seule.\n\n"
            "### Étape 1 — Les dépôts suivis\n"
            "- **Choix d'architecture** :\n"
            "\t- `config/docs-veille.json` (créé) : une entrée par dépôt.\n"
            "- **Preuve de fin** : `~/.hermes/hermes-agent/venv/bin/python -m pytest -q tests/test_docs_veille.py -p no:cacheprovider` → tout vert.\n"
            "- **Relecture** : lot\n\n"
            "### Étape D1 — Les descriptions du job\n"
            "\t- **Preuve de fin** : `grep -c 'Recos' cron/docs-veille.md` → au moins 1.\n"
            "\t- **Relecture** : lot\n\n"
            "## Journal d'exécution\n"
            "Se remplit à l'implémentation.\n"
            "### Ouverture\n"
            "- **Date** : 2026-10-14. **Pilote** : Sonnet 5.5, medium.\n"
            "### Étape 1 — Les dépôts suivis\n"
            "- **Fait** : `config/docs-veille.json` créé.\n"
            "- **Preuve** (rejouée par le pilote) : rouge `845c2b1`, vert `a97b3a2` → 24 passés.\n"
            "- **Commit** : `845c2b1` (rouge), `a97b3a2` (vert). **Modèle** : `a674232212f02b3c1` → `claude-haiku-5-5`.\n"
            "- **Découvertes** : (a) découverte — trouvable au plan.\n"
            "- **Verdict** : verified\n"
            "### Étape D1 — Les descriptions du job\n"
            "- **Preuve** (rejouée par le pilote) : `grep -c 'Recos' cron/docs-veille.md` → 3.\n"
            "- **Commits** : `1a0bd2d`.\n"
            "- **Découvertes** : aucune.\n"
            "- **Verdict** : verified — rejoué sur le commit vert.\n"
            "### État final\n"
            "- **Verdict** : verified\n\n"
            "## Commentaires repris\n\nAucun pour l'instant.\n"
        )
        p = self.ecrire("p.md", page)
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 0, sortie)
        self.assertIn("avant : 2 étape(s)", sortie)
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("toutes verified", sortie)


def au_format_connecteur(texte):
    """La même page telle que la rend ``notion-fetch`` du connecteur Notion de l'app :
    le gras en ``<b>…</b>`` et le code en ``<code>…</code>``, là où
    ``composio execute NOTION_GET_PAGE_MARKDOWN`` rend ``**…**`` et des accents graves."""
    texte = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", texte)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", texte)


class FormatDuConnecteur(_Dossier):
    # Constaté le 2026-11-12 sur un plan micro-trading : un miroir pris par
    # ``notion-fetch`` faisait répondre « pas de preuve de fin » pour chaque étape
    # (code 1), alors que le miroir ``composio`` de la même page passait.
    def test_page_conforme_au_format_du_connecteur_passe_les_deux_portes(self):
        p = self.ecrire("p.md", au_format_connecteur(page_ok()))
        self.assertIn("<b>Preuve de fin</b>", p.read_text(encoding="utf-8"))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 0, sortie)
        self.assertIn("avant : 3 étape(s)", sortie)
        code, sortie, _ = jouer(p, "--apres")
        self.assertEqual(code, 0, sortie)
        self.assertIn("apres : 3 étape(s), toutes verified", sortie)

    def test_ligne_reelle_du_miroir_fetch_est_lue(self):
        # Recopiée du miroir du 2026-10-28 (plan « sorties forcées », micro-trading).
        ligne = ("- <b>Preuve de fin</b> : <code>.venv/bin/python -m pytest -m unit -q "
                 "tests/test_banc_signaux.py</code>, suite complète verte.")
        p = self.ecrire("p.md", ENTETE + chapitre(etape("2", ligne)))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 0, sortie)

    def test_critere_de_succes_d_une_etape_C_au_format_du_connecteur(self):
        p = self.ecrire("p.md", ENTETE + chapitre(etape(
            "C1", "- <b>Critère de succès</b> : <code>hermes cron list</code> montre un succès")))
        code, sortie, _ = jouer(p, "--avant")
        self.assertEqual(code, 0, sortie)

    def test_coquille_au_format_du_connecteur_reste_refusee(self):
        for coquille in ("—", "<code>—</code>", "aucune"):
            with self.subTest(coquille=coquille):
                p = self.ecrire("p.md", ENTETE + chapitre(
                    etape("4", f"- <b>Preuve de fin</b> : {coquille}")))
                code, sortie, _ = jouer(p, "--avant")
                self.assertEqual(code, 1, sortie)
                self.assertIn("Étape 4 : pas de preuve de fin", sortie)

    def test_entree_de_journal_sans_preuve_au_format_du_connecteur_est_refusee(self):
        texte = au_format_connecteur(ENTETE + chapitre_ok("1") + journal(
            entree("1", sans=("Preuve",))))
        code, sortie, _ = jouer(self.ecrire("p.md", texte), "--apres")
        self.assertEqual(code, 1, sortie)
        self.assertIn("Étape 1 : pas de Preuve", sortie)


if __name__ == "__main__":
    unittest.main()
