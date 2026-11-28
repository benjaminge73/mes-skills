"""Tests de la bascule du relecteur (`bascule_relecteur.py`, étape 3 du plan « Relecture de code : une semaine d'ombre »).

Aucune PR, aucun appel à `claude`, aucun push vers GitHub : `lancer` est remplacé par `Sh`. Sh rend git réel sur un
dépôt temporaire dont l'origine est un dépôt nu local, et simule gh, claude, ci_locale.sh et check_veille.py. Les gardes
de texte (garde_doc_pr.py, evals_selection.py) et le vérificateur de leçon (check_lecon_a_son_cas.analyser) tournent
réels, sur les copies des vrais fichiers.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import bascule_relecteur as br

REPO = Path(__file__).resolve().parents[2]
DATE = "2026-11-28"
CHIFFRES = {"bugs": "3", "rappel": "0,71", "bruit": "0,12", "marge": "0,05", "etapes": "40", "cout": "12,30 $"}
URL = "https://github.com/benjaminge73/mes-skills/pull/999"
URL_EXISTANTE = "https://github.com/benjaminge73/mes-skills/pull/7"
RELECTEUR = "plugins/plans-notion/agents/relecteur.md"
REVUE = "plugins/plans-notion/skills/_partage/revue.md"
README = "evals/banc-relecture/README.md"
ETAPES = "plugins/plans-notion/skills/executer-plan-notion/etapes.md"
OUTILS = "plugins/plans-notion/skills/_partage/outils-claude-code.md"
COUT = "plugins/plans-notion/skills/_partage/cout-des-plans.md"
PLUGIN = "plugins/plans-notion/.claude-plugin/plugin.json"
EXECUTANT = "plugins/plans-notion/agents/executant.md"
# Ce que la bascule a le droit de toucher, et rien d'autre.
TOUCHES_ATTENDUS = {RELECTEUR, REVUE, README, ETAPES, OUTILS, COUT, EXECUTANT, PLUGIN}
# Copié dans le dépôt de test : les fichiers que la bascule lit, et les scripts que ses gardes appellent.
COPIES = sorted(TOUCHES_ATTENDUS | {
    "scripts/garde_doc_pr.py", "scripts/evals_selection.py", "scripts/check_lecon_a_son_cas.py",
    "evals/categories.json",
})
# Ce que la garde de veille lit (le vrai script, lancé sur le dépôt de test).
GARDE_VEILLE = ("scripts/check_veille.py", "scripts/limites.json", "docs/veille.md")
ENTREE_CAS = "Eval-cas: aucun — changement de modèle et injection de la liste mesurés par l'ombre du 2026-11-28"


def _resultat(code, sortie="", erreur=""):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=sortie, stderr=erreur)


def _git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout


def _charger_analyseur():
    spec = importlib.util.spec_from_file_location("check_lecon_a_son_cas", REPO / "scripts/check_lecon_a_son_cas.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # requis par les dataclasses, qui relisent le module de leur classe
    spec.loader.exec_module(module)
    return module


class Sh:
    """Remplace `br.lancer`. git passe réel ; gh, claude, ci_locale.sh et check_veille.py sont simulés (gh hors de ces
    sous-commandes échoue, pour qu'aucun appel réel ne parte). Les pannes voulues se règlent par les attributs."""

    def __init__(self):
        self.appels: list[list[str]] = []
        self.push_echoue = False
        self.rebase_echoue = False
        self.veille_code = 0
        self.lien_existant = URL_EXISTANTE
        self.pr_vue: dict = {"state": "OPEN", "mergeable": "MERGEABLE", "statusCheckRollup": []}

    def __call__(self, argv, cwd=None, env=None):
        argv = [str(a) for a in argv]
        self.appels.append(argv)
        outil = argv[0]
        if outil == "git":
            if "push" in argv and self.push_echoue:
                return _resultat(1, "", "! [rejected] (simulé)")
            if "rebase" in argv and "--abort" not in argv and self.rebase_echoue:
                return _resultat(1, "", "CONFLICT (simulé)")
            return subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True)
        if outil == "gh":
            if "create" in argv:
                return _resultat(0, URL + "\n")
            if "list" in argv:
                return _resultat(0, json.dumps([{"url": self.lien_existant}]))
            if "view" in argv:
                return _resultat(0, json.dumps(self.pr_vue))
            return _resultat(1, "", "gh non simulé pour ce test")
        if outil == "claude":
            return _resultat(0)
        if any(a.endswith("ci_locale.sh") for a in argv):
            return _resultat(0)
        if any(a.endswith("check_veille.py") for a in argv):
            return _resultat(self.veille_code, "sortie simulée de la garde de veille")
        # Les gardes de texte (garde_doc_pr.py, evals_selection.py) tournent réelles.
        return subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True)

    def a_pousse_ou_ouvert(self) -> bool:
        return any(a[0] == "gh" or "push" in a for a in self.appels)


