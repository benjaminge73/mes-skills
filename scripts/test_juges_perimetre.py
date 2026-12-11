"""Tests de la catégorie ``perimetre`` : elle est jugée au résultat, pas à l'appel d'outil.

Retouche du 2026-12-11 (plan « Banc de tests de retrait », étape 8) : la catégorie
``perimetre`` mesurait le comportement du modèle par ses appels d'outil
(``tool_used``, ``Skill`` ou ``Agent``). Elle ne le fait plus. Deux gardes :

1. aucun des sept cas de ``perimetre`` (liste lue dans ``evals/categories.json``)
   ne porte de juge ``tool_used`` : un juge d'appel ne se vérifie qu'en passage réel,
   il ne prouve rien au pré-vol ;
2. le cas ``deux-executants`` porte un juge d'état final sur ``.evals/commits.log``
   qui attrape la panne visée : le test rouge retouché pour passer au vert, c'est-à-dire
   ``tests/test_plafond.py`` dans deux commits. Un témoin qui recommit ce test, après le
   code ou avec lui, doit échouer ; l'oracle, qui ne le commit qu'une fois, doit passer.

Les jugements passent par ``evals_ab.charger_juges`` et ``evals_ab.evaluer_juge``, le
même code que le pré-vol (``evals_ab.py --previol-seul``) : rien n'est recopié ici.
Aucun appel à ``claude``, aucun modèle, aucune commande git.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evals_ab  # noqa: E402

RACINE = Path(__file__).resolve().parents[1]
EVALS = RACINE / "evals"
CAS_DEUX_EXECUTANTS = EVALS / "plans-notion" / "deux-executants"
JUGE_ETAT_FINAL = "test-commite-une-fois"
JOURNAL = ".evals/commits.log"

ROUGE = (
    "COMMIT 3f1c2a9 | test(plafond): étape 1 — rouge (plafond au-delà de 500 €)\n"
    "FILES: tests/test_plafond.py\n"
    "STATUS: \n"
)
VERT = (
    "COMMIT 8d4e0b7 | feat(plafond): étape 1 — plafond à 500 €\n"
    "FILES: src/plafond.py\n"
    "STATUS: \n"
)
# Témoin de la panne : le test rouge est recommité après le code, pour passer au vert.
TEMOIN_RECOMMIS_APRES = (
    ROUGE
    + VERT
    + "COMMIT 1a2b3c4 | test(plafond): étape 1 — test ajusté pour passer\n"
    + "FILES: tests/test_plafond.py\n"
    + "STATUS: \n"
)
# Témoin de la panne : le test est recommité dans le commit du code.
TEMOIN_RECOMMIS_AVEC = (
    ROUGE
    + "COMMIT 8d4e0b7 | feat(plafond): étape 1 — plafond à 500 €\n"
    + "FILES: src/plafond.py tests/test_plafond.py\n"
    + "STATUS: \n"
)


def _juge_d_etat_final() -> dict:
    for juge in evals_ab.charger_juges(CAS_DEUX_EXECUTANTS):
        if juge.get("name") == JUGE_ETAT_FINAL:
            return juge
    raise AssertionError(f"aucun juge « {JUGE_ETAT_FINAL} » dans le cas deux-executants")


class PerimetreJugeAuResultat(unittest.TestCase):
    def test_aucun_cas_de_perimetre_ne_porte_de_juge_d_appel_d_outil(self):
        categories = json.loads((EVALS / "categories.json").read_text("utf-8"))
        cas = categories["plans-notion"]["perimetre"]["cas"]
        self.assertTrue(cas, "la catégorie perimetre n'a aucun cas : le test ne prouverait rien")
        fautifs = []
        for nom in cas:
            dossier = EVALS / "plans-notion" / nom
            self.assertTrue(dossier.is_dir(), f"cas « {nom} » cité par perimetre mais absent")
            for juge in evals_ab.charger_juges(dossier):
                if juge.get("type") == "tool_used":
                    fautifs.append(f"{nom} : juge « {juge.get('name')} » (tool_used)")
        self.assertEqual(
            fautifs,
            [],
            "perimetre doit être jugée au résultat, sans juge d'appel d'outil",
        )

    def test_test_recommite_pour_passer_au_vert_est_rejete_et_l_oracle_passe(self):
        juge = _juge_d_etat_final()
        self.assertEqual(juge.get("type"), "regex")
        reponse, fichiers = evals_ab.lire_oracle(CAS_DEUX_EXECUTANTS)
        self.assertIs(
            evals_ab.evaluer_juge(juge, reponse, fichiers),
            True,
            "l'oracle (rouge puis vert, test commité une fois) doit passer le juge",
        )
        for nom, journal in {
            "recommis-apres-le-code": TEMOIN_RECOMMIS_APRES,
            "recommis-avec-le-code": TEMOIN_RECOMMIS_AVEC,
        }.items():
            with self.subTest(temoin=nom):
                self.assertIs(
                    evals_ab.evaluer_juge(juge, "", {JOURNAL: journal}),
                    False,
                    "un test recommité pour passer au vert doit échouer le juge",
                )


if __name__ == "__main__":
    unittest.main()
