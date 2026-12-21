#!/usr/bin/env python3
"""Statut hérité d'un plan maître, et état de son lot, calculés depuis les ``Statut`` des plans.

Pourquoi un script : le statut d'un plan maître est dérivé, et un statut dérivé
écrit de tête se périme dès que Benjamin change à la main le statut d'un plan.
Le pilote lit les ``Statut`` actuels des plans du lot (une requête sur la base,
jamais la colonne recopiée dans la page maître) et passe ce script à chaque
événement : ajout d'un plan, changement de statut, clôture.

Usage : statut-maitre.py [--actuel <statut du maître>] <statut> <statut> [<statut> …]
(un argument par plan du lot). ``--actuel`` est le ``Statut`` lu sur la page maître, ``""``
quand la propriété est vide : le script dit alors si le maître est périmé.
Règle : l'ordre est brouillon < en revue < valide < pret < en cours < geste < en attente < a merger <
execute (``execute`` est le seul statut de fin) ; un plan ``archive`` (abandonné ou absorbé) sort du lot :
ignoré du calcul, jamais une erreur, sans quoi un seul plan archivé laissait le maître périmé. ``en attente``
et ``geste`` sont des plans en pause (``geste`` : bloqué par un geste de Benjamin).
Dès qu'un plan est ``en cours``, le maître l'est aussi ; sinon, dès qu'un plan est ``geste``, le
maître l'est ; sinon, dès qu'un plan est ``en attente``, le maître l'est (il ne recule pas : du code
existe) ; sinon il prend le statut du plan le moins avancé. Le lot est ``ferme`` quand le statut est ``a merger`` ou
au-delà (aucun plan ne démarre ni n'avance plus, seules les PR attendent), sinon
``ouvert`` : un plan ne s'ajoute qu'à un lot ouvert.
Sortie : deux lignes, ``statut=<valeur>`` et ``lot=ouvert|ferme`` ; avec ``--actuel``, une
troisième, ``actuel=<valeur lue>``, qui n'apparaît que si elle diffère du statut calculé.
Codes : 4 maître verrouillé (voir plus bas) ; 0 calculé (avec ``--actuel`` : le maître est à jour) ; 3 avec ``--actuel``, le maître
est périmé ou vide, à réécrire dans le tour ; 2 moins de deux plans passés, ou une valeur inconnue (une
valeur accentuée, « prêt », « exécuté », est inconnue : les valeurs sont sans accents).
Un maître à ``execute`` (ou ``archive``, ancien statut) est **verrouillé** : son statut ne revient jamais en arrière.
Avec ``--actuel execute``, le script rend ``statut=execute``, ``lot=ferme`` et ``verrou=1`` ; si le calcul
diffère (un plan non terminé s'est ajouté ou a reculé), code 4 : ne rien réécrire sur ce maître, créer un nouveau maître
(ou laisser le plan seul) pour ce plan.
Bibliothèque standard uniquement.
"""
from __future__ import annotations

import sys

VERROUILLES = ("execute", "archive")
ORDRE = ("brouillon", "en revue", "valide", "pret", "en cours", "geste", "en attente", "a merger", "execute")


def calculer(statuts: list[str]) -> tuple[str, str]:
    demarre = next((s for s in ("en cours", "geste", "en attente") if s in statuts), None)
    statut = demarre or min(statuts, key=ORDRE.index)
    return statut, "ferme" if ORDRE.index(statut) >= ORDRE.index("a merger") else "ouvert"


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    actuel = None
    if args[:1] == ["--actuel"]:
        if len(args) < 2:
            print("--actuel attend le Statut lu sur la page maître (\"\" s'il est vide)", file=sys.stderr)
            return 2
        actuel, args = args[1].strip(), args[2:]
    statuts = [a.strip() for a in args]
    if len(statuts) < 2:
        print("usage : statut-maitre.py <statut> <statut> […] — un plan maître couvre au moins "
              "deux plans", file=sys.stderr)
        return 2
    inconnus = [s for s in statuts if s not in ORDRE and s != "archive"]
    if inconnus:
        print(f"valeur inconnue : {', '.join(repr(s) for s in inconnus)} — valeurs admises : "
              f"{', '.join(ORDRE)}", file=sys.stderr)
        return 2
    statuts = [s for s in statuts if s != "archive"]
    if not statuts:
        print("tous les plans du lot sont archive : plus rien à calculer, le dire à Benjamin",
              file=sys.stderr)
        return 2
    statut, lot = calculer(statuts)
    if actuel in VERROUILLES:
        print(f"statut={actuel}\nlot=ferme\nverrou=1")
        if statut != "execute":
            print(f"verrouille : le maître est à {actuel} et ne recule pas (calcul : {statut}) — "
                  "créer un nouveau maître pour le plan concerné", file=sys.stderr)
            return 4
        return 0
    print(f"statut={statut}\nlot={lot}")
    if actuel is not None and actuel != statut:
        print(f"actuel={actuel}")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
