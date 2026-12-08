---
name: verification-before-completion
description: Use when about to claim work is complete, fixed, or passing, before committing or creating PRs - requires running verification commands and confirming output before making any success claims; evidence before assertions always
---

# Verification Before Completion

## Suis-je la bonne version ?

Une copie périmée a déjà fait travailler une session sur de mauvaises règles
(incident et historique : `historique.md`). N'importe quel skill peut être chargé
de la même façon : il ne choisit pas d'où il vient, il peut seulement le constater.

À vérifier au chargement, en une commande :

```bash
python3 -c 'import json,os;d=json.load(open(os.path.expanduser("~/.claude/plugins/installed_plugins.json")))["plugins"]["methode-de-travail@atelier"][0];print(d["version"],d["installPath"])'
cat "${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json" | grep '"version"'
```

Les deux versions doivent être identiques, et le chemin annoncé au chargement
(« Base directory for this skill », soit `${CLAUDE_PLUGIN_ROOT}`) doit être
l'`installPath` rendu ci-dessus. Écart → le dire à Benjamin en une ligne, puis
mettre la copie installée à jour : `claude plugin marketplace update atelier`,
puis `claude plugin update methode-de-travail@atelier` (redémarrage requis).
Relire l'`installPath` n'y change rien. En session cloud, le setup script pose
déjà la dernière version publiée — jamais plus loin que ce que `main` du dépôt
porte. Limite : une copie sans cette garde ne prévient pas.

## Overview

**Core principle:** Evidence before claims, always.

**Violating the letter of this rule is violating the spirit of this rule.**

## The Iron Law

```
NO COMPLETION CLAIMS WITHOUT FRESH VERIFICATION EVIDENCE
```

If you haven't run the verification command in this message, you cannot claim it passes.

## The Gate Function

```
BEFORE claiming any status or expressing satisfaction:

1. IDENTIFY: What command proves this claim?
2. RUN: Execute the FULL command (fresh, complete)
3. READ: Full output, check exit code, count failures
4. VERIFY: Does output confirm the claim?
   - If NO: State actual status with evidence
   - If YES: State claim WITH evidence
5. ONLY THEN: Make the claim

Skip any step = lying, not verifying
```

## Common Failures

| Claim | Requires | Not Sufficient |
|-------|----------|----------------|
| Tests pass | Test command output: 0 failures | Previous run, "should pass" |
| Linter clean | Linter output: 0 errors | Partial check, extrapolation |
| Build succeeds | Build command: exit 0 | Linter passing, logs look good |
| Bug fixed | Test original symptom: passes | Code changed, assumed fixed |
| Regression test works | Red-green cycle verified | Test passes once |
| Agent completed | VCS diff shows changes | Agent reports "success" |
| Requirements met | Line-by-line checklist | Tests passing |
| Cron / scheduled job works | Job triggered by hand now, output shown, see `cron-touche.md` | "Runs tonight at 02:30" |

## Red Flags - STOP

- Using "should", "probably", "seems to"
- Expressing satisfaction before verification ("Great!", "Perfect!", "Done!", etc.)
- About to commit/push/PR without verification
- Trusting agent success reports
- Relying on partial verification
- Pointing at a cron's next scheduled run instead of triggering it now (`cron-touche.md`)
- Thinking "just this once"
- Tired and wanting work over
- **ANY wording implying success without having run verification**

## Rationalization Prevention

| Excuse | Reality |
|--------|---------|
| "Should work now" | RUN the verification |
| "I'm confident" | Confidence ≠ evidence |
| "Just this once" | No exceptions |
| "Agent said success" | Verify independently |
| "Partial check is enough" | Partial proves nothing |
| "I adjusted the test so it passes" | The test judged the code; it doesn't move after red (sauf relâchée sur ordre : ci-dessous) |

## Key Patterns

**Tests:**
```
✅ [Run test command] [See: 34/34 pass] "All tests pass"
❌ "Should pass now" / "Looks correct"
```

**Regression tests (TDD Red-Green):**
```
✅ Write → Run (pass) → Revert fix → Run (MUST FAIL) → Restore → Run (pass)
❌ "I've written a regression test" (without red-green verification)
```

**New feature tests (red-first proof):**
```
✅ Write test → Run (MUST FAIL, red — copy the output) → Implement → Run (pass, green)
   → confirm the test file didn't change between red and green:
   `git diff <red-commit>..HEAD -- <test files>` empty once both states are committed;
   otherwise, no edit to the test between the two runs
❌ Write test and code together, run once, call it "tested"
❌ Test went red → green, but the test itself was edited in between
```

Why: a test never seen red may test nothing. A test edited between red and green
proves nothing about the code — it proves the test was tuned until it agreed.
ImpossibleBench (arXiv 2510.20270) found GPT-5 cheated its way past the tests in 76% of
cases on OneOff-SWEbench when the task was actually impossible; read-only tests
drove that rate back toward zero.

**Relâcher une assertion sur ordre de l'utilisateur** : 📄 `${CLAUDE_PLUGIN_ROOT}/skills/verification-before-completion/lecons-vps.md` (le plancher reste prouvé).

**Build:**
```
✅ [Run build] [See: exit 0] "Build passes"
❌ "Linter passed" (linter doesn't check compilation)
```

**Requirements:**
```
✅ Re-read plan → Create checklist → Verify each → Report gaps or completion
❌ "Tests pass, phase complete"
```

**Agent delegation:**
```
✅ Agent reports success → Check VCS diff → Verify changes → Report actual state
❌ Trust agent report
```

## When To Apply

**ALWAYS before** any success or completion claim, any expression of satisfaction,
committing, creating a PR, finishing a task, moving to the next one or delegating
to an agent. Exact phrases, paraphrases and implications of success all count.

**À toute reprise** d'un travail, plan ou non : lire `git log --oneline` de la branche avant d'agir.

---

*Adapté de [obra/superpowers](https://github.com/obra/superpowers) (MIT, Jesse Vincent / Prime
Radiant). Provenance, modifications et date de récupération : [historique.md](historique.md).*
