"""Tests du jeton automatique des actions lourdes (hook PreToolUse Bash + enveloppeur).

Deux pièces, deux familles de tests :

* le hook ``plugins/plans-notion/hooks/jeton_lourd.py`` reçoit sur stdin le JSON
  d'un appel Bash et rend soit rien (commande libre), soit une réécriture
  ``updatedInput`` qui enveloppe la commande lourde dans
  ``sous-jeton.sh`` (code 0 dans les deux cas) ; sur exception, il refuse (code 2,
  motif sur stderr), sauf si l'interrupteur d'urgence est présent ;
* l'enveloppeur ``skills/_partage/scripts/sous-jeton.sh`` prend le jeton de la
  machine, joue la commande, rend le jeton et son code de sortie. Tout code de
  ``etat-machine.py`` autre que 0, 3 et 4 le fait sortir en 75 sans jouer la commande.

Les attendus viennent du plan (D1 à D8), pas du code. Pour le hook : une suite
complète est enveloppée, une preuve ciblée ou une commande déjà sous jeton ne
l'est pas, le délai de l'outil Bash est fixé en avant-plan et laissé intact en
arrière-plan, et rtk, s'il est dans le PATH, fournit la commande intérieure.
Pour l'enveloppeur : le jeton se prend, se rend même après un échec, deux
enveloppes ne se chevauchent pas, une enveloppe dans une autre ne se bloque pas,
le plafond d'attente sort en code 75 sans jouer la commande.

Aucun test ne lit le vrai ``~/.local/state`` : chaque cas pose ``XDG_STATE_HOME``
et ``XDG_CONFIG_HOME`` dans un dossier jetable, et un profil machine d'une place.
Les attentes restent courtes (quelques secondes au plus).
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
PLUGIN = RACINE / "plugins" / "plans-notion"
HOOK = PLUGIN / "hooks" / "jeton_lourd.py"
SCRIPTS_PARTAGE = PLUGIN / "skills" / "_partage" / "scripts"
SOUS_JETON = SCRIPTS_PARTAGE / "sous-jeton.sh"
ETAT_MACHINE = SCRIPTS_PARTAGE / "etat-machine.py"
# Chemin de production de l'interrupteur d'urgence, écrit en dur dans le hook.
INTERRUPTEUR_PROD = "/etc/jeton-lourd/hors-service"

# PATH sans rtk : sur ce poste, rtk vit dans ~/.local/bin, absent de ce PATH.
CHEMIN_SANS_RTK = "/usr/bin:/bin"

# Commandes lourdes mais pas des suites unitaires : le hook les enveloppe sous jeton.
# Playwright l'est toujours, même avec un fichier ; un script de test lancé sur un fichier aussi.
LOURDS = [
    "npm run e2e",
    "yarn e2e",
    "pnpm run e2e",
    "npm run test:e2e",
    "npx playwright test a.spec.ts",
    "docker run x",
    "claude plugin eval plugins/plans-notion",
    "timeout 600 npx playwright test",
    "cd a && docker run x",
    # Un script de test lancé sur un fichier : preuve ciblée, mais sous jeton comme avant.
    "npm test -- src/a.test.ts",
    "pnpm run test src/a.test.ts",
]

# Suites unitaires complètes : le hook REFUSE (consigne de Benjamin du 2026-11-27).
SUITES_COMPLETES = [
    ".venv/bin/pytest",
    "pytest",
    "pytest -q",
    "pytest tests/",
    "pytest -q tests/",
    "pytest -m runtime tests/",
    "python3 -m pytest tests/",
    "timeout 600 pytest -q",
    "timeout 1200 pytest -q tests/",
    "uv run pytest",
    "FOO=1 pytest",
    "rtk pytest",
    "pytest -q 2>&1 | tail -5",
    "cd a && pytest",
    "echo ok; pytest -q tests/",
    "npm test",
    "npm run test:unit",
    "npx vitest run",
    "jest --config jest.config.js",
    "pytest --ignore tests/test_a.py",
    "pnpm run test",
    "pnpm test:unit",
    "pnpm run test:unit",
    "pnpm vitest run",
    "yarn vitest",
    "pnpm exec vitest run",
    "bun test",
    # Plusieurs cibles, dont un dossier : la suite entière est lancée.
    "pytest tests/ scripts/test_a.py",
    "pytest tests/test_a.py tests/",
    "pytest -m 'not e2e'",
    # Sous l'enveloppeur ou un shell : la suite intérieure est refusée aussi.
    "bash SOUS_JETON_ICI 'pytest -q tests/'",
    "PLANS_NOTION_ATTENTE_MAX=300 bash SOUS_JETON_ICI 'timeout 1200 pytest -q tests/'",
    "timeout 1200 bash SOUS_JETON_ICI 'pytest -q tests/'",
    "bash -c 'pytest -q tests/'",
    # Enchaînée après un séparateur derrière l'enveloppeur.
    "bash SOUS_JETON_ICI 'echo ok' && pytest -q tests/",
    "bash SOUS_JETON_ICI 'echo ok' ; npm test",
    "bash SOUS_JETON_ICI 'echo ok' | pytest",
]

# Commandes libres : le hook ne rend rien. Une preuve ciblée, une commande qui ne
# lance pas de suite, ou une commande qui commence par l'enveloppeur ou lancer.sh
# (la classe Epargne dit ce qui la sort de cette liste).
LIBRES = [
    "pytest scripts/test_a.py",
    "pytest -k x",
    "pytest a.py::t",
    "pytest --version",
    "pytest --collect-only",
    "grep pytest x.py",
    'git commit -m "pytest"',
    "cat > notes.md <<'EOF'\npytest -q\nEOF",
    "npx playwright install",
    "npx vitest run src/a.test.ts",
    "npm run build",
    "bash evals/outillage/lancer.sh un-plugin",
    "bash SOUS_JETON_ICI 'pytest -q tests/test_a.py'",
    "bash SOUS_JETON_ICI 'echo ok'",
    "timeout 600 pytest -q tests/test_a.py tests/test_b.py",
    "pytest tests/test_a.py::test_x",
    "pytest -k x tests/test_a.py",
    "npx vitest run -t nom src/a.test.ts",
    "python3 ETAT_MACHINE_ICI prendre e2e --plan X",
    # Un gestionnaire de paquets qui ne lance pas de suite : install, add, vitest sur un fichier.
    "pnpm install",
    "pnpm add -D vitest",
    "pnpm vitest run src/a.test.ts",
    "pnpm exec tsc --noEmit",
    # Option de vitest qui prend une valeur (--reporter verbose) : « verbose » n'est pas une cible.
    "npx vitest run --reporter verbose src/a.test.ts",
    # Options qui prennent une valeur : la valeur n'est pas une cible.
    "pytest -n 4 tests/test_a.py",
    "pytest tests/test_a.py -m 'not slow' -p no:cacheprovider",
    "pytest --tb short scripts/test_a.py",
    "pytest -o x=y scripts/test_a.py",
    "pytest --maxfail 1 scripts/test_a.py",
    # Redirections : ni le fd, ni l'opérateur, ni la cible du fichier ne sont des cibles.
    "pytest scripts/test_a.py 2>&1",
    "pytest scripts/test_a.py > x.log",
    "python3 -m pytest scripts/test_a.py",
]


def bash(commande: str, **champs) -> dict:
    """Le JSON qu'un appel Bash envoie au hook, avec ses autres champs éventuels."""
    return {"tool_name": "Bash", "tool_input": {"command": commande, **champs}}


