#!/usr/bin/env python3
"""Gardes du workflow de la campagne cascade (.github/workflows/cascade.yml).

La campagne est payante : ces tests tiennent les pannes qui la rendraient dépensière, sans
confirmation, ou fausse. Ils lisent les clés du YAML (déclencheurs, permissions, jetons, chaînage
des jobs) et exécutent les pas qui décident de la dépense : le calcul de budget par bras, le pas
« État » (états des bras, mesure de remplacement), le détecteur de quota du juge, et les `if` des
jobs et des pas, évalués sur le sous-ensemble de syntaxe que le workflow emploie.

Lancer, depuis la racine du dépôt : python3 -m unittest scripts.test_cascade
"""
from __future__ import annotations

import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parents[1]
WORKFLOW = RACINE / ".github" / "workflows" / "cascade.yml"
CI_LOCALE = RACINE / "scripts" / "ci_locale.sh"
PREPARATEUR = RACINE / "evals" / "outillage" / "preparer-runner.sh"
# Ce que juger.py lit dans le dossier de chaque bras (lire_mesure : mesure.json, diff.patch, commits.txt).
# Un juge qui lirait un fichier de plus exige de l'ajouter ici ET au téléversement du workflow.
FICHIERS_LUS_PAR_LE_JUGE = ("mesure.json", "diff.patch", "commits.txt")
PLANS =("ombre-sonnet-semaine", "optimiser-enquete-checklist", "traiter-passif-restes")
BRAS = ("cascade", "seul")
ACTEURS = ("benjaminge73", "hal-vps-benjaminge73[bot]")
SIX_HEURES_EN_MINUTES = 360
SECRET = "secrets.CLAUDE_CODE_OAUTH_TOKEN"
JOBS_DE_BRAS = tuple(f"rejeu-{i}" for i in range(1, 7))
JOBS_PAYANTS = JOBS_DE_BRAS + ("juge",)


def _doc() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _pas_de_secret(texte: str) -> bool:
    return "secrets." not in texte


def _pas(nom_job: str, *, ident: str | None = None, prefixe: str | None = None) -> dict:
    """Le pas d'un job, repéré par son id ou par le début de son nom."""
    for pas in _doc()["jobs"][nom_job]["steps"]:
        if ident is not None and pas.get("id") == ident:
            return pas
        if prefixe is not None and pas.get("name", "").startswith(prefixe):
            return pas
    raise AssertionError(f"« {nom_job} » n'a pas de pas {ident or prefixe!r}")


def _numero(nom_job: str) -> int:
    return int(nom_job.split("-")[1])


def _plan_et_bras(nom_job: str) -> tuple[str, str]:
    """Le plan et le bras qu'un job rejoue, lus dans son appel à rejouer.py."""
    run = _pas(nom_job, ident="rejeu")["run"]
    return (re.search(r"--plan\s+evals/cascade/plans/(\S+)", run).group(1),
            re.search(r"--bras\s+(\w+)", run).group(1))


def _script_python(run: str) -> str:
    """Le corps du script Python en here-doc (<<'PY') d'un pas."""
    morceau = re.search(r"<<'PY'\n(.*?)\nPY", run, re.S)
    if morceau is None:
        raise AssertionError("pas de script Python en here-doc")
    return morceau.group(1) + "\n"


_JETON_SI = re.compile(
    r"!cancelled\(\)|always\(\)|success\(\)"
    r"|needs\.([\w-]+)\.result|steps\.([\w-]+)\.outputs\.([\w-]+)"
    r"|&&|\|\||!(?!=)")


def _condition(expression: str, *, annulee: bool = False, resultats: dict | None = None,
               sorties: dict | None = None) -> bool:
    """Évalue un `if:` du workflow sur le sous-ensemble de syntaxe qu'il emploie.

    `!cancelled()` vaut « pas d'annulation » ; `always()` et `success()` valent vrai (on ne
    simule pas d'échec ici) ; `needs.<job>.result` se lit dans `resultats`, et
    `steps.<id>.outputs.<clé>` dans `sorties`. Une entrée absente lève KeyError : le test a
    oublié de la fournir.
    """
    def remplace(m: re.Match) -> str:
        texte = m.group(0)
        if texte == "!cancelled()":
            return "(not ANNULEE)"
        if texte in ("always()", "success()"):
            return "True"
        if m.group(1):
            return f"R[{m.group(1)!r}]"
        if m.group(2):
            return f"S[{m.group(2)!r}][{m.group(3)!r}]"
        return {"&&": " and ", "||": " or ", "!": " not "}[texte]

    python = _JETON_SI.sub(remplace, expression)
    return bool(eval(python, {"__builtins__": {}},
                     {"ANNULEE": annulee, "R": resultats or {}, "S": sorties or {}}))


