"""Tests de ``cout-plan.py`` : le coût réel d'un plan Notion, à partir des journaux.

Le script retrouve les sessions dont un journal (``projets/**/*.jsonl``) cite
une écriture Notion qui vise la page (ou une commande Composio qui la vise), demande à ``ccusage session
--json`` leurs tokens, et chiffre ces tokens sur ``grille-tarifs.json``.

Aucun test n'appelle le vrai ``ccusage`` : un faux exécutable ``ccusage``,
posé en tête du PATH, rend une sortie fixée à l'avance. Chaque cas lance le
script en vrai sous-processus, sur un dossier de journaux fabriqué dans un
``tempfile.TemporaryDirectory``, et observe la sortie et le code retour.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SCRIPT = RACINE / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts" / "cout-plan.py"

PAGE = "aaaa1111bbbb2222cccc3333dddd4444"
PAGE_TIRET = "aaaa1111-bbbb-2222-cccc-3333dddd4444"
PAGE_AUTRE = "eeee5555ffff6666aaaa7777bbbb8888"

SID_CITE = "11111111-2222-4333-8444-555555555555"
SID_NON = "22222222-3333-4444-8555-666666666666"
SID_HORS = "33333333-4444-4555-8666-777777777777"
SID_LIT = "44444444-5555-4666-8777-888888888888"
SID_ARGS = "55555555-6666-4777-8888-999999999999"
SID_HEREDOC = "66666666-7777-4888-8999-aaaaaaaaaaaa"
SID_INLINE = "77777777-8888-4999-8aaa-bbbbbbbbbbbb"
SID_AUTRE = "88888888-9999-4aaa-8bbb-cccccccccccc"
SID_AUTRE_COMPOSIO = "99999999-aaaa-4bbb-8ccc-dddddddddddd"
SID_BRIEF = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
SID_SCRIPT = "bbbbbbbb-cccc-4ddd-8eee-ffffffffffff"
SID_DISQUE = "cccccccc-dddd-4eee-8fff-000000000001"
SID_MULTI = "dddddddd-eeee-4fff-8000-000000000002"
SID_PV = "eeeeeeee-ffff-4000-8111-000000000003"
SID_VOISIN = "ffffffff-0000-4111-8222-000000000004"
SID_HEREDOC2 = "00000000-1111-4222-8333-000000000005"
SID_URL_MCP = "12121212-3434-4565-8676-000000000006"
SID_URL_COMPOSIO = "23232323-4545-4676-8787-000000000007"
SID_COM = "13131313-2424-4535-8646-070707070707"
SID_HERESTRING = "14141414-2525-4646-8757-080808080808"
SID_REECRIT = "15151515-2626-4757-8868-090909090909"
SID_RELATIF = "16161616-2727-4868-8979-0a0a0a0a0a0a"

OPUS = "claude-opus-5-5"
SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-5-5"

# Grille de test : des prix distincts par champ, pour qu'une confusion entre
# lecture et écriture de cache se voie dans le total.
GRILLE = {
    "releve": "2026-10-12",
    "source": "fixture de test",
    "unite": "dollars par million de tokens",
    "modeles": {
        OPUS: {"entree": {"prix": 1, "derive": False}, "sortie": {"prix": 3, "derive": False},
               "lecture_cache": {"prix": 0.5, "derive": False},
               "ecriture_cache_5m": {"prix": 7, "derive": True},
               "ecriture_cache_1h": {"prix": 9, "derive": False}},
        SONNET: {"entree": {"prix": 2, "derive": False}, "sortie": {"prix": 10, "derive": False},
                 "lecture_cache": {"prix": 0.2, "derive": True},
                 "ecriture_cache_5m": {"prix": 2.5, "derive": True},
                 "ecriture_cache_1h": {"prix": 4, "derive": True}},
        HAIKU: {"entree": {"prix": 0.1, "derive": False}, "sortie": {"prix": 0.5, "derive": False},
                "lecture_cache": {"prix": 0.01, "derive": True},
                "ecriture_cache_5m": {"prix": 0.125, "derive": True},
                "ecriture_cache_1h": {"prix": 0.2, "derive": True}},
    },
}


MCP_ECRITURE = "mcp__claude_ai_Notion__notion-update-page"


def lecture(page: str) -> dict:
    """Un appel de lecture de la page : ``notion-fetch``, qui ne modifie rien."""
    return {"name": "mcp__notion__notion-fetch", "input": {"id": page}}


def ecriture(page: str, texte: str = "contenu") -> dict:
    """Un appel d'écriture par le connecteur MCP, qui vise ``page`` (cible ``page_id``)."""
    return {"name": MCP_ECRITURE, "input": {"page_id": page, "command": "replace_content", "new_str": texte}}


def bash(commande: str) -> dict:
    return {"name": "Bash", "input": {"command": commande}}


def fichier(chemin: str, contenu: str) -> dict:
    """Un appel ``Write`` qui crée un fichier (ici un fichier d'arguments)."""
    return {"name": "Write", "input": {"file_path": chemin, "content": contenu}}


def maintenant() -> str:
    """L'horodatage d'une ligne de journal, au format de Claude Code (ISO 8601, UTC, suffixe « Z »)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def journal(projets: Path, sid: str, appels: list[dict], messages: list[dict] = ()) -> None:
    """Écrit ``<projets>/-depot/<sid>.jsonl`` : un message assistant par appel d'outil de
    ``appels`` (``name``, ``input``), puis un message assistant par entrée de ``messages``
    (``id``, ``model``, ``usage``). Chaque ligne porte un ``timestamp``, comme Claude Code."""
    dossier = projets / "-depot"
    dossier.mkdir(parents=True, exist_ok=True)
    lignes = []
    for i, appel in enumerate(appels):
        lignes.append(json.dumps({"type": "assistant", "sessionId": sid, "timestamp": maintenant(), "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": f"toolu_{i}",
                         "name": appel["name"], "input": appel["input"]}]}}))
    for m in messages:
        lignes.append(json.dumps({"type": "assistant", "sessionId": sid, "timestamp": maintenant(), "message": {
            "id": m["id"], "role": "assistant", "model": m["model"],
            "content": [{"type": "text", "text": "ok"}], "usage": m["usage"]}}))
    if not lignes:
        lignes.append(json.dumps({"type": "user", "sessionId": sid, "timestamp": maintenant(),
                                  "message": {"role": "user", "content": "bonjour"}}))
    (dossier / f"{sid}.jsonl").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def usage(cinq_min: int | None = None, une_heure: int | None = None) -> dict:
    """Le ``usage`` d'un message assistant, avec la ventilation ``cache_creation`` si elle est donnée."""
    u = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0}
    if cinq_min is None and une_heure is None:
        u["cache_creation_input_tokens"] = 0
        return u
    cinq_min = cinq_min or 0
    une_heure = une_heure or 0
    u["cache_creation_input_tokens"] = cinq_min + une_heure
    u["cache_creation"] = {"ephemeral_5m_input_tokens": cinq_min,
                           "ephemeral_1h_input_tokens": une_heure}
    return u


