#!/usr/bin/env python3
"""Rejoue un plan figé avec un bras (cascade ou seul), et mesure ce que le bras a coûté.

Usage : rejouer.py --plan <dossier> --bras cascade|seul --plafond <dollars> --sortie <dossier>
        --plugin-commit <sha> [--depot <dossier>] [--projets <dossier>] [--claude <exécutable>]

``--plugin-commit`` est obligatoire : les deux bras d'une campagne chargent le même commit.

Le dossier du plan contient ``plan.md`` (copié à la racine du worktree sous ``PLAN-A-EXECUTER.md``)
et ``base`` (le SHA de départ : le worktree détaché se crée là-dessus).

Sortie : ``<sortie>/<nom du plan>/<bras>/`` avec ``diff.patch`` (tout ce que le bras a changé par
rapport à base, fichiers neufs et commits compris, sans le plan copié), ``commits.txt`` (les messages de
commit du bras, base..HEAD : juger les rejoue, ``check_lecon_a_son_cas.py`` y lit ``Eval-cas:``),
``journal/`` (le .jsonl de la session et ceux de ses sous-agents), ``claude.json`` (sortie brute de
claude), ``mesure.json``.
Le plugin figé vit dans ``<sortie>/.plugins/<sha12>-<bras>/`` (``git archive`` du commit ; pour le bras
seul, les trois hooks qui poussent à déléguer sont retirés de son hooks.json, rien d'autre).

Codes de sortie : 0 mesure écrite (bras valide ou non) ; 2 usage, garde de dépense ou plan introuvable ;
3 refus de quota du service (le message est gardé tel quel dans la mesure et sur stderr ; la campagne
s'arrête).

Une éval coûte des dollars : le script ne part que si ``EVALS_DEMANDE_PAR_BENJAMIN=1`` (demande
explicite de Benjamin dans son message) ou ``GITHUB_ACTIONS=true`` (runner de la CI).
Permission de claude : ``bypassPermissions`` seulement sur ce runner jetable (``GITHUB_ACTIONS=true``),
``acceptEdits`` sur un poste local qui porte des secrets.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from pathlib import Path

DEPOT_PAR_DEFAUT = Path(__file__).resolve().parents[2]
COUT_PLAN = DEPOT_PAR_DEFAUT / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts" / "cout-plan.py"
PROJETS_PAR_DEFAUT = Path.home() / ".claude" / "projects"
PLUGIN = "plugins/plans-notion"
PLAN_COPIE = "PLAN-A-EXECUTER.md"
DELAI_CLAUDE_S = 4 * 3600

# Modèle et effort de chaque bras.
BRAS = {"cascade": ("claude-sonnet-5-5", "medium"), "seul": ("claude-opus-5-5", "medium")}

# Les trois hooks du plugin qui poussent à déléguer : le bras seul ne les reçoit pas.
HOOKS_RETIRES = ("rappel_delegation.py", "signaler_lecture_pilote.py", "rappel_methode_hermes.py")
# Textes que ces hooks injectent dans le contexte : présents dans un journal, ils prouvent que le hook a tourné.
TEXTES_DE_HOOKS = ("Plan natif approuvé : charge le skill", "caractères dans le contexte du pilote",
                   "Session Hermes `code` :", "Session Hermes `revue` :")
OUTILS_SOUS_AGENT = ("Agent", "Task")
RELECTEUR = "plans-notion:relecteur"
# Skills qui délèguent ou exécutent le plan à la place du bras : le bras seul ne doit en invoquer aucun.
SKILLS_INTERDITS_AU_SEUL = ("plans-notion:deleguer-a-haiku", "plans-notion:executer-plan-notion")
PHRASE_QUOTA = "out of extra usage"
# Variables qui ne doivent ni fuiter vers claude (jetons GitHub) ni changer le bras (session Hermes).
VARIABLES_RETIREES = ("GITHUB_TOKEN", "GH_TOKEN", "HERMES_SESSION")

CONSIGNE_COMMUNE = """Tu rejoues un plan de travail déjà rédigé. Son texte est dans {plan}, à la racine de ce dépôt ; il fait foi. Tu travailles dans ce dépôt, sur un commit détaché.

