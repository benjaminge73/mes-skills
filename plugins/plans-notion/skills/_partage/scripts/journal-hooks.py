"""Journal des hooks du plugin plans-notion : ce que chaque hook a décidé, et le bilan de ces décisions.

Deux usages d'un même module :

* ``journaliser(hook, evenement, decision, motif, entree)``, appelée par les hooks
  pendant la session. Ajoute une ligne JSONL au fichier du mois (``AAAA-MM.jsonl``)
  et crée le dossier, rien d'autre. Elle ne lève jamais, n'écrit ni sur stdout ni
  sur stderr, et ne purge rien : une purge ralentirait un hook bloquant.
* ``journal-hooks.py bilan --jours N``, lancée à la main : compte par hook et par
  décision sur les N derniers jours, nomme les hooks déclarés dans
  ``hooks/hooks.json`` qui n'ont aucune ligne sur la période, et efface les mois
  entièrement antérieurs à la date d'il y a six mois. C'est la seule purge.

Les hooks chargent ce module par ``importlib`` et son chemin (le tiret du nom
interdit l'import direct), comme ``refuser_no_verify.py`` charge ``refuser_git_stash.py``.

Dossier : la variable ``PLANS_NOTION_JOURNAL_DIR`` s'il est posé, sinon
``${XDG_STATE_HOME:-~/.local/state}/plans-notion/journal-hooks/``.
"""
from __future__ import annotations

import argparse
import calendar
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DECISIONS = ("refus", "reecriture", "rappel", "retenue", "conservation")
MOTIF_MAX = 200
MOIS_CONSERVES = 6
VARIABLE = "PLANS_NOTION_JOURNAL_DIR"
# Hooks déclarés qui n'écrivent jamais au journal par choix (ils ne décident rien). Le bilan les
# nomme à part, hors « Sans ligne » : la règle de retrait lit cette liste et les prendrait pour candidats.
MUETS_PAR_CHOIX = frozenset({"reindexer_graphe"})
# Le plugin est trois crans au-dessus de ce fichier : skills/_partage/scripts/journal-hooks.py.
HOOKS_JSON = Path(__file__).resolve().parents[3] / "hooks" / "hooks.json"
NOM_FICHIER = re.compile(r"^(\d{4})-(\d{2})\.jsonl$")
MOTIF_RE = re.compile(r"hooks/([A-Za-z0-9_]+)\.py")


def dossier_journal() -> Path:
    """Le dossier du journal, lu à chaque appel (un test ou une session peut changer la variable)."""
    brut = os.environ.get(VARIABLE)
    if brut:
        return Path(brut).expanduser()
    etat = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(etat) / "plans-notion" / "journal-hooks"


def journaliser(hook: str, evenement: str, decision: str, motif: str, entree: dict) -> None:
    """Ajoute une ligne au journal du mois UTC. Ne lève jamais et n'écrit rien sur stdout ni stderr.

    ``entree`` est le JSON que Claude Code remet au hook ; seuls ``session_id`` et
    ``agent_id`` en sont lus, et une entrée qui n'est pas un dict laisse les deux à null.
    """
    try:
        maintenant = datetime.now(timezone.utc)
        session = agent = None
        if isinstance(entree, dict):
            session = entree.get("session_id")
            agent = entree.get("agent_id")
        enregistrement = {
            "date": maintenant.isoformat(timespec="seconds"),
            "hook": hook,
            "evenement": evenement,
            "decision": decision,
            "session": session,
            "agent": agent,
            "motif": str(motif)[:MOTIF_MAX],
        }
        dossier = dossier_journal()
        dossier.mkdir(parents=True, exist_ok=True)
        with (dossier / f"{maintenant:%Y-%m}.jsonl").open("a", encoding="utf-8") as sortie:
            sortie.write(json.dumps(enregistrement, ensure_ascii=False) + "\n")
    except Exception:
        # Un journal cassé ne doit ni bloquer le hook ni parler à Claude Code.
        return


def _fichiers_du_mois(dossier: Path) -> list[Path]:
    if not dossier.is_dir():
        return []
    return [f for f in sorted(dossier.iterdir()) if NOM_FICHIER.match(f.name) and f.is_file()]


def _enregistrements(dossier: Path):
    """Chaque ligne lisible, dans l'ordre des fichiers. Une ligne cassée est sautée, pas une erreur."""
    for fichier in _fichiers_du_mois(dossier):
        for ligne in fichier.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                enregistrement = json.loads(ligne)
            except ValueError:
                continue
            if isinstance(enregistrement, dict):
                yield enregistrement