def _budget_du_bras(nom_job: str) -> str:
    return _script_python(_pas(nom_job, ident="budget")["run"])


def _calcul_de_budget(script: str, campagne: Path, total: str) -> dict:
    """Joue le calcul de budget d'un bras ; rend ses sorties « clé=valeur »."""
    env_doc = _doc()["env"]
    env = {"RESERVE_JUGE": str(env_doc["RESERVE_JUGE"]), "PLAFOND_PAR_BRAS": str(env_doc["PLAFOND_PAR_BRAS"])}
    with tempfile.TemporaryDirectory() as tmp:
        chemin = Path(tmp) / "budget.py"
        chemin.write_text(script, encoding="utf-8")
        r = subprocess.run([sys.executable, str(chemin), str(campagne), total],
                           capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise AssertionError(f"le calcul de budget a planté : {r.stderr}")
    return dict(ligne.split("=", 1) for ligne in r.stdout.split())


def _campagne_de_fixture(racine: Path, mesures: list, etats: dict) -> Path:
    """Une campagne avec des mesures déjà écrites (plan PLANS[0]) et des fichiers d'état."""
    campagne = racine / "campagne"
    campagne.mkdir(parents=True, exist_ok=True)
    for i, mesure in enumerate(mesures):
        dossier = campagne / PLANS[0] / f"bras{i}"
        dossier.mkdir(parents=True)
        (dossier / "mesure.json").write_text(json.dumps(mesure), encoding="utf-8")
    for nom, valeur in etats.items():
        (campagne / nom).write_text(valeur + "\n", encoding="utf-8")
    return campagne


def _chemin_mesure(campagne: Path, nom_job: str) -> Path:
    plan, bras = _plan_et_bras(nom_job)
    return campagne / plan / bras / "mesure.json"


def _dynamique(**modifs: str) -> dict:
    """Les valeurs `${{ … }}` qu'un pas « État » reçoit d'un job bras normal (lancé, budget ok)."""
    base = {"REJEU_ARRET": "", "BUDGET_ARRET": "0", "BUDGET_OUTCOME": "success",
            "LANCE": "1", "PLAFOND": "50.00", "MESURES": "success"}
    return {**base, **modifs}


def _executer_etat(nom_job: str, racine: Path, **dynamique: str) -> subprocess.CompletedProcess:
    """Joue le pas « État » d'un job (son script bash) avec `racine` comme RUNNER_TEMP.

    Les valeurs littérales de son `env` viennent du YAML ; les `${{ … }}` viennent de `dynamique`.
    """
    pas = _pas(nom_job, prefixe="État de la campagne")
    env = {cle: (dynamique[cle] if "${{" in str(valeur) else str(valeur))
           for cle, valeur in pas.get("env", {}).items()}
    script = racine / "etat.sh"
    script.write_text(pas["run"], encoding="utf-8")
    return subprocess.run(["bash", str(script)], capture_output=True, text=True,
                          env={**os.environ, "RUNNER_TEMP": str(racine), **env})


def _etat_ecrit(nom_job: str, **dynamique: str) -> str:
    """L'état qu'écrit le pas « État » d'un job sur une campagne vierge."""
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        r = _executer_etat(nom_job, racine, **dynamique)
        if r.returncode != 0:
            raise AssertionError(f"le pas « État » de {nom_job} a planté : {r.stderr}")
        return (racine / "campagne" / f"etat-rejeu-{_numero(nom_job)}").read_text(encoding="utf-8").strip()


def _detection_du_quota(etats: dict) -> str:
    """La valeur de `quota` que rend le pas de détection du juge, pour des fichiers d'état donnés."""
    with tempfile.TemporaryDirectory() as tmp:
        racine = Path(tmp)
        campagne = racine / "campagne"
        campagne.mkdir()
        for nom, valeur in etats.items():
            (campagne / nom).write_text(valeur + "\n", encoding="utf-8")
        sortie = racine / "github-output"
        sortie.write_text("", encoding="utf-8")
        script = racine / "quota.sh"
        script.write_text(_pas("juge", ident="quota")["run"], encoding="utf-8")
        r = subprocess.run(["bash", str(script)], capture_output=True, text=True,
                           env={**os.environ, "RUNNER_TEMP": str(racine), "GITHUB_OUTPUT": str(sortie)})
        if r.returncode != 0:
            raise AssertionError(f"le pas de détection a planté : {r.stderr}")
        lignes = dict(ligne.split("=", 1) for ligne in sortie.read_text(encoding="utf-8").splitlines() if "=" in ligne)
    return lignes["quota"]


class Declenchement(unittest.TestCase):
    def test_seul_workflow_dispatch_declenche(self):
        # Panne : un push ou une PR lancerait une campagne payante que Benjamin n'a pas demandée.
        # PyYAML lit la clé « on » comme le booléen True (YAML 1.1).
        self.assertEqual(list(_doc()[True]), ["workflow_dispatch"])

    def test_confirmation_obligatoire(self):
        # Panne : un lancement sans texte de confirmation passerait la garde.
        entrees = _doc()[True]["workflow_dispatch"]["inputs"]
        self.assertIs(entrees["confirmation"]["required"], True)

    def test_garde_d_acteur(self):
        # Panne : quelqu'un d'autre que Benjamin, ou le bot de la session, lance une campagne.
        condition = _doc()["jobs"]["valider"]["if"]
        for acteur in ACTEURS:
            self.assertIn(f"github.actor == '{acteur}'", condition)


class Dependance(unittest.TestCase):
    def test_go_de_benjamin_avant_toute_depense(self):
        # Panne : un job de rejeu ou le juge partirait sans passer par la confirmation.
        jobs = _doc()["jobs"]
        for nom, job in jobs.items():
            if nom == "valider":
                continue
            self.assertIn("valider", job.get("needs", []), f"le job « {nom} » ne dépend pas de valider")
        # La confirmation est comparée au texte exact, dans un pas de valider.
        textes = [s.get("run", "") for s in jobs["valider"]["steps"]]
        self.assertTrue(any("go de Benjamin" in t for t in textes), "valider ne compare pas le go exact")

    def test_bras_en_chaine_sans_concurrence(self):
        # Panne : deux bras en parallèle dépensent à deux sur le même abonnement, et le budget
        # de l'un ne voit pas la dépense de l'autre.
        jobs = _doc()["jobs"]
        rejeux = [f"rejeu-{i}" for i in range(1, 7)]
        self.assertTrue(all(r in jobs for r in rejeux), "il faut six jobs de rejeu rejeu-1 à rejeu-6")
        for precedent, suivant in zip(rejeux, rejeux[1:]):
            self.assertIn(precedent, jobs[suivant].get("needs", []), f"{suivant} ne suit pas {precedent}")
        self.assertTrue(set(rejeux) <= set(jobs["juge"].get("needs", [])), "le juge ne attend pas tous les bras")

    def test_une_campagne_a_la_fois(self):
        # Panne : deux campagnes lancées ensemble tirent sur le même quota, et l'arrêt d'une ne retient pas l'autre.
        concurrence = _doc()["concurrency"]
        self.assertIs(concurrence["cancel-in-progress"], False)


class Annulation(unittest.TestCase):
    def test_annulation_n_ouvre_ni_bras_ni_juge(self):
        # Panne : Benjamin annule une campagne qui dépense, et un bras ou le juge démarre quand même :
        # always() ne regarde pas l'annulation. Les six bras et le juge doivent tous s'arrêter.
        jobs = _doc()["jobs"]
        tout_reussi = {"valider": "success", **{n: "success" for n in JOBS_DE_BRAS}}
        for nom in JOBS_PAYANTS:
            with self.subTest(job=nom):
                self.assertFalse(_condition(jobs[nom]["if"], annulee=True, resultats=tout_reussi))

    def test_sans_annulation_la_chaine_continue_apres_un_echec(self):
        # Panne : un remplacement trop strict (success() au lieu de !cancelled()) couperait la chaîne
        # au premier bras en échec, ou ferait partir un bras après un bras sauté. Le juge joue après un échec.
        jobs = _doc()["jobs"]
        self.assertTrue(_condition(jobs["rejeu-1"]["if"], resultats={"valider": "success"}),
                        "rejeu-1 ne part pas sans annulation")
        for n in range(2, 7):
            precedent = f"rejeu-{n - 1}"
            with self.subTest(job=f"rejeu-{n}"):
                self.assertTrue(_condition(jobs[f"rejeu-{n}"]["if"],
                                           resultats={"valider": "success", precedent: "failure"}),
                                f"rejeu-{n} ne part pas après un échec de {precedent}")
                self.assertFalse(_condition(jobs[f"rejeu-{n}"]["if"],
                                            resultats={"valider": "success", precedent: "skipped"}),
                                 f"rejeu-{n} part après un bras sauté")
        self.assertTrue(_condition(jobs["juge"]["if"], resultats={"valider": "success", "rejeu-6": "failure"}),
                        "le juge ne joue pas après un échec de bras")


class Depense(unittest.TestCase):
    def test_chaque_appel_rejouer_porte_commit_et_plafond(self):
        # Panne : un bras sans commit fixe charge un autre plugin ; sans plafond, il dépense sans borne.
        appels = [s["run"] for j in _doc()["jobs"].values() for s in j.get("steps", [])
                  if "rejouer.py" in s.get("run", "")]
        self.assertEqual(len(appels), 6)
        for appel in appels:
            self.assertIn("--plugin-commit", appel)
            self.assertIn("--plafond", appel)

    def test_six_bras_couvrent_trois_plans_et_deux_bras(self):
        # Panne : un plan ou un bras manquant dans la campagne, donc un juge qui compare des pommes et des poires.
        couples = set()
        for job in _doc()["jobs"].values():
            for step in job.get("steps", []):
                run = step.get("run", "")
                if "rejouer.py" in run:
                    plan = re.search(r"--plan\s+evals/cascade/plans/(\S+)", run).group(1)
                    bras = re.search(r"--bras\s+(\w+)", run).group(1)
                    couples.add((plan, bras))
        self.assertEqual(couples, set(itertools.product(PLANS, BRAS)))

    def test_jeton_seulement_aux_pas_qui_lancent(self):
        # Panne : le jeton part dans un pas qui ne lance rien, ou en argument (visible dans la liste des processus).
        for nom, job in _doc()["jobs"].items():
            self.assertTrue(_pas_de_secret(str(job.get("env", {}))), f"secret au niveau du job « {nom} »")
            for step in job.get("steps", []):
                run = step.get("run", "")
                self.assertTrue(_pas_de_secret(run), f"secret dans un run de « {nom} » : {step.get('name')}")
                self.assertTrue(_pas_de_secret(str(step.get("with", {}))), f"secret dans with de « {nom} »")
                lance = "rejouer.py" in run or "juger.py" in run
                avec_jeton = SECRET in str(step.get("env", {}))
                self.assertEqual(lance, avec_jeton, f"jeton et lancement disjoints dans « {nom} » : {step.get('name')}")


class Budget(unittest.TestCase):
    # (mesures déjà écrites, fichiers d'état des bras précédents, plafond total, attendu : lance, plafond, arrêt)
    CAS = [
        ([], {}, "300", ("1", "50.00", "0")),
        ([{"cout_usd": 240.0, "plafond": 50}], {}, "300", ("1", "30.00", "0")),
        ([{"cout_usd": 270.0, "plafond": 50}], {}, "300", ("0", None, "0")),
        ([{"cout_usd": None, "plafond": 50}], {}, "100", ("1", "20.00", "0")),
        ([{"cout_usd": 1.0, "plafond": 50}], {}, "300", ("1", "50.00", "0")),
        ([], {"etat-rejeu-1": "arret-quota"}, "300", ("0", None, "quota")),
        ([], {"etat-rejeu-1": "arret-mesures"}, "300", ("0", None, "mesures")),
        ([], {"etat-rejeu-1": "arret-budget"}, "300", ("1", "50.00", "0")),
    ]

    def test_les_six_calculs_de_budget_sont_identiques(self):
        # Panne : un calcul corrigé dans un job seulement. Les tests suivants exécutent les six ;
        # celui-ci le dit d'avance, avec le nom du job qui diverge.
        reference = _budget_du_bras("rejeu-1")
        for nom in JOBS_DE_BRAS[1:]:
            self.assertEqual(_budget_du_bras(nom), reference, f"le budget de « {nom} » diffère de celui de rejeu-1")

    def test_budget_du_bras_par_le_calcul_du_workflow(self):
        # Panne : un bras dépasse la part de la campagne (plafond par bras, réserve du juge, dépense déjà
        # constatée), compte un coût non mesuré pour zéro, ou repart après un arrêt. Le calcul est recopié
        # dans les six jobs : chacun est exécuté sur les mêmes cas, et un min() ou un arrêt retiré dans un
        # seul rougit.
        for nom in JOBS_DE_BRAS:
            script = _budget_du_bras(nom)
            for mesures, etats, total, attendu in self.CAS:
                with self.subTest(job=nom, mesures=mesures, etats=etats, total=total):
                    with tempfile.TemporaryDirectory() as tmp:
                        campagne = _campagne_de_fixture(Path(tmp), mesures, etats)
                        sortie = _calcul_de_budget(script, campagne, total)
                    self.assertEqual(sortie["lance"], attendu[0])
                    if attendu[1] is not None:
                        self.assertEqual(sortie["plafond"], attendu[1])
                    self.assertEqual(sortie["arret"], attendu[2])

    def test_arret_de_quota_se_propage_aux_bras_suivants(self):
        # Panne : après un refus de quota (code 3), un bras suivant repart quand même et repaie.
        for nom in JOBS_DE_BRAS:
            with self.subTest(job=nom):
                with tempfile.TemporaryDirectory() as tmp:
                    campagne = _campagne_de_fixture(Path(tmp), [], {"etat-rejeu-1": "arret-quota"})
                    sortie = _calcul_de_budget(_budget_du_bras(nom), campagne, "300")
                self.assertEqual(sortie["lance"], "0")
                self.assertEqual(sortie["arret"], "quota")


class EtatDeLaCampagne(unittest.TestCase):
    def test_etat_ecrit_dans_le_dossier_de_son_bras(self):
        # Panne : l'état d'un bras, ou sa mesure de remplacement, atterrit dans le dossier d'un autre bras
        # (plan ou bras recopié de travers). Le pas doit viser le plan et le bras de son propre appel.
        for nom in JOBS_DE_BRAS:
            with self.subTest(job=nom):
                env = {k: str(v) for k, v in _pas(nom, prefixe="État de la campagne")["env"].items()
                       if "${{" not in str(v)}
                self.assertEqual((env["PLAN"], env["BRAS"]), _plan_et_bras(nom))

    def test_mesures_illisibles_arretent_la_chaine(self):
        # Panne : un bras qui ne lit pas les mesures des précédents (téléchargement en échec) lance sans
        # compter ce qui est déjà dépensé. Son état doit être « arret-mesures » : les suivants ne partent pas.
        for nom in JOBS_DE_BRAS[1:]:
            with self.subTest(job=nom):
                self.assertEqual(_etat_ecrit(nom, **_dynamique(MESURES="failure")), "arret-mesures")

    def test_quota_budget_et_ok_donnent_des_etats_distincts(self):
        # Panne : un bras épuisé par le budget et un refus de quota portent le même état ; le juge se
        # tairait dans les deux cas, ou jouerait dans les deux. Chaque cas doit donner son état.
        cas = [
            (_dynamique(), "ok"),
            (_dynamique(REJEU_ARRET="1"), "arret-quota"),
            (_dynamique(BUDGET_ARRET="quota"), "arret-quota"),
            (_dynamique(BUDGET_ARRET="mesures"), "arret-mesures"),
            (_dynamique(BUDGET_OUTCOME="failure"), "arret-mesures"),
            (_dynamique(LANCE="0", PLAFOND=""), "arret-budget"),
        ]
        for nom in JOBS_DE_BRAS:
            for dynamique, attendu in cas:
                with self.subTest(job=nom, entrees=dynamique):
                    self.assertEqual(_etat_ecrit(nom, **dynamique), attendu)


class Compte(unittest.TestCase):
    def test_bras_sans_mesure_compte_son_plafond_au_bras_suivant(self):
        # Panne : un bras qui plante après avoir dépensé (exception, délai du job) n'écrit pas mesure.json.
        # Sans mesure de remplacement, sa dépense sort du compte et le bras suivant repart avec 50 dollars
        # de trop : sur un plafond total de 100, il doit voir 50 comptés et recevoir 20.
        for rang in range(1, 6):
            nom, suivant = f"rejeu-{rang}", f"rejeu-{rang + 1}"
            with self.subTest(job=nom):
                with tempfile.TemporaryDirectory() as tmp:
                    racine = Path(tmp)
                    r = _executer_etat(nom, racine, **_dynamique())
                    self.assertEqual(r.returncode, 0, r.stderr)
                    campagne = racine / "campagne"
                    mesure = json.loads(_chemin_mesure(campagne, nom).read_text(encoding="utf-8"))
                    self.assertIsNone(mesure["cout_usd"])
                    self.assertEqual(mesure["plafond"], 50.0)
                    sortie = _calcul_de_budget(_budget_du_bras(suivant), campagne, "100")
                self.assertEqual(sortie["lance"], "1")
                self.assertEqual(sortie["plafond"], "20.00")

    def test_mesure_reelle_n_est_pas_remplacee(self):
        # Panne : la mesure de remplacement écrase la mesure d'un bras qui a fini ; une vraie dépense
        # (12,5 dollars) disparaît du compte.
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            mesure = _chemin_mesure(racine / "campagne", "rejeu-2")
            mesure.parent.mkdir(parents=True)
            mesure.write_text(json.dumps({"cout_usd": 12.5, "plafond": 50}), encoding="utf-8")
            r = _executer_etat("rejeu-2", racine, **_dynamique())
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(mesure.read_text(encoding="utf-8"))["cout_usd"], 12.5)

    def test_pas_de_mesure_de_remplacement_si_le_bras_n_a_pas_tourne(self):
        # Panne : un bras jamais lancé (budget épuisé) reçoit une mesure fantôme, et son plafond compte
        # pour rien dans les bras suivants.
        for nom in JOBS_DE_BRAS:
            with self.subTest(job=nom):
                with tempfile.TemporaryDirectory() as tmp:
                    racine = Path(tmp)
                    r = _executer_etat(nom, racine, **_dynamique(LANCE="0", PLAFOND=""))
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertFalse(_chemin_mesure(racine / "campagne", nom).exists())


