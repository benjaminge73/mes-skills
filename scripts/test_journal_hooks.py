"""Tests du journal des hooks : ``plugins/plans-notion/skills/_partage/scripts/journal-hooks.py``.

Deux usages, deux familles de tests :

* ``journaliser()``, appelé par les hooks pendant la session : ajoute une ligne
  JSONL au fichier du mois, crée le dossier, et rien d'autre. Il ne lève jamais,
  n'écrit ni sur stdout ni sur stderr, et ne purge rien (une purge ralentirait
  un hook bloquant).
* ``bilan --jours N``, lancé à la main : compte par hook et par décision, nomme
  les hooks déclarés dans ``hooks/hooks.json`` sans aucune ligne sur la période,
  efface les mois vieux de plus de six mois, et tolère une ligne illisible. C'est
  la seule purge.

Les attendus viennent du contrat du plan (interfaces, pannes nommées), pas du
code. Aucun test ne lit le vrai ``~/.local/state`` : chaque cas pose
``PLANS_NOTION_JOURNAL_DIR`` et ``XDG_STATE_HOME`` dans un dossier jetable.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
PLUGIN = RACINE / "plugins" / "plans-notion"
SCRIPT = PLUGIN / "skills" / "_partage" / "scripts" / "journal-hooks.py"
HOOKS_JSON = PLUGIN / "hooks" / "hooks.json"
VARIABLE = "PLANS_NOTION_JOURNAL_DIR"
# Hook déclaré qui n'écrit jamais au journal par choix (il ne décide rien) : le bilan ne le range pas
# parmi les hooks « sans ligne », sinon la règle de retrait le donnerait pour candidat au retrait.
MUET_PAR_CHOIX = "reindexer_graphe"
# Ligne de pilotage pour le test de sortie : le module est chargé comme les hooks le font.
PILOTE = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("journal_hooks", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.journaliser("refuser_no_verify", "PreToolUse", "refus", "commit --no-verify", {"session_id": "s1"})
module.journaliser("refuser_no_verify", "PreToolUse", "refus", "commit --no-verify", "pas un dict")
"""


