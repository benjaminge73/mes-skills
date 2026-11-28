"""Tests de la collecte nocturne de l'ombre Sonnet (`ombre_semaine.py`) : ce qui est déjà payé, le plafond, le rapport
d'Opus rangé tel quel, et le mode « plan entier ».

Aucun appel réseau ni sous-processus réel : `lancer` est remplacé par un faux (`Faux`), qui écrit ce que
`extraire_cas.py` produirait et relève ce que `rejouer.py` recevrait. `claude`, `git` et `extraire_cas.py` ne tournent pas.
Les données vont dans `tmp_path` (`banc.DONNEES` est remplacé), jamais sous le vrai `BANC_DONNEES`.
"""
from __future__ import annotations

import json
import subprocess
from datetime import date, timedelta
from pathlib import Path

import banc
import ombre_semaine

JOUR = date(2026, 11, 28)


def etat_de_test(*, cout_total=0.0, joues=None):
    """Un état de collecte écrit à la main, selon la forme décrite dans le brief (pas via etat_initial)."""
    return {"debut": "2026-11-21", "fin": "2026-11-28", "prolongee": False, "joues": dict(joues or {}),
            "cout_total": cout_total, "phase": "collecte", "pr": None, "verdict": None, "chiffres": None}


def cas_de_test(n, *, resultat=None, mode="étape"):
    """Un cas tel que `extraire_cas.py` l'écrit dans cas-rejouables.json (id par position, comme à l'extraction)."""
    return {"id": n, "ts": "2026-11-24T09:00:00Z", "plage": f"aaaaaaa{n}...bbbbbbb{n}", "mode": mode,
            "resultat": resultat if resultat is not None else f"REMARQUES (1)\n- cas {n}",
            "base": "/depots/mes-skills", "rep": "/worktrees/mes-skills/une-branche", "debut": f"aaaaaaa{n}",
            "fin": f"bbbbbbb{n}", "prompt": f"OBJECTIF : cas {n}", "rem": True, "verdict": "REMARQUES (1)"}


class Faux:
    """Remplace `ombre_semaine.lancer`. Pour `extraire_cas.py`, écrit cas-rejouables.json avec les cas donnés ;
    pour `rejouer.py`, relève le fichier de cas tel qu'il est au moment de l'appel (`envoyes`)."""

    def __init__(self, cas):
        self.cas = cas
        self.appels = []
        self.envoyes = []

    def __call__(self, argv, cwd=None):
        self.appels.append(list(argv))
        nom = Path(argv[1]).name
        if nom == "extraire_cas.py":
            sortie = Path(argv[2])
            (sortie / "bundles").mkdir(parents=True, exist_ok=True)
            (sortie / "cas-rejouables.json").write_text(json.dumps(self.cas, ensure_ascii=False))
        elif nom == "rejouer.py":
            fichier = banc.DONNEES / argv[argv.index("--cas") + 1]
            self.envoyes.append(json.loads(fichier.read_text()))
        return subprocess.CompletedProcess(argv, 0, "", "")


def test_cas_deja_joue_n_est_jamais_rejoue(tmp_path, monkeypatch):
    # Panne attrapée : un cas déjà payé (présent dans `joues`) repart la nuit suivante et se paie une seconde fois.
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    faux = Faux([cas_de_test(1), cas_de_test(2)])
    monkeypatch.setattr(ombre_semaine, "lancer", faux)
    ombre_semaine.collecter(JOUR, etat_de_test(), 40.0)
    premier, second = [c["id"] for c in faux.envoyes[0]]
    faux.envoyes.clear()

    ombre_semaine.collecter(JOUR, etat_de_test(cout_total=0.5, joues={premier: {"cout": 0.5, "fait_le": "2026-11-27T10:00:00"}}), 40.0)

    assert [c["id"] for c in faux.envoyes[-1]] == [second]


def test_plafond_atteint_arrete_la_collecte_sans_rien_lancer(tmp_path, monkeypatch):
    # Panne attrapée : une collecte déjà au plafond relance extraction et rejeu, et dépasse la dépense bornée à 40 $.
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    faux = Faux([cas_de_test(1)])
    monkeypatch.setattr(ombre_semaine, "lancer", faux)

    rendu = ombre_semaine.collecter(JOUR, etat_de_test(cout_total=40.0), 40.0)

    assert faux.appels == []
    assert rendu["cout_total"] == 40.0


