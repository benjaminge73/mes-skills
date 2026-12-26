# Une commande que Benjamin lance lui-même

Vaut pour toute commande donnée à Benjamin pour le VPS : entrée de `## Tes gestes`, reste à faire,
rejeu d'un cron, réponse en session. Elle ne vise pas les commandes que la session joue elle-même.

**Benjamin se connecte toujours au VPS avec sa clé `benjamin` : compte `benjamin`, dossier de départ
`~`.** La commande donnée doit marcher telle quelle depuis là :

- ce qui touche à Hermes (`/home/ubuntu/.hermes`, exécutable `/home/ubuntu/.local/bin/hermes`) passe par
  `sudo -iu ubuntu` ;
- tous les chemins sont **absolus** : ni `~`, ni chemin relatif, ni `hermes` nu ;
- plusieurs lignes tiennent dans **un seul bloc** à coller :

```bash
sudo -iu ubuntu bash <<'FIN'
cd /home/ubuntu/.hermes
/home/ubuntu/.local/bin/hermes cron list
FIN
```

Pourquoi : le 2026-12-26, des `hermes cron edit` donnés tels quels ont échoué depuis `benjamin`
(« hermes: command not found », fichiers relatifs introuvables). Demande de Benjamin du même jour.
