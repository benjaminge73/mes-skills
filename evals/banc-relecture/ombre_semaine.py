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

Le cron (`--cron`, un passage toutes les heures) enchaîne les phases selon l'état : `collecte` (une nuit par jour, après
3 h, jusqu'à `fin`), puis `bilan` (les deux passages de juge sur chaque étape, puis la décision de Q3), puis `pr`
(ouverture de la PR de bascule, suivi, réinstallation), puis `fini`. Chaque passage tient dans 2 700 s : la collecte et
le bilan reprennent là où le passage précédent s'est arrêté. La sortie standard est le message du passage : `[SILENT]`,
sauf l'annonce une fois (décision, PR bloquée, PR mergée) et le texte d'un quota, une seule fois.

Usage :
  ombre_semaine.py --collecte [--dry-run] [--jour AAAA-MM-JJ]
  ombre_semaine.py --cron

--dry-run : imprime les deux commandes du jour (extraire_cas.py, rejouer.py) et sort sans rien lancer, sans écrire d'état.
Sans --dry-run : lit l'état (le crée s'il manque), collecte, puis écrit l'état.
--cron : un passage du cron ; imprime son message et sort son code (1 pour une erreur réelle).
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import banc
import bascule_relecteur as bf
import bilan_sonnet as bs
import boucle_liste as bl

PLAFOND = 40.0  # dollars par semaine (décision de Benjamin, Q5)
RESERVE_JUGE = 5.0  # dollars réservés au juge dans le plafond : la collecte s'arrête à PLAFOND - RESERVE_JUGE
CLONES = Path.home() / "repos/github/benjaminge73"
BRAS_SONNET = "semaine-sonnet"
BRAS_OPUS = "semaine-opus"
MODELE_SONNET = "claude-sonnet-5-5"
EFFORT = "medium"

# Le cron est coupé à 3 600 s. Chaque passage vise 2 700 s, et ne démarre une tâche que si elle peut finir dans le temps
# qui reste : un cas de rejeu dure au plus 1 800 s (son délai), un jugement 600 s (le délai du juge).
VARIABLE_MENTION = "OMBRE_SONNET_MENTION"  # la mention Slack, fournie par l'enveloppeur du cron (dépôt privé)
SILENCE = "[SILENT]"
LOT = 1  # cas par lot de rejeu : un lot = un cas, qui dure au plus le délai d'un cas (CAS_MAX_S)
BUDGET_PASSAGE_S = 2700.0
CAS_MAX_S = 1800.0
JUGEMENT_MAX_S = 600.0
BUDGET_LOT_S = BUDGET_PASSAGE_S - CAS_MAX_S  # un lot ne démarre que si moins de 900 s se sont écoulées
BUDGET_JUGEMENT_S = BUDGET_PASSAGE_S - JUGEMENT_MAX_S  # un jugement ne démarre que si moins de 2 100 s se sont écoulées
HEURE_COLLECTE = 3  # la collecte d'une nuit ne tourne qu'à partir de 3 h
ESSAIS_JUGEMENT = 3  # un jugement illisible trois fois de suite : l'étape sort du bilan
DELAI_PR_H = 24  # une PR de bascule non mergée après ce délai est annoncée bloquée
ESSAIS_REJEU = 3  # un cas seul dans son lot, sans sortie trois fois de suite (échec non quota) : il sort de la tête de file
JOURS_PERDUS_MAX = 14  # le report de fin accordé aux nuits arrêtées par un quota, au plus, en jours
RE_QUOTA_SERVICE = re.compile(r"\b402\b|out of extra usage|plafond de dépense|spending (?:cap|limit)|usage limit", re.I)
RE_IDENTIFIANT_CAS = re.compile(r"\b\d{8}-[0-9a-f]{10}\b")  # l'id d'un cas (date et empreinte, voir `identifiant`)
RE_HEXA = re.compile(r"\b[0-9a-f]{7,40}\b", re.I)  # un SHA
RE_NUMERO_LIGNE = re.compile(r"\b(?:ligne|line)\s*\d+\b", re.I)


def racine() -> Path:
    """Le dossier de la collecte, lu à l'appel : les tests remplacent banc.DONNEES."""
    return banc.DONNEES / "ombre-semaine"


def lancer(argv, cwd=None) -> subprocess.CompletedProcess:
    """Le seul point de sortie vers les sous-processus : les tests le remplacent par un faux."""
    return subprocess.run(argv, cwd=cwd or banc.ICI, capture_output=True, text=True)


