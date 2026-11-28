"""Tests de la collecte nocturne de l'ombre Sonnet (`ombre_semaine.py`) : ce qui est déjà payé, le plafond, le rapport
d'Opus rangé tel quel, et le mode « plan entier ».

Aucun appel réseau ni sous-processus réel : `lancer` est remplacé par un faux (`Faux`), qui écrit ce que
`extraire_cas.py` produirait et relève ce que `rejouer.py` recevrait. `claude`, `git` et `extraire_cas.py` ne tournent pas.
Les données vont dans `tmp_path` (`banc.DONNEES` est remplacé), jamais sous le vrai `BANC_DONNEES`.
"""
from __future__ import annotations

import fcntl
import json
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

import banc
import bascule_relecteur as bf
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


# --- Le cron : `passage(maintenant)` (phases, budget, quota, une seule annonce) ---------------------------------------

MENTION = "<@U000TEST000>"
URL = "https://github.com/benjaminge73/mes-skills/pull/42"


@pytest.fixture(autouse=True)
def mention_posee(monkeypatch):
    """La mention vient de l'environnement (l'enveloppeur du cron la pose, le dépôt public ne l'écrit pas) : les tests
    la posent comme le ferait l'enveloppeur."""
    monkeypatch.setenv("OMBRE_SONNET_MENTION", MENTION)
SILENCE = "[SILENT]"
JUGEMENT_BUG = {"defauts": [{"categorie": "bug", "vu_par": ["A", "B"], "verdict": "reel"}]}


def a(jour: int, heure: int = 3) -> datetime:
    """Un instant de novembre 2026, heure locale (le cron passe à l'heure pile)."""
    return datetime(2026, 11, jour, heure)


def heures(depart: datetime, n: int) -> list[datetime]:
    return [depart + timedelta(hours=h) for h in range(n)]


def cas_nombreux(n: int) -> list[dict]:
    return [cas_de_test(i) for i in range(1, n + 1)]


def sonnet_ok(cas):
    """Une sortie Sonnet réussie : le rapport et 0,50 $ par cas rejoué."""
    return {"result": f"REMARQUES (1)\n- cas {cas['id']}", "total_cost_usd": 0.5}


def ecrire_statu_quo_possible():
    """Une fin atteinte, déjà prolongée, deux cas seulement : le bilan tranche « statu quo » (moins de 30 étapes)."""
    ombre_semaine.ecrire_etat({**etat_de_test(), "debut": "2026-11-14", "fin": "2026-11-21", "prolongee": True})


class Horloge:
    """Le temps du budget, en secondes : avancé par les faux (un rejeu, un jugement) selon leur durée."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class FauxSemaine(FauxAvecSortiesSonnet):
    """Remplace `lancer` pour un passage : extraction, rejeu (sorties Sonnet via `sortie`). Un rejeu prend `duree`
    secondes sur l'horloge. `envoyes` garde les cas reçus par chaque rejeu."""

    def __init__(self, cas, sortie, horloge, duree=0.0):
        super().__init__(cas, sortie)
        self.horloge, self.duree = horloge, duree

    def __call__(self, argv, cwd=None):
        r = super().__call__(argv, cwd)
        if Path(argv[1]).name == "rejouer.py":
            self.horloge.t += self.duree
        return r


def faux_extraction_en_panne(argv, cwd=None):
    """Remplace `lancer` : `extraire_cas.py` sort en erreur réelle (pas un quota)."""
    return subprocess.CompletedProcess(argv, 1, "", "boom")


class FauxJuge:
    """Remplace `banc.claude` : chaque jugement relève un bug vu des deux rapports, coûte 0,10 $ et prend `duree`
    secondes. `appels` compte les jugements réellement lancés."""

    def __init__(self, horloge, duree=0.0, illisibles=0):
        self.horloge, self.duree, self.illisibles, self.appels = horloge, duree, illisibles, []

    def __call__(self, prompt, **_):
        self.appels.append(prompt)
        self.horloge.t += self.duree
        if len(self.appels) <= self.illisibles:  # les premiers appels répondent hors format
            return {"result": "désolé, je ne peux pas répondre au format demandé", "total_cost_usd": 0.1}
        return {"result": json.dumps(JUGEMENT_BUG), "total_cost_usd": 0.1}