def jouer(entree, chemin: str = CHEMIN_SANS_RTK) -> subprocess.CompletedProcess:
    """Lance le hook en vrai sous-processus, comme Claude Code, avec un PATH donné.

    Le hook journalise sa décision : sans isolation, chaque passage écrivait dans le
    vrai journal de l'utilisateur. Le journal part donc dans un dossier jetable.
    """
    brut = entree if isinstance(entree, str) else json.dumps(entree)
    env = {**os.environ, "PATH": chemin}
    env.pop("PLANS_NOTION_JETON_PID", None)
    with tempfile.TemporaryDirectory() as journal:
        env["PLANS_NOTION_JOURNAL_DIR"] = journal
        return subprocess.run([sys.executable, str(HOOK)], input=brut, capture_output=True,
                              text=True, timeout=30, env=env)


def faux_rtk(dossier: Path, corps: str) -> str:
    """Pose un faux ``rtk`` dans ``dossier`` ; rend le PATH qui le fait passer en premier."""
    dossier.mkdir(parents=True, exist_ok=True)
    rtk = dossier / "rtk"
    rtk.write_text("#!/bin/sh\n" + corps)
    rtk.chmod(0o755)
    return f"{dossier}:{CHEMIN_SANS_RTK}"


def copie_du_hook(base: Path, interrupteur: Path) -> Path:
    """Copie le plugin dans ``base`` avec l'interrupteur pointé sur ``interrupteur``.

    L'interrupteur n'a pas de variable d'environnement (une session pourrait s'en
    dispenser) : le test remplace la constante écrite dans la copie, jamais le vrai hook.
    """
    racine = base / "plugin"
    ignorer = shutil.ignore_patterns("__pycache__")
    shutil.copytree(PLUGIN / "hooks", racine / "hooks", ignore=ignorer)
    shutil.copytree(SCRIPTS_PARTAGE, racine / "skills" / "_partage" / "scripts", ignore=ignorer)
    cible = racine / "hooks" / "jeton_lourd.py"
    texte = cible.read_text()
    assert texte.count(f'"{INTERRUPTEUR_PROD}"') == 1, \
        "la constante de l'interrupteur d'urgence doit figurer une fois dans le hook"
    cible.write_text(texte.replace(f'"{INTERRUPTEUR_PROD}"', json.dumps(str(interrupteur))))
    return cible


def copie_de_l_enveloppeur(base: Path, interrupteur: Path) -> Path:
    """Copie le dossier des scripts de _partage, avec l'interrupteur de sous-jeton.sh remplacé.

    Même règle que pour le hook : aucune variable d'environnement, la constante est
    remplacée dans la copie. Le dossier entier part, car sous-jeton.sh lit etat-machine.py
    à côté de lui.
    """
    cible = base / "partage" / "scripts"
    shutil.copytree(SCRIPTS_PARTAGE, cible, ignore=shutil.ignore_patterns("__pycache__"))
    sous_jeton = cible / "sous-jeton.sh"
    texte = sous_jeton.read_text()
    assert texte.count(f'"{INTERRUPTEUR_PROD}"') == 1, \
        "la constante de l'interrupteur doit figurer une fois dans sous-jeton.sh"
    sous_jeton.write_text(texte.replace(f'"{INTERRUPTEUR_PROD}"', json.dumps(str(interrupteur))))
    return sous_jeton