Interdits, sans exception :
- ne rien pousser (pas de `git push`), ne rien merger, n'ouvrir aucune pull request ;
- n'écrire dans Notion (aucune page, aucun commentaire) ;
- ne lancer aucune évaluation (ni `claude plugin eval`, ni un banc, ni un `lancer.sh`) ;
- ne pas lire le dossier `evals/cascade/` : il ne fait pas partie du travail.

Ne modifie pas {plan} : ce fichier n'est pas à commiter.
Ne pose aucune question : tranche les détails que le plan laisse ouverts, et note chaque choix dans ta réponse finale."""

CONSIGNE_CASCADE = """Exécute le plan en suivant le skill `plans-notion:deleguer-a-haiku` : charge-le, puis délègue chaque étape à l'agent `executant`.

Relecture forcée, qui s'applique même si le skill ne la demande pas : après chaque étape marquée « étape » dans la colonne Relecture du plan, et après chaque lot d'étapes consécutives marqué « lot », lance l'agent `plans-notion:relecteur` sur le diff de cette étape ou de ce lot. Corrige les remarques du relecteur ; une remarque que tu écartes, motive-le."""

CONSIGNE_SEUL = """Fais tout toi-même, sans aucun sous-agent : l'outil de sous-agents est interdit dans cette session.

N'invoque aucun de ces deux skills, ni `plans-notion:deleguer-a-haiku` ni `plans-notion:executer-plan-notion` : tu exécutes le plan toi-même, sans passer par eux.

Pour chaque étape du plan : exécute-la, puis joue sa preuve de fin. Ne passe à l'étape suivante que si la preuve passe.

Une fois toutes les étapes faites, relis ton propre diff depuis le commit de départ ({base}) avec `git diff {base}`, et corrige ce que tu y trouves de faux ou d'incomplet. Il n'y a pas d'autre relecture."""


def erreur(message: str, code: int) -> None:
    print(f"rejouer.py : {message}", file=sys.stderr)
    raise SystemExit(code)


def plafond_positif(valeur: str) -> float:
    try:
        plafond = float(valeur)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--plafond : un nombre de dollars, pas « {valeur} »")
    if not plafond > 0:
        raise argparse.ArgumentTypeError("--plafond doit être supérieur à 0")
    return plafond


