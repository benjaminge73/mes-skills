---
name: systematic-debugging
description: Use when encountering any bug, test failure or unexpected behavior, before proposing fixes
---

# Systematic Debugging

## Suis-je la bonne version ?

Une copie périmée a déjà fait travailler une session sur de mauvaises règles (incident et
historique : `historique.md`). Tout skill peut l'être : il ne choisit pas d'où il vient, il peut seulement le constater.

À vérifier au chargement, en une commande :

```bash
python3 -c 'import json,os;d=json.load(open(os.path.expanduser("~/.claude/plugins/installed_plugins.json")))["plugins"]["methode-de-travail@atelier"][0];print(d["version"],d["installPath"])'
cat "${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json" | grep '"version"'
```

Les deux versions doivent être identiques, et le chemin annoncé au chargement
(« Base directory for this skill », soit `${CLAUDE_PLUGIN_ROOT}`) doit être l'`installPath` ci-dessus. Écart → le dire à Benjamin
en une ligne, puis mettre la copie installée à jour : `claude plugin marketplace update atelier`, puis
`claude plugin update methode-de-travail@atelier` (redémarrage requis). Relire l'`installPath` n'y change rien.
En session cloud, le setup script pose la dernière version publiée, jamais plus loin que `main`.
Limite : elle ne protège qu'à partir de sa version.

## Le but

Trouver la cause avant de corriger. Un correctif posé sur un symptôme fait disparaître le
symptôme, pas la panne : elle revient, souvent ailleurs et plus tard.

Pourquoi cette règle :
- Une cause trouvée se corrige une fois. Un symptôme masqué se paie à chaque nouvelle occasion.
- Un correctif essayé sans comprendre brouille la suite : on ne sait plus ce qui a réglé quoi, et il peut en casser un autre.
- Ce qui prouve la correction : un test qui échouait pour la raison attendue et qui passe désormais, les autres tests intacts.
  Avant d'annoncer que c'est fini, la skill `verification-before-completion` demande cette preuve.

**Ne jamais rien affirmer sur un code qu'on n'a pas ouvert** : une cause avancée sur un fichier pas lu reste une hypothèse.

## Quand s'en servir

Pour tout problème technique : échec de test, bug en production, comportement inattendu, lenteur,
échec de build, problème d'intégration.

Surtout quand :
- le temps presse (l'urgence donne envie de deviner) ;
- « un seul petit correctif » semble évident ;
- on a déjà essayé plusieurs correctifs, ou le précédent n'a pas marché ;
- on ne comprend pas encore bien le problème.

Ne pas sauter l'enquête quand :
- le problème paraît simple (les problèmes simples ont aussi une cause) ;
- on est pressé (se presser fait refaire le travail) ;
- quelqu'un veut que ce soit réglé tout de suite (l'enquête méthodique va plus vite que le tâtonnement).

## L'enquête avant le correctif

Ces questions se répondent avant de proposer un correctif. Ce ne sont pas des phases à enchaîner :
on passe à la suivante quand la précédente a donné sa réponse.

1. **Lire le message d'erreur en entier.** Trace complète, numéros de ligne, chemins, codes d'erreur :
   il contient souvent la solution. En production, lire `get_runtime_errors` ou les journaux avant toute correction.
2. **Reproduire à coup sûr.** Quelles étapes exactes, et est-ce à chaque fois ? Si ce n'est pas reproductible,
   rassembler des données plutôt que deviner. Raccourcir la boucle : une commande qui échoue en quelques secondes.
   Marquer les journaux de debug `[DEBUG-xxxx]` ; avant le commit, `grep -rn "DEBUG-" <dossier>` ne doit rien trouver.
   Pièges (environnement, test) : 📄 `${CLAUDE_PLUGIN_ROOT}/skills/systematic-debugging/lecons-vps.md`
3. **Regarder ce qui a changé.** Diff, commits récents, nouvelles dépendances, changements de configuration,
   différences d'environnement.
4. **Plusieurs composants en jeu** (CI → build → signature, API → service → base) : ajouter une trace à chaque
   frontière (ce qui entre, ce qui sort, la configuration transmise), lancer une fois, lire l'endroit où ça casse,
   puis n'enquêter que sur ce composant.

   ```bash
   # Couche 1 : workflow
   echo "=== Secrets dans le workflow ==="
   echo "IDENTITY: $([ -n "${IDENTITY:-}" ] && echo SET || echo UNSET)"

   # Couche 2 : script de build
   echo "=== Env dans le script de build ==="
   env | grep -q '^IDENTITY=.' && echo "IDENTITY dans l'environnement" || echo "IDENTITY absente"

   # Couche 3 : script de signature
   echo "=== Trousseau ==="
   security list-keychains
   security find-identity -v

   # Couche 4 : la signature elle-même
   codesign --sign "$IDENTITY" --verbose=4 "$APP"
   ```

   **Ce que ça montre :** la couche qui échoue (secrets → workflow ✓, workflow → build ✗).

5. **Remonter le flux de données.** Quand l'erreur est profonde dans la pile d'appels : d'où vient la mauvaise
   valeur, qui l'a appelée avec cette valeur, et ainsi de suite jusqu'à la source. Technique complète :
   `root-cause-tracing.md`. On corrige à la source, pas au symptôme.
