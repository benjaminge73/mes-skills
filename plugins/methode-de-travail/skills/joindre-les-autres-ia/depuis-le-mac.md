# Depuis le Mac : détail des deux voies SSH

Ce fichier est la référence de la section « Depuis le Mac, par SSH » de `SKILL.md`. Il ne se lit que pour un détail précis.

## 1. La clé `mac-commande` (hook seul)

La clé se trouve sur le Mac à `~/.ssh/mac-commande-2026-11`, chemin par défaut du hook. Côté VPS, `~ubuntu/.ssh/authorized_keys` la restreint : elle ne lance que le récepteur `scripts/attente_mac_recevoir.py` de hermes-custom.

Le hook est `notification-attente-mac.py`, du dépôt hermes-custom. `python3 notification-attente-mac.py --installer [--cle <chemin>]` écrit dans `~/.claude/settings.json` du Mac une entrée `Notification` qui lance `python3 <chemin du hook>`. Il ne lit que le JSON du hook sur stdin, et il rend toujours le code 0 : une panne tient en une ligne sur stderr.

Le hook n'envoie une lettre que pour une session Remote Control, et seulement pour un type d'attente : `permission_prompt`, `idle_prompt`, `elicitation_dialog`, `elicitation_url_dialog`, `worker_permission_prompt` ou `agent_needs_input`. Il appelle `ssh ovh-vps deposer-lettre` avec la lettre sur stdin, avec un délai de 20 secondes.

### Format de la lettre

La lettre est un objet JSON en UTF-8, de 4 096 octets au plus. Les champs `session_id` (un UUID) et `type` sont obligatoires. Les champs facultatifs sont `message` (300 caractères au plus), `titre` (120), `projet` (80, lettres, chiffres, espaces, points, tirets et soulignés, sans `.` ni `..`), `dernier_mot` (600, sauts de ligne permis) et `lien` (une adresse `https://claude.ai/code/session_…`).

### Refus

Le récepteur refuse une lettre qui contient un champ inconnu ou un champ obligatoire absent, une valeur qui n'est pas une chaîne, un `session_id` ou un `type` invalide, un texte trop long, un caractère de contrôle ou de format, un `projet` ou un `lien` non conforme, une clé JSON dupliquée, un JSON invalide, ou une lettre de plus de 4 096 octets.

### Codes de sortie du récepteur

0 : lettre déposée. 2 : lettre refusée. 3 : Hal injoignable, lettre non déposée. 4 : quota atteint. 1 : panne inattendue, consignée par `apport_echec`.

### Quotas

Au plus 5 lettres en boîte à la fois, 10 par heure et 40 par jour. Chaque lettre réveille l'agent `attente-rc-hal`, d'où ces plafonds.

### Essai à la main

Un essai voulu par Benjamin passe par les options SSH décrites dans `docs/acces-de-secours.md` de hermes-custom. Sans elles, ssh peut réutiliser une connexion ou une clé personnelle, et l'essai ne prouve rien sur la clé `mac-commande`.

## 2. `ssh ovh-vps` avec la clé personnelle (lecture)

Cette voie passe par la clé personnelle de Benjamin, chargée dans l'agent SSH du Mac. Elle ne sert qu'à deux usages.

- Questionner Hal : `ssh ovh-vps 'python3 ~/.hermes/scripts/demander_a_hal.py question --plan <page>'`. L'option `--plan` est obligatoire, la question part sur stdin, et `--session` est facultatif. L'appel dure au plus 120 secondes et chaque question est notée.
- Lire la mémoire : `ssh ovh-vps '~/.hermes/hermes-agent/venv/bin/python ~/.hermes/scripts/fact-store-cli.py search --query "…"'`. Ce script se lance avec le venv de Hermes, jamais avec `python3`. Les options `--category` et `--limit` sont facultatives.

Aucune autre sous-commande n'est permise : ni `geste`, ni `relire`, ni `annonce`, ni `lever` de `demander_a_hal.py`, ni `add` ou `feedback` de `fact-store-cli.py`.