class Quota(unittest.TestCase):
    def test_detection_du_quota_depuis_les_etats(self):
        # Panne : le juge repart sur un service dont le quota vient d'être refusé. À l'inverse, un simple
        # budget épuisé ou des mesures illisibles ne doivent pas l'empêcher de juger ce qui existe.
        cas = [
            ({}, "0"),
            ({"etat-rejeu-1": "ok"}, "0"),
            ({"etat-rejeu-1": "arret-budget"}, "0"),
            ({"etat-rejeu-1": "arret-mesures"}, "0"),
            ({"etat-rejeu-1": "ok", "etat-rejeu-2": "arret-quota"}, "1"),
            ({"etat-rejeu-1": "arret-budget", "etat-rejeu-3": "arret-quota"}, "1"),
        ]
        for etats, attendu in cas:
            with self.subTest(etats=etats):
                self.assertEqual(_detection_du_quota(etats), attendu)

    def test_le_juge_se_tait_apres_un_quota_et_publie_les_mesures(self):
        # Panne : après un refus de quota, le juge rappelle le service épuisé, ou ses mesures ne sont pas
        # publiées. Le job part, le pas qui juge ne part pas, le téléversement des mesures part.
        jobs = _doc()["jobs"]
        self.assertTrue(_condition(jobs["juge"]["if"], resultats={"valider": "success"}), "le juge ne part jamais")
        juger = next(p for p in jobs["juge"]["steps"] if "juger.py" in p.get("run", ""))
        self.assertIn("if", juger, "le pas qui juge n'a pas de condition de quota")
        self.assertFalse(_condition(juger["if"], sorties={"quota": {"quota": "1"}}), "le juge joue après un quota")
        self.assertTrue(_condition(juger["if"], sorties={"quota": {"quota": "0"}}), "le juge ne joue pas sans quota")
        televerser = _pas("juge", prefixe="Téléverser la campagne")
        self.assertTrue(_condition(televerser["if"], sorties={"quota": {"quota": "1"}}),
                        "les mesures ne sont pas publiées après un quota")
        self.assertIn("mesure.json", str(televerser["with"]["path"]))


