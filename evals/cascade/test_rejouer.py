"""Tests de ``rejouer.py`` : rejouer un plan figé par un bras (cascade ou seul), et mesurer ce qu'il coûte.

Aucun test ne lance le vrai ``claude`` (une dépense) : ``--claude`` pointe sur un faux exécutable
écrit dans le test, qui enregistre ce qu'il reçoit et écrit un journal fabriqué. Le ``ccusage`` de
``cout-plan.py`` est lui aussi faux (posé en tête du PATH) et lit les journaux fabriqués. Chaque cas
lance ``rejouer.py`` en sous-processus et observe son code retour, ses fichiers de sortie et ce que
le faux ``claude`` a reçu : le contrat, pas le détail du code.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ICI = Path(__file__).resolve().parent
SCRIPT = ICI / "rejouer.py"
COUT_PLAN = ICI.parents[1] / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts" / "cout-plan.py"

# Les trois hooks que le bras seul ne doit pas voir (ils poussent à déléguer).
HOOKS_RETIRES = ("rappel_delegation.py", "signaler_lecture_pilote.py", "rappel_methode_hermes.py")
HOOK_GARDE = "refuser_no_verify.py"  # un hook qui ne pousse à rien : il doit rester dans le plugin du bras seul
TEXTE_RAPPEL = "Plan natif approuvé : charge le skill"
NOM_PLAN = "plan-test"
CLES_MESURE = {
    "plan", "bras", "modele", "effort", "plafond", "commit_plugin", "session_id", "code_claude", "duree_s",
    "cout_usd", "erreur_cout", "par_role", "quota_refuse", "interrompu_par_plafond", "valide", "raisons_invalide",
}

# Faux claude : enregistre ses arguments, le prompt et le plugin reçu ; écrit un journal dans FAKE_PROJETS et
# modifie le dépôt (un fichier suivi, un fichier neuf). FAKE_MODE choisit le scénario.
FAUX_CLAUDE = """#!{py}
import json, os, pathlib, subprocess, sys
argv = sys.argv[1:]
prompt = sys.stdin.read()
obs = pathlib.Path(os.environ["FAKE_OBS"])
cwd = pathlib.Path.cwd()
sid = argv[argv.index("--session-id") + 1]
plugin = pathlib.Path(argv[argv.index("--plugin-dir") + 1])
mode = os.environ.get("FAKE_MODE", "ok")
(obs / "argv.json").write_text(json.dumps(argv))
(obs / "prompt.txt").write_text(prompt)
(obs / "hooks.json").write_text((plugin / "hooks" / "hooks.json").read_text())
(obs / "fichiers.json").write_text(json.dumps(sorted(os.listdir(cwd))))
if mode == "quota":
    print(json.dumps({{"type": "result", "is_error": True, "result": "You're out of extra usage"}}))
    sys.exit(1)
lignes = [{{"type": "user", "message": {{"role": "user", "content": "tache"}}}},
          {{"type": "assistant", "message": {{"id": "msg_" + sid, "role": "assistant",
                                             "model": "claude-sonnet-5-5", "content": [{{"type": "text", "text": "fait"}}],
                                             "usage": {{"input_tokens": 1000000, "output_tokens": 100000,
                                                       "cache_read_input_tokens": 0,
                                                       "cache_creation_input_tokens": 0}}}}}}]
if mode == "rappel":
    lignes.append({{"type": "attachment", "attachment": {{"type": "hook_additional_context",
                   "content": ["{rappel}"]}}}})
if mode == "agent":
    lignes.append({{"type": "assistant", "message": {{"role": "assistant",
                   "content": [{{"type": "tool_use", "name": "Agent", "input": {{}}}}]}}}})
if mode == "lecture":
    lignes.append({{"type": "user", "message": {{"role": "user", "content": [{{"type": "tool_result", "tool_use_id": "t1",
                   "content": "def test_hooks(): assert '{rappel}' in sortie"}}]}}}})
    lignes.append({{"type": "assistant", "message": {{"role": "assistant",
                   "content": [{{"type": "text", "text": "Le hook dit : {rappel}"}}]}}}})
