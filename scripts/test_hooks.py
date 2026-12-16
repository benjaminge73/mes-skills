"""Tests des hooks ``PreToolUse`` du plugin plans-notion.

Chaque hook est lancé en vrai sous-processus, avec un JSON figé sur stdin,
comme Claude Code le fait : on observe le code de sortie et le message.
Contrat : refus = code 2 et motif sur stderr ; permis = code 0 sans sortie ;
entrée illisible = code 0 (un garde-fou cassé ne bloque aucune session).
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import controle_hooks_neutres  # noqa: E402

HOOKS = Path(__file__).resolve().parents[1] / "plugins" / "plans-notion" / "hooks"
OUTIL_UPDATE = "mcp__claude_ai_Notion__notion-update-page"
OUTIL_CREATE = "mcp__claude_ai_Notion__notion-create-pages"


def jouer(script: str, entree) -> subprocess.CompletedProcess:
    brut = entree if isinstance(entree, str) else json.dumps(entree)
    return subprocess.run([sys.executable, str(HOOKS / script)], input=brut,
                          capture_output=True, text=True, timeout=30)


def bash(commande: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": commande}}


def exit_plan_mode(plan: str) -> dict:
    return {"tool_name": "ExitPlanMode", "tool_input": {"plan": plan}}


def entree_fichier_de_plan(chemin: str) -> dict:
    return {"tool_name": "ExitPlanMode", "tool_input": {"planFilePath": chemin}}


JOURNAL_VARIABLE = "PLANS_NOTION_JOURNAL_DIR"
# Wrapper : le chargement de journal-hooks.py lève (panne simulée), puis le hook joue comme
# Claude Code le ferait. Le motif teste le nom du fichier : le chemin du dépôt contient « journal ».
WRAPPER_JOURNAL_CASSE = """
import importlib.util, runpy, sys
_chargement = importlib.util.spec_from_file_location
def _casse(nom, emplacement, *args, **kwargs):
    if str(emplacement).endswith("journal-hooks.py"):
        raise OSError("journal indisponible (panne simulée)")
    return _chargement(nom, emplacement, *args, **kwargs)
importlib.util.spec_from_file_location = _casse
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
_VARIABLE_AVANT = None
_JOURNAL_DU_MODULE = None


def setUpModule():
    """Aucun test de ce fichier n'écrit dans le vrai journal : la variable pointe un dossier jetable."""
    global _VARIABLE_AVANT, _JOURNAL_DU_MODULE
    _VARIABLE_AVANT = os.environ.get(JOURNAL_VARIABLE)
    _JOURNAL_DU_MODULE = tempfile.TemporaryDirectory(prefix="journal-module-")
    os.environ[JOURNAL_VARIABLE] = _JOURNAL_DU_MODULE.name


def tearDownModule():
    _restaurer_variable(_VARIABLE_AVANT)
    _JOURNAL_DU_MODULE.cleanup()


def _restaurer_variable(valeur_avant):
    if valeur_avant is None:
        os.environ.pop(JOURNAL_VARIABLE, None)
    else:
        os.environ[JOURNAL_VARIABLE] = valeur_avant


def jouer_journal_casse(script: str, entree) -> subprocess.CompletedProcess:
    brut = entree if isinstance(entree, str) else json.dumps(entree)
    return subprocess.run([sys.executable, "-c", WRAPPER_JOURNAL_CASSE, str(HOOKS / script)],
                          input=brut, capture_output=True, text=True, timeout=30)


def lignes_du_journal(dossier: Path) -> list[dict]:
    """Toutes les lignes JSON des fichiers ``AAAA-MM.jsonl`` de ``dossier``, dans l'ordre."""
    lignes = []
    for fichier in sorted(dossier.glob("*.jsonl")):
        lignes.extend(json.loads(brut) for brut in fichier.read_text(encoding="utf-8").splitlines())
    return lignes


class JournalDeTest(unittest.TestCase):
    """Base des classes dont un hook écrit au journal : chaque test a son dossier, jeté à la fin."""

    def setUp(self):
        super().setUp()
        temporaire = tempfile.TemporaryDirectory(prefix="journal-test-")
        self.addCleanup(temporaire.cleanup)
        self.journal = Path(temporaire.name)
        valeur_avant = os.environ.get(JOURNAL_VARIABLE)
        os.environ[JOURNAL_VARIABLE] = str(self.journal)
        self.addCleanup(_restaurer_variable, valeur_avant)