class Bornes(unittest.TestCase):
    def test_permissions_en_lecture_seule(self):
        # Panne : un job reçoit une écriture (contenu, PR, Actions) qu'un bras n'a pas à avoir.
        doc = _doc()
        self.assertEqual(doc["permissions"], {"contents": "read"})
        for nom, job in doc["jobs"].items():
            for droit, niveau in job.get("permissions", {}).items():
                self.assertEqual(niveau, "read", f"« {nom} » demande {droit}: {niveau}")

    def test_chaque_job_a_un_timeout_sous_six_heures(self):
        # Panne : un job sans borne, ou au-delà des 6 h qu'un runner GitHub accorde à un job.
        for nom, job in _doc()["jobs"].items():
            minutes = job.get("timeout-minutes")
            self.assertIsInstance(minutes, int, f"« {nom} » n'a pas de timeout-minutes")
            self.assertTrue(0 < minutes <= SIX_HEURES_EN_MINUTES, f"« {nom} » : {minutes} minutes")


class CiLocale(unittest.TestCase):
    def test_les_tests_de_la_campagne_tournent_en_ci(self):
        # Garde de texte, demandée par le brief : sans cette ligne, les tests du harnais et du juge ne
        # tournent nulle part. Ce test lit ci_locale.sh au lieu de le jouer, faute de moyen plus léger.
        texte = CI_LOCALE.read_text(encoding="utf-8")
        self.assertTrue("evals.cascade.test_rejouer" in texte, "ci_locale.sh ne joue pas test_rejouer")
        self.assertTrue("evals.cascade.test_juger" in texte, "ci_locale.sh ne joue pas test_juger")