@pytest.fixture(autouse=True)
def identite_git(monkeypatch):
    for cle in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{cle}_NAME", "test")
        monkeypatch.setenv(f"GIT_{cle}_EMAIL", "test@example.invalid")


@pytest.fixture
def banc(tmp_path, monkeypatch):
    depot = tmp_path / "depot"
    for rel in COPIES:
        cible = depot / rel
        cible.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, cible)
    subprocess.run(["git", "init", "-q", "-b", "main", str(depot)], check=True)
    _git(depot, "add", "-A")
    _git(depot, "commit", "-q", "-m", "base")
    origine = tmp_path / "origine.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(depot), str(origine)], check=True)
    _git(depot, "remote", "add", "origin", str(origine))
    _git(depot, "fetch", "-q", "origin")
    sh = Sh()
    monkeypatch.setattr(br, "DEPOT", depot)
    monkeypatch.setattr(br, "RACINE_WORKTREES", tmp_path / "worktrees")
    monkeypatch.setattr(br, "lancer", sh)
    return SimpleNamespace(depot=depot, sh=sh, chemin=tmp_path / "worktrees" / f"bascule-relecteur-{DATE}")


def test_appliquer_ne_touche_que_les_fichiers_attendus(banc):
    br.appliquer(banc.depot, DATE, CHIFFRES)
    touches = set(_git(banc.depot, "diff", "--name-only").split())
    assert touches == TOUCHES_ATTENDUS


def test_frontmatter_passe_a_sonnet_sans_toucher_au_opus_du_corps(banc):
    br.appliquer(banc.depot, DATE, CHIFFRES)
    retires = [ligne for ligne in _git(banc.depot, "diff", "-U0", "--", RELECTEUR).splitlines()
               if ligne.startswith("-") and not ligne.startswith("---")]
    # Seule ligne retirée qui cite un `model:` : celle du frontmatter. Le « `model: opus` » du corps reste.
    assert [ligne for ligne in retires if "model:" in ligne] == ["-model: opus"]
    texte = (banc.depot / RELECTEUR).read_text()
    frontmatter = texte.split("---")[1]
    assert "\nmodel: sonnet\neffort: medium\n" in frontmatter
    assert "`model: opus` parce que le discernement" in texte


def test_revue_recoit_le_point_5_avec_la_liste_de_relecture(banc):
    br.appliquer(banc.depot, DATE, CHIFFRES)
    texte = (banc.depot / REVUE).read_text()
    # Le point 5 vient après le point 4 du brief, et désigne la liste commune (le contenu est collé par le pilote).
    apres_point_4 = texte.split("rejouer un test »).", 1)[1]
    assert apres_point_4.startswith("\n5. **La liste de relecture**")
    assert "`_partage/listes/relecture-code.md`" in apres_point_4[:400]
    assert "`sonnet` et `effort: medium`" in texte


