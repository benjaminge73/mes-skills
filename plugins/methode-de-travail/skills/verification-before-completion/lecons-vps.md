# Leçons du VPS : relâcher une assertion qui garde une dépendance externe

Complément de `SKILL.md`. Renvoyé depuis « Key Patterns » (après le bloc « Regression tests ») et
depuis la ligne « I adjusted the test so it passes » du tableau de rationalisation. Cette leçon était
écrite sur le disque du VPS, jamais remontée dans la source ; elle est reportée ici telle quelle.

**Relaxer une assertion qui garde une dépendance externe** (l'utilisateur dit « tel service ne doit pas bloquer les tests ») :
```
✅ Montrer d'abord le rouge réel (la panne en cours EST le rouge), relâcher vers l'invariant qui compte
   encore (au moins une dépendance critique répond), relancer vert alors que la panne dure toujours,
   nommer les dépendances secondaires tombées dans la sortie, puis prouver que la garde mord encore
   par une simulation jetable non commitée où toutes les critiques échouent (doit lever)
❌ Supprimer ou vider l'assertion et présenter le run vert comme preuve — il ne prouve plus rien
```

Pourquoi : relâcher un test sur décision explicite de l'utilisateur est un changement de contrat, pas un réglage de test ; le plancher mesurable doit rester, sinon la garde disparaît en silence et le prochain incident passe au vert.