def test_rapport_opus_range_au_texte_exact_du_cas(tmp_path, monkeypatch):
    # Panne attrapée : le rapport d'Opus rangé est reformulé, tronqué ou ré-encodé, et le juge compare alors
    # autre chose que ce qu'Opus a réellement remis.
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    texte = "REMARQUES (2)\n- « défaut » : l'invariant n'est pas tenu\n- tests : aucun cas d'erreur, é ü ç"
    faux = Faux([cas_de_test(1, resultat=texte)])
    monkeypatch.setattr(ombre_semaine, "lancer", faux)

    ombre_semaine.collecter(JOUR, etat_de_test(), 40.0)

    id_ = faux.envoyes[0][0]["id"]
    rangé = json.loads((tmp_path / "sorties" / "semaine-opus" / f"{id_}.json").read_text())
    assert rangé == {"result": texte}


def test_cas_plan_entier_joue_comme_les_autres(tmp_path, monkeypatch):
    # Panne attrapée : un filtre sur le mode écarte les relectures de plan entier du rejeu.
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    faux = Faux([cas_de_test(1, mode="plan entier"), cas_de_test(2, mode="étape")])
    monkeypatch.setattr(ombre_semaine, "lancer", faux)

    ombre_semaine.collecter(JOUR, etat_de_test(), 40.0)

    assert len(faux.envoyes) == 1
    assert sorted(c["mode"] for c in faux.envoyes[0]) == ["plan entier", "étape"]


class FauxAvecSortiesSonnet(Faux):
    """Comme `Faux`, et en plus `rejouer.py` range une sortie `sorties/semaine-sonnet/<id>.json` par cas reçu,
    contenu donné par `sortie(cas)`. C'est ce que fait le vrai `rejouer.py` : `collecter` lit ces fichiers."""

    def __init__(self, cas, sortie):
        super().__init__(cas)
        self.sortie = sortie

    def __call__(self, argv, cwd=None):
        r = super().__call__(argv, cwd)
        if Path(argv[1]).name == "rejouer.py":
            dossier = banc.DONNEES / "sorties" / "semaine-sonnet"
            dossier.mkdir(parents=True, exist_ok=True)
            for cas in self.envoyes[-1]:
                (dossier / f"{cas['id']}.json").write_text(json.dumps(self.sortie(cas)))
        return r


def test_cout_des_cas_joues_est_inscrit_dans_l_etat(tmp_path, monkeypatch):
    # Panne attrapée : le coût d'un cas joué n'entre pas dans `joues` ni dans `cout_total`, et le plafond de 40 $ ne
    # voit plus la dépense réelle de la semaine (la collecte ne s'arrête jamais au plafond).
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    faux = FauxAvecSortiesSonnet([cas_de_test(1), cas_de_test(2)],
                                 sortie=lambda cas: {"result": f"REMARQUES (0) {cas['id']}", "total_cost_usd": 0.5})
    monkeypatch.setattr(ombre_semaine, "lancer", faux)

    rendu = ombre_semaine.collecter(JOUR, etat_de_test(), 40.0)

    premier, second = [c["id"] for c in faux.envoyes[0]]
    assert rendu["joues"][premier]["cout"] == 0.5
    assert rendu["joues"][second]["cout"] == 0.5
    assert rendu["cout_total"] == 1.0
    assert rendu["cout_total"] == sum(e["cout"] for e in rendu["joues"].values())


def test_cas_inscrit_comme_joue_n_est_pas_renvoye_la_nuit_suivante(tmp_path, monkeypatch):
    # Panne attrapée : l'état rendu ne retient pas les cas joués (`joues` n'est pas inscrit), donc la nuit suivante
    # renvoie à `rejouer.py` des cas déjà payés, et la dépense s'additionne sans borne.
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    faux = FauxAvecSortiesSonnet([cas_de_test(1), cas_de_test(2)],
                                 sortie=lambda cas: {"result": "REMARQUES (0)", "total_cost_usd": 0.5})
    monkeypatch.setattr(ombre_semaine, "lancer", faux)
    premiere_nuit = ombre_semaine.collecter(JOUR, etat_de_test(), 40.0)
    faux.envoyes.clear()

    nuit_suivante = ombre_semaine.collecter(JOUR + timedelta(days=1), premiere_nuit, 40.0)

    assert faux.envoyes == []
    assert nuit_suivante["cout_total"] == 1.0


def test_sortie_en_erreur_est_inscrite_sans_cout(tmp_path, monkeypatch):
    # Panne attrapée : un cas en erreur n'est pas inscrit (il repartirait la nuit suivante), ou il compte un coût
    # fictif dans le plafond. Le marqueur `erreur` sert au bilan de la semaine.
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    faux = FauxAvecSortiesSonnet([cas_de_test(1)], sortie=lambda cas: {"erreur": "x"})
    monkeypatch.setattr(ombre_semaine, "lancer", faux)

    rendu = ombre_semaine.collecter(JOUR, etat_de_test(), 40.0)

    id_ = faux.envoyes[0][0]["id"]
    assert rendu["joues"][id_]["erreur"] is True
    assert rendu["joues"][id_]["cout"] == 0
    assert rendu["cout_total"] == 0
