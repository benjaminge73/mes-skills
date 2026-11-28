"""Tests du bilan de l'ombre Sonnet (`bilan_sonnet.py`) : la règle de Q3, le seuil, l'anonymat du juge de paire.

Aucun appel réseau : `banc.claude` est remplacé par un faux juge dans chaque test qui appelle le juge.
"""
from __future__ import annotations

import json

import pytest

import banc
import bilan_sonnet

# Deux rapports de test, sans aucun nom de modèle : le prompt du juge doit rester anonyme.
OPUS_TEXTE = "fichier ouvert et jamais fermé en cas d'erreur (ligne 12)"
SONNET_TEXTE = "la marge n'a pas de borne haute (ligne 40)"


def mesure(**kw):
    """Les chiffres d'un passage (points 0-100, bruit en défauts par étape), sans écart entre Opus et Sonnet."""
    base = dict(rappel_o=60.0, rappel_s=60.0, bugs_o=82.0, bugs_s=78.0, bruit_o=0.5, bruit_s=0.5, n_etapes=30, n_bugs=15)
    base.update(kw)
    return base


@pytest.mark.parametrize("bugs_s_moyen, decision_attendue", [
    # Frontière de Q3 : Sonnet à tout juste Opus moins la marge (82 − 4 = 78) bascule ; un point de moins, statu quo.
    (78.0, "bascule"),
    (77.0, "statu quo"),
])
def test_bugs_de_sonnet_a_tout_juste_opus_moins_la_marge_bascule(bugs_s_moyen, decision_attendue):
    # Panne attrapée : une comparaison stricte, ou une marge mal lue, rejetterait Sonnet sur la frontière exacte.
    # Les deux passages écartent les bugs d'Opus de 4 points (80 et 84, moyenne 82) : la marge vaut 4.
    c1 = mesure(bugs_o=80.0, bugs_s=bugs_s_moyen)
    c2 = mesure(bugs_o=84.0, bugs_s=bugs_s_moyen)

    assert bilan_sonnet.decider(c1, c2, prolongee=False) == (decision_attendue, "égale")


@pytest.mark.parametrize("ecart, marge_attendue", [
    # A/A : un écart de 0,5 point remonte à la borne basse ; un écart de 12 points est ramené à la borne haute.
    (0.5, 2.0),
    (12.0, 9.0),
])
def test_marge_bornee_entre_2_et_9_points(ecart, marge_attendue):
    # Panne attrapée : une marge sous 2 points ferait basculer sur du bruit de juge ; au-delà de 9 elle rendrait la bascule
    # impossible.
    assert bilan_sonnet.marge(mesure(), mesure(rappel_s=60.0 + ecart)) == marge_attendue


def test_bruit_de_sonnet_au_dela_d_opus_plus_un_demi_defaut_fait_statu_quo_malgre_de_meilleurs_bugs():
    # Panne attrapée : un bilan qui ne lirait que les bugs basculerait, alors que Sonnet ajoute plus d'un demi-défaut
    # de bruit par relecture qu'Opus (1,25 contre 0,5). Ici Sonnet bat Opus sur les bugs (80 contre 60) : statu quo quand même.
    c1 = mesure(bugs_o=60.0, bugs_s=80.0, bruit_o=0.5, bruit_s=1.25)
    c2 = mesure(bugs_o=60.0, bugs_s=80.0, bruit_o=0.5, bruit_s=1.25)

    assert bilan_sonnet.decider(c1, c2, prolongee=False) == ("statu quo", "l'emporte")


def test_vingt_neuf_etapes_prolongent_une_fois_puis_statu_quo():
    # Panne attrapée : une décision rendue sur 29 étapes au lieu de prolonger ; ou une prolongation qui ne s'arrête jamais.
    c = mesure(n_etapes=29)

    assert bilan_sonnet.decider(c, c, prolongee=False) == ("prolonger", "—")
    assert bilan_sonnet.decider(c, c, prolongee=True) == ("statu quo", "—")


def faux_juge(reponse, prompts):
    """Un `banc.claude` de test : garde chaque prompt reçu et rend la même réponse de modèle."""
    def juger(prompt, **kw):
        prompts.append(prompt)
        return {"result": reponse, "total_cost_usd": 0.0}
    return juger


def test_le_juge_ne_voit_ni_opus_ni_sonnet_et_l_ordre_suit_la_graine(monkeypatch):
    # Panne attrapée : un nom de modèle dans le prompt laisserait le juge reconnaître Opus et le juger autrement ; un ordre
    # A/B fixe laisserait le biais de position toujours favoriser le même rapport.
    prompts = []
    monkeypatch.setattr(banc, "claude", faux_juge('{"defauts": []}', prompts))

    for graine in range(20):
        bilan_sonnet.juger_paire(OPUS_TEXTE, SONNET_TEXTE, graine)

    for prompt in prompts:
        assert "opus" not in prompt.lower()
        assert "sonnet" not in prompt.lower()
    # Sur vingt graines, Opus passe en A et en B ; et une même graine redonne le même prompt.
    opus_en_A = {prompt.index(OPUS_TEXTE) < prompt.index(SONNET_TEXTE) for prompt in prompts}
    assert opus_en_A == {True, False}
    premier = prompts[3]
    bilan_sonnet.juger_paire(OPUS_TEXTE, SONNET_TEXTE, 3)
    assert prompts[-1] == premier


def test_defaut_vu_en_A_est_rendu_au_rapport_qui_etait_en_A(monkeypatch):
    # Panne attrapée : retraduction A/B inversée ; un défaut vu seulement par Opus serait compté comme vu par Sonnet.
    # Le faux juge lit dans le prompt où se trouve le texte d'Opus, et répond que seul le rapport A voit le défaut.
    attendus, obtenus = [], []

    def juger(prompt, **kw):
        attendus.append(["opus"] if prompt.index(OPUS_TEXTE) < prompt.index(SONNET_TEXTE) else ["sonnet"])
        reponse = {"defauts": [{"categorie": "bug", "vu_par": ["A"], "verdict": "reel"}]}
        return {"result": json.dumps(reponse), "total_cost_usd": 0.0}

    monkeypatch.setattr(banc, "claude", juger)
    for graine in range(8):
        obtenus.append(bilan_sonnet.juger_paire(OPUS_TEXTE, SONNET_TEXTE, graine)[0]["vu_par"])

    assert obtenus == attendus
    # Le test n'est pas vide : les huit graines ont couvert les deux camps.
    assert {tuple(a) for a in attendus} == {("opus",), ("sonnet",)}


@pytest.mark.parametrize("reponse", [
    "je ne sais pas",                                                            # pas de JSON du tout
    '{"defauts": [{"categorie": "Z", "vu_par": ["A"], "verdict": "reel"}]}',     # catégorie hors liste
    '{"defauts": [{"categorie": "bug", "vu_par": ["C"], "verdict": "reel"}]}',   # lettre hors A et B
    '{"autre": []}',                                                             # pas de liste « defauts »
])
def test_reponse_du_juge_hors_schema_leve_valueerror_sans_zero_defaut(monkeypatch, reponse):
    # Panne attrapée : une réponse illisible comptée comme « zéro défaut » donnerait à Sonnet un rappel et un bruit
    # qu'aucun juge n'a mesurés. L'appelant doit voir l'erreur et réessayer au passage suivant.
    monkeypatch.setattr(banc, "claude", lambda prompt, **kw: {"result": reponse, "total_cost_usd": 0.0})

    with pytest.raises(ValueError):
        bilan_sonnet.juger_paire(OPUS_TEXTE, SONNET_TEXTE, 1)
