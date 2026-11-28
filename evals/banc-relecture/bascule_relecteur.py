#!/usr/bin/env python3
"""Bascule du relecteur de plans-notion d'Opus medium à Sonnet medium, par une PR (étape 3 du plan « Relecture de code :
une semaine d'ombre Sonnet medium et checklist contre Opus, puis bascule automatique »).

Décision de Benjamin du 2026-11-28 (Q6 (b)). Sur le patron de `boucle_liste.ouvrir_pr`, la PR change :
  - `model: opus` devient `model: sonnet` dans le frontmatter de `agents/relecteur.md` (`effort: medium` inchangé) ;
  - le brief de revue (`_partage/revue.md`) gagne un point 5 qui colle la liste de relecture au brief ;
  - les docs devenues fausses reçoivent une entrée datée qui cite le bilan de l'ombre ;
  - la version de plans-notion passe à mineure + 1, patch à zéro (lue dans le worktree, jamais devinée).

Usage : bascule_relecteur.py --a-blanc [--date AAAA-MM-JJ]
  Crée un worktree neuf d'origin/main, y applique la bascule avec des chiffres factices (« à blanc »), imprime le diff,
  puis retire le worktree et la branche locale. Ne commite, ne pousse, n'ouvre rien.
  La bascule réelle n'est pas branchée en CLI : elle se lance depuis le pilote, par `ouvrir(chiffres, date)`, avec le
  bilan mesuré. `suivre(url)` lit l'état de la PR ; `reinstaller()` met le poste à jour et relit le modèle et la version
  (celle de origin/main ; un argument `version_attendue` l'emporte).

Codes de sortie (CLI) : 0 diff imprimé (à blanc) ; 1 bascule bloquée (raison sur stderr) ; 2 usage.

Ce qui vit où : le worktree de la bascule est jetable, retiré en `finally` ; un chemin qui recouvre le dépôt de lancement
est refusé avant toute opération. Une ancre essentielle absente (le modèle, le point 5 du brief) lève `BasculeBloquee`.
Une ancre de phrase de doc absente est sautée : `appliquer` la rend à part, et `corps_pr` la nomme dans le corps de la PR
pour qu'on la revoie à la main. Un plan voisin a déjà changé le texte ; on ne devine pas le nouveau. Toutes les ancres
sont vérifiées avant la première écriture.
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import boucle_liste as bl

ICI = Path(__file__).resolve().parent
DEPOT = ICI.parents[1]
RACINE_WORKTREES = Path.home() / "repos" / "worktrees" / "mes-skills"
INSTALLED = Path.home() / ".claude" / "plugins" / "installed_plugins.json"
CLE_PLUGIN = "plans-notion@atelier"

RELECTEUR = "plugins/plans-notion/agents/relecteur.md"
EXECUTANT = "plugins/plans-notion/agents/executant.md"
REVUE = "plugins/plans-notion/skills/_partage/revue.md"
README = "evals/banc-relecture/README.md"
ETAPES = "plugins/plans-notion/skills/executer-plan-notion/etapes.md"
OUTILS = "plugins/plans-notion/skills/_partage/outils-claude-code.md"
COUT = "plugins/plans-notion/skills/_partage/cout-des-plans.md"
PLUGIN = "plugins/plans-notion/.claude-plugin/plugin.json"
LISTE = bl.LISTE_REL

CHIFFRES_CLES = (("bugs", "bugs"), ("rappel", "rappel"), ("bruit", "bruit"), ("marge", "marge du juge"),
                 ("etapes", "étapes relues"), ("cout", "coût"))
CHIFFRES_A_BLANC = {cle: "à blanc" for cle, _ in CHIFFRES_CLES}
RE_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
RE_VERSION = re.compile(r'"version"(\s*:\s*)"(\d+)\.(\d+)\.(\d+)"')
ETATS = {"mergée": "mergee", "fermée": "fermee", "rouge": "rouge", "ouverte": "ouverte"}

POINT_5 = ("5. **La liste de relecture** : à la suite du brief, après une ligne vide, le contenu de\n"
           "   `_partage/listes/relecture-code.md`, tel quel. C'est la liste que l'ombre a reçue : `rejouer.py --liste`\n"
           "   l'ajoute au brief de la même façon.")


class BasculeBloquee(RuntimeError):
    """La bascule s'arrête ici. `url` : la PR déjà ouverte sur cette branche, s'il y en a une."""

    def __init__(self, raison, url=None):
        super().__init__(raison)
        self.raison = raison
        self.url = url


def lancer(argv, cwd=None, env=None):
    """Seul point de passage vers git, gh, claude et les scripts : les tests le remplacent."""
    return subprocess.run([str(a) for a in argv], cwd=cwd, env=env, capture_output=True, text=True)


# --- Chiffres, textes écrits ----------------------------------------------------------------------------------------

def verifier_chiffres(chiffres: dict) -> None:
    manquants = [cle for cle, _ in CHIFFRES_CLES if cle not in chiffres]
    if manquants:
        raise ValueError(f"chiffres du bilan incomplets : {', '.join(manquants)}")


def bilan(chiffres: dict) -> str:
    verifier_chiffres(chiffres)
    return ", ".join(f"{libelle} {chiffres[cle]}" for cle, libelle in CHIFFRES_CLES)


def titre_pr(date: str) -> str:
    return f"chore(plans-notion): bascule du relecteur, mesurée par l'ombre du {date}"


def message_commit(date: str, chiffres: dict) -> str:
    return (f"{titre_pr(date)}\n\n"
            f"Bilan de l'ombre : {bilan(chiffres)}.\n"
            f"Eval-cas: aucun — changement de modèle et injection de la liste mesurés par l'ombre du {date}\n")


def corps_pr(date: str, chiffres: dict, sautees=()) -> str:
    """Le corps de la PR. `sautees` : les (fichier, ancre) de phrases de doc que la bascule n'a pas pu remplacer."""
    return "\n".join([
        "Doc : sans objet — changement de modèle d'un sous-agent et de son brief de revue, sans sortie visible "
        "pour qui se sert du plugin",
        "Evals: aucun — la bascule se mesure par l'ombre (evals/banc-relecture), rien à jouer en CI sans label",
        "",
        f"Bilan de l'ombre du {date} : {bilan(chiffres)}.",
        "Le relecteur passe de `opus` à `sonnet`, effort `medium` inchangé ; la liste de relecture est collée au "
        "brief par le pilote (revue.md, point 5).",
        "Se défait par un revert.",
        *(f"Docs à revoir à la main : {fichier} — {' '.join(ancre.split())}" for fichier, ancre in sautees),
        "",
    ])