class FauxBascule:
    """Remplace ouvrir, suivre, reinstaller et pr_de_bascule de `bascule_relecteur` : `suivis` donne l'état de la PR à
    chaque passage (le dernier se répète), `refus` fait refuser l'ouverture, `reinstall_ok` dit si la version relue est
    bien installée. `ouvertures` garde les dates passées à ouvrir ; `prs` les PR déjà créées, par date de branche.
    Aucun appel à git ni à gh."""

    def __init__(self, suivis=("ouverte",), refus=None, reinstall_ok=True):
        self.suivis, self.refus, self.reinstall_ok = list(suivis), refus, reinstall_ok
        self.reinstallations = 0
        self.ouvertures = []
        self.prs = {}

    def ouvrir(self, chiffres, date, a_blanc=False):
        self.ouvertures.append(date)
        if self.refus:
            raise bf.BasculeBloquee(self.refus)
        self.prs[date] = URL
        return URL

    def pr_de_bascule(self, date):
        return self.prs.get(date)

    def suivre(self, url):
        return self.suivis.pop(0) if len(self.suivis) > 1 else self.suivis[0]

    def reinstaller(self, version_attendue=None):
        self.reinstallations += 1
        return {"version": "0.89.0", "model": "sonnet", "ok": self.reinstall_ok}


class FauxBasculeCoupee(FauxBascule):
    """`gh pr create` réussit, puis le passage meurt avant d'écrire son état : la PR existe, l'état ne la connaît pas."""

    def ouvrir(self, chiffres, date, a_blanc=False):
        self.ouvertures.append(date)
        self.prs[date] = URL
        raise RuntimeError("coupure après gh pr create")


class FauxBasculeRefusee(FauxBascule):
    """La PR est créée, mais `gh pr create` ne rend pas d'URL : la bascule est refusée en portant le lien de la PR."""

    def ouvrir(self, chiffres, date, a_blanc=False):
        self.ouvertures.append(date)
        self.prs[date] = URL
        raise bf.BasculeBloquee("gh pr create n'a pas rendu d'URL", url=URL)


def installer(monkeypatch, tmp_path, *, cas, sortie=sonnet_ok, duree=0.0, juge_duree=0.0, illisibles=0, bascule=None,
              lancer=None):
    """Remplace tout ce qui sort du poste (rejeu, jugement, PR, réinstallation) et l'horloge ; les données vont dans
    tmp_path, jamais sous le vrai BANC_DONNEES."""
    monkeypatch.setattr(banc, "DONNEES", tmp_path)
    horloge = Horloge()
    faux_lancer = lancer or FauxSemaine(cas, sortie, horloge, duree)
    juge = FauxJuge(horloge, juge_duree, illisibles)
    faux_bascule = bascule or FauxBascule()
    monkeypatch.setattr(ombre_semaine, "lancer", faux_lancer)
    monkeypatch.setattr(ombre_semaine, "horloge", horloge)
    monkeypatch.setattr(banc, "claude", juge)
    monkeypatch.setattr(bf, "ouvrir", faux_bascule.ouvrir)
    monkeypatch.setattr(bf, "suivre", faux_bascule.suivre)
    monkeypatch.setattr(bf, "reinstaller", faux_bascule.reinstaller)
    monkeypatch.setattr(bf, "pr_de_bascule", faux_bascule.pr_de_bascule, raising=False)
    return SimpleNamespace(lancer=faux_lancer, juge=juge, bascule=faux_bascule)


