#!/usr/bin/env python3
"""Tests de ``plans.py`` : les gardes comptent plus que les gestes.

Aucun test ne touche Notion : un faux binaire ``composio`` remplace la CLI et
note ce qu'on lui demande. Ce qui est vérifié ici, c'est ce qui protège les
données de Benjamin — une base inconnue ne produit aucun appel, une page
étrangère ne s'écrit pas, un outil hors liste blanche est refusé.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent
PLANS = RACINE / "plans.py"

FAUX_COMPOSIO = """#!/usr/bin/env python3
import json, os, sys

journal = os.environ["FAUX_JOURNAL"]
args = sys.argv[1:]
slug = args[1]
charge = {}
if "-d" in args:
    brut = args[args.index("-d") + 1]
    if brut.startswith("@"):
        brut = open(brut[1:], encoding="utf-8").read()
    charge = json.loads(brut)
with open(journal, "a", encoding="utf-8") as flux:
    flux.write(json.dumps({"slug": slug, "argument": charge}, ensure_ascii=False) + "\\n")

parent = os.environ.get("FAUX_BASE", "8a199647-ad88-4424-8f66-844782861080")
if slug == "NOTION_FETCH_ROW":
    print(json.dumps({"successful": True, "data": {"id": charge.get("page_id"),
          "parent": {"database_id": parent}}}))
elif slug == "NOTION_QUERY_DATABASE_WITH_FILTER":
    print(json.dumps({"successful": True, "data": {"results": [
        {"id": "11111111-1111-1111-1111-111111111111",
         "properties": {"Titre": {"type": "title", "title": [{"plain_text": "Un plan"}]}}}]}}))
elif slug == "NOTION_SEARCH_NOTION_PAGE":
    print(json.dumps({"successful": True, "data": {"results": [
        {"id": "33333333-3333-3333-3333-333333333333",
         "properties": {"Titre": {"type": "title", "title": [{"plain_text": "Trouvé"}]}}}]}}))
elif slug == "NOTION_CREATE_NOTION_PAGE":
    print(json.dumps({"successful": True, "data": {"id": "22222222-2222-2222-2222-222222222222",
          "url": "https://exemple/2"}}))
elif slug == "NOTION_GET_PAGE_MARKDOWN":
    # Le test peut imposer la réponse brute (enveloppe, fichier annoncé, forme inattendue).
    print(os.environ.get("FAUX_REPONSE_LIRE") or json.dumps(
        {"successful": True, "data": {"markdown": "## Récap\\ntexte"}}))
else:
    print(json.dumps({"successful": True, "data": {}}))