def test_relecteur_recoit_l_entree_datee_qui_cite_le_bilan(banc):
    br.appliquer(banc.depot, DATE, CHIFFRES)
    texte = (banc.depot / RELECTEUR).read_text()
    attendu = f"{DATE} : `model: sonnet`, décision de Benjamin du 2026-11-28, bilan de l'ombre : bugs 3, rappel 0,71"
    assert attendu in texte


def test_appliquer_monte_la_mineure_et_remet_le_patch_a_zero(banc):
    majeur, mineur, _ = json.loads((banc.depot / PLUGIN).read_text())["version"].split(".")
    br.appliquer(banc.depot, DATE, CHIFFRES)
    apres = json.loads((banc.depot / PLUGIN).read_text())["version"]
    assert apres == f"{majeur}.{int(mineur) + 1}.0"


@pytest.mark.parametrize("fichier, avant, apres", [
    # Les deux remplacements essentiels : le `model:` du relecteur et le point 5 du brief.
    (RELECTEUR, "\nmodel: opus\neffort: medium\n", "\nmodel: haiku\neffort: medium\n"),
    (REVUE, "**Rien de la session**", "**Rien**"),
])
def test_ancre_essentielle_absente_bloque_sans_rien_ecrire(banc, fichier, avant, apres):
    cible = banc.depot / fichier
    cible.write_text(cible.read_text().replace(avant, apres))
    with pytest.raises(br.BasculeBloquee, match=fichier.split("/")[-1]):
        br.appliquer(banc.depot, DATE, CHIFFRES)
    # Toutes les ancres sont vérifiées avant la première écriture : seul le fichier cassé par le test est modifié.
    assert _git(banc.depot, "diff", "--name-only").split() == [fichier]


def test_doc_dont_l_ancre_a_change_est_sautee_sans_bloquer(banc):
    etapes = banc.depot / ETAPES
    etapes.write_text(etapes.read_text().replace("est déjà en Opus", "est déjà en Sonnet"))
    touches, sautees = br.appliquer(banc.depot, DATE, CHIFFRES)
    # Une phrase de doc déjà changée par un plan voisin ne bloque pas la bascule : elle est sautée et signalée.
    assert ETAPES not in touches
    assert "\nmodel: sonnet\neffort: medium\n" in (banc.depot / RELECTEUR).read_text()
    assert [fichier for fichier, _ in sautees] == [ETAPES]


def test_corps_de_pr_nomme_les_docs_sautees_a_revoir_a_la_main():
    corps = br.corps_pr(DATE, CHIFFRES, [(ETAPES, "est déjà en Opus")])
    assert f"Docs à revoir à la main : {ETAPES} — est déjà en Opus" in corps


def test_eval_cas_du_commit_est_reconnue_par_le_verificateur(banc):
    _git(banc.depot, "checkout", "-q", "-b", "feature")
    touches, _ = br.appliquer(banc.depot, DATE, CHIFFRES)
    _git(banc.depot, "add", "--", *touches)
    _git(banc.depot, "commit", "-q", "-m", br.message_commit(DATE, CHIFFRES))
    analyse = _charger_analyseur().analyser(banc.depot, "main", "HEAD")
    assert analyse.refus == []
    assert any("Eval-cas: aucun" in d for d in analyse.derogations)