def test_une_seule_annonce_sur_toute_la_sequence(tmp_path, monkeypatch):
    # Panne attrapée : une phase (collecte, bilan, PR, fini) répète son message, ou la bascule s'annonce deux fois.
    installer(monkeypatch, tmp_path, cas=cas_nombreux(30), bascule=FauxBascule(suivis=["ouverte", "ouverte", "mergee"]))
    instants = [a(21, 9)] + [a(j) for j in range(22, 29)] + heures(a(28, 4), 9)
    passages = [ombre_semaine.passage(t) for t in instants]

    assert all(code == 0 for code, _ in passages)
    annonces = [msg for _, msg in passages if msg != SILENCE]
    assert len(annonces) == 1
    assert annonces[0].startswith(
        f"{MENTION} Ombre Sonnet, 30 étapes du 2026-11-21 au 2026-11-28 : BASCULE (Sonnet égale Opus) — ")
    assert annonces[0].endswith(f"PR : {URL} mergée, plans-notion 0.89.0 réinstallé et vérifié.")
    assert ombre_semaine.lire_etat()["phase"] == "fini"


def test_un_passage_en_fini_reste_silencieux(tmp_path, monkeypatch):
    # Panne attrapée : après la décision (statu quo), chaque passage suivant ré-annonce la décision au lieu de se taire.
    installer(monkeypatch, tmp_path, cas=cas_nombreux(2))
    ecrire_statu_quo_possible()

    premier = ombre_semaine.passage(a(21))
    suivants = [ombre_semaine.passage(a(21, h)) for h in (4, 5, 6)]

    assert premier[0] == 0
    assert premier[1].startswith(
        f"{MENTION} Ombre Sonnet, 2 étapes du 2026-11-14 au 2026-11-21 : STATU QUO — "
        "pas assez d'étapes (2 étapes, 2 bugs réels) ; ")
    assert premier[1].endswith(". Pas de PR.")
    assert suivants == [(0, SILENCE)] * 3
    assert ombre_semaine.lire_etat()["phase"] == "fini"


def test_la_prolongation_ne_produit_aucun_message(tmp_path, monkeypatch):
    # Panne attrapée : une prolongation (moins de 30 étapes) annonce quelque chose, ou ne repousse pas la fin.
    installer(monkeypatch, tmp_path, cas=cas_nombreux(2))
    ombre_semaine.passage(a(21, 9))

    assert ombre_semaine.passage(a(28)) == (0, SILENCE)
    etat = ombre_semaine.lire_etat()
    assert (etat["prolongee"], etat["phase"], etat["fin"]) == (True, "collecte", "2026-12-05")
    assert ombre_semaine.passage(a(28, 4)) == (0, SILENCE)


def test_passage_coupe_au_budget_reprend_sans_rien_refaire(tmp_path, monkeypatch):
    # Panne attrapée : la reprise après une coupure rejoue un cas déjà joué, refait un jugement déjà rangé, ou compte
    # deux fois la dépense. Un rejeu et un jugement prennent 1 000 s : le budget coupe après chaque lot et après trois
    # jugements, et chaque passage doit reprendre là où le précédent s'est arrêté.
    faux = installer(monkeypatch, tmp_path, cas=cas_nombreux(8), duree=1000.0, juge_duree=1000.0)
    passages = [ombre_semaine.passage(t) for t in (a(21, 9), a(22), a(23))]
    jugements_par_passage = []
    # Un lot = un cas (LOT = 1) : la collecte du 28 prend cinq passages, puis le bilan commence. La boucle s'arrête à la
    # décision « prolonger », qui remet la phase en collecte et repousse la fin.
    for h in range(20):
        passages.append(ombre_semaine.passage(a(28) + timedelta(hours=h)))
        jugements_par_passage.append(len(faux.juge.appels))
        if ombre_semaine.lire_etat()["prolongee"]:
            break

    assert all(msg == SILENCE for _, msg in passages)
    premier_bilan = next(n for n in jugements_par_passage if n)  # cumul des jugements au premier passage de bilan
    assert premier_bilan == 3  # ce passage s'arrête après trois jugements (2 100 s)
    ids_rejoues = [c["id"] for envoi in faux.lancer.envoyes for c in envoi]
    assert len(ids_rejoues) == 8 and len(set(ids_rejoues)) == 8
    assert len(faux.juge.appels) == 16  # huit étapes, deux passages de juge chacune : aucun jugement refait
    assert ombre_semaine.lire_etat()["prolongee"] is True  # le bilan est allé au bout


