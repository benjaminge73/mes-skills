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


QUOTA_DU_JUGE = "API Error: 402 Payment Required, out of extra usage · réessayer plus tard"


def test_quota_du_juge_leve_valueerror_qui_porte_le_texte_du_service(monkeypatch):
    # Panne attrapée : un quota du juge, dont le texte est dans `result` (sortie en erreur), classé « réponse illisible » :
    # le cron le compterait comme un essai raté et sortirait l'étape au troisième, sans message. Le texte du service doit
    # figurer dans l'exception, là où `boucle_liste.RE_QUOTA` le lit côté `ombre_semaine`.
    monkeypatch.setattr(banc, "claude", lambda prompt, **kw: {"is_error": True, "result": QUOTA_DU_JUGE, "total_cost_usd": 0.0})

    with pytest.raises(ValueError) as exc:
        bilan_sonnet.juger_paire(OPUS_TEXTE, SONNET_TEXTE, 1)

    assert QUOTA_DU_JUGE in str(exc.value)
    assert "illisible" not in str(exc.value)


# --- juger_et_ranger : une sortie en erreur n'est ni jugée ni rangée (correctif de revue, étape 2) ---

ID = "etape-revue"
SORTIE_VALIDE = {"result": "rapport relecteur valide", "total_cost_usd": 0.1}


@pytest.fixture
def donnees(tmp_path, monkeypatch):
    """Un DONNEES de test : les sorties et le rangement vivent sous tmp_path, rien n'est lu chez l'utilisateur."""
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    return tmp_path


def poser_sorties(donnees, opus, sonnet):
    """Écrit les sorties des deux bras pour ID. Une sortie à None n'est pas écrite (fichier absent)."""
    for bras, contenu in (("semaine-opus", opus), ("semaine-sonnet", sonnet)):
        if contenu is None:
            continue
        f = donnees / "sorties" / bras / f"{ID}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(contenu))


def juge_interdit(monkeypatch):
    """Un faux juge qui échoue s'il est appelé : une sortie en erreur ne doit jamais atteindre le juge."""
    def interdit(prompt, **kw):
        raise AssertionError("le juge a été appelé sur une sortie en erreur")
    monkeypatch.setattr(banc, "claude", interdit)


@pytest.mark.parametrize("opus, sonnet, bras_fautif", [
    # Panne attrapée : une sortie Sonnet en erreur (délai dépassé, banc.py:83-84) jugée comme un rapport vide : Sonnet
    # compté comme n'ayant rien vu, et le jugement rangé pour toujours.
    (SORTIE_VALIDE, {"erreur": "TimeoutExpired()"}, "sonnet"),
    # Panne attrapée : une sortie Opus `is_error` (plafond de tours, quota) dont le texte d'erreur serait rangé comme rapport.
    ({"is_error": True, "result": "Reached max turns"}, SORTIE_VALIDE, "opus"),
    # Panne attrapée : un rapport fait d'espaces compté comme un rapport vide, sans que la sortie le signale.
    (SORTIE_VALIDE, {"result": "  "}, "sonnet"),
    # Panne attrapée : une sortie absente lue comme un rapport vide au lieu d'arrêter l'étape.
    (None, SORTIE_VALIDE, "opus"),
])
def test_sortie_en_erreur_leve_sortieinvalide_sans_appeler_le_juge_ni_ranger(donnees, monkeypatch, opus, sonnet, bras_fautif):
    # Le message doit nommer le bras fautif ; la classe doit être SortieInvalide (l'étape 4 l'attrape par son nom).
    poser_sorties(donnees, opus, sonnet)
    juge_interdit(monkeypatch)

    with pytest.raises(ValueError, match=bras_fautif) as e:
        bilan_sonnet.juger_et_ranger(ID, 1)

    assert type(e.value).__name__ == "SortieInvalide"
    assert not (donnees / "ombre-semaine").exists()


def test_deux_sorties_valides_sont_jugees_rangees_puis_relues_sans_rappeler_le_juge(donnees, monkeypatch):
    # Cas nominal, non couvert jusqu'ici. Panne attrapée : un rangement non relu, qui rappellerait le juge (coût refait et
    # jugement changé) à chaque bilan ; ou un coût compté deux fois.
    poser_sorties(donnees, SORTIE_VALIDE, SORTIE_VALIDE)
    appels = []

    def juge(prompt, **kw):
        appels.append(prompt)
        reponse = {"defauts": [{"categorie": "bug", "vu_par": ["A"], "verdict": "reel"}]}
        return {"result": json.dumps(reponse), "total_cost_usd": 0.02}

    monkeypatch.setattr(banc, "claude", juge)

    defauts, cout = bilan_sonnet.juger_et_ranger(ID, 1)
    assert len(appels) == 1
    assert cout == pytest.approx(0.02)
    # Le vu_par du juge (A) est retraduit en camp réel : opus ou sonnet, jamais la lettre.
    assert defauts[0]["vu_par"] in (["opus"], ["sonnet"])
    assert (donnees / "ombre-semaine" / "jugements" / "1" / f"{ID}.json").exists()

    relu, cout_relu = bilan_sonnet.juger_et_ranger(ID, 1)
    assert len(appels) == 1
    assert cout_relu == 0.0
    assert relu == defauts


@pytest.mark.parametrize("retour", [
    {"result": "je ne sais pas", "total_cost_usd": 0.1},                                                     # réponse illisible
    {"result": '{"defauts": [{"categorie": "Z", "vu_par": ["A"], "verdict": "reel"}]}', "total_cost_usd": 0.1},  # hors schéma
    {"is_error": True, "result": "API Error: 500 Internal Server Error · réessayer", "total_cost_usd": 0.1},   # juge en erreur
])
def test_jugement_illisible_ou_en_erreur_porte_son_cout(monkeypatch, retour):
    # Panne attrapée : un jugement illisible ou en erreur est payé, et son coût disparaît avec l'exception : le cron ne le
    # compte pas dans le plafond. L'exception doit porter le coût du jugement raté (attribut `cout`).
    monkeypatch.setattr(banc, "claude", lambda prompt, **kw: dict(retour))

    with pytest.raises(ValueError) as exc:
        bilan_sonnet.juger_paire_cout(OPUS_TEXTE, SONNET_TEXTE, 1)

    assert exc.value.cout == pytest.approx(0.1)