@pytest.mark.parametrize("sautees", [[], [(ETAPES, "est déjà en Opus")]])
def test_corps_de_pr_passe_la_garde_doc_avec_l_auteur_du_banc(sautees):
    env = {**os.environ, "PR_BODY": br.corps_pr(DATE, CHIFFRES, sautees), "PR_AUTHOR": "benjaminge73"}
    r = subprocess.run([sys.executable, str(REPO / "scripts/garde_doc_pr.py")], env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_worktree_qui_recouvre_le_depot_est_refuse_sans_rien_effacer(banc, monkeypatch):
    monkeypatch.setattr(br, "RACINE_WORKTREES", banc.depot / "sous")
    with pytest.raises(br.BasculeBloquee, match="recouvre le dépôt de lancement"):
        br.ouvrir(CHIFFRES, DATE)
    assert (banc.depot / README).exists()
    assert banc.sh.appels == []


def test_pr_en_conflit_rend_bloquee(banc):
    banc.sh.pr_vue = {"state": "OPEN", "mergeable": "CONFLICTING", "statusCheckRollup": []}
    assert br.suivre(URL) == "bloquee"


@pytest.mark.parametrize("panne", ["push_echoue", "rebase_echoue"])
def test_push_ou_rebase_impossible_bloque_avec_le_lien_et_retire_le_worktree(banc, panne):
    setattr(banc.sh, panne, True)
    with pytest.raises(br.BasculeBloquee) as exc:
        br.ouvrir(CHIFFRES, DATE)
    assert exc.value.url == URL_EXISTANTE
    assert not banc.chemin.exists()
    assert str(banc.chemin) not in _git(banc.depot, "worktree", "list")


def _installer_faux(tmp_path, monkeypatch, version, modele):
    """Un poste où `plans-notion@atelier` est installé en `version`, avec `model: modele` dans son relecteur."""
    installe = tmp_path / "cache" / "plans-notion" / version
    (installe / "agents").mkdir(parents=True)
    (installe / "agents" / "relecteur.md").write_text(
        f"---\nname: relecteur\nmodel: {modele}\neffort: medium\n---\n\ncorps\n")
    registre = tmp_path / "installed_plugins.json"
    registre.write_text(json.dumps({"version": 2, "plugins": {"plans-notion@atelier": [
        {"installPath": str(installe), "scope": "user", "version": version}]}}))
    monkeypatch.setattr(br, "INSTALLED", registre)


@pytest.mark.parametrize("version, modele, attendue, ok", [
    ("0.88.0", "sonnet", "0.89.0", False),  # version installée autre que la version attendue
    ("0.89.0", "opus", "0.89.0", False),    # modèle lu dans l'agent installé autre que sonnet
    ("0.89.0", "sonnet", "0.89.0", True),   # contrôle : le cas juste passe, sinon les deux cas faux seraient vrais par accident
])
def test_reinstaller_refuse_une_version_ou_un_modele_inattendus(banc, monkeypatch, tmp_path, version, modele,
                                                                attendue, ok):
    _installer_faux(tmp_path, monkeypatch, version, modele)
    assert br.reinstaller(attendue)["ok"] is ok


@pytest.mark.parametrize("version_de_main, ok", [
    (False, False),  # installée : une autre version que celle de origin/main, relue sans argument
    (True, True),    # contrôle : la même version que origin/main passe, sinon le cas faux serait vrai par accident
])
def test_reinstaller_sans_argument_compare_a_la_version_de_origin_main(banc, monkeypatch, tmp_path, version_de_main,
                                                                       ok):
    version_sur_main = json.loads((banc.depot / PLUGIN).read_text())["version"]
    _installer_faux(tmp_path, monkeypatch, version_sur_main if version_de_main else "9.9.9", "sonnet")
    assert br.reinstaller()["ok"] is ok


def test_garde_de_veille_reelle_ne_refuse_pas_la_bascule(banc):
    _git(banc.depot, "checkout", "-q", "-b", "feature")
    touches, _ = br.appliquer(banc.depot, DATE, CHIFFRES)
    _git(banc.depot, "add", "--", *touches)
    _git(banc.depot, "commit", "-q", "-m", br.message_commit(DATE, CHIFFRES))
    for rel in GARDE_VEILLE:
        cible = banc.depot / rel
        cible.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, cible)
    garde = [sys.executable, str(banc.depot / "scripts" / "check_veille.py"), "--racine", str(banc.depot),
             "--base", "main"]
    ne_refuse_pas = subprocess.run([*garde, "--aujourdhui", DATE], capture_output=True, text=True)
    assert ne_refuse_pas.returncode == 0, ne_refuse_pas.stdout + ne_refuse_pas.stderr
    # Contrôle : un an plus tard, le même journal est périmé et la garde refuse. Elle lit donc bien le journal.
    refuse = subprocess.run([*garde, "--aujourdhui", "2027-11-28"], capture_output=True, text=True)
    assert refuse.returncode == 1