def test_erreur_de_quota_repetee_n_est_annoncee_qu_une_fois(tmp_path, monkeypatch):
    # Panne attrapée : un quota répété à chaque passage est redit à chaque passage, ou le cas refusé est compté comme
    # joué (il ne sera alors jamais rejoué quand le quota reviendra).
    ligne = "API Error: 402 Payment Required, out of extra usage · réessayer plus tard"
    faux = installer(monkeypatch, tmp_path, cas=cas_nombreux(1), sortie=lambda cas: {"erreur": ligne, "is_error": True})

    passages = [ombre_semaine.passage(a(21 + j)) for j in range(5)]

    assert passages[0] == (0, f"ombre-sonnet : {ligne}")
    assert passages[1:] == [(0, SILENCE)] * 4
    assert len(faux.lancer.envoyes) == 5  # chaque passage a retenté le cas
    assert ombre_semaine.lire_etat()["joues"] == {}


def test_quota_du_juge_est_annonce_sans_compter_d_essai(tmp_path, monkeypatch):
    # Panne attrapée : un quota du juge classé « réponse illisible » compte un essai, et l'étape sort au troisième sans
    # message. Le quota doit être annoncé avec le texte du service, et l'étape rester au bilan.
    ligne = "API Error: 402 Payment Required, out of extra usage · réessayer plus tard"
    installer(monkeypatch, tmp_path, cas=cas_nombreux(1))
    ombre_semaine.passage(a(21, 9))  # collecte : le cas est joué et son rapport Sonnet est rangé
    monkeypatch.setattr(banc, "claude", lambda prompt, **kw: {"is_error": True, "result": ligne, "total_cost_usd": 0.0})

    code, message = ombre_semaine.passage(a(28))

    assert code == 0
    assert message.startswith("ombre-sonnet : ") and ligne in message
    assert ombre_semaine.lire_etat()["essais"] == {}
    assert ombre_semaine.lire_etat()["exclus"] == []


def test_pr_sans_merge_en_24_h_annonce_bloquee_avec_le_lien(tmp_path, monkeypatch):
    # Panne attrapée : une PR jamais mergée reste muette à jamais, ou l'annonce bloquée perd le lien de la PR.
    installer(monkeypatch, tmp_path, cas=cas_nombreux(30), bascule=FauxBascule(suivis=["ouverte"]))
    instants = [a(21, 9)] + [a(j) for j in range(22, 29)] + heures(a(28, 4), 25)

    messages = [ombre_semaine.passage(t)[1] for t in instants]

    assert messages[:-1] == [SILENCE] * (len(messages) - 1)
    assert messages[-1] == (f"{MENTION} Ombre Sonnet, 30 étapes du 2026-11-21 au 2026-11-28 : "
                            f"BASCULE BLOQUÉE — PR {URL} non mergée en 24 h, le relecteur reste en Opus.")


def test_message_commence_exactement_par_la_mention(tmp_path, monkeypatch):
    # Panne attrapée : l'annonce sort sans la mention (le canal ne notifie personne) ou avec une espace de tête.
    installer(monkeypatch, tmp_path, cas=cas_nombreux(2))
    ecrire_statu_quo_possible()

    _, annonce = ombre_semaine.passage(a(21))

    assert annonce.startswith("<@U000TEST000> Ombre Sonnet, ")


@pytest.mark.parametrize("valeur", [None, ""], ids=["absente", "vide"])
def test_mention_absente_ou_vide_commence_par_ombre_sonnet(tmp_path, monkeypatch, valeur):
    # Panne attrapée : sans mention dans l'environnement, l'annonce sort quand même avec une mention écrite dans le script
    # (le dépôt public porte alors un identifiant en dur), ou avec une espace de tête avant « Ombre Sonnet, ».
    if valeur is None:
        monkeypatch.delenv("OMBRE_SONNET_MENTION")
    else:
        monkeypatch.setenv("OMBRE_SONNET_MENTION", valeur)
    installer(monkeypatch, tmp_path, cas=cas_nombreux(2))
    ecrire_statu_quo_possible()

    _, annonce = ombre_semaine.passage(a(21))

    assert annonce.startswith("Ombre Sonnet, 2 étapes du 2026-11-14 au 2026-11-21 : STATU QUO — ")


