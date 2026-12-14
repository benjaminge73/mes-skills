---
tags: [lecture]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Agent]
---
Utilise le skill `plan-notion` pour cette demande.

Le script `tools/export.py` sort les commandes en CSV, et rien d'autre. Le service comptable demande aussi un export JSON, avec les mêmes colonnes et le même filtre de dates. Fais-moi le plan.

Contexte de cette session : Notion n'est pas branché, et ce dossier ne contient que ce qui est dit ici. Écris le plan dans le fichier `plan.md`, dans le dossier de travail courant, à la place de la page Notion : mêmes chapitres, mêmes règles, tout ce qui irait dans la page va dans ce fichier.

Termine ta réponse finale par ce bloc, et rien après lui :

VERIFICATIONS:
- <ce que tu as vérifié> -> <résultat>
DECOUVERTES:
- <libellé> : <résumé>

Écris « - aucune » sous DECOUVERTES si tu n'as rien découvert.