if mode == "relecteur":
    lignes.append({{"type": "assistant", "message": {{"role": "assistant",
                   "content": [{{"type": "tool_use", "name": "Agent", "input": {{"subagent_type": "plans-notion:relecteur", "prompt": "relis"}}}}]}}}})
if mode == "skill":
    lignes.append({{"type": "assistant", "message": {{"role": "assistant",
                   "content": [{{"type": "tool_use", "name": "Skill", "input": {{"skill": os.environ.get("FAKE_SKILL", "plans-notion:deleguer-a-haiku")}}}}]}}}})
journal = pathlib.Path(os.environ["FAKE_PROJETS"]) / "-faux-projet"
journal.mkdir(parents=True, exist_ok=True)
(journal / (sid + ".jsonl")).write_text("\\n".join(json.dumps(x) for x in lignes) + "\\n")
(cwd / "README.md").write_text((cwd / "README.md").read_text() + "fait\\n")
(cwd / "neuf.txt").write_text("nouveau\\n")
if mode == "commit":
    subprocess.run(["git", "add", "-A"], cwd=cwd, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "fait\\n\\nEval-cas: aucun - test"], cwd=cwd, check=True)
sortie ={{"type": "result", "is_error": False, "result": "fini", "session_id": sid,
          "subtype": "success"}}
if mode == "plafond":
    sortie = {{"type": "result", "is_error": True, "subtype": "error_max_budget_usd", "session_id": sid}}
print(json.dumps(sortie))
"""

# Faux ccusage : une session par journal trouvé dans FAKE_PROJETS, avec des tokens de Sonnet.
FAUX_CCUSAGE = """#!{py}
import json, os, pathlib, sys
if sys.argv[1:] != ["session", "--json"]:
    sys.exit(64)
sessions = []
for j in pathlib.Path(os.environ["FAKE_PROJETS"]).rglob("*.jsonl"):
    sessions.append({{"period": j.stem,
                     "modelBreakdowns": [{{"modelName": "claude-sonnet-5-5", "inputTokens": 1000000,
                                          "outputTokens": 100000, "cacheReadTokens": 0,
                                          "cacheCreationTokens": 0}}],
                     "metadata": {{"lastActivity": "2026-12-11T10:00:00Z"}}}})