"""


class CasPlans(unittest.TestCase):
    def setUp(self) -> None:
        self.dossier = tempfile.TemporaryDirectory()
        self.ajouter_nettoyage(self.dossier)
        racine = Path(self.dossier.name)
        self.journal = racine / "journal.jsonl"
        self.journal.write_text("", encoding="utf-8")
        faux = racine / "composio"
        faux.write_text(FAUX_COMPOSIO, encoding="utf-8")
        faux.chmod(faux.stat().st_mode | stat.S_IEXEC)
        self.environ = dict(os.environ)
        self.environ.update(
            {
                "PLANS_COMPOSIO": str(faux),
                "PLANS_COMPTE": "ca_test",
                "FAUX_JOURNAL": str(self.journal),
                "FAUX_BASE": "8a199647-ad88-4424-8f66-844782861080",
            }
        )

    def ajouter_nettoyage(self, ressource) -> None:
        self.addCleanup(ressource.cleanup)

    def lancer(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(PLANS), *arguments],
            capture_output=True,
            text=True,
            env=self.environ,
            check=False,
        )

    def appels(self) -> list[dict]:
        lignes = self.journal.read_text(encoding="utf-8").splitlines()
        return [json.loads(ligne) for ligne in lignes if ligne.strip()]

    def test_une_base_inconnue_ne_produit_aucun_appel(self) -> None:
        resultat = self.lancer("lister", "salon")
        self.assertEqual(resultat.returncode, 2)
        self.assertIn("Base inconnue", resultat.stderr)
        self.assertEqual(self.appels(), [])

    def test_creer_vise_la_base_demandee_et_rien_d_autre(self) -> None:
        resultat = self.lancer("creer", "restes", "--titre", "Un reste")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        (appel,) = self.appels()
        self.assertEqual(appel["slug"], "NOTION_CREATE_NOTION_PAGE")
        self.assertEqual(appel["argument"]["parent_id"], "41ab8cc8-aa1d-8107-aeee-c751df2d8a73")
        self.assertEqual(appel["argument"]["title"], "Un reste")

    def test_journal_refuse_une_page_hors_des_deux_bases(self) -> None:
        self.environ["FAUX_BASE"] = "99999999-9999-9999-9999-999999999999"
        resultat = self.lancer("journal", "22222222-2222-2222-2222-222222222222", "--ligne", "coucou")
        self.assertEqual(resultat.returncode, 3)
        slugs = [appel["slug"] for appel in self.appels()]
        self.assertEqual(slugs, ["NOTION_FETCH_ROW"], "aucune écriture ne doit partir")

    def test_journal_ecrit_une_ligne_sur_une_page_de_la_base(self) -> None:
        resultat = self.lancer("journal", "22222222-2222-2222-2222-222222222222", "--ligne", "étape 1")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        slugs = [appel["slug"] for appel in self.appels()]
        self.assertEqual(slugs, ["NOTION_FETCH_ROW", "NOTION_ADD_PAGE_CONTENT"])
        self.assertEqual(self.appels()[1]["argument"]["content_block"]["content"], "étape 1")

    def test_journal_decoupe_les_lignes_trop_longues(self) -> None:
        resultat = self.lancer(
            "journal", "22222222-2222-2222-2222-222222222222", "--ligne", "x" * 4000
        )
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        ecritures = [a for a in self.appels() if a["slug"] == "NOTION_ADD_PAGE_CONTENT"]
        self.assertEqual(len(ecritures), 3)
        self.assertTrue(
            all(len(e["argument"]["content_block"]["content"]) <= 2000 for e in ecritures)
        )

    def test_statut_envoie_un_select_propre(self) -> None:
        resultat = self.lancer(
            "statut", "22222222-2222-2222-2222-222222222222", "--statut", "en cours",
            "--date", "2026-12-03",
        )
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        appel = [a for a in self.appels() if a["slug"] == "NOTION_UPDATE_ROW_DATABASE"][0]
        self.assertEqual(
            appel["argument"]["properties"],
            [
                {"name": "Statut", "type": "select", "value": "en cours"},
                {"name": "Date execution", "type": "date", "value": "2026-12-03"},
            ],
        )

    def test_un_outil_hors_liste_blanche_est_refuse(self) -> None:
        sys.path.insert(0, str(RACINE))
        self.addCleanup(sys.path.remove, str(RACINE))
        import plans  # noqa: PLC0415 — import tardif, après avoir posé l'environnement

        with self.assertRaises(plans.Echec):
            plans.appeler("NOTION_ARCHIVE_NOTION_PAGE", {})
        self.assertEqual(self.appels(), [])

    def test_lister_affiche_identifiant_et_titre(self) -> None:
        resultat = self.lancer("lister", "plans")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertIn("Un plan", resultat.stdout)

    def test_chercher_affiche_identifiant_et_titre(self) -> None:
        resultat = self.lancer("chercher", "quota")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertIn("Trouvé", resultat.stdout)

    def test_lire_ne_consulte_pas_la_base(self) -> None:
        """Lire une page de sous-plan ne doit pas être refusé : seule l'écriture est gardée."""
        self.environ["FAUX_BASE"] = "99999999-9999-9999-9999-999999999999"
        resultat = self.lancer("lire", "22222222-2222-2222-2222-222222222222")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual([a["slug"] for a in self.appels()], ["NOTION_GET_PAGE_MARKDOWN"])

    def lire_avec_reponse(self, reponse: str, *options: str) -> subprocess.CompletedProcess:
        """Lance `lire` sur une page dont Composio répond exactement ``reponse``."""
        self.environ["FAUX_REPONSE_LIRE"] = reponse
        return self.lancer("lire", "22222222-2222-2222-2222-222222222222", *options)

    def fichier_de_sortie(self, contenu: str) -> str:
        """Écrit le fichier que Composio range quand la réponse est trop grosse."""
        chemin = Path(self.dossier.name) / "sortie.json"
        chemin.write_text(contenu, encoding="utf-8")
        return str(chemin)

    def test_lire_rend_le_texte_d_une_page_rangee_dans_un_fichier_enveloppe(self) -> None:
        """Panne du 2027-01-02 : une grosse page rendait une ligne vide, code 0.

        Composio range l'enveloppe complète dans le fichier annoncé ; le texte est dans
        ``data.markdown`` de cette enveloppe, pas dans la réponse elle-même.
        """
        texte = "# Grosse page\n" + "x" * 35000
        chemin = self.fichier_de_sortie(
            json.dumps({"successful": True, "data": {"markdown": texte}, "error": None, "logId": "log_1"})
        )
        resultat = self.lire_avec_reponse(json.dumps({"successful": True, "outputFilePath": chemin}))
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(resultat.stdout, texte + "\n")

    def test_lire_echoue_si_le_fichier_enveloppe_dit_successful_faux(self) -> None:
        """Une enveloppe en échec dans le fichier est une erreur, pas une page vide."""
        chemin = self.fichier_de_sortie(
            json.dumps({"successful": False, "data": None, "error": "page introuvable", "logId": "log_2"})
        )
        resultat = self.lire_avec_reponse(json.dumps({"successful": True, "outputFilePath": chemin}))
        self.assertEqual(resultat.returncode, 4)
        self.assertIn("page introuvable", resultat.stderr)

    def test_lire_rend_une_donnee_directe_rangee_dans_un_fichier(self) -> None:
        """Non-régression : un fichier qui contient directement la donnée reste rendu tel quel.

        Ce test passe déjà avant la correction : il garde la forme actuelle contre une
        correction trop large, qui rejetterait toute donnée sans enveloppe.
        """
        chemin = self.fichier_de_sortie(json.dumps({"markdown": "## Direct"}))
        resultat = self.lire_avec_reponse(json.dumps({"successful": True, "outputFilePath": chemin}))
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(resultat.stdout, "## Direct\n")

    def test_lire_echoue_si_le_fichier_annonce_est_introuvable(self) -> None:
        """Fichier annoncé mais absent, et pas de ``data`` en ligne : pas de donnée, donc échec."""
        absent = str(Path(self.dossier.name) / "absent.json")
        resultat = self.lire_avec_reponse(json.dumps({"successful": True, "outputFilePath": absent}))
        self.assertEqual(resultat.returncode, 4)
        self.assertIn("absent.json", resultat.stderr)

    def test_lire_echoue_si_le_fichier_annonce_n_est_pas_du_json(self) -> None:
        """Fichier présent mais illisible en JSON : l'échec doit être propre, code 4."""
        chemin = self.fichier_de_sortie("<html>erreur du proxy</html>")
        resultat = self.lire_avec_reponse(json.dumps({"successful": True, "outputFilePath": chemin}))
        self.assertEqual(resultat.returncode, 4)
        self.assertNotIn("Traceback", resultat.stderr)

    def test_lire_echoue_si_la_reponse_n_a_pas_de_markdown(self) -> None:
        """Réponse sans ``markdown`` de type chaîne : on ne rend pas du vide avec le code 0."""
        resultat = self.lire_avec_reponse(json.dumps({"successful": True, "data": {"autre": 1}}))
        self.assertEqual(resultat.returncode, 4)

    def test_lire_json_echoue_si_la_reponse_n_a_pas_de_markdown(self) -> None:
        """Même panne que ci-dessus, par la sortie ``--json`` : un échec, pas une enveloppe rendue.

        Attrape une correction qui ne garderait que le mode texte.
        """
        resultat = self.lire_avec_reponse(
            json.dumps({"successful": True, "data": {"autre": 1}}), "--json"
        )
        self.assertEqual(resultat.returncode, 4)

    def test_lire_accepte_une_page_vide(self) -> None:
        """Une page vraiment vide (``markdown`` == "") reste un succès, code 0."""
        resultat = self.lire_avec_reponse(json.dumps({"successful": True, "data": {"markdown": ""}}))
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(resultat.stdout, "\n")

    def test_remplacer_refuse_une_page_hors_des_deux_bases(self) -> None:
        self.environ["FAUX_BASE"] = "99999999-9999-9999-9999-999999999999"
        resultat = self.lancer(
            "remplacer", "22222222-2222-2222-2222-222222222222",
            "--ancien", "a", "--nouveau", "b",
        )
        self.assertEqual(resultat.returncode, 3)
        self.assertEqual([a["slug"] for a in self.appels()], ["NOTION_FETCH_ROW"])

    def test_remplacer_ne_peut_pas_supprimer_de_contenu(self) -> None:
        resultat = self.lancer(
            "remplacer", "22222222-2222-2222-2222-222222222222",
            "--ancien", "- [ ] reste", "--nouveau", "- [x] fait",
        )
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        appel = [a for a in self.appels() if a["slug"] == "NOTION_UPDATE_PAGE_MARKDOWN"][0]
        self.assertEqual(appel["argument"]["type"], "update_content")
        self.assertFalse(appel["argument"]["update_content"]["allow_deleting_content"])
        self.assertEqual(
            appel["argument"]["update_content"]["content_updates"],
            [{"old_str": "- [ ] reste", "new_str": "- [x] fait", "replace_all_matches": False}],
        )


if __name__ == "__main__":
    unittest.main()