def _televersements(nom_job: str, prefixe: str) -> set[str]:
    """Les chemins d'un pas de téléversement, relatifs au dossier de la campagne (la racine des artefacts)."""
    racine = "${{ runner.temp }}/campagne/"
    lignes = _pas(nom_job, prefixe=prefixe)["with"]["path"].splitlines()
    return {ligne.strip().removeprefix(racine) for ligne in lignes if ligne.strip()}


class Televersement(unittest.TestCase):
    def test_chaque_bras_televerse_ce_que_le_juge_lit(self):
        # Panne : le bras est téléversé sans commits.txt. Le juge rejoue alors le bras sans ses messages de
        # commit (lignes « Eval-cas: »), la garde « Une leçon a son cas » rougit sur tout bras qui touche un
        # skill, et « juste » vaut faux à tort. Chaque job de bras doit téléverser ce que juger.py lit.
        for nom in JOBS_DE_BRAS:
            plan, bras = _plan_et_bras(nom)
            attendus = {f"{plan}/{bras}/{fichier}" for fichier in FICHIERS_LUS_PAR_LE_JUGE}
            with self.subTest(job=nom):
                manquants = attendus - _televersements(nom, "Téléverser la part de la campagne")
                self.assertFalse(manquants, f"« {nom} » ne téléverse pas : {sorted(manquants)}")

    def test_l_artefact_du_juge_contient_ce_que_le_juge_lit(self):
        # Panne : la campagne publiée par le juge perd commits.txt (ou un autre fichier lu), et Benjamin
        # ne peut plus relire les messages de commit d'un bras que le verdict a jugé.
        televerses = _televersements("juge", "Téléverser la campagne")
        for fichier in FICHIERS_LUS_PAR_LE_JUGE:
            with self.subTest(fichier=fichier):
                self.assertIn(f"*/*/{fichier}", televerses)