def horloge() -> float:
    """Le temps écoulé, monotone : le budget d'un passage se mesure là. Les tests le remplacent."""
    return time.monotonic()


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


def est_quota(texte) -> bool:
    """Le texte d'un service dit-il un quota ? `402` ne compte que seul (`\\b402\\b`) ; les identifiants de cas, les SHA et
    les numéros de ligne sont retirés avant la recherche, pour qu'un « 402 » qui s'y trouve ne passe pas pour un quota."""
    nettoye = RE_NUMERO_LIGNE.sub(" ", RE_HEXA.sub(" ", RE_IDENTIFIANT_CAS.sub(" ", str(texte))))
    return bool(RE_QUOTA_SERVICE.search(nettoye))


def _texte_opus(resultat):
    """Le rapport d'Opus tel que le juge le lit. Une remise sérialisée (un JSON `{"message": "..."}`, la forme de l'envoi du
    sous-agent) est rangée par son message : sinon le juge reconnaîtrait Opus à la forme. Sinon, le texte tel quel."""
    try:
        d = json.loads(resultat)
    except (TypeError, ValueError):
        return resultat
    if isinstance(d, dict) and isinstance(d.get("message"), str):
        return d["message"]
    return resultat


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
    etat.setdefault("essais", {})
    avant = set(deja)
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
        (opus / f"{cas['id']}.json").write_text(json.dumps({"result": _texte_opus(cas["resultat"])}, ensure_ascii=False))

    r = lancer(cmd_rejouer(jour, plafond - etat["cout_total"]))
    if r.returncode != 0:
        # Un rejeu interrompu n'efface rien : les cas finis ont leur sortie, lue ci-dessous ; le reste repart la nuit suivante.
        print(f"ombre_semaine : rejouer.py a échoué ({r.returncode}), lecture des sorties faites", file=sys.stderr)

    maintenant = datetime.now().isoformat(timespec="seconds")
    sans_sortie = []
    for cas in du_jour:
        sortie = banc.DONNEES / "sorties" / BRAS_SONNET / f"{cas['id']}.json"
        if not sortie.exists():
            sans_sortie.append(cas["id"])
            continue
        d = json.loads(sortie.read_text())
        cout = float(d.get("total_cost_usd") or 0.0)
        entree = {"cout": cout, "fait_le": maintenant}
        if "erreur" in d or d.get("is_error"):
            entree["erreur"] = True
        deja[cas["id"]] = entree
        # `essais` sert aussi au bilan (jugements) : un cas joué n'en garde pas, sinon ses échecs de rejeu s'ajouteraient.
        etat["essais"].pop(cas["id"], None)
        etat["cout_total"] += cout
    if r.returncode != 0 and sans_sortie:
        _echec_du_rejeu(etat, r, du_jour, sans_sortie, avant, maintenant)
    return etat


def _echec_du_rejeu(etat: dict, r: subprocess.CompletedProcess, du_jour: list, sans_sortie: list, avant: set,
                    maintenant: str) -> None:
    """`rejouer.py` a échoué et des cas du lot n'ont pas de sortie : lève RuntimeError, la collecte du jour n'est pas
    déclarée faite. Un quota n'est pas un essai (son cas repart quand le quota reviendra). Un cas seul dans son lot compte
    un essai ; au troisième, il entre dans `joues` en erreur, coût 0, et ne reste plus en tête de file. L'état est écrit
    avant de lever."""
    texte = r.stderr or r.stdout or ""
    ligne = _retirer_quota(etat, avant)
    if ligne or est_quota(texte):
        ecrire_etat(etat)
        raise RuntimeError(ligne or _ligne_quota(texte))
    if len(du_jour) == 1:
        id_ = du_jour[0]["id"]
        etat["essais"][id_] = etat["essais"].get(id_, 0) + 1
        if etat["essais"][id_] >= ESSAIS_REJEU:
            etat["joues"][id_] = {"cout": 0.0, "fait_le": maintenant, "erreur": True}
    ecrire_etat(etat)
    ids = ", ".join(sans_sortie)
    raise RuntimeError(bl.une_ligne(f"rejouer.py a échoué ({r.returncode}) sans sortie pour {ids} : {texte.strip()[-400:]}"))


# --- Le cron : un passage, une phase, un message ------------------------------------------------------------------------