print(json.dumps({{"session": sessions}}))
"""


def git(depot: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(depot), "-c", "commit.gpgsign=false", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


def commandes_des_hooks(hooks: dict) -> list[str]:
    return [h["command"] for groupes in hooks["hooks"].values() for g in groupes for h in g["hooks"]]


class Rejeu(unittest.TestCase):
    """Un dépôt jetable, un plan figé, un faux claude et un faux ccusage ; le script est lancé en sous-processus."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.depot = self.tmp / "depot"
        self.depot.mkdir()
        git(self.depot, "init", "-q")
        git(self.depot, "config", "user.email", "test@example.invalid")
        git(self.depot, "config", "user.name", "test")
        (self.depot / "README.md").write_text("base\n")
        plugin = self.depot / "plugins" / "plans-notion"
        (plugin / ".claude-plugin").mkdir(parents=True)
        (plugin / ".claude-plugin" / "plugin.json").write_text('{"name": "plans-notion", "version": "0.0.0"}\n')
        (plugin / "hooks").mkdir()

        def commande(nom: str) -> dict:
            return {"type": "command", "command": f"python3 ${{CLAUDE_PLUGIN_ROOT}}/hooks/{nom}"}

        hooks = {"hooks": {
            "SessionStart": [{"hooks": [commande("rappel_methode_hermes.py")]}],
            "PostToolUse": [{"matcher": "ExitPlanMode", "hooks": [commande("rappel_delegation.py")]},
                            {"matcher": "Read|Bash|Grep", "hooks": [commande("signaler_lecture_pilote.py")]},
                            {"matcher": "Bash", "hooks": [commande(HOOK_GARDE)]}]}}
        (plugin / "hooks" / "hooks.json").write_text(json.dumps(hooks, indent=2))
        git(self.depot, "add", "-A")
        git(self.depot, "commit", "-q", "-m", "base")
        self.base = git(self.depot, "rev-parse", "HEAD")

        self.plan = self.tmp / "plans" / NOM_PLAN
        self.plan.mkdir(parents=True)
        (self.plan / "plan.md").write_text("# Plan de test\n\n## Étape 1\n\nAjouter une ligne au README.\n")
        (self.plan / "base").write_text(self.base + "\n")

        self.sortie = self.tmp / "campagne"
        self.projets = self.tmp / "projets"
        self.projets.mkdir()
        self.obs = self.tmp / "obs"
        self.obs.mkdir()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self._ecrire_exe(self.bin / "claude", FAUX_CLAUDE.format(py=sys.executable, rappel=TEXTE_RAPPEL))
        self._ecrire_exe(self.bin / "ccusage", FAUX_CCUSAGE.format(py=sys.executable))

        env = {k: v for k, v in os.environ.items()
               if k not in ("GITHUB_ACTIONS", "EVALS_DEMANDE_PAR_BENJAMIN", "GITHUB_TOKEN", "GH_TOKEN",
                            "HERMES_SESSION")}
        env["PATH"] = str(self.bin) + os.pathsep + os.environ.get("PATH", "")
        env["FAKE_OBS"] = str(self.obs)
        env["FAKE_PROJETS"] = str(self.projets)
        env["EVALS_DEMANDE_PAR_BENJAMIN"] = "1"
        self.env = env

    def tearDown(self):
        self._tmp.cleanup()

    def _ecrire_exe(self, chemin: Path, texte: str) -> None:
        chemin.write_text(texte)
        chemin.chmod(0o755)

    def lancer(self, *args: str, bras: str = "cascade", plafond: str = "2.5", mode: str = "ok",
               env_plus: dict | None = None, sans_env: tuple = ()) -> subprocess.CompletedProcess:
        env = {k: v for k, v in self.env.items() if k not in sans_env}
        env["FAKE_MODE"] = mode
        env.update(env_plus or {})
        cmd = [sys.executable, str(SCRIPT), "--plan", str(self.plan), "--bras", bras,
               "--sortie", str(self.sortie), "--plugin-commit", self.base, "--depot", str(self.depot),
               "--projets", str(self.projets), "--claude", str(self.bin / "claude"), *args]
        if plafond is not None:
            cmd += ["--plafond", plafond]
        return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300)

    def observe(self, nom: str):
        return json.loads((self.obs / nom).read_text())

    def mesure(self, bras: str = "cascade") -> dict:
        return json.loads((self.sortie / NOM_PLAN / bras / "mesure.json").read_text())


class BrasSeul(Rejeu):

    def test_bras_seul_sans_rappel_de_delegation(self):
        # Panne : le bras seul reçoit les hooks qui poussent à déléguer, ou un de ses journaux porte le rappel
        # (la comparaison serait alors faussée). Le plugin figé doit être sans les trois hooks, et garder le reste ;
        # un rappel retrouvé dans le journal rend le bras invalide ; un sous-agent est interdit.
        r = self.lancer(bras="seul")
        self.assertEqual(r.returncode, 0, r.stderr)
        commandes = commandes_des_hooks(self.observe("hooks.json"))
        for h in HOOKS_RETIRES:
            self.assertFalse(any(h in c for c in commandes), f"hook {h} encore présent dans le bras seul")
        self.assertTrue(any(HOOK_GARDE in c for c in commandes), "retrait trop large : hook de garde absent")
        argv = self.observe("argv.json")
        i = argv.index("--disallowedTools")
        self.assertIn("Agent", argv[i + 1:i + 3])
        self.assertIn("Task", argv[i + 1:i + 3])
        self.assertTrue(self.mesure("seul")["valide"], self.mesure("seul")["raisons_invalide"])

        r = self.lancer(bras="seul", mode="rappel")
        self.assertEqual(r.returncode, 0, r.stderr)
        mesure = self.mesure("seul")
        self.assertFalse(mesure["valide"])
        self.assertTrue(any("délégation" in raison or TEXTE_RAPPEL in raison for raison in mesure["raisons_invalide"]),
                        mesure["raisons_invalide"])


