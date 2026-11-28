#!/usr/bin/env python3
"""Collecte nocturne de l'ombre Sonnet sur une semaine (plan « Relecture de code : une semaine d'ombre Sonnet »).

Chaque nuit, pour les relectures d'Opus faites depuis le début de la semaine :
  1. `extraire_cas.py` lit les journaux de Claude Code et pose les cas rejouables dans
     `$BANC_DONNEES/ombre-semaine/extraction-<jour>/` (il pose puis retire des refs `refs/poc/*` dans les clones) ;
  2. les commits des cas sont rapatriés dans les clones nus `$BANC_DONNEES/depots/<dépôt>.git` ;
  3. le rapport réel d'Opus de chaque cas est rangé en `$BANC_DONNEES/sorties/semaine-opus/<id>.json` ;
  4. `rejouer.py semaine-sonnet claude-sonnet-5-5 medium <plafond restant>` relit les cas non encore joués ;
  5. le coût de chaque cas joué est inscrit dans l'état `$BANC_DONNEES/ombre-semaine/etat.json`.

Un cas déjà joué (présent dans l'état) n'est jamais rejoué. La dépense de la semaine est bornée par PLAFOND (40 $).

Usage :
  ombre_semaine.py --collecte [--dry-run] [--jour AAAA-MM-JJ]

--dry-run : imprime les deux commandes du jour (extraire_cas.py, rejouer.py) et sort sans rien lancer, sans écrire d'état.
Sans --dry-run : lit l'état (le crée s'il manque), collecte, puis écrit l'état.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import banc

PLAFOND = 40.0  # dollars par semaine (décision de Benjamin, Q5)
CLONES = Path.home() / "repos/github/benjaminge73"
BRAS_SONNET = "semaine-sonnet"
BRAS_OPUS = "semaine-opus"
MODELE_SONNET = "claude-sonnet-5-5"
EFFORT = "medium"


def racine() -> Path:
    """Le dossier de la collecte, lu à l'appel : les tests remplacent banc.DONNEES."""
    return banc.DONNEES / "ombre-semaine"


def lancer(argv, cwd=None) -> subprocess.CompletedProcess:
    """Le seul point de sortie vers les sous-processus : les tests le remplacent par un faux."""
    return subprocess.run(argv, cwd=cwd or banc.ICI, capture_output=True, text=True)


def etat_initial(debut: date) -> dict:
    return {"debut": debut.isoformat(), "fin": (debut + timedelta(days=7)).isoformat(), "prolongee": False,
            "joues": {}, "cout_total": 0.0, "phase": "collecte", "pr": None, "verdict": None, "chiffres": None}


def lire_etat() -> dict | None:
    f = racine() / "etat.json"
    return json.loads(f.read_text()) if f.exists() else None


def ecrire_etat(etat: dict) -> None:
    """Écriture atomique : un fichier temporaire, puis remplacement. Une coupure ne laisse pas un état à moitié écrit."""
    f = racine() / "etat.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(etat, ensure_ascii=False, indent=2))
    os.replace(tmp, f)


def identifiant(cas: dict) -> str:
    """Un id stable d'une nuit à l'autre (le numéro de position change à chaque extraction) : date du cas et empreinte
    de son horodatage et de sa plage de commits. Sûr pour un nom de fichier."""
    jour = cas["ts"][:10].replace("-", "")
    empreinte = hashlib.sha256((cas["ts"] + cas["plage"]).encode()).hexdigest()[:10]
    return f"{jour}-{empreinte}"


def cmd_extraire(jour: date, debut: str) -> list[str]:
    return [sys.executable, str(banc.ICI / "extraire_cas.py"), str(racine() / f"extraction-{jour.isoformat()}"),
            "--depuis", debut, "--clones", str(CLONES)]


def cmd_rejouer(jour: date, restant: float) -> list[str]:
    return [sys.executable, str(banc.ICI / "rejouer.py"), BRAS_SONNET, MODELE_SONNET, EFFORT, str(restant),
            "--cas", f"ombre-semaine/cas-{jour.isoformat()}.json", "--liste"]


def _verifier(r: subprocess.CompletedProcess, nom: str) -> None:
    if r.returncode != 0:
        raise RuntimeError(f"{nom} a échoué ({r.returncode}) : {(r.stderr or r.stdout or '').strip()[-400:]}")


