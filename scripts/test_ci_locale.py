"""Tests de ``ci_locale.sh``, la seule liste des contrôles.

Le danger que ces tests ferment : deux listes qui divergent. La CI recopiait
ses commandes, ``CLAUDE.md`` et ``README.md`` en énuméraient d'autres, et un
contrôle ajouté à l'une passait inaperçu des deux autres. Ici on vérifie que
la CI appelle le script, que le script appelle tous les contrôles du dossier,
et que les deux fichiers de doc renvoient au script au lieu d'énumérer.

Aucun test ne joue le script en entier (il rejouerait ces tests).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
SCRIPT = RACINE / "scripts" / "ci_locale.sh"
CI = RACINE / ".github" / "workflows" / "ci.yml"


def _job(texte: str, nom: str) -> str:
    """Le texte d'un job de ci.yml : de « <nom>: » au job suivant."""
    m = re.search(rf"^  {re.escape(nom)}:\n(.*?)(?=^  [a-z][\w-]*:\n|\Z)", texte,
                  re.MULTILINE | re.DOTALL)
    assert m, f"job {nom} introuvable dans ci.yml"
    return m.group(1)


def _jouer(*args, env=None):
    return subprocess.run(["bash", str(SCRIPT), *args], cwd=RACINE, text=True,
                          capture_output=True, env={**os.environ, **(env or {})})


class ListeUnique(unittest.TestCase):
    def test_le_script_existe_et_sa_syntaxe_est_valide(self):
        self.assertTrue(SCRIPT.is_file(), "scripts/ci_locale.sh est absent")
        verif = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(verif.returncode, 0, verif.stderr)

    def test_le_script_appelle_chaque_controle_du_dossier_scripts(self):
        texte = SCRIPT.read_text(encoding="utf-8")
        controles = sorted(p.name for p in (RACINE / "scripts").glob("check_*.py"))
        controles.append("plugin_version_guard.py")
        self.assertGreaterEqual(len(controles), 3)
        for nom in controles:
            with self.subTest(controle=nom):
                self.assertIn(nom, texte, f"ci_locale.sh n'appelle pas {nom}")

    def test_le_script_joue_les_tests_et_la_validation_par_la_cli(self):
        texte = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("unittest discover -s scripts -p 'test_*.py'", texte)
        self.assertIn("plugin validate", texte)

    def test_les_tests_jouent_sans_identite_git_comme_un_runner(self):
        """Un test qui commit sans poser d'identité passe sur le poste et rougit en CI (PR 168)."""
        texte = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("sans_identite_git python3 -m unittest discover -s scripts", texte)
        self.assertIn("sans_identite_git \"$PYTHON_PLUGINS\" -m unittest discover", texte)
        for reglage in ("GIT_CONFIG_GLOBAL=/dev/null", "GIT_CONFIG_NOSYSTEM=1", "user.useConfigOnly"):
            self.assertIn(reglage, texte)

    def test_le_script_dit_que_le_job_evals_n_y_est_pas(self):
        texte = SCRIPT.read_text(encoding="utf-8")
        self.assertRegex(texte, r"(?i)evals.*(runner|payant)")

    def test_la_ci_appelle_le_script_au_lieu_de_recopier_les_commandes(self):
        ci = CI.read_text(encoding="utf-8")
        for job in ("validation",):
            with self.subTest(job=job):
                corps = _job(ci, job)
                self.assertIn("scripts/ci_locale.sh", corps)
                self.assertNotRegex(corps, r"python3 scripts/(check_|plugin_version_guard)")
                self.assertNotIn("unittest discover", corps)
                self.assertNotIn("claude plugin validate", corps)
        # Panne : les gardes disparaissent de la CI sans que rien ne le dise.
        self.assertIn("ci_locale.sh garde", _job(ci, "validation"))

    def test_les_jobs_de_la_ci_qui_ne_relevent_pas_du_script_sont_intacts(self):
        ci = CI.read_text(encoding="utf-8")
        for job in ("evals-portee", "evals", "evals-verdict", "merge-auto"):
            self.assertRegex(ci, rf"(?m)^  {job}:\n", f"job {job} disparu de ci.yml")
        # Étape B9 : `merge-auto` attend aussi le verdict des évals (nom fixe).
        self.assertIn("needs: [validation, doc, evals-portee, evals, evals-verdict]", ci)
        self.assertIn("python3 scripts/garde_doc_pr.py", ci)

    def test_claude_md_et_readme_renvoient_au_script_sans_enumerer(self):
        for nom in ("CLAUDE.md", "README.md"):
            with self.subTest(fichier=nom):
                texte = (RACINE / nom).read_text(encoding="utf-8")
                self.assertIn("scripts/ci_locale.sh", texte)
                self.assertNotRegex(texte, r"(?m)^python3 scripts/check_")
                self.assertNotRegex(texte, r"(?m)^claude plugin validate")

    def test_une_base_illisible_arrete_le_script_avant_tout_controle(self):
        res = _jouer("garde", env={"BASE_REF": "origin/branche-qui-n-existe-pas"})
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn("origin/branche-qui-n-existe-pas", res.stdout + res.stderr)

    def test_une_cli_claude_absente_est_dite_clairement(self):
        res = _jouer("validation", env={"CLAUDE_BIN": "claude-introuvable-xyz"})
        self.assertEqual(res.returncode, 3, res.stdout + res.stderr)
        sortie = res.stdout + res.stderr
        self.assertIn("claude-introuvable-xyz", sortie)
        self.assertIn("npm install -g", sortie)

    def test_un_argument_inconnu_est_refuse(self):
        res = _jouer("nimportequoi")
        self.assertEqual(res.returncode, 2)
        self.assertIn("garde", res.stdout + res.stderr)