def bloc(modele: str, entree: int = 0, sortie: int = 0, lecture: int = 0, creation: int = 0) -> dict:
    """Une entrée ``modelBreakdowns`` de ccusage. Son ``cost`` est volontairement faux."""
    return {"modelName": modele, "inputTokens": entree, "outputTokens": sortie,
            "cacheReadTokens": lecture, "cacheCreationTokens": creation, "cost": 999.0}


def session(sid: str, blocs: list[dict]) -> dict:
    return {"agent": "claude", "period": sid,
            "metadata": {"lastActivity": "2026-10-12T08:00:00.000Z"},
            "modelsUsed": [b["modelName"] for b in blocs], "modelBreakdowns": blocs,
            "totalCost": 999.0, "totalTokens": 0, "inputTokens": 0, "outputTokens": 0,
            "cacheCreationTokens": 0, "cacheReadTokens": 0}


def faux_ccusage(racine: Path, sessions: list[dict]) -> Path:
    """Pose un ``ccusage`` factice qui rend ``sessions`` ; rend le dossier à mettre en tête du PATH."""
    bin_dir = racine / "bin"
    bin_dir.mkdir()
    fixture = racine / "ccusage.json"
    fixture.write_text(json.dumps({"session": sessions, "totals": {}}), encoding="utf-8")
    exe = bin_dir / "ccusage"
    exe.write_text(f"#!/bin/sh\ncat '{fixture}'\n", encoding="utf-8")
    exe.chmod(0o755)
    return bin_dir


def lancer(projets: Path, grille: Path, path: str, *extra: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PATH"] = path
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--page", PAGE, "--projets", str(projets),
         "--grille", str(grille), *extra],
        capture_output=True, text=True, env=env, timeout=120)


def montant(ligne: str) -> float:
    """Le premier montant « 12,3400 $ » d'une ligne, en nombre."""
    m = re.search(r"(\d[\d ]*,\d+) \$", ligne)
    if m is None:
        raise AssertionError(f"aucun montant en dollars dans : {ligne!r}")
    return float(m.group(1).replace(" ", "").replace(",", "."))


def ligne_du_modele(sortie: str, modele: str) -> str:
    lignes = [l for l in sortie.splitlines() if l.strip().startswith(modele)]
    if not lignes:
        raise AssertionError(f"aucune ligne pour {modele} dans la sortie :\n{sortie}")
    return lignes[0]


def ligne_du_total(sortie: str) -> str:
    lignes = [l for l in sortie.splitlines() if l.lower().startswith("total")]
    if not lignes:
        raise AssertionError(f"pas de ligne de total dans la sortie :\n{sortie}")
    return lignes[0]


