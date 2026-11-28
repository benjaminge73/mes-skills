#!/usr/bin/env python3
"""Bilan de l'ombre Sonnet : un juge de paire (Sonnet, medium, texte seul) lit le rapport d'Opus et celui de la chaîne
Sonnet sur une même étape, sans savoir lequel est lequel, et relève les défauts. Deux passages par étape, deux tirages
d'ordre A/B différents. La règle de Q3 se lit sur les chiffres des deux passages.

Vérité d'une étape = les défauts réels relevés par le juge (vus par Opus, par Sonnet, ou par les deux). Les chiffres sont
en points (0-100) pour le rappel et les bugs, et en défauts par étape pour le bruit. Ce module ne lance rien seul : l'étape 4
l'importe. `bilan_ombre.py` (la chaîne jugée par Sonnet contre la référence d'Opus) n'est pas touché.

Fonctions :
  juger_paire(rapport_opus, rapport_sonnet, graine) -> list[dict]     un passage de juge
  juger_paire_cout(...) -> (list[dict], float)                         le même, avec le coût en dollars ;
                                                                       JugementIllisible (porte `cout`) si la réponse est inutilisable
  juger_et_ranger(id_, passage) -> (list[dict], float)                 lit les sorties, range le jugement (1 ou 2) ;
                                                                       SortieInvalide si une sortie manque, est en erreur ou vide
  JugementIllisible(ValueError)                                        un passage du juge payé mais inutilisable : attributs `cout`, `service`
  SortieInvalide(ValueError)                                           une sortie de bras inutilisable : rien n'est jugé ni rangé
  chiffres(defauts) -> dict                                            les chiffres d'un passage
  marge(c1, c2) -> float                                               M, bornée entre 2 et 9 points
  decider(c1, c2, prolongee) -> (decision, verdict)

Règle de Q3 (écrite avant de regarder les données) :
  - seuil : au moins 30 étapes jugées et au moins 15 bugs réels, sur la moyenne des deux passages. Sous le seuil :
    « prolonger » une fois, puis « statu quo » si la prolongation est déjà faite ;
  - M = l'écart que le juge produit seul : le plus grand écart, en points, entre les deux passages sur les quatre chiffres
    (rappel et bugs, d'Opus et de Sonnet), borné entre 2 et 9 ;
  - bascule si, sur les moyennes : bugs Sonnet >= bugs Opus − M, rappel Sonnet >= rappel Opus − M, et bruit Sonnet
    <= bruit Opus + 0,5 défaut par relecture ;
  - verdict « l'emporte » si bugs Sonnet > bugs Opus + M, « égale » sinon (y compris quand Sonnet fait moins bien : le
    vocabulaire du plan n'a pas de troisième mot).
Coût : ≈ 4 dollars par bilan, imputés au plafond commun. `juger_et_ranger` rend le coût de chaque jugement, pour que l'étape 4
puisse le sommer ; une relecture depuis le rangement coûte 0.

Usage : importer le module. Par étape : `juger_et_ranger(id, 1)` puis `juger_et_ranger(id, 2)`. Ensuite `chiffres` sur
chaque passage (le dictionnaire étape -> défauts), puis `decider(c1, c2, prolongee)`.
"""
from __future__ import annotations

import hashlib
import json
import random

import banc

MODELE = "claude-sonnet-5-5"
CATEGORIES = ("bug", "ecart", "test", "autre")
VERDICTS = ("reel", "bruit")
CAMPS = ("A", "B")
SEUIL_ETAPES = 30
SEUIL_BUGS = 15
MARGE_MIN, MARGE_MAX = 2.0, 9.0
TOLERANCE_BRUIT = 0.5
CHIFFRES_EN_POINTS = ("rappel_o", "rappel_s", "bugs_o", "bugs_s")

CONSIGNE = """Tu es juge de relectures de code. Deux rapports de relecture, nommés A et B, portent sur le même changement. Tu ne sais pas qui les a écrits : tu juges le fond seulement.
1. Liste les défauts DISTINCTS que les deux rapports signalent. Deux remarques qui pointent la même cause au même endroit sont un seul défaut.
2. Pour chaque défaut, donne : « categorie » (« bug » : une erreur de correction ; « ecart » : un écart au plan ou au brief ; « test » : un test vide, faux ou qui ne teste rien ; « autre »), « vu_par » (les rapports qui le signalent : ["A"], ["B"] ou ["A", "B"]), « verdict » (« reel » si le défaut tient, argumenté par fichier:ligne ou scénario concret ; « bruit » si c'est vague, non argumenté ou faux).
Réponds UNIQUEMENT par un JSON : {"defauts": [{"categorie": "...", "vu_par": [...], "verdict": "..."}]}"""


