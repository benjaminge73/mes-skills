#!/usr/bin/env python3
"""Lire et tenir les bases Notion de travail, sans dépendre d'un client.

Le skill ``plan-notion`` appelait des outils MCP par leur nom : impossible de
le rejouer hors des hôtes qui exposent ces outils (Claude Code avec les
connecteurs claude.ai, par exemple, et rien du tout quand une source d'auth
tierce — DeepSeek — prend le dessus). Ce script coupe ce lien : il parle à
Notion par la CLI Composio, que tout agent sachant lancer une commande peut
appeler.

Ce que le script garantit, et qui compte plus que ses commandes :

* **Deux bases, pas une de plus.** ``plans`` (base « Plans Claude ») et
  ``restes`` (base « Restes »). Toute autre base est refusée avant le moindre
  appel réseau, et une page qui n'appartient pas à l'une des deux ne s'écrit
  pas — même si elle a été lue par ailleurs.
* **Les gestes d'un plan, pas ceux d'un pilotage d'applications.** Chercher,
  lire (markdown, blocs, commentaires), créer, ajouter du journal, changer le
  statut, remplacer un passage. Aucun archivage, aucune suppression, aucun
  autre outil Composio — même si le modèle le demande.

Usage :
    plans.py lister plans [--limite 20]
    plans.py chercher "quota épuisé" [--limite 10]
    plans.py lire <page_id>
    plans.py blocs <page_id> [--limite 100]
    plans.py commentaires <page_id>
    plans.py creer plans --titre "..." [--markdown "..." | --markdown-fichier F]
    plans.py journal <page_id> --ligne "..." [--ligne "..."]
    plans.py statut <page_id> --statut "en cours" [--date 2026-12-03]
    plans.py remplacer <page_id> --ancien "texte exact" --nouveau "texte" [--tout]

Variables :
    PLANS_COMPTE      identifiant de la connexion Notion (défaut : la
                      connexion active de Benjamin).
    PLANS_COMPOSIO    binaire Composio à appeler (défaut : ``composio``).

Codes de sortie :
    0  fait ;
    2  base inconnue ;
    3  page hors des bases autorisées ;
    4  appel Composio en échec (message d'erreur sur la sortie d'erreur).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

BASES: dict[str, str] = {
    "plans": "8a199647-ad88-4424-8f66-844782861080",
    "restes": "41ab8cc8-aa1d-8107-aeee-c751df2d8a73",
}

COMPTE_DEFAUT = "ca_MLhNJBuWOTYn"
COMPOSIO_DEFAUT = "composio"

SLUGS_AUTORISES = frozenset(
    {
        "NOTION_QUERY_DATABASE_WITH_FILTER",
        "NOTION_SEARCH_NOTION_PAGE",
        "NOTION_GET_PAGE_MARKDOWN",
        "NOTION_FETCH_BLOCK_CONTENTS",
        "NOTION_FETCH_COMMENTS",
        "NOTION_CREATE_NOTION_PAGE",
        "NOTION_ADD_PAGE_CONTENT",
        "NOTION_UPDATE_PAGE_MARKDOWN",
        "NOTION_UPDATE_ROW_DATABASE",
        # Lecture seule, uniquement pour vérifier à quelle base appartient une page.
        "NOTION_FETCH_ROW",
    }
)

SORTIE_BASE_INCONNUE = 2
SORTIE_PAGE_HORS_BASE = 3
SORTIE_APPEL_ECHOUE = 4


class Echec(Exception):
    """Un appel Composio a échoué, ou la réponse est inexploitable."""


def _normaliser(identifiant: str) -> str:
    """Rend un UUID Notion sous sa forme à tirets, pour comparer sans piège."""
    brut = str(identifiant).replace("-", "").strip()
    if len(brut) != 32:
        return str(identifiant).strip()
    return f"{brut[:8]}-{brut[8:12]}-{brut[12:16]}-{brut[16:20]}-{brut[20:]}"


def identifiant_base(nom: str) -> str:
    """Rend l'identifiant de la base autorisée, ou sort en code 2."""
    base = nom.strip().lower()
    if base not in BASES:
        connues = ", ".join(sorted(BASES))
        print(
            f"Base inconnue : « {nom} ». Bases autorisées : {connues}.",
            file=sys.stderr,
        )
        raise SystemExit(SORTIE_BASE_INCONNUE)
    return BASES[base]


