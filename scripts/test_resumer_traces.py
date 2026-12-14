"""Tests de ``evals/outillage/resumer_traces.py`` : le résumé des traces d'un passage.

Lancés par la CI (``python3 -m unittest discover -s scripts``) et par pytest. Le script
se lance pour de vrai, en sous-processus, sur la disposition réelle d'un run : pas de
mock de ``subprocess``, pas d'appel à ``claude``.

La disposition : chaque passage a son dossier ``<TMPDIR>/claude-eval-<aléa>/``, dont le
nom ne dit ni le cas ni le passage ; la trace est ``out/trace.jsonl``. C'est le rapport
JSON du lanceur (``cases[].arms.with[].tracePath``), gardé par ``evals_ab.py
--conserver`` sous ``<TMPDIR>/evals-ab-<aléa>/{base,tete}.json``, qui les rattache.
Le format des lignes de la trace, lui, est supposé (aucune trace réelle sous la main) ;
``fixtures_evals_ab/trace_exemple.jsonl`` en est un exemple factice.

Chaque test nomme la panne qu'il attrape, dans son nom ou dans son commentaire.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_evals_selection import CI, _blocs_run, _etape_de, _job  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
SCRIPT = RACINE / "evals" / "outillage" / "resumer_traces.py"
FIXTURE = RACINE / "scripts" / "fixtures_evals_ab" / "trace_exemple.jsonl"
# Valeurs de test, sans rapport avec un vrai jeton.
JETON_DE_TEST = "valeur-de-test-jeton-0123456789abcdef"
MARQUEUR = "MARQUEUR-REPONSE-7f3a"

# Un faux ``python3`` qui tient lieu d'``evals_ab.py`` dans les étapes de ci.yml : il pose
# une trace et un rapport comme un run le ferait, et, comme ``evals_ab.py``, ne garde le
# dossier du rapport que sous ``--conserver``.
FAUX_EVALS_AB = r"""#!/usr/bin/env bash
set -eu
case "$*" in *--estimer*) exit 0 ;; *scripts/evals_ab.py*) ;; *) exit 0 ;; esac
trace="$TMPDIR/claude-eval-Ab12Cd/out"
mkdir -p "$trace"
printf '%s\n' '{"type":"result","result":"reponse du passage"}' > "$trace/trace.jsonl"
racine=$(mktemp -d "$TMPDIR/evals-ab-XXXXXX")
printf '{"cases":[{"name":"alpha","arms":{"with":[{"tracePath":"%s/trace.jsonl"}]}}]}' \
  "$trace" > "$racine/tete.json"
case " $* " in
  *" --conserver "*) echo "copies conservées : $racine" >&2 ;;
  *) rm -rf "$racine" ;;