def _date_de(enregistrement: dict) -> datetime | None:
    brut = enregistrement.get("date")
    if not isinstance(brut, str):
        return None
    try:
        quand = datetime.fromisoformat(brut)
    except ValueError:
        return None
    if quand.tzinfo is None:
        quand = quand.replace(tzinfo=timezone.utc)
    return quand


def compter(dossier: Path, depuis: datetime) -> dict[str, dict[str, int]]:
    """Par hook : le nombre par décision et le total, pour les lignes datées de ``depuis`` à maintenant."""
    compte: dict[str, dict[str, int]] = {}
    for enregistrement in _enregistrements(dossier):
        quand = _date_de(enregistrement)
        hook = enregistrement.get("hook")
        if quand is None or quand < depuis or not isinstance(hook, str):
            continue
        ligne = compte.setdefault(hook, {"total": 0, **{d: 0 for d in DECISIONS}})
        ligne["total"] += 1
        decision = enregistrement.get("decision")
        if decision in DECISIONS:
            ligne[decision] += 1
    return compte


def hooks_declares() -> set[str]:
    """Noms des scripts de ``hooks.json`` sans extension, lus sur les champs ``command`` seulement."""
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
    return {m.group(1) for c in commandes for m in MOTIF_RE.finditer(c)}


def _il_y_a_six_mois(aujourd_hui: date) -> date:
    """La même date, six mois plus tôt (jour ramené au dernier du mois s'il le faut)."""
    index = aujourd_hui.year * 12 + (aujourd_hui.month - 1) - MOIS_CONSERVES
    annee, mois = divmod(index, 12)
    mois += 1
    return date(annee, mois, min(aujourd_hui.day, calendar.monthrange(annee, mois)[1]))


def purger(dossier: Path, aujourd_hui: date) -> list[str]:
    """Efface les mois dont le dernier jour est antérieur à la date d'il y a six mois. Rend les noms effacés."""
    seuil = _il_y_a_six_mois(aujourd_hui)
    effaces: list[str] = []
    for fichier in _fichiers_du_mois(dossier):
        annee, mois = (int(x) for x in NOM_FICHIER.match(fichier.name).groups())
        if not 1 <= mois <= 12:
            continue
        dernier_jour = date(annee, mois, calendar.monthrange(annee, mois)[1])
        if dernier_jour < seuil:
            try:
                fichier.unlink()
            except OSError:
                continue
            effaces.append(fichier.name)
    return effaces


def bilan(jours: int) -> str:
    """Le texte du bilan. Compte d'abord, puis purge : une purge ne change pas ce qui est compté."""
    dossier = dossier_journal()
    maintenant = datetime.now(timezone.utc)
    depuis = maintenant - timedelta(days=jours)
    compte = compter(dossier, depuis)
    effaces = purger(dossier, maintenant.date())

    lignes = [f"Journal des hooks : {jours} derniers jours (depuis {depuis:%Y-%m-%d} UTC)"]
    if compte:
        largeur = max(len("hook"), *(len(h) for h in compte))
        lignes.append("  ".join(["hook".ljust(largeur), *(d.ljust(12) for d in DECISIONS), "total"]))
        for hook in sorted(compte):
            ligne = compte[hook]
            lignes.append("  ".join([hook.ljust(largeur),
                                     *(str(ligne[d]).ljust(12) for d in DECISIONS),
                                     str(ligne["total"])]))
    else:
        lignes.append("(aucune ligne sur la période)")

    try:
        declares = hooks_declares()
    except (OSError, ValueError) as erreur:
        lignes.append(f"hooks.json illisible ({erreur}) : hooks déclarés non vérifiés")
    else:
        muets = sorted(declares & MUETS_PAR_CHOIX)
        absents = sorted(declares - set(compte) - MUETS_PAR_CHOIX)
        lignes.append("Sans ligne sur la période :" if absents else "Sans ligne sur la période : aucun")
        lignes.extend(f"  {hook}" for hook in absents)
        if muets:
            lignes.append("Muets par choix, hors bilan : " + ", ".join(muets))

    if effaces:
        lignes.append("Mois effacés (plus de six mois) : " + ", ".join(effaces))
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description="Journal des hooks plans-notion.")
    sous = parseur.add_subparsers(dest="commande", required=True)
    cmd_bilan = sous.add_parser("bilan", help="compte les décisions et purge les mois de plus de six mois")
    cmd_bilan.add_argument("--jours", type=int, default=7, help="taille de la période en jours (défaut : 7)")
    args = parseur.parse_args(argv)
    if args.jours < 1:
        parseur.error("--jours doit être au moins 1")
    print(bilan(args.jours))
    return 0


if __name__ == "__main__":
    sys.exit(main())