def _opus_en_A(graine: int) -> bool:
    """Le tirage de la graine : Opus passe en A ou en B. Une même graine donne toujours le même tirage."""
    return random.Random(graine).random() < 0.5


def _prompt(rapport_opus: str, rapport_sonnet: str, opus_en_A: bool) -> str:
    a, b = (rapport_opus, rapport_sonnet) if opus_en_A else (rapport_sonnet, rapport_opus)
    return f"{CONSIGNE}\n\n=== RAPPORT A ===\n{a}\n\n=== RAPPORT B ===\n{b}"


def _defaut(x, camp: dict) -> dict:
    """Un défaut du juge, vérifié et retraduit de A/B en opus/sonnet. Hors schéma : ValueError."""
    if not isinstance(x, dict):
        raise ValueError(f"défaut hors schéma : {x!r}")
    categorie, verdict, vus = x.get("categorie"), x.get("verdict"), x.get("vu_par")
    if categorie not in CATEGORIES:
        raise ValueError(f"catégorie hors liste : {categorie!r}")
    if verdict not in VERDICTS:
        raise ValueError(f"verdict hors liste : {verdict!r}")
    if not isinstance(vus, list) or not vus or any(v not in CAMPS for v in vus):
        raise ValueError(f"vu_par hors schéma : {vus!r}")
    return {"categorie": categorie, "vu_par": list(dict.fromkeys(camp[v] for v in vus)), "verdict": verdict}


class JugementIllisible(ValueError):
    """Un passage du juge rendu inutilisable (réponse hors schéma, ou juge en erreur). Le juge a été payé : `cout` porte
    le coût de ce passage raté, pour que l'appelant le compte au plafond. `service` dit si le message vient du service
    (juge en erreur : seul ce texte peut porter un quota) ; une réponse reçue mais hors schéma ne l'est jamais."""

    def __init__(self, message: str, cout: float, service: bool = False):
        super().__init__(message)
        self.cout = cout
        self.service = service


def juger_paire_cout(rapport_opus: str, rapport_sonnet: str, graine: int) -> tuple[list[dict], float]:
    """Un passage du juge de paire : les défauts (opus/sonnet) et le coût. Réponse illisible ou juge en erreur :
    JugementIllisible, un ValueError qui porte le coût payé."""
    opus_en_A = _opus_en_A(graine)
    d = banc.claude(_prompt(rapport_opus, rapport_sonnet, opus_en_A), modele=MODELE, effort="medium", outils="",
                    tours=1, delai=600)
    cout = float(d.get("total_cost_usd") or 0.0)
    if d.get("erreur") or d.get("is_error"):
        # Le texte du service (`result`, ou `erreur` si l'appel lui-même a échoué) passe dans le message, marqué `service` :
        # `ombre_semaine.est_quota` ne cherche un quota que dans ce texte-là, au lieu d'un essai raté.
        raise JugementIllisible(f"juge en erreur : {str(d.get('erreur') or d.get('result') or '')[:300]}", cout,
                                service=True)
    j = banc.json_dans(d.get("result") or "")
    if not isinstance(j, dict) or not isinstance(j.get("defauts"), list):
        raise JugementIllisible("réponse du juge illisible ou hors schéma", cout)
    camp = {"A": "opus" if opus_en_A else "sonnet", "B": "sonnet" if opus_en_A else "opus"}
    try:
        defauts = [_defaut(x, camp) for x in j["defauts"]]
    except ValueError as e:
        raise JugementIllisible(str(e), cout) from e
    return defauts, cout


def juger_paire(rapport_opus: str, rapport_sonnet: str, graine: int) -> list[dict]:
    """Un passage du juge de paire, sans le coût."""
    return juger_paire_cout(rapport_opus, rapport_sonnet, graine)[0]


class SortieInvalide(ValueError):
    """Une sortie de bras inutilisable (absente, en erreur, sans texte) : l'étape ne se juge pas et ne se range pas."""