def collecter(jour: date, etat: dict, plafond: float, max_cas: int | None = None) -> dict:
    """Une nuit de collecte. Rend l'état mis à jour. `max_cas` borne le nombre de cas du jour envoyés au rejeu."""
    if etat["cout_total"] >= plafond:
        return etat

    dossier = racine() / f"extraction-{jour.isoformat()}"
    _verifier(lancer(cmd_extraire(jour, etat["debut"])), "extraire_cas.py")

    for bundle in sorted((dossier / "bundles").glob("*.bundle")):
        depot = banc.DONNEES / "depots" / (bundle.stem + ".git")
        if not depot.exists():
            depot.parent.mkdir(parents=True, exist_ok=True)
            _verifier(lancer(["git", "init", "--bare", str(depot)]), "git init --bare")
        _verifier(lancer(["git", "--git-dir", str(depot), "fetch", str(bundle),
                          f"+refs/poc/*:refs/poc/{jour.isoformat()}/*"]), "git fetch")

    deja = etat["joues"]
    du_jour = []
    for cas in json.loads((dossier / "cas-rejouables.json").read_text()):
        if identifiant(cas) not in deja:
            du_jour.append({**cas, "id": identifiant(cas)})
    if max_cas is not None:
        du_jour = du_jour[:max_cas]
    if not du_jour:
        return etat

    racine().mkdir(parents=True, exist_ok=True)
    (racine() / f"cas-{jour.isoformat()}.json").write_text(json.dumps(du_jour, ensure_ascii=False))

    opus = banc.DONNEES / "sorties" / BRAS_OPUS
    opus.mkdir(parents=True, exist_ok=True)
    for cas in du_jour:
        (opus / f"{cas['id']}.json").write_text(json.dumps({"result": cas["resultat"]}, ensure_ascii=False))

    r = lancer(cmd_rejouer(jour, plafond - etat["cout_total"]))
    if r.returncode != 0:
        # Un rejeu interrompu n'efface rien : les cas finis ont leur sortie, lue ci-dessous ; le reste repart la nuit suivante.
        print(f"ombre_semaine : rejouer.py a échoué ({r.returncode}), lecture des sorties faites", file=sys.stderr)

    maintenant = datetime.now().isoformat(timespec="seconds")
    for cas in du_jour:
        sortie = banc.DONNEES / "sorties" / BRAS_SONNET / f"{cas['id']}.json"
        if not sortie.exists():
            continue
        d = json.loads(sortie.read_text())
        cout = float(d.get("total_cost_usd") or 0.0)
        entree = {"cout": cout, "fait_le": maintenant}
        if "erreur" in d or d.get("is_error"):
            entree["erreur"] = True
        deja[cas["id"]] = entree
        etat["cout_total"] += cout
    return etat


def construire_parseur() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Collecte nocturne de l'ombre Sonnet sur une semaine.")
    ap.add_argument("--collecte", action="store_true", required=True, help="lancer une nuit de collecte")
    ap.add_argument("--dry-run", action="store_true", help="imprimer les commandes du jour, sans rien lancer")
    ap.add_argument("--jour", type=date.fromisoformat, default=None, help="le jour de la collecte (défaut : aujourd'hui)")
    return ap


def main(argv=None) -> int:
    a = construire_parseur().parse_args(argv)
    jour = a.jour or date.today()
    etat = lire_etat()

    if a.dry_run:
        debut = etat["debut"] if etat else jour.isoformat()
        restant = PLAFOND - etat["cout_total"] if etat else PLAFOND
        print(" ".join(cmd_extraire(jour, debut)))
        print(" ".join(cmd_rejouer(jour, restant)))
        return 0

    try:
        racine().mkdir(parents=True, exist_ok=True)
        etat = collecter(jour, etat or etat_initial(jour), PLAFOND)
        ecrire_etat(etat)
    except RuntimeError as e:
        print(f"ombre_semaine : {e}", file=sys.stderr)
        return 1
    print(f"collecte du {jour.isoformat()} : {len(etat['joues'])} cas joués, {etat['cout_total']:.2f} $ sur {PLAFOND:.0f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