def charger_module():
    """Charge le module par son chemin, comme ``refuser_no_verify.py`` charge ses voisins (le tiret interdit l'import direct)."""
    spec = importlib.util.spec_from_file_location("journal_hooks", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mois_du(decalage: int) -> str:
    """``AAAA-MM`` du mois UTC courant, décalé de ``decalage`` mois (négatif : le passé)."""
    aujourd_hui = datetime.now(timezone.utc).date()
    index = aujourd_hui.year * 12 + (aujourd_hui.month - 1) + decalage
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def enregistrement(hook: str, decision: str, quand: datetime | None = None) -> str:
    """Une ligne telle que le journal l'écrit, datée ``quand`` (maintenant par défaut)."""
    quand = quand or datetime.now(timezone.utc)
    return json.dumps({
        "date": quand.isoformat(timespec="seconds"),
        "hook": hook,
        "evenement": "PreToolUse",
        "decision": decision,
        "session": "s1",
        "agent": None,
        "motif": "motif de test",
    }, ensure_ascii=False)


def ecrire_lignes(dossier: Path, mois: str, lignes: list[str]) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"{mois}.jsonl"
    with fichier.open("a", encoding="utf-8") as sortie:
        for ligne in lignes:
            sortie.write(ligne + "\n")
    return fichier


def lancer_bilan(dossier: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, VARIABLE: str(dossier)}
    return subprocess.run([sys.executable, str(SCRIPT), "bilan", *args], env=env,
                          capture_output=True, text=True, timeout=30,
                          stdin=subprocess.DEVNULL)


def hooks_declares() -> set[str]:
    """Noms des scripts de ``hooks.json`` (sans extension), lus sur les champs ``command`` seulement."""
    donnees = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
    commandes: list[str] = []

    def parcourir(noeud):
        if isinstance(noeud, dict):
            for cle, valeur in noeud.items():
                if cle == "command" and isinstance(valeur, str):
                    commandes.append(valeur)
                else:
                    parcourir(valeur)
        elif isinstance(noeud, list):
            for valeur in noeud:
                parcourir(valeur)

    parcourir(donnees)
    return {m.group(1) for c in commandes for m in re.finditer(r"hooks/([A-Za-z0-9_]+)\.py", c)}


def ligne_du_hook(sortie: str, hook: str) -> list[str] | None:
    """Les colonnes de la ligne du tableau qui commence par ``hook``, ou None."""
    for ligne in sortie.splitlines():
        morceaux = ligne.split()
        if morceaux[:1] == [hook]:
            return morceaux
    return None


class CasJournal(unittest.TestCase):
    """Chaque cas a son dossier jetable ; l'environnement est rendu tel quel à la fin."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dossier = Path(self.tmp.name) / "journal"
        self._env = dict(os.environ)
        os.environ[VARIABLE] = str(self.dossier)
        os.environ["XDG_STATE_HOME"] = str(Path(self.tmp.name) / "etat")
        self.module = charger_module()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self.tmp.cleanup()

    def lire_lignes(self, mois: str) -> list[dict]:
        fichier = self.dossier / f"{mois}.jsonl"
        return [json.loads(ligne) for ligne in fichier.read_text(encoding="utf-8").splitlines()]


class JournaliserEcrit(CasJournal):
    def test_ligne_au_chemin_du_mois_dossier_cree(self):
        # Panne : la ligne part ailleurs que dans AAAA-MM.jsonl, ou le dossier imbriqué n'est pas créé.
        self.module.journaliser("refuser_no_verify", "PreToolUse", "refus",
                                "git commit --no-verify", {"session_id": "s1", "agent_id": "a1"})
        fichier = self.dossier / f"{mois_du(0)}.jsonl"
        self.assertTrue(fichier.is_file(), f"aucun fichier {fichier}")
        lignes = self.lire_lignes(mois_du(0))
        self.assertEqual(len(lignes), 1)
        rec = lignes[0]
        self.assertEqual(set(rec), {"date", "hook", "evenement", "decision", "session", "agent", "motif"})
        self.assertEqual(rec["hook"], "refuser_no_verify")
        self.assertEqual(rec["evenement"], "PreToolUse")
        self.assertEqual(rec["decision"], "refus")
        self.assertEqual(rec["session"], "s1")
        self.assertEqual(rec["agent"], "a1")
        self.assertEqual(rec["motif"], "git commit --no-verify")
        date = datetime.fromisoformat(rec["date"])
        self.assertIsNotNone(date.utcoffset(), "la date doit porter son fuseau")
        self.assertEqual(date.utcoffset(), timedelta(0), "la date doit être en UTC")
        self.assertEqual(date.strftime("%Y-%m"), mois_du(0))

    def test_defaut_xdg_sans_variable(self):
        # Panne : le chemin par défaut ne suit pas XDG_STATE_HOME (plans-notion/journal-hooks/).
        # Attrape aussi un chemin par défaut écrit en dur hors de l'état utilisateur.
        del os.environ[VARIABLE]
        self.module.journaliser("rappeler_revue", "Stop", "rappel", "m", {})
        attendu = Path(self.tmp.name) / "etat" / "plans-notion" / "journal-hooks" / f"{mois_du(0)}.jsonl"
        self.assertTrue(attendu.is_file(), f"aucun fichier à {attendu}")


class JournaliserNeLeveJamais(CasJournal):
    def test_dossier_inutilisable_ne_leve_pas(self):
        # Panne : journaliser lève quand le dossier ne peut pas être créé ni écrit.
        # On met un fichier à la place du dossier : mkdir échoue quel que soit l'utilisateur (root compris).
        bloquant = Path(self.tmp.name) / "pas-un-dossier"
        bloquant.write_text("x", encoding="utf-8")
        os.environ[VARIABLE] = str(bloquant / "journal")
        try:
            self.module.journaliser("refuser_no_verify", "PreToolUse", "refus", "m", {"session_id": "s1"})
        except Exception as erreur:  # le test échoue avec le message de l'exception
            self.fail(f"journaliser a levé {type(erreur).__name__} : {erreur}")

    def test_entree_non_dict_ne_leve_pas(self):
        # Attrape : entree.get() appelé sur une entrée qui n'est pas un dict (texte, liste, nul).
        # La ligne reste écrite, avec session et agent à null.
        for entree in ("texte", None, ["a"], 42):
            with self.subTest(entree=entree):
                self.module.journaliser("refuser_no_verify", "PreToolUse", "refus", "m", entree)
                rec = self.lire_lignes(mois_du(0))[-1]
                self.assertEqual(rec["hook"], "refuser_no_verify")
                self.assertIsNone(rec["session"])
                self.assertIsNone(rec["agent"])

    def test_motif_coupe_a_200_caracteres(self):
        # Attrape : un motif long qui sort en entier dans le journal (fichier qui grossit, texte de commande
        # recopié). Ce n'est pas une panne nommée du plan ; le cas figure dans les interfaces.
        self.module.journaliser("refuser_no_verify", "PreToolUse", "refus", "a" * 500, {})
        motif = self.lire_lignes(mois_du(0))[-1]["motif"]
        self.assertEqual(motif, "a" * 200)


class JournaliserSansSortie(CasJournal):
    def test_stdout_et_stderr_vides(self):
        # Panne : un print de débogage ou un message d'erreur sur stdout/stderr, que le hook renverrait à Claude Code.
        # Joué en sous-processus pour voir les deux flux au niveau du descripteur, cas normal et cas inutilisable.
        bloquant = Path(self.tmp.name) / "pas-un-dossier"
        bloquant.write_text("x", encoding="utf-8")
        for dossier in (self.dossier, bloquant / "journal"):
            with self.subTest(dossier=str(dossier)):
                env = {**os.environ, VARIABLE: str(dossier)}
                resultat = subprocess.run([sys.executable, "-c", PILOTE, str(SCRIPT)], env=env,
                                          capture_output=True, text=True, timeout=30,
                                          stdin=subprocess.DEVNULL)
                self.assertEqual(resultat.returncode, 0, resultat.stderr)
                self.assertEqual(resultat.stdout, "")
                self.assertEqual(resultat.stderr, "")


class JournaliserNePurgePas(CasJournal):
    def test_mois_vieux_non_efface(self):
        # Panne : une purge déplacée dans journaliser (elle ralentirait un hook bloquant). La purge n'est faite que par bilan.
        vieux = ecrire_lignes(self.dossier, mois_du(-8), [enregistrement("refuser_no_verify", "refus")])
        contenu = vieux.read_text(encoding="utf-8")
        self.module.journaliser("refuser_no_verify", "PreToolUse", "refus", "m", {})
        self.assertTrue(vieux.is_file(), "journaliser a effacé un mois de plus de six mois")
        self.assertEqual(vieux.read_text(encoding="utf-8"), contenu)


class JournaliserDuree(CasJournal):
    def test_moins_de_50_ms_sur_six_mois_de_lignes(self):
        # Panne : journaliser relit ou compacte le dossier à chaque appel, et ralentit le hook qui l'appelle.
        for decalage in range(-5, 1):
            ecrire_lignes(self.dossier, mois_du(decalage), [enregistrement("refuser_no_verify", "refus")] * 10000)
        debut = time.perf_counter()
        self.module.journaliser("refuser_no_verify", "PreToolUse", "refus", "m", {"session_id": "s1"})
        duree = time.perf_counter() - debut
        self.assertLess(duree, 0.05, f"journaliser a pris {duree * 1000:.1f} ms sur six mois de lignes")


class BilanCompte(CasJournal):
    def test_compte_par_hook_et_par_decision(self):
        # Panne : un bilan qui range une décision dans la mauvaise colonne, ou compte mal un hook.
        # Colonnes : refus, reecriture, rappel, retenue, conservation, puis le total.
        maintenant = datetime.now(timezone.utc)
        ecrire_lignes(self.dossier, mois_du(0), [
            enregistrement("refuser_no_verify", "refus", maintenant),
            enregistrement("refuser_no_verify", "refus", maintenant),
            enregistrement("rappel_delegation", "rappel", maintenant),
            enregistrement("reindexer_graphe", "conservation", maintenant),
            enregistrement("reindexer_graphe", "reecriture", maintenant),
        ])
        resultat = lancer_bilan(self.dossier, "--jours", "7")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(ligne_du_hook(resultat.stdout, "refuser_no_verify"),
                         ["refuser_no_verify", "2", "0", "0", "0", "0", "2"], resultat.stdout)
        self.assertEqual(ligne_du_hook(resultat.stdout, "rappel_delegation"),
                         ["rappel_delegation", "0", "0", "1", "0", "0", "1"], resultat.stdout)
        self.assertEqual(ligne_du_hook(resultat.stdout, "reindexer_graphe"),
                         ["reindexer_graphe", "0", "1", "0", "0", "1", "2"], resultat.stdout)

    def test_lignes_hors_periode_non_comptees(self):
        # Attrape : une ligne plus vieille que la période comptée dans le bilan (règle de --jours).
        # Ce n'est pas une panne nommée du plan ; elle est dans le contrat de --jours.
        maintenant = datetime.now(timezone.utc)
        ecrire_lignes(self.dossier, mois_du(0), [
            enregistrement("refuser_no_verify", "refus", maintenant),
            enregistrement("refuser_no_verify", "refus", maintenant - timedelta(days=30)),
        ])
        resultat = lancer_bilan(self.dossier, "--jours", "7")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(ligne_du_hook(resultat.stdout, "refuser_no_verify"),
                         ["refuser_no_verify", "1", "0", "0", "0", "0", "1"], resultat.stdout)


class BilanNommeLesAbsents(CasJournal):
    def test_nomme_hook_declare_sans_ligne(self):
        # Panne : le bilan ne nomme pas un hook déclaré dans hooks.json qui n'a aucune ligne sur la période,
        # ou il nomme à tort un hook qui en a une.
        ecrire_lignes(self.dossier, mois_du(0), [enregistrement("refuser_no_verify", "refus")])
        declares = hooks_declares()
        absents = declares - {"refuser_no_verify", MUET_PAR_CHOIX}
        self.assertTrue(absents, "hooks.json ne déclare aucun autre hook : cas vide")
        resultat = lancer_bilan(self.dossier, "--jours", "7")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        index = resultat.stdout.lower().find("sans ligne")
        self.assertNotEqual(index, -1, f"pas de section « sans ligne » dans :\n{resultat.stdout}")
        section = resultat.stdout[index:]
        for hook in sorted(absents):
            self.assertIn(hook, section, f"{hook} déclaré sans ligne, non nommé")
        self.assertNotIn("refuser_no_verify", section, "un hook qui a des lignes est nommé comme absent")


class BilanMuetsParChoix(CasJournal):
    def test_hook_muet_par_choix_n_est_pas_dans_sans_ligne(self):
        # Panne : un hook qui n'écrit jamais au journal par choix est rangé parmi les « sans ligne »,
        # et la règle de retrait le donne pour candidat au retrait. Il est nommé sur une ligne à part.
        ecrire_lignes(self.dossier, mois_du(0), [enregistrement("refuser_no_verify", "refus")])
        self.assertIn(MUET_PAR_CHOIX, hooks_declares(), "hooks.json ne déclare pas le hook muet : cas vide")
        resultat = lancer_bilan(self.dossier, "--jours", "7")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        lignes = resultat.stdout.splitlines()
        entete = next((i for i, ligne in enumerate(lignes) if ligne.lower().startswith("sans ligne")), None)
        self.assertIsNotNone(entete, f"pas de section « sans ligne » dans :\n{resultat.stdout}")
        sans_ligne = []
        for ligne in lignes[entete + 1:]:
            if not ligne.startswith("  "):
                break
            sans_ligne.append(ligne)
        self.assertNotIn(MUET_PAR_CHOIX, "\n".join(sans_ligne),
                         f"{MUET_PAR_CHOIX} (muet par choix) rangé dans « sans ligne » :\n{resultat.stdout}")
        muets = [ligne for ligne in lignes if ligne.startswith("Muets par choix")]
        self.assertTrue(muets, f"pas de ligne « Muets par choix » dans :\n{resultat.stdout}")
        self.assertIn(MUET_PAR_CHOIX, muets[0], f"{MUET_PAR_CHOIX} absent de la ligne « Muets par choix »")


class BilanPurge(CasJournal):
    def test_efface_mois_vieux_garde_recent(self):
        # Panne : la purge ne tient pas le seuil de six mois (mois trop vieux gardé, ou récent effacé).
        # Les deux mois de bornes attrapent un seuil décalé d'un mois : six mois gardé, sept mois effacé.
        # Un seuil de quatre mois efface le mois de six mois ; un seuil de sept le garde.
        vieux = ecrire_lignes(self.dossier, mois_du(-8), [enregistrement("refuser_no_verify", "refus")])
        borne_effacee = ecrire_lignes(self.dossier, mois_du(-7), [enregistrement("refuser_no_verify", "refus")])
        borne_gardee = ecrire_lignes(self.dossier, mois_du(-6), [enregistrement("refuser_no_verify", "refus")])
        trois_mois = ecrire_lignes(self.dossier, mois_du(-3), [enregistrement("refuser_no_verify", "refus")])
        courant = ecrire_lignes(self.dossier, mois_du(0), [enregistrement("refuser_no_verify", "refus")])
        resultat = lancer_bilan(self.dossier, "--jours", "7")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertFalse(vieux.exists(), f"{vieux.name} (plus de six mois) n'a pas été effacé")
        self.assertFalse(borne_effacee.exists(), f"{borne_effacee.name} (sept mois) n'a pas été effacé")
        self.assertTrue(borne_gardee.exists(), f"{borne_gardee.name} (six mois, borne) a été effacé")
        self.assertTrue(trois_mois.exists(), f"{trois_mois.name} (trois mois) a été effacé")
        self.assertTrue(courant.exists(), f"{courant.name} (mois courant) a été effacé")


class BilanTolerant(CasJournal):
    def test_ligne_illisible_ne_fait_pas_tomber_le_bilan(self):
        # Panne : une ligne cassée (JSON invalide, non-objet, sans date) fait lever le bilan au lieu d'être sautée.
        ecrire_lignes(self.dossier, mois_du(0), [
            enregistrement("refuser_no_verify", "refus"),
            "{pas du json",
            "[1, 2]",
            json.dumps({"hook": "refuser_no_verify", "decision": "refus"}),
            json.dumps({"date": "pas une date", "hook": "refuser_no_verify", "decision": "refus"}),
        ])
        resultat = lancer_bilan(self.dossier, "--jours", "7")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(ligne_du_hook(resultat.stdout, "refuser_no_verify"),
                         ["refuser_no_verify", "1", "0", "0", "0", "0", "1"], resultat.stdout)


if __name__ == "__main__":
    unittest.main()