class _QuotaAtteint(Exception):
    """Un service a refusé pour quota (402, plafond de dépense) : le passage s'arrête, la ligne du service est gardée."""

    def __init__(self, ligne: str):
        super().__init__(ligne)
        self.ligne = ligne


def plafond_de(etat: dict) -> float:
    """Le plafond de la semaine : 40 $, 80 $ une fois la fin prolongée (Q5)."""
    return PLAFOND * 2 if etat.get("prolongee") else PLAFOND


def _completer(etat: dict) -> dict:
    """Les clés du cron, ajoutées à un état qui les ignore (un état écrit avant elles, ou à la main)."""
    etat.setdefault("exclus", [])
    etat.setdefault("juges", [])
    etat.setdefault("essais", {})
    etat.setdefault("collecte_faite", None)
    etat.setdefault("quota_signale", False)
    etat.setdefault("pr", None)
    etat.setdefault("date_bascule", None)
    etat.setdefault("pr_ouverte_le", None)
    etat.setdefault("chiffres", None)
    etat.setdefault("jours_perdus", [])
    return etat


def _nombre(x: float, decimales: int = 1) -> str:
    return f"{x:.{decimales}f}".replace(".", ",")


def _compte(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else _nombre(x)


def _ligne_quota(texte) -> str:
    """La ligne du service qui porte le motif de quota, telle quelle (sur une seule ligne)."""
    for ligne in str(texte).splitlines():
        if est_quota(ligne):
            return bl.une_ligne(ligne)
    return bl.une_ligne(texte)


def _retirer_quota(etat: dict, avant: set) -> str | None:
    """Parmi les cas nouveaux du lot, ceux que le service a refusés pour quota : retirés de `joues` (ils seront rejoués
    quand le quota reviendra), leur sortie supprimée (sinon `rejouer.py` ne les rejouerait pas), leur coût retiré du total
    (il sera compté au rejeu). Rend la ligne du service, ou None."""
    ligne = None
    for id_ in sorted(set(etat["joues"]) - avant):
        sortie = banc.DONNEES / "sorties" / BRAS_SONNET / f"{id_}.json"
        if not sortie.exists():
            continue
        d = json.loads(sortie.read_text())
        if not ("erreur" in d or d.get("is_error")):
            continue
        brut = f"{d.get('erreur') or ''}\n{d.get('result') or ''}"
        if not est_quota(brut):
            continue
        entree = etat["joues"].pop(id_)
        etat["cout_total"] -= entree["cout"]
        sortie.unlink()
        ligne = ligne or _ligne_quota(brut)
    return ligne


def _collecter_jour(jour: date, etat: dict, debut: float) -> bool:
    """Lots de collecte jusqu'à un lot qui n'ajoute rien (True : la collecte du jour est finie) ou jusqu'au budget
    (False : le passage suivant reprend). Met `etat` à jour et l'écrit après chaque lot. Un quota lève _QuotaAtteint."""
    plafond = plafond_de(etat) - RESERVE_JUGE
    while True:
        if horloge() - debut >= BUDGET_LOT_S:
            return False
        avant = set(etat["joues"])
        try:
            collecter(jour, etat, plafond, max_cas=LOT)
        except RuntimeError as e:
            if est_quota(str(e)):
                raise _QuotaAtteint(_ligne_quota(e)) from e
            raise
        ligne = _retirer_quota(etat, avant)
        if ligne:
            raise _QuotaAtteint(ligne)
        etat["quota_signale"] = False  # un lot réussi : un prochain quota sera de nouveau annoncé
        ecrire_etat(etat)
        if not set(etat["joues"]) - avant:
            return True


def _ids_du_bilan(etat: dict) -> list[str]:
    return [i for i, entree in etat["joues"].items() if not entree.get("erreur") and i not in etat["exclus"]]


def _chiffres_de(c1: dict, c2: dict, cout: float) -> dict:
    """Les chiffres du bilan, moyennes des deux passages, arrondis à une décimale (le coût à deux)."""
    moy = {k: (c1[k] + c2[k]) / 2 for k in c1}
    return {
        "bugs_s": round(moy["bugs_s"], 1), "bugs_o": round(moy["bugs_o"], 1),
        "rappel_s": round(moy["rappel_s"], 1), "rappel_o": round(moy["rappel_o"], 1),
        "bruit_s": round(moy["bruit_s"], 1), "bruit_o": round(moy["bruit_o"], 1),
        "marge": round(bs.marge(c1, c2), 1),
        "etapes": c1["n_etapes"], "bugs_reels": round(moy["n_bugs"], 1), "cout": round(cout, 2),
    }


def _texte_chiffres(ch: dict) -> str:
    return (f"bugs {_nombre(ch['bugs_s'])} % contre {_nombre(ch['bugs_o'])} %, "
            f"rappel {_nombre(ch['rappel_s'])} % contre {_nombre(ch['rappel_o'])} %, "
            f"bruit {_nombre(ch['bruit_s'])} contre {_nombre(ch['bruit_o'])} par relecture, "
            f"marge du juge {_nombre(ch['marge'])} points, {_nombre(ch['cout'], 2)} dollars d'ombre")


def _chiffres_pour_pr(ch: dict) -> dict:
    """Les chiffres du bilan, en texte, tels que `bascule_relecteur.ouvrir` les écrit dans la PR."""
    return {
        "bugs": f"{_nombre(ch['bugs_s'])} % contre {_nombre(ch['bugs_o'])} %",
        "rappel": f"{_nombre(ch['rappel_s'])} % contre {_nombre(ch['rappel_o'])} %",
        "bruit": f"{_nombre(ch['bruit_s'])} contre {_nombre(ch['bruit_o'])} par relecture",
        "marge": f"{_nombre(ch['marge'])} points",
        "etapes": _compte(ch["etapes"]),
        "cout": f"{_nombre(ch['cout'], 2)} $",
    }


def mention() -> str:
    """La mention qui ouvre l'annonce, lue à l'appel : l'enveloppeur la pose dans l'environnement. Absente ou vide, rien
    (le message commence par « Ombre Sonnet, »), sans espace de tête."""
    valeur = os.environ.get(VARIABLE_MENTION, "").strip()
    return f"{valeur} " if valeur else ""


def _entete(ch: dict, etat: dict) -> str:
    return f"{mention()}Ombre Sonnet, {_compte(ch['etapes'])} étapes du {etat['debut']} au {etat['fin']} : "


def _verdict_texte(verdict: str) -> str:
    return "Sonnet l'emporte sur Opus" if verdict == "l'emporte" else "Sonnet égale Opus"


def _finir(etat: dict, message: str) -> tuple[int, str]:
    """La phase `fini` : l'état est écrit avant le message, qui est le dernier du cron."""
    etat["phase"] = "fini"
    ecrire_etat(etat)
    return 0, message


def _reporter_jour(etat: dict, jour: date) -> None:
    """Une nuit de collecte arrêtée par un quota : la fin repoussée d'un jour, une fois par date, JOURS_PERDUS_MAX jours au
    plus. Un report n'est jamais retiré : une collecte réussie plus tard le même jour ne l'annule pas."""
    aujourdhui = jour.isoformat()
    if aujourdhui in etat["jours_perdus"] or len(etat["jours_perdus"]) >= JOURS_PERDUS_MAX:
        return
    etat["jours_perdus"].append(aujourdhui)
    etat["fin"] = (date.fromisoformat(etat["fin"]) + timedelta(days=1)).isoformat()


def _quota(etat: dict, ligne: str) -> tuple[int, str]:
    """Un quota : le texte du service passe une fois, sans réparation ; le cron se tait ensuite jusqu'au premier succès."""
    if etat["quota_signale"]:
        message = SILENCE
    else:
        message = f"ombre-sonnet : {ligne}"
        etat["quota_signale"] = True
    ecrire_etat(etat)
    return 0, message


def _bilan(maintenant: datetime, etat: dict, debut: float) -> tuple[int, str]:
    """Chaque étape jugée deux fois (deux passages, deux tirages A/B), un jugement après l'autre, rangés au fil de l'eau.
    Quand tout est jugé, ou que le plafond est atteint, la décision de Q3 sur les étapes jugées aux deux passages."""
    plafond = plafond_de(etat)
    while True:
        a_juger = [(p, i) for p in (1, 2) for i in _ids_du_bilan(etat) if f"{p}:{i}" not in etat["juges"]]
        if not a_juger or etat["cout_total"] >= plafond:
            break
        if horloge() - debut >= BUDGET_JUGEMENT_S:
            ecrire_etat(etat)
            return 0, SILENCE
        p, id_ = a_juger[0]
        try:
            _, cout = bs.juger_et_ranger(id_, p)
        except bs.SortieInvalide as e:
            if est_quota(str(e)):
                raise _QuotaAtteint(_ligne_quota(e)) from e
            etat["exclus"].append(id_)
        except ValueError as e:
            etat["cout_total"] += getattr(e, "cout", 0.0)  # un jugement illisible ou en erreur est payé : son coût compte
            if getattr(e, "service", False) and est_quota(str(e)):  # le quota ne se lit que dans le texte du service
                raise _QuotaAtteint(_ligne_quota(e)) from e
            etat["essais"][id_] = etat["essais"].get(id_, 0) + 1
            if etat["essais"][id_] >= ESSAIS_JUGEMENT:
                etat["exclus"].append(id_)
        else:
            etat["cout_total"] += cout
            etat["juges"].append(f"{p}:{id_}")
            etat["quota_signale"] = False
        ecrire_etat(etat)
    return _decision(maintenant, etat)


def _decision(maintenant: datetime, etat: dict) -> tuple[int, str]:
    """La décision de Q3 sur les étapes jugées aux deux passages : prolonger, statu quo (annoncé), ou bascule (la PR suit)."""
    ids = _ids_du_bilan(etat)
    communs = [i for i in ids if f"1:{i}" in etat["juges"] and f"2:{i}" in etat["juges"]]
    c1 = bs.chiffres({i: bs.juger_et_ranger(i, 1)[0] for i in communs})
    c2 = bs.chiffres({i: bs.juger_et_ranger(i, 2)[0] for i in communs})
    decision, verdict = bs.decider(c1, c2, etat["prolongee"])

    if decision == "prolonger":
        etat["prolongee"] = True
        etat["fin"] = (date.fromisoformat(etat["fin"]) + timedelta(days=7)).isoformat()
        etat["phase"] = "collecte"
        ecrire_etat(etat)
        return 0, SILENCE

    ch = _chiffres_de(c1, c2, etat["cout_total"])
    if decision == "statu quo":
        bugs_moy = (c1["n_bugs"] + c2["n_bugs"]) / 2
        insuffisant = c1["n_etapes"] < bs.SEUIL_ETAPES or bugs_moy < bs.SEUIL_BUGS
        prefixe = (f"pas assez d'étapes ({_compte(ch['etapes'])} étapes, {_compte(bugs_moy)} bugs réels) ; "
                   if insuffisant else "")
        return _finir(etat, f"{_entete(ch, etat)}STATU QUO — {prefixe}{_texte_chiffres(ch)}. Pas de PR.")

    etat["verdict"] = verdict
    etat["chiffres"] = ch
    etat["phase"] = "pr"
    ecrire_etat(etat)
    return 0, SILENCE


def _pr(maintenant: datetime, etat: dict) -> tuple[int, str]:
    """La PR de bascule : ouverte à un passage, suivie aux suivants, la réinstallation au passage d'après la fusion."""
    ch = etat["chiffres"]
    entete = _entete(ch, etat)
    if not etat["pr"]:
        # La date de la branche est écrite avant tout appel à git ou gh : un réessai (passage coupé après `gh pr create`)
        # retrouve la PR de cette même branche, et ne la recrée pas.
        if not etat["date_bascule"]:
            etat["date_bascule"] = maintenant.date().isoformat()
            ecrire_etat(etat)
        url = bf.pr_de_bascule(etat["date_bascule"])
        if url is None:
            try:
                url = bf.ouvrir(_chiffres_pour_pr(ch), etat["date_bascule"])
            except bf.BasculeBloquee as e:
                if not e.url:
                    return _finir(etat, f"{entete}BASCULE BLOQUÉE — {e.raison}, le relecteur reste en Opus.")
                url = e.url  # la PR existe malgré le refus (gh pr create sans URL) : on la suit, on ne l'annonce pas bloquée
        etat["pr"] = url
        etat["pr_ouverte_le"] = maintenant.isoformat(timespec="seconds")
        ecrire_etat(etat)
        return 0, SILENCE

    url = etat["pr"]
    depuis_h = (maintenant - datetime.fromisoformat(etat["pr_ouverte_le"])).total_seconds() / 3600
    trop_tard = depuis_h >= DELAI_PR_H
    try:
        etat_pr = bf.suivre(url)
    except bf.BasculeBloquee as e:
        if not trop_tard:
            return 0, SILENCE
        return _finir(etat, f"{entete}BASCULE BLOQUÉE — PR {url} {e.raison}, le relecteur reste en Opus.")

    if etat_pr == "mergee":
        try:
            installe = bf.reinstaller()
        except bf.BasculeBloquee:
            installe = {"ok": False}
        if installe["ok"]:
            return _finir(etat, f"{entete}BASCULE ({_verdict_texte(etat['verdict'])}) — {_texte_chiffres(ch)}. "
                                f"PR : {url} mergée, plans-notion {installe['version']} réinstallé et vérifié.")
        if trop_tard:
            return _finir(etat, f"{entete}BASCULE BLOQUÉE — PR {url} mergée mais réinstallation non vérifiée, "
                                "le relecteur reste en Opus.")
        return 0, SILENCE
    if etat_pr in ("rouge", "fermee", "bloquee"):
        libelle = {"rouge": "rouge", "fermee": "fermée", "bloquee": "en conflit"}[etat_pr]
        return _finir(etat, f"{entete}BASCULE BLOQUÉE — PR {url} {libelle}, le relecteur reste en Opus.")
    if trop_tard:  # ouverte depuis 24 h ou plus
        return _finir(etat, f"{entete}BASCULE BLOQUÉE — PR {url} non mergée en {DELAI_PR_H} h, le relecteur reste en Opus.")
    return 0, SILENCE


def _passer(maintenant: datetime, etat: dict, premier: bool, debut: float) -> tuple[int, str]:
    """La phase en cours, un passage de sa phase. Les phases s'enchaînent dans le même passage quand le budget le permet."""
    jour = maintenant.date()
    aujourdhui = jour.isoformat()
    try:
        if etat["phase"] == "collecte":
            if etat["collecte_faite"] != aujourdhui and (premier or maintenant.hour >= HEURE_COLLECTE):
                if not _collecter_jour(jour, etat, debut):
                    return 0, SILENCE
                etat["collecte_faite"] = aujourdhui
                ecrire_etat(etat)
            if jour < date.fromisoformat(etat["fin"]) or etat["collecte_faite"] != aujourdhui:
                return 0, SILENCE
            etat["phase"] = "bilan"
            ecrire_etat(etat)
        if etat["phase"] == "bilan":
            return _bilan(maintenant, etat, debut)
        if etat["phase"] == "pr":
            return _pr(maintenant, etat)
        return 0, SILENCE  # fini
    except _QuotaAtteint as q:
        if etat["phase"] == "collecte":  # un quota de collecte perd la nuit ; un quota du bilan ou de la PR ne reporte rien
            _reporter_jour(etat, jour)
        return _quota(etat, q.ligne)


def passage(maintenant: datetime) -> tuple[int, str]:
    """Un passage du cron : (code, message). Un seul passage à la fois : un passage qui en trouve un autre en cours se
    tait. Une erreur réelle rend (1, une seule ligne, sans verdict)."""
    racine().mkdir(parents=True, exist_ok=True)
    with open(racine() / "verrou", "w") as verrou:
        try:
            fcntl.flock(verrou, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0, SILENCE
        try:
            debut = horloge()
            etat = lire_etat()
            premier = etat is None
            etat = _completer(etat or etat_initial(maintenant.date()))
            ecrire_etat(etat)
            return _passer(maintenant, etat, premier, debut)
        except Exception as e:  # une erreur réelle : une ligne, pas de verdict ; l'état déjà acquis reste écrit
            return 1, f"ombre-sonnet : {type(e).__name__} : {bl.une_ligne(e)}"


def construire_parseur() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Collecte nocturne de l'ombre Sonnet sur une semaine.")
    quoi = ap.add_mutually_exclusive_group(required=True)
    quoi.add_argument("--collecte", action="store_true", help="lancer une nuit de collecte")
    quoi.add_argument("--cron", action="store_true", help="un passage du cron : imprime son message, sort son code")
    ap.add_argument("--dry-run", action="store_true", help="imprimer les commandes du jour, sans rien lancer")
    ap.add_argument("--jour", type=date.fromisoformat, default=None, help="le jour de la collecte (défaut : aujourd'hui)")
    return ap


def main(argv=None) -> int:
    a = construire_parseur().parse_args(argv)
    if a.cron:
        code, message = passage(datetime.now())
        print(message)
        return code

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