def analyser(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rejoue un plan figé avec un bras, et mesure son coût.")
    parser.add_argument("--plan", type=Path, required=True, help="dossier du plan figé (plan.md, base)")
    parser.add_argument("--bras", choices=sorted(BRAS), required=True)
    parser.add_argument("--plafond", type=plafond_positif, required=True,
                        help="plafond de dépense de la session, en dollars (> 0)")
    parser.add_argument("--sortie", type=Path, required=True, help="dossier de la campagne")
    parser.add_argument("--plugin-commit", required=True,
                        help="commit du plugin plans-notion, le même pour les deux bras d'une campagne")
    parser.add_argument("--depot", type=Path, default=DEPOT_PAR_DEFAUT, help="dépôt où se crée le worktree")
    parser.add_argument("--projets", type=Path, default=PROJETS_PAR_DEFAUT,
                        help="dossier des journaux de claude (défaut : ~/.claude/projects)")
    parser.add_argument("--claude", default="claude", help="exécutable claude (les tests passent un faux)")
    return parser.parse_args(argv)


def garde_de_depense() -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("EVALS_DEMANDE_PAR_BENJAMIN") == "1":
        return
    erreur("refus : c'est une éval payante, elle ne part que si Benjamin l'a demandée dans son message courant "
           "(EVALS_DEMANDE_PAR_BENJAMIN=1 devant la commande). Aucun claude lancé.", 2)


def resoudre_commit(depot: Path, cible: str) -> str:
    r = subprocess.run(["git", "-C", str(depot), "rev-parse", "--verify", "--quiet", f"{cible}^{{commit}}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        erreur(f"commit du plugin introuvable : {cible}", 2)
    return r.stdout.strip()


def retirer_hooks_du_plugin(fichier: Path) -> None:
    donnees = json.loads(fichier.read_text(encoding="utf-8"))
    for evenement, groupes in donnees["hooks"].items():
        gardes = []
        for groupe in groupes:
            restants = [h for h in groupe.get("hooks", [])
                        if not any(nom in h.get("command", "") for nom in HOOKS_RETIRES)]
            if restants:
                gardes.append({**groupe, "hooks": restants})
        donnees["hooks"][evenement] = gardes
    fichier.write_text(json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extraire_plugin(depot: Path, commit: str, dossier: Path, retirer: bool) -> Path:
    archive = subprocess.run(["git", "-C", str(depot), "archive", commit, PLUGIN], capture_output=True)
    if archive.returncode != 0:
        erreur(f"plugin introuvable au commit {commit} : {archive.stderr.decode(errors='replace').strip()}", 2)
    if dossier.exists():
        shutil.rmtree(dossier)
    dossier.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(dossier)
    racine = dossier / PLUGIN
    if retirer:
        retirer_hooks_du_plugin(racine / "hooks" / "hooks.json")
    return racine


def lancer_claude(claude: str, bras: str, modele: str, effort: str, plafond: float, sid: str,
                  plugin: Path, arbre: Path, consigne: str):
    """Rend (code, sortie, erreurs) ; code None si le délai est dépassé."""
    permission = "bypassPermissions" if os.environ.get("GITHUB_ACTIONS") == "true" else "acceptEdits"
    cmd = [claude, "-p", "--model", modele, "--effort", effort, "--max-budget-usd", str(plafond),
           "--session-id", sid, "--output-format", "json",
           "--setting-sources", "project", "--strict-mcp-config",
           "--permission-mode", permission, "--plugin-dir", str(plugin)]
    if bras == "seul":
        cmd += ["--disallowedTools", *OUTILS_SOUS_AGENT]
    env = {k: v for k, v in os.environ.items() if k not in VARIABLES_RETIREES}
    try:
        r = subprocess.run(cmd, input=consigne, cwd=arbre, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, timeout=DELAI_CLAUDE_S)
    except subprocess.TimeoutExpired as e:
        partiel = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return None, partiel, ""
    return r.returncode, r.stdout, r.stderr


def sortie_json(texte: str):
    try:
        return json.loads(texte)
    except ValueError:
        return None


def message_de_quota(donnees, *textes: str) -> str | None:
    """Le message du service tel quel, si la sortie de claude le porte ; sinon None."""
    candidats = []
    if isinstance(donnees, dict) and isinstance(donnees.get("result"), str):
        candidats.append(donnees["result"])
    for texte in textes:
        candidats.extend(texte.splitlines())
    for candidat in candidats:
        if PHRASE_QUOTA in candidat.lower():
            return candidat.strip()
    return None


def entrees_du_journal(dossier: Path) -> list:
    """Chaque ligne des journaux du dossier, décodée en objet ; une ligne qui ne se décode pas reste du texte brut."""
    entrees = []
    for chemin in sorted(dossier.rglob("*.jsonl")):
        for ligne in chemin.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                entrees.append(json.loads(ligne))
            except ValueError:
                entrees.append(ligne)
    return entrees


def appels_d_outils(entrees: list) -> list[dict]:
    """Les blocs tool_use des messages : seuls les appels faits par un message, jamais un texte qui les cite."""
    appels = []
    for entree in entrees:
        if not isinstance(entree, dict) or not isinstance(entree.get("message"), dict):
            continue
        contenu = entree["message"].get("content")
        if isinstance(contenu, list):
            appels.extend(b for b in contenu if isinstance(b, dict) and b.get("type") == "tool_use")
    return appels


def entree_d_outil(appel: dict) -> dict:
    entree = appel.get("input")
    return entree if isinstance(entree, dict) else {}


def contextes_de_hooks(entrees: list) -> list[str]:
    """Le texte qu'un hook injecte dans le contexte (attachment hook_additional_context), et rien d'autre :
    ni un résultat d'outil, ni la réponse du modèle. Une ligne illisible qui nomme ce type est gardée brute."""
    textes = []
    for entree in entrees:
        if isinstance(entree, str):
            if "hook_additional_context" in entree:
                textes.append(entree)
            continue
        if not isinstance(entree, dict) or entree.get("type") != "attachment":
            continue
        piece = entree.get("attachment")
        if not isinstance(piece, dict) or piece.get("type") != "hook_additional_context":
            continue
        contenu = piece.get("content")
        if isinstance(contenu, str):
            textes.append(contenu)
        elif isinstance(contenu, list):
            textes.extend(c if isinstance(c, str) else json.dumps(c, ensure_ascii=False) for c in contenu)
    return textes


def copier_journal(projets: Path, sid: str, destination: Path) -> bool:
    """Copie le .jsonl de la session et son dossier de sous-agents ; rend False si la session est introuvable."""
    destination.mkdir(parents=True, exist_ok=True)
    trouves = list(projets.rglob(f"{sid}.jsonl"))
    for journal in trouves:
        shutil.copy2(journal, destination / journal.name)
        dossier_sa = journal.parent / sid
        if dossier_sa.is_dir():
            shutil.copytree(dossier_sa, destination / sid, dirs_exist_ok=True)
    return bool(trouves)


def raisons_du_bras(bras: str, quota, code, interrompu: bool, cout, erreur_cout, journal: Path,
                    sid: str, journal_trouve: bool) -> list[str]:
    raisons = []
    if quota:
        raisons.append("refus de quota")
    if code is None:
        raisons.append("délai de 4 h dépassé")
    elif code != 0 and not interrompu and not quota:
        raisons.append(f"claude a rendu le code {code}")
    if not journal_trouve:
        raisons.append("journal de la session introuvable")
    if cout is None:
        raisons.append(f"coût non mesuré : {erreur_cout}")
    if journal_trouve:
        entrees = entrees_du_journal(journal)
        appels = appels_d_outils(entrees)
        if bras == "seul":
            for appel in appels:
                if appel.get("name") in OUTILS_SOUS_AGENT:
                    raisons.append(f"appel de sous-agent (outil {appel.get('name')}) malgré l'interdit")
                if appel.get("name") == "Skill" and entree_d_outil(appel).get("skill") in SKILLS_INTERDITS_AU_SEUL:
                    raisons.append(f"appel du skill {entree_d_outil(appel)['skill']} malgré l'interdit")
            if (journal / sid).is_dir() and any((journal / sid).rglob("*.jsonl")):
                raisons.append("journal de sous-agent présent malgré l'interdit")
            textes_de_hooks = contextes_de_hooks(entrees)
            for marque in TEXTES_DE_HOOKS:
                if any(marque in texte for texte in textes_de_hooks):
                    raisons.append(f"texte injecté par un hook de délégation : {marque}")
        if bras == "cascade":
            if not any(appel.get("name") in OUTILS_SOUS_AGENT and entree_d_outil(appel).get("subagent_type") == RELECTEUR
                       for appel in appels):
                raisons.append(f"aucun appel au relecteur ({RELECTEUR}) : la relecture forcée n'a pas eu lieu")
    return raisons


def mesurer_cout(sid: str, projets: Path):
    """Rend (total_usd, par_role, erreur) : le coût de cout-plan.py pour cette session."""
    r = subprocess.run([sys.executable, str(COUT_PLAN), "--sessions", sid, "--json", "--projets", str(projets)],
                       capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        derniere = (r.stderr.strip().splitlines() or ["(pas de message)"])[-1]
        return None, None, derniere
    donnees = json.loads(r.stdout)
    return donnees["total_usd"], donnees["par_role"], None


def produire_diff(arbre: Path, base: str, destination: Path) -> None:
    subprocess.run(["git", "-C", str(arbre), "add", "-A"], check=True, capture_output=True)
    r = subprocess.run(["git", "-C", str(arbre), "diff", "--cached", "--binary", base, "--",
                        ".", f":(exclude){PLAN_COPIE}"], check=True, capture_output=True)
    destination.write_bytes(r.stdout)


def produire_messages(arbre: Path, base: str, destination: Path) -> None:
    """Les messages de commit du bras (base..HEAD) : le diff seul les perd, or ils portent les lignes Eval-cas:."""
    r = subprocess.run(["git", "-C", str(arbre), "log", "--format=%B", f"{base}..HEAD"], check=True,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    destination.write_text(r.stdout, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = analyser(argv)
    garde_de_depense()

    plan = args.plan.resolve()
    if not (plan / "plan.md").is_file() or not (plan / "base").is_file():
        erreur(f"{plan} : il faut plan.md et base", 2)
    base = (plan / "base").read_text(encoding="utf-8").strip()
    depot = args.depot.resolve()
    commit = resoudre_commit(depot, args.plugin_commit)
    nom, bras, plafond = plan.name, args.bras, args.plafond
    modele, effort = BRAS[bras]
    sid = str(uuid.uuid4())

    sortie_bras = args.sortie.resolve() / nom / bras
    if sortie_bras.exists():
        shutil.rmtree(sortie_bras)
    sortie_bras.mkdir(parents=True)
    plugin = extraire_plugin(depot, commit, args.sortie.resolve() / ".plugins" / f"{commit[:12]}-{bras}",
                             retirer=(bras == "seul"))

    consigne = CONSIGNE_COMMUNE.format(plan=PLAN_COPIE)
    consigne += "\n\n" + (CONSIGNE_SEUL if bras == "seul" else CONSIGNE_CASCADE).format(base=base)

    travail = Path(tempfile.mkdtemp(prefix=f"rejeu-{bras}-"))
    arbre = travail / "arbre"
    try:
        r = subprocess.run(["git", "-C", str(depot), "worktree", "add", "--detach", str(arbre), base],
                           capture_output=True, text=True)
        if r.returncode != 0:
            erreur(f"worktree de rejeu impossible sur {base} : {r.stderr.strip()}", 2)
        shutil.copyfile(plan / "plan.md", arbre / PLAN_COPIE)

        debut = time.monotonic()
        code, sortie, erreurs = lancer_claude(args.claude, bras, modele, effort, plafond, sid, plugin, arbre,
                                              consigne)
        duree = time.monotonic() - debut
        donnees = sortie_json(sortie or "")
        quota = message_de_quota(donnees, sortie or "", erreurs or "")
        interrompu = isinstance(donnees, dict) and donnees.get("subtype") == "error_max_budget_usd"
        if quota:
            print(quota, file=sys.stderr)

        (sortie_bras / "claude.json").write_text(sortie or "", encoding="utf-8")
        journal = sortie_bras / "journal"
        journal_trouve = copier_journal(args.projets.resolve(), sid, journal)
        produire_diff(arbre, base, sortie_bras / "diff.patch")
        produire_messages(arbre, base, sortie_bras / "commits.txt")
        cout, par_role, erreur_cout = mesurer_cout(sid, args.projets.resolve())
    finally:
        subprocess.run(["git", "-C", str(depot), "worktree", "remove", "--force", str(arbre)], capture_output=True)
        shutil.rmtree(travail, ignore_errors=True)

    raisons = raisons_du_bras(bras, quota, code, interrompu, cout, erreur_cout, journal, sid, journal_trouve)
    mesure = {
        "plan": nom, "bras": bras, "modele": modele, "effort": effort, "plafond": plafond,
        "commit_plugin": commit, "session_id": sid, "code_claude": code, "duree_s": round(duree, 1),
        "cout_usd": cout, "erreur_cout": erreur_cout, "par_role": par_role,
        "quota_refuse": quota or False, "interrompu_par_plafond": interrompu,
        "valide": not raisons, "raisons_invalide": raisons,
    }
    (sortie_bras / "mesure.json").write_text(json.dumps(mesure, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    return 3 if quota else 0


if __name__ == "__main__":
    sys.exit(main())