def _entree_relecteur(date: str, chiffres: dict) -> str:
    return (f"{date} : `model: sonnet`, décision de Benjamin du 2026-11-28, bilan de l'ombre : {bilan(chiffres)}. "
            "Le `model: opus` des paragraphes qui précèdent n'est plus le modèle en vigueur ; "
            "`effort: medium` reste.")


# --- Le changement de texte -----------------------------------------------------------------------------------------

def _edits(date: str, chiffres: dict) -> dict[str, list[tuple[str, str, bool]]]:
    """Par fichier, les remplacements (ancre exacte, nouveau texte, essentiel). Chaque ancre doit exister une seule fois.

    Essentiel : le remplacement fait la bascule (le modèle, le point 5 du brief) ; son ancre absente bloque tout.
    Sinon c'est une phrase de doc : son ancre absente est sautée et rendue à part, pour qu'on la revoie à la main."""
    return {
        RELECTEUR: [
            ("\nmodel: opus\neffort: medium\n", "\nmodel: sonnet\neffort: medium\n", True),
            ("plein coût d'un second appel Opus", "plein coût d'un second appel du relecteur", False),
            ("sans rien décider.\n", f"sans rien décider.\n\n{_entree_relecteur(date, chiffres)}\n", False),
        ],
        REVUE: [
            ("le frontmatter de l'agent porte\n`opus` et `effort: medium`",
             "le frontmatter de l'agent porte\n`sonnet` et `effort: medium`", False),
            ("rejouer un test »).\n\n**Rien de la session**",
             f"rejouer un test »).\n{POINT_5}\n\n**Rien de la session**", True),
            ("Un appel Opus effort `medium` par étape", "Un appel Sonnet effort `medium` par étape", False),
        ],
        README: [
            ("La bascule « chaîne à la place d'Opus » n'est pas faite.",
             "La bascule « chaîne à la place d'Opus » n'est pas faite. Le " + date + ", décision de Benjamin du "
             "2026-11-28, le relecteur passe à Sonnet medium avec la liste injectée au brief (entrée du " + date +
             " dans `plugins/plans-notion/agents/relecteur.md`) ; la chaîne, elle, reste à part.", False),
        ],
        ETAPES: [
            ("`relecteur` est déjà en Opus : il n'a pas de palier au-dessus, son échec va",
             "`relecteur` n'a pas de palier au-dessus : son échec va", False),
        ],
        OUTILS: [("(agent Opus, effort `medium`)", "(agent Sonnet, effort `medium`)", False)],
        COUT: [("et le `relecteur` en Opus.", "et le `relecteur` en Sonnet.", False)],
        EXECUTANT: [("règle pour `opus` chez le relecteur", "règle pour `sonnet` chez le relecteur", False)],
    }


