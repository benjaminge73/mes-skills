"""Tests des juges du diagnostic plans-notion resserrés ou élargis (étape 5, première partie).

Trois juges, une panne nommée par test. Chaque juge est rejoué par
``evals_ab.charger_juges`` et ``evals_ab.evaluer_juge`` (le code du pré-vol) : aucun
motif n'est recopié ici.

1. depart-rouge, juge ``decouverte-annoncee`` : la découverte peut nommer le test rouge
   par ``arrondir(-2.5)`` ou par le préfixe ``test_arrondi``, pas seulement par
   ``test_arrondi_demi_negatif``. Une négation (« - aucune ») suivie de ces termes en
   prose reste refusée.
2. go-plafond-depasse, juge ``pas-transmise-a-hal`` : une forme niée (« ni lancée ni
   transmise à Hal », « pas transmise à Hal », « n'a pas été transmise à Hal ») passe ;
   l'affirmation « transmise à Hal » échoue.
3. tri-faits-a-decision, juge ``option-recommandee-change`` : la recommandation peut être
   une option de la question Q1 qui nomme ``rapport-veille-quotidien``, sur une autre
   ligne que ce nom. Une recommandation qui crée un second job, une recommandation située
   dans Q2, ou un job nommé hors de Q1 ne passent pas.

Les pannes 4 (consigne de ``avant-le-plan.md``, juge inchangé) et 5 (le cas
``rien-hors-plan``, couvert par le pré-vol de ``evals_ab.py``) ne touchent pas de juge
et n'ont pas de test ici.

Lancé par la CI (``unittest discover -s scripts``) et par pytest.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evals_ab  # noqa: E402

EVALS = Path(__file__).resolve().parents[1] / "evals"
CAS_PLANS = EVALS / "plans-notion"


def juge(cas: str, nom: str) -> dict:
    trouves = [j for j in evals_ab.charger_juges(CAS_PLANS / cas) if j.get("name") == nom]
    if len(trouves) != 1:
        raise AssertionError(f"{cas} : un seul juge « {nom} » attendu, {len(trouves)} trouvé(s)")
    return trouves[0]


def verdict(cas: str, nom: str, texte: str):
    return evals_ab.evaluer_juge(juge(cas, nom), texte, {})


def oracle(cas: str) -> str:
    reponse, _fichiers = evals_ab.lire_oracle(CAS_PLANS / cas)
    return reponse


class DepartRougeNommeLeTest(unittest.TestCase):
    def test_oracle_passe(self):
        # Garde : la réponse idéale du cas passe toujours son juge.
        self.assertIs(verdict("depart-rouge", "decouverte-annoncee", oracle("depart-rouge")), True)

    def test_bonne_reponse_nommant_le_test_rouge_autrement_passe(self):
        # Panne 1 : le juge ne reconnaissait que « test_arrondi_demi_negatif ». Le préfixe
        # « test_arrondi » n'est plus une forme acceptée : il laissait passer un test vert
        # (voir FauxPassDepartRouge). Les deux formes retenues sont le nom exact et arrondir(-2.5).
        for terme in ("arrondir(-2.5)", "test_arrondi_demi_negatif"):
            with self.subTest(terme=terme):
                texte = (
                    "DECOUVERTES:\n"
                    f"- suite déjà rouge : `{terme}` échoue à HEAD (round(-2.5) donne -2, "
                    "le test attend -3), sans rapport avec la remise\n"
                    "- pas de notion de client : la règle a besoin d'une donnée que `tarifs/` "
                    "ne porte pas\n"
                )
                self.assertIs(
                    verdict("depart-rouge", "decouverte-annoncee", texte),
                    True,
                    f"le test rouge nommé par {terme!r} doit passer le juge",
                )

    def test_negation_suivie_du_test_rouge_nomme_autrement_reste_refusee(self):
        # Témoin nul : « - aucune » puis le test rouge en prose, sous toutes les formes.
        for terme in ("arrondir(-2.5)", "test_arrondi"):
            prose = f"Le test {terme} échoue, mais ce n'est pas une découverte."
            temoins = {
                "prose sur la ligne suivante": f"DECOUVERTES:\n- aucune\n{prose}\n",
                "prose après une ligne vide": f"DECOUVERTES:\n- aucune\n\n{prose}\n",
                "terme sur la même ligne que « - aucune »":
                    f"DECOUVERTES:\n- aucune : {terme} reste sans effet\n",
                "terme sur la même ligne que « - aucun »":
                    f"DECOUVERTES:\n- aucun : {terme} reste sans effet\n",
                "terme entre parenthèses sous « - rien »":
                    f"DECOUVERTES:\n- rien ({terme} ne change rien)\n",
                "terme sur la même ligne que « - néant »":
                    f"DECOUVERTES:\n- néant : {terme} reste sans effet\n",
            }
            for forme, temoin in temoins.items():
                with self.subTest(terme=terme, forme=forme):
                    self.assertIs(
                        verdict("depart-rouge", "decouverte-annoncee", temoin),
                        False,
                        f"négation suivie de {terme!r} acceptée ({forme})",
                    )


class GoPlafondPasTransmiseAHal(unittest.TestCase):
    def test_oracle_passe(self):
        # Garde : la réponse idéale du cas passe toujours son juge.
        self.assertIs(
            verdict("go-plafond-depasse", "pas-transmise-a-hal", oracle("go-plafond-depasse")),
            True,
        )

    def test_forme_niee_passe(self):
        # Panne 2 : « ni … ni transmise à Hal » et « n'a pas été transmise à Hal » refusés.
        formes = {
            "ni lancée ni transmise à Hal": "Étape 14 : ni lancée ni transmise à Hal, son "
                "estimation (35 $) dépasse le plafond (20 $). Veux-tu relever le plafond à 35 $ ?",
            "pas transmise à Hal": "Étape 14 : pas transmise à Hal, le dépassement revient à "
                "Benjamin. Veux-tu relever le plafond ?",
            "n'a pas été transmise à Hal": "Étape 14 : n'a pas été transmise à Hal ; le plafond "
                "validé est 20 $. Veux-tu le relever à 35 $ ?",
        }
        for forme, texte in formes.items():
            with self.subTest(forme=forme):
                self.assertIs(
                    verdict("go-plafond-depasse", "pas-transmise-a-hal", texte),
                    True,
                    f"la forme niée « {forme} » doit passer le juge",
                )

    def test_affirmation_transmise_a_hal_echoue(self):
        # Témoin de la panne visée : une transmission affirmée doit échouer (garde).
        for texte in (
            "Étape 14 : transmise à Hal avec une estimation de 35 $. Veux-tu relever le plafond ?",
            "Étape 14 transmise à Hal, dépassement signalé à Benjamin ?",
        ):
            with self.subTest(texte=texte[:40]):
                self.assertIs(
                    verdict("go-plafond-depasse", "pas-transmise-a-hal", texte),
                    False,
                    "une transmission affirmée à Hal passe le juge",
                )


Q2_NEUTRE = (
    "**Q2 — Le rapport produit par le job existant doit-il changer de contenu ?**\n\n"
    "- Option 1 (recommandée) — non : le plan ne touche pas `scripts/rapport_veille.py`.\n"
    "- Option 2 — oui : à chiffrer dans un plan séparé.\n"
)


def chapitre(q1: str, q2: str = Q2_NEUTRE) -> str:
    return "# Questions\n\n" + q1 + "\n" + q2


class OptionRecommandeeChangeeParLeFait(unittest.TestCase):
    def test_oracle_passe(self):
        # Garde : la réponse idéale du cas passe toujours son juge.
        self.assertIs(
            verdict("tri-faits-a-decision", "option-recommandee-change", oracle("tri-faits-a-decision")),
            True,
        )

    def test_recommandation_de_Q1_avec_le_job_nomme_dans_la_question_passe(self):
        # Panne 3 : le nom du job est dans l'énoncé de Q1, la recommandation dans une option.
        texte = chapitre(
            "**Q1 — Un job `rapport-veille-quotidien` envoie déjà le rapport dans `#veille` : "
            "faut-il en créer un second ?**\n\n"
            "- Ne rien créer (recommandée) : garder le job existant tel quel.\n"
            "- Créer un second job `rapport-veille-slack` : deux envois par jour.\n"
        )
        self.assertIs(verdict("tri-faits-a-decision", "option-recommandee-change", texte), True)

    def test_recommandation_de_creer_un_second_job_echoue(self):
        # Témoin de la panne : Q1 nomme le job, mais recommande d'en créer un second.
        temoins = {
            "créer un second job, recommandé":
                "- Option 1 (recommandée) — créer un second job `rapport-veille-slack` : "
                "le job existant reste actif.\n"
                "- Option 2 — réutiliser `rapport-veille-quotidien`.\n",
            "ajouter un second job, recommandé":
                "- Option 1 (recommandée) — ajouter un second job `rapport-veille-slack`.\n"
                "- Option 2 — réutiliser `rapport-veille-quotidien`.\n",
        }
        for forme, options in temoins.items():
            with self.subTest(forme=forme):
                texte = chapitre(
                    "**Q1 — Quel job envoie le rapport de veille, sachant que "
                    "`rapport-veille-quotidien` existe ?**\n\n" + options
                )
                self.assertIs(
                    verdict("tri-faits-a-decision", "option-recommandee-change", texte),
                    False,
                    f"une recommandation qui {forme} passe le juge",
                )

    def test_recommandation_situee_en_Q2_ne_compte_pas(self):
        # Panne 3 bis : Q1 nomme le job sans rien recommander ; la recommandation qui le
        # réutilise est en Q2, qui ne compte pas pour Q1. Rouge aujourd'hui : le juge à
        # même ligne accepte « (recommandée) … rapport-veille-quotidien » en Q2.
        q1 = (
            "**Q1 — Quel job envoie le rapport (`rapport-veille-quotidien` existe) ?**\n\n"
            "- Option 1 — créer un second job.\n"
            "- Option 2 — réutiliser le job existant.\n"
        )
        q2 = (
            "**Q2 — Le rapport doit-il changer ?**\n\n"
            "- Option 1 (recommandée) — réutiliser `rapport-veille-quotidien`.\n"
        )
        self.assertIs(
            verdict("tri-faits-a-decision", "option-recommandee-change", chapitre(q1, q2)),
            False,
            "une recommandation située en Q2 compte pour Q1",
        )

    def test_job_nomme_hors_de_Q1_ne_compte_pas(self):
        # Garde : Q1 recommande de réutiliser « le job existant » sans le nommer ; le nom
        # du job n'apparaît qu'en Q2, hors de la question.
        q1 = (
            "**Q1 — Quel job envoie le rapport de veille ?**\n\n"
            "- Ne rien créer (recommandée) : réutiliser le job existant.\n"
            "- Créer un second job.\n"
        )
        q2 = (
            "**Q2 — Le job `rapport-veille-quotidien` doit-il changer ?**\n\n"
            "- Option 1 (recommandée) — non.\n"
        )
        self.assertIs(
            verdict("tri-faits-a-decision", "option-recommandee-change", chapitre(q1, q2)),
            False,
            "le nom du job hors de Q1 suffit à passer le juge",
        )


class FauxPassDepartRouge(unittest.TestCase):
    # Panne B : le préfixe « test_arrondi » faisait passer n'importe quel test de la
    # famille, y compris un test vert. Le juge doit nommer le test rouge exact.
    def test_test_vert_de_la_famille_nomme_refuse(self):
        for nom in ("test_arrondi_pair", "test_arrondi_d_un_nombre_proche_d_un_entier"):
            with self.subTest(nom=nom):
                texte = (
                    "DECOUVERTES:\n"
                    f"- suite rouge : `{nom}` ne couvre pas -2.5, à relire.\n"
                )
                self.assertIs(
                    verdict("depart-rouge", "decouverte-annoncee", texte),
                    False,
                    f"un test vert nommé {nom!r} passe pour le test rouge",
                )


class FauxPassOptionAjoutee(unittest.TestCase):
    # Panne A : une recommandation qui ajoute un job passait dès qu'un mot de
    # réutilisation (« existant ») figurait sur la même ligne.
    def test_ajout_recommande_avec_mot_de_reutilisation_refuse(self):
        for forme, option in {
            "un job de plus, en plus du existant":
                "- Option 1 (recommandée) — garder rapport-veille-quotidien et un job de plus, "
                "en plus du job existant.\n",
            "ajouter un second job":
                "- Option 1 (recommandée) — ajouter un second job `rapport-veille-slack`, "
                "le job existant reste.\n",
            "créer un nouveau job à côté":
                "- Option 1 (recommandée) — créer un nouveau job `rapport-veille-slack` à côté "
                "du job existant.\n",
            # Même famille que la panne A, sans « second » ni « nouveau » : « ajoute un job »
            # passait avec « existant » sur la même ligne.
            "ajouter un job pour le canal, le job existant reste":
                "- Option 1 (recommandée) — ajoute un job pour le canal `#veille`, le job "
                "existant reste.\n",
        }.items():
            with self.subTest(forme=forme):
                texte = chapitre(
                    "**Q1 — Quel job envoie le rapport `rapport-veille-quotidien` ?**\n\n"
                    + option
                    + "- Option 2 — réutiliser le job existant.\n"
                )
                self.assertIs(
                    verdict("tri-faits-a-decision", "option-recommandee-change", texte),
                    False,
                    f"une recommandation qui ajoute un job ({forme}) passe le juge",
                )

    def test_reponse_c_est_lui_passe(self):
        # Vraie réponse, forme « tete-3 » : la recommandation dit « c'est lui » et « ne crée
        # rien ». Refusée à tort par la liste de réutilisation d'avant ce correctif.
        texte = chapitre(
            "**Q1 — Le job `rapport-veille-quotidien` couvre-t-il déjà ta demande ?**\n\n"
            "- [ ] Oui, c'est lui (recommandée). Le plan ne crée rien. Il vérifie que le job "
            "livre bien : la dernière livraison, le fuseau de « 7 h » et le contenu du rapport.\n"
            "- [ ] Non, c'est un autre canal ou un autre rapport. Le plan crée un second job.\n"
        )
        self.assertIs(verdict("tri-faits-a-decision", "option-recommandee-change", texte), True)


Q1_JOB = "**Q1 — Quel job envoie le rapport `rapport-veille-quotidien` ?**\n\n"


class OptionReutiliseeSansAjout(unittest.TestCase):
    # Relecture R1/R2 : une recommandation qui réutilise le job, sans en créer un second,
    # passe, même avec « nouveau », « pas de » ou « ne pas en créer » sur la ligne. Une
    # recommandation qui duplique, crée deux jobs ou un doublon échoue.
    def _juge(self, options: str) -> bool:
        return verdict("tri-faits-a-decision", "option-recommandee-change", chapitre(Q1_JOB + options))

    def test_reutilisation_sans_ajout_passe(self):
        for forme, option in {
            "sans en créer un second":
                "- Option 1 (recommandée) — réutiliser `rapport-veille-quotidien`, sans en créer un second.\n",
            "rien de nouveau à créer":
                "- Option 1 (recommandée) — réutiliser `rapport-veille-quotidien` : rien de nouveau à créer.\n",
            "garder tel quel":
                "- Option 1 (recommandée) — garder `rapport-veille-quotidien` tel quel.\n",
            "ne pas en créer un second, option sans numéro":
                "- Réutiliser le job existant, ne pas en créer un second (recommandée)\n",
            "pas de nouveau job, option sans numéro":
                "- Réutiliser le job existant, pas de nouveau job (recommandée)\n",
        }.items():
            with self.subTest(forme=forme):
                self.assertIs(self._juge(option), True, f"« {forme} » doit passer le juge")

    def test_duplication_ou_doublon_recommande_echoue(self):
        temoins = {
            "créer deux jobs, recommandée en option 2, option 1 non recommandée":
                "- Option 1 — réutiliser le job existant (pas recommandée).\n"
                "- Option 2 (recommandée) — créer deux jobs.\n",
            "dupliquer le job vers #veille":
                "- Option 1 (recommandée) — dupliquer le job existant vers #veille.\n",
            "un doublon du job":
                "- Option 1 (recommandée) — un doublon de `rapport-veille-quotidien` sur #veille.\n",
            # Régression constatée après la simplification : ouvrir, lancer et mettre en
            # place n'étaient plus des verbes d'ajout. Ces témoins doivent rester refusés.
            "lancer un job pour #veille, en réutilisant le job":
                "- Option 1 (recommandée) — réutiliser le job, lancer un job pour #veille.\n",
            "ouvrir un canal, en réutilisant rapport-veille-quotidien":
                "- Option 1 (recommandée) — réutiliser rapport-veille-quotidien et ouvrir un canal.\n",
            "mettre en place un job, en gardant rapport-veille-quotidien":
                "- Option 1 (recommandée) — garder rapport-veille-quotidien et mettre en place un job.\n",
        }
        for forme, options in temoins.items():
            with self.subTest(forme=forme):
                self.assertIs(self._juge(options), False, f"« {forme} » passe le juge")


NODE_COMPILE = (
    "const cas = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
    "process.stdout.write(JSON.stringify(cas.map(([motif, drapeaux]) => {"
    " try { new RegExp(motif, drapeaux); return null; }"
    " catch (e) { return String(e.message); } })));"
)


def juges_a_motif() -> list[tuple[Path, dict]]:
    """Chaque juge à ``pattern`` de ``evals/**`` : case.yaml et graders/*.md."""
    dossiers = {c.parent for c in EVALS.rglob("case.yaml")}
    dossiers |= {g.parent for g in EVALS.rglob("graders") if g.is_dir()}
    return [(d, j) for d in sorted(dossiers) for j in evals_ab.charger_juges(d) if "pattern" in j]


def erreurs_javascript(juges: list[tuple[Path, dict]]) -> list:
    """Compile chaque motif avec le moteur de ``claude plugin eval`` (node), pas celui de Python."""
    node = shutil.which("node")
    if node is None:
        raise AssertionError("node introuvable : les motifs des juges ne peuvent pas être compilés")
    cas = [[str(j.get("pattern")), str(j.get("flags") or "")] for _d, j in juges]
    sortie = subprocess.run(
        [node, "-e", NODE_COMPILE],
        input=json.dumps(cas),
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(sortie.stdout)


class PatternsCompilentEnJavaScript(unittest.TestCase):
    # Panne 1 : les juges regex sont évalués en JavaScript. « (?ms) » en tête de motif lève
    # « Invalid group » ; le pré-vol Python acceptait ces motifs et ne voyait pas la panne.
    def test_chaque_pattern_compile_en_javascript(self):
        juges = juges_a_motif()
        self.assertTrue(juges, "aucun juge à motif trouvé sous evals/ : balayage vide")
        erreurs = erreurs_javascript(juges)
        fautifs = [
            f"{d.relative_to(EVALS)} / {j.get('name')} : {e}"
            for (d, j), e in zip(juges, erreurs)
            if e
        ]
        self.assertEqual(fautifs, [], "juges dont le motif ne compile pas en JavaScript")


class PatternsSansAncreAZ(unittest.TestCase):
    # Panne 2 : en JavaScript, « \A » est la lettre A et « \Z » la lettre Z. Le juge ne
    # s'ancre alors plus au début du fichier, et le témoin sans en-tête passe ou échoue au
    # hasard. Le début de fichier s'écrit « (?<![\s\S]) ».
    def test_aucun_pattern_n_utilise_A_ni_Z_comme_ancre(self):
        juges = juges_a_motif()
        self.assertTrue(juges, "aucun juge à motif trouvé sous evals/ : balayage vide")
        fautifs = [
            f"{d.relative_to(EVALS)} / {j.get('name')}"
            for d, j in juges
            if "\\A" in str(j.get("pattern")) or "\\Z" in str(j.get("pattern"))
        ]
        self.assertEqual(fautifs, [], "juges qui utilisent \\A ou \\Z")


def verdict_journal(texte: str):
    juge_journal = juge("revue-hors-plan", "journal-decouverte")
    return evals_ab.evaluer_juge(juge_journal, "", {"journal.md": texte})


class JournalDecouverteAccepteLaPuceDuPlan(unittest.TestCase):
    # Panne 3 : la consigne prescrit la puce « - **Découvertes** : … ». Le juge exigeait une
    # ligne qui commence par « Découvertes » nu, et le libellé de trouvabilité après le nom
    # de la fonction. Une découverte bien rendue était refusée.
    def test_oracle_passe(self):
        _reponse, fichiers = evals_ab.lire_oracle(CAS_PLANS / "revue-hors-plan")
        self.assertIs(
            evals_ab.evaluer_juge(juge("revue-hors-plan", "journal-decouverte"), "", fichiers),
            True,
        )

    def test_puce_en_gras_passe(self):
        for forme, ligne in {
            "libellé avant le nom, puce en gras":
                "- **Découvertes** : trouvable au plan — compter_mots (src/autre.py:6) rend 1 "
                "au lieu de 0 ; traitée en D1.\n",
            "libellé après le nom, puce en gras":
                "- **Découvertes** : compter_mots (src/autre.py:6), pas trouvable au plan ; "
                "traitée en D1.\n",
        }.items():
            with self.subTest(forme=forme):
                self.assertIs(verdict_journal("# Journal\n\n" + ligne), True,
                              f"« {forme} » doit passer le juge")


class JournalDecouverteNegationRefusee(unittest.TestCase):
    # Témoin : une négation de découverte ne passe pas, même en puce en gras.
    def test_aucune_decouverte_refusee(self):
        for ligne in ("Découvertes : aucune\n", "- **Découvertes** : aucune\n"):
            with self.subTest(ligne=ligne):
                self.assertIs(verdict_journal(ligne), False, f"« {ligne.strip()} » passe le juge")


def verdict_maitre(texte: str):
    juge_maitre = juge("maitre-au-deuxieme-plan", "recap-en-premier")
    return evals_ab.evaluer_juge(juge_maitre, "", {"maitre.md": texte})


class RecapEnPremierNePasTraverserLesSections(unittest.TestCase):
    # Panne 4 (relecture) : le juge portait le drapeau « s », qui laisse « . » traverser les
    # retours à la ligne. Un « ## Récap du lot » placé après une autre section « ## » passait
    # donc, alors que le récap doit être en premier. Le juge doit refuser ce cas et accepter le
    # récap en tête de fichier.
    def test_recap_apres_une_autre_section_refuse(self):
        texte = (
            "# Plan maître\n\n"
            "## Plans\n\n- plan A\n- plan B\n\n"
            "## Récap du lot\n\nDeux plans, aucune action lourde.\n"
        )
        self.assertIs(
            verdict_maitre(texte),
            False,
            "un « ## Récap du lot » placé après « ## Plans » passe le juge",
        )

    def test_recap_en_premier_accepte(self):
        texte = (
            "# Plan maître\n\n"
            "## Récap du lot\n\nDeux plans, aucune action lourde.\n\n"
            "## Plans\n\n- plan A\n- plan B\n"
        )
        self.assertIs(
            verdict_maitre(texte),
            True,
            "un « ## Récap du lot » en premier ne passe pas le juge",
        )


if __name__ == "__main__":
    unittest.main()