def _lire_sortie(charge: dict[str, Any]) -> Any:
    """Rend la donnée utile, y compris quand Composio a stocké la réponse en fichier.

    Une grosse réponse part dans le fichier ``outputFilePath``, et ce fichier contient
    l'enveloppe complète (``successful``, ``data``, ``error``) : on en sort ``data``, et
    une enveloppe en échec devient une erreur. Un fichier qui contient directement la
    donnée, sans ``successful``, est rendu tel quel. Un fichier annoncé mais absent, ou
    illisible, sans ``data`` en ligne, est un échec : jamais une donnée vide.
    """
    chemin = charge.get("outputFilePath")
    if chemin and os.path.exists(chemin):
        try:
            with open(chemin, encoding="utf-8") as flux:
                contenu = json.load(flux)
        except (OSError, ValueError) as erreur:
            raise Echec(f"fichier de sortie illisible ({chemin}) : {erreur}") from erreur
        if isinstance(contenu, dict) and "successful" in contenu:
            if not contenu.get("successful"):
                raise Echec(
                    f"échec rangé dans le fichier de sortie : "
                    f"{contenu.get('error') or 'échec sans message'}"
                )
            return contenu.get("data")
        return contenu
    if chemin and charge.get("data") is None:
        raise Echec(f"fichier de sortie introuvable ({chemin}) et aucune donnée en ligne")
    return charge.get("data")