class VersionDeCampagne(unittest.TestCase):
    def test_version_de_campagne_posee_une_fois_en_tete_du_workflow(self):
        # Panne : la version de la campagne est posée dans un job seulement, ou redéfinie par un job :
        # deux jobs de la même campagne tournent alors sur deux CLI différentes.
        doc = _doc()
        self.assertIn("CLAUDE_CODE_VERSION_CAMPAGNE", doc["env"], "la version de campagne n'est pas en tête du workflow")
        for nom, job in doc["jobs"].items():
            self.assertNotIn("CLAUDE_CODE_VERSION_CAMPAGNE", job.get("env", {}), f"« {nom} » redéfinit la version")

    def test_version_de_campagne_differe_de_celle_du_preparateur(self):
        # Panne : la campagne réinstalle la version épinglée du préparateur (partagée avec le banc d'évals).
        # Le plafond côté client de cette CLI compte les lectures de cache Sonnet deux fois : le bras Sonnet
        # serait coupé plus tôt que le bras Opus.
        texte = PREPARATEUR.read_text(encoding="utf-8")
        epinglee = re.search(r"^CLAUDE_CODE_VERSION=(\S+)$", texte, re.MULTILINE).group(1)
        posee = _doc().get("env", {}).get("CLAUDE_CODE_VERSION_CAMPAGNE")
        self.assertIsNotNone(posee, "la version de campagne n'est pas posée")
        self.assertNotEqual(posee, epinglee)

    def test_chaque_job_qui_lance_claude_installe_la_version_de_campagne(self):
        # Panne : un job lance claude avec la version du préparateur, sans que rien ne le dise. L'installation
        # suit le préparateur (qui la pose) et précède le lancement de rejouer.py ou de juger.py.
        jobs = _doc()["jobs"]
        for nom in JOBS_PAYANTS:
            with self.subTest(job=nom):
                pas = jobs[nom]["steps"]

                def rang(motif: str):
                    return next((i for i, p in enumerate(pas) if re.search(motif, p.get("run", ""))), None)

                prepare = rang(r"preparer-runner\.sh")
                installe = rang(r"claude-code@\$\{?CLAUDE_CODE_VERSION_CAMPAGNE")
                lance = rang(r"rejouer\.py|juger\.py")
                self.assertIsNotNone(installe, f"« {nom} » n'installe pas la version de campagne")
                self.assertIsNotNone(prepare, f"« {nom} » ne prépare pas le runner")
                self.assertIsNotNone(lance, f"« {nom} » ne lance rien")
                self.assertLess(prepare, installe, f"« {nom} » installe avant le préparateur")
                self.assertLess(installe, lance, f"« {nom} » lance claude avant d'installer la version")
                self.assertIn("claude --version", pas[installe]["run"])