def _depot_de_veille(racine: Path, passe: date) -> str:
    """Un dépôt jetable : le vrai ci_locale.sh et le vrai check_veille.py, un journal avec une passe datée
    « passe », et une PR qui touche un skill. Rend le SHA de la base."""
    (racine / "scripts").mkdir()
    for nom in ("ci_locale.sh", "check_veille.py", "check_lecon_a_son_cas.py"):
        shutil.copy(RACINE / "scripts" / nom, racine / "scripts" / nom)
    (racine / "docs").mkdir()
    (racine / "docs" / "veille.md").write_text(
        f"## Journal des passes\n\n### {passe.isoformat()} — passe de test\n", encoding="utf-8")
    identite = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    git = ["git", "-C", str(racine), *identite]
    subprocess.run(["git", "-C", str(racine), "init", "-q"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "base"], check=True)
    base = subprocess.run(["git", "-C", str(racine), "rev-parse", "HEAD"],
                          check=True, capture_output=True, text=True).stdout.strip()
    (racine / "plugins" / "p" / "skills" / "s").mkdir(parents=True)
    (racine / "plugins" / "p" / "skills" / "s" / "SKILL.md").write_text("---\nname: s\n---\n", encoding="utf-8")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "skill"], check=True)
    return base


def _garde_du_depot(racine: Path, base: str, **env_plus: str) -> str:
    """Joue `ci_locale.sh garde` dans le dépôt jetable ; rend la sortie (les autres contrôles y échouent, on ne lit
    que la ligne de la veille)."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("GITHUB_ACTIONS", "VEILLE_AUJOURDHUI", "CI_LOCALE_VEILLE_AUJOURDHUI")}
    env.update(BASE_REF=base, **env_plus)
    res = subprocess.run(["bash", str(racine / "scripts" / "ci_locale.sh"), "garde"], cwd=racine, env=env,
                         text=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
    return res.stdout + res.stderr


class VeilleDateRelayee(unittest.TestCase):
    def test_la_date_relayee_fait_refuser_une_passe_trop_ancienne(self):
        # Panne : ci_locale.sh ne relaie pas la date de référence à check_veille.py : la garde juge la passe à la
        # date du jour. Une passe de 5 jours, jugée à 31 jours (date relayée), doit être refusée ; sans relais, elle
        # passe, et le rejeu d'un plan n'a plus la même garde que sa base.
        passe = date.today() - timedelta(days=5)
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            base = _depot_de_veille(racine, passe)
            sortie = _garde_du_depot(racine, base,
                                     CI_LOCALE_VEILLE_AUJOURDHUI=(passe + timedelta(days=31)).isoformat())
        # Le refus de check_veille, pas celui de check_lecon_a_son_cas (même phrase, autre contrôle).
        self.assertIn("Veille — cette PR ne peut pas être fusionnée", sortie)

    def test_sans_la_variable_la_garde_reste_a_la_date_du_jour(self):
        # Panne : le relais change le comportement quand la variable est absente : une passe de 5 jours, jugée
        # aujourd'hui, doit rester respectée.
        passe = date.today() - timedelta(days=5)
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            base = _depot_de_veille(racine, passe)
            sortie = _garde_du_depot(racine, base)
        self.assertIn("Veille : respectée", sortie)


if __name__ == "__main__":
    unittest.main()