def appeler(slug: str, charge: dict[str, Any], compte: str | None = None) -> Any:
    """Appelle un outil Composio autorisé et rend sa donnée.

    Refuse tout slug hors de ``SLUGS_AUTORISES`` : c'est la barrière qui empêche
    une session pilotée par un modèle d'élargir son accès aux autres apps.
    """
    if slug not in SLUGS_AUTORISES:
        raise Echec(f"outil hors liste blanche : {slug}")

    binaire = os.environ.get("PLANS_COMPOSIO", COMPOSIO_DEFAUT)
    connexion = compte or os.environ.get("PLANS_COMPTE", COMPTE_DEFAUT)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
        json.dump(charge, tmp, ensure_ascii=False)
        chemin_charge = tmp.name

    try:
        commande = [
            binaire,
            "execute",
            slug,
            "--account",
            connexion,
            "-d",
            f"@{chemin_charge}",
        ]
        resultat = subprocess.run(
            commande,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    finally:
        os.unlink(chemin_charge)

    if resultat.returncode != 0:
        raise Echec(
            f"{slug} a échoué (code {resultat.returncode}) : "
            f"{(resultat.stderr or resultat.stdout).strip()[:500]}"
        )

    try:
        depart = resultat.stdout.index("{")
        charge_reponse = json.loads(resultat.stdout[depart : resultat.stdout.rindex("}") + 1])
    except (ValueError, json.JSONDecodeError) as erreur:
        raise Echec(f"réponse illisible de {slug} : {erreur}") from erreur

    if not charge_reponse.get("successful"):
        raise Echec(f"{slug} : {charge_reponse.get('error') or 'échec sans message'}")
    return _lire_sortie(charge_reponse)


def verifier_page(page_id: str) -> str:
    """Rend l'identifiant normalisé d'une page qui appartient à une base autorisée."""
    page = _normaliser(page_id)
    try:
        donnees = appeler("NOTION_FETCH_ROW", {"page_id": page})
    except Echec as erreur:
        raise Echec(f"page illisible ({page}) : {erreur}") from erreur

    parent = (donnees or {}).get("parent") or {}
    base = _normaliser(parent.get("database_id") or "")
    if base not in {_normaliser(v) for v in BASES.values()}:
        print(
            f"Page {page} hors des bases autorisées : rien n'a été écrit.",
            file=sys.stderr,
        )
        raise SystemExit(SORTIE_PAGE_HORS_BASE)
    return page


def titre_de(page: dict[str, Any]) -> str:
    """Extrait un titre lisible d'une ligne Notion, sans supposer sa propriété."""
    proprietes = page.get("properties") or {}
    for valeur in proprietes.values():
        if isinstance(valeur, dict) and valeur.get("type") == "title":
            morceaux = valeur.get("title") or []
            return "".join(m.get("plain_text", "") for m in morceaux) or "(sans titre)"
    return page.get("title") or "(sans titre)"


def commande_lister(arguments: argparse.Namespace) -> int:
    base = identifiant_base(arguments.base)
    donnees = appeler(
        "NOTION_QUERY_DATABASE_WITH_FILTER",
        {"database_id": base, "page_size": arguments.limite},
    )
    lignes = (donnees or {}).get("results") or []
    for ligne in lignes:
        print(f"{_normaliser(ligne.get('id', ''))}\t{titre_de(ligne)}")
    if not lignes:
        print("(aucune ligne)")
    return 0


def commande_lire(arguments: argparse.Namespace) -> int:
    donnees = appeler("NOTION_GET_PAGE_MARKDOWN", {"page_id": arguments.page_id})
    # Une réponse sans texte doit échouer ici, jamais rendre une ligne vide avec le code 0.
    if not isinstance(donnees, dict) or not isinstance(donnees.get("markdown"), str):
        raise Echec("réponse de NOTION_GET_PAGE_MARKDOWN sans texte markdown (forme inattendue)")
    if arguments.json:
        print(json.dumps(donnees, ensure_ascii=False, indent=2))
    else:
        print(donnees["markdown"])
    return 0


def commande_chercher(arguments: argparse.Namespace) -> int:
    donnees = appeler(
        "NOTION_SEARCH_NOTION_PAGE", {"query": arguments.texte, "page_size": arguments.limite}
    )
    lignes = (donnees or {}).get("results") or []
    for ligne in lignes:
        print(f"{_normaliser(ligne.get('id', ''))}\t{titre_de(ligne)}")
    if not lignes:
        print("(aucun résultat)")
    return 0


def commande_blocs(arguments: argparse.Namespace) -> int:
    """Rend les blocs d'une page : c'est là que vivent les ancres des titres."""
    donnees = appeler(
        "NOTION_FETCH_BLOCK_CONTENTS",
        {"block_id": arguments.page_id, "page_size": arguments.limite},
    )
    print(json.dumps(donnees, ensure_ascii=False, indent=2))
    return 0


def commande_commentaires(arguments: argparse.Namespace) -> int:
    donnees = appeler("NOTION_FETCH_COMMENTS", {"page_id": arguments.page_id})
    print(json.dumps(donnees, ensure_ascii=False, indent=2))
    return 0


def commande_creer(arguments: argparse.Namespace) -> int:
    base = identifiant_base(arguments.base)
    if arguments.markdown_fichier:
        markdown = Path(arguments.markdown_fichier).read_text(encoding="utf-8")
    else:
        markdown = arguments.markdown or ""
    charge: dict[str, Any] = {"parent_id": base, "title": arguments.titre}
    if markdown:
        charge["markdown"] = markdown
    donnees = appeler("NOTION_CREATE_NOTION_PAGE", charge) or {}
    page = _normaliser(donnees.get("id", ""))
    print(page)
    if donnees.get("url"):
        print(donnees["url"])
    return 0


def commande_journal(arguments: argparse.Namespace) -> int:
    page = verifier_page(arguments.page_id)
    for ligne in arguments.ligne:
        # Notion plafonne un bloc de texte à 2000 caractères.
        for debut in range(0, len(ligne), 1900):
            appeler(
                "NOTION_ADD_PAGE_CONTENT",
                {"parent_block_id": page, "content_block": {"content": ligne[debut : debut + 1900]}},
            )
    print(page)
    return 0


def commande_remplacer(arguments: argparse.Namespace) -> int:
    """Remplace un passage exact d'une page des deux bases, sans jamais supprimer."""
    page = verifier_page(arguments.page_id)
    mise_a_jour = {
        "old_str": arguments.ancien,
        "new_str": arguments.nouveau,
        "replace_all_matches": bool(arguments.tout),
    }
    appeler(
        "NOTION_UPDATE_PAGE_MARKDOWN",
        {
            "page_id": page,
            "type": "update_content",
            "update_content": {
                "content_updates": [mise_a_jour],
                # Une suppression de sous-page n'est pas un geste de plan.
                "allow_deleting_content": False,
            },
        },
    )
    print(page)
    return 0


def commande_statut(arguments: argparse.Namespace) -> int:
    page = verifier_page(arguments.page_id)
    proprietes: list[dict[str, Any]] = [
        {"name": "Statut", "type": "select", "value": arguments.statut}
    ]
    if arguments.date:
        proprietes.append({"name": "Date execution", "type": "date", "value": arguments.date})
    appeler("NOTION_UPDATE_ROW_DATABASE", {"row_id": page, "properties": proprietes})
    print(page)
    return 0


def construire_analyseur() -> argparse.ArgumentParser:
    analyseur = argparse.ArgumentParser(
        prog="plans.py",
        description="Lire et tenir les bases « Plans Claude » et « Restes » via Composio.",
    )
    sous = analyseur.add_subparsers(dest="commande", required=True)

    lister = sous.add_parser("lister", help="lister les lignes d'une base")
    lister.add_argument("base", help="plans ou restes")
    lister.add_argument("--limite", type=int, default=20)
    lister.set_defaults(action=commande_lister)

    lire = sous.add_parser("lire", help="afficher une page en markdown")
    lire.add_argument("page_id")
    lire.add_argument("--json", action="store_true")
    lire.set_defaults(action=commande_lire)

    chercher = sous.add_parser("chercher", help="chercher une page ou une base par son titre")
    chercher.add_argument("texte")
    chercher.add_argument("--limite", type=int, default=10)
    chercher.set_defaults(action=commande_chercher)

    blocs = sous.add_parser("blocs", help="lister les blocs d'une page, avec leurs identifiants")
    blocs.add_argument("page_id")
    blocs.add_argument("--limite", type=int, default=100)
    blocs.set_defaults(action=commande_blocs)

    commentaires = sous.add_parser("commentaires", help="lire les commentaires d'une page")
    commentaires.add_argument("page_id")
    commentaires.set_defaults(action=commande_commentaires)

    creer = sous.add_parser("creer", help="créer une page dans une base")
    creer.add_argument("base", help="plans ou restes")
    creer.add_argument("--titre", required=True)
    creer.add_argument("--markdown")
    creer.add_argument("--markdown-fichier")
    creer.set_defaults(action=commande_creer)

    journal = sous.add_parser("journal", help="ajouter des lignes à une page")
    journal.add_argument("page_id")
    journal.add_argument("--ligne", action="append", required=True)
    journal.set_defaults(action=commande_journal)

    statut = sous.add_parser("statut", help="changer le statut d'une ligne")
    statut.add_argument("page_id")
    statut.add_argument("--statut", required=True)
    statut.add_argument("--date")
    statut.set_defaults(action=commande_statut)

    remplacer = sous.add_parser("remplacer", help="remplacer un passage exact d'une page")
    remplacer.add_argument("page_id")
    remplacer.add_argument("--ancien", required=True)
    remplacer.add_argument("--nouveau", required=True)
    remplacer.add_argument("--tout", action="store_true")
    remplacer.set_defaults(action=commande_remplacer)

    return analyseur


def principal(argv: list[str] | None = None) -> int:
    arguments = construire_analyseur().parse_args(argv)
    try:
        return arguments.action(arguments)
    except Echec as erreur:
        print(f"Échec : {erreur}", file=sys.stderr)
        return SORTIE_APPEL_ECHOUE


if __name__ == "__main__":
    raise SystemExit(principal())