esac
"""


def trace_avec_reponse(reponse: str) -> str:
    return json.dumps({"type": "result", "result": reponse}) + "\n"


class ResumerLesTraces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.racine = Path(tmp.name).resolve()
        self.temp = self.racine / "evals-traces"
        self.sortie = self.racine / "evals-resumes"
        self.temp.mkdir()

    def poser_trace(self, alea, contenu):
        """Pose ``<temp>/claude-eval-<alea>/out/trace.jsonl`` et rend son chemin.

        ``contenu`` à ``None`` : le dossier existe, la trace non."""
        dossier = self.temp / f"claude-eval-{alea}" / "out"
        dossier.mkdir(parents=True)
        trace = dossier / "trace.jsonl"
        if contenu is not None:
            trace.write_text(contenu, encoding="utf-8")
        return trace

    def poser_rapport(self, bras, cas):
        """Pose le rapport d'un bras : ``cas`` associe un nom de cas à ses traces."""
        dossier = self.temp / "evals-ab-k3j9x2"
        dossier.mkdir(exist_ok=True)
        rapport = {"schemaVersion": 1, "cases": [
            {"name": nom, "arms": {"with": [{"error": None, "tracePath": str(t)}
                                            for t in traces]}}
            for nom, traces in cas.items()]}
        (dossier / f"{bras}.json").write_text(json.dumps(rapport), encoding="utf-8")

    def lancer(self, token=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_OAUTH_TOKEN"}
        if token is not None:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = token
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--temp", str(self.temp), "--sortie", str(self.sortie)],
            capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=120,
        )

    def resume(self, cas, passage):
        chemin = self.sortie / "traces" / cas / f"{passage}.json"
        self.assertTrue(chemin.is_file(), f"résumé absent : {cas}/{passage}.json")
        return json.loads(chemin.read_text(encoding="utf-8"))

    def test_resume_reponse_et_outils(self):
        # Panne : la réponse finale ou un outil appelé manque au résumé.
        trace = self.poser_trace("Qw7rTy", FIXTURE.read_text(encoding="utf-8"))
        self.poser_rapport("tete", {"alpha": [trace]})
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        resume = self.resume("alpha", "tete-1")
        self.assertEqual(resume["cas"], "alpha")
        self.assertEqual(resume["passage"], "tete-1")
        self.assertEqual(resume["reponse_finale"], "Réponse finale factice.")
        self.assertEqual([o["nom"] for o in resume["outils"]], ["Read", "Bash"])
        self.assertIn("/x/SKILL.md", resume["outils"][0]["entree"])
        self.assertIn("ls", resume["outils"][1]["entree"])

    def test_chaque_trace_va_a_son_cas_et_a_son_passage(self):
        # Panne : le nom du dossier d'une trace est aléatoire ; un rattachement deviné
        # (nom, ordre alphabétique) donne la réponse d'un cas à un autre. L'ordre du
        # rapport est ici l'inverse de l'ordre alphabétique des dossiers.
        alpha_1 = self.poser_trace("zzz999", trace_avec_reponse("alpha premier"))
        alpha_2 = self.poser_trace("mmm555", trace_avec_reponse("alpha second"))
        beta_1 = self.poser_trace("aaa111", trace_avec_reponse("beta premier"))
        self.poser_rapport("tete", {"alpha": [alpha_1, alpha_2], "beta": [beta_1]})
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.resume("alpha", "tete-1")["reponse_finale"], "alpha premier")
        self.assertEqual(self.resume("alpha", "tete-2")["reponse_finale"], "alpha second")
        self.assertEqual(self.resume("beta", "tete-1")["reponse_finale"], "beta premier")

    def test_les_deux_bras_ne_s_ecrasent_pas(self):
        # Panne : en `ab` et en `aa`, les deux rapports portent les mêmes cas et les mêmes
        # numéros de passage ; le second écrase le premier et la comparaison est perdue.
        base = self.poser_trace("b4s3b4", trace_avec_reponse("réponse de la base"))
        tete = self.poser_trace("t3t3t3", trace_avec_reponse("réponse de la tête"))
        self.poser_rapport("base", {"alpha": [base]})
        self.poser_rapport("tete", {"alpha": [tete]})
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.resume("alpha", "base-1")["reponse_finale"], "réponse de la base")
        self.assertEqual(self.resume("alpha", "tete-1")["reponse_finale"], "réponse de la tête")

    def test_trace_illisible_ne_casse_pas(self):
        # Panne : un format de trace changé fait tomber le job (code de sortie non nul).
        trace = self.poser_trace("n0uv34", 'pas du tout du JSON\n{"format": "nouveau"}\n')
        self.poser_rapport("tete", {"alpha": [trace]})
        r = self.lancer()
        self.assertEqual(r.returncode, 0,
                         "une trace illisible ne doit pas faire échouer le job")
        resume = self.resume("alpha", "tete-1")
        self.assertEqual(set(resume), {"cas", "passage", "illisible"})
        self.assertTrue(resume["illisible"])

    def test_jeton_dans_un_resume_supprime_l_artefact(self):
        # Panne : une réponse qui recopie le jeton le fait partir dans l'artefact.
        trace = self.poser_trace("j3t0n1", trace_avec_reponse(f"voici {JETON_DE_TEST}"))
        self.poser_rapport("tete", {"alpha": [trace]})
        r = self.lancer(token=JETON_DE_TEST)
        # Code 3 (refus) : il faut le voir, pas seulement « non nul », sinon un script
        # absent passerait cette assertion à vide.
        self.assertEqual(r.returncode, 3, f"refus attendu (code 3), reçu {r.returncode}")
        self.assertEqual(list(self.sortie.rglob("*.json")), [],
                         "aucun résumé ne doit rester sur disque")
        self.assertNotIn(JETON_DE_TEST, r.stdout)
        self.assertNotIn(JETON_DE_TEST, r.stderr)

    def test_dossier_scelle_est_lu(self):
        # Panne : les dossiers du runner sont scellés en mode 000
        # (docs/tester-un-skill.md) ; sans chmod avant lecture, tout sort « illisible ».
        trace = self.poser_trace("sc3ll3", FIXTURE.read_text(encoding="utf-8"))
        self.poser_rapport("tete", {"alpha": [trace]})
        enfant, parent = trace.parent, trace.parent.parent
        # Les nettoyages passent en ordre inverse : le parent se rouvre avant l'enfant.
        self.addCleanup(enfant.chmod, stat.S_IRWXU)
        self.addCleanup(parent.chmod, stat.S_IRWXU)
        # L'enfant d'abord : sous un parent déjà scellé, le chmod de l'enfant est refusé.
        enfant.chmod(0)
        parent.chmod(0)
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.resume("alpha", "tete-1").get("reponse_finale"),
                         "Réponse finale factice.")

    def test_resume_jamais_sur_stdout_stderr(self):
        # Panne : le journal du job est public et garde stderr ; une réponse qui passe
        # par stdout ou stderr contourne le chiffrement des résumés.
        trace = self.poser_trace("m4rqu3", trace_avec_reponse(f"réponse {MARQUEUR}"))
        self.poser_rapport("tete", {"alpha": [trace]})
        r = self.lancer()
        self.assertEqual(r.returncode, 0, "le passage doit être résumé")
        # Témoin : la réponse est bien dans le résumé, pas perdue.
        self.assertIn(MARQUEUR,
                      json.dumps(self.resume("alpha", "tete-1"), ensure_ascii=False))
        self.assertNotIn(MARQUEUR, r.stdout)
        self.assertNotIn(MARQUEUR, r.stderr)

    # Tests en plus des cinq pannes nommées par le plan : chacun dit la sienne (les deux
    # de rattachement plus haut, et la classe des étapes de ci.yml plus bas, compris).

    def test_jeton_coupe_par_la_troncature_est_vu(self):
        # Autre panne : le contrôle du jeton passe après la troncature ; un jeton à cheval
        # sur la limite de 120 caractères part presque entier sans être reconnu.
        commande = "x" * 100 + JETON_DE_TEST
        contenu = json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": commande}]}}) + "\n"
        self.poser_rapport("tete", {"alpha": [self.poser_trace("c0up3", contenu)]})
        r = self.lancer(token=JETON_DE_TEST)
        self.assertEqual(r.returncode, 3, f"refus attendu (code 3), reçu {r.returncode}")
        self.assertEqual(list(self.sortie.rglob("*.json")), [])

    def test_resume_tronque_au_contrat(self):
        # Autre panne : une réponse ou une entrée d'outil qui part en entier gonfle
        # l'artefact ; le contrat tronque à 4 000 et 120 caractères.
        contenu = "\n".join([
            json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "b" * 500}}]}}),
            json.dumps({"type": "result", "result": "a" * 5000}),
        ]) + "\n"
        self.poser_rapport("tete", {"alpha": [self.poser_trace("l0ng00", contenu)]})
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        resume = self.resume("alpha", "tete-1")
        self.assertEqual(len(resume["reponse_finale"]), 4000)
        self.assertEqual(len(resume["outils"][0]["entree"]), 120)

    def test_reponse_longue_garde_son_debut_et_son_bloc_decouvertes(self):
        # Panne : une réponse de plus de 4 000 caractères perd sa fin, donc le bloc
        # « DECOUVERTES: » que le pilote lit en dernier. Le début et la fin restent, le
        # résumé ne dépasse pas 4 000 caractères.
        debut = "Début utile de la réponse. "
        fin = "\nDECOUVERTES: le bloc de fin survit à la troncature"
        trace = self.poser_trace("d3c0u1", trace_avec_reponse(debut + "m" * 5000 + fin))
        self.poser_rapport("tete", {"alpha": [trace]})
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        reponse = self.resume("alpha", "tete-1")["reponse_finale"]
        self.assertLessEqual(len(reponse), 4000)
        self.assertTrue(reponse.startswith(debut), reponse[:80])
        self.assertTrue(reponse.endswith(fin), reponse[-80:])

    def test_trace_absente_ou_hors_du_tmpdir_est_illisible(self):
        # Autre panne : un passage dont la trace manque disparaît du diagnostic, ou un
        # tracePath qui sort du TMPDIR fait lire un autre fichier du runner.
        absente = self.poser_trace("v1d3v1", None)
        dehors = self.racine / "ailleurs.jsonl"
        dehors.write_text(trace_avec_reponse(MARQUEUR), encoding="utf-8")
        self.poser_rapport("tete", {"alpha": [absente, dehors]})
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        for passage in ("tete-1", "tete-2"):
            self.assertEqual(set(self.resume("alpha", passage)),
                             {"cas", "passage", "illisible"})