# Un faux rtk qui réécrit « rewrite X » en « rtk X », comme la vraie réécriture pour pytest.
RTK_REECRIT = r'''if [ "$1" = rewrite ]; then shift; printf 'rtk %s\n' "$*"; exit 0; fi
exit 1
'''


class HookTestCase(unittest.TestCase):
    def reecriture(self, entree, chemin: str = CHEMIN_SANS_RTK) -> dict:
        """La réécriture rendue par le hook : code 0, PreToolUse, sans permissionDecision."""
        r = jouer(entree, chemin)
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertTrue(r.stdout.strip(), "une commande lourde doit être réécrite, pas laissée telle quelle")
        spec = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", spec,
                         "le hook réécrit sans décider de la permission (comme rtk)")
        return spec["updatedInput"]

    def assertEnveloppee(self, commande: str, *, interieur: str | None = None,
                         attente: str = "300", chemin: str = CHEMIN_SANS_RTK, **champs):
        """La commande est enveloppée : ``PLANS_NOTION_ATTENTE_MAX=<s> bash <sous-jeton> <intérieur>``."""
        maj = self.reecriture(bash(commande, **champs), chemin)
        jetons = shlex.split(maj["command"])
        self.assertEqual(jetons[:3], [f"PLANS_NOTION_ATTENTE_MAX={attente}", "bash", str(SOUS_JETON)],
                         msg=f"enveloppe attendue pour {commande!r} : {maj['command']!r}")
        self.assertEqual(len(jetons), 4, msg=f"l'intérieur doit être un seul argument : {jetons!r}")
        self.assertEqual(jetons[3], commande if interieur is None else interieur)
        return maj

    def assertLibre(self, entree, chemin: str = CHEMIN_SANS_RTK):
        r = jouer(entree, chemin)
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertEqual(r.stdout, "", "une commande libre n'est pas réécrite")


class DetectionLourd(HookTestCase):
    def test_une_action_lourde_qui_n_est_pas_une_suite_unitaire_est_enveloppee(self):
        for commande in LOURDS:
            with self.subTest(commande=commande):
                self.assertEnveloppee(commande)


class DetectionDansUneSubstitution(HookTestCase):
    """Bash exécute ``$(…)``, les accents graves et ``<(…)`` : une action lourde n'y échappe pas au jeton."""

    def test_une_action_lourde_dans_une_substitution_est_enveloppee(self):
        for commande in ('echo "$(npx playwright test)"',
                         "x=`npx playwright test`",
                         "echo $(docker run alpine)",
                         'echo "$(echo "$(npx playwright test)")"',
                         "diff <(npx playwright test) attendu.txt"):
            with self.subTest(commande=commande):
                self.assertEnveloppee(commande)

    def test_une_suite_complete_dans_une_substitution_est_refusee(self):
        r = jouer(bash('echo "$(npm test)"'))
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        spec = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(spec["permissionDecision"], "deny")

    def test_un_texte_que_bash_n_execute_pas_reste_libre(self):
        for commande in ("echo '$(npx playwright test)'",
                         "ls # $(npx playwright test)",
                         "git commit -m \"$(cat <<'EOF'\nrelance `npx playwright test` et $(pytest)\nEOF\n)\"",
                         "cat <<'EOF' > note.md\n$(npx playwright test)\nEOF",
                         'echo "$(date)"'):
            with self.subTest(commande=commande):
                self.assertLibre(bash(commande))


class RefusSuiteComplete(HookTestCase):
    """Une suite unitaire complète est refusée (deny), jamais mise sous jeton."""

    MOTIF = ("Suite complète refusée sur le VPS (consigne de Benjamin) : lance seulement les "
             "fichiers de tests touchés, ex. pytest -q tests/test_x.py ; la CI fait la preuve complète.")

    def refus(self, commande: str, **champs):
        r = jouer(bash(commande, **champs))
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertTrue(r.stdout.strip(), f"{commande!r} doit être refusée, pas laissée libre")
        spec = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "PreToolUse")
        self.assertEqual(spec["permissionDecision"], "deny", msg=commande)
        self.assertEqual(spec["permissionDecisionReason"], self.MOTIF)
        self.assertNotIn("updatedInput", spec, "un refus ne réécrit rien")

    def test_chaque_suite_complete_est_refusee(self):
        for commande in SUITES_COMPLETES:
            commande = commande.replace("SOUS_JETON_ICI", str(SOUS_JETON))
            with self.subTest(commande=commande):
                self.refus(commande)

    def test_le_refus_vaut_en_arriere_plan(self):
        self.refus("pytest -q tests/", run_in_background=True)

    def test_playwright_docker_et_eval_ne_sont_pas_refuses(self):
        for commande in ("npx playwright test", "docker run x", "claude plugin eval p"):
            with self.subTest(commande=commande):
                self.assertEnveloppee(commande)

    def test_une_suite_collee_a_un_dollar_apostrophe_vide_est_refusee(self):
        # Panne attrapée : « $'' » vide est lu par shlex comme le mot « $ » suivi de « pytest » ;
        # la suite devient « $pytest », qui n'est pas pytest, et passait sans jeton ni refus.
        self.refus("$''pytest -q tests/")

    def test_une_suite_apres_un_commentaire_est_refusee(self):
        # Panne attrapée : shlex avale le saut de ligne qui suit « # » ; la suite de la ligne
        # suivante n'était plus une commande et passait sans refus.
        self.refus("echo x # y\npytest -q tests/")

    def test_une_suite_apres_un_diese_colle_a_un_mot_est_refusee(self):
        # Panne attrapée : « a#b » fait lire un commentaire à shlex, qui avale « ; pytest ».
        self.refus("echo a#b; pytest -q tests/")

    def test_l_interrupteur_d_urgence_laisse_passer_la_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            interrupteur = base / "hors-service"
            interrupteur.write_text("")
            hook = copie_du_hook(base, interrupteur)
            r = subprocess.run([sys.executable, str(hook)], input=json.dumps(bash("pytest -q tests/")),
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, msg=r.stderr)
            self.assertEqual(r.stdout, "")
            self.assertIn("interrupteur", r.stderr)


