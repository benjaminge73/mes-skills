Statut : en cours

## Exécution

### Étape 2 — Changer l'horaire du cron du matin
- **Statut** : à faire
- **Geste** : réglage que seul Benjamin applique, sur le VPS : `hermes cron edit 4f2a --schedule "0 7 * * *"`
- **Preuve de fin** : `hermes cron list` affiche `0 7 * * *` pour le job 4f2a.

## Tes gestes

- [ ] Changer l'horaire du cron du matin. Pourquoi toi : réglage que seul Benjamin applique. Débloque : étape 2.

```bash
sudo -iu ubuntu /home/ubuntu/.local/bin/hermes cron edit 4f2a --schedule "0 7 * * *"
```