class ResumesApresLesEtapesDeCi(unittest.TestCase):
    """L'étape de jeu de chaque mode puis l'étape « Résumer les traces », leurs blocs
    ``run:`` **exécutés** dans un bash, comme le runner les enchaîne."""

    def test_chaque_mode_laisse_son_rapport_au_resume(self):
        # Panne : le rapport qui rattache les traces est effacé avant le résumé
        # (`evals_ab.py` sans --conserver, ou `rm -rf` de son dossier par l'étape) : le
        # run est payé et aucun résumé ne sort.
        evals = _job(CI.read_text(encoding="utf-8"), "evals")

        def bloc(nom):
            corps = [c for _, c in _blocs_run(_etape_de(evals, nom))]
            self.assertEqual(len(corps), 1, f"{nom!r} : un seul bloc run attendu")
            return ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", corps[0]]

        for mode, etape in (("diag", "Jouer la tête seule (diagnostic)"),
                            ("ab", "Jouer la tête et la base, comparer"),
                            ("aa", "Mesurer le bruit du modèle")):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                racine = Path(tmp).resolve()
                for dossier in ("bin", "depot", "runner"):
                    (racine / dossier).mkdir()
                faux = racine / "bin" / "python3"
                faux.write_text(FAUX_EVALS_AB, "utf-8")
                faux.chmod(0o755)
                env = {
                    **os.environ,
                    "RUNNER_TEMP": str(racine / "runner"),
                    "GITHUB_STEP_SUMMARY": str(racine / "resume.md"),
                    "PLUGIN": "plans-notion", "MODE": mode, "CAS": "alpha",
                    "BASE_SHA": "abc", "SELECTION": "{}", "CACHE_TROUVE": "",
                    "EVALS_RUNS": "1", "EVALS_CONCURRENCE": "1",
                    "EVALS_MODELE": "modele", "EVALS_EFFORT": "high",
                    "CLAUDE_CODE_OAUTH_TOKEN": "",
                }
                jeu = subprocess.run(
                    bloc(etape), cwd=racine / "depot", capture_output=True, text=True,
                    env={**env, "PATH": f"{racine / 'bin'}{os.pathsep}{env.get('PATH', '')}"},
                    stdin=subprocess.DEVNULL, timeout=120,
                )
                self.assertEqual(jeu.returncode, 0, jeu.stdout + jeu.stderr)
                resumer = subprocess.run(
                    bloc("Résumer les traces"), cwd=RACINE, capture_output=True, text=True,
                    env=env, stdin=subprocess.DEVNULL, timeout=120,
                )
                self.assertEqual(resumer.returncode, 0, resumer.stdout + resumer.stderr)
                resume = (racine / "runner" / "evals-resumes" / "traces" / "alpha"
                          / "tete-1.json")
                self.assertTrue(resume.is_file(), f"aucun résumé en mode {mode} : "
                                                  f"{resumer.stdout}{resumer.stderr}")
                self.assertEqual(json.loads(resume.read_text("utf-8"))["reponse_finale"],
                                 "reponse du passage")


if __name__ == "__main__":
    unittest.main()