class CoutPlan(unittest.TestCase):

    def setUp(self):
        self.assertTrue(SCRIPT.is_file(), f"cout-plan.py absent : {SCRIPT}")
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name)
        self.projets = self.racine / "projets"
        self.projets.mkdir()
        self.grille = self.racine / "grille.json"
        self.grille.write_text(json.dumps(GRILLE), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_une_session_qui_ne_cite_pas_la_page_n_est_pas_comptee(self):
        # Attrape : le script compte toutes les sessions que ccusage rend, au
        # lieu de ne retenir que celles dont un journal écrit la page.
        journal(self.projets, SID_CITE, [ecriture(PAGE_TIRET)])
        journal(self.projets, SID_NON, [ecriture(PAGE_AUTRE)])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_CITE, [bloc(OPUS, entree=1_000_000)]),
            session(SID_NON, [bloc(OPUS, entree=5_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_CITE, r.stdout)
        self.assertNotIn(SID_NON, r.stdout)
        self.assertNotIn("6 000 000", r.stdout, "les 5 000 000 entrées de la session non citée sont comptées")

    def test_un_modele_absent_de_la_grille_est_liste_a_part_jamais_chiffre_a_zero(self):
        # Attrape : un modèle hors grille sort chiffré à 0 $ au lieu d'être
        # signalé, et le total le fait disparaître en silence.
        journal(self.projets, SID_HORS, [ecriture(PAGE)])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_HORS, [bloc(OPUS, entree=1_000_000),
                               bloc("claude-inconnu-9", entree=500)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("hors grille", r.stdout)
        # Seules les lignes de modèle comptent : la ligne de session liste aussi
        # les modèles qu'elle a employés, et elle n'est pas un chiffrage.
        lignes = [l for l in r.stdout.splitlines() if l.strip().startswith("claude-inconnu-9")]
        self.assertTrue(lignes, f"le modèle hors grille n'apparaît pas :\n{r.stdout}")
        for l in lignes:
            self.assertIn("non chiffré", l, f"modèle hors grille présenté comme chiffré : {l!r}")
            self.assertNotIn("0,0000 $", l, f"modèle hors grille chiffré à zéro : {l!r}")

    def test_ccusage_absent_donne_un_message_clair_et_le_code_2(self):
        # Attrape : une trace Python au lieu d'un message, ou un autre code de
        # sortie quand l'outil externe manque.
        journal(self.projets, SID_CITE, [ecriture(PAGE)])
        vide = self.racine / "vide"
        vide.mkdir()
        r = lancer(self.projets, self.grille, str(vide))
        self.assertEqual(r.returncode, 2, f"code {r.returncode}, attendu 2 :\n{r.stderr}")
        self.assertIn("ccusage", r.stderr)
        self.assertIn("ccusage@20.0.30", r.stderr, "le message ne dit pas comment l'installer")
        self.assertNotIn("Traceback", r.stderr)

    def test_le_cout_suit_la_grille_champ_par_champ(self):
        # Attrape (non nommé au brief) : un champ de tarif lu à la place d'un
        # autre (lecture de cache prise pour l'écriture, sortie pour entrée),
        # ou le $ de ccusage repris à la place du calcul sur la grille.
        # Attendu calculé à la main : opus 1 M entrée à 1 $, 2 M sortie à 3 $,
        # 4 M lecture à 0,5 $, 1 M écriture 5 min à 7 $ = 16 $ ; haiku 10 M
        # lecture à 0,01 $ = 0,10 $ ; total 16,10 $.
        journal(self.projets, SID_CITE, [ecriture(PAGE)])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_CITE, [
                bloc(OPUS, entree=1_000_000, sortie=2_000_000, lecture=4_000_000, creation=1_000_000),
                bloc(HAIKU, lecture=10_000_000),
            ]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertAlmostEqual(montant(ligne_du_modele(r.stdout, OPUS)), 16.0, places=4)
        self.assertAlmostEqual(montant(ligne_du_modele(r.stdout, HAIKU)), 0.10, places=4)
        total = [l for l in r.stdout.splitlines() if l.lower().startswith("total")]
        self.assertTrue(total, f"pas de ligne de total :\n{r.stdout}")
        self.assertAlmostEqual(montant(total[0]), 16.10, places=4)

    def test_une_ecriture_de_cache_en_une_heure_est_chiffree_au_prix_1h(self):
        # Attrape : une écriture de cache chiffrée au tarif 5 min (7 $ le million
        # pour Opus dans la grille de test) alors que le journal la range toute en 1 h.
        # Attendu : 1 M d'écritures en 1 h, à 9 $ le million = 9 $.
        journal(self.projets, SID_CITE, [ecriture(PAGE)], messages=[
            {"id": "msg_opus_1", "model": OPUS, "usage": usage(une_heure=1_000_000)}])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_CITE, [bloc(OPUS, creation=1_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertAlmostEqual(montant(ligne_du_modele(r.stdout, OPUS)), 9.0, places=4)

    def test_une_ecriture_moitie_5_min_moitie_1_h_est_chiffree_au_milieu_sans_compter_deux_fois_un_message(self):
        # Attrape : une écriture chiffrée d'un seul tarif (la part 1 h ignorée) ;
        # et, en plus, un message écrit plusieurs fois dans le journal (une ligne
        # par bloc de contenu, comme le barème le dédoublonne par message.id)
        # compté autant de fois. Sans dédoublonnage, la part 1 h tombe à 1/3 et
        # le coût à 7,6667 $. Le message msg_a est donc écrit deux fois exprès.
        # Attendu : 500 000 en 5 min et 500 000 en 1 h, donc la moitié à 7 $ et
        # la moitié à 9 $ le million, soit 8 $ pour 1 M d'écritures.
        msg_a = {"id": "msg_a", "model": OPUS, "usage": usage(cinq_min=500_000)}
        msg_b = {"id": "msg_b", "model": OPUS, "usage": usage(une_heure=500_000)}
        journal(self.projets, SID_CITE, [ecriture(PAGE)], messages=[msg_a, msg_b, msg_a])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_CITE, [bloc(OPUS, creation=1_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertAlmostEqual(montant(ligne_du_modele(r.stdout, OPUS)), 8.0, places=4)

    def test_un_modele_sans_ventilation_reste_au_tarif_5_min_et_la_sortie_le_dit(self):
        # Attrape : une écriture sans ventilation chiffrée au tarif 1 h sans que
        # rien ne le signale, ou chiffrée à zéro. Le journal ne porte pas le
        # champ cache_creation : attendu 1 M à 7 $ (tarif 5 min), et la ligne
        # du modèle dit « ventilation absente ».
        journal(self.projets, SID_CITE, [ecriture(PAGE)], messages=[
            {"id": "msg_opus_0", "model": OPUS, "usage": usage()}])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_CITE, [bloc(OPUS, creation=1_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        ligne = ligne_du_modele(r.stdout, OPUS)
        self.assertAlmostEqual(montant(ligne), 7.0, places=4)
        self.assertIn("ventilation absente", ligne, f"la sortie ne dit pas le tarif de repli : {ligne!r}")

    def test_session_qui_ne_fait_que_lire_n_est_pas_comptee(self):
        # Attrape : une session qui ne fait que lire la page (notion-fetch) est
        # comptée parce qu'un appel cite son identifiant. La session voisine
        # ajoute 5 M d'entrée : si elle est comptée, le total passe de 1 $ à 6 $.
        journal(self.projets, SID_LIT, [lecture(PAGE)])
        journal(self.projets, SID_CITE, [ecriture(PAGE)])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_LIT, [bloc(OPUS, entree=5_000_000)]),
            session(SID_CITE, [bloc(OPUS, entree=1_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_CITE, r.stdout)
        self.assertNotIn(SID_LIT, r.stdout, "la session qui ne fait que lire la page est retenue")
        self.assertAlmostEqual(montant(ligne_du_total(r.stdout)), 1.0, places=4)

    def test_ecriture_par_composio_est_comptee(self):
        # Attrape : une session passée par Composio disparaît du coût. Les trois
        # formes réelles : fichier d'arguments créé par un Write d'un appel
        # précédent, fichier créé par un heredoc Bash, et -d '{...}' en ligne.
        # Chaque session pèse 1 M d'entrée Opus (1 $) : attendu 3 $ au total.
        journal(self.projets, SID_ARGS, [
            fichier("/scratch/args1.json", json.dumps({"page_id": PAGE_TIRET, "markdown": "# plan"})),
            bash("timeout 180 composio execute NOTION_UPDATE_PAGE_MARKDOWN "
                 "-d @/scratch/args1.json </dev/null > /scratch/w1.json"),
        ])
        journal(self.projets, SID_HEREDOC, [
            bash("cat > /scratch/args2.json <<'E'\n" + json.dumps({"page_id": PAGE, "markdown": "# plan"})
                 + "\nE\ncomposio execute NOTION_UPDATE_PAGE_MARKDOWN -d @/scratch/args2.json"),
        ])
        journal(self.projets, SID_INLINE, [
            bash("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d '"
                 + json.dumps({"page_id": PAGE_TIRET, "markdown": "# plan"}) + "'"),
        ])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_ARGS, [bloc(OPUS, entree=1_000_000)]),
            session(SID_HEREDOC, [bloc(OPUS, entree=1_000_000)]),
            session(SID_INLINE, [bloc(OPUS, entree=1_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        for sid in (SID_ARGS, SID_HEREDOC, SID_INLINE):
            self.assertIn(sid, r.stdout, f"la session Composio {sid} n'est pas comptée :\n{r.stdout}")
        self.assertAlmostEqual(montant(ligne_du_total(r.stdout)), 3.0, places=4)

    def test_citation_dans_une_autre_page_n_est_pas_comptee(self):
        # Attrape : la règle regarde la cible de l'écriture, pas le texte qu'elle
        # contient. Trois sessions citent PAGE sans la viser : une écriture MCP de
        # PAGE_AUTRE dont le texte cite PAGE, une écriture Composio de PAGE_AUTRE
        # dont le markdown cite PAGE, et le brief d'un sous-agent qui nomme PAGE.
        # Seule SID_CITE, qui écrit PAGE, doit compter : 1 $.
        journal(self.projets, SID_AUTRE, [ecriture(PAGE_AUTRE, f"Voir le plan {PAGE_TIRET}")])
        corps = json.dumps({"page_id": PAGE_AUTRE, "markdown": f"Voir le plan {PAGE_TIRET}"})
        journal(self.projets, SID_AUTRE_COMPOSIO,
                [bash("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d '" + corps + "'")])
        journal(self.projets, SID_BRIEF, [{"name": "Agent", "input": {
            "subagent_type": "plans-notion:executant", "prompt": f"Mets à jour la page {PAGE}."}}])
        journal(self.projets, SID_CITE, [ecriture(PAGE)])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_AUTRE, [bloc(OPUS, entree=1_000_000)]),
            session(SID_AUTRE_COMPOSIO, [bloc(OPUS, entree=1_000_000)]),
            session(SID_BRIEF, [bloc(OPUS, entree=1_000_000)]),
            session(SID_CITE, [bloc(OPUS, entree=1_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_CITE, r.stdout)
        for sid in (SID_AUTRE, SID_AUTRE_COMPOSIO, SID_BRIEF):
            self.assertNotIn(sid, r.stdout, f"une session qui ne vise pas la page est retenue : {sid}")
        self.assertAlmostEqual(montant(ligne_du_total(r.stdout)), 1.0, places=4)

    def test_fichier_d_arguments_ecrit_par_un_script_est_suivi(self):
        # Attrape : un fichier d'arguments écrit par un script (Write du script,
        # puis Bash qui le lance, puis Composio qui le lit) n'est pas relié à sa
        # page. Le page_id n'est jamais dans l'appel Composio : seul le script le
        # porte, avec le nom du fichier.
        script = ("from pathlib import Path\nimport json\nS = Path('/scratch')\n"
                  f"(S / 'args5.json').write_text(json.dumps({{'page_id': '{PAGE_TIRET}', 'markdown': 'x'}}))\n")
        journal(self.projets, SID_SCRIPT, [
            fichier("/scratch/passe.py", script),
            bash("python3 /scratch/passe.py"),
            bash("timeout 180 composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @/scratch/args5.json "
                 "</dev/null > /scratch/w5.json"),
        ])
        bin_dir = faux_ccusage(self.racine, [session(SID_SCRIPT, [bloc(OPUS, entree=1_000_000)])])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_SCRIPT, r.stdout, f"l'écriture par un fichier créé par script n'est pas vue :\n{r.stdout}")
        self.assertAlmostEqual(montant(ligne_du_total(r.stdout)), 1.0, places=4)

    def test_fichier_d_arguments_au_nom_construit_est_lu_sur_le_disque(self):
        # Attrape : un fichier dont le nom vient d'une variable (args-alpha.json),
        # que le journal ne rattache à aucun page_id, n'est pas relié à sa page.
        # Le fichier existe encore sur le disque au moment de la mesure : son
        # page_id doit être lu.
        chemin = self.racine / "args-alpha.json"
        chemin.write_text(json.dumps({"page_id": PAGE_TIRET, "markdown": "x"}), encoding="utf-8")
        journal(self.projets, SID_DISQUE, [
            bash(f"composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @{chemin} </dev/null"),
        ])
        bin_dir = faux_ccusage(self.racine, [session(SID_DISQUE, [bloc(OPUS, entree=1_000_000)])])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_DISQUE, r.stdout, f"le fichier au nom construit n'est pas relié à sa page :\n{r.stdout}")
        self.assertAlmostEqual(montant(ligne_du_total(r.stdout)), 1.0, places=4)

    def test_apostrophe_dans_un_commentaire_ne_fait_pas_de_chaine(self):
        # Attrape (R5) : une apostrophe dans un commentaire Bash (« # lecture d'abord »)
        # ouvre une chaîne qui avale les sauts de ligne. La lecture de PAGE et
        # l'écriture de PAGE_AUTRE tombent dans un même appel, et la session compte
        # pour PAGE. Attendu : un commentaire va jusqu'à la fin de sa ligne, et la
        # session ne vise que PAGE_AUTRE. Le témoin (PAGE_AUTRE vue) passe déjà.
        commande = ("# lecture d'abord\n"
                    "composio execute NOTION_GET_PAGE_MARKDOWN -d '" + json.dumps({"page_id": PAGE}) + "'\n"
                    "composio execute NOTION_UPDATE_PAGE_MARKDOWN -d '"
                    + json.dumps({"page_id": PAGE_AUTRE, "markdown": "x"}) + "'")
        journal(self.projets, SID_COM, [bash(commande)])
        mod = charger_module()
        self.assertIn(SID_COM, mod.sessions_qui_ecrivent(self.projets, PAGE_AUTRE),
                      "témoin : l'écriture de PAGE_AUTRE doit être vue")
        self.assertNotIn(SID_COM, mod.sessions_qui_ecrivent(self.projets, PAGE),
                         "l'apostrophe du commentaire fait qu'une lecture de PAGE tombe dans l'appel d'écriture")

    def test_here_string_n_ouvre_pas_de_heredoc(self):
        # Attrape (R5) : « <<<'abc' » (here-string) pris pour un heredoc de délimiteur
        # abc. Le corps ne se ferme jamais : la lecture de PAGE et l'écriture de
        # PAGE_AUTRE qui suivent tombent dans un même appel, et la session compte pour
        # PAGE. Attendu : une here-string n'ouvre aucun heredoc ; la session ne vise
        # que PAGE_AUTRE. Le témoin (PAGE_AUTRE vue) passe déjà.
        commande = ("grep -c x <<<'abc'\n"
                    "composio execute NOTION_GET_PAGE_MARKDOWN -d '" + json.dumps({"page_id": PAGE}) + "'\n"
                    "composio execute NOTION_UPDATE_PAGE_MARKDOWN -d '"
                    + json.dumps({"page_id": PAGE_AUTRE, "markdown": "x"}) + "'")
        journal(self.projets, SID_HERESTRING, [bash(commande)])
        mod = charger_module()
        self.assertIn(SID_HERESTRING, mod.sessions_qui_ecrivent(self.projets, PAGE_AUTRE),
                      "témoin : l'écriture de PAGE_AUTRE doit être vue")
        self.assertNotIn(SID_HERESTRING, mod.sessions_qui_ecrivent(self.projets, PAGE),
                         "la here-string <<<'abc' est lue comme un heredoc, et la lecture de PAGE tombe dans l'écriture")

    def test_fichier_reecrit_apres_l_appel_ne_compte_pas(self):
        # Attrape (R6) : le fichier d'arguments au nom construit (args-gamma.json) est
        # relu sur le disque au moment de la mesure. Une autre session l'a réécrit une
        # heure après l'appel, pour PAGE_AUTRE : la session compterait pour PAGE_AUTRE.
        # Attendu : la date de modification dépasse l'horodatage de la ligne, le disque
        # n'est pas lu, et la session ne compte pour aucune des deux pages. Le témoin
        # (avant la réécriture, la session compte pour PAGE) passe déjà.
        chemin = self.racine / "args-gamma.json"
        chemin.write_text(json.dumps({"page_id": PAGE_TIRET, "markdown": "x"}), encoding="utf-8")
        journal(self.projets, SID_REECRIT,
                [bash(f"composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @{chemin} </dev/null")])
        mod = charger_module()
        self.assertIn(SID_REECRIT, mod.sessions_qui_ecrivent(self.projets, PAGE),
                      "témoin : avant la réécriture, le fichier désigne PAGE")
        chemin.write_text(json.dumps({"page_id": PAGE_AUTRE, "markdown": "x"}), encoding="utf-8")
        plus_tard = time.time() + 3600
        os.utime(chemin, (plus_tard, plus_tard))
        self.assertNotIn(SID_REECRIT, mod.sessions_qui_ecrivent(self.projets, PAGE_AUTRE),
                         "la session compte pour la page qu'une autre session a écrite dans le fichier après son appel")
        self.assertNotIn(SID_REECRIT, mod.sessions_qui_ecrivent(self.projets, PAGE),
                         "la session compte pour PAGE alors que le fichier réécrit ne la désigne plus")

    def test_chemin_relatif_n_est_pas_lu_sur_le_disque(self):
        # Attrape (R6) : un chemin relatif (args-delta.json) est lu dans le dossier
        # d'où l'on mesure, qui n'est pas celui de la session. Le fichier y existe et
        # désigne PAGE : la session ne doit pas compter pour PAGE.
        cwd = os.getcwd()
        os.chdir(self.racine)
        try:
            (self.racine / "args-delta.json").write_text(json.dumps({"page_id": PAGE_TIRET}), encoding="utf-8")
            journal(self.projets, SID_RELATIF,
                    [bash("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d @args-delta.json </dev/null")])
            citantes = charger_module().sessions_qui_ecrivent(self.projets, PAGE)
        finally:
            os.chdir(cwd)
        self.assertNotIn(SID_RELATIF, citantes,
                         "un chemin relatif est lu dans le dossier de la mesure, pas dans celui de la session")

    def test_json_multiligne_en_ligne_est_compte(self):
        # Attrape : un -d '{...}' écrit sur plusieurs lignes est coupé au saut de
        # ligne ; le page_id tombe dans un morceau sans composio et la session disparaît.
        corps = json.dumps({"page_id": PAGE_TIRET, "markdown": "x"}, indent=2)
        journal(self.projets, SID_MULTI, [bash("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d '" + corps + "'")])
        bin_dir = faux_ccusage(self.racine, [session(SID_MULTI, [bloc(OPUS, entree=1_000_000)])])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_MULTI, r.stdout, f"le JSON multiligne fait disparaître la session :\n{r.stdout}")

    def test_point_virgule_dans_le_markdown_ne_coupe_pas_l_appel(self):
        # Attrape : un ';' dans le markdown, avant le page_id, coupe l'appel en
        # deux ; le page_id tombe hors de l'appel Composio et la session disparaît.
        corps = json.dumps({"markdown": "a; b", "page_id": PAGE_TIRET})
        journal(self.projets, SID_PV, [bash("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d '" + corps + "'")])
        bin_dir = faux_ccusage(self.racine, [session(SID_PV, [bloc(OPUS, entree=1_000_000)])])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_PV, r.stdout, f"le ';' du markdown coupe l'appel avant le page_id :\n{r.stdout}")

    def test_lecture_voisine_n_est_pas_prise_pour_l_ecriture(self):
        # Garde, déjà vert avant cette révision : une session lit PAGE puis écrit
        # PAGE_AUTRE dans une même commande, séparée par ';'. Elle ne doit pas
        # compter pour PAGE. Attrape : un page_id de lecture rattaché à l'écriture voisine.
        lecture_c = "composio execute NOTION_GET_PAGE_MARKDOWN -d '" + json.dumps({"page_id": PAGE}) + "'"
        ecriture_c = ("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d '"
                      + json.dumps({"page_id": PAGE_AUTRE, "markdown": "x"}) + "'")
        journal(self.projets, SID_VOISIN, [bash(lecture_c + " ; " + ecriture_c)])
        journal(self.projets, SID_CITE, [ecriture(PAGE)])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_VOISIN, [bloc(OPUS, entree=5_000_000)]),
            session(SID_CITE, [bloc(OPUS, entree=1_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_CITE, r.stdout)
        self.assertNotIn(SID_VOISIN, r.stdout, "une session qui lit PAGE puis écrit une autre page est retenue")
        self.assertAlmostEqual(montant(ligne_du_total(r.stdout)), 1.0, places=4)

    def test_heredoc_d_stdin_est_compte(self):
        # Attrape : un corps d'appel passé par heredoc (-d - <<'E') est coupé au
        # saut de ligne qui ouvre le corps ; le page_id n'est plus dans l'appel Composio.
        corps = json.dumps({"page_id": PAGE, "markdown": "x"})
        journal(self.projets, SID_HEREDOC2, [
            bash("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d - <<'E'\n" + corps + "\nE"),
        ])
        bin_dir = faux_ccusage(self.racine, [session(SID_HEREDOC2, [bloc(OPUS, entree=1_000_000)])])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_HEREDOC2, r.stdout, f"le corps en heredoc fait disparaître la session :\n{r.stdout}")

    def test_page_id_en_url_est_compte(self):
        # Attrape : un page_id donné en URL (titre, identifiant de page, puis ?v=
        # d'une autre vue) n'est pas reconnu : la session disparaît. Le ?v= porte
        # un autre identifiant, pour vérifier qu'on lit celui de la page.
        url_mcp = f"https://www.notion.so/espace/Plan-{PAGE}?v={PAGE_AUTRE}"
        url_composio = f"https://app.notion.com/p/{PAGE_TIRET}"
        journal(self.projets, SID_URL_MCP, [ecriture(url_mcp)])
        journal(self.projets, SID_URL_COMPOSIO, [
            bash("composio execute NOTION_UPDATE_PAGE_MARKDOWN -d '"
                 + json.dumps({"page_id": url_composio, "markdown": "x"}) + "'"),
        ])
        bin_dir = faux_ccusage(self.racine, [
            session(SID_URL_MCP, [bloc(OPUS, entree=1_000_000)]),
            session(SID_URL_COMPOSIO, [bloc(OPUS, entree=1_000_000)]),
        ])
        r = lancer(self.projets, self.grille, f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(SID_URL_MCP, r.stdout, f"page_id en URL (connecteur) non reconnu :\n{r.stdout}")
        self.assertIn(SID_URL_COMPOSIO, r.stdout, f"page_id en URL (Composio) non reconnu :\n{r.stdout}")
        self.assertAlmostEqual(montant(ligne_du_total(r.stdout)), 2.0, places=4)


ROLES = ["pilote-conception", "pilote-execution", "relecteur",
         "executant-haiku", "executant-sonnet", "preparateur", "autres"]


def charger_module():
    """Le module cout-plan.py, importé pour appeler ``ventilation_par_role`` (son nom porte un tiret)."""
    spec = importlib.util.spec_from_file_location("cout_plan", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def conso(entree: int = 0, sortie: int = 0, lecture: int = 0, creation: int = 0,
          cinq: int | None = None, heure: int | None = None) -> dict:
    """Le ``usage`` d'un message assistant ; ``cinq`` et ``heure`` donnent la ventilation ``cache_creation``."""
    u = {"input_tokens": entree, "output_tokens": sortie,
         "cache_read_input_tokens": lecture, "cache_creation_input_tokens": creation}
    if cinq is not None or heure is not None:
        u["cache_creation"] = {"ephemeral_5m_input_tokens": cinq or 0, "ephemeral_1h_input_tokens": heure or 0}
    return u


def sous_agent(projets: Path, sid: str, nom: str, messages: list[dict], agent_type: str | None) -> None:
    """Écrit ``<projets>/-depot/<sid>/subagents/agent-<nom>.jsonl`` et son ``.meta.json`` (``agentType``),
    comme Claude Code le fait. ``agent_type`` à None : pas de fichier de méta."""
    dossier = projets / "-depot" / sid / "subagents"
    dossier.mkdir(parents=True, exist_ok=True)
    lignes = [json.dumps({"type": "assistant", "sessionId": sid, "message": {
        "role": "assistant", "id": m["id"], "model": m["model"],
        "content": [{"type": "text", "text": "ok"}], "usage": m["usage"]}}) for m in messages]
    (dossier / f"agent-{nom}.jsonl").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    if agent_type is not None:
        (dossier / f"agent-{nom}.meta.json").write_text(json.dumps({"agentType": agent_type}), encoding="utf-8")


def lancer_sessions(projets: Path, grille: Path, path: str, sessions: list[str], *extra: str) -> subprocess.CompletedProcess:
    """Lance le script avec ``--sessions`` (la liste donnée, sans page)."""
    env = dict(os.environ)
    env["PATH"] = path
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--sessions", ",".join(sessions), "--projets", str(projets),
         "--grille", str(grille), *extra],
        capture_output=True, text=True, env=env, timeout=120)


class CoutParRole(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.racine = Path(self._tmp.name)
        self.projets = self.racine / "projets"
        self.projets.mkdir()
        self.grille = self.racine / "grille.json"
        self.grille.write_text(json.dumps(GRILLE), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_montee_sonnet_comptee_a_part(self):
        # Attrape : une montée en Sonnet d'un exécutant rangée avec ses tours Haiku,
        # ce qui cache le poste le plus cher des exécutants. Un exécutant a deux
        # messages de 1 M d'entrée, l'un servi par Haiku, l'autre par Sonnet.
        # Attendu, à la main (grille de test) : Haiku 0,10 $, Sonnet 2 $.
        sous_agent(self.projets, SID_CITE, "exe", [
            {"id": "msg_h", "model": HAIKU, "usage": conso(entree=1_000_000)},
            {"id": "msg_s", "model": SONNET, "usage": conso(entree=1_000_000)},
        ], "plans-notion:executant")
        role = charger_module().ventilation_par_role(self.projets, {SID_CITE}, GRILLE)
        self.assertAlmostEqual(role["executant-haiku"]["usd"], 0.10, places=4)
        self.assertAlmostEqual(role["executant-sonnet"]["usd"], 2.00, places=4)

    def test_message_recopie_compte_une_fois(self):
        # Attrape : un message recopié d'un journal à l'autre (reprise de session)
        # compté deux fois, y compris quand la copie est dans une autre session.
        # msg_reprise est dans SID_CITE et recopié dans SID_AUTRE ; msg_propre n'est
        # que dans SID_AUTRE. Attendu : 2 M d'entrée Opus à 1 $ = 2 $ (un seul comptage
        # de msg_reprise) ; 3 $ si la copie est comptée.
        reprise = {"id": "msg_reprise", "model": OPUS, "usage": conso(entree=1_000_000)}
        propre = {"id": "msg_propre", "model": OPUS, "usage": conso(entree=1_000_000)}
        journal(self.projets, SID_CITE, [], messages=[reprise])
        journal(self.projets, SID_AUTRE, [], messages=[reprise, propre])
        role = charger_module().ventilation_par_role(self.projets, {SID_CITE, SID_AUTRE}, GRILLE)
        self.assertAlmostEqual(role["pilote-conception"]["usd"], 2.00, places=4)

    def test_sortie_json_somme_au_total(self):
        # Attrape : un journal de sous-agent ignoré ou compté deux fois fait diverger
        # le total des rôles (lu dans les journaux) de la référence ccusage, qui
        # compte la session entière. Un message de chaque sorte : pilote de
        # conception (Opus), pilote d'exécution (Sonnet), relecteur, exécutant Haiku
        # et monté en Sonnet, préparateur, sous-agent hors liste (autres).
        # Attendu, à la main (grille de test) : 1 + 2 + 1 + 0,10 + 2 + 2 + 1 = 9,10 $.
        journal(self.projets, SID_CITE, [], messages=[
            {"id": "m_opus", "model": OPUS, "usage": conso(entree=1_000_000)}])
        journal(self.projets, SID_AUTRE, [], messages=[
            {"id": "m_sonnet", "model": SONNET, "usage": conso(entree=1_000_000)}])
        sous_agent(self.projets, SID_CITE, "rel", [
            {"id": "r1", "model": OPUS, "usage": conso(entree=1_000_000)}], "plans-notion:relecteur")
        sous_agent(self.projets, SID_CITE, "exe_h", [
            {"id": "e1", "model": HAIKU, "usage": conso(entree=1_000_000)}], "plans-notion:executant")
        # e2 est écrit deux fois, comme Claude Code écrit une ligne par bloc de
        # contenu : compté deux fois, Sonnet passerait à 3 M et l'écart ne serait plus 0.
        sous_agent(self.projets, SID_CITE, "exe_s", [
            {"id": "e2", "model": SONNET, "usage": conso(entree=1_000_000)},
            {"id": "e2", "model": SONNET, "usage": conso(entree=1_000_000)}], "plans-notion:executant")
        sous_agent(self.projets, SID_CITE, "prep", [
            {"id": "p1", "model": SONNET, "usage": conso(entree=1_000_000)}], "plans-notion:preparateur")
        sous_agent(self.projets, SID_CITE, "exp", [
            {"id": "x1", "model": OPUS, "usage": conso(entree=1_000_000)}], "Explore")
        # Le faux ccusage rend ce que les journaux contiennent, sous-agents compris :
        # SID_CITE = Opus 3 M (principal, relecteur, Explore), Haiku 1 M (exécutant),
        # Sonnet 2 M (exécutant et préparateur) ; SID_AUTRE = Sonnet 1 M.
        bin_dir = faux_ccusage(self.racine, [
            session(SID_CITE, [bloc(OPUS, entree=3_000_000), bloc(HAIKU, entree=1_000_000),
                               bloc(SONNET, entree=2_000_000)]),
            session(SID_AUTRE, [bloc(SONNET, entree=1_000_000)]),
        ])
        path = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
        r = lancer_sessions(self.projets, self.grille, path, [SID_CITE, SID_AUTRE], "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        objet = json.loads(r.stdout)
        self.assertEqual(sorted(objet["par_role"]), sorted(ROLES), f"rôles absents du JSON :\n{r.stdout}")
        self.assertAlmostEqual(objet["total_usd"], 9.10, places=4)
        self.assertAlmostEqual(objet["ecart_usd"], 0.0, places=6,
                               msg=f"les rôles (journaux) et ccusage ne concordent pas :\n{r.stdout}")
        texte = lancer_sessions(self.projets, self.grille, path, [SID_CITE, SID_AUTRE], "--par-role")
        self.assertEqual(texte.returncode, 0, texte.stderr)
        for role in ROLES:
            self.assertIn(role, texte.stdout, f"rôle absent de la sortie texte : {role}")
        section = texte.stdout.split("Par rôle", 1)[-1]
        self.assertAlmostEqual(montant(ligne_du_total(section)), objet["total_usd"], places=4)

    def test_par_role_ajoute_la_section_apres_la_sortie_sans_l_option(self):
        # Attrape (R1) : --par-role remplaçait la sortie : la section « Par modèle »
        # et la liste « Modèles hors grille » disparaissaient. Attendu : la sortie
        # sans l'option, octet pour octet, puis la section des rôles. Le modèle hors
        # grille rend la liste présente dans la sortie de base.
        journal(self.projets, SID_CITE, [], messages=[
            {"id": "m_opus", "model": OPUS, "usage": conso(entree=1_000_000)}])
        sous_agent(self.projets, SID_CITE, "exe_h", [
            {"id": "e1", "model": HAIKU, "usage": conso(entree=1_000_000)}], "plans-notion:executant")
        bin_dir = faux_ccusage(self.racine, [
            session(SID_CITE, [bloc(OPUS, entree=1_000_000), bloc(HAIKU, entree=1_000_000),
                               bloc("claude-inconnu-9", entree=500)]),
        ])
        path = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
        base = lancer_sessions(self.projets, self.grille, path, [SID_CITE])
        self.assertEqual(base.returncode, 0, base.stderr)
        self.assertIn("Par modèle", base.stdout)
        self.assertIn("hors grille", base.stdout)
        r = lancer_sessions(self.projets, self.grille, path, [SID_CITE], "--par-role")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith(base.stdout),
                        f"la sortie --par-role ne commence pas par la sortie sans l'option :\n{r.stdout}")
        suite = r.stdout[len(base.stdout):]
        self.assertIn("Par rôle", suite, f"pas de section par rôle après la sortie de base :\n{r.stdout}")
        for role in ROLES:
            self.assertIn(role, suite, f"rôle absent de la section : {role}")
        # Le total des rôles (journaux) : Opus 1 $ et Haiku 0,10 $ ; il ne doit pas
        # être confondu avec le « Total chiffré » de la sortie de base.
        self.assertAlmostEqual(montant(ligne_du_total(suite)), 1.10, places=4)

    def test_role_lu_dans_agentType_et_pilote_selon_le_modele(self):
        # Attrape (non nommé au brief) : un sous-agent dont l'agentType qualifié
        # (plans-notion:relecteur) n'est pas reconnu et tombe dans « autres » ; ou
        # un pilote rangé selon sa session et non selon le modèle servi. Un
        # sous-agent sans méta, et un agentType hors liste, vont dans « autres ».
        # Attendu : relecteur 1 $ (Opus), pilote-conception 1 $, pilote-execution 2 $,
        # autres 1,10 $ (Explore Opus 1 $ + sans méta Haiku 0,10 $).
        journal(self.projets, SID_CITE, [], messages=[
            {"id": "pc", "model": OPUS, "usage": conso(entree=1_000_000)}])
        journal(self.projets, SID_AUTRE, [], messages=[
            {"id": "pe", "model": SONNET, "usage": conso(entree=1_000_000)}])
        sous_agent(self.projets, SID_CITE, "rel", [
            {"id": "r1", "model": OPUS, "usage": conso(entree=1_000_000)}], "plans-notion:relecteur")
        sous_agent(self.projets, SID_CITE, "exp", [
            {"id": "x1", "model": OPUS, "usage": conso(entree=1_000_000)}], "Explore")
        sous_agent(self.projets, SID_CITE, "nu", [
            {"id": "n1", "model": HAIKU, "usage": conso(entree=1_000_000)}], None)
        role = charger_module().ventilation_par_role(self.projets, {SID_CITE, SID_AUTRE}, GRILLE)
        self.assertAlmostEqual(role["relecteur"]["usd"], 1.00, places=4)
        self.assertAlmostEqual(role["pilote-conception"]["usd"], 1.00, places=4)
        self.assertAlmostEqual(role["pilote-execution"]["usd"], 2.00, places=4)
        self.assertAlmostEqual(role["autres"]["usd"], 1.10, places=4)


GRILLE_REELLE = RACINE / "plugins" / "plans-notion" / "skills" / "_partage" / "scripts" / "grille-tarifs.json"

# Prix relevés sur la page tarifs d'Anthropic le 2026-10-12, en dollars par
# million de tokens ; pour Haiku 5.5, le palier « prompt jusqu'à 100 000
# tokens ». Écrits à la main, jamais lus dans la grille.
PAGE_TARIFS = {
    OPUS: {"entree": 4, "sortie": 20, "ecriture_cache_5m": 5, "ecriture_cache_1h": 8, "lecture_cache": 0.2},
    SONNET: {"entree": 2, "sortie": 10, "ecriture_cache_5m": 2.5, "ecriture_cache_1h": 4, "lecture_cache": 0.1},
    HAIKU: {"entree": 0.1, "sortie": 0.5, "ecriture_cache_5m": 0.125, "ecriture_cache_1h": 0.2, "lecture_cache": 0.01},
    # Les modèles que servent les alias (relevé le 2026-12-24) : sans leur ligne, leur coût reste « non chiffré ».
    "claude-opus-5-6": {"entree": 4, "sortie": 20, "ecriture_cache_5m": 5, "ecriture_cache_1h": 8, "lecture_cache": 0.2},
    "claude-fable-5-2": {"entree": 8, "sortie": 40, "ecriture_cache_5m": 10, "ecriture_cache_1h": 16, "lecture_cache": 0.2},
    "claude-sonnet-5-6": {"entree": 2, "sortie": 10, "ecriture_cache_5m": 2.5, "ecriture_cache_1h": 4, "lecture_cache": 0.1},
}


class GrilleReelle(unittest.TestCase):
    """Ce test lit la vraie grille du dépôt, pas une fixture : c'est le contrôle du fait porteur de docs/veille.md."""

    def test_la_grille_du_depot_porte_les_prix_de_la_page_et_une_lecture_de_cache_a_5_pour_cent_de_l_entree(self):
        # Attrape : la grille du dépôt porte un prix qui ne vient pas de la page.
        # Panne réelle au 2026-10-12 : la lecture de cache de Sonnet 5.5 valait
        # 0,20 $ (coefficient 0,10 × entrée déduit) au lieu de 0,10 $ relevé,
        # soit 0,05 × l'entrée. Le test rend la liste complète des écarts.
        grille = json.loads(GRILLE_REELLE.read_text(encoding="utf-8"))
        ecarts = []
        for modele, releve in PAGE_TARIFS.items():
            portee = grille["modeles"].get(modele, {})
            for champ, prix_page in releve.items():
                prix_grille = portee.get(champ, {}).get("prix")
                if prix_grille is None or abs(float(prix_grille) - prix_page) > 1e-9:
                    ecarts.append(f"{modele} {champ} : grille {prix_grille}, page {prix_page}")
        for modele in (OPUS, SONNET):
            portee = grille["modeles"].get(modele, {})
            entree = portee.get("entree", {}).get("prix")
            lecture = portee.get("lecture_cache", {}).get("prix")
            if entree is None or lecture is None or abs(float(lecture) - 0.05 * float(entree)) > 1e-9:
                ecarts.append(f"{modele} lecture_cache : grille {lecture}, attendu 0,05 × entrée ({entree})")
        self.assertEqual(ecarts, [], "écarts entre grille-tarifs.json et la page tarifs :\n" + "\n".join(ecarts))


if __name__ == "__main__":
    unittest.main()