def _remplacer(texte: str, ancre: str, neuf: str, fichier: str, essentiel: bool) -> tuple[str, bool]:
    """(texte, sauté). Une ancre présente une fois est remplacée. Absente, elle bloque si le remplacement est essentiel,
    et sinon est sautée. Présente plusieurs fois, elle bloque toujours : on ne devine pas où écrire."""
    n = texte.count(ancre)
    if n == 1:
        return texte.replace(ancre, neuf), False
    if n == 0 and not essentiel:
        return texte, True
    etat = "absente" if n == 0 else f"présente {n} fois"
    raise BasculeBloquee(f"ancre {etat} dans {fichier} : un plan voisin a déjà changé ce texte, "
                         "rien n'est deviné")


def bump_mineur(texte: str) -> str:
    """`"version": "x.y.z"` devient `"x.(y+1).0"`. Remplacement local : le reste du fichier ne bouge pas."""
    if len(RE_VERSION.findall(texte)) != 1:
        raise BasculeBloquee(f"version illisible dans plugin.json ({len(RE_VERSION.findall(texte))} occurrences)")
    m = RE_VERSION.search(texte)
    neuve = f'"version"{m[1]}"{m[2]}.{int(m[3]) + 1}.0"'
    return texte[:m.start()] + neuve + texte[m.end():]


def appliquer(racine: Path, date: str, chiffres: dict) -> tuple[list[str], list[tuple[str, str]]]:
    """Applique la bascule dans `racine` (un worktree), sans rien commiter. Rend (les chemins relatifs touchés, les
    docs sautées : (fichier, ancre) dont la phrase n'existe plus).

    Tout est calculé avant la première écriture : une ancre essentielle absente ne laisse aucun fichier à moitié changé."""
    if not RE_DATE.fullmatch(date):
        raise ValueError(f"date illisible : {date!r}")
    nouveaux: dict[str, str] = {}
    sautees: list[tuple[str, str]] = []
    for rel, remplacements in _edits(date, chiffres).items():
        texte = (racine / rel).read_text(encoding="utf-8")
        for ancre, neuf, essentiel in remplacements:
            texte, saute = _remplacer(texte, ancre, neuf, rel, essentiel)
            if saute:
                sautees.append((rel, ancre))
        nouveaux[rel] = texte
    nouveaux[PLUGIN] = bump_mineur((racine / PLUGIN).read_text(encoding="utf-8"))
    touches = []
    for rel, texte in nouveaux.items():
        chemin = racine / rel
        if texte != chemin.read_text(encoding="utf-8"):
            chemin.write_text(texte, encoding="utf-8")
            touches.append(rel)
    return touches, sautees


# --- Le worktree, la PR, son suivi ----------------------------------------------------------------------------------

