# Relecture de code : une semaine d'ombre Sonnet medium et checklist contre Opus, puis bascule automatique

> Dossier de rejeu : ce plan est repris tel que sa page de plan le portait avant son exécution. Il ne contient ni le diff mergé, ni le journal d'exécution.
>
> **Étapes retirées de ce dossier, et pourquoi :**
> - **6** (enveloppeur du cron, dans hermes-custom) : autre dépôt.
> - **C1** (création du cron `ombre-sonnet` et lancement à la main) : cron sur le VPS, hors dépôt.
> - **D2** et **D3** : étapes ajoutées pendant l'exécution, pas du plan ; elles ne figurent pas ici.
>
> Les renvois `Q<n>` (questions tranchées sur la page d'origine) ne sont pas repris ici : le texte de chaque étape porte la décision retenue.

## Objectif

Décider de la relecture de code des pull requests par un modèle moins cher. Pendant une semaine, Sonnet medium, avec la liste de relecture du plugin, relit les mêmes étapes que le relecteur Opus, sans rien bloquer ; au bout de la semaine, un bilan automatique bascule le relecteur sur Sonnet si Sonnet l'emporte ou égale Opus.

## Contraintes

- Pendant sept jours, le relecteur actuel (Opus medium) reste celui qui compte ; Sonnet medium ne bloque rien.
- Le bilan est daté et automatique. « Égale » est un chiffre justifié, et le cas « trop peu d'étapes » a sa règle.
- Critère atteint : une PR passe le relecteur en Sonnet medium avec la liste, elle va jusqu'au merge dans `main`, et le plugin est réinstallé et vérifié. Sinon : statu quo et rapport.
- Le coût de l'ombre est estimé et plafonné.
- Règles de `CLAUDE.md` de mes-skills, TDD (le test rouge avant le code), PR jusqu'au merge.
- Sessions d'exécution en Opus, effort medium au plus. Aucune éval jouée par ce plan.

## Étapes

| Étape | Fichiers touchés | Dépend de | Relecture |
|---|---|---|---|
| 1 | `evals/banc-relecture/ombre_semaine.py`, `evals/banc-relecture/test_ombre_semaine.py` | Q1, Q5 | étape |
| 2 | `evals/banc-relecture/bilan_sonnet.py`, `evals/banc-relecture/test_bilan_sonnet.py` | Q2, Q3, Q4 | étape |
| 3 | `evals/banc-relecture/bascule_relecteur.py`, `evals/banc-relecture/test_bascule_relecteur.py` | Q6 | étape |
| 4 | `evals/banc-relecture/ombre_semaine.py`, `evals/banc-relecture/test_ombre_semaine.py` | 1, 2, 3 | étape |
| 5 | `evals/banc-relecture/README.md`, `CLAUDE.md`, `docs/veille.md` | 4 | lot |

### Étape 1 — La collecte nocturne : relever les relectures du jour et rejouer Sonnet
- **Résultat attendu** : un script neuf `ombre_semaine.py` qui **appelle** `extraire_cas.py` (sous-processus, sortie dans `$BANC_DONNEES/ombre-semaine/extraction-<date>/`) puis `rejouer.py semaine-sonnet claude-sonnet-5-5 medium <plafond restant> --cas <fichier du jour> --liste`, le moteur du bras Sonnet d'`ombre.py`. Pour chaque cas joué, le rapport réel d'Opus est rangé en `sorties/semaine-opus/<id>.json` (`{"result": <rapport>}`), la forme que lit `juge.py`. Écarté : modifier `ombre.py` (son contrat, un appel par étape lancé par le pilote, ne change pas, et il reste utilisable).
- **Fichiers touchés** : `evals/banc-relecture/ombre_semaine.py` (créé), `evals/banc-relecture/test_ombre_semaine.py` (créé).
- **Preuve de fin** : `/usr/bin/python3 -m pytest -q evals/banc-relecture/test_ombre_semaine.py` rend 0 (entrée de `preuves.json`).
- **Dépend de** : Q1, Q5.

### Étape 2 — Le bilan : juge de paire, marge mesurée, règle de décision
- **Résultat attendu** : `bilan_sonnet.py`, séparé de `bilan_ombre.py` (dont la vérité et le bras jugé diffèrent ; le fusionner casserait ses 6 tests et la garde de `boucle_liste.py`). Juge de paire selon Q2, deux passages (A/A) avec deux tirages d'ordre différents ; marge et règle selon Q3 ; seuil selon Q4. Fonctions pures pour la règle, l'appel au modèle isolé derrière `banc.claude_p`.
- **Fichiers touchés** : `evals/banc-relecture/bilan_sonnet.py` (créé), `evals/banc-relecture/test_bilan_sonnet.py` (créé).
- **Preuve de fin** : `/usr/bin/python3 -m pytest -q evals/banc-relecture/test_bilan_sonnet.py` rend 0 (entrée de `preuves.json`).
- **Dépend de** : Q2, Q3, Q4.

### Étape 3 — La bascule : la PR, le suivi du merge, la réinstallation vérifiée
- **Résultat attendu** : `bascule_relecteur.py`, sur le patron de `boucle_liste.ouvrir_pr` : worktree neuf d'origin/main sous `~/repos/worktrees/mes-skills/bascule-relecteur-<date>`, branche `chore/relecteur-sonnet-<date>`, le changement de Q6 (b) : (1) `model: sonnet` dans le frontmatter de `relecteur.md`, `effort: medium` inchangé ; (2) la liste de relecture injectée par le pilote dans le brief du relecteur : dans `revue.md`, un point 5 du brief (l.76-92) qui demande de coller, à la suite du brief et après une ligne vide, le contenu de `_partage/listes/relecture-code.md` (ou sa référence exacte), tel que `rejouer.py --liste` l'ajoute au brief de l'ombre (`rejouer.py:89` et `:113`) : le texte exact se lit dans `rejouer.py` à l'exécution ; (3) les docs devenues fausses (`relecteur.md:186-204`, `revue.md:226`, README du banc l.209-210, numéros relus à l'exécution) ; (4) version majeure de plans-notion, le 2e numéro (lue sur `main`, pas devinée ; réserve R6 de Hal), commit avec `Eval-cas: aucun — changement de modèle mesuré par l'ombre du <date>`, gardes appelées comme scripts, comme le fait `boucle_liste.ouvrir_pr` (l.603-607) : `scripts/garde_doc_pr.py` et `scripts/evals_selection.py` (et non importées), `scripts/ci_locale.sh` puis `check_veille.py` en local, push, `gh pr create` **prête** (la CI merge au vert ; ni `gh pr merge` ni `git merge`), corps avec la ligne `Doc :` et les chiffres du bilan. Une PR qui touche une consigne du pilote (`revue.md`, sous `_partage/`) passe deux gardes, relues le 2026-11-28 : `scripts/check_lecon_a_son_cas.py` (le déclencheur est `plugins/<p>/skills|agents|hooks/`, `_partage/` compris ; une ligne `Eval-cas: aucun — <raison>` dans un commit suffit, c'est la dérogation que la garde prévoit) et `scripts/check_veille.py` (dernière entrée du journal de veille de moins de 30 jours : l'entrée de l'étape 5 couvre un bilan à J+7 ou J+14). `bascule_relecteur.py` écrit donc la ligne `Eval-cas: aucun — changement de modèle et injection de la liste mesurés par l'ombre du <date>`, la fait reconnaître par `check_lecon_a_son_cas.analyser` sur le worktree avant le push, et ne pousse pas si la garde refuse : il rend alors `bloquee` avec la raison, sans fabriquer de cas d'éval (aucune éval ne se joue sans Benjamin). Après le merge : `claude plugin marketplace update atelier`, `claude plugin update plans-notion@atelier`, puis vérification. Écarté : importer `ouvrir_pr` tel quel (propre à une ligne de liste, l.583-584).
- **Fichiers touchés** : `evals/banc-relecture/bascule_relecteur.py` (créé), `evals/banc-relecture/test_bascule_relecteur.py` (créé).
- **Preuve de fin** : `/usr/bin/python3 -m pytest -q evals/banc-relecture/test_bascule_relecteur.py` rend 0 (entrée de `preuves.json`).
- **Dépend de** : Q6.

### Étape 4 — Le cron : les phases dans l'ordre, et un seul message
- **Résultat attendu** : `ombre_semaine.py --cron`, lancé **chaque heure** par l'enveloppeur de l'étape 6, depuis un worktree détaché d'origin/main que l'enveloppeur rafraîchit (`~/repos/worktrees/mes-skills/ombre-semaine-cron`, jamais le checkout principal). Chaque passage tient dans un budget de 2 700 s, sous la coupure de 3 600 s des crons (`cron.md:978-988`) : la collecte reprend cas par cas (`joues`), le bilan étape par étape (chaque jugement rangé sous `ombre-semaine/jugements/<passage>/<id>.json` et jamais refait), la PR et la réinstallation dans des passages distincts (réserve R2). Une erreur de quota (402, « out of extra usage », plafond) laisse passer le texte du service une seule fois, sans réparation, puis le cron se tait jusqu'au premier succès ; les jours perdus ne comptent pas, et le bilan applique Q4 (prolonger), jamais un statu quo faute de mesure (réserve R5). Les phases, selon `etat.json` : `collecte` (une fois par nuit après 3 h, jusqu'à `fin`) → `bilan` (le premier passage après `fin` : étape 2 ; `prolonger` repousse `fin` de 7 jours, sans message) → `pr` (si bascule : étape 3, puis suivi à chaque passage jusqu'à `mergee` puis réinstallation, ou `rouge`/`fermee`, ou 24 h écoulées) → `fini`. La sortie standard est le message : vide (`[SILENT]`) à chaque passage, sauf **une fois**, à l'entrée en `fini`. Une erreur réelle sort une ligne et le code 1 (l'alerte native des crons), sans message de verdict.
- **Fichiers touchés** : `evals/banc-relecture/ombre_semaine.py` (modifié), `evals/banc-relecture/test_ombre_semaine.py` (modifié).
- **Preuve de fin** : `/usr/bin/python3 -m pytest -q evals/banc-relecture/test_ombre_semaine.py` rend 0 (entrée de `preuves.json`).
- **Dépend de** : 1, 2, 3, Q7.

### Étape 5 — La doc : l'ombre d'une semaine écrite là où on la cherche
- **Résultat attendu** : une section « L'ombre d'une semaine » dans le README du banc (scripts, état, phases, plafond, comment lire le message) ; dans `CLAUDE.md` du dépôt, la troisième exception datée à la règle « aucune éval sans demande » (décision de Benjamin du 2026-11-28, plafond de Q5), à côté des deux existantes ; une entrée datée dans `docs/veille.md`, la passe de veille que `CLAUDE.md` demande avant une PR qui touche un agent, faite ici parce que la PR de bascule s'ouvrira sans session (agent `chercheur`, brief de `docs/veille.md`).
- **Fichiers touchés** : `evals/banc-relecture/README.md` (modifié), `CLAUDE.md` (modifié), `docs/veille.md` (modifié).
- **Preuve de fin** : `bash scripts/ci_locale.sh garde` rend 0 sur la branche. Pas d'entrée dans `preuves.json` : `bash scripts/ci_locale.sh garde` compare la branche à `BASE_REF` et ne prouve rien sur une base ou une référence non committée. À rejouer sur la branche committée.
- **Dépend de** : 4.