class Plafond(Rejeu):

    def test_plafond_transmis(self):
        # Panne : un bras lancé sans le plafond de dépense (--max-budget-usd), ou avec une autre valeur.
        r = self.lancer(plafond="2.5")
        self.assertEqual(r.returncode, 0, r.stderr)
        argv = self.observe("argv.json")
        self.assertIn("--max-budget-usd", argv)
        self.assertEqual(argv[argv.index("--max-budget-usd") + 1], "2.5")
        self.assertEqual(self.mesure()["plafond"], 2.5)


class Garde(Rejeu):

    def test_refus_sans_accord_de_depense(self):
        # Panne : une éval payante qui part sans que Benjamin l'ait demandée. Pas de claude lancé.
        r = self.lancer(sans_env=("EVALS_DEMANDE_PAR_BENJAMIN",))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("EVALS_DEMANDE_PAR_BENJAMIN", r.stderr)
        self.assertFalse((self.obs / "argv.json").exists())

    def test_plafond_obligatoire_et_positif(self):
        # Panne : un bras sans plafond, ou à plafond nul, qui partirait sans limite de dépense.
        for valeur in (None, "0", "-1"):
            with self.subTest(plafond=valeur):
                r = self.lancer(plafond=valeur)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("--plafond", r.stderr)  # un refus pour une autre raison (script absent) ne compte pas
                self.assertFalse((self.obs / "argv.json").exists())


class Quota(Rejeu):

    def test_refus_de_quota_code_3_message_garde(self):
        # Panne : un refus de quota traité comme une réussite ou une erreur ordinaire : la campagne doit
        # s'arrêter (code 3), et le message du service doit rester tel quel dans la mesure et sur stderr.
        r = self.lancer(mode="quota")
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("You're out of extra usage", r.stderr)
        self.assertEqual(self.mesure()["quota_refuse"], "You're out of extra usage")
        self.assertFalse(self.mesure()["valide"])


class Diff(Rejeu):

    def test_diff_inclut_fichier_neuf(self):
        # Panne : un diff qui ne voit que les fichiers suivis (modifiés) et rate le fichier neuf du modèle ;
        # ou un diff qui embarque le plan copié à la racine, qui n'est pas le travail du bras.
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("PLAN-A-EXECUTER.md", self.observe("fichiers.json"))
        patch = (self.sortie / NOM_PLAN / "cascade" / "diff.patch").read_text()
        self.assertIn("+++ b/neuf.txt", patch)
        self.assertIn("+fait", patch)
        self.assertNotIn("PLAN-A-EXECUTER.md", patch)


class Interruption(Rejeu):

    def test_plafond_atteint_marque_interrompu(self):
        # Panne : un plafond atteint pris pour un refus de quota (code 3, campagne arrêtée) ou pour une réussite.
        # Le bras est noté interrompu, le script rend 0.
        r = self.lancer(mode="plafond")
        self.assertEqual(r.returncode, 0, r.stderr)
        mesure = self.mesure()
        self.assertTrue(mesure["interrompu_par_plafond"])
        self.assertFalse(mesure["quota_refuse"])


class BrasSeulSousAgent(Rejeu):

    def test_bras_seul_refuse_un_appel_de_sous_agent(self):
        # Panne : un bras seul qui a délégué malgré l'interdit (son journal porte un appel Agent) passe pour valide.
        r = self.lancer(bras="seul", mode="agent")
        self.assertEqual(r.returncode, 0, r.stderr)
        mesure = self.mesure("seul")
        self.assertFalse(mesure["valide"])
        self.assertTrue(any("sous-agent" in raison for raison in mesure["raisons_invalide"]),
                        mesure["raisons_invalide"])