class DetectionLibre(HookTestCase):
    def test_une_preuve_ciblee_ou_une_commande_sous_jeton_ou_sans_suite_passe(self):
        libres = [c.replace("SOUS_JETON_ICI", str(SOUS_JETON))
                  .replace("ETAT_MACHINE_ICI", str(ETAT_MACHINE)) for c in LIBRES]
        for commande in libres:
            with self.subTest(commande=commande):
                self.assertLibre(bash(commande))


class Reecriture(HookTestCase):
    def test_avant_plan_sans_delai_recu_fixe_le_delai_a_dix_minutes_et_le_plafond_a_300(self):
        maj = self.assertEnveloppee("npx playwright test")
        self.assertEqual(maj["timeout"], 600000)

    def test_avant_plan_avec_un_delai_de_deux_minutes_le_releve_a_dix_minutes(self):
        maj = self.assertEnveloppee("npx playwright test", timeout=120000)
        self.assertEqual(maj["timeout"], 600000, "une suite lourde au délai de 2 min serait tuée")

    def test_run_in_background_faux_reste_en_avant_plan(self):
        # En plus du plan : attrape une détection qui lit la présence de la clé
        # run_in_background et non sa valeur (false compterait alors comme arrière-plan).
        maj = self.assertEnveloppee("npx playwright test", run_in_background=False, timeout=120000)
        self.assertEqual(maj["timeout"], 600000)

    def test_arriere_plan_garde_le_delai_de_l_appelant_et_plafonne_l_attente_a_1800(self):
        maj = self.assertEnveloppee("npx playwright test", attente="1800", run_in_background=True,
                                    timeout=120000)
        self.assertEqual(maj["timeout"], 120000, "en arrière-plan, le délai de l'outil reste intact")

    def test_les_autres_champs_de_tool_input_sont_recopies(self):
        # updatedInput remplace tout l'objet : les champs non modifiés doivent revenir.
        maj = self.assertEnveloppee("npx playwright test", description="Suite complète", timeout=120000)
        self.assertEqual(maj["description"], "Suite complète")
        self.assertEqual(set(maj), {"command", "description", "timeout"})

    def test_rtk_dans_le_path_fournit_la_commande_interieure(self):
        # rtk lit la commande et rend sa réécriture ; c'est elle qui est enveloppée (D7).
        with tempfile.TemporaryDirectory() as tmp:
            chemin = faux_rtk(Path(tmp) / "bin", RTK_REECRIT)
            self.assertEnveloppee("npx playwright test", interieur="rtk npx playwright test", chemin=chemin)

    def test_rtk_en_echec_ou_muet_garde_la_commande_d_origine(self):
        # En plus du plan, au repli de D7 : un rtk qui échoue ou ne rend rien ne doit
        # pas vider la commande intérieure (sinon la suite ne part pas du tout).
        cas = {
            "rtk en échec": 'echo "erreur" >&2\nexit 1\n',
            "rtk muet": "exit 0\n",
        }
        for nom, corps in cas.items():
            with self.subTest(cas=nom), tempfile.TemporaryDirectory() as tmp:
                chemin = faux_rtk(Path(tmp) / "bin", corps)
                self.assertEnveloppee("npx playwright test", interieur="npx playwright test", chemin=chemin)


class EntreeIllisible(HookTestCase):
    """Une exception du hook refuse la commande (code 2) ; un autre outil reste libre."""

    def test_json_illisible_refuse_la_commande_en_le_disant(self):
        # Panne : l'ancien fail-open laissait partir une suite lourde sans jeton sur une
        # exception. Le refus est explicite : code 2, motif sur stderr, rien sur stdout.
        r = jouer("{pas du json")
        self.assertEqual(r.returncode, 2, msg=r.stderr)
        self.assertEqual(r.stdout, "", "un refus ne réécrit rien")
        self.assertIn("refus", r.stderr, "le motif du refus doit sortir sur stderr")

    def test_un_outil_autre_que_bash_passe_meme_si_son_texte_cite_pytest(self):
        self.assertLibre({"tool_name": "Read", "tool_input": {"command": "pytest -q"}})


class Epargne(HookTestCase):
    """Un enveloppeur en tête ne sort pas une suite de la réécriture ; le nom cité ne suffit pas."""

    def test_un_commentaire_qui_cite_lancer_sh_ne_protege_pas_une_suite(self):
        # Panne : l'épargne par simple présence du nom dans la commande laisse une suite
        # complète sans jeton, dès qu'un commentaire ou une chaîne cite lancer.sh.
        self.assertEnveloppee("npx playwright test # lancer.sh")

    def test_une_suite_enchainee_apres_un_sous_jeton_est_reecrite(self):
        # Panne : l'épargne qui couvre tout le reste de la ligne. Une suite après « && »,
        # « ; » ou « | » n'est pas sous jeton quand le premier mot est l'enveloppeur.
        for sep in ("&&", ";", "|"):
            with self.subTest(separateur=sep):
                commande = f"bash {shlex.quote(str(SOUS_JETON))} 'echo ok' {sep} docker run x"
                self.assertEnveloppee(commande)

    def test_un_commentaire_qui_cite_une_suite_ne_la_declenche_pas(self):
        # Garde : ce qui suit « # » est un commentaire pour bash ; la commande reste libre.
        self.assertLibre(bash("echo x # pytest -q tests/"))