class ImageDuRunner(unittest.TestCase):
    def test_jobs_qui_preparent_le_runner_sont_epingles(self):
        # Panne : `ubuntu-latest` sert ubuntu-26.04, où la sonde bwrap de preparer-runner.sh
        # échoue (uid_map : Operation not permitted) ; la campagne du 2026-12-11 est tombée ainsi.
        for nom, job in _doc()["jobs"].items():
            if any("preparer-runner.sh" in p.get("run", "") for p in job.get("steps", [])):
                with self.subTest(job=nom):
                    self.assertEqual(job["runs-on"], "ubuntu-24.04")


# Une expression ${{ … }} n'est pas du bash : on la remplace par un mot neutre avant de parser.
_EXPRESSION = re.compile(r"\$\{\{.*?\}\}")


def _blocs_run() -> list[tuple[str, str, str]]:
    """(job, nom du pas, script) de chaque pas `run:` du workflow, expressions remplacées."""
    blocs = []
    for nom_job, job in _doc()["jobs"].items():
        for pas in job.get("steps", []):
            if "run" in pas:
                blocs.append((nom_job, pas.get("name", pas.get("id", "?")),
                              _EXPRESSION.sub("neutre", pas["run"])))
    return blocs


class SyntaxeDesBlocsRun(unittest.TestCase):
    def test_chaque_bloc_run_passe_bash_n_sans_avertissement(self):
        # Panne : un terminateur de here-doc indenté (« PY » décalé dans le bloc YAML `run: |`)
        # ne ferme pas le here-doc ; bash écrit « here-document … delimited by end-of-file » sur
        # stderr, et le reste du script est avalé. Un code retour 0 ne suffit donc pas : on
        # refuse aussi tout ce que bash écrit sur stderr.
        blocs = _blocs_run()
        self.assertTrue(blocs, "aucun pas `run:` trouvé : le test ne prouve rien")
        with tempfile.TemporaryDirectory() as tmp:
            for nom_job, nom_pas, script in blocs:
                with self.subTest(job=nom_job, pas=nom_pas):
                    chemin = Path(tmp) / "bloc.sh"
                    chemin.write_text(script, encoding="utf-8")
                    r = subprocess.run(["bash", "-n", str(chemin)], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stderr, "", "bash -n a écrit sur stderr")