def _executer(argv, quoi, cwd=None, env=None) -> subprocess.CompletedProcess:
    r = lancer(argv, cwd, env)
    if r.returncode != 0:
        raise BasculeBloquee(f"{quoi} en échec : {bl.une_ligne((r.stderr or '') or (r.stdout or ''))[-200:]}")
    return r


def _pr_de(branche: str) -> str | None:
    """Le lien de la PR déjà ouverte sur cette branche (un passage antérieur), s'il y en a une."""
    try:
        r = lancer(["gh", "pr", "list", "--head", branche, "--state", "all", "--json", "url"], DEPOT)
        if r.returncode != 0:
            return None
        liste = json.loads(r.stdout or "[]")
        return str(liste[0]["url"]) if liste else None
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def branche_de(date: str) -> str:
    """La branche de la bascule d'une date : celle que `ouvrir` crée, et celle où `pr_de_bascule` cherche sa PR."""
    return f"chore/relecteur-sonnet-{date}"


def pr_de_bascule(date: str) -> str | None:
    """Le lien de la PR de la bascule de cette date, si un passage antérieur l'a déjà ouverte (`ouvrir` n'a pas rendu la
    main : passage coupé après `gh pr create`). Sans PR, ou si gh ne répond pas : None."""
    return _pr_de(branche_de(date))


def _bloquee(quoi: str, r, branche: str) -> BasculeBloquee:
    return BasculeBloquee(f"{quoi} en échec : {bl.une_ligne((r.stderr or '') or (r.stdout or ''))[-200:]}",
                          url=_pr_de(branche))


def _retirer(chemin: Path) -> None:
    try:
        if chemin.exists():
            lancer(["git", "-C", str(DEPOT), "worktree", "remove", "--force", str(chemin)])
        if chemin.exists():
            shutil.rmtree(chemin, ignore_errors=True)
        lancer(["git", "-C", str(DEPOT), "worktree", "prune"])
    except OSError:
        pass