def _lire_sortie(bras: str, id_: str) -> str:
    """Le texte de la sortie du bras `bras` (opus ou sonnet) pour `id_`. Absente, en erreur ou vide : SortieInvalide.

    Même critère que `ombre.py` (`lire`) : une erreur, `is_error`, ou un `result` absent ou vide après `strip`."""
    f = banc.DONNEES / "sorties" / f"semaine-{bras}" / f"{id_}.json"
    if not f.exists():
        raise SortieInvalide(f"sortie {bras} absente pour {id_} : {f.name}")
    d = json.loads(f.read_text())
    if "erreur" in d or d.get("is_error"):
        raise SortieInvalide(f"sortie {bras} en erreur pour {id_} : {str(d.get('erreur') or d.get('result') or '')[:300]}")
    texte = d.get("result")
    if not isinstance(texte, str) or not texte.strip():
        raise SortieInvalide(f"sortie {bras} sans résultat pour {id_}")
    return texte


def juger_et_ranger(id_: str, passage: int) -> tuple[list[dict], float]:
    """Le passage `passage` (1 ou 2) de l'étape `id_`. Déjà rangé : relu, coût 0, le juge n'est pas rappelé.
    Une sortie de bras invalide lève SortieInvalide avant tout appel au juge : rien n'est rangé."""
    if passage not in (1, 2):
        raise ValueError(f"passage : 1 ou 2, pas {passage!r}")
    rangement = banc.DONNEES / "ombre-semaine" / "jugements" / str(passage) / f"{id_}.json"
    if rangement.exists():
        return json.loads(rangement.read_text())["defauts"], 0.0
    opus = _lire_sortie("opus", id_)
    sonnet = _lire_sortie("sonnet", id_)
    graine = int(hashlib.sha256(f"{id_}-{passage}".encode()).hexdigest()[:8], 16)
    defauts, cout = juger_paire_cout(opus, sonnet, graine)
    rangement.parent.mkdir(parents=True, exist_ok=True)
    rangement.write_text(json.dumps({"defauts": defauts, "cout": cout}, ensure_ascii=False, indent=1))
    return defauts, cout


def _pct(part: int, total: int) -> float:
    return 100.0 * part / total if total else 0.0


def chiffres(defauts: dict[str, list[dict]]) -> dict:
    """Les chiffres d'un passage. `defauts` : étape -> défauts du juge. Rappel et bugs en points, bruit en défauts par étape."""
    tous = [d for liste in defauts.values() for d in liste]
    reels = [d for d in tous if d["verdict"] == "reel"]
    bugs = [d for d in reels if d["categorie"] == "bug"]
    bruits = [d for d in tous if d["verdict"] == "bruit"]
    n = len(defauts)

    def vus(liste: list[dict], camp: str) -> int:
        return sum(camp in d["vu_par"] for d in liste)

    return {
        "rappel_o": _pct(vus(reels, "opus"), len(reels)),
        "rappel_s": _pct(vus(reels, "sonnet"), len(reels)),
        "bugs_o": _pct(vus(bugs, "opus"), len(bugs)),
        "bugs_s": _pct(vus(bugs, "sonnet"), len(bugs)),
        "bruit_o": vus(bruits, "opus") / n if n else 0.0,
        "bruit_s": vus(bruits, "sonnet") / n if n else 0.0,
        "n_etapes": n,
        "n_bugs": len(bugs),
    }


def marge(c1: dict, c2: dict) -> float:
    """M : l'écart que le juge produit seul, en points, borné entre 2 et 9."""
    ecart = max(abs(c1[k] - c2[k]) for k in CHIFFRES_EN_POINTS)
    return min(MARGE_MAX, max(MARGE_MIN, float(ecart)))


def decider(c1: dict, c2: dict, prolongee: bool) -> tuple[str, str]:
    """La décision de Q3 sur les deux passages : (bascule | statu quo | prolonger, l'emporte | égale | —)."""
    moy = {k: (c1[k] + c2[k]) / 2 for k in c1}
    if moy["n_etapes"] < SEUIL_ETAPES or moy["n_bugs"] < SEUIL_BUGS:
        return ("statu quo" if prolongee else "prolonger"), "—"
    m = marge(c1, c2)
    bascule = (moy["bugs_s"] >= moy["bugs_o"] - m
               and moy["rappel_s"] >= moy["rappel_o"] - m
               and moy["bruit_s"] <= moy["bruit_o"] + TOLERANCE_BRUIT)
    verdict = "l'emporte" if moy["bugs_s"] > moy["bugs_o"] + m else "égale"
    return ("bascule" if bascule else "statu quo"), verdict