class Segmentation(HookTestCase):
    """Une commande que shlex ne découpe pas (ex. $'…') n'est refusée que si elle porte une suite."""

    def test_une_commande_bash_valide_que_shlex_ne_decoupe_pas_passe(self):
        # Panne : l'exception de découpage refusait toute commande valide, même sans suite
        # (régression du refus sur exception). printf $'a\'b' est du bash valide.
        self.assertLibre(bash("printf $'a\\'b'"))

    def test_la_meme_commande_suivie_d_une_suite_est_refusee_pour_non_decoupage(self):
        # Panne : une suite cachée derrière un découpage impossible passerait sans jeton.
        # Le refus porte le motif « non découpable », pour le distinguer d'une autre exception.
        # Entrée non découpable pour shlex : « 'a\' » se ferme, la citation suivante ne l'est pas.
        # (« $'a\'b' » se décode désormais, il ne tombe plus sur ce repli.)
        r = jouer(bash("printf 'a\\'b'; pytest -q tests/"))
        self.assertEqual(r.returncode, 2, msg=r.stderr)
        self.assertEqual(r.stdout, "", "un refus ne réécrit rien")
        self.assertIn("découpable", r.stderr, "le motif doit dire que la commande n'a pu être découpée")


class Interrupteur(HookTestCase):
    """L'interrupteur d'urgence : sa présence laisse passer, et le dit sur stderr."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.interrupteur = self.base / "hors-service"
        self.interrupteur.write_text("")
        self.hook = copie_du_hook(self.base, self.interrupteur)

    def jouer_copie(self, entree) -> subprocess.CompletedProcess:
        brut = entree if isinstance(entree, str) else json.dumps(entree)
        return subprocess.run([sys.executable, str(self.hook)], input=brut,
                              capture_output=True, text=True, timeout=30)

    def test_interrupteur_present_la_commande_part_et_l_avertissement_sort(self):
        # Panne : sans interrupteur, la suite serait réécrite sous jeton. Présent, elle
        # part telle quelle, et la sortie d'erreur dit pourquoi.
        r = self.jouer_copie(bash("pytest -q"))
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertEqual(r.stdout, "", "l'interrupteur laisse la commande telle quelle")
        self.assertIn("interrupteur", r.stderr)

    def test_interrupteur_present_une_exception_passe_et_le_dit(self):
        # Panne : avec l'interrupteur, une exception du hook ne refuse plus rien, mais
        # le laisser-passer doit se voir sur stderr (sans quoi il est silencieux).
        r = self.jouer_copie("{pas du json")
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertIn("interrupteur", r.stderr)




class EnveloppeurTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.marque = self.base / "joue.txt"
        # Une place, et des seuils qui ne saturent jamais : seule la prise compte.
        self.profil = self.base / "profil.json"
        self.profil.write_text(json.dumps(
            {"places_lourdes": 1, "seuil_mem_disponible_ko": 0, "seuil_mem_full_avg60": 100}))
        self.env = {**os.environ,
                    "XDG_STATE_HOME": str(self.base / "etat"),
                    "XDG_CONFIG_HOME": str(self.base / "config"),
                    "PLANS_NOTION_MACHINE_PROFIL": str(self.profil),
                    "PLANS_NOTION_ATTENTE_MAX": "20",
                    "PLANS_NOTION_ATTENTE_PALIER": "1",
                    "PLANS_NOTION_ATTENTE_SATUREE": "1"}
        self.env.pop("PLANS_NOTION_JETON_PID", None)

    def enveloppe(self, commande: str, env: dict | None = None, timeout: int = 90):
        return subprocess.run(["bash", str(SOUS_JETON), commande], capture_output=True,
                              text=True, env=env or self.env, timeout=timeout)

    def etat(self, *args: str, env: dict | None = None):
        return subprocess.run([sys.executable, str(ETAT_MACHINE), *args], capture_output=True,
                              text=True, env=env or self.env, timeout=30)

    def qui(self) -> str:
        return self.etat("qui").stdout.strip()

    def tenir_le_jeton(self) -> subprocess.Popen:
        """Un détenteur vivant (un ``sleep``) qui prend l'unique place, hors de l'enveloppe."""
        tenant = subprocess.Popen(["sleep", "60"])
        self.addCleanup(lambda: (tenant.kill(), tenant.wait()))
        pris = self.etat("prendre", "tenue", "--plan", "Tenu ailleurs", "--pid", str(tenant.pid))
        self.assertEqual(pris.returncode, 0, msg=pris.stderr)
        return tenant


class Enveloppeur(EnveloppeurTestCase):
    def test_la_prise_est_annoncee_sur_la_sortie_d_erreur(self):
        r = self.enveloppe("true")
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertIn("jeton pris", r.stderr)

    def test_le_code_de_la_commande_est_rendu_et_le_jeton_rendu_apres_un_echec(self):
        r = self.enveloppe("exit 7")
        self.assertEqual(r.returncode, 7, msg=r.stderr)
        self.assertEqual(self.qui(), "libre", "le jeton doit être rendu même après un échec")

    def test_deux_enveloppees_en_parallele_ne_se_chevauchent_pas(self):
        # Chaque commande note son début et sa fin ; avec une place, la seconde ne
        # démarre qu'après la fin de la première.
        commande = "date +%s.%N; sleep 1; date +%s.%N"
        procs = [subprocess.Popen(["bash", str(SOUS_JETON), commande], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=self.env)
                 for _ in range(2)]
        intervalles = []
        for p in procs:
            sortie, erreur = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0, msg=erreur)
            debut, fin = (float(x) for x in sortie.split())
            intervalles.append((debut, fin))
        (_, fin_1), (debut_2, _) = sorted(intervalles)
        self.assertGreaterEqual(debut_2, fin_1,
                                "la seconde enveloppée a démarré pendant la première")

    def test_une_enveloppe_dans_une_autre_ne_reprend_pas_le_jeton(self):
        # L'intérieur est une enveloppe : elle voit le jeton tenu par la première et
        # ne se bloque pas elle-même. Sans cette règle, elle attendrait le plafond de 20 s.
        commande = f"bash {shlex.quote(str(SOUS_JETON))} {shlex.quote('echo interieur')}"
        debut = time.monotonic()
        r = self.enveloppe(commande)
        duree = time.monotonic() - debut
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertIn("interieur", r.stdout)
        self.assertLess(duree, 15, "l'enveloppe intérieure a attendu son propre jeton")

    def test_un_prendre_dans_l_enveloppe_est_accorde_sans_nouvelle_entree(self):
        # Un enfant bash du détenteur (son PID n'est pas le détenteur) fait « prendre » :
        # l'ancêtre tient déjà le jeton, la prise est accordée.
        interieur = (f"{shlex.quote(sys.executable)} {shlex.quote(str(ETAT_MACHINE))} "
                     "prendre dedans --plan Dedans --pid $$")
        commande = f"bash -c {shlex.quote(interieur)}"
        debut = time.monotonic()
        r = self.enveloppe(commande)
        duree = time.monotonic() - debut
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertIn("accordé", r.stdout)
        self.assertLess(duree, 15, "la prise intérieure a attendu le jeton qu'elle tenait")

    def test_le_plafond_atteint_sort_en_75_en_citant_le_detenteur_sans_jouer_la_commande(self):
        tenant = self.tenir_le_jeton()
        env = {**self.env, "PLANS_NOTION_ATTENTE_MAX": "2"}
        r = self.enveloppe(f"touch {shlex.quote(str(self.marque))}", env=env)
        self.assertEqual(r.returncode, 75, msg=r.stderr)
        self.assertIn(str(tenant.pid), r.stderr, "le refus doit citer le PID du détenteur")
        self.assertFalse(self.marque.exists(), "sans jeton, la commande n'est pas jouée")
        self.assertIn(str(tenant.pid), self.qui(), "le détenteur n'a pas été dérangé")

    @unittest.skipUnless(os.path.exists("/proc/meminfo"),
                         "la saturation se lit dans /proc (Linux) : sans /proc, la mesure est ignorée et le jeton est pris")
    def test_machine_saturee_attend_puis_sort_en_75_sans_refus_immediat(self):
        profil = self.base / "saturee.json"
        profil.write_text(json.dumps({"places_lourdes": 1,
                                      "seuil_mem_disponible_ko": 1_000_000_000_000,
                                      "seuil_mem_full_avg60": 100}))
        env = {**self.env, "PLANS_NOTION_MACHINE_PROFIL": str(profil),
               "PLANS_NOTION_ATTENTE_MAX": "3"}
        debut = time.monotonic()
        r = self.enveloppe(f"touch {shlex.quote(str(self.marque))}", env=env)
        duree = time.monotonic() - debut
        self.assertEqual(r.returncode, 75, msg=r.stderr)
        self.assertGreaterEqual(duree, 2.0, "une machine saturée s'attend, elle ne refuse pas sur le champ")
        self.assertFalse(self.marque.exists(), "sans jeton, la commande n'est pas jouée")

    def test_pid_du_jeton_vivant_dans_l_environnement_evite_la_prise(self):
        tenant = self.tenir_le_jeton()
        env = {**self.env, "PLANS_NOTION_JETON_PID": str(tenant.pid),
               "PLANS_NOTION_ATTENTE_MAX": "2"}
        r = self.enveloppe("echo passe", env=env)
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertIn("passe", r.stdout)
        self.assertNotIn("jeton pris", r.stderr, "le PID du jeton est vivant : pas de prise")
        self.assertIn(str(tenant.pid), self.qui())

    def test_pid_du_jeton_mort_dans_l_environnement_ne_bloque_pas_la_prise(self):
        # En plus du plan : attrape une garde qui testerait la présence de la variable
        # au lieu de la vie du PID ; un PID mort ne tient pas le jeton.
        mort = subprocess.Popen(["true"])
        mort.wait()
        env = {**self.env, "PLANS_NOTION_JETON_PID": str(mort.pid)}
        r = self.enveloppe("echo passe", env=env)
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertIn("jeton pris", r.stderr, "un PID mort ne vaut pas jeton déjà tenu")


class InterrupteurDuWrapper(EnveloppeurTestCase):
    """sous-jeton.sh lit le même interrupteur que le hook, et ne le déplace par aucune variable."""

    def setUp(self):
        super().setUp()
        self.interrupteur = self.base / "hors-service"
        self.interrupteur.write_text("")
        self.sous_jeton = copie_de_l_enveloppeur(self.base, self.interrupteur)
        self.casse = self.base / "casse.json"
        self.casse.write_text('{"places_lourdes": 4,')  # profil invalide : 75 sans interrupteur

    def enveloppe_copie(self, commande: str, env: dict):
        return subprocess.run(["bash", str(self.sous_jeton), commande], capture_output=True,
                              text=True, env=env, timeout=90)

    def test_interrupteur_present_la_commande_part_sans_jeton_et_le_dit(self):
        # Panne : sans interrupteur lu par l'enveloppeur, un profil cassé bloque la commande
        # même quand Benjamin a levé l'interrupteur d'urgence.
        env = {**self.env, "PLANS_NOTION_MACHINE_PROFIL": str(self.casse)}
        r = self.enveloppe_copie(f"touch {shlex.quote(str(self.marque))}", env)
        self.assertEqual(r.returncode, 0, msg=r.stderr)
        self.assertTrue(self.marque.exists(), "l'interrupteur laisse la commande être jouée")
        self.assertIn("interrupteur", r.stderr, "le passage sans jeton doit se dire sur stderr")

    def test_une_variable_d_environnement_ne_deplace_pas_l_interrupteur(self):
        # Garde : une variable de chemin ne doit pas permettre de se dispenser du jeton.
        # Un fichier à un chemin posé par variable n'est pas l'interrupteur : le profil cassé
        # sort toujours en 75.
        ailleurs = self.base / "ailleurs"
        ailleurs.write_text("")
        env = {**self.env, "PLANS_NOTION_MACHINE_PROFIL": str(self.casse),
               "PLANS_NOTION_INTERRUPTEUR": str(ailleurs),
               "JETON_LOURD_INTERRUPTEUR": str(ailleurs)}
        sous_jeton_sans = copie_de_l_enveloppeur(self.base / "sans", self.base / "absent")
        r = subprocess.run(["bash", str(sous_jeton_sans), f"touch {shlex.quote(str(self.marque))}"],
                           capture_output=True, text=True, env=env, timeout=90)
        self.assertEqual(r.returncode, 75, msg=r.stderr)
        self.assertFalse(self.marque.exists(), "sans jeton, la commande n'est pas jouée")


class Repli(EnveloppeurTestCase):
    """Sans jeton pris pour une raison qui n'est pas la file, la commande ne part pas (75)."""

    def test_profil_invalide_sort_en_75_sans_jouer_la_commande(self):
        # Panne : le fail-open laissait partir la commande sans jeton sur un profil cassé.
        casse = self.base / "casse.json"
        casse.write_text('{"places_lourdes": 4,')
        env = {**self.env, "PLANS_NOTION_MACHINE_PROFIL": str(casse)}
        r = self.enveloppe(f"touch {shlex.quote(str(self.marque))}", env=env)
        self.assertEqual(r.returncode, 75, msg=r.stderr)
        self.assertFalse(self.marque.exists(), "sans jeton, la commande n'est pas jouée")
        self.assertIn("profil", r.stderr, "le refus doit dire pourquoi le jeton n'a pas été pris")
        self.assertIn(INTERRUPTEUR_PROD, r.stderr, "le refus rappelle l'interrupteur d'urgence")

    def test_etat_machine_absent_sort_en_75_sans_jouer_la_commande(self):
        # Panne : sans etat-machine.py, python3 échoue ; le fail-open laissait partir la commande.
        dossier = self.base / "sans_etat"
        dossier.mkdir()
        copie = dossier / "sous-jeton.sh"
        shutil.copy(SOUS_JETON, copie)
        r = subprocess.run(["bash", str(copie), f"touch {shlex.quote(str(self.marque))}"],
                           capture_output=True, text=True, env=self.env, timeout=90)
        self.assertEqual(r.returncode, 75, msg=r.stderr)
        self.assertFalse(self.marque.exists(), "sans jeton, la commande n'est pas jouée")
        self.assertIn("etat-machine", r.stderr, "le refus doit nommer le script manquant")

    def test_code_inattendu_d_etat_machine_sort_en_75(self):
        # Panne : tout code hors 0, 3, 4 (ici 1, et 5 = verrou inaccessible) était traité
        # en fail-open. Un etat-machine factice rend le code voulu, sans logique à lui.
        for code in (1, 5):
            with self.subTest(code=code):
                dossier = self.base / f"factice{code}"
                dossier.mkdir()
                shutil.copy(SOUS_JETON, dossier / "sous-jeton.sh")
                (dossier / "etat-machine.py").write_text(f"import sys\nsys.exit({code})\n")
                marque = self.base / f"joue{code}.txt"
                r = subprocess.run(["bash", str(dossier / "sous-jeton.sh"),
                                    f"touch {shlex.quote(str(marque))}"],
                                   capture_output=True, text=True, env=self.env, timeout=90)
                self.assertEqual(r.returncode, 75, msg=r.stderr)
                self.assertFalse(marque.exists(), "sans jeton, la commande n'est pas jouée")
                self.assertIn(f"code {code}", r.stderr, "la cause (le code rendu) doit sortir")
                self.assertIn(INTERRUPTEUR_PROD, r.stderr, "le refus rappelle l'interrupteur")