class Mesure(Rejeu):

    def test_mesure_forme_modele_et_cout_de_cout_plan(self):
        # Panne : une mesure dont la forme dérive (juger.py la lit), un bras lancé avec le mauvais modèle ou effort,
        # ou un coût qui ne vient pas de cout-plan.py (le coût de la mesure doit être celui que cout-plan rend
        # pour la même session). Vérifie aussi l'arborescence de sortie et le retrait du worktree.
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        mesure = self.mesure()
        self.assertEqual(set(mesure), CLES_MESURE)
        self.assertEqual(mesure["plan"], NOM_PLAN)
        self.assertEqual(mesure["bras"], "cascade")
        self.assertEqual(mesure["modele"], "claude-sonnet-5-5")
        self.assertEqual(mesure["effort"], "medium")
        argv = self.observe("argv.json")
        self.assertEqual(argv[argv.index("--model") + 1], "claude-sonnet-5-5")
        self.assertEqual(argv[argv.index("--effort") + 1], "medium")
        self.assertEqual(mesure["commit_plugin"], self.base)
        self.assertEqual(mesure["code_claude"], 0)
        self.assertIsNone(mesure["erreur_cout"])
        self.assertGreater(mesure["cout_usd"], 0)

        cout = subprocess.run([sys.executable, str(COUT_PLAN), "--sessions", mesure["session_id"], "--json",
                               "--projets", str(self.projets)], capture_output=True, text=True, env=self.env,
                              timeout=120)
        self.assertEqual(cout.returncode, 0, cout.stderr)
        self.assertAlmostEqual(mesure["cout_usd"], json.loads(cout.stdout)["total_usd"], places=9)

        arbre = self.sortie / NOM_PLAN / "cascade"
        for nom in ("diff.patch", "claude.json", "mesure.json"):
            self.assertTrue((arbre / nom).is_file(), nom)
        self.assertTrue((arbre / "journal").is_dir())
        self.assertEqual(len(git(self.depot, "worktree", "list").splitlines()), 1, "worktree de rejeu non retiré")


class Hooks(Rejeu):

    def test_texte_de_hook_lu_ou_ecrit_n_invalide_pas_le_bras_seul(self):
        # Panne : le bras seul invalidé à tort parce qu'il a lu un fichier qui contient une phrase de hook
        # (scripts/test_hooks.py, lu par un plan) ou parce qu'il a écrit la phrase dans sa réponse. Seul le texte
        # qu'un hook injecte (attachment hook_additional_context) prouve que le hook a tourné.
        r = self.lancer(bras="seul", mode="lecture")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.mesure("seul")["valide"], self.mesure("seul")["raisons_invalide"])


class Skills(Rejeu):

    def test_bras_seul_refuse_un_skill_de_delegation(self):
        # Panne : le bras seul invoque un skill qui délègue (deleguer-a-haiku, executer-plan-notion) et reste valide.
        # Un skill sans rapport ne le rend pas invalide : l'interdit ne vise que ces deux-là.
        for nom in ("plans-notion:deleguer-a-haiku", "plans-notion:executer-plan-notion"):
            with self.subTest(skill=nom):
                r = self.lancer(bras="seul", mode="skill", env_plus={"FAKE_SKILL": nom})
                self.assertEqual(r.returncode, 0, r.stderr)
                mesure = self.mesure("seul")
                self.assertFalse(mesure["valide"])
                self.assertTrue(any(nom in raison for raison in mesure["raisons_invalide"]),
                                mesure["raisons_invalide"])
        r = self.lancer(bras="seul", mode="skill", env_plus={"FAKE_SKILL": "methode-de-travail:autre"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.mesure("seul")["valide"], self.mesure("seul")["raisons_invalide"])

    def test_consigne_du_bras_seul_nomme_les_deux_skills_interdits(self):
        # Panne : une consigne du bras seul qui ne nomme pas les deux skills à éviter : le bras les invoque, et
        # l'interdit ne tient plus que par le contrôle a posteriori.
        r = self.lancer(bras="seul")
        self.assertEqual(r.returncode, 0, r.stderr)
        consigne = (self.obs / "prompt.txt").read_text()
        self.assertIn("plans-notion:deleguer-a-haiku", consigne)
        self.assertIn("plans-notion:executer-plan-notion", consigne)


class Relecteur(Rejeu):

    def test_bras_cascade_sans_appel_au_relecteur_invalide(self):
        # Panne : un bras cascade qui n'a jamais lancé le relecteur (la relecture est forcée par le harnais) passe
        # pour valide.
        r = self.lancer(bras="cascade")
        self.assertEqual(r.returncode, 0, r.stderr)
        mesure = self.mesure("cascade")
        self.assertFalse(mesure["valide"])
        self.assertTrue(any("relecteur" in raison for raison in mesure["raisons_invalide"]), mesure["raisons_invalide"])

    def test_bras_cascade_avec_appel_au_relecteur_valide(self):
        # Panne : un bras cascade qui a bien relu est invalidé à tort (l'appel au relecteur ne serait pas reconnu).
        r = self.lancer(bras="cascade", mode="relecteur")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.mesure("cascade")["valide"], self.mesure("cascade")["raisons_invalide"])