class RefuserNoVerify(JournalDeTest):
    SCRIPT = "refuser_no_verify.py"

    def refuse(self, commande: str):
        r = jouer(self.SCRIPT, bash(commande))
        self.assertEqual(r.returncode, 2, f"{commande!r} aurait dû être refusée : {r.stderr}")
        self.assertIn("--no-verify", r.stderr)

    def permis(self, commande: str):
        r = jouer(self.SCRIPT, bash(commande))
        self.assertEqual(r.returncode, 0, f"{commande!r} aurait dû passer : {r.stderr}")
        self.assertEqual(r.stdout + r.stderr, "")

    def test_un_refus_ecrit_une_ligne_refus_sans_la_commande(self):
        # Panne attrapée : un refus qui n'écrit rien au journal ; le pilote ne voit plus ce que le hook a bloqué.
        commande = 'git commit --no-verify -m "x"'
        self.refuse(commande)
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("refuser_no_verify", "PreToolUse", "refus"))
        # Garde : le motif est une raison courte, jamais la commande entière.
        self.assertNotIn(commande, json.dumps(lignes[0], ensure_ascii=False))

    def test_une_panne_du_journal_ne_change_ni_le_code_ni_le_message_du_refus(self):
        # Panne attrapée : un journal qui ne se charge pas ne doit ni bloquer le refus ni changer son message.
        commande = 'git commit --no-verify -m "x"'
        normal = jouer(self.SCRIPT, bash(commande))
        casse = jouer_journal_casse(self.SCRIPT, bash(commande))
        self.assertEqual(normal.returncode, 2, normal.stderr)
        self.assertEqual((casse.returncode, casse.stdout, casse.stderr),
                         (normal.returncode, normal.stdout, normal.stderr))

    def test_un_commit_avec_no_verify_est_refuse_avec_le_motif(self):
        self.refuse('git commit --no-verify -m "x"')

    def test_un_commit_avec_n_court_est_refuse(self):
        self.refuse('git commit -n -m "x"')

    def test_les_options_groupees_nm_sont_refusees(self):
        self.refuse('git commit -nm "x"')

    def test_git_dash_C_commit_no_verify_est_refuse(self):
        self.refuse('git -C /tmp/depot commit --no-verify -m "x"')

    def test_no_verify_apres_une_chaine_est_refuse(self):
        self.refuse('git add -A && git commit --no-verify -m "x"')

    def test_no_verify_sur_une_ligne_suivante_est_refuse(self):
        # Panne attrapée : un saut de ligne ne sépare pas deux commandes pour shlex
        # seul ; « git status⏎git commit --no-verify » passait avec le code 0.
        self.refuse('git status\ngit commit --no-verify -m "x"')

    def test_saut_de_ligne_dans_le_message_ne_coupe_pas_la_commande(self):
        # Garde : un saut de ligne entre guillemets fait partie du message. Le
        # découpage ne doit pas le prendre pour un séparateur (commande permise).
        self.permis("git commit -m 'a\nb'")

    def test_commit_sans_no_verify_sur_une_ligne_suivante_est_permis(self):
        # Garde : le découpage par ligne ne doit pas refuser un commit ordinaire.
        self.permis('git status\ngit commit -m "x"')

    def test_S_sans_keyid_ne_masque_pas_le_n_suivant(self):
        # -S a une valeur facultative, collée : le mot suivant n'est pas sa valeur.
        self.refuse('git commit -S -n -m "x"')

    def test_gpg_sign_sans_valeur_ne_masque_pas_no_verify(self):
        self.refuse('git commit --gpg-sign --no-verify -m "x"')

    def test_S_colle_a_un_keyid_contenant_n_est_permis(self):
        self.permis('git commit -Sabcn -m "x"')

    def test_un_commit_ordinaire_est_permis(self):
        self.permis('git commit -m "x"')

    def test_n_dans_le_texte_du_message_est_permis(self):
        self.permis('git commit -m "ajoute -n"')

    def test_no_verify_dans_le_texte_du_message_est_permis(self):
        self.permis('git commit -m "retire --no-verify du script"')

    def test_no_verify_colle_a_une_redirection_est_refuse(self):
        # Panne attrapée : depuis le correctif D3, « > » n'est plus ponctuation pour
        # shlex ; « --no-verify>/dev/null » devient un seul mot, qui passe avec le code 0.
        self.refuse("git commit -m x --no-verify>/dev/null")

    def test_no_verify_apres_un_diese_colle_a_un_mot_est_refuse(self):
        # Panne attrapée : « a#b » fait lire un commentaire à shlex, qui avale « ; git commit
        # --no-verify » ; le commit sans contrôle passait avec le code 0.
        self.refuse("echo a#b; git commit --no-verify -m x")

    def test_no_verify_sur_la_ligne_suivant_un_commentaire_est_refuse(self):
        # Panne attrapée : shlex avale le saut de ligne qui suit « # » ; « git commit » est
        # alors lu comme un argument de « echo » et passait avec le code 0.
        self.refuse("echo x # y\ngit commit --no-verify -m x")

    def test_no_verify_apres_un_dollar_apostrophe_est_refuse(self):
        # Panne attrapée : shlex lit « $'git' » comme le mot « $git » ; bash le lit comme
        # « git », et le commit sans contrôle passait avec le code 0.
        self.refuse("$'git' commit --no-verify -m x")

    def test_un_commentaire_qui_cite_no_verify_reste_permis(self):
        # Garde : ce qui suit « # » est un commentaire pour bash ; rien n'est refusé.
        self.permis("echo x # git commit --no-verify")

    def test_un_diese_entre_guillemets_ne_commence_pas_un_commentaire(self):
        # Garde : « # » dans une chaîne n'ouvre pas de commentaire ; le commit qui suit est lu.
        self.refuse('echo "a # b"; git commit --no-verify -m x')

    def test_no_verify_apres_un_commentaire_suivant_une_parenthese_est_refuse(self):
        # Panne attrapée (régression D1/D2) : « # » après « ) » ouvre un commentaire pour bash,
        # mais la passe $'…' ne le savait pas ; « $'\n' » avalait la ligne suivante, et le
        # commit sans contrôle passait avec le code 0.
        self.refuse("(true)#$'\\n'\ngit commit -n -m x")

    def test_un_heredoc_qui_cite_no_verify_dans_son_corps_est_permis(self):
        # Panne attrapée : le découpage lisait le corps d'un heredoc comme une commande ;
        # « git commit --no-verify » écrit dans le message d'un commit faisait refuser ce commit.
        self.permis("git commit -F - <<'EOF'\ngit commit --no-verify est refusé\nEOF")

    def test_message_de_commit_en_heredoc_cite_avec_apostrophes_inverses_est_permis(self):
        # Panne attrapée au relecteur du plan entier : l'idiome « -m "$(cat <<'EOF' … EOF)" » dont le
        # message cite « git commit -n » entre apostrophes inverses était refusé à tort.
        self.permis("git commit -m \"$(cat <<'EOF'\ntest: refuse `git commit -n`\nEOF\n)\"")

    def test_substitution_apres_un_heredoc_a_apostrophe_est_lue_nv(self):
        self.refuse("cat <<'EOF'\nl'etape\nEOF\necho \"$(git commit -n -m x)\"")

    def test_no_verify_apres_la_fin_d_un_heredoc_est_refuse(self):
        # Garde : retirer le corps du heredoc ne doit pas avaler la commande qui suit son terminateur.
        self.refuse("git commit -F - <<'EOF'\nmsg\nEOF\ngit commit --no-verify -m a")

    def test_un_corps_donne_a_un_shell_par_heredoc_est_lu(self):
        # Panne attrapée (régression de D2) : le corps de tout heredoc était retiré ; un
        # « git commit --no-verify » exécuté par un shell (bash <<EOF) passait avec le code 0.
        for commande in (
            "bash <<EOF\ngit commit --no-verify -m a\nEOF",
            "sh <<'EOF'\ngit commit --no-verify -m a\nEOF",
            "zsh <<EOF\ngit commit -n -m a\nEOF",
            "dash <<-EOF\n\tgit commit --no-verify -m a\n\tEOF",
            "/bin/bash <<EOF\ngit commit --no-verify -m a\nEOF",
            "bash -e <<EOF\ngit commit --no-verify -m a\nEOF",
            "bash -s <<EOF\ngit commit --no-verify -m a\nEOF",
            "sudo bash <<EOF\ngit commit --no-verify -m a\nEOF",
            "env X=1 bash <<EOF\ngit commit --no-verify -m a\nEOF",
        ):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_un_corps_donne_a_un_autre_que_le_shell_reste_permis(self):
        # Garde : le corps d'un cat, d'un commit -F ou d'un fichier n'est pas exécuté ; même
        # si le shell de la ligne (bash -c) précède le cat, c'est le cat qui porte le heredoc.
        for commande in (
            "cat > f <<EOF\ngit commit --no-verify -m a\nEOF",
            "bash -c x && cat <<EOF\ngit commit --no-verify -m a\nEOF",
            "git commit -F - <<'EOF'\ngit commit --no-verify -m a\nEOF",
        ):
            with self.subTest(commande=commande):
                self.permis(commande)

    # D5 : le corps est lu sauf quand la commande qui porte le heredoc est un consommateur de texte
    # connu. Chaque forme ci-dessous était laissée passer par le défaut précédent (corps retiré).
    CORPS_NO_VERIFY = "git commit --no-verify -m a\nEOF"

    def test_timeout_devant_bash_heredoc_est_lu(self):
        self.refuse("timeout 60 bash <<EOF\n" + self.CORPS_NO_VERIFY)

    def test_nice_devant_bash_heredoc_est_lu(self):
        self.refuse("nice bash <<EOF\n" + self.CORPS_NO_VERIFY)

    def test_sudo_avec_option_devant_bash_heredoc_est_lu(self):
        self.refuse("sudo -u root bash <<EOF\n" + self.CORPS_NO_VERIFY)

    def test_ksh_heredoc_est_lu(self):
        self.refuse("ksh <<EOF\n" + self.CORPS_NO_VERIFY)

    def test_busybox_sh_heredoc_est_lu(self):
        self.refuse("busybox sh <<EOF\n" + self.CORPS_NO_VERIFY)

    def test_bash_suivi_d_un_retour_a_la_ligne_puis_heredoc_est_lu(self):
        self.refuse("bash \\\n<<EOF\n" + self.CORPS_NO_VERIFY)

    def test_redirection_devant_bash_heredoc_est_lue(self):
        self.refuse("2>/dev/null bash <<EOF\n" + self.CORPS_NO_VERIFY)

    def test_heredoc_avant_le_nom_du_shell_est_lu(self):
        self.refuse("<<EOF bash\n" + self.CORPS_NO_VERIFY)

    def test_guillemet_ouvert_a_la_ligne_precedente_est_lu(self):
        # Panne attrapée : la ligne seule (« b" && bash <<EOF ») ne se découpe pas ; le défaut
        # retirait alors le corps. Un découpage en erreur doit lire le corps.
        self.refuse('echo "a\nb" && bash <<EOF\n' + self.CORPS_NO_VERIFY)

    def test_ssh_distant_heredoc_est_lu(self):
        self.refuse("ssh h <<EOF\n" + self.CORPS_NO_VERIFY)

    def test_cat_qui_envoie_par_tube_vers_bash_est_lu(self):
        self.refuse("cat <<EOF | bash\n" + self.CORPS_NO_VERIFY)

    def test_consommateurs_de_texte_restent_permis(self):
        # Garde : le corps d'un consommateur connu (cat, git, tube vers un consommateur) n'est pas exécuté.
        for commande in (
            "git commit -F - <<'EOF'\n" + self.CORPS_NO_VERIFY,
            "cat > f <<EOF\n" + self.CORPS_NO_VERIFY,
            "bash -c x && cat <<EOF\n" + self.CORPS_NO_VERIFY,
            "cat <<EOF | grep x\n" + self.CORPS_NO_VERIFY,
            "git commit -m \"$(cat <<'EOF'\nfeat: retire --no-verify du script\nEOF\n)\"",
        ):
            with self.subTest(commande=commande):
                self.permis(commande)

    def test_une_affectation_devant_git_commit_n_est_refusee(self):
        # Panne attrapée : « GIT_DIR=x git … » fait lire « GIT_DIR=x » comme la commande ;
        # le commit sans contrôle passait avec le code 0. refuser_git_stash.py saute ce préfixe.
        self.refuse("GIT_DIR=x git commit -n -m a")

    def test_un_chemin_absolu_devant_git_commit_no_verify_est_refuse(self):
        # Panne attrapée : « /usr/bin/git » n'est pas le mot « git » ; le commit passait avec le code 0.
        self.refuse("/usr/bin/git commit --no-verify -m a")

    def test_command_devant_git_commit_n_est_refuse(self):
        # Panne attrapée : « command » (préfixe qui ne change pas la commande) masquait le « git » ;
        # le commit passait avec le code 0.
        self.refuse("command git commit -n -m a")

    def test_n_d_une_autre_commande_git_est_permis(self):
        self.permis("git log -n 3")

    def test_un_outil_autre_que_bash_est_ignore(self):
        r = jouer(self.SCRIPT, {"tool_name": "Read", "tool_input": {"command": "git commit -n"}})
        self.assertEqual(r.returncode, 0)

    def test_une_commande_non_decoupable_laisse_passer(self):
        r = jouer(self.SCRIPT, bash('git commit -m "guillemet jamais fermé'))
        self.assertEqual(r.returncode, 0)

    def test_un_json_illisible_laisse_passer_avec_un_mot_sur_stderr(self):
        r = jouer(self.SCRIPT, "pas du json {")
        self.assertEqual(r.returncode, 0)
        self.assertNotEqual(r.stderr.strip(), "")

    # Étape 4 : formes qui contournaient la garde, chacune passait avec le code 0.

    def test_no_verify_coupe_par_une_barre_oblique_est_refuse(self):
        # Panne attrapée : « \\ » suivi d'un saut de ligne est une continuation pour bash ; shlex
        # le lisait comme un caractère, et « --no-verify » de la ligne suivante n'était plus un argument.
        self.refuse("git commit \\\n--no-verify -m x")

    def test_git_commit_et_no_verify_sur_deux_lignes_sont_deux_commandes_permises(self):
        # Garde : sans barre oblique, bash lit « git commit » puis « --no-verify » seul ; aucun commit
        # sans contrôle n'est lancé. Le refus serait un faux refus.
        self.permis("git commit\n--no-verify -m x")

    def test_timeout_devant_git_commit_no_verify_est_refuse(self):
        # Panne attrapée : « timeout » n'était pas un mot de tête et sa durée était lue comme la
        # commande ; « timeout 60 git commit --no-verify » passait avec le code 0.
        for commande in ("timeout 60 git commit --no-verify -m x",
                         "timeout -s KILL 60 git commit -n -m x"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_attr_source_devant_commit_n_est_refuse(self):
        # Panne attrapée : « --attr-source » prend sa valeur dans le mot suivant ; « HEAD » était
        # lu comme la sous-commande, et « git --attr-source HEAD commit -n » passait avec le code 0.
        self.refuse("git --attr-source HEAD commit -n -m x")

    def test_no_verif_abrege_est_refuse(self):
        # Panne attrapée : git accepte tout préfixe non ambigu de --no-verify, dès « --no-veri »
        # (vérifié : « --no-ver » est rejeté, ambigu avec --no-verbose). « --no-verif » passait.
        for option in ("--no-veri", "--no-verif"):
            with self.subTest(option=option):
                self.refuse(f"git commit {option} -m x")
        # Garde : --no-verbose est une autre option, qui n'est pas un préfixe de --no-verify.
        self.permis("git commit --no-verbose -m x")

    def test_u_avec_mode_colle_ne_lit_pas_les_lettres_suivantes_comme_des_options(self):
        # Panne attrapée : « -uno » (-u avec le mode « no ») était lu comme -u -n -o : un commit
        # ordinaire était refusé. -u prend son mode collé, comme -S.
        self.permis("git commit -uno -m x")
        # Garde : un -u seul ne mange pas le -n qui suit, qui reste un --no-verify.
        self.refuse("git commit -u -n -m x")

    def test_no_verify_dans_une_substitution_entre_guillemets_est_refuse(self):
        # Panne attrapée : shlex lit « "…" » comme un seul mot ; « $(…) » et « `…` » ouverts à
        # l'intérieur restaient invisibles, et le commit sans contrôle passait avec le code 0.
        for commande in ('echo "$(git commit --no-verify -m a)"',
                         'echo "`git commit -n -m a`"',
                         'echo "$(echo "$(git commit -n -m a)")"',
                         "echo `git commit -n -m a`"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_garde_substitution_qui_cite_commit_sans_le_lancer_reste_permise(self):
        # Garde : ce qui est échappé ou entre apostrophes simples n'est pas exécuté ; echo le cite.
        self.permis('echo "$(echo git commit -n)"')
        self.permis("echo '$(git commit --no-verify -m a)'")


    # Revue de l'étape 4 (R1, R2, R5).

    def test_barre_oblique_dans_un_corps_cite_ne_recolle_pas_le_terminateur_nv(self):
        # Panne attrapée (régression de l'étape) : « \⏎ » était effacée dans le corps d'un heredoc ;
        # « foo \ » et « EOF » devenaient « foo EOF », le terminateur disparaissait, et le commit
        # qui suit était avalé. Délimiteur cité : bash repère le terminateur sur la ligne brute.
        self.refuse("cat <<'EOF'\nfoo \\\nEOF\ngit commit --no-verify -m a")

    def test_barre_oblique_dans_un_corps_non_cite_recolle_le_terminateur_nv(self):
        # Garde : délimiteur non cité, bash recolle « foo \ » et « EOF » en « foo EOF » ; ce n'est
        # pas le terminateur, le commit est du texte du corps. Bash ne le lance pas (vérifié).
        self.permis("cat <<EOF\nfoo \\\nEOF\ngit commit --no-verify -m a")

    def test_terminateur_forme_par_une_barre_oblique_non_citee_est_reconnu_nv(self):
        # Panne attrapée : sans citation, bash recolle « EO\ » et « F » en « EOF », qui termine le
        # corps ; le commit qui suit est exécuté. Le hook gardait le corps et laissait passer.
        self.refuse("cat <<EOF\nEO\\\nF\ngit commit --no-verify -m a")

    def test_corps_d_un_non_consommateur_avec_apostrophe_ne_fait_pas_tout_passer_nv(self):
        # Panne attrapée (déjà présente avant l'étape) : le corps donné à node ou kubectl était lu
        # par shlex ; une apostrophe isolée levait ValueError sur toute la commande, qui passait.
        for commande in ("git commit -m a\nnode <<'EOF'\n// don't\nEOF\ngit commit --no-verify -m a",
                         "kubectl apply -f - <<EOF\nnote: it's\nEOF\ngit commit -n -m a"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_substitution_de_processus_commit_est_lue_comme_une_commande_nv(self):
        # Panne attrapée (déjà présente avant l'étape) : « <(…) » et « >(…) » étaient lus comme une
        # redirection dont la cible est sautée ; le « ) » coupait le segment, et le commit passait.
        for commande in ("cat <(git commit -n -m x)", "git < <(echo) commit -n",
                         "echo x >(git commit --no-verify -m a)"):
            with self.subTest(commande=commande):
                self.refuse(commande)


    # Tour 3 (R1) : un commentaire « # » dans une substitution de processus. Les deux balayages
    # (le découpage sans processus, et le repérage des corps) doivent trouver la même fin.

    def test_commentaire_dans_une_substitution_de_processus_ne_cache_pas_commit_nv(self):
        # Panne attrapée (régression de l'étape 4) : « # » commente le « ) » de la ligne 1 pour bash ;
        # la substitution se ferme sur la ligne 2. Le découpage ne la voyait pas, le corps s'arrêtait
        # au « ) » commenté : « git commit -n » n'était lu nulle part, et passait avec le code 0.
        self.refuse("cat <(echo a # )\ngit commit -n -m x)")

    def test_commentaire_dans_une_substitution_de_sortie_ne_cache_pas_commit_nv(self):
        # Même panne, avec la substitution de sortie « >(…) ».
        self.refuse("echo x >(echo a # )\ngit commit -n -m x)")


    def test_substitution_de_processus_non_fermee_dans_un_backtick_ne_cache_pas_commit_nv(self):
        # Même panne que côté stash : « <( » non fermé dans des apostrophes inverses masquait le
        # commit qui suit ; bash l'exécute, le hook le laissait passer.
        for commande in ("echo `cat <(x`; git commit -n -m x", "echo `cat <(echo # `\ngit commit -n -m x"):
            with self.subTest(commande=commande):
                self.refuse(commande)


    def test_substitution_de_processus_ouverte_dans_un_backtick_ne_cache_pas_le_commit_entre_les_deux_nv(self):
        # Même panne que côté stash : le commit entre les deux backticks était remplacé par _PROC_.
        for commande in ("echo `cat <(x` ; git commit -n -m x ; echo `)`",
                         "x=`cat <(` ; git commit -n -m x ; y=`)`",
                         "echo `cat <(echo`; git commit -n -m x; echo `)`",
                         "echo `cat <(echo `; git commit -n -m x; echo `)`",
                         "echo `cat <(x`\ngit commit -n -m x\n)",
                         "echo `cat <(x` ; git commit -n -m x ; case a in a) ;; esac"):
            with self.subTest(commande=commande):
                self.refuse(commande)


class RefuserGitStash(JournalDeTest):
    """Hook PreToolUse (Bash) : pas de ``git stash``, sous aucune forme.

    Un hook absent fait échouer ``setUp`` : sans cela, le code 2 que Python rend
    pour un fichier introuvable aurait l'air d'un refus réussi. Le refus doit
    aussi porter son motif (« WIP » : l'alternative), ce qui sépare le rouge
    « le hook ne refuse pas » du rouge « le fichier manque ».
    """
    SCRIPT = "refuser_git_stash.py"

    def setUp(self):
        super().setUp()
        self.assertTrue((HOOKS / self.SCRIPT).is_file(), f"hook absent : {HOOKS / self.SCRIPT}")

    def refuse(self, commande: str):
        r = jouer(self.SCRIPT, bash(commande))
        self.assertEqual(r.returncode, 2, f"{commande!r} aurait dû être refusée : {r.stderr}")
        self.assertIn("stash", r.stderr)
        self.assertIn("WIP", r.stderr)

    def permis(self, commande: str):
        r = jouer(self.SCRIPT, bash(commande))
        self.assertEqual(r.returncode, 0, f"{commande!r} aurait dû passer : {r.stderr}")
        self.assertEqual(r.stdout + r.stderr, "")

    def test_un_refus_ecrit_une_ligne_refus_sans_la_commande(self):
        # Panne attrapée : un refus de git stash qui n'écrit rien au journal.
        commande = "git stash push -m secret-de-travail"
        self.refuse(commande)
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("refuser_git_stash", "PreToolUse", "refus"))
        self.assertNotIn(commande, json.dumps(lignes[0], ensure_ascii=False))

    def test_une_panne_du_journal_ne_change_ni_le_code_ni_le_message_du_refus(self):
        # Panne attrapée : un journal qui ne se charge pas ne doit pas changer le refus de git stash.
        normal = jouer(self.SCRIPT, bash("git stash"))
        casse = jouer_journal_casse(self.SCRIPT, bash("git stash"))
        self.assertEqual(normal.returncode, 2, normal.stderr)
        self.assertEqual((casse.returncode, casse.stdout, casse.stderr),
                         (normal.returncode, normal.stdout, normal.stderr))

    def test_un_git_stash_nu_est_refuse_avec_le_motif(self):
        self.refuse("git stash")

    def test_git_dash_C_stash_push_est_refuse(self):
        self.refuse("git -C /x stash push")

    def test_les_autres_sous_commandes_de_stash_sont_refusees(self):
        # Panne attrapée en plus : le hook ne reconnaîtrait que « git stash push ».
        for commande in ("git stash pop", "git stash apply", "git stash list"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_stash_apres_une_chaine_est_refuse(self):
        # Panne attrapée en plus : seul le premier segment de la commande serait lu.
        self.refuse("git status && git stash push")

    def test_stash_sur_une_ligne_suivante_est_refuse(self):
        # Panne attrapée en plus : un saut de ligne ne sépare pas deux commandes
        # pour shlex seul ; le découpage du hook doit le compter comme séparateur.
        self.refuse("git status\ngit stash push")

    def test_un_chemin_absolu_vers_git_stash_est_refuse(self):
        # Panne attrapée : le hook comparait le premier mot brut à « git » ;
        # « /usr/bin/git stash » passait avec le code 0.
        self.refuse("/usr/bin/git stash")

    def test_command_devant_git_stash_est_refuse(self):
        # Panne attrapée : le mot de tête « command » masquait « git ».
        self.refuse("command git stash")

    def test_une_affectation_de_variable_devant_git_stash_est_refusee(self):
        # Panne attrapée : « GIT_DIR=… » en tête faisait passer la commande.
        self.refuse("GIT_DIR=/x git stash")

    def test_then_devant_git_stash_est_refuse(self):
        # Panne attrapée : « then git stash » dans un « if » passait.
        self.refuse("if true; then git stash; fi")

    def test_accolade_devant_git_stash_est_refusee(self):
        # Panne attrapée : le groupe « { git stash; } » passait.
        self.refuse("{ git stash; }")

    def test_les_autres_prefixes_de_commande_devant_git_stash_sont_refuses(self):
        # Panne attrapée en plus : chaque mot de tête connu du hook est un passage.
        for commande in ("env git stash", "sudo git stash", "time git stash",
                         "nohup git stash", "exec git stash", "xargs git stash",
                         "do git stash", "else git stash", "! git stash"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_git_stash_dans_un_heredoc_ecrit_dans_un_fichier_est_permis(self):
        # Panne attrapée : le saut de ligne lisait le corps d'un heredoc comme des
        # commandes ; « git stash list » du texte du fichier était refusé à tort.
        self.permis("cat > f.sh <<'EOF'\ngit stash list\nEOF")

    def test_git_stash_dans_le_message_d_un_commit_en_heredoc_est_permis(self):
        # Panne attrapée : même cause, avec un message lu par « git commit -F - ».
        self.permis("git commit -F - <<EOF\nmsg\ngit stash interdit\nEOF")

    def test_heredoc_a_tirets_saute_son_corps_indente(self):
        # Panne attrapée en plus : « <<-EOF » et son terminateur indenté de tabulations
        # ne doivent pas faire lire le corps comme des commandes.
        self.permis("cat <<-EOF\n\tgit stash\n\tEOF")

    def test_git_stash_apres_le_terminateur_de_heredoc_est_refuse(self):
        # Garde : le corps s'arrête à la ligne terminatrice ; la commande suivante est lue.
        self.refuse("cat <<EOF\nx\nEOF\ngit stash push")

    def test_git_stash_avant_un_heredoc_est_refuse(self):
        # Garde : la commande qui précède le heredoc n'est pas avalée par lui.
        self.refuse("git stash push && cat <<EOF\nx\nEOF")

    def test_substitution_dans_un_corps_de_heredoc_cite_est_permise(self):
        # Panne attrapée au relecteur du plan entier : le balayage des substitutions lisait le corps
        # d'un heredoc cité, où bash ne développe rien, et refusait « $(git stash) » du texte.
        self.permis("cat <<'EOF'\n$(git stash)\nEOF")
        self.permis("git commit -F - <<'EOF'\ntest: refuse $(git stash)\nEOF")

    def test_substitution_dans_un_corps_de_heredoc_non_cite_est_refusee(self):
        # Garde : sans guillemets au délimiteur, bash développe le corps, apostrophe comprise.
        self.refuse("cat <<EOF\n$(git stash)\nEOF")
        self.refuse("cat <<EOF\nit's $(git stash)\nEOF")
        self.refuse("cat <<EOF\n`git stash`\nEOF")

    def test_une_apostrophe_dans_un_corps_de_heredoc_ne_masque_pas_la_suite(self):
        # Panne attrapée au relecteur du plan entier : l'apostrophe du corps ouvrait un état « simple »
        # que rien ne fermait, et toute substitution qui suivait le terminateur passait.
        self.refuse("cat <<'EOF' > note.md\nl'etape\nEOF\necho \"$(git stash)\"")
        self.refuse("cat <<EOF\nl'etape\nEOF\necho \"$(git stash)\"")

    def test_un_chevron_double_entre_guillemets_n_ouvre_pas_de_heredoc(self):
        # Panne attrapée en plus : un « <<EOF » dans un message ouvrirait un heredoc
        # fantôme, et avalerait le « git stash » qui suit.
        self.refuse('echo "<<EOF"\ngit stash push')

    def test_stash_colle_a_une_redirection_est_refuse(self):
        # Panne attrapée : « > » n'est plus ponctuation pour shlex (punctuation_chars
        # sans « <> ») ; « git stash>/dev/null » devient un mot inconnu et passe avec le code 0.
        self.refuse("git stash>/dev/null")

    def test_stash_suivi_d_une_redirection_d_erreur_reste_refuse(self):
        # Garde : « 2>&1 » séparé par un blanc ne masque pas « git stash ».
        self.refuse("git stash 2>&1")

    def test_echo_stash_colle_a_une_redirection_est_permis(self):
        # Garde : « stash » en argument d'echo, collé à une redirection, reste permis.
        self.permis("echo stash>/dev/null")

    def test_grep_d_un_texte_git_stash_est_permis(self):
        # Garde : le nom de commande (premier mot), pas le texte, décide.
        self.permis("grep 'git stash' f")

    def test_git_log_n_3_est_permis(self):
        self.permis("git log -n 3")

    def test_git_stash_dans_le_texte_du_message_est_permis(self):
        self.permis("git commit -m 'note: pas de git stash'")

    def test_echo_git_stash_est_permis(self):
        self.permis("echo git stash")

    def test_un_outil_autre_que_bash_est_ignore(self):
        # Panne attrapée en plus : le hook bloquerait un autre outil dont le texte
        # contient « git stash » (lecture d'un fichier, par exemple).
        r = jouer(self.SCRIPT, {"tool_name": "Read", "tool_input": {"command": "git stash"}})
        self.assertEqual(r.returncode, 0)

    def test_une_commande_non_decoupable_laisse_passer(self):
        r = jouer(self.SCRIPT, bash("git stash 'guillemet jamais fermé"))
        self.assertEqual(r.returncode, 0)

    def test_un_json_illisible_laisse_passer_avec_un_mot_sur_stderr(self):
        r = jouer(self.SCRIPT, "pas du json {")
        self.assertEqual(r.returncode, 0)
        self.assertNotEqual(r.stderr.strip(), "")

    def test_git_stash_apres_une_chaine_dollar_apostrophe_est_refuse(self):
        # Panne attrapée : shlex ne connaît pas la forme $'…' de bash ; « \' » y ferme
        # la citation trop tôt, le découpage lève ValueError, le hook rend 0 et « git stash » passe.
        self.refuse("echo $'it\\'s' && git stash")

    def test_echo_dollar_apostrophe_git_stash_est_permis(self):
        # Garde : le texte « git stash » dans une forme $'…' reste un argument d'echo.
        self.permis("echo $'git stash'")

    def test_nom_de_git_dans_une_forme_dollar_apostrophe_est_refuse(self):
        # Panne attrapée en plus : « $'git' » vaut « git » pour bash ; sans décodage,
        # le nom de commande restait « $git » et « $'git' stash » passait avec le code 0.
        self.refuse("$'git' stash")

    def test_stash_sur_la_ligne_suivant_un_commentaire_est_refuse(self):
        # Panne attrapée : shlex lit « # » comme commentaire et avale le saut de ligne qui
        # le suit ; « git stash » devenait un argument de « echo » et passait avec le code 0.
        self.refuse("echo x # y\ngit stash")

    def test_diese_colle_a_un_mot_ne_cache_pas_le_separateur_suivant(self):
        # Panne attrapée : « a#b » n'est pas un commentaire pour bash, mais shlex y lit
        # un commentaire qui avale « ; git stash » ; la commande passait avec le code 0.
        self.refuse("echo a#b; git stash")

    def test_diese_colle_a_un_mot_ne_change_pas_la_lecture_d_une_commande_permise(self):
        # Garde : « a#b » reste un mot, la commande qui suit n'est pas lue à tort.
        self.permis("echo a#b")

    def test_un_commentaire_qui_cite_git_stash_suivi_d_un_separateur_reste_permis(self):
        # Garde : tout ce qui suit « # » jusqu'au saut de ligne est un commentaire pour bash.
        self.permis("echo x # y; git stash")

    def test_un_diese_entre_guillemets_ne_commence_pas_un_commentaire(self):
        # Garde : « # » dans une chaîne n'ouvre pas de commentaire, « git stash » suivi d'un « ; » est lu.
        self.refuse('echo "a # b"; git stash')

    def test_un_commentaire_apres_une_parenthese_ne_lit_pas_le_dollar_apostrophe_qui_le_suit(self):
        # Panne attrapée (régression D1/D2) : « # » après « ) » ouvre un commentaire pour bash,
        # mais la passe $'…' ne le savait pas : « $'\n' » se décodait en saut de ligne dans une
        # citation, qui avalait la ligne suivante ; « git stash » passait avec le code 0.
        self.refuse("(true)#$'\\n'\ngit stash")

    def test_un_commentaire_apres_une_parenthese_ne_lit_pas_le_heredoc_qui_le_suit(self):
        # Panne attrapée : le repérage des heredocs ne reconnaissait pas « ) » devant « # » ;
        # « <<EOF » ouvrait un heredoc qui avalait « git stash », qui passait avec le code 0.
        self.refuse("(true)#<<EOF\ngit stash\nEOF")

    def test_un_retour_chariot_litteral_n_est_pas_un_blanc_avant_un_diese(self):
        # Panne attrapée : « \r » était traité comme un blanc, « #» qui suit ouvrait un
        # commentaire et avalait « ; git stash ». Pour bash, « x\r#» est un seul mot.
        self.refuse("echo x\r#; git stash")

    def test_dollar_devant_une_citation_double_hors_citation_est_retire(self):
        # Panne attrapée : bash lit « $"git" » comme « git » (traduction de chaîne) ; shlex
        # le lisait comme le mot « $git », et « git stash » passait avec le code 0.
        self.refuse('$"git" stash')

    def test_dollar_suivi_de_guillemet_double_dans_une_chaine_reste_permis(self):
        # Garde : un « $ » dans une chaîne double, avant son guillemet fermant, reste une chaîne.
        self.permis('echo "$"')
        self.permis('echo "a$"; git status')

    def test_diese_dans_une_substitution_ne_masque_pas_la_commande_qui_suit(self):
        # Panne attrapée : le « # » d'une substitution par apostrophes inverses commentait
        # jusqu'au saut de ligne, et « ; git stash » après la fermeture passait avec le code 0.
        # Bash, lui, ne commente que jusqu'à la fermeture de la substitution.
        self.refuse("echo `x #`; git stash")

    def test_commentaire_hors_substitution_qui_cite_une_substitution_reste_permis(self):
        # Garde : un « # » hors substitution commente jusqu'au saut de ligne, backticks compris.
        self.permis("echo x # `git stash`")

    def test_diese_colle_a_un_mot_suivi_d_une_autre_commande_reste_permis(self):
        # Garde (témoin) : « a#b » reste un mot ; « ls » après le « ; » n'est pas un stash.
        self.permis("echo a#b; ls")

    def test_un_commentaire_qui_cite_git_stash_reste_permis(self):
        # Garde : tout ce qui suit « # » en début de mot est un commentaire pour bash.
        self.permis("echo x # git stash")

    # Étape 4 : formes qui contournaient la garde, chacune passait avec le code 0.

    def test_git_coupe_par_une_barre_oblique_puis_stash_est_refuse(self):
        # Panne attrapée : « \\ » suivi d'un saut de ligne est une continuation pour bash (« git stash »
        # sur une seule ligne) ; shlex lisait « \\⏎stash » comme un mot, et le stash passait.
        self.refuse("git \\\nstash push")

    def test_git_et_stash_sur_deux_lignes_sont_deux_commandes_permises(self):
        # Garde : sans barre oblique, bash lit « git » puis « stash push » ; aucun stash n'est lancé.
        self.permis("git\nstash push")

    def test_redirection_devant_la_sous_commande_ne_masque_pas_stash(self):
        # Panne attrapée : une redirection entre « git » et « stash » faisait lire « 2 » ou « > » comme
        # sous-commande ; « git 2>/dev/null stash push » passait avec le code 0.
        for commande in ("git 2>/dev/null stash push", "git >/dev/null stash push"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_stash_dans_une_substitution_entre_guillemets_est_refuse(self):
        # Panne attrapée : shlex lit « "…" » comme un seul mot ; « $(…) » et « `…` » ouverts entre
        # guillemets restaient invisibles, et « echo "$(git stash)" » passait avec le code 0.
        for commande in ('echo "$(git stash)"',
                         'echo "x $(git stash push) y"',
                         'echo "`git stash`"',
                         'echo "$(echo "$(git stash)")"',
                         "echo `git stash`"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_garde_substitution_qui_cite_stash_sans_le_lancer_reste_permise(self):
        # Garde : echo cite « git stash » sans le lancer ; entre apostrophes simples, $(…) est du texte.
        self.permis('echo "$(echo git stash)"')
        self.permis("echo '$(git stash)'")

    def test_mot_de_structure_devant_git_stash_est_refuse(self):
        # Panne attrapée : « if », « elif », « while », « until » n'étaient pas des mots de tête ;
        # « if git stash list; then … » passait avec le code 0.
        for commande in ("if git stash list; then echo ok; fi",
                         "if true; elif git stash; then :; fi",
                         "while git stash; do :; done",
                         "until git stash; do :; done"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_git_dash_stash_est_refuse(self):
        # Panne attrapée : « git-stash » (forme à tiret) n'a pas pour nom de base « git » ; passait.
        self.refuse("git-stash push")

    def test_attr_source_devant_stash_est_refuse(self):
        # Panne attrapée : « --attr-source » prend sa valeur dans le mot suivant ; « HEAD » était lu
        # comme la sous-commande, et « git --attr-source HEAD stash » passait avec le code 0.
        self.refuse("git --attr-source HEAD stash")
        self.refuse("git --attr-source=HEAD stash")

    def test_decalage_dans_un_calcul_ne_cache_pas_le_stash_suivant(self):
        # Panne attrapée : « 1<<n » dans « $((…)) » ou « ((…)) » ouvrait un heredoc de terminateur « n » ;
        # le « git stash » de la ligne suivante était avalé comme corps, et passait avec le code 0.
        for commande in ("echo $((1<<n))\ngit stash push", "(( x = 1<<n ))\ngit stash push"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_decalage_dans_un_calcul_ne_fait_pas_lire_le_corps_comme_du_texte(self):
        # Panne attrapée : « $((cat<<n)) » n'est pas un heredoc. Sans ce repérage, « cat » en tête
        # du « << » faisait lire le corps comme du texte (consommateur) : « git stash » de la ligne
        # suivante était retiré, et passait avec le code 0. Le test précédent ne l'attrape pas seul :
        # « echo » n'est pas un consommateur.
        self.refuse("echo $((cat<<n))\ngit stash push")

    def test_heredoc_donne_a_un_shell_est_lu(self):
        # Panne attrapée : le corps de tout heredoc était retiré ; un « git stash » exécuté par un
        # shell (bash <<EOF, timeout devant) passait avec le code 0.
        for commande in ("bash <<EOF\ngit stash\nEOF",
                         "sh <<'EOF'\ngit stash push\nEOF",
                         "timeout 60 bash <<EOF\ngit stash\nEOF"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_timeout_devant_git_stash_est_refuse(self):
        # Panne attrapée (hors liste du brief, même fonction partagée que la garde --no-verify) : la
        # durée de « timeout 60 » était lue comme la commande ; « timeout 60 git stash » passait.
        for commande in ("timeout 60 git stash", "timeout -s KILL 60 git stash"):
            with self.subTest(commande=commande):
                self.refuse(commande)


    # Revue de l'étape 4 (R1, R2, R5).

    def test_barre_oblique_dans_un_corps_cite_ne_recolle_pas_le_terminateur(self):
        # Panne attrapée (régression de l'étape) : « \⏎ » était effacée dans le corps d'un heredoc ;
        # « foo \ » et « EOF » devenaient « foo EOF », le terminateur disparaissait, et « git stash »
        # qui suit était avalé. Délimiteur cité : bash repère le terminateur sur la ligne brute.
        self.refuse("cat <<'EOF'\nfoo \\\nEOF\ngit stash push")

    def test_barre_oblique_dans_un_corps_non_cite_recolle_le_terminateur(self):
        # Garde : délimiteur non cité, bash recolle « foo \ » et « EOF » en « foo EOF » ; ce n'est
        # pas le terminateur, « git stash push » est du texte du corps. Bash ne le lance pas (vérifié).
        self.permis("cat <<EOF\nfoo \\\nEOF\ngit stash push")

    def test_terminateur_forme_par_une_barre_oblique_non_citee_est_reconnu(self):
        # Panne attrapée : sans citation, bash recolle « EO\ » et « F » en « EOF », qui termine le
        # corps ; « git stash push » est alors exécuté. Le hook gardait le corps et laissait passer.
        self.refuse("cat <<EOF\nEO\\\nF\ngit stash push")

    def test_corps_d_un_non_consommateur_avec_apostrophe_ne_fait_pas_tout_passer(self):
        # Panne attrapée (régression de l'étape) : le corps donné à node ou kubectl était lu par shlex ;
        # une apostrophe isolée levait ValueError sur toute la commande, et le hook laissait tout passer.
        for commande in ("git stash push\nnode <<'EOF'\n// don't\nEOF",
                         "kubectl apply -f - <<EOF\nnote: it's\nEOF\ngit stash"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_substitution_de_processus_est_lue_comme_une_commande(self):
        # Panne attrapée (déjà présente avant l'étape) : « <(…) » et « >(…) » étaient lus comme une
        # redirection dont la cible est sautée ; le « ) » coupait le segment, et « git stash » passait.
        for commande in ("cat <(git stash)", "echo x >(git stash)",
                         "diff <(git stash list) /dev/null", "git < <(echo) stash",
                         "git 2> >(cat) stash"):
            with self.subTest(commande=commande):
                self.refuse(commande)

    def test_garde_substitution_de_processus_citee_ou_sans_stash_reste_permise(self):
        # Garde : entre apostrophes simples ou guillemets, « <( » est du texte ; une substitution
        # sans git stash ne refuse pas.
        self.permis("echo '<(git stash)'")
        self.permis('echo "<(git stash)"')
        self.permis("cat <(echo ok)")


    # Tour 3 (R1) : même panne, côté git stash.

    def test_commentaire_dans_une_substitution_de_processus_ne_cache_pas_stash(self):
        # Panne attrapée (régression de l'étape 4) : « # » commente le « ) » de la ligne 1 pour bash ;
        # la substitution se ferme sur la ligne 2. « git stash » était lu nulle part, et passait.
        self.refuse("cat <(echo a # )\ngit stash)")

    def test_commentaire_dans_une_substitution_de_sortie_ne_cache_pas_stash(self):
        # Même panne, avec la substitution de sortie « >(…) ».
        self.refuse("echo x >(echo a # )\ngit stash)")

    def test_commentaire_dans_une_substitution_citee_ne_cache_pas_stash(self):
        # Panne attrapée (déjà présente en base 3b79f2a) : dans « "$(…)" », « # » commente aussi le
        # « ) » de la ligne 1 pour bash. Le corps s'arrêtait à ce « ) », « git stash » passait.
        self.refuse('echo "$(echo a # )\ngit stash)"')


    def test_substitution_de_processus_non_fermee_dans_un_backtick_ne_cache_pas_stash(self):
        # Panne attrapée (régression du tour 2) : « <( » non fermé dans des apostrophes inverses
        # faisait remplacer tout le reste de la commande par un mot ; « git stash » après la
        # substitution de backticks n'était lu nulle part, et passait avec le code 0. Bash exécute ce stash.
        for commande in ("echo `cat <(x`; git stash", "echo `cat <(echo # `\ngit stash"):
            with self.subTest(commande=commande):
                self.refuse(commande)


    def test_substitution_de_processus_ouverte_dans_un_backtick_ne_cache_pas_le_stash_entre_les_deux(self):
        # Panne attrapée (régression des tours 2 et 4) : un « <( » ouvert dans des apostrophes inverses,
        # suivi d'un « ) » plus loin, faisait remplacer par _PROC_ tout le morceau, y compris le git stash
        # entre les deux. Le backtick est un bloc, lu à part ; le texte entre les backticks reste lu.
        # Bash exécute ce stash (vérifié : echo RAN à la place s'exécute dans les six formes).
        for commande in ("echo `cat <(x` ; git stash ; echo `)`",
                         "x=`cat <(` ; git stash ; y=`)`",
                         "echo `cat <(echo`; git stash; echo `)`",
                         "echo `cat <(echo `; git stash; echo `)`",
                         "echo `cat <(x`\ngit stash\n)",
                         "echo `cat <(x` ; git stash ; case a in a) ;; esac"):
            with self.subTest(commande=commande):
                self.refuse(commande)


class GardesGitDeclaresEtFermes(unittest.TestCase):
    """Les deux gardes git sont déclarés dans hooks.json et se ferment quand ils plantent.

    Panne nommée : sans ``onFailure: "block"``, un garde qui plante, dépasse son délai ou dont
    l'interpréteur manque laisse passer ``git stash`` sans bruit. Et retirer l'entrée de
    hooks.json éteint le garde sans qu'aucun autre test ne rougisse : le test lit donc le
    fichier, faute de pouvoir faire planter Claude Code dans un test unitaire.
    """

    def entrees(self, script: str) -> list[tuple[str, dict]]:
        declaration = json.loads((HOOKS / "hooks.json").read_text(encoding="utf-8"))
        return [
            (groupe["matcher"], entree)
            for groupe in declaration["hooks"]["PreToolUse"]
            for entree in groupe["hooks"]
            if script in entree.get("command", "")
        ]

    def test_chaque_garde_git_est_declare_une_fois_sur_bash_et_se_ferme(self):
        for script in ("refuser_git_stash.py", "refuser_no_verify.py"):
            with self.subTest(script=script):
                entrees = self.entrees(script)
                self.assertEqual([matcher for matcher, _ in entrees], ["Bash"],
                                 f"{script} doit être déclaré une fois, sur le matcher Bash")
                self.assertEqual(entrees[0][1].get("onFailure"), "block",
                                 f"{script} : entrée sans onFailure: block")


class AnalyseDuJetonLourd(unittest.TestCase):
    """Contrat de refuser_git_stash.py tel que jeton_lourd.py l'appelle, sans argument.

    jeton_lourd.py fait ``_segments(_analysable(…))`` sur la commande et sur chaque substitution : le corps d'un heredoc y reste
    retiré, et une cible de redirection reste un mot. Ces sorties sont celles d'avant l'étape 4 ;
    elles sont figées ici pour que la lecture complète des gardes ne les change pas.
    """

    def setUp(self):
        spec = importlib.util.spec_from_file_location("refuser_git_stash", HOOKS / "refuser_git_stash.py")
        self.garde = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.garde)

    def test_corps_donne_a_ssh_reste_retire_pour_jeton_lourd(self):
        analyse = self.garde._analysable("ssh vps <<EOF\nnpm test\nEOF")
        self.assertEqual(analyse, "ssh vps <<EOF")
        self.assertEqual(self.garde._segments(analyse), [["ssh", "vps", "<<", "EOF"]])

    def test_corps_donne_a_bash_reste_retire_pour_jeton_lourd(self):
        self.assertEqual(self.garde._segments(self.garde._analysable("bash <<EOF\npytest\nEOF")),
                         [["bash", "<<", "EOF"]])

    def test_cible_de_redirection_reste_un_mot_pour_jeton_lourd(self):
        self.assertEqual(self.garde._segments(self.garde._analysable("pytest > out.txt")),
                         [["pytest", ">", "out.txt"]])

    def test_tube_et_descripteur_restent_des_mots_pour_jeton_lourd(self):
        self.assertEqual(self.garde._segments(self.garde._analysable("npm test 2>&1 | tee log")),
                         [["npm", "test", "2", ">&", "1"], ["tee", "log"]])


class RefuserStatutAccentue(JournalDeTest):
    SCRIPT = "refuser_statut_accentue.py"

    def update(self, statut, nom="Statut"):
        return {"tool_name": OUTIL_UPDATE,
                "tool_input": {"page_id": "x", "command": "update_properties",
                               "properties": {nom: statut}}}

    def create(self, statut):
        return {"tool_name": OUTIL_CREATE,
                "tool_input": {"pages": [{"properties": {"Titre": "t", "Statut": statut}}]}}

    def test_un_refus_ecrit_une_ligne_refus_sans_la_valeur_refusee(self):
        # Panne attrapée : un Statut refusé sans trace au journal. La valeur tapée n'entre pas dans le motif.
        r = jouer(self.SCRIPT, self.update("exécuté"))
        self.assertEqual(r.returncode, 2, r.stderr)
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("refuser_statut_accentue", "PreToolUse", "refus"))
        self.assertNotIn("exécuté", json.dumps(lignes[0], ensure_ascii=False))

    def test_un_statut_accentue_en_mise_a_jour_est_refuse_avec_les_valeurs_admises(self):
        r = jouer(self.SCRIPT, self.update("exécuté"))
        self.assertEqual(r.returncode, 2)
        for valeur in ("brouillon", "en revue", "valide", "pret", "en cours", "a merger", "execute"):
            self.assertIn(valeur, r.stderr)

    def test_un_statut_accentue_en_creation_est_refuse(self):
        r = jouer(self.SCRIPT, self.create("validé"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("Statut", r.stderr)

    def test_un_statut_sans_accent_est_permis(self):
        for valeur in ("execute", "a merger", "en revue", "pret"):
            r = jouer(self.SCRIPT, self.update(valeur))
            self.assertEqual(r.returncode, 0, valeur)
            self.assertEqual(r.stdout + r.stderr, "")
        self.assertEqual(jouer(self.SCRIPT, self.create("brouillon")).returncode, 0)

    def test_le_statut_en_attente_sans_accent_est_permis(self):
        # « en attente » (plan en pause) est une valeur de plan sans accent : elle passe.
        # Verte dès aujourd'hui (le hook ne refuse que les accents) : elle garde contre une
        # correction qui refuserait tout « en … » en voulant refuser « en âttente ».
        r = jouer(self.SCRIPT, self.update("en attente"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout + r.stderr, "")

    def test_le_statut_en_attente_mal_accentue_est_refuse_et_nomme_la_valeur_sans_accent(self):
        # Panne visée : « en âttente » est une coquille de « en attente ». Le hook doit le
        # désaccentuer, le reconnaître comme valeur de plan, refuser (code 2), et admettre
        # « en attente » dans la liste qu'il donne.
        r = jouer(self.SCRIPT, self.update("en âttente"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("en attente", r.stderr)

    def test_le_statut_geste_mal_accentue_est_refuse_et_nomme_la_valeur_sans_accent(self):
        # Panne visée : « gesté » est une coquille de « geste », statut ajouté à côté de « en attente ».
        # Le hook doit le désaccentuer, le reconnaître comme valeur de plan, refuser (code 2), et
        # admettre « geste » dans la liste qu'il donne. Rouge avant le code : « gesté » passe aujourd'hui.
        r = jouer(self.SCRIPT, self.update("gesté"))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("geste", r.stderr)

    def test_le_statut_geste_sans_accent_est_permis(self):
        # « geste » est une valeur de plan sans accent : elle passe. Garde contre une correction
        # qui refuserait « geste » en voulant refuser « gesté ».
        r = jouer(self.SCRIPT, self.update("geste"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout + r.stderr, "")

    def test_toute_valeur_de_plan_accentuee_est_refusee(self):
        for valeur in ("à merger", "Exécuté", "  validé ", "prêt"):
            r = jouer(self.SCRIPT, self.update(valeur))
            self.assertEqual(r.returncode, 2, valeur)

    def test_un_statut_accentue_d_une_autre_base_est_permis(self):
        # Une base qui n'est pas Plans Claude (fiches de cours : « prête », « à rejouer »)
        # a le droit d'avoir ses propres valeurs accentuées dans un champ « Statut ».
        for valeur in ("prête", "à rejouer", "à préparer"):
            r = jouer(self.SCRIPT, self.update(valeur))
            self.assertEqual(r.returncode, 0, f"{valeur!r} : {r.stderr}")
            self.assertEqual(r.stdout + r.stderr, "")
        self.assertEqual(jouer(self.SCRIPT, self.create("prête")).returncode, 0)

    def test_un_accent_dans_une_autre_propriete_est_permis(self):
        r = jouer(self.SCRIPT, self.update("é accentué", nom="Résumé"))
        self.assertEqual(r.returncode, 0)

    def test_une_mise_a_jour_sans_propriete_est_permise(self):
        r = jouer(self.SCRIPT, {"tool_name": OUTIL_UPDATE,
                                "tool_input": {"page_id": "x", "command": "replace_content"}})
        self.assertEqual(r.returncode, 0)

    def test_un_json_illisible_laisse_passer_avec_un_mot_sur_stderr(self):
        r = jouer(self.SCRIPT, "")
        self.assertEqual(r.returncode, 0)
        self.assertNotEqual(r.stderr.strip(), "")


PLAN_SANS_NOTION = "## Plan\n1. Étape un\n2. Étape deux"


class RappelDelegationApresExitPlanMode(JournalDeTest):
    """Hook PostToolUse sur ExitPlanMode : rappel de déléguer, jamais bloquant.

    Le texte du plan vient de ``tool_input.plan``, sinon du fichier
    ``planFilePath`` (dans ``tool_input`` ou ``tool_response``). Les témoins des
    tests (b) et (d) — le même plan sans URL rend le rappel — sont là pour que le
    silence du cas Notion ne soit pas gagné par un script muet.
    """
    SCRIPT = "rappel_delegation.py"

    def test_un_rappel_ecrit_une_ligne_rappel(self):
        # Panne attrapée : un rappel de délégation injecté sans trace au journal.
        r = jouer(self.SCRIPT, exit_plan_mode(PLAN_SANS_NOTION))
        self.assertIn("additionalContext", r.stdout, r.stderr)
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("rappel_delegation", "PostToolUse", "rappel"))

    def test_sans_rappel_aucune_ligne_au_journal(self):
        r = jouer(self.SCRIPT, exit_plan_mode("## Plan\nMettre à jour https://www.notion.so/page"))
        self.assertEqual(r.stdout, "")
        self.assertEqual(lignes_du_journal(self.journal), [])

    def test_un_plan_sans_url_notion_rend_le_rappel_de_delegation(self):
        r = jouer(self.SCRIPT, exit_plan_mode(PLAN_SANS_NOTION))
        self.assertEqual(r.returncode, 0, r.stderr)
        rappel = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(rappel["hookEventName"], "PostToolUse")
        self.assertIn("plans-notion:deleguer-a-haiku", rappel["additionalContext"])
        self.assertIn("executant", rappel["additionalContext"])

    def test_un_plan_qui_cite_une_page_notion_ne_rend_rien(self):
        # Témoin : sans lui, un script qui ne rend jamais rien passerait le test.
        self.assertIn("additionalContext", jouer(self.SCRIPT, exit_plan_mode(PLAN_SANS_NOTION)).stdout)
        for url in ("https://www.notion.so/Plan-abc123", "https://app.notion.com/p/abc123"):
            with self.subTest(url=url):
                r = jouer(self.SCRIPT, exit_plan_mode(f"Suivi : {url}\n1. Étape un"))
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, "")

    def test_une_entree_illisible_sort_en_zero_sans_rien_rendre(self):
        for entree in ("pas du json {", ""):
            with self.subTest(entree=entree):
                r = jouer(self.SCRIPT, entree)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, "")

    def test_un_plan_lu_dans_un_fichier_qui_cite_notion_ne_rend_rien(self):
        # Témoin : le même plan sans URL, lu dans le même fichier, rend le rappel.
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "plan.md"
            chemin.write_text(PLAN_SANS_NOTION, encoding="utf-8")
            self.assertIn("additionalContext",
                          jouer(self.SCRIPT, entree_fichier_de_plan(str(chemin))).stdout)
            for url in ("https://www.notion.so/Plan-abc123", "https://app.notion.com/p/abc123"):
                with self.subTest(url=url):
                    chemin.write_text(f"Suivi : {url}\n1. Étape un", encoding="utf-8")
                    r = jouer(self.SCRIPT, entree_fichier_de_plan(str(chemin)))
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout, "")

    def test_un_plan_lu_dans_un_fichier_sans_url_rend_le_rappel(self):
        # Le plan n'est pas dans tool_input.plan : le chemin est dans tool_input, ou dans tool_response.
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "plan.md"
            chemin.write_text(PLAN_SANS_NOTION, encoding="utf-8")
            entrees = {
                "chemin dans tool_input": entree_fichier_de_plan(str(chemin)),
                "chemin dans tool_response": {"tool_name": "ExitPlanMode", "tool_input": {},
                                              "tool_response": {"planFilePath": str(chemin)}},
            }
            for nom, entree in entrees.items():
                with self.subTest(nom=nom):
                    r = jouer(self.SCRIPT, entree)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertIn("plans-notion:deleguer-a-haiku",
                                  json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_un_json_valide_sans_plan_ni_chemin_rend_le_rappel_par_defaut(self):
        # PostToolUse ne part que si ExitPlanMode a réussi : un plan a été approuvé.
        entrees = (
            {"tool_name": "ExitPlanMode", "tool_input": {}},
            {"tool_input": "pas un objet"},
            {"tool_name": "ExitPlanMode", "tool_input": {"planFilePath": "/chemin/qui/n/existe/pas.md"}},
            [],
        )
        for entree in entrees:
            with self.subTest(entree=entree):
                r = jouer(self.SCRIPT, entree)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("additionalContext", r.stdout)


def lecture(reponse, agent=None, chemin="/notes.md") -> dict:
    """Sortie d'un outil lu par le pilote ; ``agent`` présent = un sous-agent la porte."""
    entree = {"tool_name": "Read", "tool_input": {"file_path": chemin}, "tool_response": reponse}
    if agent is not None:
        entree["agent_id"] = agent
    return entree


class SignalerLecturePilote(JournalDeTest):
    """Hook PostToolUse sur Read|Bash|Grep|notion-fetch : rappel si la sortie dépasse 20 000 caractères.

    Le pilote se reconnaît à l'absence de ``agent_id`` ; un sous-agent le porte.
    Les témoins (b) et (c) rendent le rappel sur la même entrée sans ``agent_id``
    ou à 25 000 caractères, pour qu'un script muet ne passe pas le silence.
    """
    SCRIPT = "signaler_lecture_pilote.py"

    def test_un_rappel_ecrit_une_ligne_rappel(self):
        # Panne attrapée : un rappel de lecture injecté sans trace au journal.
        r = jouer(self.SCRIPT, lecture("x" * 20001))
        self.assertIn("additionalContext", r.stdout, r.stderr)
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("signaler_lecture_pilote", "PostToolUse", "rappel"))

    def test_sans_rappel_aucune_ligne_au_journal(self):
        r = jouer(self.SCRIPT, lecture("x" * 100))
        self.assertEqual(r.stdout, "")
        self.assertEqual(lignes_du_journal(self.journal), [])

    def test_une_lecture_de_25000_caracteres_sans_agent_id_rend_le_rappel(self):
        r = jouer(self.SCRIPT, lecture("a" * 25000))
        self.assertEqual(r.returncode, 0, r.stderr)
        rappel = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(rappel["hookEventName"], "PostToolUse")
        self.assertIn("Lecture de 25000 caractères dans le contexte du pilote", rappel["additionalContext"])
        self.assertIn("_partage/lecture-deleguee.md", rappel["additionalContext"])

    def test_la_meme_lecture_portee_par_un_sous_agent_ne_rend_rien(self):
        # Témoin : sans agent_id, la même entrée rend le rappel.
        self.assertIn("additionalContext", jouer(self.SCRIPT, lecture("a" * 25000)).stdout)
        for agent in ("agent-123", ""):
            with self.subTest(agent_id=agent):
                r = jouer(self.SCRIPT, lecture("a" * 25000, agent=agent))
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, "")

    def test_une_lecture_de_5000_caracteres_ne_rend_rien(self):
        # Témoin : la même entrée à 25 000 caractères rend le rappel.
        self.assertIn("additionalContext", jouer(self.SCRIPT, lecture("a" * 25000)).stdout)
        r = jouer(self.SCRIPT, lecture("a" * 5000))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")

    def test_une_entree_illisible_sort_en_zero_sans_rien_rendre(self):
        # Témoin : une entrée valide de 25 000 caractères rend le rappel.
        self.assertIn("additionalContext", jouer(self.SCRIPT, lecture("a" * 25000)).stdout)
        for entree in ("pas du json {", "", [], {"tool_name": "Read"}):
            with self.subTest(entree=entree):
                r = jouer(self.SCRIPT, entree)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, "")

    # Extra (hors budget de l'étape, justifié) : la panne « seuil mal placé à la frontière »
    # (``>=`` pour ``>``, ou seuil recopié à 20 001 ou 24 999) n'est pas vue par 5 000 et 25 000.
    def test_le_seuil_de_20000_caracteres_est_strict(self):
        self.assertEqual(jouer(self.SCRIPT, lecture("a" * 20000)).stdout, "")
        r = jouer(self.SCRIPT, lecture("a" * 20001))
        self.assertNotEqual(r.stdout, "", r.stderr)
        self.assertIn("Lecture de 20001 caractères", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])

    # Extra (justifié) : la panne « objet compté en enveloppe JSON » n'est pas vue par les tests de chaîne.
    # Une forme inconnue se compte en texte : les 20 001 « é » comptent 20 001, pas leur enveloppe
    # JSON (20 010), ni leur échappement si ensure_ascii était vrai.
    def test_une_sortie_objet_inconnue_se_compte_en_texte_sans_enveloppe(self):
        r = jouer(self.SCRIPT, lecture({"a": "é" * 20001}))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Lecture de 20001 caractères", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])
        # Témoin : 20 000 « é » de texte ne passent pas le seuil, même si l'enveloppe JSON le passerait.
        self.assertEqual(jouer(self.SCRIPT, lecture({"a": "é" * 20000})).stdout, "")

    # Panne attrapée : un Read de 25 000 caractères sous ~/.claude/plugins/ rend le rappel.
    # Témoin : le même Read hors de ce dossier rappelle (le journal reçoit alors sa ligne).
    def test_un_read_sous_le_dossier_des_plugins_ne_rappelle_pas(self):
        dans_les_plugins = str(Path.home() / ".claude" / "plugins" / "cache" / "notes.md")
        r = jouer(self.SCRIPT, lecture("a" * 25000, chemin=dans_les_plugins))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(lignes_du_journal(self.journal), [])
        self.assertIn("additionalContext", jouer(self.SCRIPT, lecture("a" * 25000)).stdout)

    # Panne attrapée : un Read de PDF comptait la longueur de son « base64 » (60 000) et rappelait à tort.
    # Attendu : une clé « base64 » ne se compte jamais. Témoin : un champ de texte de même taille rappelle.
    def test_un_pdf_lu_ne_compte_pas_son_base64(self):
        pdf = {"type": "pdf", "file": {"filePath": "a.pdf", "base64": "A" * 60000, "originalSize": 1}}
        r = jouer(self.SCRIPT, lecture(pdf))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(lignes_du_journal(self.journal), [])
        texte = {"type": "pdf", "file": {"filePath": "a.pdf", "texte": "a" * 25000}}
        self.assertIn("additionalContext", jouer(self.SCRIPT, lecture(texte)).stdout)

    # Panne attrapée : une image lue (base64 de 30 000 caractères) rend le rappel, son enveloppe passant le seuil.
    # Témoin : un Read de texte de même taille rappelle.
    def test_une_image_lue_ne_rappelle_pas(self):
        image = {"type": "image", "file": {"base64": "A" * 30000, "type": "image/png", "originalSize": 30000}}
        r = jouer(self.SCRIPT, lecture(image))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(lignes_du_journal(self.journal), [])
        self.assertIn("additionalContext", jouer(self.SCRIPT, lecture("a" * 25000)).stdout)

    # Panne attrapée : un Read de notebook (« file » sans « content ») comptait 0 caractère : une
    # cellule de 50 000 caractères ne rappelait rien. Témoin : un Read de texte (« file.content »)
    # ne compte que son contenu, pas le chemin, et rappelle à 25 000.
    def test_un_notebook_lu_se_compte_par_ses_cellules(self):
        notebook = {"type": "notebook", "file": {"filePath": "x.ipynb", "cells": [{"cell_type": "code", "source": "a" * 50000}]}}
        r = jouer(self.SCRIPT, lecture(notebook))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("additionalContext", r.stdout, r.stderr)
        n = int(re.search(r"Lecture de (\d+) caractères", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]).group(1))
        self.assertGreaterEqual(n, 50000, "les 50 000 caractères de la cellule doivent se compter")
        texte = {"type": "text", "file": {"filePath": "x.md", "content": "a" * 25000, "numLines": 1}}
        self.assertIn("Lecture de 25000 caractères", json.loads(jouer(self.SCRIPT, lecture(texte)).stdout)["hookSpecificOutput"]["additionalContext"])

    # Panne attrapée : une sortie Bash d'image (base64 de 30 000 caractères dans « stdout ») comptait
    # comme du texte et rappelait. Témoin : la même sortie sans « isImage » rappelle.
    def test_une_sortie_bash_d_image_ne_rappelle_pas(self):
        champs = {"stdout": "data:image/png;base64," + "A" * 30000, "stderr": "", "interrupted": False,
                  "isImage": True, "noOutputExpected": False}
        entree = {"tool_name": "Bash", "tool_input": {"command": "cat logo.png"}, "tool_response": champs}
        r = jouer(self.SCRIPT, entree)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertEqual(lignes_du_journal(self.journal), [])
        champs["isImage"] = False
        self.assertIn("additionalContext", jouer(self.SCRIPT, entree).stdout)

    # Panne attrapée : 19 000 caractères de sortie Bash, enveloppe JSON de plus de 21 000 (guillemets
    # échappés), rendent le rappel. Le texte rendu reste sous le seuil : pas de rappel.
    # Extra (justifié) : la panne « stderr ignoré » : Bash rend stdout et stderr, les deux se comptent.
    def test_une_sortie_bash_se_compte_en_texte_et_non_en_enveloppe(self):
        sortie = '"' * 2000 + "x" * 17000  # 19 000 caractères, 21 000 une fois échappés en JSON
        champs = {"stdout": sortie, "stderr": "", "interrupted": False, "isImage": False, "noOutputExpected": False}
        self.assertGreater(len(json.dumps(champs, ensure_ascii=False)), 20000, "précondition : enveloppe au-dessus du seuil")
        entree = {"tool_name": "Bash", "tool_input": {"command": "cat notes.md"}, "tool_response": champs}
        r = jouer(self.SCRIPT, entree)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        # Témoin : stdout et stderr additionnés font 20 001 caractères, et le rappel le dit.
        entree["tool_response"] = {"stdout": "x" * 10000, "stderr": "y" * 10001}
        rappel = json.loads(jouer(self.SCRIPT, entree).stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Lecture de 20001 caractères", rappel)

    # Panne attrapée : un résultat MCP (liste de blocs {type: text, text}) compté en enveloppe JSON.
    def test_un_bloc_mcp_se_compte_en_texte(self):
        r = jouer(self.SCRIPT, lecture([{"type": "text", "text": "a" * 20000}]))
        self.assertEqual(r.stdout, "", "20 000 caractères de texte ne passent pas le seuil")
        r = jouer(self.SCRIPT, lecture([{"type": "text", "text": "a" * 20001}]))
        self.assertIn("Lecture de 20001 caractères", json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"])

    # Garde (déjà vert avant le correctif) : une forme sans texte ne lève pas et ne rappelle pas.
    def test_une_forme_sans_texte_ne_leve_pas_et_ne_rappelle_pas(self):
        for reponse in (None, 42, True):
            with self.subTest(reponse=reponse):
                r = jouer(self.SCRIPT, lecture(reponse))
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, "")


class RappelMethodeHermes(JournalDeTest):
    """Hook SessionStart : rappel de la méthode dans une session lancée par Hermes.

    Le marqueur est la variable ``HERMES_SESSION`` (``code`` ou ``revue``), seul
    contrat avec hermes-custom. Les tests fixent l'environnement eux-mêmes : une
    session Hermes peut porter la variable, et le test ne doit pas en dépendre.
    """
    SCRIPT = "rappel_methode_hermes.py"
    DEMARRAGE = {"hook_event_name": "SessionStart", "source": "startup"}

    def test_un_rappel_ecrit_une_ligne_rappel(self):
        # Panne attrapée : une consigne de méthode injectée sans trace au journal.
        self.assertNotEqual(self.consigne(self.lancer(self.DEMARRAGE, marqueur="code")), "")
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("rappel_methode_hermes", "SessionStart", "rappel"))

    def test_sans_rappel_aucune_ligne_au_journal(self):
        self.assertEqual(self.consigne(self.lancer(self.DEMARRAGE)), "")
        self.assertEqual(lignes_du_journal(self.journal), [])

    def lancer(self, entree, marqueur=None) -> subprocess.CompletedProcess:
        env = {cle: valeur for cle, valeur in os.environ.items() if cle != "HERMES_SESSION"}
        if marqueur is not None:
            env["HERMES_SESSION"] = marqueur
        brut = entree if isinstance(entree, str) else json.dumps(entree)
        return subprocess.run([sys.executable, str(HOOKS / self.SCRIPT)], input=brut,
                              capture_output=True, text=True, timeout=30, env=env)

    def consigne(self, r) -> str:
        """Le texte injecté, ou ``""`` si le hook s'est tu."""
        if r.stdout == "":
            return ""
        sortie = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(sortie["hookEventName"], "SessionStart")
        return sortie["additionalContext"]

    def test_une_session_code_recoit_le_skill_deleguer_a_haiku_nomme(self):
        r = self.lancer(self.DEMARRAGE, marqueur="code")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("plans-notion:deleguer-a-haiku", self.consigne(r))

    def test_une_session_revue_nomme_l_enqueteur_sans_deleguer_l_ecriture(self):
        # Sans l'enquêteur nommé, la session de revue ne sait pas qui lit à sa place.
        r = self.lancer(self.DEMARRAGE, marqueur="revue")
        self.assertEqual(r.returncode, 0, r.stderr)
        consigne = self.consigne(r)
        self.assertIn("plans-notion:enqueteur", consigne)
        self.assertNotIn("deleguer-a-haiku", consigne)
        self.assertNotIn("executant", consigne.lower())

    def test_sans_marqueur_connu_le_hook_se_tait(self):
        # « codes » est une valeur proche : un contrôle par préfixe la prendrait pour « code ».
        for marqueur in (None, "", "autre", "codes"):
            with self.subTest(marqueur=marqueur):
                r = self.lancer(self.DEMARRAGE, marqueur=marqueur)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, "")

    def test_une_entree_illisible_sort_en_zero_sans_rien_rendre(self):
        # Le marqueur est posé à chaque valeur utile : l'entrée illisible doit taire
        # le hook même quand la session est une session Hermes.
        for marqueur in ("code", "revue", None):
            for entree in ("pas du json {", ""):
                with self.subTest(marqueur=marqueur, entree=entree):
                    r = self.lancer(entree, marqueur=marqueur)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout, "")


# --- garde de fin de tour et retrait des worktrees clos (plan Hal, étape 2) ---

SESSION_LOCALE = "loc-hal-1"
PAGE = "3a1b2c3d-0000-4000-8000-000000000001"
ENV_GIT_IDENTITE = {"GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                    "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}


def fiche_de_test(session: str, **champs) -> dict:
    """Une fiche telle que plan-en-cours.py l'écrit à l'ouverture ; ``champs`` la fait évoluer."""
    fiche = {"page_id": PAGE, "titre": "Hal veille", "depot": "benjaminge73/mes-skills",
             "branche": "feat/hal-veille-plans", "worktree": "/nonexistant/worktree",
             "pr": None, "session_id": None, "session_locale": session, "etat": "en cours",
             "raison_attente": None, "etapes_faites": None, "etapes_restantes": None,
             "relances": 0, "sonnette": None, "maj": "2026-11-17T00:00:00Z",
             "origine": "terminal du VPS"}
    fiche.update(champs)
    return fiche


class GardeFinDeTour(JournalDeTest):
    """Le hook ``Stop`` retient la fin de tour d'un plan en cours, sans réseau ni modèle.

    Contrat observé : sortie vide et code 0 = laisser passer ; sortie JSON
    ``{"decision": "block", "reason": ...}`` et code 0 = retenir la session.
    """
    SCRIPT = "garde_fin_de_tour.py"

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.etat = Path(tmp.name) / "etat"
        self.dossier = self.etat / "plans-notion" / "plans-en-cours"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        self.env["XDG_STATE_HOME"] = str(self.etat)

    def poser(self, **champs):
        self.dossier.mkdir(parents=True, exist_ok=True)
        chemin = self.dossier / f"{SESSION_LOCALE}.json"
        chemin.write_text(json.dumps(fiche_de_test(SESSION_LOCALE, **champs)), encoding="utf-8")

    def lire(self) -> dict:
        return json.loads((self.dossier / f"{SESSION_LOCALE}.json").read_text(encoding="utf-8"))

    def jouer(self, *, stop_hook_active=False, background_tasks=(), session_crons=(), entree=None):
        if entree is None:
            entree = {"session_id": SESSION_LOCALE, "stop_hook_active": stop_hook_active,
                      "last_assistant_message": "étape 2 terminée", "background_tasks": list(background_tasks),
                      "session_crons": list(session_crons)}
        brut = entree if isinstance(entree, str) else json.dumps(entree)
        return subprocess.run([sys.executable, str(HOOKS / self.SCRIPT)], input=brut,
                              capture_output=True, text=True, timeout=30, env=self.env)

    def assertPasse(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")

    def assertBloque(self, r) -> str:
        self.assertEqual(r.returncode, 0, r.stderr)
        decision = json.loads(r.stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertTrue(decision["reason"].strip(), "une retenue sans consigne ne sert à rien")
        return decision["reason"]

    def test_une_retenue_ecrit_une_ligne_retenue(self):
        # Panne attrapée : une fin de tour retenue par la garde sans trace au journal.
        self.poser(etat="en cours")
        self.assertBloque(self.jouer())
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("garde_fin_de_tour", "Stop", "retenue"))

    def test_sans_retenue_aucune_ligne_au_journal(self):
        self.assertPasse(self.jouer())
        self.assertEqual(lignes_du_journal(self.journal), [])

    def test_garde_sans_fiche_ne_fait_rien(self):
        # Une session ordinaire n'a pas de fiche : elle ne doit jamais être retenue.
        self.assertPasse(self.jouer())

    def test_garde_fiche_en_cours_bloque_et_compte_une_relance(self):
        self.poser(etat="en cours")
        self.assertBloque(self.jouer())
        self.assertEqual(self.lire()["relances"], 1)

    def test_garde_en_cours_retenue_nomme_la_commande_de_mise_en_attente(self):
        # Panne attrapée : un pilote retenu par la garde qui ne sait pas comment en sortir
        # (il relancerait l'étape sans fin, ou taira un blocage voulu). Le message doit nommer la sortie.
        self.poser(etat="en cours")
        reason = self.assertBloque(self.jouer())
        self.assertIn("plan-en-cours.py attendre --raison", reason)

    def test_garde_stop_hook_actif_laisse_passer_sans_compter(self):
        # Sans ce garde, la retenue relance la session qui relance la retenue sans fin.
        self.poser(etat="en cours")
        self.assertPasse(self.jouer(stop_hook_active=True))
        self.assertEqual(self.lire()["relances"], 0)

    def test_garde_fiche_en_attente_laisse_passer(self):
        self.poser(etat="attente", raison_attente="relecture par Benjamin")
        self.assertPasse(self.jouer())

    def test_garde_seuil_de_relances_atteint_laisse_passer(self):
        # Trois relances sans avancée : la garde se tait pour que Hal regarde.
        self.poser(etat="en cours", relances=3)
        self.assertPasse(self.jouer())
        self.assertEqual(self.lire()["relances"], 3)

    def test_garde_fiche_illisible_laisse_passer_sans_erreur(self):
        self.dossier.mkdir(parents=True, exist_ok=True)
        (self.dossier / f"{SESSION_LOCALE}.json").write_text("{ pas du json", encoding="utf-8")
        self.assertPasse(self.jouer())

    def test_garde_entree_illisible_laisse_passer_meme_avec_une_fiche_en_cours(self):
        # La fiche en cours seule bloquerait : le test prouve que c'est l'entrée illisible qui tait la garde.
        self.poser(etat="en cours")
        self.assertPasse(self.jouer(entree="pas du json {"))

    def test_garde_taches_de_fond_en_cours_laissent_passer(self):
        self.poser(etat="en cours")
        self.assertPasse(self.jouer(background_tasks=[{"id": "veille"}]))
        self.assertEqual(self.lire()["relances"], 0)

    def test_garde_reveil_programme_en_cours_laisse_passer(self):
        # Autre panne attrapée : la garde retient une session qui a déjà armé son réveil.
        self.poser(etat="en cours")
        self.assertPasse(self.jouer(session_crons=[{"id": "reveil"}]))

    def test_garde_a_merger_sans_tache_ni_reveil_ni_sonnette_retient_avec_la_consigne_neuve(self):
        # Panne attrapée : la consigne périmée (réveil de 15 minutes, « lis ta boîte ») reviendrait.
        self.poser(etat="a merger", pr=7)
        reason = self.assertBloque(self.jouer())
        self.assertIn("tâche de fond", reason)
        self.assertIn("attendre --raison", reason)
        self.assertIn("60 min", reason)
        self.assertNotIn("15 minutes", reason)
        self.assertNotIn("lis ta boîte", reason)

    def test_garde_a_merger_avec_tache_de_fond_laisse_passer(self):
        # Panne attrapée : une fiche a merger dont une tâche de fond attend le merge serait retenue à tort.
        self.poser(etat="a merger", pr=7)
        self.assertPasse(self.jouer(background_tasks=[{"id": "attente-merge"}]))

    def test_garde_a_merger_avec_sonnette_laisse_passer(self):
        self.poser(etat="a merger", pr=7, sonnette="declencheur-1")
        self.assertPasse(self.jouer())

    def test_garde_a_merger_avec_reveil_arme_laisse_passer(self):
        # Autre panne attrapée : la garde réclame un réveil à une session qui en a déjà un.
        self.poser(etat="a merger", pr=7)
        self.assertPasse(self.jouer(session_crons=[{"id": "reveil"}]))


class RetirerWorktreesClos(unittest.TestCase):
    """Le hook ``SessionStart`` retire un worktree dont le plan est fini, et rien d'autre.

    Le cas favorable exige les trois preuves : PR mergée, au SHA de la branche
    locale, arbre du worktree propre. Tout le reste laisse le worktree en place.
    """
    SCRIPT = "retirer_worktrees_clos.py"
    DEPOT = "benjaminge73/mes-skills"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        racine = Path(tmp.name)
        self.principal = racine / "depot"
        self.worktree = racine / "worktrees" / "feat-x"
        self.dossier = racine / "etat" / "plans-notion" / "plans-en-cours"
        self.bin = racine / "bin"
        self.bin.mkdir()
        # Sessions isolées : aucune session réelle du poste ne doit peser sur ces tests.
        self.sessions = racine / "sessions"
        self.sessions.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "GIT_", "PLANS_NOTION_"))}
        self.env["XDG_STATE_HOME"] = str(racine / "etat")
        self.env["PLANS_NOTION_SESSIONS_DIR"] = str(self.sessions)
        # Journal isolé : chaque conservation y est écrite, jamais dans le vrai journal du poste.
        self.journal = racine / "journal"
        self.env["PLANS_NOTION_JOURNAL_DIR"] = str(self.journal)
        self.env["PATH"] = f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}"
        self._depot_avec_un_worktree()

    def _git(self, *args, cwd) -> str:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                           env={**self.env, **ENV_GIT_IDENTITE}, check=True)
        return r.stdout.strip()

    def _depot_avec_un_worktree(self):
        self.principal.mkdir(parents=True)
        self._git("init", "-q", "-b", "main", cwd=self.principal)
        (self.principal / "a.txt").write_text("base\n", encoding="utf-8")
        self._git("add", "a.txt", cwd=self.principal)
        self._git("commit", "-q", "-m", "base", cwd=self.principal)
        self.worktree.parent.mkdir(parents=True)
        self._git("worktree", "add", "-q", "-b", "feat/x", str(self.worktree), cwd=self.principal)
        (self.worktree / "b.txt").write_text("travail\n", encoding="utf-8")
        self._git("add", "b.txt", cwd=self.worktree)
        self._git("commit", "-q", "-m", "travail", cwd=self.worktree)
        self.sha = self._git("rev-parse", "HEAD", cwd=self.worktree)

    def poser_fiche(self, **champs):
        self.dossier.mkdir(parents=True, exist_ok=True)
        fiche = fiche_de_test("loc-retrait-1", pr=7, etat="a merger", branche="feat/x",
                              worktree=str(self.worktree), depot=self.DEPOT, titre="Plan de test")
        fiche.update(champs)
        (self.dossier / "loc-retrait-1.json").write_text(json.dumps(fiche), encoding="utf-8")

    def lire_fiche(self) -> dict:
        return json.loads((self.dossier / "loc-retrait-1.json").read_text(encoding="utf-8"))

    def poser_fiche_de(self, cle: str, *, worktree: Path, branche: str, pr: int):
        """Une seconde fiche, pour un autre worktree : même dépôt, même plan de test."""
        self.dossier.mkdir(parents=True, exist_ok=True)
        fiche = fiche_de_test(cle, pr=pr, etat="a merger", branche=branche,
                              worktree=str(worktree), depot=self.DEPOT, titre=f"Plan {cle}")
        (self.dossier / f"{cle}.json").write_text(json.dumps(fiche), encoding="utf-8")

    def lire_fiche_de(self, cle: str) -> dict:
        return json.loads((self.dossier / f"{cle}.json").read_text(encoding="utf-8"))

    def worktree_au_sha(self, nom: str) -> Path:
        """Un second worktree, branche neuve posée sur le même commit que le premier."""
        chemin = self.worktree.parent / nom
        self._git("worktree", "add", "-q", "-b", f"feat/{nom}", str(chemin), self.sha, cwd=self.principal)
        return chemin

    def poser_session(self, nom: str, donnees):
        """Un fichier ``<nom>.json`` dans le dossier de sessions ; ``donnees`` brut si c'est une chaîne."""
        corps = donnees if isinstance(donnees, str) else json.dumps(donnees)
        (self.sessions / f"{nom}.json").write_text(corps, encoding="utf-8")

    def pid_mort(self) -> int:
        """Le pid d'un processus déjà terminé et attendu : il n'existe plus."""
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        return p.pid

    def faux_gh(self, sortie: str | None, code: int = 0):
        """Un ``gh`` jetable sur le PATH : il rend la sortie donnée, sans aucun réseau."""
        corps = "#!/bin/sh\n"
        if sortie is not None:
            corps += f"printf '%s\\n' '{sortie}'\n"
        corps += f"exit {code}\n"
        chemin = self.bin / "gh"
        chemin.write_text(corps, encoding="utf-8")
        chemin.chmod(0o755)

    def pr_dans_cet_etat(self, etat: str, sha: str | None = None):
        self.faux_gh(json.dumps({"state": etat, "headRefOid": sha or self.sha}))

    def jouer(self, cwd: Path | None = None) -> subprocess.CompletedProcess:
        cwd = cwd or self.principal
        entree = json.dumps({"session_id": "loc-session-courante", "cwd": str(cwd)})
        return subprocess.run([sys.executable, str(HOOKS / self.SCRIPT)], input=entree,
                              capture_output=True, text=True, timeout=60, env=self.env, cwd=cwd)

    def assertRienRetire(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.worktree.is_dir(), "le worktree a été retiré alors que la preuve manque")
        self.assertEqual(self.lire_fiche()["etat"], "a merger", "la fiche a été close sans retrait")

    def test_retirer_pr_mergee_au_meme_commit_et_arbre_propre_retire_le_worktree(self):
        self.pr_dans_cet_etat("MERGED")
        self.poser_fiche()
        r = self.jouer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.worktree.exists(), "le worktree clos n'a pas été retiré")
        self.assertEqual(self.lire_fiche()["etat"], "clos")
        # Le retrait se dit sur stdout, une ligne ; il ne va pas au journal (ce n'est pas une conservation).
        self.assertIn("worktree retiré", r.stdout)
        self.assertEqual(lignes_du_journal(self.journal), [])
        # Le hook retire le worktree, jamais la branche : elle doit rester, pour le balayeur.
        self._git("rev-parse", "--verify", "refs/heads/feat/x", cwd=self.principal)

    def test_session_vivante_reste_muette_et_sa_conservation_va_au_journal(self):
        # Panne attrapée : une ligne de conservation imprimée sur stdout, donc dans le contexte de la session.
        self.pr_dans_cet_etat("MERGED")
        self.poser_fiche()
        self.poser_session("loc-retrait-1-pid", {"pid": os.getpid(), "sessionId": "loc-retrait-1"})
        r = self.jouer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "", "une conservation a été imprimée dans le contexte de la session")
        self.assertTrue(self.worktree.is_dir(), "le worktree d'une session vivante a été retiré")
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne de conservation attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("retirer_worktrees_clos", "SessionStart", "conservation"))
        self.assertEqual(lignes[0]["motif"], "session de la fiche encore vivante")

    def test_arbre_sale_reste_muet_et_sa_raison_va_au_journal(self):
        # Panne attrapée : la conservation d'un arbre sale imprimée sur stdout au lieu du journal.
        self.pr_dans_cet_etat("MERGED")
        self.poser_fiche()
        (self.worktree / "b.txt").write_text("modifié sans commit\n", encoding="utf-8")
        r = self.jouer()
        self.assertRienRetire(r)
        self.assertEqual(r.stdout, "", "une conservation a été imprimée dans le contexte de la session")
        self.assertEqual([ligne["motif"] for ligne in lignes_du_journal(self.journal)], ["arbre non propre"])

    def test_retirer_arbre_sale_ne_retire_rien(self):
        self.pr_dans_cet_etat("MERGED")
        self.poser_fiche()
        (self.worktree / "b.txt").write_text("modifié sans commit\n", encoding="utf-8")
        self.assertRienRetire(self.jouer())

    def test_retirer_commit_local_en_avance_sur_la_pr_mergee_ne_retire_rien(self):
        self.pr_dans_cet_etat("MERGED", sha=self.sha)
        self.poser_fiche()
        self._git("commit", "-q", "--allow-empty", "-m", "commit ultérieur au merge", cwd=self.worktree)
        self.assertRienRetire(self.jouer())

    def test_retirer_gh_en_panne_ne_retire_rien(self):
        self.faux_gh(None, code=1)
        self.poser_fiche()
        self.assertRienRetire(self.jouer())

    def test_retirer_pr_encore_ouverte_ne_retire_rien(self):
        # Autre panne attrapée : un worktree dont la PR n'est pas encore mergée.
        self.pr_dans_cet_etat("OPEN")
        self.poser_fiche()
        self.assertRienRetire(self.jouer())

    def test_retirer_worktree_de_la_session_courante_ne_retire_rien(self):
        # Autre panne attrapée : le hook retire le dossier où tourne la session qui démarre.
        self.pr_dans_cet_etat("MERGED")
        self.poser_fiche()
        self.assertEqual(self.jouer(cwd=self.worktree).returncode, 0)
        self.assertTrue(self.worktree.is_dir(), "le worktree de la session courante a été retiré")
        self.assertEqual(self.lire_fiche()["etat"], "a merger")

    def test_worktree_d_une_session_vivante_reste_en_place_quand_une_autre_session_demarre(self):
        # Panne attrapée : la session B retire le worktree de la session A, encore vivante, et close sa fiche.
        # La session morte (A' : fichier de session resté là, pid mort) doit, elle, perdre son worktree.
        self.pr_dans_cet_etat("MERGED")
        ecarte = self.worktree_au_sha("y")
        self.poser_fiche_de("loc-vivante", worktree=self.worktree, branche="feat/x", pr=7)
        self.poser_fiche_de("loc-morte", worktree=ecarte, branche="feat/y", pr=8)
        self.poser_session("loc-vivante-pid", {"pid": os.getpid(), "sessionId": "loc-vivante"})
        self.poser_session("loc-morte-pid", {"pid": self.pid_mort(), "sessionId": "loc-morte"})
        fiche_vivante_avant = self.lire_fiche_de("loc-vivante")

        r = self.jouer()

        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.worktree.is_dir(), "le worktree d'une session vivante a été retiré")
        self.assertEqual(self.lire_fiche_de("loc-vivante"), fiche_vivante_avant, "la fiche d'une session vivante a bougé")
        self.assertFalse(ecarte.exists(), "le worktree d'une session morte n'a pas été retiré")
        self.assertEqual(self.lire_fiche_de("loc-morte")["etat"], "clos")

    def test_fichier_de_session_illisible_d_un_pid_vivant_ne_retire_rien(self):
        # Panne attrapée : un fichier de session illisible, dont le pid tourne, ne doit pas laisser retirer.
        # Dans le doute, la session est vivante.
        self.pr_dans_cet_etat("MERGED")
        self.poser_fiche()
        self.poser_session(str(os.getpid()), "{ pas du json")
        self.assertRienRetire(self.jouer())

    def test_worktree_dont_la_tete_est_detachee_en_avance_ne_retire_rien(self):
        # Panne attrapée : HEAD détaché et en avance d'un commit, la branche reste au SHA du merge.
        # Le commit serait perdu au retrait.
        self.pr_dans_cet_etat("MERGED", sha=self.sha)
        self.poser_fiche()
        self._git("checkout", "-q", "--detach", cwd=self.worktree)
        self._git("commit", "-q", "--allow-empty", "-m", "commit détaché après le merge", cwd=self.worktree)
        self.assertRienRetire(self.jouer())

    def ignorer_dans_le_depot(self, *motifs: str):
        """Ajoute des motifs au fichier d'exclusion du dépôt, commun à tous ses worktrees."""
        exclure = self.principal / ".git" / "info" / "exclude"
        with exclure.open("a", encoding="utf-8") as f:
            f.write("".join(f"{motif}\n" for motif in motifs))

    def test_fichier_ignore_hors_cache_retient_le_worktree(self):
        # Panne attrapée : `git worktree remove` sans --force efface un fichier ignoré (ici un .env) sans rien dire.
        # Le worktree doit rester, et la raison va au journal.
        # Revue : un cache connu ignoré à côté du .env (``__pycache__/x.pyc``) rend le test sensible à ``any`` -> ``all``
        # dans le hook : avec ``all``, le seul fichier hors cache ne suffirait plus à retenir le worktree.
        self.ignorer_dans_le_depot(".env", "__pycache__/")
        (self.worktree / ".env").write_text("CLE=factice\n", encoding="utf-8")
        (self.worktree / "__pycache__").mkdir()
        (self.worktree / "__pycache__" / "x.pyc").write_bytes(b"\x00")
        self._git("check-ignore", "-q", ".env", cwd=self.worktree)  # prémisse : le fichier est bien ignoré
        self._git("check-ignore", "-q", "__pycache__/x.pyc", cwd=self.worktree)  # prémisse : le cache l'est aussi
        self.pr_dans_cet_etat("MERGED")
        self.poser_fiche()
        self.assertRienRetire(self.jouer())
        self.assertEqual((self.worktree / ".env").read_text(encoding="utf-8"), "CLE=factice\n")
        self.assertEqual([ligne["motif"] for ligne in lignes_du_journal(self.journal)],
                         ["fichier ignoré hors caches connus"])

    def test_caches_connus_ignores_ne_retiennent_pas_le_worktree(self):
        # Garde contre un excès de prudence, qui ne tient pas une panne nommée : les six caches connus,
        # ignorés, ne doivent pas bloquer le retrait, sinon un dépôt avec dépendances installées ne se retire jamais.
        caches = [".venv", ".pytest_cache", "__pycache__", "node_modules", "tuiles-cache", "polices-cache"]
        self.ignorer_dans_le_depot(*[f"{cache}/" for cache in caches])
        for cache in caches:
            (self.worktree / cache / "sous").mkdir(parents=True)
            (self.worktree / cache / "sous" / "f").write_text("cache\n", encoding="utf-8")
        self.pr_dans_cet_etat("MERGED")
        self.poser_fiche()
        r = self.jouer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.worktree.exists(), "un cache connu ignoré a bloqué le retrait du worktree")
        self.assertEqual(self.lire_fiche()["etat"], "clos")