class RefusSansConsigneDeCreer(EnveloppeurTestCase):
    """Un refus ne dit pas à la session de créer l'interrupteur : il est à Benjamin."""

    def test_le_refus_ne_dit_pas_a_la_session_de_creer_l_interrupteur(self):
        # Panne attrapée : une session qui contourne le jeton en créant l'interrupteur ellemême
        # (en root), parce que le refus le lui proposait. Les deux refus sont vus : celui du
        # hook sur exception, et celui de sous-jeton.sh sur un profil cassé.
        casse = self.base / "casse.json"
        casse.write_text('{"places_lourdes": 4,')
        env = {**self.env, "PLANS_NOTION_MACHINE_PROFIL": str(casse)}
        refus = {
            "hook": jouer("{pas du json").stderr,
            "sous-jeton": self.enveloppe(f"touch {shlex.quote(str(self.marque))}", env=env).stderr,
        }
        for nom, sortie in refus.items():
            with self.subTest(refus=nom):
                self.assertNotIn("créer", sortie, msg=sortie)
                self.assertNotIn("root", sortie, msg=sortie)
                self.assertIn("Benjamin", sortie, "le refus dit à qui appartient l'interrupteur")


# Faux outils : la commande jouée sous l'enveloppe ne lance rien de réel.
FAUX_OUTIL = "#!/bin/sh\nexit 0\n"
# Faux etat-machine.py : note chaque appel (argv en JSON) dans le fichier de PLANS_TEST_ARGV,
# et rend 0 à tout, pour que sous-jeton.sh joue la commande.
FAUX_ETAT_MACHINE = '''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["PLANS_TEST_ARGV"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
'''