6. **Comparer à un cas qui marche.** Trouver du code semblable qui fonctionne dans le même dépôt (sur un dépôt indexé,
   le graphe `codebase-memory` d'abord : `search_code`, `query_graph`, `trace_path`, plutôt que des fichiers entiers).
   Lire la référence en entier, lister chaque différence, même petite, sans supposer qu'elle ne compte pas.
   Une compréhension partielle garantit des bugs.
7. **Lister les dépendances.** Configuration, environnement, autres composants, hypothèses que le code fait sans le dire.

## Hypothèse et test minimal

- Écrire une hypothèse précise : « je pense que X est la cause, parce que Y ».
- La tester par le plus petit changement possible, une variable à la fois. Ne pas corriger plusieurs choses
  à la fois : on ne saurait plus ce qui a marché.
- Si ça ne marche pas, ne pas empiler un correctif sur le précédent : formuler une nouvelle hypothèse et
  revenir à l'enquête avec ce qu'on vient d'apprendre.
- Quand on ne comprend pas, le dire tel quel (« je ne comprends pas X »), chercher davantage, demander.
  Ne pas faire semblant de savoir.

## Le correctif et sa preuve

1. **Le test d'abord.** Le cas le plus simple qui reproduit la panne, automatisé si possible (un script jetable sinon). Pièges du poste : `lecons-vps.md`.
   Le voir échouer pour la bonne raison avant d'écrire le correctif : un test qu'on n'a jamais vu échouer ne prouve rien.
2. **Un seul changement**, à la cause identifiée. Pas de « tant qu'à faire », pas de refactorisation mêlée.
3. **Mesurer après chaque correctif**, avant d'en tenter un autre : rejouer la reproduction et noter ce qui a changé.
   **Garder la commande qui reproduit le bug** pour le compte rendu.
   **Après deux échecs**, repartir d'une session vide avec leurs acquis.
4. **Vérifier** : le test passe, les autres tests tiennent, le problème initial a disparu dans les conditions réelles.
   Utiliser la skill `verification-before-completion` avant d'annoncer le succès.
5. **Le symptôme disparaît sans cause isolée** (aucun composant identifié, changement non prouvé responsable) : écrire « cause non confirmée » dans le compte rendu, jamais « corrigé », et à côté ce qui manque pour la confirmer (le test vu échouer puis passer, points 1 et 4, ou la trace qui isole le composant).

## Après trois correctifs qui échouent

Compter les correctifs essayés. Moins de trois : revenir à l'enquête avec ce qu'on vient d'apprendre.

À partir de trois, le problème n'est peut-être plus une hypothèse ratée mais une architecture qui ne tient pas.
Signes :
- chaque correctif révèle un état partagé, un couplage ou un problème à un autre endroit ;
- chaque correctif demande une refonte pour s'appliquer ;
- chaque correctif crée de nouveaux symptômes ailleurs.

Dans ce cas, on ne tente pas le quatrième correctif. On dit à ton partenaire humain, en quelques lignes :
ce qui a été essayé, ce qui a été observé, ce qui bloque, et la question d'architecture (le motif est-il sain,
ou faut-il revoir la structure plutôt que continuer à corriger les symptômes ?).
Puis on continue sur ce qui ne dépend pas de sa réponse : instrumenter, lire, écrire le test qui échoue.
Aucun correctif de plus tant qu'il n'a pas tranché.

## Red Flags - Return to the Investigation

If you catch yourself thinking:
- "Quick fix for now, investigate later"
- "Just try changing X and see if it works"
- "Add multiple changes, run tests"
- "Skip the test, I'll manually verify"
- "It's probably X, let me fix that"
- "I don't fully understand but this might work"
- "Pattern says X but I'll adapt it differently"
- "Here are the main problems: [lists fixes without investigation]"
- Proposing solutions before tracing data flow
- **"One more fix attempt" (when already tried 2+)**
- **Each fix reveals new problem in different place**

**Each of these means: return to the investigation.**

## Signals From Your Human Partner That You're Doing It Wrong

**Watch for these redirections:**
- "Is that not happening?" - You assumed without verifying
- "Will it show us...?" - You should have added evidence gathering
- "Stop guessing" - You're proposing fixes without understanding
- "Ultra-think this" - Question fundamentals, not just symptoms
- "We're stuck?" (frustrated) - Your approach isn't working

**When you see these:** return to the investigation above.

## Common Rationalizations

| Excuse | Reality |
|--------|---------|
| "Issue is simple, don't need an investigation" | Simple issues have root causes too. Process is fast for simple bugs. |
| "Emergency, no time to investigate" | Systematic debugging is faster than guess-and-check thrashing. |
| "Just try this first, then investigate" | First fix sets the pattern. Do it right from the start. |
| "I'll write test after confirming fix works" | Untested fixes don't stick. Test first proves it. |
| "Multiple fixes at once saves time" | Can't isolate what worked. Causes new bugs. |
| "Reference too long, I'll adapt the pattern" | Partial understanding guarantees bugs. Read it completely. |
| "I see the problem, let me fix it" | Seeing symptoms ≠ understanding root cause. |
| "One more fix attempt" (after 2+ failures) | 3+ failures = architectural problem. Question pattern, don't fix again. |

## When the Investigation Reveals "No Root Cause"

If the investigation shows it is environmental, timing-dependent or external:

1. You've completed the investigation
2. Document what you investigated
3. Implement appropriate handling (retry, timeout, error message)
4. Add monitoring/logging for future investigation

**But:** 95% of "no root cause" cases are incomplete investigation.

## Supporting Techniques

Available in this directory:

- **`root-cause-tracing.md`** - Trace bugs backward through call stack to find original trigger
- **`defense-in-depth.md`** - Add validation at multiple layers after finding root cause
- **`condition-based-waiting.md`** - Replace arbitrary timeouts with condition polling

---

*Adapté de [obra/superpowers](https://github.com/obra/superpowers) (MIT, Jesse Vincent / Prime
Radiant) ; `mattpocock/skills` (MIT). Provenance, modifications et date de récupération :
[historique.md](historique.md).*