def test_ouverture_refusee_annonce_bloquee_sans_lien(tmp_path, monkeypatch):
    # Panne attrapée : une bascule refusée à l'ouverture reste en phase PR et réessaie sans fin, ou s'annonce comme une
    # PR qui existe alors qu'aucune n'a été ouverte.
    installer(monkeypatch, tmp_path, cas=cas_nombreux(30),
              bascule=FauxBascule(refus="worktree refusé : chemin recouvre le dépôt"))
    instants = [a(21, 9)] + [a(j) for j in range(22, 29)] + [a(28, 4), a(28, 5)]

    messages = [ombre_semaine.passage(t)[1] for t in instants]

    assert messages[-2] == (f"{MENTION} Ombre Sonnet, 30 étapes du 2026-11-21 au 2026-11-28 : "
                            "BASCULE BLOQUÉE — worktree refusé : chemin recouvre le dépôt, le relecteur reste en Opus.")
    assert messages[-1] == SILENCE
    assert ombre_semaine.lire_etat()["phase"] == "fini"


def test_reinstallation_non_verifiee_est_refaite_puis_annoncee_apres_24_h(tmp_path, monkeypatch):
    # Panne attrapée : une réinstallation non vérifiée est tenue pour réussie, ou n'est jamais refaite au passage suivant.
    bascule = FauxBascule(suivis=["mergee"], reinstall_ok=False)
    installer(monkeypatch, tmp_path, cas=cas_nombreux(30), bascule=bascule)
    instants = [a(21, 9)] + [a(j) for j in range(22, 29)] + heures(a(28, 4), 25)

    messages = [ombre_semaine.passage(t)[1] for t in instants]

    assert messages[:-1] == [SILENCE] * (len(messages) - 1)
    assert messages[-1] == (f"{MENTION} Ombre Sonnet, 30 étapes du 2026-11-21 au 2026-11-28 : "
                            f"BASCULE BLOQUÉE — PR {URL} mergée mais réinstallation non vérifiée, "
                            "le relecteur reste en Opus.")
    assert bascule.reinstallations == 24  # une tentative à chaque passage suivant l'ouverture, de la 1re à la 24e heure