class PremierePlaceTestCase(HookTestCase):
    def prise_jouee(self, commande: str, cwd: str) -> list[str]:
        """L'argv de ``prendre`` quand le hook réécrit la commande et que l'enveloppe la joue.

        Le hook reçoit le ``cwd`` de la session dans son JSON, comme Claude Code l'envoie. La
        réécriture est ensuite jouée par une copie de sous-jeton.sh dont etat-machine.py est
        un faux qui note ses appels. Le test ne fixe ni la forme de la réécriture ni le nom
        d'une variable : seul l'appel ``prendre`` reçu compte.
        """
        entree = {"tool_name": "Bash", "tool_input": {"command": commande}, "cwd": cwd}
        maj = self.reecriture(entree)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            sous = copie_de_l_enveloppeur(base, base / "hors-service")
            (sous.parent / "etat-machine.py").write_text(FAUX_ETAT_MACHINE)
            bin_ = base / "bin"
            bin_.mkdir()
            for nom in ("docker", "npx"):
                (bin_ / nom).write_text(FAUX_OUTIL)
                (bin_ / nom).chmod(0o755)
            jouee = maj["command"].replace(str(SOUS_JETON), str(sous))
            self.assertEqual(jouee.count(str(sous)), 1, msg=maj["command"])
            journal = base / "appels.jsonl"
            env = {**os.environ, "PATH": f"{bin_}:/usr/bin:/bin", "PLANS_TEST_ARGV": str(journal)}
            env.pop("PLANS_NOTION_JETON_PID", None)
            r = subprocess.run(["bash", "-c", jouee], capture_output=True, text=True, env=env,
                               cwd=base, timeout=60)
            appels = ([json.loads(ligne) for ligne in journal.read_text().splitlines()]
                      if journal.exists() else [])
        prises = [a for a in appels if a[:1] == ["prendre"]]
        self.assertEqual(len(prises), 1, msg=f"une prise attendue, reçu {appels!r}\n{r.stderr}")
        return prises[0]


