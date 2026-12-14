#!/usr/bin/env python3
"""Résume les traces d'un run d'évals, une par cas et par passage.

Usage : ``resumer_traces.py --temp <TMPDIR du run> --sortie <dossier>``

Écrit ``<dossier>/traces/<cas>/<passage>.json`` pour chaque passage des rapports, avec :
``{"cas", "passage", "reponse_finale" (4 000 caractères au plus : début et fin conservés,
un marqueur au milieu si elle est coupée),
"outils": [{"nom", "entree" (120 caractères au plus)}]}``. Un passage dont la trace est
absente, illisible ou d'un format inconnu donne ``{"cas", "passage", "illisible": "<raison>"}``.

Disposition d'un run. Chaque passage a son dossier ``<temp>/claude-eval-<aléa>/``,
scellé en mode 000, dont le nom ne dit ni le cas ni le passage ; la trace est
``out/trace.jsonl``. Le rattachement vient donc des rapports JSON du lanceur
(``cases[].arms.with[].tracePath``), que ``evals_ab.py --conserver`` laisse sous
``<temp>/evals-ab-<aléa>/`` : ``base.json`` et ``tete.json``. ``<passage>`` vaut
``<bras>-<n>`` (``tete-1``, ``base-2``) : en ``ab`` et en ``aa`` les deux bras jouent les
mêmes cas. En ``aa``, ``base`` est le premier passage de la tête, ``tete`` le second.
Une base reprise du cache n'a pas été jouée ici : elle n'a ni rapport ni trace.

Format de la trace : supposé, aucune trace réelle n'ayant été lue pour l'écrire. Une
ligne JSON par enregistrement (le flux ``stream-json`` de Claude Code). La réponse finale
est le champ ``result`` du dernier enregistrement ``result`` ; à défaut, le texte du
dernier message ``assistant``. Les lignes non reconnues sont ignorées.

Codes de sortie : 0 (y compris avec des traces illisibles ou aucun rapport), 2 (usage
faux), 3 (un jeton figure dans un résumé : rien n'est écrit, le dossier ``traces``
précédent est supprimé).

Sécurité : rien du contenu n'est écrit sur stdout ni sur stderr, seulement des
compteurs. La valeur de ``CLAUDE_CODE_OAUTH_TOKEN`` n'est jamais affichée.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import sys
from pathlib import Path

REPONSE_MAX = 4000
MARQUEUR_COUPE = "\n[…coupé…]\n"
ENTREE_MAX = 120
BRAS = ("base", "tete")  # les rapports joués ; les « -relance » y sont déjà fusionnés
NOM_JETON = "CLAUDE_CODE_OAUTH_TOKEN"


def _ouvrir(chemin: Path, droits: int) -> None:
    """Ajoute les droits du propriétaire qui manquent (le runner scelle en mode 000)."""
    try:
        mode = chemin.stat().st_mode
        if mode & droits != droits:
            chemin.chmod(mode | droits)
    except OSError:
        pass  # reste fermé : la trace sortira « illisible », dite comme telle


def _desceller(dossier: Path) -> None:
    """Rouvre un dossier de passage et ses sous-dossiers, sans suivre les liens."""
    pile = [dossier]
    while pile:
        courant = pile.pop()
        if courant.is_symlink():
            continue
        _ouvrir(courant, stat.S_IRWXU)
        try:
            with os.scandir(courant) as entrees:
                pile.extend(Path(e.path) for e in entrees if e.is_dir(follow_symlinks=False))
        except OSError:
            continue


def trouver(temp: Path, trace_path: str) -> Path:
    """La trace désignée par le rapport. Lève ``ValueError`` si elle est hors de ``temp``
    ou absente : le rapport ne fait lire aucun autre fichier du runner."""
    voulu = Path(os.path.normpath(trace_path))
    if not voulu.is_relative_to(temp) or voulu == temp:
        raise ValueError("trace hors du TMPDIR du run")
    _desceller(temp / voulu.relative_to(temp).parts[0])
    try:
        reel = Path(os.path.realpath(voulu))
        if not reel.is_relative_to(temp):
            raise ValueError("trace hors du TMPDIR du run")
        if not reel.is_file():
            raise ValueError("trace absente")
    except OSError:
        raise ValueError("trace inaccessible")
    _ouvrir(reel, stat.S_IRUSR)
    return reel


def lire(trace: Path) -> dict:
    """Réponse et outils d'une trace, **non tronqués** (le contrôle du jeton passe avant
    la troncature). Lève ``ValueError`` avec la raison si elle est illisible."""
    try:
        texte = trace.read_text(encoding="utf-8", errors="replace")
    except OSError:
        raise ValueError("lecture impossible")

    resultat = None
    dernier_texte = None
    outils: list[dict] = []
    for ligne in texte.splitlines():
        try:
            objet = json.loads(ligne)
        except (ValueError, RecursionError):
            continue
        if not isinstance(objet, dict):
            continue
        if objet.get("type") == "result" and isinstance(objet.get("result"), str):
            resultat = objet["result"]
            continue
        # Le message est sous « message », ou l'enregistrement est le message lui-même.
        message = objet["message"] if isinstance(objet.get("message"), dict) else objet
        if "assistant" not in (objet.get("type"), message.get("role")):
            continue
        contenu = message.get("content")
        if isinstance(contenu, str):
            contenu = [{"type": "text", "text": contenu}]
        if not isinstance(contenu, list):
            continue
        textes = []
        for bloc in contenu:
            if not isinstance(bloc, dict):
                continue
            if bloc.get("type") == "tool_use":
                entree = bloc.get("input")
                if not isinstance(entree, str):
                    entree = "" if entree is None else json.dumps(entree, ensure_ascii=False)
                outils.append({"nom": str(bloc.get("name", "?")), "entree": entree})
            elif bloc.get("type") == "text" and isinstance(bloc.get("text"), str):
                textes.append(bloc["text"])
        if textes:
            dernier_texte = "".join(textes)

    if resultat is None and dernier_texte is None and not outils:
        raise ValueError("format inconnu : ni réponse ni outil reconnu")
    reponse = resultat if resultat is not None else (dernier_texte or "")
    return {"reponse_finale": reponse, "outils": outils}


def passages_des_rapports(temp: Path):
    """``(cas, passage, tracePath)`` pour chaque passage de chaque rapport sous ``temp``,
    et le nombre de rapports trouvés mais illisibles."""
    passages = []
    illisibles = 0
    comptes: dict[tuple[str, str], int] = {}
    for dossier in sorted(temp.glob("evals-ab-*")):
        for bras in BRAS:
            fichier = dossier / f"{bras}.json"
            if not fichier.is_file():
                continue
            try:
                cas_du_rapport = [
                    (str(cas["name"]), list(cas["arms"]["with"]))
                    for cas in json.loads(fichier.read_text(encoding="utf-8"))["cases"]
                ]
            except (OSError, ValueError, KeyError, TypeError):
                illisibles += 1
                continue
            for nom, joues in cas_du_rapport:
                # Le nom devient un dossier : jamais un chemin.
                cas = re.sub(r"[^A-Za-z0-9_.-]", "_", nom).lstrip(".") or "sans-nom"
                for joue in joues:
                    n = comptes[(cas, bras)] = comptes.get((cas, bras), 0) + 1
                    chemin = joue.get("tracePath") if isinstance(joue, dict) else None
                    passages.append((cas, f"{bras}-{n}", chemin))
    return passages, illisibles


def resumer(temp: Path, cas: str, passage: str, trace_path) -> dict:
    base = {"cas": cas, "passage": passage}
    if not isinstance(trace_path, str) or not trace_path:
        return {**base, "illisible": "pas de tracePath dans le rapport"}
    try:
        return {**base, **lire(trouver(temp, trace_path))}
    except ValueError as erreur:
        return {**base, "illisible": str(erreur)}


def contient_le_jeton(rendus: list[dict]) -> bool:
    valeur = os.environ.get(NOM_JETON, "")
    if not valeur:
        return False
    textes = []
    for rendu in rendus:
        textes.append(rendu.get("reponse_finale", ""))
        for outil in rendu.get("outils", []):
            textes += [outil["nom"], outil["entree"]]
    return any(valeur in t for t in textes)


def couper(texte: str) -> str:
    """Au plus ``REPONSE_MAX`` caractères : le début et la fin gardés, le milieu remplacé
    par ``MARQUEUR_COUPE`` (compris dans les 4 000). La fin porte le bloc « DECOUVERTES: » :
    une coupe en queue le perdrait."""
    if len(texte) <= REPONSE_MAX:
        return texte
    reste = REPONSE_MAX - len(MARQUEUR_COUPE)
    debut = reste // 2
    fin = reste - debut
    return texte[:debut] + MARQUEUR_COUPE + texte[len(texte) - fin:]


def tronquer(rendu: dict) -> dict:
    if "illisible" in rendu:
        return rendu
    return {
        **rendu,
        "reponse_finale": couper(rendu["reponse_finale"]),
        "outils": [{"nom": o["nom"], "entree": o["entree"][:ENTREE_MAX]}
                   for o in rendu["outils"]],
    }


def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parseur.add_argument("--temp", required=True,
                         help="TMPDIR du run (contient claude-eval-* et evals-ab-*)")
    parseur.add_argument("--sortie", required=True, help="dossier où écrire traces/<cas>/<passage>.json")
    args = parseur.parse_args(argv)

    temp = Path(os.path.realpath(args.temp))
    passages, rapports_illisibles = passages_des_rapports(temp) if temp.is_dir() else ([], 0)
    rendus = [resumer(temp, *p) for p in passages]
    dossier_traces = Path(args.sortie) / "traces"
    shutil.rmtree(dossier_traces, ignore_errors=True)

    if contient_le_jeton(rendus):
        print("resumer_traces : jeton trouvé dans un résumé ; aucun résumé écrit "
              "(valeur non affichée).", file=sys.stderr)
        return 3

    for rendu in map(tronquer, rendus):
        cible = dossier_traces / rendu["cas"] / f"{rendu['passage']}.json"
        cible.parent.mkdir(parents=True, exist_ok=True)
        # « replace » : un demi-caractère venu d'une trace ne doit pas faire tomber l'écriture.
        cible.write_text(json.dumps(rendu, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8", errors="replace")

    illisibles = sum(1 for r in rendus if "illisible" in r)
    print(f"resumer_traces : {len(rendus) - illisibles} résumé(s), {illisibles} illisible(s), "
          f"{rapports_illisibles} rapport(s) illisible(s).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