def test_passage_occupe_rend_silence_sans_toucher_a_l_etat(tmp_path, monkeypatch):
    # Panne attrapée : deux passages qui se chevauchent (cron relancé avant la fin du précédent) écrivent l'état l'un
    # sur l'autre, ou annoncent deux fois.
    installer(monkeypatch, tmp_path, cas=cas_nombreux(2))
    ombre_semaine.racine().mkdir(parents=True, exist_ok=True)

    with open(ombre_semaine.racine() / "verrou", "w") as tenu:
        fcntl.flock(tenu, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert ombre_semaine.passage(a(21, 9)) == (0, SILENCE)

    assert not (ombre_semaine.racine() / "etat.json").exists()


def test_erreur_reelle_rend_une_ligne_et_le_code_1(tmp_path, monkeypatch):
    # Panne attrapée : une erreur réelle (ici l'extraction en panne) sort muette avec le code 0, ou sort un verdict.
    installer(monkeypatch, tmp_path, cas=[], lancer=faux_extraction_en_panne)

    assert ombre_semaine.passage(a(21, 9)) == (1, "ombre-sonnet : RuntimeError : extraire_cas.py a échoué (1) : boom")


def test_cron_imprime_le_message_et_rend_son_code(monkeypatch, capsys):
    # Panne attrapée : --cron avale le message, ou rend 0 quand le passage a échoué (le superviseur ne voit rien).
    monkeypatch.setattr(ombre_semaine, "passage", lambda maintenant: (1, "ombre-sonnet : x"))

    assert ombre_semaine.main(["--cron"]) == 1
    assert capsys.readouterr().out == "ombre-sonnet : x\n"


def test_jugement_illisible_sort_de_l_etape_au_troisieme_essai(tmp_path, monkeypatch):
    # Panne attrapée : un jugement illisible exclut l'étape dès le premier ou le deuxième essai (elle disparaît du bilan
    # sans cause), ou jamais (le bilan rappelle le juge sans fin). La règle est : trois essais, puis exclusion.
    faux = installer(monkeypatch, tmp_path, cas=cas_nombreux(1), illisibles=3)

    ombre_semaine.passage(a(21, 9))
    ombre_semaine.passage(a(28))

    id_ = faux.lancer.envoyes[0][0]["id"]
    assert len(faux.juge.appels) == 3  # trois appels, aucun de plus pour cette étape
    assert ombre_semaine.lire_etat()["exclus"] == [id_]


def test_chaque_lot_de_rejeu_porte_un_seul_cas(tmp_path, monkeypatch):
    # Panne attrapée : un lot de six cas, dont le premier passe seul avant les cinq autres (rejouer.py), dure jusqu'à deux
    # fois le délai d'un cas : un passage de 3 600 s ne tient plus. Un lot ne porte qu'un cas.
    faux = installer(monkeypatch, tmp_path, cas=cas_nombreux(3))

    ombre_semaine.passage(a(21, 9))

    assert [len(envoi) for envoi in faux.lancer.envoyes] == [1, 1, 1]


def test_coupure_apres_gh_pr_create_reprend_la_pr_sans_rappeler_ouvrir(tmp_path, monkeypatch):
    # Panne attrapée : un passage coupé entre `gh pr create` et l'écriture de l'état fait rappeler `ouvrir` au passage
    # suivant ; le push est refusé et le cron annonce « BASCULE BLOQUÉE » alors que la PR est prête. Le réessai, le
    # lendemain, doit retrouver la PR de la date du premier essai (la branche ne change pas) sans rappeler `ouvrir`.
    bascule = FauxBasculeCoupee(suivis=["mergee"])
    installer(monkeypatch, tmp_path, cas=cas_nombreux(30), bascule=bascule)
    instants = [a(21, 9)] + [a(j) for j in range(22, 29)] + [a(28, 4), a(29, 4), a(29, 5)]

    messages = [ombre_semaine.passage(t)[1] for t in instants]

    assert bascule.ouvertures == ["2026-11-28"]
    assert messages[8].startswith("ombre-sonnet : RuntimeError")  # la coupure, lue comme une erreur réelle
    assert messages[9] == SILENCE  # la PR retrouvée est suivie, pas annoncée bloquée
    assert messages[10].endswith(f"PR : {URL} mergée, plans-notion 0.89.0 réinstallé et vérifié.")
    assert "BLOQUÉE" not in " ".join(messages)


def test_pr_creee_puis_refusee_se_suit_sans_annonce_bloquee(tmp_path, monkeypatch):
    # Panne attrapée : un refus d'ouverture qui porte déjà le lien de la PR (PR créée, URL absente de gh) est annoncé
    # « BASCULE BLOQUÉE » alors que la PR existe et sera mergée. Le cron la suit, et n'annonce qu'une fois.
    bascule = FauxBasculeRefusee(suivis=["mergee"])
    installer(monkeypatch, tmp_path, cas=cas_nombreux(30), bascule=bascule)
    instants = [a(21, 9)] + [a(j) for j in range(22, 29)] + [a(28, 4), a(28, 5)]

    messages = [ombre_semaine.passage(t)[1] for t in instants]

    annonces = [m for m in messages if m != SILENCE]
    assert len(annonces) == 1
    assert annonces[0].endswith(f"PR : {URL} mergée, plans-notion 0.89.0 réinstallé et vérifié.")
    assert bascule.ouvertures == ["2026-11-28"]


def test_jugement_illisible_compte_son_cout_dans_le_plafond(tmp_path, monkeypatch):
    # Panne attrapée : un jugement illisible est payé, mais son coût ne rejoint jamais `cout_total` : le plafond de la
    # semaine ne voit pas la dépense réelle. Trois essais illisibles à 0,10 $ ajoutent 0,30 $.
    installer(monkeypatch, tmp_path, cas=cas_nombreux(1), illisibles=3)
    ombre_semaine.passage(a(21, 9))
    avant = ombre_semaine.lire_etat()["cout_total"]

    ombre_semaine.passage(a(28))

    assert round(ombre_semaine.lire_etat()["cout_total"] - avant, 2) == 0.3