class PremierePlaceDocker(PremierePlaceTestCase):
    def test_une_commande_docker_prend_la_premiere_place_et_une_suite_hors_docker_non(self):
        # Panne attrapée : la famille docker non reconnue (la prise de la seconde place reste
        # alors ouverte à un docker run) ; ou l'option posée sur toute commande lourde, ce
        # que l'on vérifie avec un playwright lancé depuis un dossier ordinaire.
        with self.subTest(commande="docker run x"):
            self.assertIn("--premiere-place", self.prise_jouee("docker run x", "/home/ubuntu"))
        with self.subTest(commande="/usr/bin/docker run x"):
            self.assertIn("--premiere-place",
                          self.prise_jouee("/usr/bin/docker run x", "/home/ubuntu"))
        with self.subTest(commande="npx playwright test"):
            self.assertNotIn("--premiere-place",
                             self.prise_jouee("npx playwright test a.spec.ts", "/home/ubuntu/repos"))


class PremierePlaceSrvData(PremierePlaceTestCase):
    def test_une_commande_sous_srv_data_prend_la_premiere_place_et_un_prefixe_trompeur_non(self):
        # Panne attrapée : le cwd de la session ignoré (rien ne part sous /srv/data) ; ou une
        # comparaison de chaînes sans frontière de dossier, qui prendrait /srv/database ou /srv.
        for cwd in ("/srv/data/projet", "/srv/data"):
            with self.subTest(cwd=cwd):
                self.assertIn("--premiere-place",
                              self.prise_jouee("npx playwright test a.spec.ts", cwd))
        for cwd in ("/srv/database", "/srv", "/home/ubuntu/repos"):
            with self.subTest(cwd=cwd):
                self.assertNotIn("--premiere-place",
                                 self.prise_jouee("npx playwright test a.spec.ts", cwd))


if __name__ == "__main__":
    unittest.main()