class ResumeDeCampagne(unittest.TestCase):
    def test_resume_ecrit_le_total_du_rejeu_et_du_juge_dans_le_resume_de_job(self):
        # Panne : le here-doc du résumé ne se ferme pas, bash échoue avant le calcul, et la ligne
        # « Total » n'atteint jamais $GITHUB_STEP_SUMMARY. Attendu : 1,25 + 0,75 (rejeux) + 0,50
        # (juge) = 2,50 dollars, calculé ici à la main, pas relu depuis le code.
        pas = _pas("juge", prefixe="Résumé de la campagne")
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            campagne = racine / "campagne"
            for bras, cout in (("cascade", 1.25), ("seul", 0.75)):
                dossier = campagne / "plan-a" / bras
                dossier.mkdir(parents=True)
                (dossier / "mesure.json").write_text(json.dumps({"cout_usd": cout}), encoding="utf-8")
            (campagne / "verdict.json").write_text(json.dumps({"depense": {"juge": 0.5}}), encoding="utf-8")
            (campagne / "tableau.md").write_text("| bras | verdict |\n", encoding="utf-8")
            script = racine / "resume.sh"
            script.write_text(pas["run"], encoding="utf-8")
            resume = racine / "summary.md"
            env = {**os.environ, "RUNNER_TEMP": str(racine), "GITHUB_STEP_SUMMARY": str(resume), "QUOTA": ""}
            # Même forme que le lanceur de GitHub Actions pour un pas `run:` sous Linux.
            r = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", str(script)],
                               capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, f"stderr : {r.stderr}")
            self.assertEqual(r.stderr, "", "le résumé a écrit sur stderr")
            lignes = resume.read_text(encoding="utf-8").splitlines() if resume.exists() else []
            self.assertIn("- Total : 2.50 dollars.", lignes)


if __name__ == "__main__":
    unittest.main()