@pytest.mark.parametrize("code, attendu", [(1, "garde de veille refusée"), (2, "garde de veille en panne")])
def test_garde_de_veille_refusee_ou_en_panne_arrete_la_bascule_avant_le_push(banc, code, attendu):
    banc.sh.veille_code = code
    with pytest.raises(br.BasculeBloquee, match=attendu):
        br.ouvrir(CHIFFRES, DATE)
    assert not banc.sh.a_pousse_ou_ouvert()


def test_ouvrir_ouvre_une_pr_prete_et_retire_son_worktree(banc):
    url = br.ouvrir(CHIFFRES, DATE)
    assert url == URL
    creation = next(a for a in banc.sh.appels if a[:2] == ["gh", "pr"] and "create" in a)
    assert "--draft" not in creation
    assert creation[creation.index("--base") + 1] == "main"
    assert not banc.chemin.exists()
    message = _git(banc.depot, "log", "-1", "--format=%B", f"chore/relecteur-sonnet-{DATE}")
    assert ENTREE_CAS in message.splitlines()


def test_a_blanc_ne_pousse_rien_et_ne_laisse_ni_worktree_ni_branche(banc):
    diff = br.ouvrir(CHIFFRES, DATE, a_blanc=True)
    assert "+model: sonnet" in diff
    assert not banc.sh.a_pousse_ou_ouvert()
    assert not banc.chemin.exists()
    absente = subprocess.run(["git", "-C", str(banc.depot), "rev-parse", "--verify", "-q",
                              f"refs/heads/chore/relecteur-sonnet-{DATE}"], capture_output=True)
    assert absente.returncode != 0


def test_bilan_nomme_la_marge_du_juge_et_non_le_bruit_aa():
    # Panne attrapée : le cron passe la marge du juge de paire, mais le bilan l'écrivait « marge au bruit A/A » : on lirait
    # sous ce nom le bruit de la mesure à blanc, qui n'est pas la marge du juge.
    texte = br.bilan(CHIFFRES)

    assert "marge du juge 0,05" in texte
    assert "marge au bruit A/A" not in texte


@pytest.mark.parametrize("pr, attendu", [
    ({"state": "OPEN", "mergeable": "MERGEABLE", "statusCheckRollup": [{"conclusion": "SUCCESS"}]}, "ouverte"),
    ({"state": "OPEN", "mergeable": "MERGEABLE", "statusCheckRollup": [{"conclusion": "FAILURE"}]}, "rouge"),
    ({"state": "MERGED", "mergeable": "UNKNOWN", "statusCheckRollup": []}, "mergee"),
    ({"state": "CLOSED", "mergeable": "UNKNOWN", "statusCheckRollup": []}, "fermee"),
])
def test_suivre_rend_l_etat_de_la_pr(banc, pr, attendu):
    banc.sh.pr_vue = pr
    assert br.suivre(URL) == attendu


def test_pr_de_bascule_cherche_la_branche_de_la_date(banc):
    # Panne attrapée : un passage coupé après `gh pr create` ne retrouve pas sa PR (la recherche porte sur une autre
    # branche que celle que `ouvrir` crée), et le passage suivant rappelle `ouvrir`.
    banc.sh.lien_existant = URL_EXISTANTE
    assert br.pr_de_bascule(DATE) == URL_EXISTANTE
    recherche = next(a for a in banc.sh.appels if a[:2] == ["gh", "pr"] and "list" in a)
    assert recherche[recherche.index("--head") + 1] == f"chore/relecteur-sonnet-{DATE}"