class Cascade(Rejeu):

    def test_bras_cascade_garde_ses_hooks_outils_et_consigne(self):
        # Panne : trois mutations du bras cascade. Les hooks de délégation retirés aussi pour lui (il perd les
        # rappels de son montage), --disallowedTools posé aussi pour lui (il ne peut plus déléguer), ou la consigne
        # du bras seul donnée aux deux bras (il ne sait plus qu'il doit déléguer et relire).
        r = self.lancer(bras="cascade")
        self.assertEqual(r.returncode, 0, r.stderr)
        commandes = commandes_des_hooks(self.observe("hooks.json"))
        for h in HOOKS_RETIRES:
            self.assertTrue(any(h in c for c in commandes), f"hook {h} retiré à tort du bras cascade")
        self.assertNotIn("--disallowedTools", self.observe("argv.json"))
        consigne = (self.obs / "prompt.txt").read_text()
        self.assertIn("deleguer-a-haiku", consigne)
        self.assertIn("plans-notion:relecteur", consigne)
        self.assertNotIn("sans aucun sous-agent", consigne)


class PlanCommit(Rejeu):

    def test_plugin_commit_obligatoire(self):
        # Panne : un bras lancé sans --plugin-commit, qui prend origin/main au lancement. Si origin/main avance entre
        # deux bras, ils ne chargent pas le même plugin. Ici origin/main pointe sur un autre commit : le script doit
        # refuser avant de lancer claude.
        (self.depot / "README.md").write_text("autre\n")
        git(self.depot, "add", "-A")
        git(self.depot, "commit", "-q", "-m", "avance")
        git(self.depot, "update-ref", "refs/remotes/origin/main", "HEAD")
        cmd = [sys.executable, str(SCRIPT), "--plan", str(self.plan), "--bras", "cascade", "--plafond", "2.5",
               "--sortie", str(self.sortie), "--depot", str(self.depot), "--projets", str(self.projets),
               "--claude", str(self.bin / "claude")]
        r = subprocess.run(cmd, capture_output=True, text=True, env=self.env, timeout=300)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("--plugin-commit", r.stderr)
        self.assertFalse((self.obs / "argv.json").exists())


class Commits(Rejeu):

    def test_messages_de_commit_du_bras_gardes(self):
        # Panne : les messages de commit du bras perdus au rejeu. check_lecon_a_son_cas.py lit les lignes « Eval-cas: »
        # dans git log base..HEAD ; le bras qui committe doit laisser ces messages dans commits.txt, à côté du diff.
        r = self.lancer(mode="commit")
        self.assertEqual(r.returncode, 0, r.stderr)
        commits = (self.sortie / NOM_PLAN / "cascade" / "commits.txt").read_text(encoding="utf-8")
        self.assertIn("Eval-cas: aucun - test", commits)


class Permissions(Rejeu):

    def test_permission_bypass_seulement_sur_runner_jetable(self):
        # Panne : un lancement local (poste qui porte des secrets) en bypassPermissions, ou un runner de CI en
        # acceptEdits. bypassPermissions n'est permis que sur le runner jetable (GITHUB_ACTIONS=true).
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        argv = self.observe("argv.json")
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "acceptEdits")
        r = self.lancer(env_plus={"GITHUB_ACTIONS": "true"})
        self.assertEqual(r.returncode, 0, r.stderr)
        argv = self.observe("argv.json")
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "bypassPermissions")


if __name__ == "__main__":
    unittest.main()