class RefuserRevueSansAvis(JournalDeTest):
    """Hook PreToolUse : pas de passage à « en revue » sans avis de Hal au registre.

    Lancé en sous-processus, avec le registre (``HERMES_RELECTURES_DIR``) et le
    script de Hal (``PLANS_NOTION_DEMANDER_A_HAL``) dans un dossier temporaire.
    Un hook absent fait échouer ``setUp`` : sans cela, le code 2 que Python rend
    pour un fichier introuvable aurait l'air d'un refus réussi.
    """
    SCRIPT = "refuser_revue_sans_avis.py"
    PAGE = "3a1f5c2e-8b7d-4e6a-9f10-2c3d4e5f6a7b"
    PAGE_MAITRE = "7c9e0d1f-2a3b-4c5d-8e6f-1a2b3c4d5e6f"

    def setUp(self):
        super().setUp()
        self.assertTrue((HOOKS / self.SCRIPT).is_file(), f"hook absent : {HOOKS / self.SCRIPT}")
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name)
        self.registre = self.racine / "relectures"
        self.registre.mkdir()
        self.hal = self.racine / "demander_a_hal.py"
        self.hal.write_text("RELECTURE_DISPONIBLE = True\n", encoding="utf-8")
        self.env = {**os.environ,
                    "PLANS_NOTION_DEMANDER_A_HAL": str(self.hal),
                    "HERMES_RELECTURES_DIR": str(self.registre)}

    def jouer(self, entree) -> subprocess.CompletedProcess:
        brut = entree if isinstance(entree, str) else json.dumps(entree)
        return subprocess.run([sys.executable, str(HOOKS / self.SCRIPT)], input=brut,
                              capture_output=True, text=True, timeout=30, env=self.env)

    def refuse(self, entree):
        r = self.jouer(entree)
        self.assertEqual(r.returncode, 2, f"aurait dû être refusée : {r.stderr}")
        self.assertIn("relire", r.stderr)

    def permis(self, entree):
        r = self.jouer(entree)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout + r.stderr, "")

    def poser_registre(self, *tours, page=PAGE):
        fichier = self.registre / f"{page.replace('-', '')}.json"
        fichier.write_text(json.dumps({"page": f"https://www.notion.so/{page.replace('-', '')}",
                                       "tours": list(tours)}), encoding="utf-8")

    @staticmethod
    def tour(numero, issue="ok", verdict="OK", reserves=0):
        return {"tour": numero, "date": "2026-11-19T09:00:00+00:00", "issue": issue,
                "verdict": verdict, "reserves": reserves, "duree_s": 120,
                "commandes": [], "ecritures": []}

    def mise_a_jour(self, statut, page=PAGE):
        return {"tool_name": OUTIL_UPDATE,
                "tool_input": {"page_id": page, "command": "update_properties",
                               "properties": {"Statut": statut}}}

    def creation(self, statut):
        return {"tool_name": OUTIL_CREATE,
                "tool_input": {"pages": [{"properties": {"Titre": "t", "Statut": statut}}]}}

    def composio(self, slug, charge):
        return bash(f"composio execute {slug} -d '{json.dumps(charge, ensure_ascii=False)}'")

    def test_un_refus_ecrit_une_ligne_refus(self):
        # Panne attrapée : une mise en revue refusée sans trace au journal.
        self.refuse(self.mise_a_jour("en revue"))
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("refuser_revue_sans_avis", "PreToolUse", "refus"))

    def test_une_mise_en_revue_sans_registre_est_refusee_et_cite_relire(self):
        self.refuse(self.mise_a_jour("en revue"))

    def test_un_tour_1_ok_au_registre_permet_la_mise_en_revue(self):
        self.poser_registre(self.tour(1, verdict="OK"))
        self.permis(self.mise_a_jour("en revue"))

    def test_un_tour_1_avec_reserves_seul_refuse_la_mise_en_revue(self):
        self.poser_registre(self.tour(1, verdict="RESERVES", reserves=2))
        self.refuse(self.mise_a_jour("en revue"))

    def test_un_tour_2_rendu_permet_la_mise_en_revue(self):
        self.poser_registre(self.tour(1, verdict="RESERVES", reserves=2),
                            self.tour(2, verdict="RESERVES", reserves=1))
        self.permis(self.mise_a_jour("en revue"))

    def test_deux_tours_en_echec_ne_bloquent_pas_la_session(self):
        self.poser_registre(self.tour(1, issue="delai", verdict=None),
                            self.tour(2, issue="code", verdict=None))
        r = self.jouer(self.mise_a_jour("en revue"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_deux_echecs_au_tour_1_valent_un_avis_rendu(self):
        # relire fait un appel par exécution : le repli « la session relance une fois »
        # peut noter deux échecs tous deux au tour 1. Ils valent un avis rendu.
        self.poser_registre(self.tour(1, issue="delai", verdict=None),
                            self.tour(1, issue="code", verdict=None))
        self.permis(self.mise_a_jour("en revue"))

    def test_deux_echecs_au_tour_2_apres_un_tour_1_reserve_valent_un_avis_rendu(self):
        self.poser_registre(self.tour(1, verdict="RESERVES", reserves=2),
                            self.tour(2, issue="delai", verdict=None),
                            self.tour(2, issue="code", verdict=None))
        self.permis(self.mise_a_jour("en revue"))

    def test_un_seul_echec_note_ne_permet_pas_la_mise_en_revue(self):
        with self.subTest("au tour 1"):
            self.poser_registre(self.tour(1, issue="delai", verdict=None))
            self.refuse(self.mise_a_jour("en revue"))
        with self.subTest("au tour 2, après un tour 1 réservé"):
            self.poser_registre(self.tour(1, verdict="RESERVES", reserves=2),
                                self.tour(2, issue="code", verdict=None))
            self.refuse(self.mise_a_jour("en revue"))

    def test_une_page_de_plan_maitre_sans_registre_est_refusee_comme_les_autres(self):
        # Le hook ne voit que page_id : un plan maître n'a aucune exemption.
        self.refuse(self.mise_a_jour("en revue", page=self.PAGE_MAITRE))

    def test_sans_script_de_hal_ou_sans_son_marqueur_le_hook_reste_inactif(self):
        with self.subTest("script absent"):
            self.hal.unlink()
            self.assertEqual(self.jouer(self.mise_a_jour("en revue")).returncode, 0)
        with self.subTest("script sans RELECTURE_DISPONIBLE"):
            self.hal.write_text("print('autre chose')\n", encoding="utf-8")
            self.assertEqual(self.jouer(self.mise_a_jour("en revue")).returncode, 0)

    def test_un_passage_a_brouillon_n_est_pas_bloque(self):
        self.permis(self.mise_a_jour("brouillon"))

    def test_une_creation_de_page_en_revue_sans_avis_est_refusee(self):
        self.refuse(self.creation("en revue"))

    def test_composio_qui_pose_en_revue_sans_avis_est_refuse_en_ligne_et_depuis_un_fichier(self):
        charge = {"page_id": self.PAGE, "properties": {"Statut": "en revue"}}
        with self.subTest("charge en ligne"):
            self.refuse(self.composio("NOTION_UPDATE_PAGE", charge))
        with self.subTest("charge dans un fichier"):
            fichier = self.racine / "charge.json"
            fichier.write_text(json.dumps(charge, ensure_ascii=False), encoding="utf-8")
            self.refuse(bash(f"composio execute NOTION_UPDATE_PAGE -d @{fichier}"))

    def test_composio_appele_par_chemin_absolu_pose_la_meme_garde(self):
        charge = {"page_id": self.PAGE, "properties": {"Statut": "en revue"}}
        fichier = self.racine / "charge.json"
        fichier.write_text(json.dumps(charge, ensure_ascii=False), encoding="utf-8")
        with self.subTest("chemin absolu, charge en ligne"):
            self.refuse(bash(f"~/.local/bin/composio execute NOTION_UPDATE_PAGE "
                             f"-d '{json.dumps(charge, ensure_ascii=False)}'"))
        with self.subTest("chemin absolu, charge dans un fichier"):
            self.refuse(bash(f"~/.local/bin/composio execute NOTION_UPDATE_PAGE -d @{fichier}"))

    def test_charge_collee_a_son_option_est_lue_comme_une_charge_en_fichier(self):
        charge = {"page_id": self.PAGE, "properties": {"Statut": "en revue"}}
        fichier = self.racine / "charge.json"
        fichier.write_text(json.dumps(charge, ensure_ascii=False), encoding="utf-8")
        with self.subTest("--data=@fichier"):
            self.refuse(bash(f"composio execute NOTION_UPDATE_PAGE --data=@{fichier}"))
        with self.subTest("-d@fichier"):
            self.refuse(bash(f"composio execute NOTION_UPDATE_PAGE -d@{fichier}"))

    def test_une_entree_illisible_laisse_passer_avec_un_mot_sur_stderr(self):
        for entree in ("pas du json {", ""):
            with self.subTest(entree=entree):
                r = self.jouer(entree)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertNotEqual(r.stderr.strip(), "")

    def test_composio_markdown_qui_cite_en_revue_est_permis(self):
        # NOTION_UPDATE_PAGE est le préfixe de NOTION_UPDATE_PAGE_MARKDOWN : seul le slug
        # entier, avec une charge qui pose Statut, est refusé.
        charge = {"page_id": self.PAGE, "type": "update_content",
                  "update_content": {"content_updates": [
                      {"old_str": "Statut : brouillon", "new_str": "Statut : en revue"}]}}
        self.permis(self.composio("NOTION_UPDATE_PAGE_MARKDOWN", charge))

    # L'id Notion est les 32 derniers caractères hexadécimaux de l'adresse : un titre qui
    # finit par un caractère hexadécimal (« revue » finit par e) ne doit pas décaler l'id.
    IDENT = "396b8cc8aa1d8009b32fdd28f3ed3b20"

    def avis_pour_id(self, ident, *tours):
        (self.registre / f"{ident}.json").write_text(json.dumps({"tours": list(tours)}), encoding="utf-8")

    def test_adresse_dont_le_titre_finit_par_e_retrouve_son_avis(self):
        self.avis_pour_id(self.IDENT, self.tour(1, verdict="OK"))
        url = f"https://www.notion.so/Hal-relit-le-plan-avant-qu-il-passe-en-revue-{self.IDENT}"
        self.permis(self.mise_a_jour("en revue", page=url))

    def test_adresse_dont_le_titre_finit_par_decafe_retrouve_son_avis(self):
        self.avis_pour_id(self.IDENT, self.tour(1, verdict="OK"))
        url = f"https://www.notion.so/Essai-decafe-{self.IDENT}"
        self.permis(self.mise_a_jour("en revue", page=url))

    def test_adresse_avec_requete_et_ancre_ne_lit_pas_les_hexadecimaux_de_la_requete(self):
        self.avis_pour_id(self.IDENT, self.tour(1, verdict="OK"))
        url = f"https://www.notion.so/Essai-decafe-{self.IDENT}?v=0123456789abcdef0123456789abcdef#bloc"
        self.permis(self.mise_a_jour("en revue", page=url))

    def test_uuid_avec_tirets_et_id_nu_retrouvent_le_meme_avis(self):
        self.avis_pour_id(self.IDENT, self.tour(1, verdict="OK"))
        with self.subTest("UUID avec tirets"):
            self.permis(self.mise_a_jour("en revue", page="396b8cc8-aa1d-8009-b32f-dd28f3ed3b20"))
        with self.subTest("id nu"):
            self.permis(self.mise_a_jour("en revue", page=self.IDENT))

    def test_le_hook_de_revue_se_ferme_sur_ses_deux_entrees_quand_il_plante(self):
        # Panne nommée : le hook plante, dépasse son délai ou ne démarre pas, et sans
        # `onFailure: "block"` l'appel passe (Claude Code 2.1.295 ou plus lit ce champ).
        # Le réglage vit dans hooks.json : on le lit, faute de pouvoir faire planter
        # Claude Code dans un test unitaire. Les deux entrées sont celles du matcher
        # Notion et du matcher Bash, toutes deux citant le script.
        declaration = json.loads((HOOKS / "hooks.json").read_text(encoding="utf-8"))
        entrees = [
            (groupe["matcher"], entree)
            for groupe in declaration["hooks"]["PreToolUse"]
            for entree in groupe["hooks"]
            if self.SCRIPT in entree.get("command", "")
        ]
        self.assertEqual(len(entrees), 2,
                         f"le hook de revue doit être déclaré sur deux matchers, trouvé : {len(entrees)}")
        for matcher, entree in entrees:
            with self.subTest(matcher=matcher):
                self.assertEqual(entree.get("onFailure"), "block",
                                 f"entrée sans onFailure: block (matcher {matcher!r}) : "
                                 "un plantage laisserait passer une mise en revue sans avis")

class RappelRevue(JournalDeTest):
    """``rappeler_revue.py`` : une page de plan écrite et laissée ``brouillon`` retient la fin de tour, une fois."""
    SESSION = "6f1c1a52-8a0e-4c1e-9d63-0a1b2c3d4e5f"
    PAGE = "0123456789abcdef0123456789abcdef"

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        self.env["XDG_STATE_HOME"] = str(Path(tmp.name) / "etat")

    def jouer(self, mode, entree):
        brut = entree if isinstance(entree, str) else json.dumps(entree)
        return subprocess.run([sys.executable, str(HOOKS / "rappeler_revue.py"), mode], input=brut,
                              capture_output=True, text=True, timeout=30, env=self.env)

    def noter(self, outil, entree):
        r = self.jouer("noter", {"session_id": self.SESSION, "tool_name": outil, "tool_input": entree})
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def stop(self, **plus):
        return self.jouer("rappeler", {"session_id": self.SESSION, "stop_hook_active": False, **plus})

    def assertBloque(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual(d["decision"], "block")
        self.assertIn("en revue", d["reason"])

    def assertPasse(self, r):
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_une_retenue_ecrit_une_ligne_retenue_et_la_notation_non(self):
        # Panne attrapée : une retenue sans trace au journal. La notation (PostToolUse) n'écrit rien.
        self.noter(OUTIL_CREATE, {"pages": [{"properties": {"Statut": "brouillon", "title": "[Plan] Vahiny - Test"}}]})
        self.assertEqual(lignes_du_journal(self.journal), [], "une notation n'est pas journalisée")
        self.assertBloque(self.stop())
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("rappeler_revue", "Stop", "retenue"))

    def test_creation_d_un_plan_retient_une_fois(self):
        self.noter(OUTIL_CREATE, {"pages": [{"properties": {"Statut": "brouillon", "title": "[Plan] Vahiny - Test"}}]})
        self.assertBloque(self.stop())
        self.assertPasse(self.stop())  # une seule retenue

    def test_stop_hook_actif_laisse_passer(self):
        self.noter(OUTIL_CREATE, {"pages": [{"properties": {"title": "[Plan] X"}}]})
        self.assertPasse(self.stop(stop_hook_active=True))

    def test_statut_en_revue_solde_la_page(self):
        self.noter(OUTIL_UPDATE, {"page_id": self.PAGE, "properties": {"Statut": "brouillon"}})
        self.noter(OUTIL_UPDATE, {"page_id": self.PAGE, "properties": {"Statut": "en revue"}})
        self.assertPasse(self.stop())

    def test_page_creee_puis_posee_en_revue_est_soldee(self):
        self.noter(OUTIL_CREATE, {"pages": [{"properties": {"title": "[Plan] X"}}]})
        self.noter(OUTIL_UPDATE, {"page_id": self.PAGE, "properties": {"Statut": "en revue"}})
        self.assertPasse(self.stop())

    def test_contenu_avec_questions_ouvertes_est_releve(self):
        self.noter(OUTIL_UPDATE, {"page_id": self.PAGE, "command": "replace_content",
                                   "new_str": "## Questions ouvertes\n- Q1"})
        self.assertBloque(self.stop())

    def test_page_ordinaire_ne_retient_pas(self):
        self.noter(OUTIL_UPDATE, {"page_id": self.PAGE, "properties": {"title": "Notes de réunion"}})
        self.assertPasse(self.stop())

    def test_composio_est_releve(self):
        charge = json.dumps({"page_id": self.PAGE, "properties": {"Statut": "brouillon"}})
        self.noter("Bash", {"command": f"composio execute NOTION_UPDATE_PAGE -d '{charge}'"})
        self.assertBloque(self.stop())

    def test_bash_ordinaire_ne_retient_pas(self):
        self.noter("Bash", {"command": "ls -la"})
        self.assertPasse(self.stop())

    def test_sans_fiche_et_entree_illisible_laissent_passer(self):
        self.assertPasse(self.stop())
        self.assertPasse(self.jouer("rappeler", "pas du json {"))
        self.assertPasse(self.jouer("noter", "pas du json {"))


def entree_read(chemin, offset=None, limit=None, session="session-9", agent=None, cwd=None) -> dict:
    """Appel de l'outil Read ; ``agent`` présent = un sous-agent le porte ; ``cwd`` = dossier du shell."""
    entree_outil = {"file_path": str(chemin)}
    if offset is not None:
        entree_outil["offset"] = offset
    if limit is not None:
        entree_outil["limit"] = limit
    entree = {"hook_event_name": "PreToolUse", "session_id": session,
              "tool_name": "Read", "tool_input": entree_outil}
    if agent is not None:
        entree["agent_id"] = agent
    if cwd is not None:
        entree["cwd"] = str(cwd)
    return entree


def entree_bash(commande, session="session-9", agent=None, cwd=None) -> dict:
    """Appel de l'outil Bash ; ``agent`` présent = un sous-agent le porte ; ``cwd`` = dossier du shell."""
    entree = {"hook_event_name": "PreToolUse", "session_id": session,
              "tool_name": "Bash", "tool_input": {"command": commande}}
    if agent is not None:
        entree["agent_id"] = agent
    if cwd is not None:
        entree["cwd"] = str(cwd)
    return entree


class RefuserRelectureRegles(JournalDeTest):
    """Hook PreToolUse et PostToolUse (Read|Bash), et PreCompact : refuse la relecture exacte d'une règle.

    Un fichier de règles est un fichier sous ``plans-notion/…/skills/``. Le PostToolUse
    inscrit une lecture qui a abouti ; le PreToolUse ne fait que consulter et refuser
    la répétition exacte d'un fichier inchangé (décision ``deny``, code 0). Une entrée
    n'est comptée que si chaque fichier qu'elle lit est une règle existante. Chaque test
    porte son témoin : la même entrée, refusée ailleurs, prouve que le silence n'est
    pas un hook mort.
    """
    SCRIPT = "refuser_relecture_regles.py"
    ANCIEN = 1_700_000_000.0

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.racine = Path(tmp.name)
        self.home = self.racine / "home"
        self.home.mkdir()
        self.etat = self.home / ".cache" / "plans-notion" / "lectures"
        self.regle = self.racine / "plans-notion" / "0.82.0" / "skills" / "_partage" / "regle.md"
        self.regle.parent.mkdir(parents=True)
        self.regle.write_text("# Règle\n", encoding="utf-8")

    def lancer(self, entree) -> subprocess.CompletedProcess:
        # HOME redirigé : l'état du hook (~/.cache/plans-notion/lectures/) reste dans le temporaire.
        env = dict(os.environ, HOME=str(self.home))
        return subprocess.run([sys.executable, str(HOOKS / self.SCRIPT)],
                              input=json.dumps(entree), capture_output=True, text=True,
                              timeout=30, env=env)

    def post(self, entree) -> subprocess.CompletedProcess:
        """Le même appel une fois réussi : l'événement PostToolUse."""
        return self.lancer(dict(entree, hook_event_name="PostToolUse", tool_response="ok"))

    def lire_abouti(self, entree):
        """Un outil réussi : PreToolUse (doit passer), puis PostToolUse (inscrit la lecture)."""
        self.assertPasse(self.lancer(entree))
        self.assertPasse(self.post(entree))

    def assertPasse(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "", f"le hook aurait dû laisser passer, il a rendu : {r.stdout}")

    def assertRefuse(self, r) -> str:
        self.assertEqual(r.returncode, 0, r.stderr)
        decision = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")
        return decision["permissionDecisionReason"]

    def test_une_seconde_lecture_refusee_ecrit_une_ligne_refus_et_la_premiere_non(self):
        # Panne attrapée : un refus de relecture sans trace au journal. La première lecture, qui passe
        # puis s'inscrit (PostToolUse), n'écrit rien : seul le refus compte.
        self.lire_abouti(entree_read(self.regle))
        self.assertEqual(lignes_du_journal(self.journal), [], "une lecture qui passe n'est pas journalisée")
        self.assertRefuse(self.lancer(entree_read(self.regle)))
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("refuser_relecture_regles", "PreToolUse", "refus"))

    def test_une_seconde_lecture_exacte_d_une_regle_qui_a_abouti_est_refusee(self):
        for entree in (entree_read(self.regle), entree_bash(f"cat {self.regle}")):
            with self.subTest(outil=entree["tool_name"]):
                self.lire_abouti(entree)
                motif = self.assertRefuse(self.lancer(entree))
                self.assertIn("déjà lu à l'appel", motif)
                self.assertIn("inchangé : relis ton contexte", motif)

    def test_une_lecture_qui_n_aboutit_pas_n_est_pas_inscrite(self):
        # R3 : sans PostToolUse, l'outil n'a pas abouti (interruption, permission refusée) :
        # la relecture ne doit pas être refusée.
        for entree in (entree_read(self.regle), entree_bash(f"cat {self.regle}")):
            with self.subTest(outil=entree["tool_name"]):
                self.assertPasse(self.lancer(entree))
                self.assertPasse(self.lancer(entree))
                # Témoin : une fois aboutie, la même entrée est refusée.
                self.lire_abouti(entree)
                self.assertRefuse(self.lancer(entree))

    def test_une_regle_modifiee_depuis_la_lecture_passe_de_nouveau(self):
        entree = entree_read(self.regle)
        self.lire_abouti(entree)
        self.assertRefuse(self.lancer(entree))  # témoin : sans modification, la relecture est refusée
        apres = self.regle.stat().st_mtime + 60
        os.utime(self.regle, (apres, apres))  # la date de modification change, le contenu non
        self.assertPasse(self.lancer(entree))

    def test_une_autre_plage_du_meme_fichier_passe(self):
        relu = entree_read(self.regle, offset=1, limit=10)
        self.lire_abouti(relu)
        self.assertRefuse(self.lancer(relu))  # témoin : la même plage est refusée
        self.assertPasse(self.lancer(entree_read(self.regle, offset=11, limit=10)))

    def test_le_refus_d_un_read_sans_plage_nomme_le_chemin_sans_none(self):
        # Un Read sans offset ni limit : le refus nomme le chemin, sans « (plage None+None) ».
        # Attrape un message qui formate la plage même absente.
        entree = entree_read(self.regle)
        self.lire_abouti(entree)
        motif = self.assertRefuse(self.lancer(entree))
        self.assertIn(str(self.regle), motif)
        self.assertNotIn("None", motif)
        self.assertNotIn("(plage", motif)
        # Une plage partielle (offset seul) ne doit pas afficher « None » non plus.
        partielle = entree_read(self.regle, offset=5)
        self.lire_abouti(partielle)
        motif = self.assertRefuse(self.lancer(partielle))
        self.assertIn(str(self.regle), motif)
        self.assertNotIn("None", motif)

    def test_apres_un_pre_compact_la_relecture_passe(self):
        entree = entree_read(self.regle)
        self.lire_abouti(entree)
        self.assertRefuse(self.lancer(entree))  # témoin : refusée avant la compaction
        r = self.lancer({"hook_event_name": "PreCompact", "session_id": "session-9"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertPasse(self.lancer(entree))

    def test_un_sous_agent_ne_refuse_jamais_et_n_inscrit_rien_pour_le_pilote(self):
        # R4 : le sous-agent lit (PreToolUse puis PostToolUse) ; la première lecture du pilote
        # doit passer, car la lecture du sous-agent n'a rien inscrit.
        for agent in ("agent-123", ""):
            with self.subTest(agent_id=agent):
                session = f"session-{agent or 'vide'}"
                lecture_agent = entree_read(self.regle, session=session, agent=agent)
                self.assertPasse(self.lancer(lecture_agent))
                self.assertPasse(self.post(lecture_agent))
                self.assertPasse(self.lancer(lecture_agent))  # le sous-agent n'est jamais refusé
                pilote = entree_read(self.regle, session=session)
                self.assertPasse(self.lancer(pilote))  # première lecture du pilote : passe
                self.assertPasse(self.post(pilote))
                self.assertRefuse(self.lancer(pilote))  # témoin : la relecture du pilote est refusée

    def test_un_fichier_hors_du_plugin_n_est_jamais_refuse(self):
        hors = self.racine / "notes" / "skills" / "regle.md"
        hors.parent.mkdir(parents=True)
        hors.write_text("x\n", encoding="utf-8")
        # Un fichier du plugin qui n'est pas sous skills/ n'est pas un fichier de règles.
        readme = self.racine / "plans-notion" / "README.md"
        readme.write_text("x\n", encoding="utf-8")
        self.lire_abouti(entree_read(self.regle))  # témoin : une règle est refusée à la relecture
        self.assertRefuse(self.lancer(entree_read(self.regle)))
        for chemin in (hors, readme):
            with self.subTest(chemin=str(chemin)):
                for _ in range(2):
                    self.lire_abouti(entree_read(chemin))

    # R1 : une commande qui lit une règle ET un autre fichier n'est jamais comptée.
    # Attrape un garde qui date la commande par la seule règle : il refuserait à tort
    # quand le second fichier change.
    def test_une_commande_qui_lit_aussi_un_fichier_hors_du_plugin_n_est_jamais_comptee(self):
        hors = self.racine / "notes" / "motifs.txt"
        hors.parent.mkdir(parents=True, exist_ok=True)
        hors.write_text("motif\n", encoding="utf-8")
        seule = entree_bash(f"cat {self.regle}")
        self.lire_abouti(seule)
        self.assertRefuse(self.lancer(seule))  # témoin : la règle seule est refusée
        for commande in (f"cat {self.regle} {hors}", f"grep -f {hors} {self.regle}"):
            with self.subTest(commande=commande):
                mixte = entree_bash(commande)
                self.lire_abouti(mixte)
                hors.write_text("autre motif\n", encoding="utf-8")
                apres = hors.stat().st_mtime + 60
                os.utime(hors, (apres, apres))  # le second fichier change, la règle non
                self.assertPasse(self.lancer(mixte))

    # R1 : une commande avec une redirection d'entrée (`<`) n'est jamais comptée.
    def test_une_commande_avec_chevron_passe_deux_fois(self):
        sans = entree_bash(f"cat {self.regle}")
        self.lire_abouti(sans)
        self.assertRefuse(self.lancer(sans))  # témoin : sans `<`, la relecture est refusée
        avec = entree_bash(f"cat < {self.regle}")
        self.lire_abouti(avec)
        self.assertPasse(self.lancer(avec))

    # R2 : un chemin relatif se résout dans le dossier du shell (`cwd`), et ce dossier fait
    # partie de la clé : la même commande relative, depuis un autre dossier, passe.
    def test_une_commande_relative_est_comptee_dans_son_dossier(self):
        rel = "plans-notion/0.82.0/skills/_partage/regle.md"
        depart_a, depart_b = self.racine / "depart-a", self.racine / "depart-b"
        for depart in (depart_a, depart_b):
            fichier = depart / rel
            fichier.parent.mkdir(parents=True)
            fichier.write_text("# Règle\n", encoding="utf-8")
            # Même date des deux côtés : seul le dossier de départ distingue les deux lectures.
            os.utime(fichier, (self.ANCIEN, self.ANCIEN))
        commande = f"cat {rel}"
        depuis_a = entree_bash(commande, cwd=depart_a)
        self.lire_abouti(depuis_a)
        self.assertRefuse(self.lancer(depuis_a))  # témoin : depuis le même dossier, refusée
        self.assertPasse(self.lancer(entree_bash(commande, cwd=depart_b)))  # autre dossier : passe
        with self.subTest(cas="sans cwd"):
            sans_cwd = entree_bash(commande)  # sans cwd, un chemin relatif n'est pas compté
            self.assertPasse(self.lancer(sans_cwd))
            self.assertPasse(self.lancer(sans_cwd))

    # R5 : une commande dont un argument varie (glob, dossier, `~`, `$`), ou une grep récursive,
    # lit un contenu que la commande ne désigne pas de façon fixe : elle n'est jamais comptée.
    # Attrape un garde qui date la commande par la seule règle : il la refuserait à tort quand
    # l'autre contenu change.
    def test_une_commande_qui_lit_un_contenu_variable_n_est_jamais_comptee(self):
        autre = self.racine / "autre"
        autre.mkdir()
        (autre / "x.py").write_text("x = 1\n", encoding="utf-8")
        notes = self.home / "notes.md"
        notes.write_text("notes\n", encoding="utf-8")
        regle = self.regle
        cas = (
            (f"grep -n motif {regle} {autre}/*.py", autre / "x.py"),  # glob
            (f"cat {regle} {autre}", autre / "x.py"),  # dossier
            (f"grep -rn motif {regle}", autre / "x.py"),  # grep récursif
            (f"cat {regle} ~/notes.md", notes),  # tilde
            (f"cat {regle} $HOME/notes.md", notes),  # variable
        )
        self.lire_abouti(entree_bash(f"cat {regle}", cwd=self.racine))
        self.assertRefuse(self.lancer(entree_bash(f"cat {regle}", cwd=self.racine)))  # témoin
        for commande, modifie in cas:
            with self.subTest(commande=commande):
                entree = entree_bash(commande, cwd=self.racine)
                self.lire_abouti(entree)
                modifie.write_text("autre contenu\n", encoding="utf-8")
                apres = modifie.stat().st_mtime + 60
                os.utime(modifie, (apres, apres))  # le contenu variable change, la règle non
                self.assertPasse(self.lancer(entree))

    # Extra (hors test attendu, justifié) : attrape un garde qui refuserait toute commande Bash
    # citant un chemin du plugin, script compris (`python3 …/skills/_partage/scripts/x.py`).
    def test_un_script_du_plugin_lance_en_bash_n_est_jamais_refuse(self):
        script = self.regle.parent / "scripts" / "x.py"
        script.parent.mkdir()
        script.write_text("print('ok')\n", encoding="utf-8")
        lecture = entree_bash(f"cat {script}")
        self.lire_abouti(lecture)
        self.assertRefuse(self.lancer(lecture))  # témoin : la lecture Bash du même fichier est refusée
        execution = entree_bash(f"python3 {script}")
        self.assertPasse(self.lancer(execution))
        self.assertPasse(self.lancer(execution))

    # Extra (hors test attendu, justifié) : attrape un `session_id` « ../… » qui écrirait
    # l'état hors de ~/.cache/plans-notion/lectures/ (le nom doit être assaini).
    def test_un_identifiant_de_session_ne_sort_pas_du_dossier_d_etat(self):
        self.lire_abouti(entree_read(self.regle, session="../../evasion"))
        ecrits = [p for p in self.racine.rglob("*") if p.is_file() and p != self.regle]
        self.assertTrue(ecrits, "témoin : une lecture qui a abouti doit inscrire quelque chose")
        self.assertEqual([p for p in ecrits if self.etat not in p.parents], [])


class RefuserBalisesComposio(JournalDeTest):
    """Hook PreToolUse Bash : pas d'écriture ``composio`` Notion avec des balises HTML en texte neuf.

    Lancé en sous-processus, dans un dossier temporaire qui sert de ``cwd`` au hook.
    Un hook absent fait échouer ``setUp`` : sans cela, le code 2 que Python rend pour un
    fichier introuvable aurait l'air d'un refus réussi.
    """
    SCRIPT = "refuser_balises_composio.py"
    PAGE = "3a1f5c2e-8b7d-4e6a-9f10-2c3d4e5f6a7b"

    def setUp(self):
        super().setUp()
        self.assertTrue((HOOKS / self.SCRIPT).is_file(), f"hook absent : {HOOKS / self.SCRIPT}")
        temporaire = tempfile.TemporaryDirectory()
        self.addCleanup(temporaire.cleanup)
        self.racine = Path(temporaire.name)

    def jouer(self, commande: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        entree = {"tool_name": "Bash", "tool_input": {"command": commande},
                  "cwd": str(cwd or self.racine)}
        return subprocess.run([sys.executable, str(HOOKS / self.SCRIPT)],
                              input=json.dumps(entree), capture_output=True, text=True, timeout=30)

    def refuse(self, commande: str, cwd: Path | None = None):
        r = self.jouer(commande, cwd)
        self.assertEqual(r.returncode, 2, f"aurait dû être refusée : {commande!r} {r.stderr}")
        self.assertIn("balises-html.py nettoyer", r.stderr)

    def permis(self, commande: str, cwd: Path | None = None):
        r = self.jouer(commande, cwd)
        self.assertEqual(r.returncode, 0, f"aurait dû passer : {commande!r} {r.stderr}")
        self.assertEqual(r.stdout + r.stderr, "")

    def charge(self, **champs):
        return {"page_id": self.PAGE, "type": "update_content",
                "update_content": {"content_updates": [champs]}}

    def composio(self, slug: str, charge) -> str:
        return f"composio execute {slug} -d '{json.dumps(charge, ensure_ascii=False)}'"

    def fichier(self, nom: str, charge, dossier: Path | None = None) -> Path:
        chemin = (dossier or self.racine) / nom
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps(charge, ensure_ascii=False), encoding="utf-8")
        return chemin

    def test_un_refus_de_balise_ecrit_une_ligne_refus_sans_la_commande(self):
        commande = self.composio("NOTION_UPDATE_PAGE_MARKDOWN",
                                 self.charge(old_str="Statut", new_str="<b>gras</b>"))
        self.refuse(commande)
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["evenement"], lignes[0]["decision"]),
                         ("refuser_balises_composio", "PreToolUse", "refus"))
        self.assertNotIn(commande, json.dumps(lignes[0], ensure_ascii=False))

    def test_une_panne_du_journal_ne_change_ni_le_code_ni_le_message_du_refus(self):
        commande = self.composio("NOTION_UPDATE_PAGE_MARKDOWN",
                                 self.charge(old_str="Statut", new_str="<b>gras</b>"))
        entree = {"tool_name": "Bash", "tool_input": {"command": commande}, "cwd": str(self.racine)}
        normal = jouer(self.SCRIPT, entree)
        casse = jouer_journal_casse(self.SCRIPT, entree)
        self.assertEqual(normal.returncode, 2, normal.stderr)
        self.assertEqual((casse.returncode, casse.stdout, casse.stderr),
                         (normal.returncode, normal.stdout, normal.stderr))

    def test_une_balise_en_ligne_dans_une_ecriture_composio_est_refusee(self):
        self.refuse(self.composio("NOTION_UPDATE_PAGE_MARKDOWN",
                                  self.charge(old_str="Statut", new_str="<b>gras</b>")))

    def test_une_balise_dans_un_fichier_de_charge_est_refusee(self):
        chemin = self.fichier("args.json", self.charge(old_str="x", new_str="<code>y</code>"))
        self.refuse(f"composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @{chemin}")

    def test_une_balise_echappee_dans_une_ecriture_composio_est_refusee(self):
        # Forme réelle relevée : « \<b\> » dans le texte neuf, en ligne et en fichier.
        charge = self.charge(old_str="x", new_str=r"\<b\>gras\</b\>")
        with self.subTest("en ligne"):
            self.refuse(self.composio("NOTION_UPDATE_PAGE_MARKDOWN", charge))
        with self.subTest("par fichier"):
            chemin = self.fichier("echappe.json", charge)
            self.refuse(f"composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @{chemin}")

    def test_une_balise_passee_par_stdin_construit_dans_la_commande_est_refusee(self):
        charge = json.dumps(self.charge(old_str="x", new_str="<b>gras</b>"), ensure_ascii=False)
        self.refuse(f"echo '{charge}' | composio execute NOTION_UPDATE_PAGE_MARKDOWN -d -")

    def test_une_charge_relative_se_resout_contre_le_cd_de_la_commande(self):
        sous = self.racine / "sous"
        self.fichier("args.json", self.charge(old_str="x", new_str="<i>y</i>"), dossier=sous)
        self.refuse("cd sous && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_le_meme_texte_en_markdown_passe(self):
        self.permis(self.composio("NOTION_UPDATE_PAGE_MARKDOWN",
                                  self.charge(old_str="x", new_str="**gras** et `<b>code</b>`")))

    def test_old_str_avec_balise_et_new_str_propre_passe(self):
        # old_str doit pouvoir viser le texte fautif : seule la forme neuve est contrôlée.
        self.permis(self.composio("NOTION_UPDATE_PAGE_MARKDOWN",
                                  self.charge(old_str="<b>gras</b>", new_str="**gras**")))

    def test_une_lecture_composio_avec_balise_passe(self):
        self.permis(self.composio("NOTION_GET_PAGE_MARKDOWN", {"page_id": self.PAGE, "new_str": "<b>x</b>"}))

    def test_un_fichier_de_charge_cree_dans_la_meme_commande_est_refuse_meme_propre(self):
        # Le hook ne peut pas lire un fichier qui naît dans la commande : on refuse, et on dit
        # de le construire d'abord. Le texte, ici markdown pur, ne change rien à la règle.
        charge = json.dumps(self.charge(old_str="x", new_str="**propre**"), ensure_ascii=False)
        self.refuse(f"echo '{charge}' > args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_le_refus_d_un_fichier_cree_dit_de_le_construire_dans_un_appel_a_part(self):
        # Panne R1 (message) : le refus doit dire quoi faire, en une phrase, sans ambiguïté.
        charge = json.dumps(self.charge(old_str="x", new_str="**propre**"), ensure_ascii=False)
        r = self.jouer(f"echo '{charge}' > args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("construis le fichier dans un appel à part, puis écris dans le suivant", r.stderr)

    def test_un_fichier_de_charge_modifie_sur_place_avant_composio_laisse_passer(self):
        # Panne R2 : le hook lisait l'ancien contenu (avec <b>) alors que sed le corrige avant
        # composio. Un fichier nommé avant composio est illisible au contrôle : on laisse passer.
        self.fichier("args.json", self.charge(old_str="x", new_str="<b>gras</b>"))
        self.permis("sed -i 's/gras/cuit/' args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_un_fichier_de_charge_introuvable_sans_creation_laisse_passer(self):
        # Doute (fichier absent pour une autre raison) : le hook laisse passer.
        self.permis("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @absent.json")

    def refuse_fabriquee(self, commande: str):
        # Charge produite dans la commande même : illisible au contrôle, donc refusée (code 2),
        # avec le conseil de la construire dans un appel à part.
        r = self.jouer(commande)
        self.assertEqual(r.returncode, 2, f"aurait dû être refusée : {commande!r} {r.stderr}")
        self.assertIn("appel à part", r.stderr)

    def test_une_charge_nommee_et_ecrite_par_une_commande_avant_composio_est_refusee(self):
        # Panne D1a : « python3 gen.py --out args.json » nomme le fichier et peut l'écrire ;
        # le hook le prenait pour illisible et laissait passer. Un args.json propre est là
        # d'abord : seule la branche (a) peut refuser, pas l'absence du fichier.
        self.fichier("args.json", self.charge(old_str="x", new_str="**propre**"))
        with self.subTest("nom simple"):
            self.refuse_fabriquee("python3 gen.py --out args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")
        with self.subTest("chemin ./"):
            self.refuse_fabriquee("python3 gen.py --out ./args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_une_charge_nommee_sous_une_autre_forme_de_chemin_est_refusee(self):
        # Panne R1 : le nom est comparé comme chaîne ; « ./args.json », « $PWD/args.json » et
        # l'option collée « -oargs.json » désignent le même fichier et passaient. Propre, présent.
        self.fichier("args.json", self.charge(old_str="x", new_str="**propre**"))
        with self.subTest("./ dans --out"):
            self.refuse_fabriquee("python3 gen.py --out ./args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")
        with self.subTest("$PWD dans --out"):
            self.refuse_fabriquee('python3 gen.py --out "$PWD/args.json" && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json')
        with self.subTest("-o collé"):
            self.refuse_fabriquee("python3 gen.py -oargs.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_une_redirection_vers_un_chemin_relatif_cree_la_charge_et_est_refusee(self):
        # Panne R1 (création) : « > ./args.json » crée le fichier, la forme écrite ne l'égalait pas.
        charge = json.dumps(self.charge(old_str="x", new_str="**propre**"), ensure_ascii=False)
        self.refuse_fabriquee(f"echo '{charge}' > ./args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_une_charge_redirigee_sur_stdin_est_jugee_comme_un_fichier(self):
        # Panne R4 : « -d - < args.json » lit le fichier et passait sans contrôle.
        self.fichier("args.json", self.charge(old_str="x", new_str="<b>gras</b>"))
        self.refuse("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d - < args.json")

    def test_une_charge_propre_redirigee_sur_stdin_passe(self):
        self.fichier("args.json", self.charge(old_str="x", new_str="**gras**"))
        self.permis("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d - < args.json")

    def test_une_charge_absente_que_la_commande_precedente_peut_creer_est_refusee(self):
        # Panne D1b : le fichier est introuvable au contrôle, une commande d'avant peut le produire.
        self.refuse_fabriquee("python3 gen.py && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_un_stdin_produit_par_autre_chose_que_echo_ou_printf_est_refuse(self):
        # Panne D1c : « python3 gen.py | composio … -d - » passait, le stdin n'étant ni echo ni printf.
        self.refuse_fabriquee("python3 gen.py | composio execute NOTION_UPDATE_PAGE_MARKDOWN -d -")

    def test_une_lecture_avant_composio_juge_le_fichier_sur_son_contenu(self):
        # Un segment de simple lecture (cat) qui nomme le fichier ne l'exempte pas : son contenu est contrôlé.
        self.fichier("args.json", self.charge(old_str="x", new_str="<b>gras</b>"))
        self.refuse("cat args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_une_lecture_avant_composio_laisse_passer_un_fichier_propre(self):
        self.fichier("args.json", self.charge(old_str="x", new_str="**gras**"))
        self.permis("cat args.json && composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_un_fichier_propre_seul_passe(self):
        self.fichier("args.json", self.charge(old_str="x", new_str="**gras**"))
        self.permis("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args.json")

    def test_un_stdin_echo_propre_passe(self):
        charge = json.dumps(self.charge(old_str="x", new_str="**gras**"), ensure_ascii=False)
        self.permis(f"echo '{charge}' | composio execute NOTION_UPDATE_PAGE_MARKDOWN -d -")

    def test_une_commande_sans_composio_passe(self):
        self.permis('git commit -m "<b>x</b>" && echo \'<i>y</i>\' > notes.md')


class JetonLourdJournal(JournalDeTest):
    """Hook PreToolUse Bash : ``jeton_lourd.py`` journalise ses réécritures et ses refus, sans la commande."""
    SCRIPT = "jeton_lourd.py"

    def setUp(self):
        super().setUp()
        self.assertTrue((HOOKS / self.SCRIPT).is_file(), f"hook absent : {HOOKS / self.SCRIPT}")

    def test_une_reecriture_ecrit_une_ligne_reecriture_sans_la_commande(self):
        commande = "npm run e2e"
        r = jouer(self.SCRIPT, bash(commande))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("updatedInput", r.stdout)
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["decision"]), ("jeton_lourd", "reecriture"))
        self.assertNotIn(commande, json.dumps(lignes[0], ensure_ascii=False))

    def test_une_suite_complete_refusee_ecrit_une_ligne_refus(self):
        r = jouer(self.SCRIPT, bash("npm test"))
        self.assertIn('"deny"', r.stdout)
        lignes = lignes_du_journal(self.journal)
        self.assertEqual(len(lignes), 1, f"une ligne attendue, reçu : {lignes}")
        self.assertEqual((lignes[0]["hook"], lignes[0]["decision"]), ("jeton_lourd", "refus"))

    def test_une_panne_du_journal_ne_change_ni_la_reecriture_ni_le_code(self):
        normal = jouer(self.SCRIPT, bash("npm run e2e"))
        casse = jouer_journal_casse(self.SCRIPT, bash("npm run e2e"))
        self.assertEqual((casse.returncode, casse.stdout, casse.stderr),
                         (normal.returncode, normal.stdout, normal.stderr))


class HooksBashCommandeNeutre(JournalDeTest):
    """Contrôle : chaque hook PreToolUse qui couvre Bash rend 0 et muet sur ``ls``.

    La découverte lit ``plugins/*/hooks/hooks.json`` et la clé ``hooks`` de chaque
    ``plugin.json`` : aucune liste codée en dur. Les hooks factices vivent dans un
    dossier temporaire du test ; ils prouvent que le contrôle voit ce qu'il doit voir.
    """
    RACINE = Path(__file__).resolve().parents[1]

    def hook_pretool_bash(self, script: str) -> dict:
        commande = f'python3 "${{CLAUDE_PLUGIN_ROOT}}/hooks/{script}"'
        return {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": commande}]}]}}

    def poser_plugin(self, racine: Path, nom: str, hooks_json: dict, script: str, corps: str) -> None:
        plugin = racine / "plugins" / nom
        (plugin / "hooks").mkdir(parents=True)
        (plugin / "hooks" / "hooks.json").write_text(json.dumps(hooks_json), encoding="utf-8")
        (plugin / "hooks" / script).write_text(corps, encoding="utf-8")

    def test_neutre_ls_n_ecrit_aucune_ligne_au_journal(self):
        # Garde : une commande neutre ne journalise rien, sinon le journal se remplit de bruit.
        for script in ("refuser_no_verify.py", "refuser_git_stash.py",
                       "refuser_balises_composio.py", "jeton_lourd.py"):
            with self.subTest(hook=script):
                jouer(script, bash("ls"))
        self.assertEqual(lignes_du_journal(self.journal), [])

    def test_neutre_les_hooks_bash_reels_rendent_zero_muet_sur_ls(self):
        decouverts = controle_hooks_neutres.decouvrir(self.RACINE)
        self.assertTrue(decouverts, "aucun hook PreToolUse Bash découvert : le contrôle serait vide")
        self.assertEqual(controle_hooks_neutres.controle_neutre(self.RACINE), [])

    def test_neutre_un_hook_factice_qui_repond_a_ls_fait_rougir_le_controle(self):
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            self.poser_plugin(racine, "fantome", self.hook_pretool_bash("bavard.py"), "bavard.py",
                              "import sys\nsys.stdin.read()\nprint('bonjour')\n")
            violations = controle_hooks_neutres.controle_neutre(racine)
        self.assertTrue(violations, "un hook qui répond à ls doit faire rougir le contrôle")
        self.assertIn("bavard.py", violations[0])

    def test_neutre_un_hook_factice_muet_sur_ls_passe_le_controle(self):
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            self.poser_plugin(racine, "muet", self.hook_pretool_bash("silencieux.py"), "silencieux.py",
                              "import sys\nsys.stdin.read()\n")
            decouverts = controle_hooks_neutres.decouvrir(racine)
            violations = controle_hooks_neutres.controle_neutre(racine)
        # Garde : le hook muet doit être découvert, sinon « aucune violation » ne prouve rien.
        self.assertEqual(len(decouverts), 1)
        self.assertEqual(violations, [])

    def test_neutre_un_hook_qui_exige_session_id_fait_rougir_le_controle(self):
        # Panne attrapée : la charge du contrôle n'avait ni session_id ni cwd. Un hook qui
        # sort sans session_id (refuser_relecture_regles.py) restait muet, et le contrôle passait
        # sans que le hook ait rien joué. Factice : muet sans session_id, bavard avec.
        corps = ("import json, sys\n"
                 "entree = json.loads(sys.stdin.read())\n"
                 "if 'session_id' in entree:\n"
                 "    print('bonjour')\n")
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            self.poser_plugin(racine, "exigeant", self.hook_pretool_bash("exigeant.py"), "exigeant.py", corps)
            violations = controle_hooks_neutres.controle_neutre(racine)
        self.assertTrue(violations, "un hook qui répond dès que session_id est là doit faire rougir le contrôle")
        self.assertIn("exigeant.py", violations[0])

    def test_neutre_un_hook_declare_dans_plugin_json_est_decouvert(self):
        # Panne attrapée : le contrôle ne lisait que hooks.json ; un hook Bash déclaré
        # dans la clé ``hooks`` de plugin.json restait invisible.
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            plugin = racine / "plugins" / "inline"
            (plugin / ".claude-plugin").mkdir(parents=True)
            (plugin / "hooks").mkdir()
            (plugin / "hooks" / "inline.py").write_text("import sys\nsys.stdin.read()\n", encoding="utf-8")
            manifeste = {"name": "inline", "hooks": self.hook_pretool_bash("inline.py")["hooks"]}
            (plugin / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifeste), encoding="utf-8")
            decouverts = controle_hooks_neutres.decouvrir(racine)
        self.assertEqual(len(decouverts), 1)

    def test_neutre_un_hook_sans_matcher_couvre_bash_et_est_decouvert(self):
        # Panne attrapée : un groupe sans ``matcher`` (donc tous les outils, Bash compris)
        # était ignoré par la découverte.
        hooks_json = {"hooks": {"PreToolUse": [{"hooks": [
            {"type": "command", "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/tout.py"'}]}]}}
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            self.poser_plugin(racine, "sansmatcher", hooks_json, "tout.py",
                              "import sys\nsys.stdin.read()\n")
            decouverts = controle_hooks_neutres.decouvrir(racine)
        self.assertEqual(len(decouverts), 1)

    def test_neutre_un_hook_declare_sous_deux_groupes_couvrant_bash_n_est_decouvert_qu_une_fois(self):
        # Panne attrapée : le dédoublonnage de decouvrir() est le seul garde de ce cas.
        # Sans lui, un hook déclaré sous un groupe « matcher Bash » et sous un groupe sans
        # matcher (tous les outils) serait joué deux fois par le contrôle.
        commande = 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/double.py"'
        hooks_json = {"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": commande}]},
            {"hooks": [{"type": "command", "command": commande}]},
        ]}}
        with tempfile.TemporaryDirectory() as tmp:
            racine = Path(tmp)
            self.poser_plugin(racine, "double", hooks_json, "double.py",
                              "import sys\nsys.stdin.read()\n")
            decouverts = controle_hooks_neutres.decouvrir(racine)
        self.assertEqual(len(decouverts), 1)


class DelaiDesHooksQuiBloquent(unittest.TestCase):
    """Un hook ``onFailure: "block"`` ferme l'action en cas de panne, délai dépassé compris."""

    def test_un_hook_qui_bloque_en_cas_de_panne_a_un_delai_d_au_moins_trente_secondes(self):
        # Panne attrapée : jeton_lourd.py, qui bloque en cas de panne, avait un délai de 10 s ;
        # un délai dépassé sous charge fermait la commande lourde à tort. Les hooks sans
        # « onFailure » ne sont pas visés : leur délai par défaut reste celui de Claude Code.
        hooks_json = json.loads((HOOKS / "hooks.json").read_text(encoding="utf-8"))
        bloquants = []
        for evenement, groupes in hooks_json["hooks"].items():
            for groupe in groupes:
                for hook in groupe.get("hooks", []):
                    if hook.get("onFailure") == "block":
                        bloquants.append((evenement, hook["command"], hook.get("timeout")))
        self.assertTrue(bloquants, "aucun hook qui bloque dans hooks.json : le test ne prouve rien")
        trop_courts = [b for b in bloquants if b[2] is not None and b[2] < 30]
        self.assertEqual(trop_courts, [], f"délai inférieur à 30 s sur un hook qui bloque : {trop_courts}")


if __name__ == "__main__":
    unittest.main()