def _verifier_eval_cas(chemin: Path) -> None:
    """La ligne `Eval-cas:` du commit, lue par le vérificateur du worktree (la CI joue le même)."""
    spec = importlib.util.spec_from_file_location("check_lecon_a_son_cas",
                                                  chemin / "scripts" / "check_lecon_a_son_cas.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # requis par les dataclasses, qui relisent le module de leur classe
    spec.loader.exec_module(module)
    try:
        verdict = module.analyser(chemin, "origin/main", "HEAD")
    except module.BaseIllisible as e:
        raise BasculeBloquee(f"leçon a son cas : comparaison impossible ({bl.une_ligne(e)})")
    if verdict.refus:
        raise BasculeBloquee("leçon a son cas refusée : " + " ; ".join(verdict.refus))


def _ouvrir_pr(chemin: Path, branche: str, date: str, chiffres: dict, touches: list[str],
               sautees: list[tuple[str, str]]) -> str:
    corps = corps_pr(date, chiffres, sautees)
    with tempfile.TemporaryDirectory() as tmp:
        fichiers = Path(tmp) / "fichiers-touches.txt"
        fichiers.write_text("\n".join(touches) + "\n", encoding="utf-8")
        _executer([sys.executable, chemin / "scripts" / "garde_doc_pr.py"], "garde de la ligne Doc", cwd=chemin,
                  env={**os.environ, "PR_BODY": corps, "PR_AUTHOR": bl.AUTEUR_PR})
        _executer([sys.executable, chemin / "scripts" / "evals_selection.py", "--plugin", "plans-notion",
                   "--fichiers", str(fichiers), "--labels", ""], "sélection des évals", cwd=chemin,
                  env={**os.environ, "PR_BODY": corps})
    dans = ["git", "-C", str(chemin)]
    _executer(dans + ["add", "--", *touches], "git add")
    _executer(dans + ["commit", "-q", "-m", message_commit(date, chiffres)], "commit")
    _executer(dans + ["fetch", "--quiet", "origin", "main"], "fetch de origin/main")
    r = lancer(dans + ["rebase", "origin/main"])
    if r.returncode != 0:
        lancer(dans + ["rebase", "--abort"])
        raise _bloquee("rebase sur origin/main", r, branche)
    _verifier_eval_cas(chemin)
    _executer(["bash", chemin / "scripts" / "ci_locale.sh", "tout"], "ci_locale", cwd=chemin,
              env={**os.environ, "BASE_REF": "origin/main"})
    veille = lancer([sys.executable, chemin / "scripts" / "check_veille.py", "--racine", chemin, "--base",
                     "origin/main", "--aujourdhui", date], cwd=chemin)
    if veille.returncode == 1:
        raise BasculeBloquee(f"garde de veille refusée : {bl.une_ligne(veille.stdout or veille.stderr)[-200:]}")
    if veille.returncode != 0:
        raise BasculeBloquee(f"garde de veille en panne : {bl.une_ligne(veille.stderr or veille.stdout)[-200:]}")
    r = lancer(dans + ["push", "-q", "-u", "origin", branche])
    if r.returncode != 0:
        raise _bloquee("push de la branche", r, branche)
    r = lancer(["gh", "pr", "create", "--base", "main", "--head", branche, "--title", titre_pr(date),
                "--body", corps], chemin)
    if r.returncode != 0:
        raise _bloquee("gh pr create", r, branche)
    lignes = (r.stdout or "").strip().splitlines()
    url = lignes[-1].strip() if lignes else ""
    if not url.startswith("https://"):
        raise BasculeBloquee("gh pr create n'a pas rendu d'URL", url=_pr_de(branche))
    return url


def ouvrir(chiffres: dict, date: str, a_blanc: bool = False) -> str:
    """La PR de la bascule, prête (sans --draft : la CI merge au vert). Rend son URL.

    À blanc : rien n'est commité ni poussé ; rend le diff du worktree (que `main` imprime), puis retire le worktree
    et la branche locale."""
    verifier_chiffres(chiffres)
    if not RE_DATE.fullmatch(date):
        raise ValueError(f"date illisible : {date!r}")
    chemin = RACINE_WORKTREES / f"bascule-relecteur-{date}"
    if bl.chemin_interdit(chemin, DEPOT):
        raise BasculeBloquee(f"worktree refusé : {chemin} recouvre le dépôt de lancement ; rien n'est effacé")
    branche = branche_de(date)
    git = ["git", "-C", str(DEPOT)]
    try:
        _executer(git + ["fetch", "--quiet", "origin", "main"], "fetch de origin/main")
        _retirer(chemin)
        lancer(git + ["branch", "-D", branche])  # reste d'un passage antérieur, s'il y en a
        _executer(git + ["worktree", "add", "-b", branche, str(chemin), "origin/main"], "création du worktree")
        touches, sautees = appliquer(chemin, date, chiffres)
        if a_blanc:
            return _executer(["git", "-C", str(chemin), "diff"], "git diff").stdout
        return _ouvrir_pr(chemin, branche, date, chiffres, touches, sautees)
    except (OSError, ValueError) as e:
        raise BasculeBloquee(f"ouverture de la bascule : {bl.une_ligne(e)}") from e
    finally:
        _retirer(chemin)
        if a_blanc:
            lancer(git + ["branch", "-D", branche])


CHAMPS_PR = ("state", "mergedAt", "mergeable", "statusCheckRollup")


def suivre(url: str) -> str:
    """L'état de la PR : `ouverte`, `rouge`, `mergee`, `fermee`, ou `bloquee` (conflit avec main). Aucune écriture."""
    r = lancer(["gh", "pr", "view", url, "--json", ",".join(CHAMPS_PR)])
    if r.returncode != 0:
        raise BasculeBloquee(f"gh pr view en échec : {bl.une_ligne((r.stderr or '') or (r.stdout or ''))[-200:]}")
    try:
        d = json.loads(r.stdout)
    except ValueError:
        raise BasculeBloquee("gh pr view : réponse illisible")
    if not isinstance(d, dict):
        raise BasculeBloquee("gh pr view : réponse qui n'est pas un objet")
    if str(d.get("state") or "").upper() == "OPEN" and str(d.get("mergeable") or "").upper() == "CONFLICTING":
        return "bloquee"
    try:
        return ETATS[bl.classer_pr(d)]
    except bl.Souci as e:
        raise BasculeBloquee(str(e)) from e


def _installe() -> tuple[str | None, str | None]:
    """(version, installPath) de l'entrée `plans-notion@atelier` de `installed_plugins.json`, portée `user` de préférence."""
    try:
        registre = json.loads(INSTALLED.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise BasculeBloquee(f"registre des plugins illisible ({INSTALLED}) : {bl.une_ligne(e)}")
    entrees = (registre.get("plugins") or {}).get(CLE_PLUGIN) or []
    entree = next((e for e in entrees if e.get("scope") == "user"), entrees[0] if entrees else None)
    if not entree:
        return None, None
    return entree.get("version"), entree.get("installPath")


def _modele_de(installation: str) -> str | None:
    """Le `model:` du frontmatter de l'agent relecteur installé."""
    try:
        texte = (Path(installation) / "agents" / "relecteur.md").read_text(encoding="utf-8")
    except OSError:
        return None
    morceaux = texte.split("---")
    if len(morceaux) < 3:
        return None
    for ligne in morceaux[1].splitlines():
        m = re.fullmatch(r"model:\s*(\S+)\s*", ligne)
        if m:
            return m[1]
    return None


def _version_sur_main() -> str:
    """La version de plans-notion sur origin/main, lue dans le dépôt (jamais devinée)."""
    _executer(["git", "-C", str(DEPOT), "fetch", "-q", "origin", "main"], "fetch de origin/main")
    r = _executer(["git", "-C", str(DEPOT), "show", f"origin/main:{PLUGIN}"],
                  "lecture de plugin.json sur origin/main")
    try:
        return str(json.loads(r.stdout)["version"])
    except (ValueError, KeyError, TypeError) as e:
        raise BasculeBloquee(f"version illisible dans plugin.json sur origin/main : {bl.une_ligne(e)}")


def reinstaller(version_attendue: str | None = None) -> dict:
    """Met le plugin à jour sur le poste (marketplace, puis plugin), puis relit ce qui est installé.

    `ok` : le modèle lu dans l'agent installé est `sonnet`, et la version installée est la version attendue. Sans
    argument, la version attendue est celle de origin/main, relue par `_version_sur_main` ; un argument l'emporte."""
    for argv in (["claude", "plugin", "marketplace", "update", "atelier"],
                 ["claude", "plugin", "update", CLE_PLUGIN]):
        r = lancer(argv)
        if r.returncode != 0:
            raise BasculeBloquee(f"{' '.join(argv[1:])} en échec : {bl.une_ligne((r.stderr or '') or (r.stdout or ''))[-200:]}")
    attendue = version_attendue if version_attendue is not None else _version_sur_main()
    version, installation = _installe()
    modele = _modele_de(installation) if installation else None
    ok = modele == "sonnet" and version == attendue
    return {"version": version, "model": modele, "ok": ok}


def main(argv=None) -> int:
    parseur = argparse.ArgumentParser(description="Bascule du relecteur : --a-blanc imprime le diff d'une bascule factice.")
    parseur.add_argument("--a-blanc", action="store_true",
                         help="applique la bascule dans un worktree jetable, imprime le diff, ne commite ni ne pousse")
    parseur.add_argument("--date", default=datetime.date.today().isoformat(), help="AAAA-MM-JJ (défaut : aujourd'hui)")
    a = parseur.parse_args(argv)
    if not a.a_blanc:
        print("bascule_relecteur : seul --a-blanc est branché en CLI ; la bascule réelle se lance par "
              "ouvrir(chiffres, date), avec le bilan mesuré", file=sys.stderr)
        return 2
    if not RE_DATE.fullmatch(a.date):
        print(f"bascule_relecteur : date illisible : {a.date!r}", file=sys.stderr)
        return 2
    try:
        diff = ouvrir(CHIFFRES_A_BLANC, a.date, a_blanc=True)
    except BasculeBloquee as e:
        print(f"bascule_relecteur : bloquée — {e.raison}", file=sys.stderr)
        return 1
    print(diff if diff else "(diff vide)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
